import json

from fastapi.testclient import TestClient

from ikshif.llm import BackendError
from ikshif.server import create_app


def events(response):
    out = []
    for block in response.text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        out.append((lines["event"], json.loads(lines["data"])))
    return out


def test_index_and_tasks(settings):
    client = TestClient(create_app(settings))
    page = client.get("/")
    assert page.status_code == 200 and "اكشف" in page.text
    assert "Content-Security-Policy" in page.headers
    tasks = client.get("/api/tasks").json()["tasks"]
    assert [t["id"] for t in tasks] == ["visit_note", "referral", "playbook"]


def test_translation_is_off_until_the_clinic_switches_it_on(settings):
    client = TestClient(create_app(settings))
    body = {"task": "translate", "values": {"target": "msa", "text": "مرحبا"}}
    assert client.post("/api/run", json=body).status_code == 403
    assert client.get("/api/status").json()["disabled_tasks"] == ["translate"]
    settings.disabled_tasks = ""
    client = TestClient(create_app(settings))
    ids = [t["id"] for t in client.get("/api/tasks").json()["tasks"]]
    assert ids == ["visit_note", "referral", "translate", "playbook"]
    assert client.post("/api/run", json=body).status_code == 200


def test_status(settings):
    status = TestClient(create_app(settings)).get("/api/status").json()
    assert status["model"]["ok"] is True
    assert status["backend"] == "mock"
    assert status["knowledge_sections"] > 0
    assert set(status["power"]) == {"source", "percent", "eco"}


def test_run_streams_a_draft_and_audits_metadata_only(settings):
    client = TestClient(create_app(settings))
    notes = "سيدة ٣٤ سنة عندها كحة. الحرارة ٣٨.٥"
    res = client.post("/api/run", json={"task": "visit_note", "values": {"notes": notes}})
    assert res.status_code == 200
    evs = events(res)
    assert evs[0][0] == "meta" and evs[-1][0] == "done"
    text = "".join(d["text"] for e, d in evs if e == "delta")
    assert "## الشكوى الرئيسية" in text
    run_id = evs[0][1]["run_id"]
    assert client.post("/api/signoff", json={"run_id": run_id}).json() == {"ok": True}

    audit_text = "".join(p.read_text(encoding="utf-8") for p in settings.audit_dir.glob("*.jsonl"))
    assert "كحة" not in audit_text and "38.5" not in audit_text and "٣٨" not in audit_text
    assert '"event": "draft"' in audit_text and '"event": "signoff"' in audit_text
    assert client.get("/api/status").json()["today"] == {"drafts": 1, "signed_off": 1}


def test_playbook_run_returns_citations(settings):
    client = TestClient(create_app(settings))
    res = client.post(
        "/api/run",
        json={"task": "playbook", "values": {"question": "ماذا أفعل إذا انقطعت الكهرباء؟"}},
    )
    meta = events(res)[0][1]
    assert meta["citations"] and meta["citations"][0]["citation"].startswith("02-power.md")


def test_bad_requests(settings):
    client = TestClient(create_app(settings))
    assert client.post("/api/run", json={"task": "nope", "values": {}}).status_code == 404
    assert client.post("/api/run", json={"task": "visit_note", "values": {}}).status_code == 422
    long = "ا" * 5000
    assert (
        client.post("/api/run", json={"task": "visit_note", "values": {"notes": long}}).status_code
        == 422
    )


def test_backend_failure_is_reported_not_crashed(settings):
    class Down:
        name = "openai"

        async def stream(self, *a, **k):
            raise BackendError("Cannot reach the local model server")
            yield ""  # pragma: no cover

        async def health(self):
            return {"ok": False, "model": None}

        async def aclose(self):
            return None

    client = TestClient(create_app(settings, backend=Down()))
    evs = events(client.post("/api/run", json={"task": "visit_note", "values": {"notes": "x"}}))
    assert ("error" in [e for e, _ in evs]) and evs[-1][0] == "error"


def test_pin_protects_the_api(settings):
    settings.access_pin = "2468"
    client = TestClient(create_app(settings))
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/tasks").status_code == 401
    assert client.post("/api/login", json={"pin": "0000"}).status_code == 401
    assert client.post("/api/login", json={"pin": "2468"}).status_code == 200
    assert client.get("/api/tasks").status_code == 200


def test_eco_mode_is_reported(settings):
    settings.force_eco = True
    settings.disabled_tasks = ""
    client = TestClient(create_app(settings))
    evs = events(
        client.post(
            "/api/run", json={"task": "translate", "values": {"target": "msa", "text": "مرحبا"}}
        )
    )
    assert evs[0][1]["eco"] is True


def test_demo_mode_caps_input_rate_limits_and_refuses_corrections(settings):
    settings.demo_mode = True
    settings.corrections_enabled = True
    settings.demo_runs_per_minute = 2
    client = TestClient(create_app(settings))
    status = client.get("/api/status").json()
    assert status["demo"] is True and status["corrections_enabled"] is False
    long = {"task": "visit_note", "values": {"notes": "ا" * 2001}}
    assert client.post("/api/run", json=long).status_code == 413
    body = {"task": "visit_note", "values": {"notes": "كحة من أسبوع"}}
    assert client.post("/api/run", json=body).status_code == 200
    assert client.post("/api/run", json=body).status_code == 200
    assert client.post("/api/run", json=body).status_code == 429


def test_every_task_has_english_interface_text():
    from ikshif.tasks import TASKS

    for task in TASKS.values():
        public = task.public()
        assert public["title_en"] and public["hint_en"], task.id
        for f in public["fields"]:
            assert f["label_en"], (task.id, f["name"])
            assert all(o["label_en"] for o in f["options"]), (task.id, f["name"])
