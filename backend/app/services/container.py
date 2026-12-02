"""Builds services from one database session. Used by the GraphQL context and the remaining HTTP
endpoints, so the wiring lives in one place."""

from collections.abc import Callable
from dataclasses import dataclass
from functools import cached_property

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.integrations.embeddings.base import EmbeddingProvider
from app.integrations.llm.factory import LLMProviderFactory
from app.integrations.payments.factory import PaymentGatewayFactory
from app.integrations.storage.base import FileStorage
from app.repositories.analytics_repository import AnalyticsRepository
from app.repositories.audit_log_repository import APILogRepository, AuditLogRepository
from app.repositories.conversation_document_repository import (
    ConversationDocumentRepository,
)
from app.repositories.conversation_repository import (
    ConversationRepository,
    MessageRepository,
)
from app.repositories.daily_usage_repository import DailyUsageRepository
from app.repositories.document_chunk_repository import DocumentChunkRepository
from app.repositories.document_repository import DocumentRepository
from app.repositories.feedback_repository import FeedbackRepository
from app.repositories.llm_repository import LLMModelRepository, LLMProviderRepository
from app.repositories.message_source_repository import MessageSourceRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.payment_repository import (
    BillingProfileRepository,
    InvoiceRepository,
    PaymentAttemptRepository,
    PaymentRepository,
    PaymentWebhookRepository,
    RefundRepository,
)
from app.repositories.permission_repository import PermissionRepository
from app.repositories.plan_repository import PlanRepository
from app.repositories.role_repository import RoleRepository
from app.repositories.subscription_repository import SubscriptionRepository
from app.repositories.token_repository import (
    PasswordResetTokenRepository,
    RefreshTokenRepository,
)
from app.repositories.token_usage_repository import TokenUsageRepository
from app.repositories.user_repository import UserIdentityRepository, UserRepository
from app.services.audit_service import AuditService, LogService
from app.services.auth_service import AuthService
from app.services.cache_service import CacheService
from app.services.chat_service import ChatService
from app.services.document_service import (
    DocumentMaintenance,
    DocumentProcessor,
    DocumentService,
    Enqueue,
)
from app.services.email_service import EmailService
from app.services.entitlement_service import EntitlementService
from app.services.feedback_service import FeedbackService
from app.services.generation_control import GenerationControl
from app.services.google_auth_service import GoogleAuthService, GoogleTokenVerifier
from app.services.invoice_service import InvoiceService
from app.services.llm_admin_service import LLMAdminService
from app.services.model_catalog import ModelCatalog
from app.services.notification_service import NotificationService
from app.services.payment_service import PaymentService
from app.services.permission_service import PermissionService
from app.services.plan_service import PlanService
from app.services.rag.embedding_service import EmbeddingService
from app.services.rag.rag_service import RagService
from app.services.rag.retrieval_service import RetrievalService
from app.services.rag.vector_store import VectorStore
from app.services.rate_limit_service import RateLimitService
from app.services.role_service import RoleService
from app.services.stats_service import StatsService
from app.services.storage_service import StorageService
from app.services.subscription_service import SubscriptionService
from app.services.token_reservation_service import TokenReservationService
from app.services.usage_limit_service import UsageLimitService
from app.services.usage_service import UsageService, UsageServices, build_usage_services
from app.services.user_service import UserService


@dataclass(frozen=True)
class Infrastructure:
    session_factory: async_sessionmaker[AsyncSession]
    cache: CacheService
    rate_limiter: RateLimitService
    llm_factory: LLMProviderFactory
    payment_factory: PaymentGatewayFactory
    storage: FileStorage
    embedder: Callable[[], EmbeddingProvider]
    enqueue_document: Enqueue
    email: EmailService
    generation_control: GenerationControl
    google_verifier: GoogleTokenVerifier | None = None


