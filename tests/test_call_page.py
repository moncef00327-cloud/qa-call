import importlib

import pytest


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("LIVEKIT_API_KEY", "APItestkey")
    monkeypatch.setenv("LIVEKIT_API_SECRET", "secretsecretsecretsecretsecret0123456789")
    import app as appmod
    importlib.reload(appmod)
    return appmod.create_app().test_client()


@pytest.mark.parametrize("lang", ["ar", "en", "de"])
def test_call_page_200_three_langs(client, lang):
    assert client.get(f"/call?lang={lang}").status_code == 200


def test_call_page_uses_our_token_endpoint(client):
    html = client.get("/call").get_data(as_text=True)
    assert 'TokenSource.endpoint("/api/voice/token' in html
    assert "developmentTokenServer" not in html


def test_call_page_selfhosted_client(client):
    html = client.get("/call").get_data(as_text=True)
    assert "/static/livekit-client.umd.min.js" in html
    assert "cdn.jsdelivr.net" not in html and "unpkg.com" not in html


def test_call_page_privacy_line(client):
    assert "schriftliche Zusammenfassung" in client.get("/call?lang=de").get_data(as_text=True)
    assert "written summary" in client.get("/call?lang=en").get_data(as_text=True)
    assert "ملخص" in client.get("/call?lang=ar").get_data(as_text=True)


def test_call_page_csp(client):
    r = client.get("/call")
    csp = r.headers.get("Content-Security-Policy", "")
    assert "connect-src" in csp
    assert "wss://quantum-aether-voice-lszs79zf.livekit.cloud" in csp
    assert "microphone=(self)" in r.headers.get("Permissions-Policy", "")
