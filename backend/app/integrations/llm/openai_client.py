from collections.abc import AsyncIterator
from typing import Any

import openai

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

_FINISH_REASONS = {"stop": "stop", "length": "length", "content_filter": "refusal"}


class OpenAIProvider(BaseProvider):
    name = "openai"

    def __init__(self, api_key: str, timeout: float, max_retries: int):
        self.client = openai.AsyncOpenAI(
            api_key=api_key, timeout=timeout, max_retries=max_retries
        )

    async def stream(self, request: ChatRequest) -> AsyncIterator[StreamEvent]:
        payload = (
            [{"role": "system", "content": request.system}] if request.system else []
        )
        payload += [{"role": m.role, "content": m.content} for m in request.messages]
        params: dict[str, Any] = {
            "model": request.model,
            "messages": payload,
            "max_completion_tokens": request.max_tokens,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if request.temperature is not None:
            params["temperature"] = request.temperature
        if effort := request.settings.get("reasoning_effort"):
            params["reasoning_effort"] = effort

        input_tokens = output_tokens = 0
        finish_reason = None
        try:
            stream = await self.client.chat.completions.create(**params)
            async for chunk in stream:
                if chunk.choices:
                    choice = chunk.choices[0]
                    if choice.delta and choice.delta.content:
                        yield TextDelta(choice.delta.content)
                    if choice.finish_reason:
                        finish_reason = choice.finish_reason
                if chunk.usage:
                    input_tokens = chunk.usage.prompt_tokens
                    output_tokens = chunk.usage.completion_tokens
        except openai.RateLimitError as exc:
            raise RateLimitException(
                retry_after=int(exc.response.headers.get("retry-after", "30"))
            ) from exc
        except openai.APIStatusError as exc:
            raise BadGatewayException(f"OpenAI API error ({exc.status_code})") from exc
        except openai.APITimeoutError as exc:
            raise GatewayTimeoutException("The OpenAI API timed out") from exc
        except openai.APIConnectionError as exc:
            raise BadGatewayException("Could not reach the OpenAI API") from exc

        yield StreamEnd(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            finish_reason=map_finish_reason(_FINISH_REASONS, finish_reason),
            served_model=request.model,
        )
