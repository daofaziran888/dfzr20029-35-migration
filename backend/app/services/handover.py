"""对外打印交接清单领域服务。

一份“打印稿”是点击打印时按当时筛选范围生成的**快照**，编号稳定、内容落库；
之后交班人切换筛选条件、打开新的打印预览，都不会改动已生成的稿子。

交接状态机：

    已生成 ──登记交稿──▶ 已交 ──签收──▶ 已签收 ──回执暂扣/解除暂扣──▶ 回执状态
      │                   │                │
      └────撤回───────────┴────────────────┘（仅未签收可撤回）
                          └──作废──────────▶ 已作废（已签收旧稿改走更正附页或作废重签）

已签收旧稿的两条更正路径：
1. 登记更正附页（kind=更正附页, parent_no=旧稿），附页独立交稿/签收；
2. 作废旧稿并生成重签新稿（kind=重签新稿, parent_no=旧稿），新稿重新签收。

任何对外快照都经过 ``public_snapshot_item`` 投影，内部备注永远不会进入打印稿。
"""
from __future__ import annotations

import threading
from datetime import datetime
from typing import Any

from app.services import service_for
from app.store import store

# 打印稿自身的流转状态（区别于信息源记录的业务状态）。
STATUS_GENERATED = "已生成"
STATUS_DELIVERED = "已交"
STATUS_SIGNED = "已签收"
STATUS_WITHDRAWN = "已撤回"
STATUS_VOID = "已作废"

KIND_ORIGINAL = "原稿"
KIND_APPENDIX = "更正附页"
KIND_REPLACEMENT = "重签新稿"

OWED_RECEIVER = "接收部门"
OWED_SENDER = "交班人"

DEFAULT_APPENDIX_NOTE = (
    "本附页为原打印稿的更正材料，所列信息以本附页为准；"
    "请接收部门核对编号、名称与状态后签收。"
)
WITHDRAW_REASON_DEFAULT = "来信更正：撤回该份打印稿，改选范围后重新出具。"
VOID_REASON_DEFAULT = "来信更正：作废旧稿，按更正后范围重新出具并等待接收岗重签。"


