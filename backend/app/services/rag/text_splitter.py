"""Structure-aware chunking by tokens (default 800 per chunk, 150 overlapping), counted
with tiktoken (see utils/token_utils.py).

Text is first cut into units that follow the document's structure: Markdown/DOCX
headings start a new section, then paragraphs, then sentences, then token slices only
when a sentence alone exceeds the chunk size. Units are packed into chunks without
crossing a section, and each new chunk repeats the last ~overlap tokens of the previous
one. Every chunk keeps its page range and section heading, and never exceeds the size.
"""

import re
from dataclasses import dataclass, field
from typing import Any

from app.core.config import settings
from app.services.rag.document_loader import PageText
from app.utils.token_utils import count_tokens, last_tokens, split_by_tokens

SEPARATOR = "\n\n"
_HEADING = re.compile(r"^(#{1,6})\s+(.+)$")
_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(\[])")

__all__ = ["TextChunk", "TextSplitter", "count_tokens"]


@dataclass(frozen=True)
class Unit:
    text: str
    page: int | None
    heading: str | None
    tokens: int


@dataclass
class TextChunk:
    index: int
    content: str
    token_count: int
    page_start: int | None
    page_end: int | None
    metadata: dict[str, Any] = field(default_factory=dict)


class TextSplitter:
    def __init__(
        self,
        chunk_tokens: int | None = None,
        overlap_tokens: int | None = None,
    ):
        self.chunk_tokens = chunk_tokens or settings.RAG_CHUNK_SIZE
        self.overlap_tokens = (
            settings.RAG_CHUNK_OVERLAP if overlap_tokens is None else overlap_tokens
        )
        if self.chunk_tokens < 50:
            raise ValueError("chunk size must be at least 50 tokens")
        if not 0 <= self.overlap_tokens < self.chunk_tokens:
            raise ValueError("overlap must be smaller than the chunk size")
        self._separator_tokens = count_tokens(SEPARATOR)

    def _pieces(self, text: str) -> list[str]:
        if count_tokens(text) <= self.chunk_tokens:
            return [text]
        pieces: list[str] = []
        current = ""
        for sentence in _SENTENCE.split(text):
            if count_tokens(sentence) > self.chunk_tokens:
                if current:
                    pieces.append(current)
                    current = ""
                pieces.extend(split_by_tokens(sentence, self.chunk_tokens))
                continue
            candidate = f"{current} {sentence}".strip()
            if count_tokens(candidate) > self.chunk_tokens:
                pieces.append(current)
                current = sentence
            else:
                current = candidate
        if current:
            pieces.append(current)
        return [p for p in pieces if p.strip()]

    def units(self, pages: list[PageText]) -> list[Unit]:
        result: list[Unit] = []
        heading: str | None = None
        for page in pages:
            for paragraph in re.split(r"\n\s*\n", page.text):
                paragraph = paragraph.strip()
                if not paragraph:
                    continue
                match = _HEADING.match(paragraph.split("\n", 1)[0])
                if match:
                    heading = match.group(2).strip()[:200]
                for piece in self._pieces(paragraph):
                    result.append(
                        Unit(piece, page.number, heading, count_tokens(piece))
                    )
        return result

    def _grown(self, size: int, units: list[Unit], unit: Unit) -> int:
        return size + (self._separator_tokens if units else 0) + unit.tokens

    def split(self, pages: list[PageText]) -> list[TextChunk]:
        chunks: list[TextChunk] = []
        current: list[Unit] = []
        size = 0

        def flush() -> None:
            content = SEPARATOR.join(u.text for u in current).strip()
            if not content:
                return
            numbers = [u.page for u in current if u.page is not None]
            metadata: dict[str, Any] = {}
            if current[0].heading:
                metadata["heading"] = current[0].heading
            chunks.append(
                TextChunk(
                    index=len(chunks),
                    content=content,
                    token_count=count_tokens(content),
                    page_start=min(numbers) if numbers else None,
                    page_end=max(numbers) if numbers else None,
                    metadata=metadata,
                )
            )

        for unit in self.units(pages):
            new_section = bool(current) and unit.heading != current[-1].heading
            if current and (
                new_section or self._grown(size, current, unit) > self.chunk_tokens
            ):
                flush()
                current = [] if new_section else self._overlap(current)
                size = sum(u.tokens for u in current) + self._separator_tokens * max(
                    len(current) - 1, 0
                )
                if current and self._grown(size, current, unit) > self.chunk_tokens:
                    current, size = [], 0
            size = self._grown(size, current, unit)
            current.append(unit)
        if current:
            flush()
        return chunks

    def _overlap(self, units: list[Unit]) -> list[Unit]:
        """The trailing units (up to overlap_tokens) to repeat at the next chunk's start;
        when the last unit alone is longer, its last overlap_tokens tokens."""
        if not self.overlap_tokens:
            return []
        kept: list[Unit] = []
        total = 0
        for unit in reversed(units):
            extra = unit.tokens + (self._separator_tokens if kept else 0)
            if total + extra > self.overlap_tokens:
                break
            kept.insert(0, unit)
            total += extra
        if not kept and units:
            last = units[-1]
            tail = last_tokens(last.text, self.overlap_tokens).strip()
            if tail:
                kept = [Unit(tail, last.page, last.heading, count_tokens(tail))]
        return kept
