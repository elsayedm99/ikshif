"""Command line interface: ``ikshif <command>``."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from . import __version__
from .config import Settings


def _settings(args: argparse.Namespace) -> Settings:
    overrides = {}
    if getattr(args, "mock", False):
        overrides["backend"] = "mock"
    for name in ("host", "port", "llm_base_url", "llm_model"):
        value = getattr(args, name, None)
        if value is not None:
            overrides[name] = value
    return Settings.load(getattr(args, "config", None), **overrides)


def cmd_serve(args: argparse.Namespace) -> int:
    from .server import run_server

    settings = _settings(args)
    print(
        f"Ikshif {__version__} on http://{settings.host}:{settings.port}  (backend: {settings.backend})"
    )
    if settings.backend != "mock":
        print(f"Using local model server at {settings.llm_base_url}")
    run_server(settings)
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    from .llm import BackendError
    from .power import read_power
    from .retrieval import BM25Index
    from .server import make_backend

    settings = _settings(args)
    backend = make_backend(settings)

    async def probe():
        health = await backend.health()
        sample = ""
        if health.get("ok"):
            try:
                parts = [
                    p
                    async for p in backend.stream(
                        [{"role": "user", "content": "اكتب كلمة: مرحبا"}],
                        max_tokens=16,
                        temperature=0,
                    )
                ]
                sample = "".join(parts).strip()
            except BackendError as exc:
                sample = f"error: {exc}"
        await backend.aclose()
        return health, sample

    health, sample = asyncio.run(probe())
    power = read_power(settings.battery_eco_threshold, settings.force_eco)
    index = BM25Index.from_dirs(settings.knowledge_dirs)
    ok = bool(health.get("ok"))
    where = "built-in mock" if settings.backend == "mock" else settings.llm_base_url
    print(f"Model server : {'OK' if ok else 'NOT REACHABLE'}  {where}  {health.get('model') or ''}")
    if sample:
        print(f"Test reply   : {sample[:60]}")
    print(
        f"Power        : {power.source} {'' if power.percent is None else f'{power.percent}%'}  eco={power.eco}"
    )
    print(f"Playbook     : {len(index)} sections indexed")
    print(
        f"Audit log    : {settings.audit_dir.resolve()} ({'on' if settings.audit_enabled else 'off'})"
    )
    print(
        f"Access PIN   : {'set' if settings.access_pin else 'NOT SET (anyone on this network can use the box)'}"
    )
    return 0 if ok else 1


def cmd_eval(args: argparse.Namespace) -> int:
    from .evals import load_cases, run_suite, suite_id, write_report
    from .retrieval import BM25Index
    from .server import make_backend

    settings = _settings(args)
    backend = make_backend(settings)
    cases = load_cases(Path(args.cases))
    if args.only:
        cases = [c for c in cases if c["task"] == args.only]
    index = BM25Index.from_dirs(settings.knowledge_dirs)

    async def go():
        try:
            return await run_suite(
                backend,
                cases,
                index,
                max_tokens=settings.max_tokens,
                temperature=settings.temperature,
            )
        finally:
            await backend.aclose()

    results = asyncio.run(go())
    model = "mock" if settings.backend == "mock" else settings.llm_model
    report = write_report(
        results,
        Path(args.out),
        backend=settings.backend,
        model=model,
        suite=suite_id(Path(args.cases)),
    )
    passed = sum(r.passed for r in results)
    for r in results:
        print(
            f"{'PASS' if r.passed else 'FAIL'}  {r.case_id:<14} {r.task:<11} {r.latency_ms:>6} ms  {'; '.join(r.notes)}"
        )
    print(f"\n{passed}/{len(results)} cases passed. Report: {report}")
    return 0 if passed == len(results) or not args.strict else 1


def cmd_keygen(args: argparse.Namespace) -> int:
    from .updates import generate_keypair

    priv, pub = generate_keypair(Path(args.out))
    print(f"Private signing key (keep offline, never put it on a box): {priv}")
    print(f"Public key (install on every box):                     {pub}")
    return 0


def cmd_bundle(args: argparse.Namespace) -> int:
    from .updates import BundleError, apply_bundle, build_bundle, verify_bundle

    try:
        if args.action == "build":
            m = build_bundle(
                Path(args.source), Path(args.out), Path(args.key), args.name, args.version
            )
            print(f"Built {args.out}: {m.name} {m.version}, {len(m.files)} files, signed.")
        elif args.action == "verify":
            m = verify_bundle(Path(args.bundle), Path(args.pubkey))
            print(f"Genuine: {m.name} {m.version} ({len(m.files)} files, created {m.created})")
        elif args.action == "apply":
            target = apply_bundle(Path(args.bundle), Path(args.pubkey), Path(args.dest))
            print(f"Installed to {target}")
    except BundleError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    return 0


def _latest_report(directory: Path) -> Path:
    reports = sorted(Path(directory).glob("report-*.json"))
    if not reports:
        raise SystemExit(f"No evaluation report in {directory}. Run 'ikshif eval' first.")
    return reports[-1]


def cmd_label(args: argparse.Namespace) -> int:
    import json

    from .labels import (
        LabelError,
        build_label,
        label_markdown,
        merge_labels,
        sign_label,
        verify_label,
    )

    try:
        if args.action == "build":
            report = Path(args.report) if args.report else _latest_report(Path(args.reports))
            label = build_label(
                report,
                reviewed_by=args.reviewed_by,
                clinic=args.clinic or "",
                hardware=args.hardware or "",
                min_pass=args.min_pass,
            )
            if args.key:
                label = sign_label(label, Path(args.key))
            out = Path(args.out)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(label, ensure_ascii=False, indent=2), encoding="utf-8")
            out.with_suffix(".md").write_text(label_markdown(label), encoding="utf-8")
            print(label_markdown(label))
            print(f"Saved {out} and {out.with_suffix('.md')}")
        elif args.action == "verify":
            label = json.loads(Path(args.label).read_text(encoding="utf-8"))
            ok = verify_label(label, Path(args.pubkey))
            print("Genuine label" if ok else "NOT GENUINE: signature missing or does not match")
            return 0 if ok else 2
        elif args.action == "merge":
            labels = [json.loads(Path(p).read_text(encoding="utf-8")) for p in args.labels]
            if args.trusted_keys:
                keys = list(Path(args.trusted_keys).glob("*.pem"))
                labels = [lab for lab in labels if any(verify_label(lab, k) for k in keys)]
            table = merge_labels(labels, min_pass=args.min_pass)
            if args.out:
                Path(args.out).write_text(table, encoding="utf-8")
            print(table)
    except LabelError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    return 0


def cmd_data(args: argparse.Namespace) -> int:
    from .corrections import CorrectionStore

    settings = _settings(args)
    store = CorrectionStore(settings.corrections_dir, enabled=True)
    if args.action == "count":
        print(f"{store.count()} consented corrections in {store.path}")
    elif args.action == "export":
        n = store.export(Path(args.out), Path(args.terms) if args.terms else None)
        print(f"Exported {n} records to {args.out}")
    elif args.action == "withdraw":
        if store.withdraw(args.receipt):
            print(f"Withdrawn: {args.receipt.upper()} deleted.")
        else:
            print(f"No record with receipt {args.receipt}", file=sys.stderr)
            return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="ikshif", description="Offline Arabic AI for clinic paperwork."
    )
    p.add_argument("--version", action="version", version=f"ikshif {__version__}")
    p.add_argument("--config", help="path to ikshif.toml")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("serve", help="run the web app for clinic staff")
    s.add_argument(
        "--mock", action="store_true", help="use the built-in mock model (no download needed)"
    )
    s.add_argument("--host")
    s.add_argument("--port", type=int)
    s.add_argument("--llm-base-url", dest="llm_base_url")
    s.add_argument(
        "--llm-model",
        dest="llm_model",
        help="model name the server expects (Ollama: e.g. qwen3.5:9b)",
    )
    s.set_defaults(func=cmd_serve)

    c = sub.add_parser("check", help="check the model server, power and playbook")
    c.add_argument("--mock", action="store_true")
    c.add_argument("--llm-base-url", dest="llm_base_url")
    c.add_argument(
        "--llm-model",
        dest="llm_model",
        help="model name the server expects (Ollama: e.g. qwen3.5:9b)",
    )
    c.set_defaults(func=cmd_check)

    e = sub.add_parser("eval", help="run the Arabic clinic-task test suite")
    e.add_argument("--mock", action="store_true")
    e.add_argument("--llm-base-url", dest="llm_base_url")
    e.add_argument(
        "--llm-model",
        dest="llm_model",
        help="model name the server expects (Ollama: e.g. qwen3.5:9b)",
    )
    e.add_argument("--cases", default="evals/cases")
    e.add_argument("--out", default="evals/reports")
    e.add_argument("--only", help="run one task only, e.g. visit_note")
    e.add_argument("--strict", action="store_true", help="exit non-zero if any case fails")
    e.set_defaults(func=cmd_eval)

    k = sub.add_parser("keygen", help="create an Ed25519 key pair for signing updates")
    k.add_argument("--out", default="keys")
    k.set_defaults(func=cmd_keygen)

    b = sub.add_parser("bundle", help="build, verify or apply signed offline update bundles")
    bsub = b.add_subparsers(dest="action", required=True)
    bb = bsub.add_parser("build")
    bb.add_argument("source")
    bb.add_argument("--key", required=True)
    bb.add_argument("--out", required=True)
    bb.add_argument("--name", required=True)
    bb.add_argument("--version", required=True)
    bv = bsub.add_parser("verify")
    bv.add_argument("bundle")
    bv.add_argument("--pubkey", required=True)
    ba = bsub.add_parser("apply")
    ba.add_argument("bundle")
    ba.add_argument("--pubkey", required=True)
    ba.add_argument("--dest", required=True)
    b.set_defaults(func=cmd_bundle)

    lab = sub.add_parser("label", help="issue, verify or merge model fitness labels")
    lsub = lab.add_subparsers(dest="action", required=True)
    lb = lsub.add_parser("build", help="turn an evaluation report into a fitness label")
    lb.add_argument("--report", help="report JSON (default: the latest in --reports)")
    lb.add_argument("--reports", default="evals/reports")
    lb.add_argument(
        "--reviewed-by", required=True, help='who reviewed the results, e.g. "Dr. A, clinic lead"'
    )
    lb.add_argument("--clinic", help="clinic name or pseudonym")
    lb.add_argument("--hardware", help='e.g. "mini-PC, 8 GB RAM, no GPU"')
    lb.add_argument("--key", help="Ed25519 private key to sign the label")
    lb.add_argument("--min-pass", type=float, default=0.9)
    lb.add_argument("--out", default="labels/label.json")
    lv = lsub.add_parser("verify")
    lv.add_argument("label")
    lv.add_argument("--pubkey", required=True)
    lm = lsub.add_parser("merge", help="combine labels from many clinics")
    lm.add_argument("labels", nargs="+")
    lm.add_argument(
        "--trusted-keys", help="folder of public keys; unsigned or unknown labels are skipped"
    )
    lm.add_argument("--min-pass", type=float, default=0.9)
    lm.add_argument("--out")
    lab.set_defaults(func=cmd_label)

    d = sub.add_parser("data", help="manage the clinic-owned dataset of consented corrections")
    dsub = d.add_subparsers(dest="action", required=True)
    dsub.add_parser("count")
    de = dsub.add_parser("export")
    de.add_argument("--out", required=True)
    de.add_argument("--terms", help="the co-op data terms to embed in the export")
    dw = dsub.add_parser("withdraw")
    dw.add_argument("receipt")
    d.set_defaults(func=cmd_data)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
