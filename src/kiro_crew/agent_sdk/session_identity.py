"""Read a live provider's per-session identity through the agent boundary."""

from __future__ import annotations


def provider_session_token(provider: object) -> str:
    """Return an ACP provider's current session token, or an empty string."""
    from kiro_crew.providers.acp import AcpProvider

    if not isinstance(provider, AcpProvider):
        return ""
    token = getattr(provider.client, "session_identity_token", None)
    return token if isinstance(token, str) else ""
