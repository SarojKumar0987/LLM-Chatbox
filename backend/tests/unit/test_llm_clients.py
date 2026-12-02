"""The OpenAI, Gemini and Claude providers against in-memory stand-ins for the SDK
clients: streamed text, usage, finish reasons and the SDK error -> AppException mapping.
No network calls are made."""

from contextlib import asynccontextmanager
from types import SimpleNamespace

import anthropic
import httpx
import openai
import pytest
from google.genai import errors as genai_errors

from app.integrations.llm.anthropic_client import AnthropicProvider
from app.integrations.llm.base import ChatMessage, ChatRequest, StreamEnd, TextDelta
from app.integrations.llm.gemini_client import GeminiProvider
from app.integrations.llm.openai_client import OpenAIProvider
from app.responses.exceptions import (
    BadGatewayException,
    GatewayTimeoutException,
    RateLimitException,
)

URL = "https://llm.test/v1"


def _request(**overrides) -> ChatRequest:
    values = {
        "model": "test-model",
        "messages": [
            ChatMessage("user", "Hi"),
            ChatMessage("assistant", "Hello"),
            ChatMessage("user", "Capital of France?"),
        ],
        "max_tokens": 100,
    }
    values.update(overrides)
    return ChatRequest(**values)


def _response(status: int, headers: dict | None = None) -> httpx.Response:
    return httpx.Response(
        status, headers=headers or {}, request=httpx.Request("POST", URL)
    )


async def _collect(provider, request: ChatRequest) -> tuple[str, StreamEnd]:
    text, end = [], None
    async for event in provider.stream(request):
        if isinstance(event, TextDelta):
            text.append(event.text)
        else:
            assert end is None, "exactly one StreamEnd"
            end = event
    return "".join(text), end


async def _aiter(items):
    for item in items:
        yield item


# --- OpenAI -----------------------------------------------------------------------


def _openai_chunk(content=None, finish=None, usage=None, choices=True):
    choice = SimpleNamespace(
        delta=SimpleNamespace(content=content) if content is not None else None,
        finish_reason=finish,
    )
    return SimpleNamespace(choices=[choice] if choices else [], usage=usage)


def _openai(create) -> OpenAIProvider:
    provider = OpenAIProvider("sk-test", timeout=5, max_retries=0)
    provider.client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    )
    return provider


async def test_openai_streams_text_usage_and_maps_finish_reason():
    calls = []

    async def create(**params):
        calls.append(params)
        return _aiter(
            [
                _openai_chunk("Paris"),
                _openai_chunk(None),
                _openai_chunk(" is it.", finish="content_filter"),
                _openai_chunk(
                    choices=False,
                    usage=SimpleNamespace(prompt_tokens=11, completion_tokens=4),
                ),
            ]
        )

    request = _request(
        system="Be brief.", temperature=0.2, settings={"reasoning_effort": "low"}
    )
    text, end = await _collect(_openai(create), request)
    assert text == "Paris is it."
    assert end == StreamEnd(11, 4, "refusal", "test-model")
    params = calls[0]
    assert params["messages"][0] == {"role": "system", "content": "Be brief."}
    assert [m["role"] for m in params["messages"][1:]] == ["user", "assistant", "user"]
    assert params["temperature"] == 0.2
    assert params["reasoning_effort"] == "low"
    assert params["max_completion_tokens"] == 100
    assert params["stream"] is True
    assert params["stream_options"] == {"include_usage": True}


