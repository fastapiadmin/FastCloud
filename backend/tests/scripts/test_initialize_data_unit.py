"""初始化种子数据逻辑（DB 以轻量 fake 替代）。"""

from __future__ import annotations

import json

import pytest

from app.scripts.initialize import InitializeData


class _Result:
    def __init__(self, scalar: int = 0) -> None:
        self._scalar = scalar

    def scalar(self):
        return self._scalar


async def test_init_data_skips_empty_json(monkeypatch: pytest.MonkeyPatch) -> None:
    svc = object.__new__(InitializeData)
    svc.prepare_init_models = [InitializeData.prepare_init_models[-1]]
    monkeypatch.setattr(svc, "_InitializeData__load_json", lambda name: [])

    class DB:
        async def execute(self, *a, **k):
            raise AssertionError("empty seed file should not query the table")

    await svc._InitializeData__init_data(DB())


async def test_init_data_existing_rows_skipped(monkeypatch: pytest.MonkeyPatch) -> None:
    svc = object.__new__(InitializeData)
    svc.prepare_init_models = [InitializeData.prepare_init_models[-1]]
    monkeypatch.setattr(svc, "_InitializeData__load_json", lambda name: [{"username": "x"}])

    class DB:
        added = False

        async def execute(self, *a, **k):
            return _Result(scalar=1)

        def add_all(self, objs):
            self.added = True
            raise AssertionError("existing table must be skipped")

    await svc._InitializeData__init_data(DB())


async def test_init_data_writes_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.modules.system.role.model import RoleModel

    svc = object.__new__(InitializeData)
    svc.prepare_init_models = [RoleModel]
    monkeypatch.setattr(svc, "_InitializeData__load_json", lambda name: [{"name": "r", "code": "r"}])

    class DB:
        def __init__(self) -> None:
            self.added = []
            self.flushed = False

        async def execute(self, *a, **k):
            return _Result(scalar=0)

        def add_all(self, objs):
            self.added.extend(objs)

        async def flush(self):
            self.flushed = True

    db = DB()
    await svc._InitializeData__init_data(db)
    assert len(db.added) == 1 and isinstance(db.added[0], RoleModel)
    assert db.flushed


def test_create_objects_with_children() -> None:
    class M:
        def __init__(self, **kw):
            self.__dict__.update(kw)

    objs = InitializeData._InitializeData__create_objects_with_children([{"name": "p", "children": [{"name": "c"}]}], M)
    assert objs[0].name == "p" and objs[0].children[0].name == "c"


def test_load_json_missing(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.scripts.initialize.SCRIPT_DIR", tmp_path)
    assert InitializeData._InitializeData__load_json("nope") == []


def test_load_json_reads_file(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.scripts.initialize.SCRIPT_DIR", tmp_path)
    (tmp_path / "sample.json").write_text(json.dumps([{"a": 1}]), encoding="utf-8")
    assert InitializeData._InitializeData__load_json("sample") == [{"a": 1}]
