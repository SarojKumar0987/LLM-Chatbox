from app.core.config import Settings, settings
from app.integrations.payments.base import BasePaymentGateway
from app.models.enums import PaymentProvider
from app.responses.exceptions import ServiceUnavailableException


class PaymentGatewayFactory:
    def __init__(self, config: Settings = settings):
        self.config = config
        self._gateways: dict[PaymentProvider, BasePaymentGateway] = {}

    def register(self, gateway: BasePaymentGateway) -> None:
        self._gateways[gateway.provider] = gateway

    def get(self, provider: PaymentProvider) -> BasePaymentGateway:
        if provider not in self._gateways:
            self._gateways[provider] = self._build(provider)
        return self._gateways[provider]

    def _build(self, provider: PaymentProvider) -> BasePaymentGateway:
        c = self.config
        if provider == PaymentProvider.RAZORPAY:
            if not (c.RAZORPAY_KEY_ID and c.RAZORPAY_KEY_SECRET):
                raise ServiceUnavailableException("Razorpay is not configured")
            from app.integrations.payments.razorpay_gateway import RazorpayGateway

            return RazorpayGateway(
                c.RAZORPAY_KEY_ID,
                c.RAZORPAY_KEY_SECRET,
                c.RAZORPAY_WEBHOOK_SECRET,
                timeout=c.PAYMENT_TIMEOUT_SECONDS,
                methods=c.payment_methods,
            )
        if provider == PaymentProvider.STRIPE:
            if not c.STRIPE_SECRET_KEY:
                raise ServiceUnavailableException("Stripe is not configured")
            from app.integrations.payments.stripe_gateway import StripeGateway

            return StripeGateway(
                c.STRIPE_SECRET_KEY,
                c.STRIPE_WEBHOOK_SECRET,
                success_url=f"{c.FRONTEND_URL}/billing/success?session_id={{CHECKOUT_SESSION_ID}}",
                cancel_url=f"{c.FRONTEND_URL}/billing/cancel",
                timeout=c.PAYMENT_TIMEOUT_SECONDS,
            )
        raise ServiceUnavailableException(f"Unknown payment provider '{provider}'")


payment_factory = PaymentGatewayFactory()
