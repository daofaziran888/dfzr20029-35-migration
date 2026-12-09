"""对外打印交接清单领域与接口测试：

覆盖打印快照的对外安全边界（内部备注不外泄）、编号一致性、
“打开预览不等于已交”、签收/撤回/作废/更正附页/重签两条路径与欠签方判定。
"""
from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

HANDOVER = "/api/handover/print-drafts"


def create_draft(filters=None, **extra):
    body = {"module": "source", "filters": filters or {}}
    body.update(extra)
    resp = client.post(HANDOVER, json=body)
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True, data
    return data["entry"]


def get_draft(no: str):
    return client.get(f"{HANDOVER}/{no}").json()


def action(no: str, name: str, body=None):
    return client.post(f"{HANDOVER}/{no}/{name}", json=body or {})


class TestSourceCodeAndProjection:
    def test_source_list_carries_unified_code(self):
        resp = client.get("/api/source", params={"size": 200})
        assert resp.status_code == 200
        items = resp.json()["items"]
        by_id = {row["id"]: row for row in items}
        assert by_id[1]["编号"] == "SOURCE-0001"
        assert by_id[4]["编号"] == "SOURCE-0004"
        # 日常列表仍保留内部备注（日常工作页需要）。
        assert "备注" in by_id[1]

    def test_print_snapshot_excludes_internal_remark(self):
        draft = create_draft({"源类型": "社交媒体"})
        assert draft["columns"][0] == "编号"
        assert "备注" not in draft["columns"]
        assert all("备注" not in item for item in draft["items"])
        assert [item["编号"] for item in draft["items"]] == ["SOURCE-0001"]
        item = draft["items"][0]
        assert item["源名称"] == "新浪微博"
        assert item["状态"] == "已确认"

    def test_format_text_is_kept_verbatim(self):
        # 登记一个名称含格式字符的来源（用唯一前缀避免与历史运行数据混淆），再按名称筛选打印。
        token = uuid.uuid4().hex[:8]
        unique = f"格式测试源{token}"
        name = f"{unique} **加粗** _斜体_ <b>标签</b>"
        created = client.post(
            "/api/source",
            json={"values": {"源名称": name, "源类型": "格式", "URL": "https://fmt.example", "备注": "TEST-41"}},
        ).json()
        assert created["ok"] is True
        new_id = created["entry"]["id"]
        draft = create_draft({"源名称": unique})
        codes = [item["编号"] for item in draft["items"]]
        assert codes == [f"SOURCE-{new_id:04d}"]
        printed_name = draft["items"][0]["源名称"]
        assert printed_name == name
        assert "TEST-41" not in str(draft)  # 快照整体（含范围描述）不得带内部备注


class TestDraftLifecycle:
    def test_opening_record_does_not_mark_delivered(self):
        draft = create_draft({"源名称": "知乎"})
        assert draft["status"] == "已生成"
        assert draft["delivered_at"] is None
        # 打印页面会多次拉取记录，状态必须保持不变。
        for _ in range(3):
            again = get_draft(draft["draft_no"])
            assert again["status"] == "已生成"
            assert again["delivered_at"] is None

    def test_sign_from_generated_keeps_source_remark(self):
        before = client.get("/api/source/1").json()
        remark_before = before["备注"]
        draft = create_draft({"源类型": "社交媒体"})
        resp = action(draft["draft_no"], "sign", {"signer": "接收岗-测试"})
        assert resp.json()["ok"] is True
        signed = get_draft(draft["draft_no"])
        assert signed["status"] == "已签收"
        assert signed["signer"] == "接收岗-测试"
        # 签收只回写交接清单，不改动来源记录与备注。
        after = client.get("/api/source/1").json()
        assert after["备注"] == remark_before

    def test_withdraw_allowed_before_signature(self):
        draft = create_draft({"源名称": "小红书"})
        resp = action(draft["draft_no"], "withdraw", {"reason": "来信更正"})
        assert resp.json()["ok"] is True
        assert get_draft(draft["draft_no"])["status"] == "已撤回"

    def test_withdraw_signed_draft_rejected(self):
        draft = create_draft({"源名称": "抖音"})
        action(draft["draft_no"], "sign", {})
        resp = action(draft["draft_no"], "withdraw", {})
        data = resp.json()
        assert data["ok"] is False
        assert "更正附页" in data["message"]

    def test_empty_filter_print_is_empty_snapshot(self):
        draft = create_draft({"源名称": "根本不存在的来源ZZZQ"})
        assert draft["item_count"] == 0
        assert draft["items"] == []
        detail = get_draft(draft["draft_no"])
        assert detail["item_count"] == 0


