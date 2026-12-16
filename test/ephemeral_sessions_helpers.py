"""Shared builders for the ephemeral-session tests.

``_make_state`` builds a ``DashboardState`` over a real ``ConversationLog``,
and ``_make_app`` serves the chat-slot and lessons routes for that state.
``test_ephemeral_sessions.py`` and ``test_ephemeral_sessions_recognition.py``
both import them.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from aiohttp import web
from chat_test_helpers import _make_ready_kiro_prerequisite

from kiro_crew.dashboard.state import DashboardState
from kiro_crew.history import ConversationLog


def _make_state(tmp_path, **kwargs):
    sessions = MagicMock(count=0)
    sessions.remove = AsyncMock()
    sessions.get_pid = MagicMock(return_value=None)
    state = DashboardState(
        sessions=sessions,
        crons=MagicMock(list_jobs=MagicMock(return_value=[]), status=MagicMock(return_value={})),
        # ``save_or_enrich`` returns one of inserted / enriched / unchanged, and the
        # lessons route echoes that word in its response body -- so the mock has to
        # answer with a real one rather than a MagicMock, which is not serializable.
        # Same fixture shape as ``test_api_input_validation.py``.
        lessons=MagicMock(
            load_all=MagicMock(return_value=[]),
            save_or_enrich=MagicMock(return_value="inserted"),
        ),
        start_time=0.0,
        conversation_log=ConversationLog(base_dir=tmp_path),
        **kwargs,
    )
    state.kiro_prerequisite_service = _make_ready_kiro_prerequisite()
    return state


def _make_app(state):
    from kiro_crew.dashboard.chat import (
        api_chat_slot_create,
        api_chat_slot_delete,
        api_chat_slot_resume,
        api_chat_slots,
    )
    from kiro_crew.dashboard.handlers import api_lessons_create, api_lessons_delete

    app = web.Application()
    app["state"] = state
    app.router.add_get("/api/chat/slots", api_chat_slots)
    app.router.add_post("/api/chat/slots", api_chat_slot_create)
    app.router.add_delete("/api/chat/slots/{slot}", api_chat_slot_delete)
    app.router.add_post("/api/chat/slots/{slot}/resume", api_chat_slot_resume)
    app.router.add_post("/api/lessons", api_lessons_create)
    app.router.add_delete("/api/lessons", api_lessons_delete)
    return app


def sign_turn_token(tmp_path, monkeypatch, key):
    """Publish a signed session identity under this test's data home."""
    from kiro_crew import session_pid_sig, session_token_sig

    identity_dir = tmp_path / "session-identity"
    identity_dir.mkdir(exist_ok=True)
    hmac_key = identity_dir / "sel_hmac.key"
    hmac_key.write_bytes(b"\x01" * 32)
    monkeypatch.setattr(session_token_sig, "config_dir", lambda: identity_dir)
    monkeypatch.setattr(session_token_sig, "sel_hmac_key_path", lambda: hmac_key)
    monkeypatch.setattr(session_pid_sig, "sel_hmac_key_path", lambda: hmac_key)
    monkeypatch.setattr(session_pid_sig, "_sel_hmac_key_bytes", lambda: None)
    token = "a" * 64
    session_token_sig.publish_session_token(token, key)
    return token


def attest_evicted_turn(state, tmp_path, monkeypatch, key, *, app=""):
    """Make a gateway-owned provider and signed token, then evict its slot."""
    from kiro_crew.dashboard.lesson_recovery import record_turn_owner
    from kiro_crew.dashboard.state import _ChatSlot
    from kiro_crew.providers.acp import AcpProvider

    token = sign_turn_token(tmp_path, monkeypatch, key)
    provider = object.__new__(AcpProvider)
    provider._client = SimpleNamespace(session_identity_token=token)
    provider.owning_app = app
    state.sessions.get_provider = MagicMock(return_value=provider)
    slot = _ChatSlot(key.removeprefix("dashboard:"))
    slot._app = app
    state._slots[slot.key] = slot
    record_turn_owner(state, slot, key, provider)
    state._slots.pop(slot.key)
    return {"X-Session-Key": key, "X-Session-Token": token}, provider
