"""Consented corrections: a dataset the clinic owns.

When a clinician corrects a draft, the pair (what the model wrote, what the
clinician fixed it to) is exactly the data model makers want, and exactly the
data that is usually taken without asking. Ikshif keeps it only when:

- the clinic has switched the feature on (it is off by default);
- the clinician confirms the patient agreed and identifying details were removed;
- automatic redaction has masked phone numbers, ID numbers and e-mail addresses.

Each contribution gets a short receipt code the patient can keep. Quoting it
withdraws the record, permanently. Exports carry the co-op's data terms, so
the clinics, not whoever receives the file, decide how it may be used.
"""

from __future__ import annotations

import json
import os
import secrets
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from .safety import redact

# Unambiguous characters only, so a receipt can be read aloud or written by hand.
_RECEIPT_ALPHABET = "ACDEFGHJKMNPQRTUVWXY3479"
FILE_NAME = "corrections.jsonl"


class CorrectionError(ValueError):
    pass


@dataclass(frozen=True)
class Receipt:
    code: str
    redactions: int


def new_receipt() -> str:
    raw = "".join(secrets.choice(_RECEIPT_ALPHABET) for _ in range(8))
    return f"{raw[:4]}-{raw[4:]}"


class CorrectionStore:
    def __init__(self, directory: Path, enabled: bool = False) -> None:
        self.directory = Path(directory)
        self.enabled = enabled
        self._lock = threading.Lock()

    @property
    def path(self) -> Path:
        return self.directory / FILE_NAME

    def _ensure_dir(self) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        os.chmod(self.directory, 0o700)

    def add(
        self, *, task: str, draft: str, corrected: str, consent: bool, deidentified: bool
    ) -> Receipt:
        if not self.enabled:
            raise CorrectionError("Consented corrections are switched off on this box")
        if not (consent and deidentified):
            raise CorrectionError(
                "Patient consent and removal of identifying details are both required"
            )
        draft, corrected = draft.strip(), corrected.strip()
        if not corrected or corrected == draft:
            raise CorrectionError("There is no correction to keep")
        if len(draft) > 8000 or len(corrected) > 8000:
            raise CorrectionError("Text is too long")
        clean_draft, clean_corrected = redact(draft), redact(corrected)
        redactions = sum(t.count("[") for t in (clean_draft, clean_corrected)) - sum(
            t.count("[") for t in (draft, corrected)
        )
        code = new_receipt()
        record = {
            "receipt": code,
            "created": datetime.now(UTC).isoformat(timespec="seconds"),
            "task": task,
            "draft": clean_draft,
            "corrected": clean_corrected,
            "consent": "patient_consent_confirmed_by_clinician",
        }
        with self._lock:
            self._ensure_dir()
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
            os.chmod(self.path, 0o600)
        return Receipt(code, max(redactions, 0))

    def _read(self) -> list[dict]:
        if not self.path.is_file():
            return []
        return [
            json.loads(line)
            for line in self.path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

    def count(self) -> int:
        return len(self._read())

    def withdraw(self, receipt: str) -> bool:
        """Delete the record with this receipt. Returns False if no record matches."""
        receipt = receipt.strip().upper()
        with self._lock:
            records = self._read()
            kept = [r for r in records if r["receipt"] != receipt]
            if len(kept) == len(records):
                return False
            self._ensure_dir()
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(
                "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in kept), encoding="utf-8"
            )
            os.chmod(tmp, 0o600)
            os.replace(tmp, self.path)
            return True

    def export(self, out: Path, terms: Path | None = None) -> int:
        """Write a dataset file whose first line states the terms it may be used under."""
        records = self._read()
        header = {
            "dataset": "ikshif-consented-corrections",
            "exported": datetime.now(UTC).isoformat(timespec="seconds"),
            "records": len(records),
            "terms": terms.read_text(encoding="utf-8")
            if terms
            else "See the co-op data terms (docs/DATA_TERMS.md).",
            "withdrawal": "Records withdrawn by patients must be deleted from every copy of this dataset.",
        }
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", encoding="utf-8") as fh:
            fh.write(json.dumps({"_header": header}, ensure_ascii=False) + "\n")
            for r in records:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        return len(records)
