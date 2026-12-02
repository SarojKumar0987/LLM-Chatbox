from dataclasses import dataclass

from app.integrations.llm.base import ChatMessage
from app.responses.exceptions import BadRequestException
from app.utils.token_utils import estimate_tokens

PER_MESSAGE_OVERHEAD = 4


def merge_consecutive(messages: list[ChatMessage]) -> list[ChatMessage]:
    merged: list[ChatMessage] = []
    for m in messages:
        if merged and merged[-1].role == m.role:
            merged[-1] = ChatMessage(
                role=m.role, content=f"{merged[-1].content}\n\n{m.content}"
            )
        else:
            merged.append(m)
    return merged


@dataclass(frozen=True)
class FittedContext:
    messages: list[ChatMessage]
    input_tokens: int
    max_tokens: int
    dropped: int


def fit_context(
    history: list[ChatMessage],
    system: str | None,
    *,
    context_window: int,
    max_tokens: int,
    margin: int,
    min_output_tokens: int = 256,
) -> FittedContext:
    """Keeps the newest messages that fit; never drops the last (current) user message.

    Output room is capped at a quarter of the window while choosing history, then the
    final max_tokens is whatever the window leaves (up to the requested max).
    """
    if not history:
        raise BadRequestException("Nothing to send")
    system_tokens = estimate_tokens(system)
    output_room = max(min(max_tokens, context_window // 4), min_output_tokens)
    budget = context_window - margin - system_tokens - output_room

    costs = [estimate_tokens(m.content) + PER_MESSAGE_OVERHEAD for m in history]
    if costs[-1] > budget:
        raise BadRequestException(
            "This message is too long for the selected model's context window",
            {"estimated_tokens": costs[-1], "available_tokens": max(budget, 0)},
        )
    kept = 0
    used = 0
    for cost in reversed(costs):
        if used + cost > budget:
            break
        used += cost
        kept += 1
    messages = history[-kept:]
    while messages and messages[0].role != "user":
        used -= costs[len(history) - len(messages)]
        messages = messages[1:]

    input_tokens = system_tokens + used
    final_max = min(max_tokens, context_window - margin - input_tokens)
    return FittedContext(
        merge_consecutive(messages),
        input_tokens,
        max(final_max, min_output_tokens),
        len(history) - len(messages),
    )
