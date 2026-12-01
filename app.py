"""qa-voice: independent bridge service for the Sulafa LiveKit voice agent.

Serves the /call page and the /api/voice/* endpoints. Path-routed by Caddy
under ather-quantum.com (same origin). Keeps all LiveKit code out of the
payments app. The agent itself is owner-managed and not touched here.
"""
import os
import time
from collections import defaultdict

from flask import Flask, make_response, render_template, request
from werkzeug.middleware.proxy_fix import ProxyFix

ALLOWED_ORIGINS = {"https://ather-quantum.com", "https://moncef00327-cloud.github.io"}
RATE_LIMIT = int(os.environ.get("QA_VOICE_RATE_LIMIT", "10"))
RATE_WINDOW_SEC = 3600
WS_URL = os.environ.get("LIVEKIT_WS_URL", "wss://quantum-aether-voice-lszs79zf.livekit.cloud")
CALL_CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
    "connect-src 'self' https://quantum-aether-voice-lszs79zf.livekit.cloud "
    "wss://quantum-aether-voice-lszs79zf.livekit.cloud https://*.livekit.cloud wss://*.livekit.cloud; "
    "media-src 'self' blob:; base-uri 'none'; frame-ancestors 'none'"
)

# Privacy line is the honest one approved 2026-11-30: written summary kept, audio not recorded.
STRINGS = {
    "ar": {"dir": "rtl", "title": "اتصل بفريق Quantum Aether", "ready": "جاهز للاتصال",
           "call": "اتصل بالمساعدة", "hang": "إنهاء", "connecting": "جارٍ الاتصال…", "live": "متصل — تفضّل بالحديث",
           "ended": "انتهت المكالمة", "ending": "جارٍ الإنهاء…", "err": "تعذّر الاتصال، حاول مرة أخرى",
           "nolib": "تعذّر تحميل المكتبة — حدّث الصفحة",
           "privacy": "لا نسجّل الصوت، ونحفظ ملخصاً مكتوباً للمكالمة لمتابعة طلبك. المدة القصوى ٤ دقائق."},
    "en": {"dir": "ltr", "title": "Call the Quantum Aether team", "ready": "Ready to call",
           "call": "Call for help", "hang": "Hang up", "connecting": "Connecting…", "live": "Connected — go ahead",
           "ended": "Call ended", "ending": "Ending…", "err": "Could not connect, please try again",
           "nolib": "Could not load the library — refresh the page",
           "privacy": "We don't record audio; we keep a written summary of the call to follow up your request. Max 4 minutes."},
    "de": {"dir": "ltr", "title": "Rufen Sie das Quantum-Aether-Team an", "ready": "Bereit zum Anruf",
           "call": "Hilfe anrufen", "hang": "Auflegen", "connecting": "Verbinden…", "live": "Verbunden — sprechen Sie",
           "ended": "Anruf beendet", "ending": "Beenden…", "err": "Verbindung fehlgeschlagen, bitte erneut versuchen",
           "nolib": "Bibliothek konnte nicht geladen werden — Seite neu laden",
           "privacy": "Wir zeichnen kein Audio auf; wir speichern eine schriftliche Zusammenfassung des Anrufs, um Ihre Anfrage zu bearbeiten. Max. 4 Minuten."},
}


def create_app():
    app = Flask(__name__)
    # Behind Caddy (one trusted proxy hop); trust its X-Forwarded-For so request.remote_addr
    # is the real client IP, not 127.0.0.1 — otherwise the per-IP limiter is a global bucket.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1)
    hits = defaultdict(list)

    def cors(resp):
        origin = request.headers.get("Origin")
        if origin in ALLOWED_ORIGINS:
            resp.headers["Access-Control-Allow-Origin"] = origin
            resp.headers["Vary"] = "Origin"
            resp.headers["Access-Control-Allow-Methods"] = "POST, OPTIONS"
            resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
            resp.headers["Access-Control-Max-Age"] = "600"
        return resp

    def rate_limited(ip):
        now = time.time()
        hits[ip] = [t for t in hits[ip] if now - t < RATE_WINDOW_SEC]
        if len(hits[ip]) >= RATE_LIMIT:
            return True
        hits[ip].append(now)
        return False

    @app.route("/api/voice/token", methods=["POST", "OPTIONS"])
    def token():
        if request.method == "OPTIONS":
            return cors(make_response("", 204))
        from flask import jsonify

        if rate_limited(request.remote_addr or "?"):
            return cors(make_response(jsonify(error="rate_limited"), 429))
        from voice_token import mint_token

        params = {**request.args.to_dict(), **(request.get_json(silent=True) or {})}
        if params.get("n") and not params.get("customer_name"):
            params["customer_name"] = params["n"]
        if params.get("c") and not params.get("customer_country"):
            params["customer_country"] = params["c"]
        data, status = mint_token(params)
        return cors(make_response(jsonify(data), status))

    @app.route("/call")
    def call():
        lang = request.args.get("lang", "ar")
        if lang not in STRINGS:
            lang = "ar"
        resp = make_response(render_template("call.html", lang=lang, t=STRINGS[lang], ws=WS_URL))
        resp.headers["Content-Security-Policy"] = CALL_CSP
        resp.headers["Permissions-Policy"] = "microphone=(self)"
        return resp

    @app.route("/api/voice/summary", methods=["POST"])
    def summary():
        from flask import jsonify
        import voice_summary

        secret = os.environ.get("QA_VOICE_SUMMARY_SECRET", "")
        if not secret or request.headers.get("X-Voice-Secret") != secret:
            return jsonify(error="unauthorized"), 401
        payload = request.get_json(silent=True) or {}
        voice_summary.log_first_payload(payload)
        lead = voice_summary.parse_summary(payload)
        try:
            status = voice_summary.forward_lead(lead)
        except Exception:
            app.logger.exception("voice summary bridge failed")
            return jsonify(error="bridge_unavailable"), 502
        if status >= 300:
            return jsonify(error="bridge_error", upstream=status), 502
        return jsonify(ok=True), 200

    return app


app = create_app()
