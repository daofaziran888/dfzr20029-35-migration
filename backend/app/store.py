"""Durable module records; a write transaction holds its snapshot through validation."""

from contextlib import closing, contextmanager
from contextvars import ContextVar
import json
import os
from pathlib import Path
import sqlite3

from app.seed import SEED_ROWS


class Store:
    def __init__(self):
        self.path = Path(os.environ.get("WORKBENCH_DB", "runtime/workbench.sqlite3"))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.active = ContextVar("workbench_transaction", default=None)
        with closing(self.connect()) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS modules (name TEXT PRIMARY KEY, records TEXT NOT NULL)"
            )
            # 对外打印交接清单：每份打印稿是一条带编号的快照记录，
            # 生命周期（交稿/签收/暂扣/撤回/作废/附页）全部落在这张表。
            db.execute(
                "CREATE TABLE IF NOT EXISTS handover_drafts ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "draft_no TEXT NOT NULL UNIQUE, "
                "module TEXT NOT NULL, "
                "kind TEXT NOT NULL DEFAULT '原稿', "
                "parent_no TEXT, "
                "payload TEXT NOT NULL, "
                "created_at TEXT NOT NULL)"
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_handover_module "
                "ON handover_drafts(module, id)"
            )
            db.executemany(
                "INSERT OR IGNORE INTO modules VALUES (?,?)",
                [
                    (name, json.dumps(rows, ensure_ascii=False))
                    for name, rows in SEED_ROWS.items()
                ],
            )

    def connect(self):
        return sqlite3.connect(self.path, timeout=10)

    @contextmanager
    def edit(self, module):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            records = self.read(db, module)
            token = self.active.set((db, module, records))
            try:
                yield
                db.execute(
                    "UPDATE modules SET records=? WHERE name=?",
                    (json.dumps(records, ensure_ascii=False), module),
                )
            finally:
                self.active.reset(token)

    @staticmethod
    def read(db, module):
        row = db.execute(
            "SELECT records FROM modules WHERE name=?", (module,)
        ).fetchone()
        return json.loads(row[0]) if row else []

    def module_names(self):
        return sorted(SEED_ROWS)

    def rows(self, module):
        active = self.active.get()
        if active:
            db, current, records = active
            return records if module == current else self.read(db, module)
        with closing(self.connect()) as db:
            return self.read(db, module)

    def find(self, module, entry_id):
        return next((row for row in self.rows(module) if row["id"] == entry_id), None)

    # ---- 对外打印交接清单（打印稿快照与签收流转） ----

    def list_handover(self, module: str | None = None) -> list[dict]:
        with closing(self.connect()) as db:
            if module:
                rows = db.execute(
                    "SELECT payload FROM handover_drafts WHERE module=? ORDER BY id",
                    (module,),
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT payload FROM handover_drafts ORDER BY id"
                ).fetchall()
        return [json.loads(row[0]) for row in rows]

    def get_handover(self, draft_no: str) -> dict | None:
        with closing(self.connect()) as db:
            row = db.execute(
                "SELECT payload FROM handover_drafts WHERE draft_no=?",
                (draft_no,),
            ).fetchone()
        return json.loads(row[0]) if row else None

    def insert_handover(self, draft: dict) -> None:
        with closing(self.connect()) as db, db:
            db.execute(
                "INSERT INTO handover_drafts "
                "(draft_no, module, kind, parent_no, payload, created_at) "
                "VALUES (?,?,?,?,?,?)",
                (
                    draft["draft_no"],
                    draft["module"],
                    draft.get("kind", "原稿"),
                    draft.get("parent_no"),
                    json.dumps(draft, ensure_ascii=False),
                    draft["created_at"],
                ),
            )

    def update_handover(self, draft: dict) -> None:
        with closing(self.connect()) as db, db:
            db.execute(
                "UPDATE handover_drafts SET payload=?, kind=?, parent_no=? "
                "WHERE draft_no=?",
                (
                    json.dumps(draft, ensure_ascii=False),
                    draft.get("kind", "原稿"),
                    draft.get("parent_no"),
                    draft["draft_no"],
                ),
            )

    def overview(self):
        with closing(self.connect()) as db:
            modules = []
            for key, encoded in db.execute(
                "SELECT name, records FROM modules ORDER BY name"
            ):
                rows = json.loads(encoded)
                modules.append(
                    dict(
                        name=key,
                        created=len(rows),
                        pending=sum(bool(r.get("pending")) for r in rows),
                        abnormal=sum(bool(r.get("abnormal")) for r in rows),
                    )
                )
        cards = [{"label": "业务模块", "value": len(modules)}]
        for field, label in [
            ("created", "记录总数"),
            ("pending", "待处理"),
            ("abnormal", "异常量"),
        ]:
            cards.append({"label": label, "value": sum(row[field] for row in modules)})
        return {"cards": cards, "modules": modules}


store = Store()
