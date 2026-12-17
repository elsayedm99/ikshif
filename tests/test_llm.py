import json

import httpx
import pytest

from ikshif.config import Settings
from ikshif.llm import BackendError, OpenAICompatibleBackend, ThinkFilter, _parse_sse_line


def run_filter(chunks):
    f = ThinkFilter()
    return "".join(f.feed(c) for c in chunks) + f.flush()


def test_think_filter_removes_reasoning_even_when_tags_are_split():
    assert run_filter(["<think>plan</think>Answer"]) == "Answer"
    assert run_filter(["<thi", "nk>secret</th", "ink>Hello ", "world"]) == "Hello world"
    assert run_filter(["no tags at all"]) == "no tags at all"
    assert run_filter(["a <", "b"]) == "a <b"
    assert run_filter(["<think>never closed"]) == ""


def test_parse_sse_line():
    line = "data: " + json.dumps({"choices": [{"delta": {"content": "مرحبا"}}]})
    assert _parse_sse_line(line) == "مرحبا"
    assert _parse_sse_line("data: [DONE]") == "[DONE]"
    assert _parse_sse_line(": keep-alive") is None
    assert (
        _parse_sse_line("data: " + json.dumps({"choices": [{"delta": {"reasoning_content": "x"}}]}))
        is None
    )


def _sse(*pieces):
    body = "".join(
        "data: " + json.dumps({"choices": [{"delta": {"content": p}}]}) + "\n\n" for p in pieces
    )
    return body + "data: [DONE]\n\n"


async def test_openai_backend_streams_and_strips_think():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/chat/completions")
        payload = json.loads(request.content)
        assert payload["stream"] is True and payload["max_tokens"] == 50
        assert payload["chat_template_kwargs"] == {"enable_thinking": False}
        return httpx.Response(200, text=_sse("<think>x</think>", "مسودة", " جاهزة"))

    settings = Settings(llm_base_url="http://box/v1")
    client = httpx.AsyncClient(base_url="http://box/v1", transport=httpx.MockTransport(handler))
    backend = OpenAICompatibleBackend(settings, client=client)
    out = [
        p
        async for p in backend.stream(
            [{"role": "user", "content": "x"}], max_tokens=50, temperature=0
        )
    ]
    assert "".join(out) == "مسودة جاهزة"


async def test_openai_backend_reports_unreachable_server():
    def handler(request):
        raise httpx.ConnectError("refused")

    settings = Settings(llm_base_url="http://box/v1")
    client = httpx.AsyncClient(base_url="http://box/v1", transport=httpx.MockTransport(handler))
    backend = OpenAICompatibleBackend(settings, client=client)
    with pytest.raises(BackendError, match="Cannot reach"):
        [p async for p in backend.stream([], max_tokens=5, temperature=0)]
    assert (await backend.health())["ok"] is False


async def test_openai_backend_surfaces_http_errors():
    client = httpx.AsyncClient(
        base_url="http://box/v1",
        transport=httpx.MockTransport(lambda r: httpx.Response(500, text="boom")),
    )
    backend = OpenAICompatibleBackend(Settings(llm_base_url="http://box/v1"), client=client)
    with pytest.raises(BackendError, match="HTTP 500"):
        [p async for p in backend.stream([], max_tokens=5, temperature=0)]


def test_openrouter_gets_its_own_no_thinking_switch():
    import asyncio
    import json as _json

    import httpx

    from ikshif.config import Settings
    from ikshif.llm import OpenAICompatibleBackend

    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(_json.loads(request.content))
        return httpx.Response(
            200, text='data: {"choices":[{"delta":{"content":"ok"}}]}\n\ndata: [DONE]\n\n'
        )

    settings = Settings(llm_base_url="https://openrouter.ai/api/v1", llm_model="qwen/qwen3.5-9b")
    client = httpx.AsyncClient(
        base_url=settings.llm_base_url, transport=httpx.MockTransport(handler)
    )
    backend = OpenAICompatibleBackend(settings, client=client)

    async def go():
        return [
            p
            async for p in backend.stream(
                [{"role": "user", "content": "x"}], max_tokens=5, temperature=0
            )
        ]

    assert "".join(asyncio.run(go())) == "ok"
    assert seen["reasoning"] == {"enabled": False} and "chat_template_kwargs" not in seen
    assert seen["provider"] == {"data_collection": "deny"}
