"""Aggregate queries for the admin dashboard. Each figure is one grouped query (no
per-row loading); money stays per currency."""

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import ColumnElement, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    APILog,
    Conversation,
    LLMModel,
    LLMProvider,
    Message,
    Payment,
    Plan,
    Refund,
    Subscription,
    TokenUsage,
    User,
)
from app.models.enums import (
    MessageStatus,
    PaymentStatus,
    RefundStatus,
    SubscriptionStatus,
)
from app.repositories.subscription_repository import CURRENT_STATUSES
from app.schemas.admin_schema import (
    ApiStats,
    ChatCounts,
    PlanCount,
    ProviderUsage,
    Revenue,
    SubscriptionCounts,
    TokenTotals,
    UserCounts,
)

PAID_STATUSES = (
    PaymentStatus.SUCCESS,
    PaymentStatus.PARTIALLY_REFUNDED,
    PaymentStatus.REFUNDED,
)


def _count_if(condition) -> ColumnElement[Any]:
    return func.coalesce(func.sum(case((condition, 1), else_=0)), 0)


class AnalyticsRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def users(self, since: datetime, until: datetime) -> UserCounts:
        row = (
            await self.session.execute(
                select(
                    func.count(),
                    _count_if(User.is_active),
                    _count_if(User.is_verified),
                    _count_if((User.created_at >= since) & (User.created_at < until)),
                    _count_if(
                        (User.last_login_at >= since) & (User.last_login_at < until)
                    ),
                ).select_from(User)
            )
        ).one()
        return UserCounts(
            total=row[0],
            active=row[1],
            verified=row[2],
            new=row[3],
            active_in_period=row[4],
        )

    async def subscriptions(
        self, since: datetime, until: datetime
    ) -> SubscriptionCounts:
        current = Subscription.status.in_(CURRENT_STATUSES)
        paid = Subscription.current_period_end.is_not(None)
        row = (
            await self.session.execute(
                select(
                    _count_if(current & paid),
                    _count_if(current & ~paid),
                    _count_if(Subscription.status == SubscriptionStatus.PENDING),
                    _count_if(
                        paid
                        & (Subscription.current_period_start >= since)
                        & (Subscription.current_period_start < until)
                    ),
                ).select_from(Subscription)
            )
        ).one()
        by_plan = (
            await self.session.execute(
                select(Plan.code, func.count())
                .join(Subscription, Subscription.plan_id == Plan.id)
                .where(current)
                .group_by(Plan.code)
                .order_by(func.count().desc(), Plan.code)
            )
        ).all()
        return SubscriptionCounts(
            active_paid=row[0],
            active_free=row[1],
            pending=row[2],
            new_paid=row[3],
            by_plan=[PlanCount(plan_code=code, count=n) for code, n in by_plan],
        )

    async def revenue(self, since: datetime, until: datetime) -> list[Revenue]:
        paid_at = func.coalesce(Payment.paid_at, Payment.created_at)
        gross = (
            await self.session.execute(
                select(Payment.currency, func.sum(Payment.amount), func.count())
                .where(
                    Payment.status.in_(PAID_STATUSES), paid_at >= since, paid_at < until
                )
                .group_by(Payment.currency)
            )
        ).all()
        processed_at = func.coalesce(Refund.processed_at, Refund.created_at)
        refunded = dict(
            (
                await self.session.execute(
                    select(Refund.currency, func.sum(Refund.amount))
                    .where(
                        Refund.status == RefundStatus.PROCESSED,
                        processed_at >= since,
                        processed_at < until,
                    )
                    .group_by(Refund.currency)
                )
            ).all()
        )
        currencies = sorted({c for c, _, _ in gross} | set(refunded))
        by_currency = {c: (Decimal(total), n) for c, total, n in gross}
        result = []
        for currency in currencies:
            total, count = by_currency.get(currency, (Decimal(0), 0))
            back = Decimal(refunded.get(currency) or 0)
            result.append(
                Revenue(
                    currency=currency,
                    gross=total,
                    refunded=back,
                    net=total - back,
                    payments=count,
                )
            )
        return result

    async def chat(self, since: datetime, until: datetime) -> ChatCounts:
        conversations = (
            await self.session.execute(
                select(
                    func.count(),
                    _count_if(
                        (Conversation.created_at >= since)
                        & (Conversation.created_at < until)
                    ),
                )
                .select_from(Conversation)
                .where(Conversation.deleted_at.is_(None))
            )
        ).one()
        messages = (
            await self.session.execute(
                select(
                    func.count(), _count_if(Message.status == MessageStatus.FAILED)
                ).where(Message.created_at >= since, Message.created_at < until)
            )
        ).one()
        return ChatCounts(
            conversations=conversations[0],
            new_conversations=conversations[1],
            messages=messages[0],
            failed_messages=messages[1],
        )

    async def usage(
        self, since: datetime, until: datetime
    ) -> tuple[TokenTotals, list[ProviderUsage]]:
        period = (TokenUsage.created_at >= since, TokenUsage.created_at < until)
        row = (
            await self.session.execute(
                select(
                    func.coalesce(func.sum(TokenUsage.input_tokens), 0),
                    func.coalesce(func.sum(TokenUsage.output_tokens), 0),
                    func.coalesce(func.sum(TokenUsage.total_tokens), 0),
                    func.coalesce(func.sum(TokenUsage.cost), 0),
                    func.count(),
                ).where(*period)
            )
        ).one()
        provider = func.coalesce(LLMProvider.name, "unknown")
        rows = (
            await self.session.execute(
                select(
                    provider,
                    func.count(),
                    func.coalesce(func.sum(TokenUsage.input_tokens), 0),
                    func.coalesce(func.sum(TokenUsage.output_tokens), 0),
                    func.coalesce(func.sum(TokenUsage.cost), 0),
                )
                .select_from(TokenUsage)
                .outerjoin(LLMModel, LLMModel.id == TokenUsage.model_id)
                .outerjoin(LLMProvider, LLMProvider.id == LLMModel.provider_id)
                .where(*period)
                .group_by(provider)
                .order_by(func.sum(TokenUsage.cost).desc(), provider)
            )
        ).all()
        totals = TokenTotals(
            input_tokens=row[0],
            output_tokens=row[1],
            total_tokens=row[2],
            cost=Decimal(row[3]),
            llm_calls=row[4],
        )
        return totals, [
            ProviderUsage(
                provider=name,
                llm_calls=calls,
                input_tokens=inp,
                output_tokens=out,
                cost=Decimal(cost),
            )
            for name, calls, inp, out, cost in rows
        ]

    async def api(self, since: datetime, until: datetime) -> ApiStats:
        row = (
            await self.session.execute(
                select(
                    func.count(),
                    _count_if((APILog.status_code >= 400) & (APILog.status_code < 500)),
                    _count_if(APILog.status_code >= 500),
                    func.avg(APILog.duration_ms),
                    _count_if(APILog.path.like("/graphql%")),
                ).where(APILog.created_at >= since, APILog.created_at < until)
            )
        ).one()
        return ApiStats(
            requests=row[0],
            client_errors=row[1],
            server_errors=row[2],
            average_duration_ms=round(float(row[3]), 1) if row[3] is not None else None,
            graphql_requests=row[4],
        )
