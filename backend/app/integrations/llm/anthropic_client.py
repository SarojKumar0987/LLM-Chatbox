from collections.abc import AsyncIterator
from typing import Any

import anthropic

from app.integrations.llm.base import (
    BaseProvider,
    ChatRequest,
    StreamEnd,
    StreamEvent,
    TextDelta,
    map_finish_reason,
)
from app.responses.exceptions import (
    BadGatewayException,
    GatewayTimeoutException,
    RateLimitException,
)

_FALLBACK_BETA = "server-side-fallback-2026-07-01"

_FINISH_REASONS = {
    "end_turn": "stop",
    "stop_sequence": "stop",
    "max_tokens": "length",
    "refusal": "refusal",
}


def build_params(request: ChatRequest) -> dict[str, Any]:
    """Messages API parameters for a request. Model behaviour comes from llm_models.settings:

    - "fallbacks": "default" or a list of {"model": ...}: server-side refusal fallbacks
    - "effort": "low" | "medium" | "high" | "xhigh" | "max"
    """
    params: dict[str, Any] = {
        "model": request.model,
        "max_tokens": request.max_tokens,
        "messages": [{"role": m.role, "content": m.content} for m in request.messages],
    }
    if request.system:
        params["system"] = request.system
    if request.temperature is not None:
        params["temperature"] = request.temperature
    if effort := request.settings.get("effort"):
        params["output_config"] = {"effort": effort}
    if fallbacks := request.settings.get("fallbacks"):
        params["betas"] = [_FALLBACK_BETA]
        params["fallbacks"] = fallbacks
    return params


class AnthropicProvider(BaseProvider):
    name = "anthropic"

    def __init__(self, api_key: str, timeout: float, max_retries: int):
        self.client = anthropic.AsyncAnthropic(
            api_key=api_key, timeout=timeout, max_retries=max_retries
        )

    async def stream(self, request: ChatRequest) -> AsyncIterator[StreamEvent]:
        try:
            async with self.client.beta.messages.stream(
                **build_params(request)
            ) as stream:
                async for text in stream.text_stream:
                    yield TextDelta(text)
                final = await stream.get_final_message()
        except anthropic.RateLimitError as exc:
            retry_after = int(exc.response.headers.get("retry-after", "30"))
            raise RateLimitException(retry_after=retry_after) from exc
        except anthropic.APIStatusError as exc:
            raise BadGatewayException(f"Claude API error ({exc.status_code})") from exc
        except anthropic.APITimeoutError as exc:
            raise GatewayTimeoutException("The Claude API timed out") from exc
        except anthropic.APIConnectionError as exc:
            raise BadGatewayException("Could not reach the Claude API") from exc

        yield StreamEnd(
            input_tokens=final.usage.input_tokens,
            output_tokens=final.usage.output_tokens,
            finish_reason=map_finish_reason(_FINISH_REASONS, final.stop_reason),
            served_model=final.model,
        )
