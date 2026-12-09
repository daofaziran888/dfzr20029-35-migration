/** 对外打印交接清单接口封装：打印稿快照、记录查询与签收/更正流转。 */
import { request } from './client'
import type {
  ActionResult,
  HandoverListResult,
  HandoverSummary,
  PrintDraft,
} from '@/data/types'

export type CreateDraftBody = {
  module: string
  filters?: Record<string, string>
  operator?: string
  kind?: string
  parent_no?: string | null
  correction_note?: string | null
  reason?: string | null
}

export type DraftActionBody = {
  receiver?: string
  signer?: string
  actor?: string
  reason?: string
  filters?: Record<string, string> | null
  correction_note?: string | null
  operator?: string
}

type DraftActionResult = ActionResult & { entry?: PrintDraft | null }

async function readJson<T>(response: Response): Promise<T> {
  if (!response.ok) throw new Error(`接口返回 ${response.status}，交接操作未完成`)
  return (await response.json()) as T
}

export async function createPrintDraft(body: CreateDraftBody): Promise<DraftActionResult> {
  const response = await request('/api/handover/print-drafts', {
    method: 'POST',
    body: JSON.stringify(body),
  })
  return readJson<DraftActionResult>(response)
}

export async function listPrintDrafts(module: string): Promise<HandoverListResult> {
  const response = await request(`/api/handover/print-drafts?module=${encodeURIComponent(module)}`)
  return readJson<HandoverListResult>(response)
}

export async function getPrintDraft(draftNo: string): Promise<PrintDraft> {
  const response = await request(
    `/api/handover/print-drafts/${encodeURIComponent(draftNo)}`,
  )
  return readJson<PrintDraft>(response)
}

export async function loadHandoverSummary(module: string): Promise<HandoverSummary> {
  const response = await request(`/api/handover/summary?module=${encodeURIComponent(module)}`)
  return readJson<HandoverSummary>(response)
}

async function draftAction(draftNo: string, action: string, body: DraftActionBody = {}): Promise<DraftActionResult> {
  const response = await request(
    `/api/handover/print-drafts/${encodeURIComponent(draftNo)}/${action}`,
    { method: 'POST', body: JSON.stringify(body) },
  )
  return readJson<DraftActionResult>(response)
}

export const deliverDraft = (no: string, body: DraftActionBody = {}) =>
  draftAction(no, 'deliver', body)
export const signDraft = (no: string, body: DraftActionBody = {}) => draftAction(no, 'sign', body)
export const holdReceipt = (no: string, body: DraftActionBody = {}) =>
  draftAction(no, 'hold-receipt', body)
export const releaseReceipt = (no: string) => draftAction(no, 'release-receipt', {})
export const withdrawDraft = (no: string, body: DraftActionBody = {}) =>
  draftAction(no, 'withdraw', body)
export const voidDraft = (no: string, body: DraftActionBody = {}) => draftAction(no, 'void', body)
export const registerAppendix = (no: string, body: DraftActionBody = {}) =>
  draftAction(no, 'appendix', body)
export const replaceDraft = (no: string, body: DraftActionBody = {}) =>
  draftAction(no, 'replace', body)

/** 打印稿在前端路由中的地址（干净的对外打印文档，不含日常页面框架）。 */
export function printDocumentUrl(moduleKey: string, draftNo: string, autoprint = false): string {
  const base = `/print/${encodeURIComponent(moduleKey)}/${encodeURIComponent(draftNo)}`
  return autoprint ? `${base}?autoprint=1` : base
}
