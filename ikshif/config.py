"""Runtime settings.

Settings come from three places, later ones winning:

1. Built-in defaults (safe for a single clinic box).
2. An optional TOML file (``ikshif.toml`` in the working directory, or the
   path in ``IKSHIF_CONFIG``).
3. Environment variables prefixed with ``IKSHIF_`` (for example
   ``IKSHIF_LLM_BASE_URL``).
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent


@dataclass
class Settings:
    # Where the local model server lives. Any OpenAI-compatible server works:
    # llamafile --server, llama.cpp's llama-server, or Ollama (/v1).
    llm_base_url: str = "http://127.0.0.1:8081/v1"
    llm_model: str = "local"
    llm_api_key: str = ""
    # "openai" talks to llm_base_url; "mock" is a deterministic offline stand-in
    # used for development, tests and CI.
    backend: str = "openai"

    host: str = "0.0.0.0"
    port: int = 8000
    clinic_name: str = "Ikshif"
    # Optional shared PIN for staff. Empty means no PIN (only for trusted, closed networks).
    access_pin: str = ""

    data_dir: Path = field(default_factory=lambda: Path("data"))
    knowledge_dirs: list[Path] = field(
        default_factory=lambda: [PACKAGE_DIR / "knowledge" / "playbook"]
    )

    temperature: float = 0.2
    max_tokens: int = 700
    # Used when running on battery below the threshold, to save power.
    eco_max_tokens: int = 350
    battery_eco_threshold: int = 30
    force_eco: bool = False
    # Ask models that support it (Qwen 3.x and similar) to skip their hidden
    # "thinking" step: on a small CPU it costs time and battery for no visible gain.
    disable_thinking: bool = True
    request_timeout_s: float = 180.0

    # Tasks staff cannot use yet, comma-separated. Translation stays off until a model
    # passes its own part of the test suite on this box; the clinic switches it on.
    disabled_tasks: str = "translate"

    # Public hosted demo (for example on Vercel) with a cloud copy of an open model.
    # Synthetic text only: the page says so, corrections are refused, input is
    # capped and each visitor is rate-limited. Clinics never run in this mode.
    demo_mode: bool = False
    demo_max_input_chars: int = 2000
    demo_runs_per_minute: int = 6

    audit_enabled: bool = True
    # Keep clinician corrections of drafts, with patient consent, as a clinic-owned dataset.
    # Off by default: a clinic turns it on only after agreeing the co-op data terms.
    corrections_enabled: bool = False
    # Seconds the mock backend waits between chunks (0 in tests).
    mock_delay_s: float = 0.02

    @classmethod
    def load(cls, config_path: str | os.PathLike[str] | None = None, **overrides) -> Settings:
        settings = cls()
        path = Path(config_path or os.environ.get("IKSHIF_CONFIG", "ikshif.toml"))
        if path.is_file():
            with path.open("rb") as fh:
                settings._apply(tomllib.load(fh))
        settings._apply_env()
        settings._apply(overrides)
        return settings

    def _apply(self, values: dict) -> None:
        names = {f.name: f for f in fields(self)}
        for key, value in values.items():
            if key in names and value is not None:
                setattr(self, key, _coerce(getattr(self, key), value))

    def _apply_env(self) -> None:
        for f in fields(self):
            raw = os.environ.get(f"IKSHIF_{f.name.upper()}")
            if raw is not None:
                setattr(self, f.name, _coerce(getattr(self, f.name), raw))

    @property
    def disabled_task_ids(self) -> set[str]:
        return {t.strip() for t in self.disabled_tasks.split(",") if t.strip()}

    @property
    def audit_dir(self) -> Path:
        return Path(self.data_dir) / "audit"

    @property
    def corrections_dir(self) -> Path:
        return Path(self.data_dir) / "corrections"


def _coerce(current, value):
    """Convert a TOML or environment value to the type of the current setting."""
    if isinstance(current, bool):
        if isinstance(value, str):
            return value.strip().lower() in {"1", "true", "yes", "on"}
        return bool(value)
    if isinstance(current, int):
        return int(value)
    if isinstance(current, float):
        return float(value)
    if isinstance(current, Path):
        return Path(value).expanduser()
    if isinstance(current, list):
        items = value.split(os.pathsep) if isinstance(value, str) else list(value)
        return [Path(v).expanduser() for v in items if str(v).strip()]
    return str(value)
