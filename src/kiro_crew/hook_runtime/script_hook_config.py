"""Normalize and validate script-hook configuration on the hooks facade."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from kiro_crew.hooks import _coerce_bool, logger


def _apply_scope(hook: Any, data: dict, *, confirmed_folder: bool = False) -> None:
    """Set *hook*'s scope from the scope fields *data* names, validated and normalized.

    A field *data* leaves out keeps its value, so an edit that does not touch the
    scope keeps it. The folder is stored resolved, so the runner compares one
    spelling of the tree.

    With *confirmed_folder* the folder is one a person saw already resolved (a
    ``hook.create`` card). It is resolved once, here, and the value that passed the
    check is the value saved; a folder that now resolves elsewhere raises
    :class:`~kiro_crew.hook_scope.FolderMoved` and nothing is set.
    """
    # The facade rebinds this function onto its own globals, so the helpers are
    # read from their module at call time.
    from kiro_crew.hook_scope import FolderMoved, normalize_folder, validate_scope

    if "scope_bot" in data:
        bot = "" if data["scope_bot"] is None else data["scope_bot"]
        validate_scope(bot, "")
        hook.scope_bot = bot
    if "scope_folder" in data:
        folder = "" if data["scope_folder"] is None else data["scope_folder"]
        validate_scope("", folder)
        resolved = normalize_folder(folder)
        if confirmed_folder and resolved != folder:
            raise FolderMoved("the folder on the card now resolves to another path")
        hook.scope_folder = resolved


def _script_hook_enabled_from(data: dict) -> bool:
    """Read a stored ``enabled`` without the ``bool("false")`` trap (``ScriptHook.from_dict``).

    hooks.json is hand-editable. A real bool and the ``_coerce_bool``
    spellings (``"false"``, ``"off"``, ``"1"``, ...) map to their value. A
    JSON integer maps like its string spelling (``0`` off, any other int on),
    because a hand edit writes ``0`` as naturally as ``"0"``. ``null`` and an
    empty string load off, as they did before (both were falsy). An absent
    key keeps the long-standing default of enabled.

    Anything else (``"ture"``, ``"y"``, ``[1]``, ``1.0``, and a whitespace-only
    string such as ``"   "`` or a non-breaking space, which was truthy before)
    loads ENABLED, with a warning naming the hook. Off is not a safe guess: a
    PreToolUse hook is a deny gate, so reading a typo as off would silently
    drop it. Refusing the entry is not safe either: the gateway's registered
    store skips an entry it cannot load, so the gate would stop there too. On
    keeps the gate running in every process, and it is not a privilege gain:
    whoever can write hooks.json can write a real ``true``.
    """
    if "enabled" not in data:
        return True
    raw = data["enabled"]
    if isinstance(raw, int) and not isinstance(raw, bool):
        return raw != 0
    if raw is None or raw == "":
        return False
    # ``_coerce_bool`` holds the one list of spellings; a value it does not
    # recognise is the one whose answer depends on the default it is given.
    value = _coerce_bool(raw, default=True)
    if not value or _coerce_bool(raw, default=False):
        return value
    logger.warning(
        "Script hook %r has an unrecognised 'enabled' value (%s); loading it enabled",
        str(data.get("id", ""))[:64],
        type(raw).__name__,
    )
    return True
