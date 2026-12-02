import uuid
from datetime import datetime

from sqlalchemy import select

from app.core.redis import get_redis
from app.models import Payment, PaymentAttempt, Plan, Role, Subscription, User
from app.models.enums import PaymentProvider
from app.repositories.misc_repository import AuditLogRepository, NotificationRepository
from app.repositories.payment_repository import (
    BillingProfileRepository,
    InvoiceRepository,
    PaymentAttemptRepository,
    PaymentRepository,
    PaymentWebhookRepository,
    RefundRepository,
)
from app.repositories.plan_repository import PlanRepository
from app.repositories.subscription_repository import SubscriptionRepository
from app.schemas.chat_schema import ConversationCreate, SendMessageRequest
from app.services.cache_service import CacheService
from app.services.chat_service import ReplyEvent, stream_reply
from app.services.container import Infrastructure, ServiceContainer
from app.services.email_service import EmailService
from app.services.generation_control import GenerationControl
from app.services.invoice_service import InvoiceService
from app.services.misc_service import AuditService, NotificationService
from app.services.payment_service import PaymentService
from app.services.rate_limit_service import RateLimitService
from app.services.subscription_service import SubscriptionService
from tests.integration.conftest import register_and_login


def subscription_service(session, ctx) -> SubscriptionService:
    return SubscriptionService(
        session,
        SubscriptionRepository(session),
        PlanRepository(session),
        ctx.payments,
        NotificationService(session, NotificationRepository(session)),
        AuditService(AuditLogRepository(session)),
    )


def payment_service(session, ctx) -> PaymentService:
    return PaymentService(
        session,
        PaymentRepository(session),
        PaymentAttemptRepository(session),
        RefundRepository(session),
        PaymentWebhookRepository(session),
        SubscriptionRepository(session),
        ctx.payments,
        subscription_service(session, ctx),
        InvoiceService(
            session,
            InvoiceRepository(session),
            BillingProfileRepository(session),
            ctx.storage,
        ),
        NotificationService(session, NotificationRepository(session)),
        AuditService(AuditLogRepository(session)),
    )


async def user_by_email(session, email: str) -> User:
    return (await session.execute(select(User).where(User.email == email))).scalar_one()


async def plan_by_code(session, code: str) -> Plan:
    return (await session.execute(select(Plan).where(Plan.code == code))).scalar_one()


async def make_admin(
    client, ctx, email: str = "admin@example.com", role: str = "admin"
) -> dict:
    headers = await register_and_login(client, email)
    async with ctx.session_factory() as session:
        role_row = (
            await session.execute(select(Role).where(Role.name == role))
        ).scalar_one()
        (await user_by_email(session, email)).role_id = role_row.id
        await session.commit()
    return headers


async def make_super_admin(client, ctx, email: str = "root@example.com") -> dict:
    return await make_admin(client, ctx, email, role="super_admin")


async def pending_payment(
    ctx,
    email: str,
    plan_code: str,
    *,
    renew: bool = False,
    provider: PaymentProvider = PaymentProvider.RAZORPAY,
    auto_renew: bool = False,
) -> uuid.UUID:
    async with ctx.session_factory() as session:
        service = payment_service(session, ctx)
        user = await user_by_email(session, email)
        plan_id = None if renew else (await plan_by_code(session, plan_code)).id
        result = await service.checkout(
            user, provider, plan_id=plan_id, auto_renew=auto_renew, idempotency_key=None
        )
        return result.payment.id


async def latest_attempt(ctx, payment_id: uuid.UUID) -> PaymentAttempt:
    async with ctx.session_factory() as session:
        return await PaymentAttemptRepository(session).latest_for_payment(payment_id)


async def verify(ctx, payment_id: uuid.UUID, gateway_payment_id: str) -> Subscription:
    attempt = await latest_attempt(ctx, payment_id)
    async with ctx.session_factory() as session:
        payment = await session.get(Payment, payment_id)
        user = await session.get(User, payment.user_id)
        signature = ctx.razorpay.checkout_signature(
            attempt.provider_order_id, gateway_payment_id
        )
        settled = await payment_service(session, ctx).verify_razorpay(
            user, attempt.provider_order_id, gateway_payment_id, signature
        )
        return await session.get(Subscription, settled.subscription_id)


async def confirm_payment(ctx, payment_id: uuid.UUID) -> Subscription:
    attempt = await latest_attempt(ctx, payment_id)
    return await verify(ctx, payment_id, ctx.razorpay.pay(attempt.provider_order_id))


async def subscribe(ctx, email: str, plan_code: str) -> Subscription:
    return await confirm_payment(ctx, await pending_payment(ctx, email, plan_code))


def services(session, ctx) -> ServiceContainer:
    infra = Infrastructure(
        session_factory=ctx.session_factory,
        cache=CacheService(get_redis()),
        rate_limiter=RateLimitService(get_redis()),
        llm_factory=ctx.llm_factory,
        payment_factory=ctx.payments,
        storage=ctx.storage,
        embedder=lambda: ctx.embedder,
        enqueue_document=ctx.queued.append,
        email=EmailService(),
        generation_control=GenerationControl(get_redis()),
    )
    return ServiceContainer(session, infra)


async def new_conversation(ctx, email: str) -> uuid.UUID:
    async with ctx.session_factory() as session:
        container = services(session, ctx)
        user = await user_by_email(session, email)
        return (await container.chat.create_conversation(user, ConversationCreate())).id


async def send_chat(
    ctx, email: str, conversation_id: uuid.UUID, content: str = "hello", **options
) -> list[ReplyEvent]:
    """Prepare (all plan/limit checks, usage reservation) and stream a reply to completion.
    Raises the service's exception (e.g. UsageLimitException) when a check fails."""
    async with ctx.session_factory() as session:
        container = services(session, ctx)
        user = await user_by_email(session, email)
        prepared = await container.chat.prepare_send(
            user, conversation_id, SendMessageRequest(content=content, **options), None
        )
    return [
        event
        async for event in stream_reply(prepared, ctx.llm_factory, ctx.session_factory)
    ]


async def run_expirations(ctx, now: datetime) -> dict[str, int]:
    async with ctx.session_factory() as session:
        return await subscription_service(session, ctx).process_expirations(now)


async def run_reminders(ctx, now: datetime) -> int:
    async with ctx.session_factory() as session:
        return await subscription_service(session, ctx).send_renewal_reminders(now)


ENTITLEMENTS = """{ entitlements { planCode subscriptionStatus accessEndsAt ragEnabled
  documentUploadEnabled maxFileSizeMb monthlyCostLimit allowedModelIds
  remaining { messagesLeftToday tokensLeftToday tokensLeftThisPeriod costLeftThisPeriod
    requestsPerMinute resetsAt periodResetsAt } } }"""


def cache() -> CacheService:
    return CacheService(get_redis())


async def entitlements(client, headers) -> dict:
    from tests.integration.conftest import gql

    ent = (await gql(client, ENTITLEMENTS, headers=headers)).ok()["entitlements"]
    return {**ent, **ent.pop("remaining")}


async def plan_context(ctx, email: str = "user@example.com"):
    async with ctx.session_factory() as session:
        user = await user_by_email(session, email)
        return user.id, await services(session, ctx).entitlements.plan_context(user.id)


async def process_document(ctx, document_id: uuid.UUID) -> None:
    async with ctx.session_factory() as session:
        container = services(session, ctx)
        await container.document_processor.run_all(document_id, container.embeddings)


async def process_queued(ctx) -> None:
    for document_id in list(ctx.queued):
        await process_document(ctx, document_id)
    ctx.queued.clear()
