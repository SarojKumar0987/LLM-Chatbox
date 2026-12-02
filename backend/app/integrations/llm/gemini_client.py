from collections.abc import AsyncIterator

import httpx
from google import genai
from google.genai import errors, types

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

_FINISH_REASONS = {
    "STOP": "stop",
    "MAX_TOKENS": "length",
    "SAFETY": "refusal",
    "PROHIBITED_CONTENT": "refusal",
}


class GeminiProvider(BaseProvider):
    name = "gemini"

    def __init__(self, api_key: str, timeout: float, max_retries: int):
        self.client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=int(timeout * 1000),
                retry_options=types.HttpRetryOptions(attempts=max_retries + 1),
            ),
        )

    async def stream(self, request: ChatRequest) -> AsyncIterator[StreamEvent]:
        contents = [
            types.Content(
                role="model" if m.role == "assistant" else "user",
                parts=[types.Part(text=m.content)],
            )
            for m in request.messages
        ]
        config = types.GenerateContentConfig(
            system_instruction=request.system,
            max_output_tokens=request.max_tokens,
            temperature=request.temperature,
        )

        input_tokens = output_tokens = 0
        finish_reason = None
        try:
            stream = await self.client.aio.models.generate_content_stream(
                model=request.model, contents=contents, config=config
            )
            async for chunk in stream:
                if chunk.text:
                    yield TextDelta(chunk.text)
                if chunk.candidates and chunk.candidates[0].finish_reason:
                    finish_reason = str(chunk.candidates[0].finish_reason.name)
                if chunk.usage_metadata:
                    input_tokens = chunk.usage_metadata.prompt_token_count or 0
                    output_tokens = (
                        chunk.usage_metadata.candidates_token_count or 0
                    ) + (chunk.usage_metadata.thoughts_token_count or 0)
        except errors.APIError as exc:
            if exc.code == 429:
                raise RateLimitException(retry_after=30) from exc
            raise BadGatewayException(f"Gemini API error ({exc.code})") from exc
        except (TimeoutError, httpx.TimeoutException) as exc:
            raise GatewayTimeoutException("The Gemini API timed out") from exc

        yield StreamEnd(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            finish_reason=map_finish_reason(_FINISH_REASONS, finish_reason),
            served_model=request.model,
        )
