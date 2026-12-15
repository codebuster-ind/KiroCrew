"""Semantic memory CRUD and literal prefix matching."""

from pathlib import Path

import pytest

from kiro_crew.vector_memory import VectorMemoryStore

pytestmark = pytest.mark.xdist_group(name="tree_scan_test_vector_memory")


class TestSemanticCRUD:
    def test_set_and_get(self, tmp_path: Path, opened) -> None:
        store = opened(VectorMemoryStore(db_path=tmp_path / "mem.db"))
        store.init()
        assert store.set_semantic("pref.backend.framework", "python", 0.9, "user_explicit") is None
        entry = store.get_semantic("pref.backend.framework")
        assert entry is not None
        assert entry["value_json"] == '"python"'
        assert entry["confidence"] == 0.9

    def test_get_nonexistent(self, tmp_path: Path, opened) -> None:
        store = opened(VectorMemoryStore(db_path=tmp_path / "mem.db"))
        store.init()
        assert store.get_semantic("pref.os") is None

    def test_get_all(self, tmp_path: Path, opened) -> None:
        store = opened(VectorMemoryStore(db_path=tmp_path / "mem.db"))
        store.init()
        store.set_semantic("pref.os", "macos", 0.9, "user_explicit")
        store.set_semantic("user.name", "Bolin", 1.0, "user_explicit")
        entries = store.get_all_semantic()
        assert len(entries) == 2

    def test_update_existing(self, tmp_path: Path, opened) -> None:
        store = opened(VectorMemoryStore(db_path=tmp_path / "mem.db"))
        store.init()
        store.set_semantic("pref.os", "linux", 0.8, "user_explicit")
        store.set_semantic("pref.os", "macos", 0.9, "user_explicit")
        entry = store.get_semantic("pref.os")
        assert entry is not None
        assert entry["value_json"] == '"macos"'

    def test_delete_tombstones(self, tmp_path: Path, opened) -> None:
        store = opened(VectorMemoryStore(db_path=tmp_path / "mem.db"))
        store.init()
        store.set_semantic("pref.os", "macos", 0.9, "user_explicit")
        assert store.delete_semantic("pref.os", "user_explicit")
        assert store.get_semantic("pref.os") is None
        # Tombstoned, not hard-deleted
        row = store.db.execute(
            "SELECT is_deleted FROM semantic_memory WHERE key = 'pref.os'"
        ).fetchone()
        assert row["is_deleted"] == 1

    def test_delete_nonexistent(self, tmp_path: Path, opened) -> None:
        store = opened(VectorMemoryStore(db_path=tmp_path / "mem.db"))
        store.init()
        assert not store.delete_semantic("pref.os", "user_explicit")

    def test_search_by_prefix(self, tmp_path: Path, opened) -> None:
        store = opened(VectorMemoryStore(db_path=tmp_path / "mem.db"))
        store.init()
        store.set_semantic("pref.backend.framework", "python", 0.9, "user_explicit")
        store.set_semantic("pref.backend.orm", "sqlalchemy", 0.9, "user_explicit")
        store.set_semantic("pref.os", "macos", 0.9, "user_explicit")
        results = store.search_semantic("pref.backend.*")
        assert len(results) == 2

    def test_search_by_prefix_treats_underscore_literally(self, tmp_path: Path, opened) -> None:
        store = opened(VectorMemoryStore(db_path=tmp_path / "mem.db"))
        store.init()
        store.set_semantic("pref.my_x.a", "one", 0.9, "user_explicit")
        store.set_semantic("pref.myyx.a", "two", 0.9, "user_explicit")
        assert [r["key"] for r in store.search_semantic("pref.my_x.*")] == ["pref.my_x.a"]

    def test_resurrect_deleted(self, tmp_path: Path, opened) -> None:
        store = opened(VectorMemoryStore(db_path=tmp_path / "mem.db"))
        store.init()
        store.set_semantic("pref.os", "linux", 0.9, "user_explicit")
        store.delete_semantic("pref.os", "user_explicit")
        assert store.set_semantic("pref.os", "macos", 0.9, "user_explicit") is None
        assert store.get_semantic("pref.os") is not None

    def test_automated_write_does_not_revive_deleted(self, tmp_path: Path, opened) -> None:
        store = opened(VectorMemoryStore(db_path=tmp_path / "mem.db"))
        store.init()
        store.set_semantic("pref.os", "linux", 0.9, "consolidation:chat-1")
        store.delete_semantic("pref.os", "user_explicit")
        assert store.set_semantic("pref.os", "macos", 0.9, "consolidation:chat-1") is not None
        assert store.get_semantic("pref.os") is None
        row = store.db.execute(
            "SELECT is_deleted, value_json FROM semantic_memory WHERE key = 'pref.os'"
        ).fetchone()
        assert row["is_deleted"] == 1
        assert row["value_json"] == '"linux"'

    def test_automated_write_does_not_revive_user_deleted_user_fact(
        self, tmp_path: Path, opened
    ) -> None:
        store = opened(VectorMemoryStore(db_path=tmp_path / "mem.db"))
        store.init()
        store.set_semantic("pref.os", "linux", 1.0, "user_explicit")
        store.delete_semantic("pref.os", "user_explicit")
        assert store.set_semantic("pref.os", "macos", 0.9, "consolidation:chat-1") is not None
        assert store.get_semantic("pref.os") is None
        # the user re-adding it still works
        assert store.set_semantic("pref.os", "windows", 1.0, "user_explicit") is None
        assert store.get_semantic("pref.os")["value_json"] == '"windows"'
