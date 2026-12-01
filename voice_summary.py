"""Receive the end-of-call summary (web or phone) and forward it as a lead.

The summary secret is verified in the route. This module parses the (tolerant)
Agent-Builder payload and forwards the lead over the authenticated bridge to the
payments app, which owns the sales DB and the owner email.
"""
import logging
import os

import requests

log = logging.getLogger("qa_voice.summary")
_logged_first = False


def log_first_payload(payload):
    """Log the first raw payload once, to confirm Agent Builder's shape."""
    global _logged_first
    if not _logged_first:
        log.info("first voice summary payload: %s", payload)
        _logged_first = True


def _first(payload, *keys):
    for k in keys:
        v = payload.get(k)
        if v not in (None, ""):
            return v
    return None


def parse_summary(payload):
    p = payload or {}
    phone = _first(p, "phone", "caller_phone", "from", "from_number")
    has_page = any(p.get(k) for k in ("domain", "page", "url", "web"))
    source = _first(p, "source") or ("phone" if (phone and not has_page) else "web")
    return {
        "name": _first(p, "name", "customer_name", "caller_name"),
        "company": _first(p, "company", "organization", "org"),
        "email": _first(p, "email", "caller_email"),
        "phone": phone,
        "need": _first(p, "need", "intent", "reason", "request"),
        "summary": _first(p, "summary", "text", "transcript_summary", "notes"),
        "source": source,
        "call_time": _first(p, "call_time", "ended_at", "timestamp", "time"),
    }


def forward_lead(lead):
    """POST the lead to the payments app's internal bridge. Returns the status code."""
    base = os.environ.get("MAIN_BASE_URL", "http://127.0.0.1:8000")
    secret = os.environ.get("QA_BRIDGE_SECRET", "")
    r = requests.post(
        base + "/api/internal/voice-lead",
        json=lead,
        headers={"X-Bridge-Secret": secret},
        timeout=10,
    )
    return r.status_code
