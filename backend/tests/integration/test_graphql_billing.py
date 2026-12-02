import asyncio
from datetime import timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.graphql.error_formatter import extensions_for
from app.models import AuditLog, Invoice, Notification, Subscription, UsageReservation
from app.models.enums import BillingInterval, SubscriptionStatus
from app.responses.exceptions import FeatureNotAvailableException, UsageLimitException
from app.services.subscription_service import add_interval
from tests.integration.conftest import gql, register_and_login
from tests.integration.helpers import (
    confirm_payment,
    latest_attempt,
    make_admin,
    new_conversation,
    pending_payment,
    plan_by_code,
    run_expirations,
    run_reminders,
    send_chat,
    services,
    subscribe,
    subscription_service,
    user_by_email,
    verify,
)

pytestmark = pytest.mark.integration
EMAIL = "user@example.com"

SUB_FIELDS = """id status price autoRenew cancelAtPeriodEnd currentPeriodStart currentPeriodEnd isUnlimited
remainingDays scheduledPlanId renewsSubscriptionId plan { id code name }"""
PLAN_FIELDS = """id code name price currency billingInterval validity dailyMessageLimit dailyTokenLimit
monthlyTokenLimit features modelIds providers isActive sortOrder"""
CURRENT = f"{{ currentSubscription {{ {SUB_FIELDS} planSnapshot }} }}"
PENDING = f"{{ pendingSubscription {{ {SUB_FIELDS} }} }}"
PLANS = f"{{ plans {{ {PLAN_FIELDS} }} }}"
CHANGE = f"mutation($id: UUID!) {{ changePlan(planId: $id) {{ action subscription {{ {SUB_FIELDS} }} }} }}"
CREATE_PLAN = (
    f"mutation($i: CreatePlanInput!) {{ createPlan(input: $i) {{ {PLAN_FIELDS} }} }}"
)
UPDATE_PLAN = f"mutation($id: UUID!, $i: UpdatePlanInput!) {{ updatePlan(id: $id, input: $i) {{ {PLAN_FIELDS} }} }}"


async def statuses(ctx, email: str = EMAIL) -> list[tuple[str, str, str | None]]:
    async with ctx.session_factory() as session:
        user = await user_by_email(session, email)
        rows = (
            (
                await session.execute(
                    select(Subscription)
                    .where(Subscription.user_id == user.id)
                    .order_by(Subscription.created_at)
                )
            )
            .scalars()
            .all()
        )
        codes = {
            p.id: p.code
            for p in [
                await plan_by_code(session, c) for c in ("free", "monthly", "yearly")
            ]
        }
        return [(codes[s.plan_id], s.status.value, s.end_reason) for s in rows]


async def current(client, headers) -> dict:
    return (await gql(client, CURRENT, headers=headers)).ok()["currentSubscription"]


async def plans(client) -> dict[str, dict]:
    return {p["code"]: p for p in (await gql(client, PLANS)).ok()["plans"]}


async def update_plan(client, admin, plan_id, values) -> dict:
    return (await gql(client, UPDATE_PLAN, {"id": plan_id, "i": values}, admin)).ok()[
        "updatePlan"
    ]


async def test_free_plan_assigned_on_registration(client, ctx):
    headers = await register_and_login(client)
    sub = await current(client, headers)
    assert sub["plan"]["code"] == "free" and sub["status"] == "ACTIVE"
    assert (
        sub["isUnlimited"] is True
        and sub["currentPeriodEnd"] is None
        and sub["remainingDays"] is None
    )
    assert sub["price"] == "0.00" and sub["planSnapshot"]["daily_message_limit"] == 10
    history = (
        await gql(
            client, "{ subscriptions { total hasMore items { id } } }", headers=headers
        )
    ).ok()
    assert (
        history["subscriptions"]["total"] == 1
        and history["subscriptions"]["hasMore"] is False
    )


