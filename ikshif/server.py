"""The Ikshif web server.

Staff open the box's address on any phone or laptop on the clinic Wi-Fi. The
server streams drafts from the local model, runs safety checks on each draft,
and records metadata-only audit events. Patient text lives only in the
request and the browser tab; nothing is written to disk.
"""

from __future__ import annotations

import asyncio
import hmac
import json
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__
from .audit import AuditLog
from .config import PACKAGE_DIR, Settings
from .corrections import CorrectionError, CorrectionStore
from .llm import Backend, BackendError, MockBackend, OpenAICompatibleBackend
from .power import read_power
from .retrieval import BM25Index
from .safety import check_output
from .tasks import TASKS, TaskInputError, build_messages, source_text

STATIC_DIR = PACKAGE_DIR / "static"
PIN_COOKIE = "ikshif_pin"


class RunRequest(BaseModel):
    task: str
    values: dict[str, str] = Field(default_factory=dict)


class SignoffRequest(BaseModel):
    run_id: str = Field(min_length=8, max_length=64)


class CorrectionRequest(BaseModel):
    run_id: str = Field(min_length=8, max_length=64)
    task: str = Field(max_length=32)
    draft: str = Field(max_length=8000)
    corrected: str = Field(max_length=8000)
    consent: bool = False
    deidentified: bool = False


class WithdrawRequest(BaseModel):
    receipt: str = Field(min_length=4, max_length=16)


class LoginRequest(BaseModel):
    pin: str = Field(max_length=64)


def make_backend(settings: Settings) -> Backend:
    if settings.backend == "mock":
        return MockBackend(settings)
    return OpenAICompatibleBackend(settings)


