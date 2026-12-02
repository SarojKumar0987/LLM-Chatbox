from itertools import pairwise

import pytest

from app.core.config import settings
from app.services.rag.document_loader import PageText
from app.services.rag.text_splitter import TextSplitter, count_tokens


def words(n: int, prefix: str = "w") -> str:
    return " ".join(f"{prefix}{i:04d}" for i in range(n))


def test_defaults_are_800_and_150_tokens():
    splitter = TextSplitter()
    assert (splitter.chunk_tokens, splitter.overlap_tokens) == (
        settings.RAG_CHUNK_SIZE,
        settings.RAG_CHUNK_OVERLAP,
    )
    assert (settings.RAG_CHUNK_SIZE, settings.RAG_CHUNK_OVERLAP) == (800, 150)


def test_chunks_respect_the_size_and_overlap():
    paragraphs = "\n\n".join(words(8, f"p{i}-") for i in range(60))
    chunks = TextSplitter(200, 50).split([PageText(None, paragraphs)])
    assert len(chunks) > 5
    assert all(c.token_count <= 200 for c in chunks)
    assert [c.index for c in chunks] == list(range(len(chunks)))
    for before, after in pairwise(chunks):
        head = after.content.split("\n\n")[0]
        assert before.content.endswith(head)
        assert count_tokens(head) <= 50
    assert count_tokens("Refunds take five business days.") == 7


def test_headings_start_sections_and_are_kept():
    text = "# Leave\n\n" + words(30) + "\n\n# Expenses\n\n" + words(30, "e")
    chunks = TextSplitter(500, 50).split([PageText(None, text)])
    assert [c.metadata.get("heading") for c in chunks] == ["Leave", "Expenses"]
    assert chunks[1].content.startswith("# Expenses")


def test_page_ranges_follow_the_text():
    pages = [
        PageText(n, "\n\n".join(words(8, f"pg{n}-{i}-") for i in range(4)))
        for n in (1, 2, 3)
    ]
    chunks = TextSplitter(100, 20).split(pages)
    assert chunks[0].page_start == 1
    assert chunks[-1].page_end == 3
    assert any(c.page_start != c.page_end for c in chunks)
    assert all(c.page_start <= c.page_end for c in chunks)


def test_long_sentences_and_words_are_split():
    long_sentence = "This is a sentence. " * 200
    giant_word = "x" * 4000
    chunks = TextSplitter(100, 10).split(
        [PageText(1, long_sentence), PageText(2, giant_word)]
    )
    assert all(c.token_count <= 100 for c in chunks)
    assert "".join(c.content for c in chunks if c.page_start == 2).count("x") >= len(
        giant_word
    )


def test_edge_cases():
    assert TextSplitter().split([PageText(None, "   ")]) == []
    [only] = TextSplitter().split([PageText(None, "short text")])
    assert only.content == "short text" and only.page_start is None
    with pytest.raises(ValueError):
        TextSplitter(100, 100)
    with pytest.raises(ValueError):
        TextSplitter(10, 0)


def test_falls_back_to_estimates_without_the_tokenizer(monkeypatch):
    from app.utils import token_utils

    monkeypatch.setattr(token_utils, "tokenizer", lambda: None)
    assert token_utils.count_tokens("x" * 40) == 10
    assert token_utils.split_by_tokens("x" * 100, 10)[0] == "x" * 40
    chunks = TextSplitter(100, 20).split([PageText(1, words(300))])
    assert len(chunks) > 1 and all(c.token_count <= 100 for c in chunks)
