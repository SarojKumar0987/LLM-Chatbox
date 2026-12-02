"""Subscription lifecycle.

Statuses and allowed transitions (anything else raises InvalidStatusTransitionException):

    pending  -> active (verified payment) | cancelled (replaced / payment failed) | expired (never paid)
    active   -> past_due (auto-renew, renewal unpaid) | expired | cancelled
    past_due -> active (renewal paid) | expired (grace over) | cancelled
    expired, cancelled: final

Every user always has exactly one current subscription (active or past_due); the free plan's
has no end date. Partial unique indexes enforce one current and one pending per user, and every
change for a user runs under a lock on the user's row.

Paid plans become active only in activate_payment(), which payment processing calls after the
gateway confirms the payment. No endpoint lets a user activate a subscription.
"""

import calendar
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logger import get_logger
from app.exceptions.errors import (
    BadRequestException,
    ConflictException,
    InvalidStatusTransitionException,
    NotFoundException,
    ServiceUnavailableException,
    require,
)
from app.integrations.payments.factory import PaymentGatewayFactory
from app.models import Plan, Subscription, User
from app.models.enums import BillingInterval, PaymentProvider, SubscriptionStatus
from app.repositories.plan_repository import PlanRepository
from app.repositories.subscription_repository import SubscriptionRepository
from app.services.audit_service import AuditService
from app.services.notification_service import NotificationService

logger = get_logger(__name__)

S = SubscriptionStatus
TRANSITIONS: dict[SubscriptionStatus, set[SubscriptionStatus]] = {
    S.PENDING: {S.ACTIVE, S.CANCELLED, S.EXPIRED},
    S.ACTIVE: {S.PAST_DUE, S.EXPIRED, S.CANCELLED},
    S.PAST_DUE: {S.ACTIVE, S.EXPIRED, S.CANCELLED},
    S.EXPIRED: set(),
    S.CANCELLED: set(),
}
BATCH_SIZE = 200


def can_transition(old: SubscriptionStatus, new: SubscriptionStatus) -> bool:
    return new in TRANSITIONS[old]


def transition(
    subscription: Subscription,
    new: SubscriptionStatus,
    now: datetime,
    reason: str | None = None,
) -> None:
    old = subscription.status
    if not can_transition(old, new):
        raise InvalidStatusTransitionException(
            f"A {old.value} subscription can't become {new.value}",
            {
                "subscription_id": str(subscription.id),
                "from": old.value,
                "to": new.value,
            },
        )
    subscription.status = new
    if new in (S.EXPIRED, S.CANCELLED):
        subscription.ended_at = now
        subscription.end_reason = reason
        subscription.auto_renew = False
        if new == S.CANCELLED and subscription.canceled_at is None:
            subscription.canceled_at = now


def add_interval(start: datetime, interval: BillingInterval) -> datetime:
    months = 1 if interval == BillingInterval.MONTH else 12
    month_index = start.month - 1 + months
    year, month = start.year + month_index // 12, month_index % 12 + 1
    day = min(start.day, calendar.monthrange(year, month)[1])
    return start.replace(year=year, month=month, day=day)


def is_free(plan: Plan) -> bool:
    return plan.price <= 0 or plan.code == settings.FREE_PLAN_CODE


def plan_snapshot(
    plan: Plan, features: dict[str, str], model_ids: set[uuid.UUID]
) -> dict[str, Any]:
    return {
        "code": plan.code,
        "name": plan.name,
        "price": str(plan.price),
        "currency": plan.currency,
        "billing_interval": plan.billing_interval.value,
        "daily_message_limit": plan.daily_message_limit,
        "daily_token_limit": plan.daily_token_limit,
        "monthly_token_limit": plan.monthly_token_limit,
        "monthly_cost_limit": (
            str(plan.monthly_cost_limit)
            if plan.monthly_cost_limit is not None
            else None
        ),
        "features": features,
        "model_ids": sorted(str(m) for m in model_ids),
    }


