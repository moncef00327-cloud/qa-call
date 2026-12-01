import base64
import importlib
import json

import pytest

WS = "wss://quantum-aether-voice-lszs79zf.livekit.cloud"


def _fresh_client(monkeypatch, with_keys=True):
    if with_keys:
        monkeypatch.setenv("LIVEKIT_API_KEY", "APItestkey")
        monkeypatch.setenv("LIVEKIT_API_SECRET", "secretsecretsecretsecretsecret0123456789")
    else:
        monkeypatch.delenv("LIVEKIT_API_KEY", raising=False)
        monkeypatch.delenv("LIVEKIT_API_SECRET", raising=False)
    import app as appmod
    importlib.reload(appmod)
    return appmod.create_app().test_client()


@pytest.fixture
def client(monkeypatch):
    return _fresh_client(monkeypatch, with_keys=True)


def _jwt_payload(jwt_str):
    part = jwt_str.split(".")[1]
    part += "=" * (-len(part) % 4)
    return json.loads(base64.urlsafe_b64decode(part))


def test_token_201_has_server_url_and_jwt(client):
    r = client.post("/api/voice/token", json={})
    assert r.status_code == 201
    data = r.get_json()
    assert data["server_url"] == WS
    assert isinstance(data["participant_token"], str) and len(data["participant_token"]) > 20


def test_token_dispatches_agent_with_metadata(client):
    r = client.post("/api/voice/token", json={"customer_name": "Sara", "customer_country": "SA"})
    raw = json.dumps(_jwt_payload(r.get_json()["participant_token"]))
    assert "customer-support-11b8" in raw
    assert "Sara" in raw


def test_token_cors_preflight_allowed_origin(client):
    ok = client.options("/api/voice/token", headers={"Origin": "https://ather-quantum.com"})
    assert ok.headers.get("Access-Control-Allow-Origin") == "https://ather-quantum.com"
    bad = client.options("/api/voice/token", headers={"Origin": "https://evil.example"})
    assert bad.headers.get("Access-Control-Allow-Origin") is None


def test_token_rate_limited(client):
    codes = [
        client.post("/api/voice/token", json={}, environ_overrides={"REMOTE_ADDR": "9.9.9.9"}).status_code
        for _ in range(11)
    ]
    assert 429 in codes
    assert codes.count(201) <= 10


def test_token_rate_limit_is_per_forwarded_ip(client):
    # Behind Caddy, remote_addr is always 127.0.0.1; the limiter must key on the
    # forwarded client IP, so distinct callers do NOT share one global bucket.
    oks = sum(
        client.post("/api/voice/token", json={}, headers={"X-Forwarded-For": "203.0.113.%d" % i}).status_code == 201
        for i in range(15)
    )
    assert oks == 15
    same = [
        client.post("/api/voice/token", json={}, headers={"X-Forwarded-For": "198.51.100.7"}).status_code
        for _ in range(11)
    ]
    assert 429 in same


def test_token_metadata_from_query(client):
    r = client.post("/api/voice/token?n=Khaled&c=AE", json={})
    raw = json.dumps(_jwt_payload(r.get_json()["participant_token"]))
    assert "Khaled" in raw


def test_token_503_when_keys_missing(monkeypatch):
    c = _fresh_client(monkeypatch, with_keys=False)
    r = c.post("/api/voice/token", json={})
    assert r.status_code == 503
    assert "traceback" not in r.get_data(as_text=True).lower()
