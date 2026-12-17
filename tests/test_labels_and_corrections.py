import json

import pytest
from fastapi.testclient import TestClient

from ikshif.cli import main
from ikshif.corrections import CorrectionError, CorrectionStore
from ikshif.labels import build_label, label_markdown, merge_labels, sign_label, verify_label
from ikshif.server import create_app
from ikshif.updates import generate_keypair


def _report(tmp_path, backend="openai", model="qwen3.5-4b", failing_invented=False):
    results = [
        {
            "case_id": "a",
            "task": "visit_note",
            "dialect": "egyptian",
            "passed": True,
            "checks": {"sections": True},
            "latency_ms": 900,
            "output": "SECRET OUTPUT",
            "notes": [],
        },
        {
            "case_id": "b",
            "task": "visit_note",
            "dialect": "sudanese",
            "passed": not failing_invented,
            "checks": {"excludes:كوارتم": not failing_invented},
            "latency_ms": 1100,
            "output": "x",
            "notes": [],
        },
        {
            "case_id": "c",
            "task": "translate",
            "dialect": "sudanese",
            "passed": False,
            "checks": {"arabic": False},
            "latency_ms": 700,
            "output": "y",
            "notes": [],
        },
    ]
    path = tmp_path / f"report-{model}.json"
    path.write_text(
        json.dumps(
            {
                "date": "20271001-120000",
                "backend": backend,
                "model": model,
                "suite": "abc123",
                "results": results,
            }
        ),
        encoding="utf-8",
    )
    return path


def test_label_summarises_counts_only(tmp_path):
    label = build_label(
        _report(tmp_path), reviewed_by="Dr. Test", clinic="Clinic A", hardware="mini-PC"
    )
    assert label["tasks"]["visit_note"] == {
        "cases": 2,
        "passed": 2,
        "invented": 0,
        "verdict": "fit",
    }
    assert label["tasks"]["translate"]["verdict"] == "not_yet_fit"
    assert label["dialects"]["sudanese"] == {"cases": 2, "passed": 1}
    assert "SECRET OUTPUT" not in json.dumps(label, ensure_ascii=False)
    md = label_markdown(label)
    assert "Fit for use" in md and "صالح للاستخدام" in md and "counts only" in md


def test_one_invented_fact_blocks_a_fit_verdict(tmp_path):
    label = build_label(
        _report(tmp_path, failing_invented=True), reviewed_by="Dr. Test", min_pass=0.5
    )
    assert label["tasks"]["visit_note"]["invented"] == 1
    assert label["tasks"]["visit_note"]["verdict"] == "not_yet_fit"


def test_mock_reports_never_claim_fitness(tmp_path):
    label = build_label(_report(tmp_path, backend="mock", model="mock"), reviewed_by="CI")
    assert {t["verdict"] for t in label["tasks"].values()} == {"pipeline_test"}


def test_label_signature(tmp_path):
    priv, pub = generate_keypair(tmp_path / "k")
    signed = sign_label(build_label(_report(tmp_path), reviewed_by="Dr. Test"), priv)
    assert verify_label(signed, pub)
    signed["tasks"]["translate"]["passed"] = 1
    assert not verify_label(signed, pub)


def test_merge_combines_clinics(tmp_path):
    a = build_label(_report(tmp_path), reviewed_by="x", clinic="A")
    b = build_label(_report(tmp_path), reviewed_by="y", clinic="B")
    mock = build_label(_report(tmp_path, backend="mock", model="mock"), reviewed_by="CI")
    table = merge_labels([a, b, mock])
    assert "| `qwen3.5-4b` | `abc123` | 2 | Visit note | 4 / 4 | 0 | Fit for use" in table
    assert "mock" not in table.split("\n", 4)[-1]


def test_cli_label_build_and_verify(tmp_path, capsys):
    priv, pub = generate_keypair(tmp_path / "k")
    report = _report(tmp_path)
    out = tmp_path / "labels" / "label.json"
    assert (
        main(
            [
                "label",
                "build",
                "--report",
                str(report),
                "--reviewed-by",
                "Dr. Test",
                "--key",
                str(priv),
                "--out",
                str(out),
            ]
        )
        == 0
    )
    assert out.with_suffix(".md").is_file()
    assert main(["label", "verify", str(out), "--pubkey", str(pub)]) == 0
    assert "Genuine label" in capsys.readouterr().out


def test_correction_store_requires_opt_in_and_consent(tmp_path):
    off = CorrectionStore(tmp_path / "c", enabled=False)
    with pytest.raises(CorrectionError, match="switched off"):
        off.add(task="visit_note", draft="a", corrected="b", consent=True, deidentified=True)
    store = CorrectionStore(tmp_path / "c", enabled=True)
    with pytest.raises(CorrectionError, match="consent"):
        store.add(task="visit_note", draft="a", corrected="b", consent=False, deidentified=True)
    with pytest.raises(CorrectionError, match="no correction"):
        store.add(
            task="visit_note", draft="same", corrected="same", consent=True, deidentified=True
        )


def test_correction_is_redacted_and_withdrawable(tmp_path):
    store = CorrectionStore(tmp_path / "c", enabled=True)
    receipt = store.add(
        task="visit_note",
        draft="الحرارة 38",
        corrected="الحرارة 38.5، رقم الهاتف 01012345678",
        consent=True,
        deidentified=True,
    )
    raw = store.path.read_text(encoding="utf-8")
    assert "01012345678" not in raw and "[phone]" in raw and receipt.redactions == 1
    assert len(receipt.code) == 9 and receipt.code[4] == "-"
    assert store.count() == 1
    assert store.withdraw(receipt.code.lower()) is True
    assert store.count() == 0
    assert store.withdraw(receipt.code) is False


def test_export_carries_terms(tmp_path):
    store = CorrectionStore(tmp_path / "c", enabled=True)
    store.add(task="referral", draft="a", corrected="b", consent=True, deidentified=True)
    terms = tmp_path / "terms.md"
    terms.write_text("Non-commercial research only.", encoding="utf-8")
    out = tmp_path / "export.jsonl"
    assert store.export(out, terms) == 1
    header = json.loads(out.read_text(encoding="utf-8").splitlines()[0])["_header"]
    assert (
        header["terms"] == "Non-commercial research only."
        and "withdraw" in header["withdrawal"].lower()
    )


def test_corrections_api(settings):
    client = TestClient(create_app(settings))
    body = {
        "run_id": "r" * 16,
        "task": "visit_note",
        "draft": "a",
        "corrected": "b",
        "consent": True,
        "deidentified": True,
    }
    assert client.get("/api/status").json()["corrections_enabled"] is False
    assert client.post("/api/corrections", json=body).status_code == 403

    settings.corrections_enabled = True
    client = TestClient(create_app(settings))
    assert client.post("/api/corrections", json={**body, "consent": False}).status_code == 422
    res = client.post("/api/corrections", json=body)
    assert res.status_code == 200
    receipt = res.json()["receipt"]
    assert client.post("/api/corrections/withdraw", json={"receipt": receipt}).json() == {
        "ok": True
    }
    assert client.post("/api/corrections/withdraw", json={"receipt": receipt}).status_code == 404
    audit = "".join(p.read_text(encoding="utf-8") for p in settings.audit_dir.glob("*.jsonl"))
    assert '"event": "correction"' in audit and '"event": "withdrawal"' in audit
