"""Mint short-lived LiveKit call tokens that dispatch the Sulafa agent.

Keys are read from the environment at call time (never hardcoded). The agent
itself is managed by the owner in LiveKit Agent Builder and is not touched here.
"""
import json
import os
import secrets
from datetime import timedelta

from livekit import api

AGENT_NAME = "customer-support-11b8"
DEFAULT_WS_URL = "wss://quantum-aether-voice-lszs79zf.livekit.cloud"
TOKEN_TTL = timedelta(minutes=10)


def ws_url():
    return os.environ.get("LIVEKIT_WS_URL", DEFAULT_WS_URL)


def mint_token(body):
    """Return ({server_url, participant_token}, 201) or an error tuple.

    503 when the service is not configured (missing LiveKit keys), so callers
    get a clear status instead of a 500 / stack trace.
    """
    key = os.environ.get("LIVEKIT_API_KEY")
    secret = os.environ.get("LIVEKIT_API_SECRET")
    if not key or not secret:
        return {"error": "voice service not configured"}, 503

    room = "qa-web-" + secrets.token_urlsafe(8)
    identity = "caller-" + secrets.token_urlsafe(8)
    metadata = {
        "customer_name": (body or {}).get("customer_name"),
        "customer_country": (body or {}).get("customer_country"),
        "lang": (body or {}).get("lang"),
    }
    token = (
        api.AccessToken(key, secret)
        .with_identity(identity)
        .with_ttl(TOKEN_TTL)
        .with_grants(api.VideoGrants(room_join=True, room=room))
        .with_room_config(
            api.RoomConfiguration(
                agents=[api.RoomAgentDispatch(agent_name=AGENT_NAME, metadata=json.dumps(metadata))]
            )
        )
    )
    return {"server_url": ws_url(), "participant_token": token.to_jwt()}, 201