async def test_default_plans(client):
    by_code = await plans(client)
    assert set(by_code) == {"free", "monthly", "yearly"}
    free, monthly, yearly = by_code["free"], by_code["monthly"], by_code["yearly"]
    assert (
        free["price"],
        free["validity"],
        free["dailyMessageLimit"],
        free["dailyTokenLimit"],
    ) == ("0.00", "unlimited", 10, 10_000)
    assert (
        free["features"]["rag"] == "false"
        and free["features"]["document_upload"] == "false"
    )
    assert (
        monthly["price"],
        monthly["validity"],
        monthly["dailyMessageLimit"],
        monthly["dailyTokenLimit"],
    ) == ("499.00", "1 month", 500, 500_000)
    assert (
        monthly["features"]["max_file_size_mb"] == "20"
        and monthly["features"]["rag"] == "true"
    )
    assert (yearly["price"], yearly["validity"]) == ("4999.00", "12 months")
    assert (
        yearly["features"]["max_file_size_mb"] == "50"
        and yearly["features"]["priority_support"] == "true"
    )
    assert len(monthly["modelIds"]) > len(free["modelIds"])
    one = (
        await gql(
            client,
            "query($id: UUID!) { plan(id: $id) { code } }",
            {"id": monthly["id"]},
        )
    ).ok()
    assert one["plan"]["code"] == "monthly"


async def test_plan_management_is_admin_only_and_audited(client, ctx):
    user = await register_and_login(client)
    assert (
        await gql(client, "{ adminPlans { id } }", headers=user)
    ).code == "FORBIDDEN"
    denied = await gql(
        client, CREATE_PLAN, {"i": {"code": "x1", "name": "X", "price": "1"}}, user
    )
    assert denied.code == "FORBIDDEN"
    admin = await make_admin(client, ctx)

    team = (
        await gql(
            client,
            CREATE_PLAN,
            {
                "i": {
                    "code": "team",
                    "name": "Team",
                    "price": "999.00",
                    "billingInterval": "MONTH",
                    "dailyMessageLimit": 1000,
                    "dailyTokenLimit": 2_000_000,
                    "features": {
                        "rag": True,
                        "document_upload": True,
                        "max_file_size_mb": 30,
                    },
                    "providerNames": ["anthropic"],
                }
            },
            admin,
        )
    ).ok()["createPlan"]
    assert team["providers"] == ["anthropic"] and len(team["modelIds"]) == 3
    assert team["features"]["max_file_size_mb"] == "30"
    duplicate = await gql(
        client, CREATE_PLAN, {"i": {"code": "team", "name": "T", "price": "1"}}, admin
    )
    assert duplicate.code == "CONFLICT"
    bad_feature = await gql(
        client,
        CREATE_PLAN,
        {"i": {"code": "bad", "name": "B", "price": "1", "features": {"rag": "maybe"}}},
        admin,
    )
    assert bad_feature.code == "VALIDATION_ERROR"

    assert "team" in await plans(client)
    updated = await update_plan(
        client, admin, team["id"], {"price": "1299.00", "dailyMessageLimit": 2000}
    )
    assert updated["price"] == "1299.00" and updated["name"] == "Team"
    assert (await plans(client))["team"]["price"] == "1299.00"

    deactivate = "mutation($id: UUID!) { deactivatePlan(id: $id) { isActive } }"
    assert (await gql(client, deactivate, {"id": team["id"]}, admin)).ok()[
        "deactivatePlan"
    ]["isActive"] is False
    assert "team" not in await plans(client)
    assert (
        await gql(
            client, "query($id: UUID!) { plan(id: $id) { id } }", {"id": team["id"]}
        )
    ).code == "NOT_FOUND"
    assert (await gql(client, CHANGE, {"id": team["id"]}, user)).code == "NOT_FOUND"
    all_plans = (
        await gql(client, "{ adminPlans { code isActive } }", headers=admin)
    ).ok()["adminPlans"]
    assert {"code": "team", "isActive": False} in all_plans
    activate = "mutation($id: UUID!) { activatePlan(id: $id) { isActive } }"
    assert (await gql(client, activate, {"id": team["id"]}, admin)).ok()[
        "activatePlan"
    ]["isActive"] is True

    free_id = (await plans(client))["free"]["id"]
    assert (await gql(client, deactivate, {"id": free_id}, admin)).code == "BAD_REQUEST"
    assert (
        await gql(client, UPDATE_PLAN, {"id": free_id, "i": {"price": "10"}}, admin)
    ).code == "BAD_REQUEST"

    async with ctx.session_factory() as session:
        actions = (
            (
                await session.execute(
                    select(AuditLog.action)
                    .where(AuditLog.entity_type == "plan")
                    .order_by(AuditLog.created_at)
                )
            )
            .scalars()
            .all()
        )
    assert actions == ["create", "update", "deactivate", "activate"]