async def create_subscription(
    plans: PlanRepository,
    subscriptions: SubscriptionRepository,
    user_id: uuid.UUID,
    plan: Plan,
    status: SubscriptionStatus,
    **values: Any,
) -> Subscription:
    snapshot = plan_snapshot(
        plan, await plans.features(plan.id), await plans.allowed_model_ids(plan.id)
    )
    subscription = Subscription(
        user_id=user_id,
        plan_id=plan.id,
        status=status,
        price=plan.price,
        currency=plan.currency,
        billing_interval=plan.billing_interval,
        plan_snapshot=snapshot,
        **values,
    )
    await subscriptions.add(subscription)
    subscription.plan = plan
    return subscription


async def assign_free_plan(
    plans: PlanRepository,
    subscriptions: SubscriptionRepository,
    user_id: uuid.UUID,
    now: datetime,
) -> Subscription:
    free = await plans.get_by(Plan.code == settings.FREE_PLAN_CODE)
    if free is None:
        raise ServiceUnavailableException(
            f"No '{settings.FREE_PLAN_CODE}' plan found. Run the seeders: python -m app.seeders.run"
        )
    return await create_subscription(
        plans,
        subscriptions,
        user_id,
        free,
        S.ACTIVE,
        current_period_start=now,
        current_period_end=None,
        auto_renew=False,
    )


@dataclass(frozen=True)
class PlanChange:
    action: str
    subscription: Subscription


