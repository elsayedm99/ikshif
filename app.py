"""Entry point for the public web demo (Vercel).

Clinics never use this. In a clinic, Ikshif runs offline on the clinic's own
computer and no text leaves the building. This demo exists so anyone can try
the interface and the safety checks with made-up notes. It sends text to a cloud
copy of an open model through OpenRouter, so the page tells visitors to use
synthetic text only.

Set one environment variable in the Vercel project:

    IKSHIF_LLM_API_KEY   an OpenRouter API key (with a monthly credit limit)

Without it the demo falls back to the built-in mock model. Every other setting
below can be overridden with its own IKSHIF_* variable.
"""

from __future__ import annotations

import os

_DEMO_DEFAULTS = {
    "IKSHIF_DEMO_MODE": "true",
    "IKSHIF_LLM_BASE_URL": "https://openrouter.ai/api/v1",
    # The closest small open model to the clinic default (Qwen3.5 4B) that OpenRouter serves.
    "IKSHIF_LLM_MODEL": "qwen/qwen3.5-397b-a17b",
    "IKSHIF_CLINIC_NAME": "Ikshif demo",
    # Serverless functions may only write to /tmp, and the demo keeps no logs.
    "IKSHIF_DATA_DIR": "/tmp/ikshif",
    "IKSHIF_AUDIT_ENABLED": "false",
    "IKSHIF_CORRECTIONS_ENABLED": "false",
    "IKSHIF_MAX_TOKENS": "900",
}
for key, value in _DEMO_DEFAULTS.items():
    os.environ.setdefault(key, value)
if not os.environ.get("IKSHIF_LLM_API_KEY"):
    os.environ.setdefault("IKSHIF_BACKEND", "mock")

from ikshif.config import Settings  # noqa: E402
from ikshif.server import create_app  # noqa: E402

app = create_app(Settings.load())