async def test_paid_plan_activates_only_after_verified_payment(client, ctx):
    headers = await register_and_login(client)
    monthly_id = (await plans(client))["monthly"]["id"]
    chosen = (await gql(client, CHANGE, {"id": monthly_id}, headers)).ok()["changePlan"]
    assert (
        chosen["action"] == "pending_payment"
        and chosen["subscription"]["status"] == "PENDING"
    )

    assert (await current(client, headers))["plan"]["code"] == "free"
    assert (await gql(client, "{ usage { planCode } }", headers=headers)).ok()["usage"][
        "planCode"
    ] == "free"
    for mutation in (
        'mutation { activateSubscription(id: "x") { id } }',
        'mutation { updateSubscription(status: "active") { id } }',
    ):
        assert (await gql(client, mutation, headers=headers)).code == "BAD_REQUEST"

    payment_id = await pending_payment(ctx, EMAIL, "monthly")
    other = await register_and_login(client, "other@example.com")
    order_id = (await latest_attempt(ctx, payment_id)).provider_order_id
    gateway_payment = ctx.razorpay.pay(order_id)
    signature = ctx.razorpay.checkout_signature(order_id, gateway_payment)
    stolen = await gql(
        client,
        """mutation($i: RazorpayVerifyInput!) { verifyRazorpayPayment(input: $i) { id } }""",
        {
            "i": {
                "razorpayOrderId": order_id,
                "razorpayPaymentId": gateway_payment,
                "razorpaySignature": signature,
            }
        },
        other,
    )
    assert stolen.code == "NOT_FOUND"
    assert (await current(client, headers))["plan"]["code"] == "free"

    activated = await verify(ctx, payment_id, gateway_payment)
    assert activated.status == SubscriptionStatus.ACTIVE
    sub = await current(client, headers)
    assert sub["plan"]["code"] == "monthly" and 27 <= sub["remainingDays"] <= 31
    assert await statuses(ctx) == [
        ("free", "cancelled", "upgraded"),
        ("monthly", "active", None),
    ]


async def test_monthly_and_yearly_validity(client, ctx):
    await register_and_login(client)
    await register_and_login(client, "yearly@example.com")
    monthly = await subscribe(ctx, EMAIL, "monthly")
    yearly = await subscribe(ctx, "yearly@example.com", "yearly")
    assert monthly.current_period_end == add_interval(
        monthly.current_period_start, BillingInterval.MONTH
    )
    assert yearly.current_period_end == add_interval(
        yearly.current_period_start, BillingInterval.YEAR
    )
    assert (yearly.current_period_end - yearly.current_period_start).days in (365, 366)


async def test_renewal_extends_from_the_current_end(client, ctx):
    headers = await register_and_login(client)
    first = await subscribe(ctx, EMAIL, "monthly")
    renew = (
        await gql(
            client,
            "mutation { renewSubscription { renewsSubscriptionId status } }",
            headers=headers,
        )
    ).ok()["renewSubscription"]
    assert (
        renew["renewsSubscriptionId"] == str(first.id) and renew["status"] == "PENDING"
    )
    second = await confirm_payment(
        ctx, await pending_payment(ctx, EMAIL, "monthly", renew=True)
    )
    assert second.current_period_start == first.current_period_end
    assert second.current_period_end == add_interval(
        first.current_period_end, BillingInterval.MONTH
    )
    assert (await current(client, headers))["id"] == str(second.id)
    assert ("monthly", "expired", "renewed") in await statuses(ctx)