async def test_openai_omits_optional_params_and_passes_unknown_reasons_through():
    calls = []

    async def create(**params):
        calls.append(params)
        return _aiter([_openai_chunk("ok", finish="tool_calls")])

    text, end = await _collect(_openai(create), _request())
    assert text == "ok"
    assert end.finish_reason == "tool_calls"
    assert (end.input_tokens, end.output_tokens) == (0, 0)
    assert "temperature" not in calls[0] and "reasoning_effort" not in calls[0]
    assert calls[0]["messages"][0]["role"] == "user"


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (
            lambda: openai.APIStatusError("server", response=_response(500), body=None),
            BadGatewayException,
        ),
        (
            lambda: openai.APITimeoutError(request=httpx.Request("POST", URL)),
            GatewayTimeoutException,
        ),
        (
            lambda: openai.APIConnectionError(request=httpx.Request("POST", URL)),
            BadGatewayException,
        ),
    ],
)
async def test_openai_errors_map_to_app_exceptions(error, expected):
    async def create(**params):
        raise error()

    with pytest.raises(expected):
        await _collect(_openai(create), _request())


async def test_openai_rate_limit_uses_retry_after_header():
    async def create(**params):
        raise openai.RateLimitError(
            "slow down", response=_response(429, {"retry-after": "7"}), body=None
        )

    with pytest.raises(RateLimitException) as info:
        await _collect(_openai(create), _request())
    assert info.value.retry_after == 7


async def test_openai_error_mid_stream_is_mapped():
    async def broken():
        yield _openai_chunk("partial")
        raise openai.APIConnectionError(request=httpx.Request("POST", URL))

    async def create(**params):
        return broken()

    events = []
    with pytest.raises(BadGatewayException):
        async for event in _openai(create).stream(_request()):
            events.append(event)
    assert events == [TextDelta("partial")]


# --- Gemini -----------------------------------------------------------------------


def _gemini_chunk(text=None, finish=None, usage=None):
    candidates = (
        [SimpleNamespace(finish_reason=SimpleNamespace(name=finish))]
        if finish
        else [SimpleNamespace(finish_reason=None)]
    )
    return SimpleNamespace(text=text, candidates=candidates, usage_metadata=usage)


def _gemini(generate) -> GeminiProvider:
    provider = GeminiProvider("gm-test", timeout=5, max_retries=1)
    provider.client = SimpleNamespace(
        aio=SimpleNamespace(models=SimpleNamespace(generate_content_stream=generate))
    )
    return provider


async def test_gemini_streams_text_usage_and_maps_roles_and_finish_reason():
    calls = []

    async def generate(**kwargs):
        calls.append(kwargs)
        return _aiter(
            [
                _gemini_chunk("Paris"),
                _gemini_chunk(None),
                _gemini_chunk(
                    " it is.",
                    finish="MAX_TOKENS",
                    usage=SimpleNamespace(
                        prompt_token_count=9,
                        candidates_token_count=4,
                        thoughts_token_count=3,
                    ),
                ),
            ]
        )

    request = _request(system="Be brief.", temperature=0.5)
    text, end = await _collect(_gemini(generate), request)
    assert text == "Paris it is."
    assert end == StreamEnd(9, 7, "length", "test-model")
    kwargs = calls[0]
    assert kwargs["model"] == "test-model"
    assert [c.role for c in kwargs["contents"]] == ["user", "model", "user"]
    assert kwargs["contents"][2].parts[0].text == "Capital of France?"
    assert kwargs["config"].system_instruction == "Be brief."
    assert kwargs["config"].max_output_tokens == 100
    assert kwargs["config"].temperature == 0.5


async def test_gemini_missing_token_counts_default_to_zero():
    async def generate(**kwargs):
        usage = SimpleNamespace(
            prompt_token_count=None,
            candidates_token_count=None,
            thoughts_token_count=None,
        )
        return _aiter([_gemini_chunk("ok", usage=usage)])

    _, end = await _collect(_gemini(generate), _request())
    assert (end.input_tokens, end.output_tokens) == (0, 0)


async def test_gemini_without_finish_reason_or_usage():
    async def generate(**kwargs):
        return _aiter([SimpleNamespace(text="ok", candidates=[], usage_metadata=None)])

    text, end = await _collect(_gemini(generate), _request())
    assert text == "ok"
    assert end == StreamEnd(0, 0, None, "test-model")


