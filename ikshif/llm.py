"""Model backends.

Ikshif never calls a cloud API. It talks to a model server running on the
same box through the OpenAI-compatible chat API that llamafile, llama.cpp's
``llama-server`` and Ollama all expose. A deterministic mock backend lets the
whole system run, and be tested, without any model at all.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import AsyncIterator
from typing import Protocol

import httpx

from .config import Settings

Message = dict[str, str]


class BackendError(RuntimeError):
    """The local model server could not be reached or returned an error."""


class Backend(Protocol):
    name: str

    def stream(
        self, messages: list[Message], *, max_tokens: int, temperature: float
    ) -> AsyncIterator[str]: ...

    async def health(self) -> dict: ...

    async def aclose(self) -> None: ...


class ThinkFilter:
    """Remove ``<think>...</think>`` reasoning blocks from a token stream.

    Some small open models (for example Qwen 3.x) emit their reasoning inside
    think tags. Staff should only ever see the final draft, so the reasoning is
    dropped, even when a tag is split across two streamed chunks.
    """

    OPEN, CLOSE = "<think>", "</think>"

    def __init__(self) -> None:
        self._buffer = ""
        self._inside = False

    def feed(self, chunk: str) -> str:
        self._buffer += chunk
        out: list[str] = []
        while True:
            tag = self.CLOSE if self._inside else self.OPEN
            idx = self._buffer.find(tag)
            if idx >= 0:
                if not self._inside:
                    out.append(self._buffer[:idx])
                self._buffer = self._buffer[idx + len(tag) :]
                self._inside = not self._inside
                continue
            # Keep back any suffix that could be the start of a tag.
            keep = _partial_suffix(self._buffer, tag)
            emit, self._buffer = (
                self._buffer[: len(self._buffer) - keep],
                self._buffer[len(self._buffer) - keep :],
            )
            if not self._inside:
                out.append(emit)
            break
        return "".join(out)

    def flush(self) -> str:
        rest, self._buffer = self._buffer, ""
        return "" if self._inside else rest


def _partial_suffix(text: str, tag: str) -> int:
    for size in range(min(len(tag) - 1, len(text)), 0, -1):
        if tag.startswith(text[-size:]):
            return size
    return 0


class OpenAICompatibleBackend:
    """Streams chat completions from a local OpenAI-compatible server."""

    name = "openai"

    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None) -> None:
        self.settings = settings
        headers = (
            {"Authorization": f"Bearer {settings.llm_api_key}"} if settings.llm_api_key else {}
        )
        self._client = client or httpx.AsyncClient(
            base_url=settings.llm_base_url.rstrip("/"),
            timeout=httpx.Timeout(settings.request_timeout_s, connect=5.0),
            headers=headers,
        )

    async def stream(
        self, messages: list[Message], *, max_tokens: int, temperature: float
    ) -> AsyncIterator[str]:
        payload = {
            "model": self.settings.llm_model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": True,
        }
        if "openrouter.ai" in self.settings.llm_base_url:
            # Route only to providers that neither store nor train on prompts.
            payload["provider"] = {"data_collection": "deny"}
        if self.settings.disable_thinking:
            if "openrouter.ai" in self.settings.llm_base_url:
                # OpenRouter's own switch for models that can reason before answering.
                payload["reasoning"] = {"enabled": False}
            else:
                # Understood by llama.cpp-based servers (llamafile, llama-server).
                payload["chat_template_kwargs"] = {"enable_thinking": False}
        think = ThinkFilter()
        try:
            async with self._client.stream("POST", "/chat/completions", json=payload) as resp:
                if resp.status_code >= 400:
                    body = (await resp.aread()).decode("utf-8", "replace")[:300]
                    raise BackendError(f"Model server returned HTTP {resp.status_code}: {body}")
                async for line in resp.aiter_lines():
                    text = _parse_sse_line(line)
                    if text is None:
                        continue
                    if text == "[DONE]":
                        break
                    visible = think.feed(text)
                    if visible:
                        yield visible
        except httpx.HTTPError as exc:
            raise BackendError(
                f"Cannot reach the local model server at {self.settings.llm_base_url} ({exc.__class__.__name__})."
            ) from exc
        tail = think.flush()
        if tail:
            yield tail

    async def health(self) -> dict:
        try:
            resp = await self._client.get("/models", timeout=3.0)
            resp.raise_for_status()
            data = resp.json().get("data") or []
            # A hosted API lists every model it serves; name the one configured.
            named = self.settings.llm_model != "local"
            model = self.settings.llm_model if named or not data else data[0].get("id")
            return {"ok": True, "model": model}
        except (httpx.HTTPError, ValueError) as exc:
            return {"ok": False, "model": None, "error": exc.__class__.__name__}

    async def aclose(self) -> None:
        await self._client.aclose()


def _parse_sse_line(line: str) -> str | None:
    """Return the content delta of one server-sent-events line, ``[DONE]``, or None."""
    line = line.strip()
    if not line.startswith("data:"):
        return None
    data = line[5:].strip()
    if data == "[DONE]":
        return data
    try:
        event = json.loads(data)
    except json.JSONDecodeError:
        return None
    choices = event.get("choices") or []
    if not choices:
        return None
    delta = choices[0].get("delta") or {}
    # reasoning_content is deliberately ignored: only the answer is shown.
    return delta.get("content") or None


class MockBackend:
    """A deterministic, offline stand-in for a model.

    It does not generate medical content. It restructures the user's own words
    into the requested template so that the interface, streaming, safety checks
    and evaluation pipeline can be exercised without downloading a model.
    """

    name = "mock"

    def __init__(self, settings: Settings) -> None:
        self.delay = settings.mock_delay_s

    async def stream(
        self, messages: list[Message], *, max_tokens: int, temperature: float
    ) -> AsyncIterator[str]:
        system = messages[0]["content"] if messages else ""
        user = messages[-1]["content"] if messages else ""
        text = _mock_response(system, user)
        for piece in re.findall(r"\S+\s*", text):
            if self.delay:
                await asyncio.sleep(self.delay)
            yield piece

    async def health(self) -> dict:
        return {"ok": True, "model": "mock (no model loaded)"}

    async def aclose(self) -> None:
        return None


def _between(text: str, start: str, end: str | None = None) -> str:
    i = text.find(start)
    if i < 0:
        return ""
    i += len(start)
    j = text.find(end, i) if end else -1
    return (text[i:j] if j >= 0 else text[i:]).strip()


def _mock_response(system: str, user: str) -> str:
    source = _between(user, "<input>", "</input>") or user.strip()
    marker = _between(system, "[task:", "]")
    if marker == "visit_note":
        return (
            "## الشكوى الرئيسية\n" + source.split(".")[0].strip() + "\n\n"
            "## التاريخ المرضي الحالي\n" + source + "\n\n"
            "## العلامات الحيوية\nكما وردت في النص أعلاه.\n\n"
            "## الفحص\nغير مذكور\n\n"
            "## التقييم كما ذكره الطبيب\nغير مذكور\n\n"
            "## الخطة\nغير مذكور\n\n"
            "## معلومات ناقصة\nيرجى استكمال الفحص والتقييم والخطة."
        )
    if marker == "referral":
        specialty = _between(user, "<specialty>", "</specialty>") or "غير مذكور"
        return (
            f"## إلى\nقسم {specialty}\n\n"
            "## سبب الإحالة\n" + source + "\n\n"
            "## التاريخ المرضي ذو الصلة\nكما ورد أعلاه.\n\n"
            "## الأدوية الحالية\nغير مذكور\n\n"
            "## درجة الاستعجال\nغير مذكور\n\n"
            "## أسئلة للأخصائي\nغير مذكور\n\n"
            "مع الشكر،\n[اسم الطبيب وتوقيعه]"
        )
    if marker == "translate":
        return "[ترجمة تجريبية — لا يوجد نموذج محمّل]\n" + source
    if marker == "playbook":
        cited = re.findall(r"\[(\d+)\]", user)
        if not cited:
            return "لم أجد إجابة لهذا السؤال في دليل التشغيل."
        excerpt = _between(user, f"[{cited[0]}]", "\n[") or ""
        # Drop the "(file § heading)" line that precedes each excerpt.
        body = excerpt.split("\n", 1)[1] if "\n" in excerpt else excerpt
        first_sentence = body.strip().split(".")[0]
        return f"وفقاً لدليل التشغيل: {first_sentence}. [{cited[0]}]"
    return source
