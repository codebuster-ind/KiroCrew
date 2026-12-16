"""The GnuPG home is fenced under its Windows location too.

GnuPG for Windows keeps its home folder, private keys included, in ``%APPDATA%\\gnupg``
(by default ``~/AppData/Roaming/gnupg``). The read gate and the credential mask of an
enforced harness's child cover it, as they cover ``~/.gnupg``.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from kiro_crew.acp_backends import ACP_BACKEND_CODEX
from kiro_crew.agent_sdk.tool_gate import adapter_hidden_credential_dirs
from kiro_crew.security import is_sensitive_path


@pytest.fixture
def home(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A throwaway home (``USERPROFILE`` too, for Windows)."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    return tmp_path


@pytest.mark.skipif(sys.platform != "win32", reason="Windows GnuPG location")
def test_the_windows_gnupg_home_is_fenced(home: Path) -> None:
    gnupg = home / "AppData" / "Roaming" / "gnupg"
    for target in (
        gnupg,
        gnupg / "private-keys-v1.d" / "0123456789ABCDEF.key",
        gnupg / "trustdb.gpg",
        home / ".gnupg" / "trustdb.gpg",
    ):
        assert is_sensitive_path(str(target)) is True, target
    other = home / "AppData" / "Roaming" / "other-tool" / "settings.json"
    assert is_sensitive_path(str(other)) is False
    assert str(gnupg) in set(adapter_hidden_credential_dirs(ACP_BACKEND_CODEX))


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX scope")
def test_windows_gnupg_location_does_not_change_posix_paths(home: Path) -> None:
    gnupg = home / "AppData" / "Roaming" / "gnupg"
    assert not is_sensitive_path(str(gnupg))
    assert str(gnupg) not in set(adapter_hidden_credential_dirs(ACP_BACKEND_CODEX))