class TestCorrectionPaths:
    def test_appendix_path_shows_receiver_owing_signature(self):
        old = create_draft({"源类型": "社区论坛"})
        action(old["draft_no"], "deliver", {"receiver": "接收部门"})
        action(old["draft_no"], "sign", {"signer": "接收岗"})
        action(old["draft_no"], "hold-receipt", {"reason": "回执暂扣"})

        appendix = action(
            old["draft_no"], "appendix",
            {"filters": {"源名称": "知乎"}, "correction_note": "更正以附页为准"},
        ).json()["entry"]
        assert appendix["kind"] == "更正附页"
        assert appendix["parent_no"] == old["draft_no"]
        assert [i["编号"] for i in appendix["items"]] == ["SOURCE-0003"]

        chain = get_draft(old["draft_no"])["chain"]
        assert {n["draft_no"] for n in chain["items"]} == {old["draft_no"], appendix["draft_no"]}
        # 附页尚未交稿时欠的是交班人交稿手续。
        outstanding = {o["draft_no"]: o for o in chain["outstanding"]}
        assert outstanding[appendix["draft_no"]]["owed_by"] == "交班人"

        action(appendix["draft_no"], "deliver", {})
        chain = get_draft(old["draft_no"])["chain"]
        outstanding = {o["draft_no"]: o for o in chain["outstanding"]}
        assert outstanding[appendix["draft_no"]]["owed_by"] == "接收部门"
        assert "欠签收" in outstanding[appendix["draft_no"]]["label"]

        action(appendix["draft_no"], "sign", {})
        chain = get_draft(old["draft_no"])["chain"]
        assert chain["outstanding"] == []
        old_detail = get_draft(old["draft_no"])
        assert old_detail["status"] == "已签收"
        assert old_detail["receipt_held"] is True

    def test_void_and_replace_path(self):
        old = create_draft({})
        action(old["draft_no"], "sign", {})
        replaced = action(
            old["draft_no"], "replace",
            {"filters": {"源类型": "短视频平台"}, "reason": "作废重签"},
        ).json()["entry"]
        old_detail = get_draft(old["draft_no"])
        assert old_detail["status"] == "已作废"
        assert replaced["kind"] == "重签新稿"
        assert replaced["parent_no"] == old["draft_no"]
        assert [i["编号"] for i in replaced["items"]] == ["SOURCE-0004"]

        action(replaced["draft_no"], "deliver", {})
        chain = get_draft(old["draft_no"])["chain"]
        owed = [o for o in chain["outstanding"] if o["draft_no"] == replaced["draft_no"]]
        assert len(owed) == 1 and owed[0]["owed_by"] == "接收部门"

    def test_summary_lists_pending_delivery_and_sign(self):
        generated = create_draft({"源名称": "抖音"})
        delivered = create_draft({"源名称": "百度贴吧"})
        action(delivered["draft_no"], "deliver", {})
        summary = client.get("/api/handover/summary", params={"module": "source"}).json()
        pending_delivery = {x["draft_no"] for x in summary["pending_delivery"]}
        pending_sign = {x["draft_no"] for x in summary["pending_sign"]}
        assert generated["draft_no"] in pending_delivery
        assert delivered["draft_no"] in pending_sign
        assert summary["counts"]["已生成"] >= 1
        assert summary["counts"]["已交"] >= 1
