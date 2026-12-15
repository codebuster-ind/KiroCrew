"""Retain a live dashboard turn's owner for its own lesson writes.

The proof lives on the gateway-owned provider, not in the writable transcript.
It is usable only with that provider's current signed session token.
"""

from __future__ import annotations

import asyncio
import hmac
from dataclasses import dataclass, field
from typing import Any

from aiohttp import web

from kiro_crew.dashboard.token_auth_callers import caller_names_a_missing_slot
from kiro_crew.providers.acp import AcpProvider
from kiro_crew.session_token_sig import verify_session_token


@dataclass(frozen=True)
class _OwnerProof:
    key: str
    token: str = field(repr=False)
    app: str = ""


def record_turn_owner(state: Any, slot: Any, key: str, provider: Any) -> None:
    """Vouch for a live dashboard slot's actual provider, before its turn runs.

    A provider that ever sees a conflicting owner or key cannot vouch again;
    its ordinary turns still work, but missing-slot recovery remains refused.
    """
    try:
        if not key.startswith("dashboard:") or not isinstance(provider, AcpProvider):
            return
        if (
            state._slots.get(slot.key) is not slot
            or state.sessions.get_provider(key) is not provider
        ):
            return
        app = getattr(slot, "_app", None)
        token = getattr(provider.client, "session_identity_token", None)
        if not isinstance(app, str) or not isinstance(token, str) or not token:
            return
        proof = _OwnerProof(key, token, app)
        prior = getattr(provider, "_lesson_owner_proof", None)
        if prior is None:
            setattr(provider, "_lesson_owner_proof", proof)
        elif prior != proof:
            setattr(provider, "_lesson_owner_proof", False)
    except Exception:  # no proof is safer than interrupting the person's turn
        return


async def recovered_turn_owner(state: Any, request: web.Request, key: str) -> str | None:
    """Return an attested live turn's app, including ``""`` for a person.

    ``None`` means unknown. The signed token must be the *current provider's*
    token, not just one that once named the same key. Recheck the provider and
    slot after the off-loop signature read to reject replacement races.
    """
    token = request.headers.get("X-Session-Token", "")
    if not token:
        return None
    try:
        provider = state.sessions.get_provider(key)
        if not isinstance(provider, AcpProvider):
            return None
        proof = getattr(provider, "_lesson_owner_proof", None)
        if not isinstance(proof, _OwnerProof) or proof.key != key:
            return None
        current = getattr(provider.client, "session_identity_token", None)
        if not isinstance(current, str) or not hmac.compare_digest(
            token.encode("utf-8"), current.encode("utf-8")
        ):
            return None
        if not hmac.compare_digest(token.encode("utf-8"), proof.token.encode("utf-8")):
            return None
        claimed_app = request.get("app", "")
        if claimed_app and claimed_app != proof.app:
            return None
        verified_key = await asyncio.to_thread(verify_session_token, token)
        if verified_key != key:
            return None
        if state.sessions.get_provider(key) is not provider:
            return None
        if getattr(provider, "_lesson_owner_proof", None) is not proof:
            return None
        if getattr(provider.client, "session_identity_token", None) != token:
            return None
        if not caller_names_a_missing_slot(state._slots, key):
            return None
        return proof.app
    except Exception:  # identity lookup or verification failed: refuse
        return None