def create_app(settings: Settings | None = None, backend: Backend | None = None) -> FastAPI:
    settings = settings or Settings.load()
    backend = backend or make_backend(settings)
    audit = AuditLog(settings.audit_dir, enabled=settings.audit_enabled)
    corrections = CorrectionStore(
        settings.corrections_dir,
        enabled=settings.corrections_enabled and not settings.demo_mode,
    )
    index = BM25Index.from_dirs(settings.knowledge_dirs)
    # One draft at a time: a small CPU box is fastest when it is not juggling requests.
    gate = asyncio.Semaphore(1)
    waiting = {"n": 0}
    # Demo mode only: recent run times per visitor, to protect the hosted model's budget.
    recent: dict[str, list[float]] = {}

    def demo_limits(request: Request, values: dict[str, str]) -> None:
        if sum(len(v) for v in values.values()) > settings.demo_max_input_chars:
            raise HTTPException(status_code=413, detail="input_too_long")
        visitor = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
        visitor = visitor or (request.client.host if request.client else "-")
        now = time.monotonic()
        times = [t for t in recent.get(visitor, []) if now - t < 60]
        if len(times) >= settings.demo_runs_per_minute:
            raise HTTPException(status_code=429, detail="rate_limited")
        recent[visitor] = times + [now]
        if len(recent) > 5000:
            recent.clear()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        await backend.aclose()

    app = FastAPI(
        title="Ikshif", version=__version__, lifespan=lifespan, docs_url=None, redoc_url=None
    )
    app.state.settings = settings
    app.state.audit = audit

    @app.middleware("http")
    async def security(request: Request, call_next):
        if (
            settings.access_pin
            and request.url.path.startswith("/api/")
            and request.url.path
            not in {
                "/api/login",
                "/api/health",
            }
        ):
            supplied = request.cookies.get(PIN_COOKIE, "")
            if not hmac.compare_digest(supplied, settings.access_pin):
                return JSONResponse({"error": "pin_required"}, status_code=401)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; "
            "connect-src 'self'; frame-ancestors 'none'"
        )
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/", include_in_schema=False)
    async def home():
        return FileResponse(STATIC_DIR / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/api/health")
    async def health():
        return {"ok": True, "version": __version__}

    @app.post("/api/login")
    async def login(body: LoginRequest):
        if not settings.access_pin:
            return {"ok": True}
        if not hmac.compare_digest(body.pin, settings.access_pin):
            await asyncio.sleep(1.0)  # slow down guessing
            raise HTTPException(status_code=401, detail="wrong_pin")
        response = JSONResponse({"ok": True})
        response.set_cookie(
            PIN_COOKIE, body.pin, httponly=True, samesite="strict", max_age=12 * 3600
        )
        return response

    @app.get("/api/tasks")
    async def tasks():
        off = settings.disabled_task_ids
        return {"tasks": [t.public() for t in TASKS.values() if t.id not in off]}

    @app.get("/api/status")
    async def status():
        power = read_power(settings.battery_eco_threshold, settings.force_eco)
        model = await backend.health()
        return {
            "version": __version__,
            "clinic_name": settings.clinic_name,
            "backend": backend.name,
            "model": model,
            "power": power.public(),
            "knowledge_sections": len(index),
            "queue": waiting["n"],
            "today": audit.today_summary(),
            "pin_required": bool(settings.access_pin),
            "corrections_enabled": corrections.enabled,
            "disabled_tasks": sorted(settings.disabled_task_ids),
            "demo": settings.demo_mode,
        }

    @app.post("/api/run")
    async def run(body: RunRequest, request: Request):
        task = TASKS.get(body.task)
        if task is None:
            raise HTTPException(status_code=404, detail="unknown_task")
        if task.id in settings.disabled_task_ids:
            raise HTTPException(status_code=403, detail="task_disabled")
        if settings.demo_mode:
            demo_limits(request, body.values)
        hits = index.search(body.values.get("question", "")) if task.uses_retrieval else []
        try:
            messages = build_messages(task, body.values, hits)
        except TaskInputError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        power = read_power(settings.battery_eco_threshold, settings.force_eco)
        max_tokens = settings.eco_max_tokens if power.eco else settings.max_tokens
        run_id = uuid.uuid4().hex
        source = source_text(task, body.values)
        expect_arabic = not (task.id == "translate" and body.values.get("target") == "en")

        async def events():
            yield _sse(
                "meta",
                {
                    "run_id": run_id,
                    "eco": power.eco,
                    "citations": [h.public(i) for i, h in enumerate(hits, start=1)],
                },
            )
            waiting["n"] += 1
            if gate.locked():
                yield _sse("queued", {"ahead": waiting["n"] - 1})
            started = time.monotonic()
            parts: list[str] = []
            error = None
            acquired = False
            try:
                async with gate:
                    waiting["n"] -= 1
                    acquired = True
                    async for piece in backend.stream(
                        messages, max_tokens=max_tokens, temperature=settings.temperature
                    ):
                        parts.append(piece)
                        yield _sse("delta", {"text": piece})
            except BackendError as exc:
                error = "backend_unavailable"
                yield _sse("error", {"code": error, "message": str(exc)})
            finally:
                if not acquired:
                    waiting["n"] -= 1
            output = "".join(parts).strip()
            warnings = (
                [] if error else check_output(task, source, output, expect_arabic=expect_arabic)
            )
            latency = int((time.monotonic() - started) * 1000)
            audit.record(
                event="draft",
                run_id=run_id,
                task=task.id,
                backend=backend.name,
                model=settings.llm_model,
                latency_ms=latency,
                input_chars=len(source),
                output_chars=len(output),
                warnings=len(warnings),
                eco=power.eco,
                error=error,
            )
            if not error:
                yield _sse(
                    "done",
                    {"latency_ms": latency, "warnings": [w.public() for w in warnings]},
                )

        return StreamingResponse(
            events(),
            media_type="text/event-stream",
            headers={"X-Accel-Buffering": "no"},
        )

    @app.post("/api/signoff")
    async def signoff(body: SignoffRequest):
        audit.record(event="signoff", run_id=body.run_id)
        return {"ok": True}

    @app.post("/api/corrections")
    async def add_correction(body: CorrectionRequest):
        if body.task not in TASKS:
            raise HTTPException(status_code=404, detail="unknown_task")
        try:
            receipt = corrections.add(
                task=body.task,
                draft=body.draft,
                corrected=body.corrected,
                consent=body.consent,
                deidentified=body.deidentified,
            )
        except CorrectionError as exc:
            status_code = 403 if not corrections.enabled else 422
            raise HTTPException(status_code=status_code, detail=str(exc)) from exc
        audit.record(event="correction", run_id=body.run_id, task=body.task)
        return {"receipt": receipt.code, "redactions": receipt.redactions}

    @app.post("/api/corrections/withdraw")
    async def withdraw_correction(body: WithdrawRequest):
        removed = corrections.withdraw(body.receipt)
        audit.record(event="withdrawal" if removed else "withdrawal_not_found")
        if not removed:
            raise HTTPException(status_code=404, detail="receipt_not_found")
        return {"ok": True}

    return app


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def run_server(settings: Settings) -> None:  # pragma: no cover - thin wrapper
    import uvicorn

    Path(settings.data_dir).mkdir(parents=True, exist_ok=True)
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port, log_level="info")
