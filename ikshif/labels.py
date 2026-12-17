"""Fitness labels: a clinic's own, signed verdict on whether a model is fit for its work.

Model makers grade their own models, usually on English benchmarks. A fitness
label is the clinic's answer instead. It summarises one run of the Arabic
clinic-task test suite on the clinic's own hardware, is reviewed by a named
clinician, and is signed with the box's key.

A label holds counts only: no patient data, no case text and no model output.
That is what makes it safe to share. Labels from many clinics can be merged,
so the co-op learns which model works where without any clinic sending data.
"""

from __future__ import annotations

import base64
import hashlib
import json
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization

from .updates import _load_private, _load_public

SCHEMA = "ikshif-label/1"
TASK_NAMES = {
    "visit_note": ("ملاحظة الزيارة", "Visit note"),
    "referral": ("خطاب إحالة", "Referral letter"),
    "translate": ("ترجمة وتبسيط", "Translate and simplify"),
    "playbook": ("اسأل دليل التشغيل", "Ask the playbook"),
}


class LabelError(Exception):
    pass


def _invented(checks: dict[str, bool]) -> bool:
    """True if the draft added something the clinician never wrote: a forbidden term or a new number."""
    return any(
        not ok and (name.startswith("excludes:") or name == "no_new_numbers")
        for name, ok in checks.items()
    )


def _verdict(cases: int, passed: int, invented: int, min_pass: float, mock: bool) -> str:
    if mock:
        return "pipeline_test"
    if cases and invented == 0 and passed / cases >= min_pass:
        return "fit"
    return "not_yet_fit"


