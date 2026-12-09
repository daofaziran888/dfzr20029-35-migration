"""对外打印交接清单接口：生成打印稿快照、查询记录、登记交稿/签收与更正流转。

注意：本路由必须在通用资源路由 ``/api/{module}`` 之前注册，
否则 ``/api/handover/print-drafts`` 会被 ``/api/{module}/{entry_id}`` 抢先匹配。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.schemas import ActionResult
from app.services.handover import handover_service

router = APIRouter(prefix="/api/handover", tags=["打印交接清单"])


class CreateDraftPayload(BaseModel):
    module: str = "source"
    filters: dict[str, Any] = Field(default_factory=dict)
    operator: str | None = None
    kind: str = "原稿"
    parent_no: str | None = None
    correction_note: str | None = None
    reason: str | None = None


class DraftActionPayload(BaseModel):
    receiver: str | None = None
    signer: str | None = None
    actor: str | None = None
    reason: str | None = None
    filters: dict[str, Any] | None = None
    correction_note: str | None = None
    operator: str | None = None


@router.post("/print-drafts", response_model=ActionResult)
def create_print_draft(payload: CreateDraftPayload) -> ActionResult:
    draft, message = handover_service.create_draft(
        module=payload.module,
        filters=payload.filters,
        operator=payload.operator,
        kind=payload.kind,
        parent_no=payload.parent_no,
        correction_note=payload.correction_note,
        reason=payload.reason,
    )
    if draft is None:
        return ActionResult(ok=False, message=message)
    return ActionResult(ok=True, message=message, entry=draft)


@router.get("/print-drafts")
def list_print_drafts(module: str = "source") -> dict[str, Any]:
    drafts = handover_service.list_drafts(module)
    return {"items": drafts, "total": len(drafts)}


@router.get("/summary")
def handover_summary(module: str = "source") -> dict[str, Any]:
    return handover_service.summary(module)


@router.get("/print-drafts/{draft_no}")
def get_print_draft(draft_no: str) -> dict[str, Any]:
    draft = handover_service.get_draft(draft_no)
    if draft is None:
        raise HTTPException(status_code=404, detail=f"打印稿 {draft_no} 不存在")
    return draft


@router.post("/print-drafts/{draft_no}/deliver", response_model=ActionResult)
def deliver_print_draft(draft_no: str, payload: DraftActionPayload) -> ActionResult:
    draft, message = handover_service.deliver(
        draft_no, receiver=payload.receiver, actor=payload.actor
    )
    return ActionResult(ok=draft is not None, message=message, entry=draft)


@router.post("/print-drafts/{draft_no}/sign", response_model=ActionResult)
def sign_print_draft(draft_no: str, payload: DraftActionPayload) -> ActionResult:
    draft, message = handover_service.sign(
        draft_no, signer=payload.signer, actor=payload.actor
    )
    return ActionResult(ok=draft is not None, message=message, entry=draft)


@router.post("/print-drafts/{draft_no}/hold-receipt", response_model=ActionResult)
def hold_receipt(draft_no: str, payload: DraftActionPayload) -> ActionResult:
    draft, message = handover_service.hold_receipt(
        draft_no, reason=payload.reason, actor=payload.actor
    )
    return ActionResult(ok=draft is not None, message=message, entry=draft)


@router.post("/print-drafts/{draft_no}/release-receipt", response_model=ActionResult)
def release_receipt(draft_no: str, payload: DraftActionPayload) -> ActionResult:
    draft, message = handover_service.release_receipt(draft_no, actor=payload.actor)
    return ActionResult(ok=draft is not None, message=message, entry=draft)


@router.post("/print-drafts/{draft_no}/withdraw", response_model=ActionResult)
def withdraw_print_draft(draft_no: str, payload: DraftActionPayload) -> ActionResult:
    draft, message = handover_service.withdraw(
        draft_no, reason=payload.reason, actor=payload.actor
    )
    return ActionResult(ok=draft is not None, message=message, entry=draft)


@router.post("/print-drafts/{draft_no}/void", response_model=ActionResult)
def void_print_draft(draft_no: str, payload: DraftActionPayload) -> ActionResult:
    draft, message = handover_service.void(
        draft_no, reason=payload.reason, actor=payload.actor
    )
    return ActionResult(ok=draft is not None, message=message, entry=draft)


@router.post("/print-drafts/{draft_no}/appendix", response_model=ActionResult)
def register_appendix(draft_no: str, payload: DraftActionPayload) -> ActionResult:
    draft, message = handover_service.register_appendix(
        draft_no,
        filters=payload.filters,
        correction_note=payload.correction_note,
        operator=payload.operator,
    )
    return ActionResult(ok=draft is not None, message=message, entry=draft)


@router.post("/print-drafts/{draft_no}/replace", response_model=ActionResult)
def replace_print_draft(draft_no: str, payload: DraftActionPayload) -> ActionResult:
    draft, message = handover_service.replace_with_new(
        draft_no,
        filters=payload.filters,
        reason=payload.reason,
        operator=payload.operator,
    )
    return ActionResult(ok=draft is not None, message=message, entry=draft)
