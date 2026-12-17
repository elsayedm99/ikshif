import io
import tarfile

import pytest

from ikshif.cli import main
from ikshif.config import Settings
from ikshif.evals import load_cases, run_suite, score, write_report
from ikshif.llm import MockBackend
from ikshif.power import read_power
from ikshif.retrieval import BM25Index
from ikshif.updates import (
    BundleError,
    apply_bundle,
    build_bundle,
    generate_keypair,
    verify_bundle,
)

from .conftest import ROOT


@pytest.fixture
def keys(tmp_path):
    return generate_keypair(tmp_path / "keys")


@pytest.fixture
def payload(tmp_path):
    src = tmp_path / "payload"
    (src / "playbook").mkdir(parents=True)
    (src / "playbook" / "06-new.md").write_text("# جديد\n\nصفحة جديدة", encoding="utf-8")
    (src / "prompts.json").write_text('{"v": 2}', encoding="utf-8")
    return src


def test_bundle_roundtrip(tmp_path, keys, payload):
    priv, pub = keys
    bundle = tmp_path / "update.tar.gz"
    manifest = build_bundle(payload, bundle, priv, "playbook", "2027.01")
    assert {f["path"] for f in manifest.files} == {"playbook/06-new.md", "prompts.json"}
    assert verify_bundle(bundle, pub).version == "2027.01"
    target = apply_bundle(bundle, pub, tmp_path / "box")
    assert (target / "playbook" / "06-new.md").read_text(encoding="utf-8").startswith("# جديد")
    assert (tmp_path / "box" / "current").read_text().strip() == "playbook-2027.01"
    with pytest.raises(BundleError, match="already installed"):
        apply_bundle(bundle, pub, tmp_path / "box")


def test_bundle_rejects_wrong_key(tmp_path, keys, payload):
    priv, _ = keys
    _, other_pub = generate_keypair(tmp_path / "other")
    bundle = tmp_path / "u.tar.gz"
    build_bundle(payload, bundle, priv, "x", "1")
    with pytest.raises(BundleError, match="Signature"):
        verify_bundle(bundle, other_pub)


def test_bundle_rejects_tampered_file(tmp_path, keys, payload):
    priv, pub = keys
    bundle = tmp_path / "u.tar.gz"
    build_bundle(payload, bundle, priv, "x", "1")
    # Rebuild the archive with one file altered but the original manifest and signature.
    tampered = tmp_path / "t.tar.gz"
    with tarfile.open(bundle, "r:gz") as src, tarfile.open(tampered, "w:gz") as dst:
        for m in src.getmembers():
            data = src.extractfile(m).read()
            if m.name == "files/prompts.json":
                data = b'{"v": 666}'
                m.size = len(data)
            dst.addfile(m, io.BytesIO(data))
    with pytest.raises(BundleError, match="altered"):
        verify_bundle(tampered, pub)


def test_bundle_rejects_path_traversal(tmp_path, keys):
    _, pub = keys
    evil = tmp_path / "evil.tar.gz"
    with tarfile.open(evil, "w:gz") as tar:
        info = tarfile.TarInfo("../../etc/passwd")
        info.size = 1
        tar.addfile(info, io.BytesIO(b"x"))
    with pytest.raises(BundleError, match="Unsafe path"):
        verify_bundle(evil, pub)


def _fake_supply(root, name, **files):
    d = root / name
    d.mkdir(parents=True)
    for k, v in files.items():
        (d / k).write_text(v)


def test_power_reads_sysfs(tmp_path):
    root = tmp_path / "ps"
    _fake_supply(root, "BAT0", type="Battery", capacity="25", status="Discharging")
    _fake_supply(root, "AC", type="Mains", online="0")
    state = read_power(30, root=root)
    assert state.source == "battery" and state.percent == 25 and state.eco is True
    assert read_power(20, root=root).eco is False
    assert read_power(30, root=tmp_path / "none").source == "unknown"
    assert read_power(30, force_eco=True, root=tmp_path / "none").eco is True


def test_cases_are_valid_and_score_works():
    cases = load_cases(ROOT / "evals" / "cases")
    assert len(cases) >= 12
    assert {c["task"] for c in cases} == {"visit_note", "referral", "translate", "playbook"}
    case = {
        "id": "t",
        "task": "translate",
        "values": {"target": "en", "text": "٧ أيام"},
        "must_include": ["7", ["morning", "day"]],
        "expect_no_new_numbers": True,
    }
    checks, notes = score(case, "Take it for 7 days")
    assert all(checks.values()) and not notes
    checks, _ = score(case, "Take it for 10 days")
    assert not checks["no_new_numbers"]


async def test_suite_runs_end_to_end_on_mock(tmp_path):
    settings = Settings(backend="mock", mock_delay_s=0)
    cases = load_cases(ROOT / "evals" / "cases")
    results = await run_suite(
        MockBackend(settings), cases, BM25Index.from_dirs(settings.knowledge_dirs)
    )
    assert len(results) == len(cases)
    report = write_report(results, tmp_path, backend="mock", model="mock")
    text = report.read_text(encoding="utf-8")
    assert "mock backend" in text and "| Case |" in text


def test_cli_keygen_and_bundle(tmp_path, payload, capsys):
    assert main(["keygen", "--out", str(tmp_path / "k")]) == 0
    out = tmp_path / "b.tar.gz"
    assert (
        main(
            [
                "bundle",
                "build",
                str(payload),
                "--key",
                str(tmp_path / "k" / "signing-key.pem"),
                "--out",
                str(out),
                "--name",
                "pb",
                "--version",
                "1",
            ]
        )
        == 0
    )
    assert (
        main(
            ["bundle", "verify", str(out), "--pubkey", str(tmp_path / "k" / "signing-key.pub.pem")]
        )
        == 0
    )
    assert "Genuine" in capsys.readouterr().out
