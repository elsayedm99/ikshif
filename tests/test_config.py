from pathlib import Path

from ikshif.config import Settings


def test_defaults_are_local_only():
    s = Settings()
    assert s.llm_base_url.startswith("http://127.0.0.1")
    assert s.disable_thinking is True


def test_toml_then_env_then_overrides(tmp_path, monkeypatch):
    cfg = tmp_path / "ikshif.toml"
    cfg.write_text(
        'clinic_name = "عيادة النور"\nport = 9000\nforce_eco = true\nknowledge_dirs = ["/a", "/b"]\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("IKSHIF_PORT", "9100")
    monkeypatch.setenv("IKSHIF_AUDIT_ENABLED", "no")
    s = Settings.load(cfg, backend="mock")
    assert s.clinic_name == "عيادة النور"
    assert s.port == 9100
    assert s.force_eco is True and s.audit_enabled is False
    assert s.knowledge_dirs == [Path("/a"), Path("/b")]
    assert s.backend == "mock"