class HandoverService:
    def __init__(self) -> None:
        # uvicorn 的同步路由在线程池中执行，用进程内锁把“读-改-写”串起来。
        self._lock = threading.RLock()

    # ------------------------------------------------------------------ 工具
    @staticmethod
    def _now() -> str:
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    @staticmethod
    def _day() -> str:
        return datetime.now().strftime("%Y%m%d")

    @staticmethod
    def _scope_summary(filters: dict[str, str]) -> str:
        if not filters:
            return "全部来源（未设置筛选条件）"
        return "；".join(f"{key} 包含“{value}”" for key, value in filters.items())

    def _next_draft_no(self, module: str) -> str:
        prefix = f"DY-{module.upper()}-{self._day()}-"
        with self._lock:
            used = {
                d["draft_no"]
                for d in store.list_handover(module)
                if d["draft_no"].startswith(prefix)
            }
            seq = len(used) + 1
            while f"{prefix}{seq:04d}" in used:
                seq += 1
            return f"{prefix}{seq:04d}"

    @staticmethod
    def _event(draft: dict[str, Any], action: str, actor: str | None, detail: str = "") -> None:
        draft.setdefault("events", []).append(
            {"at": HandoverService._now(), "action": action, "actor": actor or "交班人", "detail": detail}
        )

    def _signature_state(self, draft: dict[str, Any]) -> dict[str, Any]:
        """计算单份稿子当前由谁仍欠手续。"""
        status = draft.get("status", STATUS_GENERATED)
        held = bool(draft.get("receipt_held"))
        if status == STATUS_SIGNED:
            return {
                "signed": True,
                "receipt_held": held,
                "owed_by": None,
                "label": "已签收（回执暂扣中）" if held else "已签收",
            }
        if status == STATUS_DELIVERED:
            return {"signed": False, "receipt_held": False, "owed_by": OWED_RECEIVER,
                    "label": "已交稿，接收部门仍欠签收"}
        if status == STATUS_GENERATED:
            return {"signed": False, "receipt_held": False, "owed_by": OWED_SENDER,
                    "label": "已生成预览，尚未登记交稿（打开预览不等于已交）"}
        if status == STATUS_WITHDRAWN:
            return {"signed": False, "receipt_held": False, "owed_by": None, "label": "已撤回"}
        if status == STATUS_VOID:
            return {"signed": False, "receipt_held": False, "owed_by": None, "label": "已作废"}
        return {"signed": False, "receipt_held": held, "owed_by": None, "label": status}

    def _attach_signature(self, draft: dict[str, Any]) -> dict[str, Any]:
        draft["signature"] = self._signature_state(draft)
        return draft

    # ------------------------------------------------------------ 快照与建稿
    def _build_snapshot(
        self, module: str, filters: dict[str, Any] | None
    ) -> tuple[list[dict[str, Any]], int, list[str], dict[str, str]]:
        service = service_for(module)
        if service is None:
            raise KeyError(module)
        # 打印范围只接受“公开栏目”上的筛选；内部字段（备注）即便被传入也不进入范围描述与快照。
        public_fields = [f for f in service.LIST_FIELDS if f not in service.INTERNAL_FIELDS]
        clean_filters: dict[str, str] = {}
        for key, value in (filters or {}).items():
            if key in public_fields and str(value or "").strip():
                clean_filters[key] = str(value).strip()
        rows, total = service.list_entries(
            filters=clean_filters, page=1, size=1_000_000
        )
        items = [service.public_snapshot_item(row) for row in rows]
        return items, total, service.public_columns(), clean_filters

    def create_draft(
        self,
        *,
        module: str,
        filters: dict[str, Any] | None = None,
        operator: str | None = None,
        kind: str = KIND_ORIGINAL,
        parent_no: str | None = None,
        correction_note: str | None = None,
        reason: str | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        if service_for(module) is None:
            return None, f"未知业务模块：{module}"
        kind = kind if kind in (KIND_ORIGINAL, KIND_APPENDIX, KIND_REPLACEMENT) else KIND_ORIGINAL
        with self._lock:
            parent = store.get_handover(parent_no) if parent_no else None
            if parent_no and parent is None:
                return None, f"关联的旧打印稿 {parent_no} 不存在"
            if kind == KIND_APPENDIX and parent is not None and parent.get("status") != STATUS_SIGNED:
                return None, "只有已签收的旧稿才能登记更正附页；未签收的稿子请直接撤回后改选范围"

            try:
                items, total, columns, clean_filters = self._build_snapshot(module, filters)
            except KeyError:
                return None, f"未知业务模块：{module}"

            no = self._next_draft_no(module)
            now = self._now()
            service = service_for(module)
            note = (correction_note or "").strip()
            if kind == KIND_APPENDIX and not note:
                note = DEFAULT_APPENDIX_NOTE
            draft: dict[str, Any] = {
                "draft_no": no,
                "module": module,
                "module_name": getattr(service, "ENTITY", module),
                "title": f"{getattr(service, 'ENTITY', module)}核对打印稿",
                "kind": kind,
                "parent_no": parent_no,
                "columns": columns,
                "scope": {"filters": clean_filters, "summary": self._scope_summary(clean_filters)},
                "items": items,
                "item_count": len(items),
                "total": total,
                "status": STATUS_GENERATED,
                "operator": (operator or "交班人").strip() or "交班人",
                "correction_note": note,
                "created_at": now,
                "delivered_at": None,
                "signed_at": None,
                "signer": None,
                "receiver": None,
                "receipt_held": False,
                "receipt_held_at": None,
                "hold_reason": "",
                "withdrawn_at": None,
                "withdraw_reason": "",
                "voided_at": None,
                "void_reason": "",
                "appendix_no": None,
                "replacement_no": None,
                "events": [],
            }
            self._event(
                draft,
                "生成打印稿",
                draft["operator"],
                f"按点击打印时的筛选范围生成快照，共 {len(items)} 条{service.ENTITY}（编号与来源列表一致）",
            )
            if kind == KIND_APPENDIX:
                self._event(draft, "登记更正附页", draft["operator"], f"附页关联旧稿 {parent_no}")
            if kind == KIND_REPLACEMENT:
                self._event(draft, "生成重签新稿", draft["operator"], f"替代已作废旧稿 {parent_no}")
            if reason:
                draft["events"][-1]["detail"] += f"；说明：{reason}"

            store.insert_handover(draft)

            if parent is not None:
                if kind == KIND_APPENDIX:
                    parent["appendix_no"] = no
                    self._event(parent, "登记更正附页", draft["operator"], f"已生成附页 {no}，待接收部门核对签收")
                elif kind == KIND_REPLACEMENT:
                    parent["replacement_no"] = no
                    self._event(parent, "作废旧稿并生成重签稿", draft["operator"], f"旧稿 {parent_no} 已作废，新稿 {no} 待接收岗重签")
                store.update_handover(parent)

            self._attach_signature(draft)
            return draft, "打印稿已生成并回写交接清单"

    # ------------------------------------------------------------ 查询
    def list_drafts(self, module: str | None = None) -> list[dict[str, Any]]:
        drafts = store.list_handover(module)
        for draft in drafts:
            self._attach_signature(draft)
        return drafts

    def get_draft(self, draft_no: str) -> dict[str, Any] | None:
        draft = store.get_handover(draft_no)
        if draft is None:
            return None
        self._attach_signature(draft)
        draft["chain"] = self._chain(draft)
        return draft

    def _chain(self, root: dict[str, Any]) -> dict[str, Any]:
        """把旧稿、更正附页、重签新稿串成一条更正链，标明每份稿子的欠签方。"""
        module = root.get("module")
        all_drafts = store.list_handover(module)
        by_no = {d["draft_no"]: d for d in all_drafts}

        # 向上找到链根（可能从附页/新稿打开）。
        chain_root = root
        seen: set[str] = set()
        while chain_root.get("parent_no") and chain_root["parent_no"] in by_no and chain_root["draft_no"] not in seen:
            seen.add(chain_root["draft_no"])
            chain_root = by_no[chain_root["parent_no"]]

        # 收集链上所有稿子：从链根出发，凡是 parent_no 指向链内稿子的后代都纳入
        # （更正附页、重签新稿在建稿时都写入 parent_no，旧稿上另有反向编号）。
        nodes: dict[str, dict[str, Any]] = {chain_root["draft_no"]: chain_root}
        while True:
            added = False
            for d in all_drafts:
                if d["draft_no"] not in nodes and d.get("parent_no") in nodes:
                    nodes[d["draft_no"]] = d
                    added = True
            if not added:
                break
        ordered = sorted(nodes.values(), key=lambda d: d.get("created_at", ""))
        items = []
        outstanding: list[dict[str, Any]] = []
        for d in ordered:
            state = self._signature_state(d)
            item = {
                "draft_no": d["draft_no"],
                "kind": d.get("kind", KIND_ORIGINAL),
                "parent_no": d.get("parent_no"),
                "status": d.get("status"),
                "item_count": d.get("item_count", len(d.get("items", []))),
                "created_at": d.get("created_at"),
                "signature": state,
            }
            items.append(item)
            if state["owed_by"]:
                outstanding.append(
                    {
                        "draft_no": d["draft_no"],
                        "kind": d.get("kind", KIND_ORIGINAL),
                        "status": d.get("status"),
                        "label": state["label"],
                        "owed_by": state["owed_by"],
                    }
                )
        return {"items": items, "outstanding": outstanding}

    def summary(self, module: str) -> dict[str, Any]:
        drafts = self.list_drafts(module)
        counts = {s: 0 for s in (STATUS_GENERATED, STATUS_DELIVERED, STATUS_SIGNED, STATUS_WITHDRAWN, STATUS_VOID)}
        pending_sign: list[dict[str, Any]] = []
        pending_delivery: list[dict[str, Any]] = []
        receipt_held = 0
        outstanding: list[dict[str, Any]] = []
        for d in drafts:
            counts[d["status"]] = counts.get(d["status"], 0) + 1
            state = d["signature"]
            if d["status"] == STATUS_DELIVERED:
                pending_sign.append({"draft_no": d["draft_no"], "kind": d["kind"],
                                     "item_count": d["item_count"], "created_at": d["created_at"]})
            if d["status"] == STATUS_GENERATED:
                pending_delivery.append({"draft_no": d["draft_no"], "kind": d["kind"],
                                         "item_count": d["item_count"], "created_at": d["created_at"]})
            if d.get("receipt_held"):
                receipt_held += 1
            if state["owed_by"] == OWED_RECEIVER:
                outstanding.append({"draft_no": d["draft_no"], "kind": d["kind"],
                                    "status": d["status"], "label": state["label"],
                                    "owed_by": OWED_RECEIVER})
        return {
            "module": module,
            "total": len(drafts),
            "counts": counts,
            "pending_sign": pending_sign,
            "pending_delivery": pending_delivery,
            "receipt_held": receipt_held,
            "outstanding": outstanding,
        }

    # ------------------------------------------------------------ 流转动作
    def _mutate(self, draft_no: str) -> tuple[dict[str, Any] | None, str]:
        draft = store.get_handover(draft_no)
        return draft, ("" if draft is not None else f"打印稿 {draft_no} 不存在")

    def _save(self, draft: dict[str, Any]) -> dict[str, Any]:
        store.update_handover(draft)
        self._attach_signature(draft)
        return draft

    def deliver(self, draft_no: str, receiver: str | None = None, actor: str | None = None):
        with self._lock:
            draft, err = self._mutate(draft_no)
            if draft is None:
                return None, err
            if draft["status"] == STATUS_DELIVERED:
                return self._attach_signature(draft), "该打印稿已登记交稿"
            if draft["status"] == STATUS_SIGNED:
                return self._attach_signature(draft), "该打印稿已签收，无需重复登记交稿"
            if draft["status"] in (STATUS_WITHDRAWN, STATUS_VOID):
                return None, f"打印稿已{draft['status']}，不能登记交稿"
            draft["status"] = STATUS_DELIVERED
            draft["delivered_at"] = self._now()
            draft["receiver"] = (receiver or "").strip() or "接收部门"
            self._event(draft, "登记交稿", actor or "交班人", f"接收部门已取得打印稿（接收人：{draft['receiver']}）")
            return self._save(draft), "已登记交稿：接收岗已取得该打印稿"

    def sign(self, draft_no: str, signer: str | None = None, actor: str | None = None):
        with self._lock:
            draft, err = self._mutate(draft_no)
            if draft is None:
                return None, err
            if draft["status"] == STATUS_SIGNED:
                return self._attach_signature(draft), "该打印稿已签收"
            if draft["status"] in (STATUS_WITHDRAWN, STATUS_VOID):
                return None, f"打印稿已{draft['status']}，不能签收；请使用更正附页或重签新稿"
            now = self._now()
            draft["status"] = STATUS_SIGNED
            draft["signed_at"] = now
            draft["signer"] = (signer or "").strip() or "接收岗"
            # 显式签收即证明稿子已到接收岗；但“仅打开预览”永远不会走到这里。
            if not draft.get("delivered_at"):
                draft["delivered_at"] = now
                draft["receiver"] = draft["signer"]
            self._event(draft, "接收岗签收", draft["signer"], f"签收回执已登记（签收人：{draft['signer']}）")
            return self._save(draft), "签收已登记，交接清单已回写"

    def hold_receipt(self, draft_no: str, reason: str | None = None, actor: str | None = None):
        with self._lock:
            draft, err = self._mutate(draft_no)
            if draft is None:
                return None, err
            if draft["status"] != STATUS_SIGNED:
                return None, "只有已签收的旧稿才能暂扣回执"
            draft["receipt_held"] = True
            draft["receipt_held_at"] = self._now()
            draft["hold_reason"] = (reason or "").strip() or "来信更正，回执暂不退回"
            self._event(draft, "回执暂扣", actor or "接收部门", draft["hold_reason"])
            return self._save(draft), "回执已暂扣，可登记更正附页或作废旧稿重签"

    def release_receipt(self, draft_no: str, actor: str | None = None):
        with self._lock:
            draft, err = self._mutate(draft_no)
            if draft is None:
                return None, err
            draft["receipt_held"] = False
            draft["hold_reason"] = ""
            self._event(draft, "解除回执暂扣", actor or "接收部门", "回执恢复正常流转")
            return self._save(draft), "回执暂扣已解除"

    def withdraw(self, draft_no: str, reason: str | None = None, actor: str | None = None):
        with self._lock:
            draft, err = self._mutate(draft_no)
            if draft is None:
                return None, err
            if draft["status"] == STATUS_SIGNED:
                return None, "旧稿已签收，不能直接撤回：请登记更正附页，或作废旧稿后生成重签新稿"
            if draft["status"] in (STATUS_WITHDRAWN, STATUS_VOID):
                return None, f"打印稿已是{draft['status']}状态"
            draft["status"] = STATUS_WITHDRAWN
            draft["withdrawn_at"] = self._now()
            draft["withdraw_reason"] = (reason or "").strip() or WITHDRAW_REASON_DEFAULT
            self._event(draft, "撤回打印", actor or "交班人", draft["withdraw_reason"])
            return self._save(draft), "该份打印稿已撤回，可改选另一范围重新出具"

    def void(self, draft_no: str, reason: str | None = None, actor: str | None = None):
        with self._lock:
            draft, err = self._mutate(draft_no)
            if draft is None:
                return None, err
            if draft["status"] in (STATUS_WITHDRAWN, STATUS_VOID):
                return None, f"打印稿已是{draft['status']}状态"
            draft["status"] = STATUS_VOID
            draft["voided_at"] = self._now()
            draft["void_reason"] = (reason or "").strip() or VOID_REASON_DEFAULT
            self._event(draft, "作废旧稿", actor or "交班人", draft["void_reason"])
            return self._save(draft), "旧稿已作废；可按更正后范围生成重签新稿，等待接收岗重新签收"

    def register_appendix(
        self,
        draft_no: str,
        filters: dict[str, Any] | None = None,
        correction_note: str | None = None,
        operator: str | None = None,
    ):
        parent = store.get_handover(draft_no)
        if parent is None:
            return None, f"打印稿 {draft_no} 不存在"
        # 未显式给筛选时，附页沿用旧稿范围（更正通常针对同一批来源）。
        scope_filters = filters if filters is not None else parent.get("scope", {}).get("filters", {})
        return self.create_draft(
            module=parent["module"],
            filters=scope_filters,
            operator=operator or parent.get("operator"),
            kind=KIND_APPENDIX,
            parent_no=draft_no,
            correction_note=correction_note,
        )

    def replace_with_new(
        self,
        draft_no: str,
        filters: dict[str, Any] | None = None,
        reason: str | None = None,
        operator: str | None = None,
    ):
        parent = store.get_handover(draft_no)
        if parent is None:
            return None, f"打印稿 {draft_no} 不存在"
        if parent["status"] not in (STATUS_SIGNED, STATUS_DELIVERED, STATUS_GENERATED):
            return None, f"旧稿已{parent['status']}，无需再作废重签"
        _, message = self.void(draft_no, reason=reason or VOID_REASON_DEFAULT, actor=operator)
        if _ is None:
            return None, message
        scope_filters = filters if filters is not None else {}
        return self.create_draft(
            module=parent["module"],
            filters=scope_filters,
            operator=operator or parent.get("operator"),
            kind=KIND_REPLACEMENT,
            parent_no=draft_no,
            reason=reason or VOID_REASON_DEFAULT,
        )


handover_service = HandoverService()