class SubscriptionService:
    def __init__(
        self,
        session: AsyncSession,
        subscriptions: SubscriptionRepository,
        plans: PlanRepository,
        gateways: PaymentGatewayFactory,
        notifications: NotificationService,
        audit: AuditService,
    ):
        self.session = session
        self.subscriptions = subscriptions
        self.plans = plans
        self.gateways = gateways
        self.notifications = notifications
        self.audit = audit

    async def _new_subscription(
        self, user_id: uuid.UUID, plan: Plan, status: SubscriptionStatus, **values: Any
    ) -> Subscription:
        return await create_subscription(
            self.plans, self.subscriptions, user_id, plan, status, **values
        )

    async def assign_free(self, user_id: uuid.UUID, now: datetime) -> Subscription:
        return await assign_free_plan(self.plans, self.subscriptions, user_id, now)

    async def _end_and_fall_back_to_free(
        self,
        subscription: Subscription,
        status: SubscriptionStatus,
        now: datetime,
        reason: str,
    ) -> Subscription:
        transition(subscription, status, now, reason)
        await self.session.flush()
        return await self.assign_free(subscription.user_id, now)

    async def _locked_paid_current(self, user_id: uuid.UUID) -> Subscription:
        await self.subscriptions.lock_user(user_id)
        current = await self.subscriptions.get_current(user_id, for_update=True)
        if current is None or current.current_period_end is None:
            raise BadRequestException("You don't have a paid subscription")
        return current

    async def _replace_pending(self, user_id: uuid.UUID, now: datetime) -> None:
        pending = await self.subscriptions.get_pending(user_id)
        if pending is not None:
            transition(pending, S.CANCELLED, now, "replaced")
            await self.session.flush()

    async def current(self, user: User) -> Subscription:
        subscription = await self.subscriptions.get_current(user.id)
        if subscription is not None:
            return subscription
        await self.subscriptions.lock_user(user.id)
        subscription = await self.subscriptions.get_current(user.id)
        if subscription is None:
            subscription = await self.assign_free(user.id, datetime.now(UTC))
            await self.session.commit()
        return subscription

    async def pending(self, user: User) -> Subscription | None:
        return await self.subscriptions.get_pending(user.id, for_update=False)

    async def history(
        self, user: User, offset: int, limit: int
    ) -> tuple[list[Subscription], int]:
        return await self.subscriptions.history(user.id, offset, limit)

    async def change_plan(self, user: User, plan_id: uuid.UUID) -> PlanChange:
        """Select a plan. Upgrades (or leaving the free plan) create a pending subscription that
        activates after payment; downgrades are scheduled for the end of the current period."""
        now = datetime.now(UTC)
        await self.subscriptions.lock_user(user.id)
        plan = await self.plans.get(plan_id)
        if plan is None or not plan.is_active:
            raise NotFoundException("Plan not found")
        current = await self.subscriptions.get_current(user.id, for_update=True)
        if current is None:
            current = await self.assign_free(user.id, now)

        if current.plan_id == plan.id:
            if current.scheduled_plan_id is not None:
                current.scheduled_plan_id = None
                await self.session.commit()
                return PlanChange("unchanged", current)
            raise ConflictException(
                "You're already on this plan. Use renew to extend it."
            )

        current_is_free = current.current_period_end is None
        if is_free(plan):
            if current_is_free:
                raise ConflictException("You're already on the free plan")
            await self._stop_mandate(current, at_period_end=True)
            current.scheduled_plan_id = plan.id
            current.auto_renew = False
            await self.audit.log(
                user.id,
                "schedule_downgrade",
                "subscription",
                str(current.id),
                None,
                {"plan": plan.code},
            )
            await self.session.commit()
            return PlanChange("scheduled", current)

        current_price = (
            current.price if current.price is not None else current.plan.price
        )
        if not current_is_free and plan.price < current_price:
            await self._stop_mandate(current, at_period_end=True)
            current.scheduled_plan_id = plan.id
            await self.audit.log(
                user.id,
                "schedule_downgrade",
                "subscription",
                str(current.id),
                None,
                {"plan": plan.code},
            )
            await self.session.commit()
            return PlanChange("scheduled", current)

        pending = await self.subscriptions.get_pending(user.id)
        if (
            pending is not None
            and pending.plan_id == plan.id
            and pending.renews_subscription_id is None
        ):
            await self.session.commit()
            return PlanChange("pending_payment", pending)
        await self._replace_pending(user.id, now)
        pending = await self._new_subscription(user.id, plan, S.PENDING)
        await self.audit.log(
            user.id,
            "select_plan",
            "subscription",
            str(pending.id),
            None,
            {"plan": plan.code},
        )
        await self.session.commit()
        return PlanChange("pending_payment", pending)

    async def renew(self, user: User) -> Subscription:
        now = datetime.now(UTC)
        current = await self._locked_paid_current(user.id)
        plan = await self.plans.get(current.plan_id)
        if plan is None or not plan.is_active:
            raise ConflictException(
                "This plan is no longer offered; choose another plan"
            )
        pending = await self.subscriptions.get_pending(user.id)
        if pending is not None and pending.renews_subscription_id == current.id:
            await self.session.commit()
            return pending
        await self._replace_pending(user.id, now)
        pending = await self._new_subscription(
            user.id, plan, S.PENDING, renews_subscription_id=current.id
        )
        await self.session.commit()
        return pending

    async def cancel(self, user: User, immediately: bool = False) -> Subscription:
        return await self._cancel(user.id, immediately, user.id, "cancelled_by_user")

    async def _cancel(
        self,
        user_id: uuid.UUID,
        immediately: bool,
        actor_id: uuid.UUID,
        end_reason: str,
        note: str | None = None,
    ) -> Subscription:
        now = datetime.now(UTC)
        current = await self._locked_paid_current(user_id)
        pending = await self.subscriptions.get_pending(user_id)
        if pending is not None:
            transition(pending, S.CANCELLED, now, end_reason)
        await self._stop_mandate(current, at_period_end=not immediately)
        if immediately:
            free = await self._end_and_fall_back_to_free(
                current, S.CANCELLED, now, end_reason
            )
            result = free
        else:
            current.cancel_at_period_end = True
            current.auto_renew = False
            current.canceled_at = now
            result = current
        values: dict[str, Any] = {"immediately": immediately}
        if note:
            values["reason"] = note
        await self.audit.log(
            actor_id, "cancel", "subscription", str(current.id), None, values
        )
        await self.session.commit()
        return result

    async def admin_search(self, **filters: Any) -> tuple[list[Subscription], int]:
        return await self.subscriptions.search(**filters)

    async def admin_get(self, subscription_id: uuid.UUID) -> Subscription:
        subscription = await self.subscriptions.get_with_plan(subscription_id)
        if subscription is None:
            raise NotFoundException("Subscription not found")
        return subscription

    async def admin_cancel(
        self, actor: User, user_id: uuid.UUID, immediately: bool, reason: str
    ) -> Subscription:
        if await self.session.get(User, user_id) is None:
            raise NotFoundException("User not found")
        result = await self._cancel(
            user_id, immediately, actor.id, "cancelled_by_admin", reason
        )
        await self.notifications.notify(
            user_id,
            "subscription_cancelled",
            "Your subscription was cancelled",
            "Access ends now."
            if immediately
            else "Access continues until the end of the period.",
        )
        await self.session.commit()
        return result

    async def admin_extend(
        self, actor: User, user_id: uuid.UUID, days: int, reason: str
    ) -> Subscription:
        """Adds days to the current paid period (e.g. goodwill after an outage). Not for
        subscriptions with an active gateway mandate: the gateway's charge date wouldn't move."""
        if not 1 <= days <= 366:
            raise BadRequestException("days must be between 1 and 366")
        current = await self._locked_paid_current(user_id)
        if current.provider_subscription_id and current.auto_renew:
            raise ConflictException(
                "This subscription renews through a gateway mandate; turn auto-renew "
                "off first so the gateway's charge date matches"
            )
        old_end = require(current.current_period_end)
        current.current_period_end = old_end + timedelta(days=days)
        await self.audit.log(
            actor.id,
            "extend",
            "subscription",
            str(current.id),
            {"current_period_end": old_end.isoformat()},
            {
                "current_period_end": current.current_period_end.isoformat(),
                "days": days,
                "reason": reason,
            },
        )
        await self.notifications.notify(
            user_id,
            "subscription_extended",
            "Your subscription was extended",
            f"{days} day(s) were added to your current period.",
        )
        await self.session.commit()
        return current

    async def cancel_pending(self, user: User) -> Subscription:
        await self.subscriptions.lock_user(user.id)
        pending = await self.subscriptions.get_pending(user.id)
        if pending is None:
            raise NotFoundException("No pending subscription")
        transition(pending, S.CANCELLED, datetime.now(UTC), "cancelled_by_user")
        await self.session.commit()
        return pending

    async def resume(self, user: User) -> Subscription:
        current = await self._locked_paid_current(user.id)
        if not current.cancel_at_period_end and current.scheduled_plan_id is None:
            raise BadRequestException(
                "Nothing to resume: no cancellation or downgrade is scheduled"
            )
        current.cancel_at_period_end = False
        current.canceled_at = None
        current.scheduled_plan_id = None
        current.auto_renew = True
        await self.session.commit()
        return current

    async def set_auto_renew(self, user: User, enabled: bool) -> Subscription:
        """Turning it off cancels the gateway mandate (no more automatic charges); access stays
        until the period ends. Turning it on without a mandate means a pending renewal and
        reminders at the end of the period; automatic charging needs a new mandate checkout."""
        current = await self._locked_paid_current(user.id)
        if enabled and current.cancel_at_period_end:
            raise BadRequestException("Resume the subscription first")
        if not enabled:
            await self._stop_mandate(current, at_period_end=True)
        current.auto_renew = enabled
        await self.audit.log(
            user.id,
            "set_auto_renew",
            "subscription",
            str(current.id),
            None,
            {"auto_renew": enabled},
        )
        await self.session.commit()
        return current

    async def activate_for_payment(
        self,
        subscription_id: uuid.UUID,
        user_id: uuid.UUID,
        now: datetime,
        *,
        provider: PaymentProvider | None = None,
        provider_subscription_id: str | None = None,
    ) -> Subscription:
        """Activates a pending subscription once its payment is verified. The caller holds the
        user lock and commits. A payment for a subscription that already expired or was replaced
        is still honoured with a fresh copy, so money is never taken without access."""
        subscription = await self.subscriptions.get_locked(subscription_id)
        if subscription is None:
            raise NotFoundException("Subscription for this payment not found")
        if (
            subscription.status in (S.ACTIVE, S.PAST_DUE)
            and subscription.current_period_end is not None
        ):
            return subscription
        if subscription.status != S.PENDING:
            await self._replace_pending(user_id, now)
            subscription = await self._new_subscription(
                user_id,
                subscription.plan,
                S.PENDING,
                renews_subscription_id=subscription.renews_subscription_id,
            )

        start = await self._close_current_for(subscription, now)
        transition(subscription, S.ACTIVE, now)
        interval = subscription.billing_interval or subscription.plan.billing_interval
        subscription.current_period_start = start
        subscription.current_period_end = add_interval(start, interval)
        subscription.cancel_at_period_end = False
        subscription.auto_renew = True
        if provider is not None:
            subscription.provider = provider
        if provider_subscription_id is not None:
            subscription.provider_subscription_id = provider_subscription_id
        await self.session.flush()
        logger.info(
            "subscription_activated", extra={"subscription_id": str(subscription.id)}
        )
        return subscription

    async def pending_renewal_for_mandate(
        self, user_id: uuid.UUID, provider_subscription_id: str
    ) -> Subscription:
        """The pending renewal a mandate charge pays for (created if the period-end job hasn't yet).
        The caller holds the user lock."""
        current = await self.subscriptions.get_current(user_id, for_update=True)
        if (
            current is None
            or current.provider_subscription_id != provider_subscription_id
        ):
            raise NotFoundException("No subscription for this mandate")
        pending = await self.subscriptions.get_pending(user_id)
        if pending is not None and pending.renews_subscription_id == current.id:
            return pending
        await self._replace_pending(user_id, datetime.now(UTC))
        plan = await self.plans.get(current.plan_id)
        if plan is None:
            raise NotFoundException("Plan not found")
        pending = await self._new_subscription(
            user_id,
            plan,
            S.PENDING,
            renews_subscription_id=current.id,
            provider=current.provider,
            provider_subscription_id=provider_subscription_id,
        )
        return pending

    async def revoke_for_refund(
        self, subscription_id: uuid.UUID, user_id: uuid.UUID, now: datetime
    ) -> bool:
        """Ends a refunded subscription and moves the user to Free, if it's still their current one.
        The caller holds the user lock and commits. Returns True if access was revoked."""
        subscription = await self.subscriptions.get_locked(subscription_id)
        if (
            subscription is None
            or subscription.user_id != user_id
            or subscription.status not in (S.ACTIVE, S.PAST_DUE)
        ):
            return False
        await self._stop_mandate(subscription, at_period_end=False)
        pending = await self.subscriptions.get_pending(user_id)
        if pending is not None and pending.renews_subscription_id == subscription.id:
            transition(pending, S.CANCELLED, now, "refunded")
        await self._end_and_fall_back_to_free(
            subscription, S.CANCELLED, now, "refunded"
        )
        await self.notifications.notify_once(
            f"subscription:{subscription.id}:refunded",
            user_id,
            "subscription_ended",
            f"{subscription.plan.name} has ended",
            "Your payment was refunded, so you're now on the free plan.",
            {"subscription_id": str(subscription.id)},
        )
        return True

    async def mandate_stopped(self, provider_subscription_id: str, reason: str) -> None:
        for subscription in await self.subscriptions.by_provider_subscription(
            provider_subscription_id
        ):
            if (
                subscription.status in (S.ACTIVE, S.PAST_DUE)
                and subscription.auto_renew
            ):
                subscription.auto_renew = False
                await self.notifications.notify_once(
                    f"subscription:{subscription.id}:mandate_stopped",
                    subscription.user_id,
                    "auto_renew_stopped",
                    "Automatic renewal stopped",
                    f"{reason}. Your plan stays active until the end of the period.",
                    {"subscription_id": str(subscription.id)},
                )

    async def _stop_mandate(
        self, subscription: Subscription, *, at_period_end: bool
    ) -> None:
        """Cancels the gateway mandate before we commit, so we never stop renewing locally while
        the gateway keeps charging. Raises (and nothing is committed) if the gateway call fails."""
        if subscription.provider and subscription.provider_subscription_id:
            await self.gateways.get(subscription.provider).cancel_recurring(
                subscription.provider_subscription_id, at_period_end=at_period_end
            )
            logger.info(
                "mandate_cancelled", extra={"subscription_id": str(subscription.id)}
            )
            subscription.provider_subscription_id = None

    async def _close_current_for(self, new: Subscription, now: datetime) -> datetime:
        """Ends the user's current subscription in favour of `new`; returns when `new` starts.

        Renewing the same paid plan stacks: the new period starts when the current one ends.
        Upgrades (and leaving the free plan) take effect now.
        """
        current = await self.subscriptions.get_current(new.user_id, for_update=True)
        if current is None:
            return now
        start = now
        if current.plan_id == new.plan_id and current.current_period_end is not None:
            start = max(now, current.current_period_end)
            transition(current, S.EXPIRED, now, "renewed")
        else:
            if (
                current.provider_subscription_id
                and current.provider_subscription_id != new.provider_subscription_id
            ):
                await self._stop_mandate(current, at_period_end=False)
            transition(
                current,
                S.CANCELLED,
                now,
                "upgraded" if current.current_period_end is None else "plan_changed",
            )
        await self.session.flush()
        return start

    async def process_expirations(self, now: datetime | None = None) -> dict[str, int]:
        now = now or datetime.now(UTC)
        counts = {"ended": 0, "past_due": 0, "grace_ended": 0, "pending_expired": 0}

        for subscription in await self.subscriptions.claim_period_ended(
            now, BATCH_SIZE
        ):
            await self._handle_period_end(subscription, now, counts)
        await self.session.commit()

        grace_cutoff = now - timedelta(days=settings.SUBSCRIPTION_GRACE_DAYS)
        for subscription in await self.subscriptions.claim_grace_ended(
            grace_cutoff, BATCH_SIZE
        ):
            await self._end_and_fall_back_to_free(
                subscription, S.EXPIRED, now, "payment_not_received"
            )
            await self._notify_ended(
                subscription,
                "Your plan has ended",
                "We didn't receive the renewal payment, so you're back on the free plan.",
            )
            counts["grace_ended"] += 1
        await self.session.commit()

        stale_before = now - timedelta(hours=settings.PENDING_SUBSCRIPTION_TTL_HOURS)
        for subscription in await self.subscriptions.claim_stale_pending(
            stale_before, BATCH_SIZE
        ):
            transition(subscription, S.EXPIRED, now, "payment_not_received")
            counts["pending_expired"] += 1
        await self.session.commit()
        return counts

    async def _handle_period_end(
        self, subscription: Subscription, now: datetime, counts: dict[str, int]
    ) -> None:
        plan_name = subscription.plan.name
        if subscription.cancel_at_period_end:
            await self._end_and_fall_back_to_free(
                subscription, S.CANCELLED, now, "cancelled_by_user"
            )
            await self._notify_ended(
                subscription, f"{plan_name} has ended", "You're now on the free plan."
            )
            counts["ended"] += 1
            return
        if subscription.scheduled_plan_id is not None:
            target = await self.plans.get(subscription.scheduled_plan_id)
            await self._end_and_fall_back_to_free(
                subscription, S.EXPIRED, now, "downgraded"
            )
            if target is not None and target.is_active and not is_free(target):
                await self._replace_pending(subscription.user_id, now)
                await self._new_subscription(
                    subscription.user_id, target, S.PENDING, created_at=now
                )
                body = f"Complete the payment for {target.name} to switch to it. Until then you're on the free plan."
            else:
                body = "You're now on the free plan."
            await self._notify_ended(subscription, f"{plan_name} has ended", body)
            counts["ended"] += 1
            return
        if subscription.auto_renew:
            transition(subscription, S.PAST_DUE, now)
            pending = await self.subscriptions.get_pending(subscription.user_id)
            if pending is None or pending.renews_subscription_id != subscription.id:
                await self._replace_pending(subscription.user_id, now)
                plan = await self.plans.get(subscription.plan_id)
                if plan is not None and plan.is_active:
                    await self._new_subscription(
                        subscription.user_id,
                        plan,
                        S.PENDING,
                        created_at=now,
                        renews_subscription_id=subscription.id,
                    )
            await self.notifications.notify_once(
                f"subscription:{subscription.id}:past_due",
                subscription.user_id,
                "renewal_due",
                f"Renew {plan_name}",
                f"Your plan needs a renewal payment. You keep access for {settings.SUBSCRIPTION_GRACE_DAYS} more days.",
                {"subscription_id": str(subscription.id)},
            )
            counts["past_due"] += 1
            return
        await self._end_and_fall_back_to_free(
            subscription, S.EXPIRED, now, "period_ended"
        )
        await self._notify_ended(
            subscription,
            f"{plan_name} has ended",
            "You're back on the free plan. Renew any time to get your features back.",
        )
        counts["ended"] += 1

    async def _notify_ended(
        self, subscription: Subscription, title: str, body: str
    ) -> None:
        await self.notifications.notify_once(
            f"subscription:{subscription.id}:ended",
            subscription.user_id,
            "subscription_ended",
            title,
            body,
            {"subscription_id": str(subscription.id)},
        )

    async def send_renewal_reminders(self, now: datetime | None = None) -> int:
        """One reminder per configured threshold (e.g. 7, 3 and 1 days before expiry).

        Only the nearest threshold is sent, so a missed run doesn't send several at once,
        and the dedupe key makes reruns harmless.
        """
        now = now or datetime.now(UTC)
        thresholds = settings.renewal_reminder_days
        if not thresholds:
            return 0
        sent = 0
        for subscription in await self.subscriptions.ending_between(
            now, now + timedelta(days=max(thresholds))
        ):
            if (
                subscription.cancel_at_period_end
                or subscription.current_period_end is None
            ):
                continue
            days_left = (subscription.current_period_end - now) / timedelta(days=1)
            threshold = min(d for d in thresholds if d >= days_left)
            action = (
                "It renews automatically"
                if subscription.auto_renew
                else "Renew to keep your features"
            )
            if await self.notifications.notify_once(
                f"subscription:{subscription.id}:reminder:{threshold}",
                subscription.user_id,
                "renewal_reminder",
                f"{subscription.plan.name} ends in {threshold} day{'s' if threshold != 1 else ''}",
                f"Your plan ends on {subscription.current_period_end:%d %b %Y}. {action}.",
                {"subscription_id": str(subscription.id), "days": threshold},
            ):
                sent += 1
        await self.session.commit()
        return sent

    async def assign_missing_free(self) -> int:
        count = 0
        now = datetime.now(UTC)
        for user_id in await self.subscriptions.users_without_current():
            await self.subscriptions.lock_user(user_id)
            if await self.subscriptions.get_current(user_id) is None:
                await self.assign_free(user_id, now)
                count += 1
        await self.session.commit()
        return count