class ServiceContainer:
    def __init__(self, session: AsyncSession, infra: Infrastructure):
        self.session = session
        self.infra = infra

    @cached_property
    def audit(self) -> AuditService:
        return AuditService(AuditLogRepository(self.session))

    @cached_property
    def notifications(self) -> NotificationService:
        return NotificationService(
            self.session, NotificationRepository(self.session), self.audit
        )

    @cached_property
    def logs(self) -> LogService:
        return LogService(
            AuditLogRepository(self.session), APILogRepository(self.session)
        )

    @cached_property
    def permissions(self) -> PermissionService:
        return PermissionService(
            RoleRepository(self.session),
            PermissionRepository(self.session),
            self.infra.cache,
        )

    @cached_property
    def auth(self) -> AuthService:
        s = self.session
        return AuthService(
            s,
            UserRepository(s),
            RoleRepository(s),
            RefreshTokenRepository(s),
            PasswordResetTokenRepository(s),
            PlanRepository(s),
            SubscriptionRepository(s),
        )

    @cached_property
    def google_auth(self) -> GoogleAuthService:
        s = self.session
        return GoogleAuthService(
            s,
            self.auth,
            UserRepository(s),
            UserIdentityRepository(s),
            self.audit,
            self.infra.google_verifier,
            self.infra.cache.redis,
        )

    @cached_property
    def users(self) -> UserService:
        s = self.session
        return UserService(
            s,
            UserRepository(s),
            RoleRepository(s),
            self.permissions,
            self.audit,
            RefreshTokenRepository(s),
        )

    @cached_property
    def roles(self) -> RoleService:
        s = self.session
        return RoleService(
            s, RoleRepository(s), PermissionRepository(s), self.permissions, self.audit
        )

    @cached_property
    def _usage(self) -> UsageServices:
        return build_usage_services(
            self.session, self.infra.cache.redis, self.infra.cache
        )

    @property
    def entitlements(self) -> EntitlementService:
        return self._usage.entitlements

    @property
    def usage_limits(self) -> UsageLimitService:
        return self._usage.limits

    @property
    def reservations(self) -> TokenReservationService:
        return self._usage.reservations

    @property
    def usage(self) -> UsageService:
        return self._usage.usage

    @cached_property
    def chat(self) -> ChatService:
        s = self.session
        return ChatService(
            s,
            ConversationRepository(s),
            MessageRepository(s),
            LLMModelRepository(s),
            self.entitlements,
            self.reservations,
            self.rag,
            self.infra.generation_control,
        )

    @cached_property
    def feedback(self) -> FeedbackService:
        return FeedbackService(
            self.session,
            FeedbackRepository(self.session),
            MessageRepository(self.session),
        )

    def embeddings(self) -> EmbeddingService:
        return EmbeddingService(self.infra.embedder())

    def retrieval(self) -> RetrievalService:
        return RetrievalService(
            self.embeddings(), VectorStore(DocumentChunkRepository(self.session))
        )

    @cached_property
    def rag(self) -> RagService:
        s = self.session
        return RagService(
            self.entitlements,
            DocumentRepository(s),
            ConversationDocumentRepository(s),
            self.retrieval,
            MessageSourceRepository(s),
        )

    @cached_property
    def documents(self) -> DocumentService:
        s = self.session
        return DocumentService(
            s,
            DocumentRepository(s),
            DocumentChunkRepository(s),
            ConversationDocumentRepository(s),
            ConversationRepository(s),
            StorageService(self.infra.storage),
            self.entitlements,
            self.reservations,
            self.usage,
            self.embeddings,
            self.infra.enqueue_document,
        )

    @cached_property
    def document_processor(self) -> DocumentProcessor:
        return DocumentProcessor(self.documents)

    @cached_property
    def document_maintenance(self) -> DocumentMaintenance:
        return DocumentMaintenance(self.documents)

    @cached_property
    def plans(self) -> PlanService:
        s = self.session
        return PlanService(
            s,
            PlanRepository(s),
            LLMModelRepository(s),
            LLMProviderRepository(s),
            self.infra.cache,
            self.audit,
        )

    @cached_property
    def subscriptions(self) -> SubscriptionService:
        s = self.session
        return SubscriptionService(
            s,
            SubscriptionRepository(s),
            PlanRepository(s),
            self.infra.payment_factory,
            self.notifications,
            self.audit,
        )

    @cached_property
    def invoices(self) -> InvoiceService:
        s = self.session
        return InvoiceService(
            s, InvoiceRepository(s), BillingProfileRepository(s), self.infra.storage
        )

    @cached_property
    def payments(self) -> PaymentService:
        s = self.session
        return PaymentService(
            s,
            PaymentRepository(s),
            PaymentAttemptRepository(s),
            RefundRepository(s),
            PaymentWebhookRepository(s),
            SubscriptionRepository(s),
            self.infra.payment_factory,
            self.subscriptions,
            self.invoices,
            self.notifications,
            self.audit,
            self.infra.email,
        )

    @cached_property
    def llm_models(self) -> LLMModelRepository:
        return LLMModelRepository(self.session)

    @cached_property
    def llm_admin(self) -> LLMAdminService:
        s = self.session
        return LLMAdminService(
            s,
            LLMModelRepository(s),
            LLMProviderRepository(s),
            self.infra.llm_factory,
            self.audit,
        )

    @cached_property
    def catalog(self) -> ModelCatalog:
        return ModelCatalog(self.llm_models, self.infra.cache)

    @cached_property
    def stats(self) -> StatsService:
        return StatsService(
            self.infra.cache,
            TokenUsageRepository(self.session),
            DailyUsageRepository(self.session),
            AnalyticsRepository(self.session),
        )