def build_label(
    report_json: Path,
    *,
    reviewed_by: str,
    clinic: str = "",
    hardware: str = "",
    min_pass: float = 0.9,
) -> dict:
    report = json.loads(Path(report_json).read_text(encoding="utf-8"))
    mock = report.get("backend") == "mock"
    tasks: dict[str, dict] = defaultdict(lambda: {"cases": 0, "passed": 0, "invented": 0})
    dialects: dict[str, dict] = defaultdict(lambda: {"cases": 0, "passed": 0})
    latencies = []
    for r in report["results"]:
        t = tasks[r["task"]]
        t["cases"] += 1
        t["passed"] += int(r["passed"])
        t["invented"] += int(_invented(r["checks"]))
        d = dialects[r.get("dialect") or "-"]
        d["cases"] += 1
        d["passed"] += int(r["passed"])
        latencies.append(r["latency_ms"])
    for t in tasks.values():
        t["verdict"] = _verdict(t["cases"], t["passed"], t["invented"], min_pass, mock)
    latencies.sort()
    return {
        "schema": SCHEMA,
        "model": report["model"],
        "backend": report["backend"],
        "suite": report.get("suite", "unknown"),
        "evaluated": report["date"],
        "issued": datetime.now(UTC).isoformat(timespec="seconds"),
        "clinic": clinic,
        "hardware": hardware,
        "reviewed_by": reviewed_by,
        "min_pass": min_pass,
        "tasks": dict(sorted(tasks.items())),
        "dialects": dict(sorted(dialects.items())),
        "median_latency_ms": latencies[len(latencies) // 2] if latencies else None,
    }


def _canonical(label: dict) -> bytes:
    body = {k: v for k, v in label.items() if k not in {"signature", "key_id"}}
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def _key_id(public_pem: bytes) -> str:
    return hashlib.sha256(public_pem).hexdigest()[:16]


def sign_label(label: dict, private_key: Path) -> dict:
    key = _load_private(Path(private_key))
    public_pem = key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    signed = dict(label)
    signed["key_id"] = _key_id(public_pem)
    signed["signature"] = base64.b64encode(key.sign(_canonical(label))).decode()
    return signed


def verify_label(label: dict, public_key: Path) -> bool:
    if "signature" not in label:
        return False
    try:
        _load_public(Path(public_key)).verify(
            base64.b64decode(label["signature"]), _canonical(label)
        )
        return True
    except (InvalidSignature, ValueError):
        return False


_VERDICT_TEXT = {
    "fit": ("صالح للاستخدام", "Fit for use"),
    "not_yet_fit": ("غير صالح بعد", "Not yet fit"),
    "pipeline_test": ("اختبار للنظام فقط", "Pipeline test only"),
}


def label_markdown(label: dict) -> str:
    lines = [
        "# بطاقة الصلاحية · Fitness label",
        "",
        f"- **Model:** `{label['model']}`",
        f"- **Test suite:** `{label['suite']}` · evaluated {label['evaluated']} (UTC)",
        f"- **Reviewed by:** {label['reviewed_by']}",
    ]
    if label.get("clinic"):
        lines.append(f"- **Clinic:** {label['clinic']}")
    if label.get("hardware"):
        lines.append(f"- **Hardware:** {label['hardware']}")
    if label.get("median_latency_ms") is not None:
        lines.append(f"- **Median time per draft:** {label['median_latency_ms'] / 1000:.1f} s")
    lines.append(
        f"- **Rule:** fit means at least {label['min_pass']:.0%} of cases pass and no case adds content the clinician never wrote"
    )
    if label["backend"] == "mock":
        lines += ["", "> Made with the mock backend. It tests the pipeline, not a model."]
    lines += [
        "",
        "| Task | المهمة | Passed | Added content | Verdict |",
        "| --- | --- | --- | --- | --- |",
    ]
    for task, t in label["tasks"].items():
        ar, en = TASK_NAMES.get(task, (task, task))
        v_ar, v_en = _VERDICT_TEXT[t["verdict"]]
        lines.append(
            f"| {en} | {ar} | {t['passed']} / {t['cases']} | {t['invented']} | {v_en} · {v_ar} |"
        )
    lines += ["", "| Dialect | Passed |", "| --- | --- |"]
    for dialect, d in label["dialects"].items():
        lines.append(f"| {dialect} | {d['passed']} / {d['cases']} |")
    if label.get("signature"):
        lines += ["", f"Signed by key `{label['key_id']}`."]
    lines += ["", "This label contains counts only: no patient data, case text or model output."]
    return "\n".join(lines) + "\n"


def merge_labels(labels: list[dict], min_pass: float = 0.9) -> str:
    """Combine labels from many clinics into one table per model and test suite."""
    if not labels:
        raise LabelError("No labels to merge")
    groups: dict[tuple[str, str], dict] = {}
    for lab in labels:
        if lab.get("schema") != SCHEMA:
            raise LabelError(f"Unsupported label schema: {lab.get('schema')}")
        if lab["backend"] == "mock":
            continue
        g = groups.setdefault(
            (lab["model"], lab["suite"]),
            {
                "clinics": set(),
                "tasks": defaultdict(lambda: {"cases": 0, "passed": 0, "invented": 0}),
            },
        )
        g["clinics"].add(lab.get("clinic") or lab.get("key_id") or "unnamed")
        for task, t in lab["tasks"].items():
            for k in ("cases", "passed", "invented"):
                g["tasks"][task][k] += t[k]

    lines = [
        "# Combined fitness labels",
        "",
        f"{len(labels)} labels merged. Only counts are combined; no clinic shared any data.",
        "",
        "| Model | Suite | Clinics | Task | Passed | Added content | Verdict |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for (model, suite), g in sorted(groups.items()):
        for task, t in sorted(g["tasks"].items()):
            verdict = _verdict(t["cases"], t["passed"], t["invented"], min_pass, mock=False)
            lines.append(
                f"| `{model}` | `{suite}` | {len(g['clinics'])} | {TASK_NAMES.get(task, (task, task))[1]} "
                f"| {t['passed']} / {t['cases']} | {t['invented']} | {_VERDICT_TEXT[verdict][1]} · {_VERDICT_TEXT[verdict][0]} |"
            )
    if not groups:
        lines.append("| — | — | — | — | — | — | No real-model labels yet |")
    return "\n".join(lines) + "\n"