async def test_gemini_safety_stop_is_a_refusal():
    async def generate(**kwargs):
        return _aiter([_gemini_chunk("no", finish="SAFETY")])

    _, end = await _collect(_gemini(generate), _request())
    assert end.finish_reason == "refusal"


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (lambda: genai_errors.APIError(429, {}), RateLimitException),
        (lambda: genai_errors.APIError(500, {}), BadGatewayException),
        (lambda: genai_errors.APIError(400, {}), BadGatewayException),
        (lambda: TimeoutError(), GatewayTimeoutException),
        (lambda: httpx.ReadTimeout("slow"), GatewayTimeoutException),
    ],
)
async def test_gemini_errors_map_to_app_exceptions(error, expected):
    async def generate(**kwargs):
        raise error()

    with pytest.raises(expected) as info:
        await _collect(_gemini(generate), _request())
    if expected is RateLimitException:
        assert info.value.retry_after == 30


# --- Claude -----------------------------------------------------------------------


class _AnthropicStream:
    def __init__(self, texts, final, error=None):
        self.texts = texts
        self.final = final
        self.error = error

    @property
    def text_stream(self):
        return self._texts()

    async def _texts(self):
        for text in self.texts:
            yield text
        if self.error is not None:
            raise self.error

    async def get_final_message(self):
        return self.final


def _anthropic(stream_factory) -> tuple[AnthropicProvider, list]:
    calls = []

    @asynccontextmanager
    async def stream(**params):
        calls.append(params)
        yield stream_factory()

    provider = AnthropicProvider("sk-ant-test", timeout=5, max_retries=0)
    provider.client = SimpleNamespace(
        beta=SimpleNamespace(messages=SimpleNamespace(stream=stream))
    )
    return provider, calls


def _final(stop_reason="end_turn", model="served-model"):
    return SimpleNamespace(
        usage=SimpleNamespace(input_tokens=21, output_tokens=5),
        stop_reason=stop_reason,
        model=model,
    )


async def test_anthropic_streams_text_and_reports_final_usage():
    provider, calls = _anthropic(
        lambda: _AnthropicStream(["Paris", " is it."], _final("max_tokens"))
    )
    text, end = await _collect(
        provider, _request(system="Be brief.", settings={"effort": "low"})
    )
    assert text == "Paris is it."
    assert end == StreamEnd(21, 5, "length", "served-model")
    assert calls[0]["system"] == "Be brief."
    assert calls[0]["output_config"] == {"effort": "low"}
    assert calls[0]["messages"][-1] == {
        "role": "user",
        "content": "Capital of France?",
    }


async def test_anthropic_refusal_is_reported():
    provider, _ = _anthropic(lambda: _AnthropicStream([], _final("refusal")))
    text, end = await _collect(provider, _request())
    assert text == "" and end.finish_reason == "refusal"


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (
            lambda: anthropic.APIStatusError(
                "overloaded", response=_response(529), body=None
            ),
            BadGatewayException,
        ),
        (
            lambda: anthropic.APITimeoutError(request=httpx.Request("POST", URL)),
            GatewayTimeoutException,
        ),
        (
            lambda: anthropic.APIConnectionError(request=httpx.Request("POST", URL)),
            BadGatewayException,
        ),
        (
            lambda: anthropic.RateLimitError(
                "slow down", response=_response(429), body=None
            ),
            RateLimitException,
        ),
    ],
)
async def test_anthropic_errors_map_to_app_exceptions(error, expected):
    provider, _ = _anthropic(lambda: _AnthropicStream(["x"], _final(), error()))
    with pytest.raises(expected):
        await _collect(provider, _request())


async def test_provider_complete_collects_the_stream():
    provider, _ = _anthropic(lambda: _AnthropicStream(["a", "b"], _final()))
    result = await provider.complete(_request())
    assert (result.text, result.input_tokens, result.output_tokens) == ("ab", 21, 5)
    assert result.finish_reason == "stop"
