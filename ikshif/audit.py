"""Metadata-only audit log.

The audit log records that something happened (which task, how long it took,
how many warnings, whether a clinician signed off) and never what was written.
No patient text is stored anywhere by Ikshif.
"""

from __future__ import annotations

import json
import threading
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

ALLOWED_KEYS = frozenset(
    {
        "event",
        "run_id",
        "task",
        "model",
        "backend",
        "latency_ms",
        "input_chars",
        "output_chars",
        "warnings",
        "eco",
        "error",
    }
)


class AuditLog:
    def __init__(self, directory: Path, enabled: bool = True) -> None:
        self.directory = Path(directory)
        self.enabled = enabled
        self._lock = threading.Lock()

    def _path(self, day: str) -> Path:
        return self.directory / f"audit-{day}.jsonl"

    def record(self, **fields) -> None:
        """Append one event. Unknown keys are dropped so text can never slip in by accident."""
        if not self.enabled:
            return
        entry = {k: v for k, v in fields.items() if k in ALLOWED_KEYS}
        for key, value in entry.items():
            if isinstance(value, str) and len(value) > 80:
                entry[key] = value[:80]
        now = datetime.now(UTC)
        entry["ts"] = now.isoformat(timespec="seconds")
        with self._lock:
            self.directory.mkdir(parents=True, exist_ok=True)
            with self._path(now.strftime("%Y-%m-%d")).open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def today_summary(self) -> dict:
        path = self._path(datetime.now(UTC).strftime("%Y-%m-%d"))
        counts: Counter[str] = Counter()
        if self.enabled and path.is_file():
            for line in path.read_text(encoding="utf-8").splitlines():
                try:
                    counts[json.loads(line).get("event", "?")] += 1
                except json.JSONDecodeError:
                    continue
        return {"drafts": counts.get("draft", 0), "signed_off": counts.get("signoff", 0)}
