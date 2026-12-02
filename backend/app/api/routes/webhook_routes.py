"""Payment gateway webhooks. These stay plain HTTP: the gateways POST signed JSON to these
registered URLs, and the signature is verified over the exact raw request body."""

from fastapi import APIRouter, Request
from pydantic import BaseModel

from app.api.dependencies import ServicesDep
from app.core.logger import get_logger
from app.core.metrics import WEBHOOKS
from app.models.enums import PaymentProvider

router = APIRouter(prefix="/webhooks", tags=["webhooks"])
logger = get_logger(__name__)


class WebhookAck(BaseModel):
    message: str


async def _handle(
    provider: PaymentProvider, request: Request, services: ServicesDep
) -> WebhookAck:
    body = await request.body()
    headers = {k.lower(): v for k, v in request.headers.items()}
    try:
        result = await services.payments.handle_webhook(provider, body, headers)
    except Exception:
        WEBHOOKS.labels(provider.value, "rejected").inc()
        raise
    WEBHOOKS.labels(provider.value, result).inc()
    logger.info("webhook_handled", extra={"provider": provider.value, "result": result})
    return WebhookAck(message=result)


@router.post("/razorpay", response_model=WebhookAck)
async def razorpay_webhook(request: Request, services: ServicesDep) -> WebhookAck:
    return await _handle(PaymentProvider.RAZORPAY, request, services)


@router.post("/stripe", response_model=WebhookAck)
async def stripe_webhook(request: Request, services: ServicesDep) -> WebhookAck:
    return await _handle(PaymentProvider.STRIPE, request, services)