async def test_upgrade_and_scheduled_downgrade(client, ctx):
    headers = await register_and_login(client)
    by_code = await plans(client)
    monthly = await subscribe(ctx, EMAIL, "monthly")

    yearly = await subscribe(ctx, EMAIL, "yearly")
    assert (await current(client, headers))["plan"]["code"] == "yearly"
    assert ("monthly", "cancelled", "plan_changed") in await statuses(ctx)

    down = (await gql(client, CHANGE, {"id": by_code["monthly"]["id"]}, headers)).ok()[
        "changePlan"
    ]
    assert (
        down["action"] == "scheduled"
        and down["subscription"]["scheduledPlanId"] == by_code["monthly"]["id"]
    )
    assert (await current(client, headers))["plan"]["code"] == "yearly"

    counts = await run_expirations(
        ctx, yearly.current_period_end + timedelta(seconds=1)
    )
    assert counts["ended"] == 1
    assert (await current(client, headers))["plan"]["code"] == "free"
    pending = (await gql(client, PENDING, headers=headers)).ok()["pendingSubscription"]
    assert pending["plan"]["code"] == "monthly" and pending["status"] == "PENDING"
    assert monthly.id != yearly.id


async def test_downgrade_to_free_and_resume(client, ctx):
    headers = await register_and_login(client)
    free_id = (await plans(client))["free"]["id"]
    await subscribe(ctx, EMAIL, "monthly")
    down = (await gql(client, CHANGE, {"id": free_id}, headers)).ok()["changePlan"]
    assert down["action"] == "scheduled" and down["subscription"]["autoRenew"] is False
    resumed = (
        await gql(
            client,
            "mutation { resumeSubscription { scheduledPlanId autoRenew } }",
            headers=headers,
        )
    ).ok()["resumeSubscription"]
    assert resumed["scheduledPlanId"] is None and resumed["autoRenew"] is True


CANCEL = "mutation($now: Boolean!) { cancelSubscription(immediately: $now) { status cancelAtPeriodEnd autoRenew plan { code } } }"
AUTO_RENEW = "mutation($on: Boolean!) { setAutoRenew(autoRenew: $on) { autoRenew } }"


async def test_cancel_at_period_end_then_expire(client, ctx):
    headers = await register_and_login(client)
    sub = await subscribe(ctx, EMAIL, "monthly")
    cancelled = (await gql(client, CANCEL, {"now": False}, headers)).ok()[
        "cancelSubscription"
    ]
    assert cancelled["cancelAtPeriodEnd"] is True and cancelled["autoRenew"] is False
    assert cancelled["status"] == "ACTIVE"
    assert (await gql(client, AUTO_RENEW, {"on": True}, headers)).code == "BAD_REQUEST"

    await run_expirations(ctx, sub.current_period_end - timedelta(minutes=1))
    assert (await current(client, headers))["plan"]["code"] == "monthly"
    await run_expirations(ctx, sub.current_period_end + timedelta(minutes=1))
    assert (await current(client, headers))["plan"]["code"] == "free"
    assert ("monthly", "cancelled", "cancelled_by_user") in await statuses(ctx)


async def test_cancel_immediately_and_cancel_pending(client, ctx):
    headers = await register_and_login(client)
    await subscribe(ctx, EMAIL, "monthly")
    result = (await gql(client, CANCEL, {"now": True}, headers)).ok()[
        "cancelSubscription"
    ]
    assert result["plan"]["code"] == "free"
    assert (await current(client, headers))["plan"]["code"] == "free"
    assert (await gql(client, CANCEL, {"now": False}, headers)).code == "BAD_REQUEST"

    await gql(client, CHANGE, {"id": (await plans(client))["yearly"]["id"]}, headers)
    cancelled = (
        await gql(
            client, "mutation { cancelPendingSubscription { status } }", headers=headers
        )
    ).ok()
    assert cancelled["cancelPendingSubscription"]["status"] == "CANCELLED"
    assert (await gql(client, PENDING, headers=headers)).ok()[
        "pendingSubscription"
    ] is None


async def test_expired_paid_plan_falls_back_to_free_once(client, ctx):
    headers = await register_and_login(client)
    sub = await subscribe(ctx, EMAIL, "monthly")
    assert (await gql(client, AUTO_RENEW, {"on": False}, headers)).ok()["setAutoRenew"][
        "autoRenew"
    ] is False
    later = sub.current_period_end + timedelta(hours=1)
    assert (await run_expirations(ctx, later))["ended"] == 1
    assert (await run_expirations(ctx, later))["ended"] == 0
    assert (await current(client, headers))["plan"]["code"] == "free"
    async with ctx.session_factory() as session:
        ended = await session.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.type == "subscription_ended")
        )
    assert ended == 1


