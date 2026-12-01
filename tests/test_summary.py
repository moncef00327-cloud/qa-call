import importlib

import pytest

SECRET = "voicesecret123"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("QA_VOICE_SUMMARY_SECRET", SECRET)
    monkeypatch.setenv("MAIN_BASE_URL", "http://127.0.0.1:8000")
    monkeypatch.setenv("QA_BRIDGE_SECRET", "bridgesecret")
    import app as appmod
    importlib.reload(appmod)
    return appmod.create_app().test_client()


def test_summary_401_without_secret(client, monkeypatch):
    called = []
    import voice_summary
    monkeypatch.setattr(voice_summary, "forward_lead", lambda lead: called.append(lead) or 200)
    assert client.post("/api/voice/summary", json={"name": "X"}).status_code == 401
    assert client.post("/api/voice/summary", json={"name": "X"}, headers={"X-Voice-Secret": "wrong"}).status_code == 401
    assert called == []


def test_summary_forwards_lead(client, monkeypatch):
    captured = {}
    import voice_summary
    monkeypatch.setattr(voice_summary, "forward_lead", lambda lead: (captured.update(lead) or 200))
    r = client.post(
        "/api/voice/summary",
        headers={"X-Voice-Secret": SECRET},
        json={"name": "Sara", "company": "Acme", "email": "s@acme.com", "need": "pricing", "summary": "wants MSP", "domain": "acme.com"},
    )
    assert r.status_code == 200
    assert captured["name"] == "Sara"
    assert captured["company"] == "Acme"
    assert captured["source"] == "web"


def test_summary_phone_payload_no_page_fields(client, monkeypatch):
    captured = {}
    import voice_summary
    monkeypatch.setattr(voice_summary, "forward_lead", lambda lead: (captured.update(lead) or 200))
    r = client.post(
        "/api/voice/summary",
        headers={"X-Voice-Secret": SECRET},
        json={"from_number": "+14843174090", "summary": "called about audit"},
    )
    assert r.status_code == 200
    assert captured["source"] == "phone"
    assert captured["phone"] == "+14843174090"


def test_summary_bridge_failure_returns_5xx(client, monkeypatch):
    import voice_summary

    def boom(lead):
        raise RuntimeError("main app down")

    monkeypatch.setattr(voice_summary, "forward_lead", boom)
    r = client.post("/api/voice/summary", headers={"X-Voice-Secret": SECRET}, json={"name": "X"})
    assert 500 <= r.status_code < 600
