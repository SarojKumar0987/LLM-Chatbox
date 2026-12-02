"""Provider-neutral chat types and the BaseProvider strategy interface.

Each provider (OpenAI, Gemini, Claude) implements BaseProvider with its official
async SDK; LLMProviderFactory picks the implementation by the provider name
stored in llm_providers.name.
"""

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Literal


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["user", "assistant"]
    content: str


@dataclass(frozen=True)
class ChatRequest:
    model: str
    messages: list[ChatMessage]
    max_tokens: int
    system: str | None = None
    temperature: float | None = None
    settings: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class TextDelta:
    text: str


@dataclass(frozen=True)
class StreamEnd:
    input_tokens: int
    output_tokens: int
    finish_reason: str | None
    served_model: str | None = None


StreamEvent = TextDelta | StreamEnd


def map_finish_reason(mapping: dict[str, str], reason: str | None) -> str | None:
    if reason is None:
        return None
    return mapping.get(reason, reason)


@dataclass(frozen=True)
class ChatResult:
    text: str
    input_tokens: int
    output_tokens: int
    finish_reason: str | None


class BaseProvider(ABC):
    name: str

    @abstractmethod
    def stream(self, request: ChatRequest) -> AsyncIterator[StreamEvent]:
        """Yields TextDelta events, then exactly one StreamEnd.

        Raises AppException subclasses (RateLimitException, BadGatewayException, GatewayTimeoutException).
        """

    async def complete(self, request: ChatRequest) -> ChatResult:
        parts: list[str] = []
        end: StreamEnd | None = None
        async for event in self.stream(request):
            if isinstance(event, TextDelta):
                parts.append(event.text)
            else:
                end = event
        return ChatResult(
            text="".join(parts),
            input_tokens=end.input_tokens if end else 0,
            output_tokens=end.output_tokens if end else 0,
            finish_reason=end.finish_reason if end else None,
        )