async def test_auto_renew_goes_past_due_then_expires_after_grace(client, ctx):
    headers = await register_and_login(client)
    sub = await subscribe(ctx, EMAIL, "monthly")
    end = sub.current_period_end
    assert (await run_expirations(ctx, end + timedelta(minutes=5)))["past_due"] == 1
    now_sub = await current(client, headers)
    assert now_sub["status"] == "PAST_DUE" and now_sub["plan"]["code"] == "monthly"
    pending = (await gql(client, PENDING, headers=headers)).ok()["pendingSubscription"]
    assert pending["renewsSubscriptionId"] == str(sub.id)

    assert (await run_expirations(ctx, end + timedelta(days=3, minutes=10)))[
        "grace_ended"
    ] == 1
    assert (await current(client, headers))["plan"]["code"] == "free"


async def test_paying_a_past_due_renewal_reactivates(client, ctx):
    headers = await register_and_login(client)
    sub = await subscribe(ctx, EMAIL, "monthly")
    await run_expirations(ctx, sub.current_period_end + timedelta(minutes=5))
    renewed = await confirm_payment(
        ctx, await pending_payment(ctx, EMAIL, "monthly", renew=True)
    )
    assert renewed.status == SubscriptionStatus.ACTIVE
    assert (await current(client, headers))["status"] == "ACTIVE"


async def test_renewal_reminders_7_3_1_are_sent_once(client, ctx):
    await register_and_login(client)
    sub = await subscribe(ctx, EMAIL, "monthly")
    end = sub.current_period_end
    assert await run_reminders(ctx, end - timedelta(days=10)) == 0
    assert await run_reminders(ctx, end - timedelta(days=6, hours=12)) == 1
    assert await run_reminders(ctx, end - timedelta(days=6)) == 0
    assert await run_reminders(ctx, end - timedelta(days=2, hours=12)) == 1
    assert await run_reminders(ctx, end - timedelta(hours=12)) == 1
    assert await run_reminders(ctx, end - timedelta(hours=6)) == 0
    async with ctx.session_factory() as session:
        days = sorted(
            (
                await session.execute(
                    select(Notification.data["days"].as_integer()).where(
                        Notification.type == "renewal_reminder"
                    )
                )
            )
            .scalars()
            .all()
        )
    assert days == [1, 3, 7]


async def test_database_rejects_a_second_active_subscription(client, ctx):
    await register_and_login(client)
    async with ctx.session_factory() as session:
        user = await user_by_email(session, EMAIL)
        monthly = await plan_by_code(session, "monthly")
        session.add(
            Subscription(
                user_id=user.id, plan_id=monthly.id, status=SubscriptionStatus.ACTIVE
            )
        )
        with pytest.raises(IntegrityError):
            await session.commit()


async def test_concurrent_confirmations_activate_once(client, ctx):
    await register_and_login(client)
    payment_id = await pending_payment(ctx, EMAIL, "monthly")
    gateway_payment = ctx.razorpay.pay(
        (await latest_attempt(ctx, payment_id)).provider_order_id
    )
    results = await asyncio.gather(
        *(verify(ctx, payment_id, gateway_payment) for _ in range(4))
    )
    assert len({r.id for r in results}) == 1
    async with ctx.session_factory() as session:
        user = await user_by_email(session, EMAIL)
        active = await session.scalar(
            select(func.count())
            .select_from(Subscription)
            .where(
                Subscription.user_id == user.id,
                Subscription.status == SubscriptionStatus.ACTIVE,
            )
        )
        invoices = await session.scalar(select(func.count()).select_from(Invoice))
    assert (active, invoices) == (1, 1)


async def test_concurrent_plan_selection_leaves_one_pending(client, ctx):
    await register_and_login(client)

    async def choose(code: str):
        async with ctx.session_factory() as session:
            service = subscription_service(session, ctx)
            user = await user_by_email(session, EMAIL)
            return await service.change_plan(
                user, (await plan_by_code(session, code)).id
            )

    await asyncio.gather(
        *(choose(code) for code in ("monthly", "yearly", "monthly", "yearly"))
    )
    assert len([s for s in await statuses(ctx) if s[1] == "pending"]) == 1


