"""LLM token counts, estimates and costs. Costs are Decimal throughout (never float).

count_tokens() counts with tiktoken (RAG_TOKENIZER) for chunking; if the encoding can't
be loaded (first use needs a download, e.g. offline), it falls back to an estimate of
~4 characters per token and logs once.
"""

from decimal import Decimal
from functools import lru_cache
from typing import Any, Protocol

from app.core.config import settings
from app.core.logger import get_logger

logger = get_logger(__name__)
MILLION = Decimal(1_000_000)
CHARS_PER_TOKEN = 4


@lru_cache(maxsize=4)
def _encoding(name: str) -> Any | None:
    try:
        import tiktoken

        return tiktoken.get_encoding(name)
    except Exception:
        logger.warning("tokenizer_unavailable_estimating", extra={"encoding": name})
        return None


def tokenizer() -> Any | None:
    return _encoding(settings.RAG_TOKENIZER)


def count_tokens(text: str | None) -> int:
    if not text:
        return 0
    encoding = tokenizer()
    if encoding is None:
        return max(1, round(len(text) / CHARS_PER_TOKEN))
    return len(encoding.encode(text, disallowed_special=()))


def split_by_tokens(text: str, max_tokens: int) -> list[str]:
    encoding = tokenizer()
    if encoding is None:
        size = max_tokens * CHARS_PER_TOKEN
        return [text[i : i + size] for i in range(0, len(text), size)]
    tokens = encoding.encode(text, disallowed_special=())
    return [
        encoding.decode(tokens[i : i + max_tokens])
        for i in range(0, len(tokens), max_tokens)
    ]


def last_tokens(text: str, n: int) -> str:
    encoding = tokenizer()
    if encoding is None:
        return text[-n * CHARS_PER_TOKEN :]
    return encoding.decode(encoding.encode(text, disallowed_special=())[-n:])


class Priced(Protocol):
    @property
    def input_price_per_million(self) -> Decimal: ...
    @property
    def output_price_per_million(self) -> Decimal: ...


def estimate_tokens(text: str | None) -> int:
    """Conservative token estimate (~3 characters per token) without a provider round-trip.

    Only used for budgeting (reservations, context fitting); billing uses the token counts
    the provider returns.
    """
    if not text:
        return 0
    return len(text) // 3 + 1


def compute_cost(model: Priced, input_tokens: int, output_tokens: int) -> Decimal:
    return (
        Decimal(input_tokens) * model.input_price_per_million
        + Decimal(output_tokens) * model.output_price_per_million
    ) / MILLION


def affordable_output_tokens(model: Priced, budget: Decimal) -> int | None:
    per_token = model.output_price_per_million / MILLION
    if per_token <= 0:
        return None
    return max(int(budget / per_token), 0)
