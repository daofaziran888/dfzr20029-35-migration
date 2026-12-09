/** 工作台的记录、分页结果与操作回执。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  hold?: { action: string; source: string; match_field: string; source_status: string; message: string } | null
  metrics: string[]
  /** 对外编号前缀，如 SOURCE -> 列表与打印稿统一显示 SOURCE-0001 */
  codePrefix?: string | null
  /** 是否启用“对外打印稿 + 交接清单”能力 */
  printHandover?: boolean
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
  entry?: unknown
}

/** 对外打印交接清单：打印稿快照与签收流转 */
export type DraftStatus = '已生成' | '已交' | '已签收' | '已撤回' | '已作废'
export type DraftKind = '原稿' | '更正附页' | '重签新稿'

export type PrintItem = {
  id?: number
  编号: string
  [field: string]: string | number | null | undefined
}

export type DraftEvent = {
  at: string
  action: string
  actor?: string
  detail?: string
}

export type SignatureState = {
  signed: boolean
  receipt_held: boolean
  owed_by: string | null
  label: string
}

export type ChainNode = {
  draft_no: string
  kind: DraftKind | string
  parent_no: string | null
  status: DraftStatus | string
  item_count: number
  created_at: string
  signature: SignatureState
}

export type OutstandingItem = {
  draft_no: string
  kind: DraftKind | string
  status: DraftStatus | string
  label: string
  owed_by: string | null
}

export type DraftChain = {
  items: ChainNode[]
  outstanding: OutstandingItem[]
}

export type PrintDraft = {
  draft_no: string
  module: string
  module_name?: string
  title: string
  kind: DraftKind | string
  parent_no: string | null
  columns: string[]
  scope: { filters: Record<string, string>; summary: string }
  items: PrintItem[]
  item_count: number
  total?: number
  status: DraftStatus | string
  operator?: string
  correction_note?: string
  created_at: string
  delivered_at: string | null
  signed_at: string | null
  signer: string | null
  receiver?: string | null
  receipt_held: boolean
  receipt_held_at?: string | null
  hold_reason?: string
  withdrawn_at?: string | null
  withdraw_reason?: string
  voided_at?: string | null
  void_reason?: string
  appendix_no?: string | null
  replacement_no?: string | null
  events: DraftEvent[]
  signature?: SignatureState
  chain?: DraftChain
}

export type HandoverSummary = {
  module: string
  total: number
  counts: Record<string, number>
  pending_sign: Pick<PrintDraft, 'draft_no' | 'kind' | 'item_count' | 'created_at'>[]
  pending_delivery: Pick<PrintDraft, 'draft_no' | 'kind' | 'item_count' | 'created_at'>[]
  receipt_held: number
  outstanding: OutstandingItem[]
}

export type HandoverListResult = {
  items: PrintDraft[]
  total: number
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}