async def test_feature_access_by_plan(client, ctx):
    await register_and_login(client)
    conversation_id = await new_conversation(ctx, EMAIL)
    with pytest.raises(FeatureNotAvailableException) as rag:
        await send_chat(ctx, EMAIL, conversation_id, "hi", use_documents=True)
    assert extensions_for(rag.value)["code"] == "FORBIDDEN"
    assert extensions_for(rag.value)["reason"] == "FEATURE_UNAVAILABLE"

    async def upload(data: bytes):
        async with ctx.session_factory() as session:
            container = services(session, ctx)
            user = await user_by_email(session, EMAIL)
            return await container.documents.upload_bytes(
                user, "a.txt", "text/plain", data
            )

    with pytest.raises(FeatureNotAvailableException):
        await upload(b"hello")
    await subscribe(ctx, EMAIL, "monthly")
    assert (await upload(b"hello")).file_name == "a.txt"

    admin = await make_admin(client, ctx)
    monthly_id = (await plans(client))["monthly"]["id"]
    await update_plan(
        client,
        admin,
        monthly_id,
        {
            "features": {
                "document_upload": True,
                "rag": True,
                "max_documents": 100,
                "max_file_size_mb": 1,
            }
        },
    )
    with pytest.raises(FeatureNotAvailableException) as too_big:
        await upload(b"x" * (1024 * 1024 + 1))
    assert too_big.value.details["max_file_size_mb"] == 1


async def _limit_free(client, ctx, values: dict) -> None:
    admin = await make_admin(client, ctx)
    await update_plan(client, admin, (await plans(client))["free"]["id"], values)


async def test_daily_message_limit_is_rate_limited(client, ctx):
    headers = await register_and_login(client)
    await _limit_free(client, ctx, {"dailyMessageLimit": 2})
    conversation_id = await new_conversation(ctx, EMAIL)
    await send_chat(ctx, EMAIL, conversation_id)
    await send_chat(ctx, EMAIL, conversation_id)
    with pytest.raises(UsageLimitException) as blocked:
        await send_chat(ctx, EMAIL, conversation_id)
    extensions = extensions_for(blocked.value)
    assert (extensions["code"], extensions["reason"]) == (
        "RATE_LIMITED",
        "USAGE_LIMIT_EXCEEDED",
    )
    assert extensions["retryAfter"] > 0 and blocked.value.headers["Retry-After"]
    usage = (
        await gql(
            client, "{ usage { messagesToday timezone resetsAt } }", headers=headers
        )
    ).ok()["usage"]
    assert usage["messagesToday"] == 2 and usage["timezone"]
    history = (
        await gql(client, "{ usageHistory(days: 7) { messageCount } }", headers=headers)
    ).ok()
    assert sum(d["messageCount"] for d in history["usageHistory"]) == 2
    assert (
        await gql(
            client, "{ usageHistory(days: 400) { messageCount } }", headers=headers
        )
    ).code == "VALIDATION_ERROR"


async def test_daily_token_limit_is_rate_limited(client, ctx):
    await register_and_login(client)
    await _limit_free(client, ctx, {"dailyTokenLimit": 500})
    conversation_id = await new_conversation(ctx, EMAIL)
    with pytest.raises(UsageLimitException) as blocked:
        await send_chat(ctx, EMAIL, conversation_id, "x" * 3000)
    assert blocked.value.details["period"] == "day"
    await send_chat(ctx, EMAIL, conversation_id, "short question")
    assert ctx.llm.calls[0]["max_tokens"] <= 500


async def test_concurrent_requests_cannot_bypass_the_daily_limit(client, ctx):
    await register_and_login(client)
    await _limit_free(client, ctx, {"dailyMessageLimit": 3, "dailyTokenLimit": None})
    conversations = [await new_conversation(ctx, EMAIL) for _ in range(8)]
    results = await asyncio.gather(
        *(send_chat(ctx, EMAIL, c) for c in conversations), return_exceptions=True
    )
    assert sum(1 for r in results if isinstance(r, list)) == 3
    assert sum(1 for r in results if isinstance(r, UsageLimitException)) == 5
    async with ctx.session_factory() as session:
        assert (
            await session.scalar(select(func.count()).select_from(UsageReservation))
            == 0
        )
