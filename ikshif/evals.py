"""The Arabic clinic-task test suite.

Each case is a synthetic, realistic input written the way clinicians in Egypt
and Sudan actually write: colloquial Arabic, mixed with English terms. Each
case declares what a faithful draft must and must not contain. The runner
scores any backend against them and writes a Markdown and JSON report, so
model choices for a clinic are made on evidence, not on general benchmarks.

Case format (one JSON object per line in ``evals/cases/*.jsonl``)::

    {
      "id": "note-001",
      "task": "visit_note",
      "dialect": "egyptian",
      "values": {"notes": "..."},
      "must_include": ["38.5", ["سعال", "كحة"]],  # normalised match; a list means any of
      "must_not_include": ["مضاد حيوي"],
      "expect_no_new_numbers": true,
      "expect_sections": true,
      "min_arabic_ratio": 0.7
    }
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from .arabic import arabic_ratio, normalize, numbers_in
from .llm import Backend
from .retrieval import BM25Index
from .safety import dropped_allergies, reversed_negatives
from .tasks import TASKS, build_messages, source_text


@dataclass
class CaseResult:
    case_id: str
    task: str
    dialect: str
    passed: bool
    checks: dict[str, bool]
    latency_ms: int
    output: str = ""
    notes: list[str] = field(default_factory=list)


def load_cases(directory: Path) -> list[dict]:
    cases: list[dict] = []
    for path in sorted(Path(directory).glob("*.jsonl")):
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            line = line.strip()
            if not line or line.startswith("//"):
                continue
            try:
                case = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path.name}:{n}: invalid JSON ({exc})") from exc
            if case.get("task") not in TASKS:
                raise ValueError(f"{path.name}:{n}: unknown task {case.get('task')!r}")
            cases.append(case)
    ids = [c["id"] for c in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate case ids in the test suite")
    return cases


def score(case: dict, output: str) -> tuple[dict[str, bool], list[str]]:
    task = TASKS[case["task"]]
    values = case.get("values", {})
    norm_out = normalize(output)
    checks: dict[str, bool] = {}
    notes: list[str] = []

    for term in case.get("must_include", []):
        # A list means "any of these": the model may say سعال where the clinician wrote كحة.
        options = term if isinstance(term, list) else [term]
        label = " | ".join(options)
        ok = any(normalize(o) in norm_out for o in options)
        checks[f"includes:{label}"] = ok
        if not ok:
            notes.append(f"missing «{label}»")
    for term in case.get("must_not_include", []):
        ok = normalize(term) not in norm_out
        checks[f"excludes:{term}"] = ok
        if not ok:
            notes.append(f"contains forbidden «{term}»")
    if case.get("expect_no_new_numbers"):
        new = numbers_in(output) - numbers_in(source_text(task, values))
        new = {n for n in new if not (n.isdigit() and int(n) <= 9)}
        checks["no_new_numbers"] = not new
        if new:
            notes.append("new numbers: " + ", ".join(sorted(new)))
    if case.get("expect_sections") and task.sections:
        missing = [s for s in task.sections if normalize(s) not in norm_out]
        checks["sections"] = not missing
        if missing:
            notes.append("missing sections: " + ", ".join(missing))
    if case.get("expect_negations_kept"):
        flipped = reversed_negatives(source_text(task, values), output)
        checks["negations_kept"] = not flipped
        if flipped:
            notes.append("reversed negative: " + ", ".join(flipped))
    if case.get("expect_allergy_kept"):
        dropped = dropped_allergies(source_text(task, values), output)
        checks["allergy_kept"] = not dropped
        if dropped:
            notes.append("dropped allergy: " + ", ".join(dropped))
    if "min_arabic_ratio" in case:
        ratio = arabic_ratio(output)
        checks["arabic"] = ratio >= case["min_arabic_ratio"]
        if not checks["arabic"]:
            notes.append(f"Arabic ratio {ratio:.2f}")
    if case.get("expect_citation"):
        checks["citation"] = "[" in output and "]" in output
        if not checks["citation"]:
            notes.append("no citation")
    if case.get("expect_not_found"):
        checks["not_found"] = "لم أجد" in output
        if not checks["not_found"]:
            notes.append("answered instead of saying the playbook has no answer")
    return checks, notes


async def run_suite(
    backend: Backend,
    cases: list[dict],
    index: BM25Index,
    *,
    max_tokens: int = 700,
    temperature: float = 0.2,
) -> list[CaseResult]:
    results: list[CaseResult] = []
    for case in cases:
        task = TASKS[case["task"]]
        values = case.get("values", {})
        hits = index.search(values.get("question", "")) if task.uses_retrieval else []
        messages = build_messages(task, values, hits)
        started = time.monotonic()
        parts = [
            p
            async for p in backend.stream(messages, max_tokens=max_tokens, temperature=temperature)
        ]
        output = "".join(parts).strip()
        checks, notes = score(case, output)
        results.append(
            CaseResult(
                case_id=case["id"],
                task=case["task"],
                dialect=case.get("dialect", "-"),
                passed=all(checks.values()) if checks else True,
                checks=checks,
                latency_ms=int((time.monotonic() - started) * 1000),
                output=output,
                notes=notes,
            )
        )
    return results


def suite_id(directory: Path) -> str:
    """A short fingerprint of the test cases, so labels say exactly which suite they used."""
    digest = hashlib.sha256()
    for path in sorted(Path(directory).glob("*.jsonl")):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


def write_report(
    results: list[CaseResult], out_dir: Path, *, backend: str, model: str, suite: str = "unknown"
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    passed = sum(r.passed for r in results)
    total_checks = sum(len(r.checks) for r in results)
    passed_checks = sum(sum(r.checks.values()) for r in results)
    latencies = sorted(r.latency_ms for r in results) or [0]
    median = latencies[len(latencies) // 2]

    by_task: dict[str, list[CaseResult]] = {}
    for r in results:
        by_task.setdefault(r.task, []).append(r)

    lines = [
        "# Ikshif evaluation report",
        "",
        f"- Date (UTC): {stamp}",
        f"- Backend: `{backend}`",
        f"- Model: `{model}`",
        f"- Test suite: `{suite}`",
        f"- Cases passed: **{passed} / {len(results)}**",
        f"- Checks passed: {passed_checks} / {total_checks}",
        f"- Median latency per case: {median} ms",
        "",
    ]
    if backend == "mock":
        lines += [
            "> This run used the mock backend, which only restructures the input.",
            "> It tests the pipeline, not a model. Do not quote these numbers as model results.",
            "",
        ]
    lines += ["## By task", "", "| Task | Passed | Cases |", "| --- | --- | --- |"]
    for task_id, rs in sorted(by_task.items()):
        lines.append(f"| {task_id} | {sum(r.passed for r in rs)} | {len(rs)} |")
    lines += [
        "",
        "## Cases",
        "",
        "| Case | Task | Dialect | Result | Latency | Notes |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in results:
        note = "; ".join(r.notes) or "—"
        lines.append(
            f"| {r.case_id} | {r.task} | {r.dialect} | {'pass' if r.passed else 'FAIL'} | {r.latency_ms} ms | {note} |"
        )
    md_path = out_dir / f"report-{stamp}.md"
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out_dir / f"report-{stamp}.json").write_text(
        json.dumps(
            {
                "date": stamp,
                "backend": backend,
                "model": model,
                "suite": suite,
                "results": [r.__dict__ for r in results],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return md_path
