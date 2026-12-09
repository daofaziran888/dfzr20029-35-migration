<template>
  <section class="handover-panel" data-testid="handover-panel" :data-module="moduleKey">
    <header class="ho-head">
      <div>
        <h3 class="ho-title">交接清单 · 信息源打印稿</h3>
        <p class="ho-desc">
          每次“打印对外稿”按点击时的筛选范围生成快照并回写本清单；打开打印预览不会记为已交。
          对外打印稿只含编号、名称、状态等公开栏目，内部备注始终不进入打印文档。
        </p>
      </div>
      <button class="btn ghost ho-refresh" type="button" data-testid="handover-refresh" @click="refresh">
        刷新清单
      </button>
    </header>

    <div class="ho-summary" data-testid="handover-summary" aria-live="polite">
      <span class="ho-chip">打印稿 {{ summary?.total ?? drafts.length }} 份</span>
      <span class="ho-chip" data-testid="ho-count-generated">已生成 {{ counts['已生成'] ?? 0 }}</span>
      <span class="ho-chip ho-chip-warn" data-testid="ho-count-delivered">已交待签收 {{ counts['已交'] ?? 0 }}</span>
      <span class="ho-chip ho-chip-ok" data-testid="ho-count-signed">已签收 {{ counts['已签收'] ?? 0 }}</span>
      <span class="ho-chip ho-chip-hold" v-if="(summary?.receipt_held ?? 0) > 0" data-testid="ho-count-held">
        回执暂扣 {{ summary?.receipt_held }}
      </span>
      <span class="ho-chip" v-if="(counts['已撤回'] ?? 0) > 0">已撤回 {{ counts['已撤回'] }}</span>
      <span class="ho-chip" v-if="(counts['已作废'] ?? 0) > 0">已作废 {{ counts['已作废'] }}</span>
      <label class="ho-signer">
        签收人
        <input v-model="signer" data-testid="handover-signer" placeholder="接收岗签收人" />
      </label>
    </div>

    <p v-if="notice" class="ho-notice" data-testid="handover-notice">{{ notice }}</p>
    <p v-if="errorMessage" class="error-text ho-error" data-testid="handover-error">{{ errorMessage }}</p>

    <div class="table-scroll ho-table-scroll">
      <table class="data-table ho-table">
        <thead>
          <tr>
            <th>打印编号 / 记录</th>
            <th>类型</th>
            <th>出具范围</th>
            <th>条数</th>
            <th>流转状态</th>
            <th>欠签核对</th>
            <th>登记时间</th>
            <th>办理</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="draft in sortedDrafts"
            :key="draft.draft_no"
            class="ho-row"
            :data-testid="`handover-row-${draft.draft_no}`"
            :data-status="draft.status"
          >
            <td class="ho-no-cell">
              <button
                type="button"
                class="ho-no-link"
                :data-testid="`handover-detail-toggle-${draft.draft_no}`"
                @click="toggleDetail(draft.draft_no)"
              >
                {{ draft.draft_no }}
              </button>
              <div v-if="draft.parent_no" class="ho-parent">关联 {{ draft.parent_no }}</div>
            </td>
            <td>
              <span class="ho-kind" :data-kind="draft.kind">{{ draft.kind }}</span>
            </td>
            <td class="ho-scope">{{ draft.scope?.summary || '全部来源' }}</td>
            <td data-testid="`handover-count-${draft.draft_no}`">{{ draft.item_count }}</td>
            <td>
              <span class="ho-status" :data-status="draft.status">{{ draft.status }}</span>
              <div v-if="draft.receipt_held" class="ho-held-tag">回执暂扣</div>
            </td>
            <td class="ho-owed">
              <span v-if="draft.signature?.owed_by" class="ho-owed-tag" :data-owed="draft.signature.owed_by">
                {{ draft.signature.label }}
              </span>
              <span v-else class="ho-ok-text">{{ draft.signature?.label || '—' }}</span>
            </td>
            <td class="ho-time">{{ draft.created_at }}</td>
            <td class="row-actions ho-actions">
              <button
                type="button"
                class="link"
                :data-testid="`handover-preview-${draft.draft_no}`"
                @click="openPreview(draft)"
              >
                打印预览
              </button>
              <button
                v-if="draft.status === '已生成'"
                type="button"
                class="link"
                :data-testid="`handover-deliver-${draft.draft_no}`"
                :disabled="busy === busyKey(draft.draft_no, 'deliver')"
                @click="run(draft.draft_no, 'deliver', () => deliverDraft(draft.draft_no, { receiver: signer || '接收部门' }), '已登记交稿')"
              >
                登记交稿
              </button>
              <button
                v-if="draft.status === '已生成' || draft.status === '已交'"
                type="button"
                class="link ho-sign-btn"
                :data-testid="`handover-sign-${draft.draft_no}`"
                :disabled="busy === busyKey(draft.draft_no, 'sign')"
                @click="run(draft.draft_no, 'sign', () => signDraft(draft.draft_no, { signer: signer || '接收岗' }), '签收已登记')"
              >
                签收
              </button>
              <button
                v-if="draft.status === '已签收' && !draft.receipt_held"
                type="button"
                class="link"
                :data-testid="`handover-hold-${draft.draft_no}`"
                :disabled="busy === busyKey(draft.draft_no, 'hold-receipt')"
                @click="run(draft.draft_no, 'hold-receipt', () => holdReceipt(draft.draft_no, { reason: '来信更正，回执暂扣' }), '回执已暂扣')"
              >
                暂扣回执
              </button>
              <button
                v-if="draft.status === '已签收' && draft.receipt_held"
                type="button"
                class="link"
                :data-testid="`handover-release-${draft.draft_no}`"
                :disabled="busy === busyKey(draft.draft_no, 'release-receipt')"
                @click="run(draft.draft_no, 'release-receipt', () => releaseReceipt(draft.draft_no), '暂扣已解除')"
              >
                解除暂扣
              </button>
              <button
                v-if="draft.status === '已生成' || draft.status === '已交'"
                type="button"
                class="link ho-danger"
                :data-testid="`handover-withdraw-${draft.draft_no}`"
                :disabled="busy === busyKey(draft.draft_no, 'withdraw')"
                @click="run(draft.draft_no, 'withdraw', () => withdrawDraft(draft.draft_no, { reason: '来信更正：撤回该份打印并改选另一范围' }), '打印稿已撤回')"
              >
                撤回打印
              </button>
              <button
                v-if="draft.status === '已签收'"
                type="button"
                class="link"
                :data-testid="`handover-appendix-toggle-${draft.draft_no}`"
                @click="toggleAppendixForm(draft.draft_no)"
              >
                登记更正附页
              </button>
              <button
                v-if="draft.status === '已签收'"
                type="button"
                class="link ho-warn"
                :data-testid="`handover-replace-${draft.draft_no}`"
                :disabled="busy === busyKey(draft.draft_no, 'replace')"
                @click="run(draft.draft_no, 'replace', () => replaceDraft(draft.draft_no, { filters: props.filters, reason: '作废旧稿，按当前筛选范围重签' }), '已作废旧稿并生成重签新稿')"
              >
                作废并重签
              </button>
              <button
                v-if="draft.status === '已生成' || draft.status === '已交' || draft.status === '已签收'"
                type="button"
                class="link ho-danger"
                :data-testid="`handover-void-${draft.draft_no}`"
                :disabled="busy === busyKey(draft.draft_no, 'void')"
                @click="run(draft.draft_no, 'void', () => voidDraft(draft.draft_no, { reason: '来信更正：作废旧稿等待接收岗重签' }), '旧稿已作废')"
              >
                作废
              </button>
            </td>
          </tr>
          <tr v-if="!drafts.length">
            <td colspan="8" class="empty-state">
              还没有打印稿。设置筛选范围后点击页首“打印对外稿”，生成的打印结果会回写本清单。
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- 更正附页登记表单 -->
    <div v-if="appendixNo" class="ho-appendix-form" data-testid="handover-appendix-form">
      <h4>为旧稿 {{ appendixNo }} 登记更正附页</h4>
      <p class="ho-form-hint">
        附页按工作台当前筛选范围生成快照：{{ currentFilterSummary }}（不会携带内部备注）。
      </p>
      <label class="ho-field">
        <span>更正说明（将印在对外附页上）</span>
        <textarea v-model="appendixNote" rows="3" data-testid="handover-appendix-note" placeholder="例如：更正 SOURCE-0003 的状态为已确认，以本附页为准。"></textarea>
      </label>
      <div class="page-actions">
        <button type="button" class="btn" data-testid="handover-appendix-cancel" @click="appendixNo = null">取消</button>
        <button
          type="button"
          class="btn primary"
          data-testid="handover-appendix-submit"
          :disabled="busy === `appendix:${appendixNo}`"
          @click="submitAppendix"
        >
          生成更正附页
        </button>
      </div>
    </div>

    <!-- 旧号打印记录详情：时间线 + 更正链欠签核对 + 安全快照 -->
    <div v-if="expandedNo" class="ho-detail" data-testid="handover-detail" :data-draft-no="expandedNo">
      <div v-if="detailLoading" class="ho-detail-state">正在打开旧号打印记录…</div>
      <template v-else-if="detail">
        <div class="ho-detail-head">
          <h4>打印记录 {{ detail.draft_no }}（{{ detail.kind }} · {{ detail.status }}）</h4>
          <button type="button" class="btn ghost" data-testid="handover-detail-close" @click="closeDetail">收起</button>
        </div>

        <section class="ho-chain" data-testid="handover-chain">
          <h5>更正链与欠签核对</h5>
          <ul class="ho-chain-list">
            <li v-for="node in detail.chain?.items ?? [detailNode(detail)]" :key="node.draft_no" class="ho-chain-item">
              <span class="ho-chain-no">{{ node.draft_no }}</span>
              <span class="ho-kind" :data-kind="node.kind">{{ node.kind }}</span>
              <span class="ho-status" :data-status="node.status">{{ node.status }}</span>
              <span :class="node.signature?.owed_by ? 'ho-owed-tag' : 'ho-ok-text'" :data-owed="node.signature?.owed_by || ''">
                {{ node.signature?.label || node.status }}
              </span>
            </li>
          </ul>
          <div v-if="detail.chain?.outstanding?.length" class="ho-outstanding" data-testid="handover-outstanding">
            <p v-for="item in detail.chain.outstanding" :key="item.draft_no" class="ho-outstanding-item">
              <strong>{{ item.draft_no }}</strong>（{{ item.kind }}）：{{ item.label }}——欠签方：{{ item.owed_by }}
            </p>
          </div>
          <p v-else class="ho-ok-text" data-testid="handover-no-outstanding">本链各稿均已签收或已终结，无待办欠签。</p>
        </section>

        <section class="ho-events">
          <h5>流转记录</h5>
          <ol class="ho-timeline">
            <li v-for="event in detail.events" :key="event.at + event.action">
              <time>{{ event.at }}</time>
              <strong>{{ event.action }}</strong>
              <span>{{ event.actor }}</span>
              <span v-if="event.detail" class="ho-event-detail">{{ event.detail }}</span>
            </li>
          </ol>
        </section>

        <section class="ho-snapshot">
          <h5>本稿对外快照（{{ detail.item_count }} 条，无内部备注）</h5>
          <div class="table-scroll">
            <table class="data-table ho-snapshot-table">
              <thead>
                <tr><th v-for="column in detail.columns" :key="column">{{ column }}</th></tr>
              </thead>
              <tbody>
                <tr v-for="(item, index) in detail.items" :key="String(item['编号'] ?? index)">
                  <td v-for="column in detail.columns" :key="column">{{ item[column] ?? '—' }}</td>
                </tr>
                <tr v-if="!detail.items.length">
                  <td :colspan="detail.columns.length" class="empty-state">空清单（筛选无匹配来源）</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      </template>
      <p v-else class="error-text">打印记录读取失败</p>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'

import {
  deliverDraft,
  getPrintDraft,
  holdReceipt,
  listPrintDrafts,
  registerAppendix,
  releaseReceipt,
  replaceDraft,
  signDraft,
  voidDraft,
  withdrawDraft,
  printDocumentUrl,
  loadHandoverSummary,
} from '@/api/handover'
import type { HandoverSummary, PrintDraft } from '@/data/types'

const props = defineProps<{
  moduleKey: string
  filters: Record<string, string>
}>()

const drafts = ref<PrintDraft[]>([])
const summary = ref<HandoverSummary | null>(null)
const signer = ref('接收岗')
const busy = ref('')
const notice = ref('')
const errorMessage = ref('')

const expandedNo = ref<string | null>(null)
const detail = ref<PrintDraft | null>(null)
const detailLoading = ref(false)
const appendixNo = ref<string | null>(null)
const appendixNote = ref('')

const counts = computed<Record<string, number>>(() => summary.value?.counts ?? {})

const sortedDrafts = computed(() =>
  [...drafts.value].sort((a, b) => {
    const byTime = String(b.created_at ?? '').localeCompare(String(a.created_at ?? ''))
    return byTime || b.draft_no.localeCompare(a.draft_no)
  }),
)

const currentFilterSummary = computed(() => {
  const entries = Object.entries(props.filters).filter(([, value]) => String(value ?? '').trim())
  return entries.length ? entries.map(([key, value]) => `${key} 包含“${value}”`).join('；') : '全部来源（无筛选）'
})

function busyKey(no: string, action: string) {
  return `${no}:${action}`
}

async function refresh() {
  errorMessage.value = ''
  try {
    const [list, sum] = await Promise.all([
      listPrintDrafts(props.moduleKey),
      loadHandoverSummary(props.moduleKey),
    ])
    drafts.value = list.items
    summary.value = sum
    if (expandedNo.value) await loadDetail(expandedNo.value)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '交接清单读取失败'
  }
}

function openPreview(draft: PrintDraft) {
  // 新标签打开干净的对外打印文档（打印预览面）；原工作页与原行保持不动，
  // 取消/关闭预览后可在原行继续签收。
  window.open(printDocumentUrl(props.moduleKey, draft.draft_no), '_blank', 'noopener')
}

async function run(no: string, action: string, task: () => Promise<{ ok: boolean; message: string }>, okText: string) {
  if (busy.value) return
  busy.value = busyKey(no, action)
  errorMessage.value = ''
  notice.value = ''
  try {
    const result = await task()
    if (!result.ok) throw new Error(result.message)
    notice.value = `${okText}：${result.message}`
    await refresh()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '交接操作失败'
  } finally {
    busy.value = ''
  }
}

async function toggleDetail(no: string) {
  if (expandedNo.value === no) {
    closeDetail()
    return
  }
  expandedNo.value = no
  await loadDetail(no)
}

async function loadDetail(no: string) {
  detailLoading.value = true
  try {
    detail.value = await getPrintDraft(no)
  } catch (error) {
    detail.value = null
    errorMessage.value = error instanceof Error ? error.message : '打印记录读取失败'
  } finally {
    detailLoading.value = false
  }
}

function closeDetail() {
  expandedNo.value = null
  detail.value = null
}

function toggleAppendixForm(no: string) {
  appendixNo.value = appendixNo.value === no ? null : no
  appendixNote.value = ''
}

async function submitAppendix() {
  const no = appendixNo.value
  if (!no || busy.value) return
  busy.value = `appendix:${no}`
  errorMessage.value = ''
  notice.value = ''
  try {
    const result = await registerAppendix(no, {
      filters: { ...props.filters },
      correction_note: appendixNote.value.trim() || undefined,
      operator: '交班人',
    })
    if (!result.ok) throw new Error(result.message)
    const created = result.entry as PrintDraft | null
    notice.value = `更正附页 ${created?.draft_no ?? ''} 已生成并回写交接清单`
    appendixNo.value = null
    appendixNote.value = ''
    await refresh()
    if (created?.draft_no) {
      expandedNo.value = no
      await loadDetail(no)
    }
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '更正附页登记失败'
  } finally {
    busy.value = ''
  }
}

function detailNode(draft: PrintDraft) {
  return {
    draft_no: draft.draft_no,
    kind: draft.kind,
    parent_no: draft.parent_no,
    status: draft.status,
    item_count: draft.item_count,
    created_at: draft.created_at,
    signature: draft.signature ?? { signed: false, receipt_held: false, owed_by: null, label: draft.status },
  }
}

defineExpose({ refresh })

// 面板挂载即加载交接清单与汇总。
void refresh()
</script>

<style scoped>
.handover-panel {
  margin: 18px 0 8px;
  background: #fff;
  border: 1px solid var(--border, #cfdbd5);
  border-radius: 12px;
  padding: 18px 20px;
}
.ho-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
  flex-wrap: wrap;
}
.ho-title {
  margin: 0;
  font-size: 18px;
  color: #173c32;
}
.ho-desc {
  margin: 6px 0 0;
  font-size: 12.5px;
  color: #50665e;
  max-width: 900px;
  line-height: 1.6;
}
.ho-refresh {
  min-height: 36px;
  padding: 4px 12px;
  font-size: 13px;
}
.ho-summary {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin: 14px 0 10px;
}
.ho-chip {
  border: 1px solid #cfdbd5;
  background: #f4f8f5;
  color: #344e40;
  border-radius: 999px;
  padding: 3px 12px;
  font-size: 12.5px;
  white-space: nowrap;
}
.ho-chip-warn {
  border-color: #d8b25f;
  background: #fdf6e7;
  color: #7a5310;
}
.ho-chip-ok {
  border-color: #9cc7a8;
  background: #eaf6ee;
  color: #1d6b3a;
}
.ho-chip-hold {
  border-color: #d99a92;
  background: #fdeeea;
  color: #9b2c1e;
}
.ho-signer {
  margin-left: auto;
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12.5px;
  color: #50665e;
}
.ho-signer input {
  width: 130px;
  border: 1px solid #9eafa4;
  border-radius: 6px;
  padding: 6px 8px;
  font: inherit;
}
.ho-notice {
  margin: 6px 0;
  padding: 8px 12px;
  background: #eaf6ee;
  border: 1px solid #9cc7a8;
  color: #1d6b3a;
  border-radius: 8px;
  font-size: 13px;
}
.ho-error {
  margin: 6px 0;
  font-size: 13px;
}
.ho-table-scroll {
  border: 1px solid var(--border, #cfdbd5);
  border-radius: 10px;
}
.ho-table th,
.ho-table td {
  font-size: 12.5px;
  vertical-align: top;
}
.ho-no-cell {
  min-width: 170px;
}
.ho-no-link {
  border: none;
  background: none;
  padding: 0;
  color: #175849;
  font-weight: 700;
  font-family: 'IBM Plex Mono', monospace;
  cursor: pointer;
  text-decoration: underline;
  text-underline-offset: 3px;
}
.ho-parent {
  margin-top: 3px;
  font-size: 11px;
  color: #6b7f76;
  font-family: 'IBM Plex Mono', monospace;
}
.ho-scope {
  min-width: 160px;
  color: #33483f;
}
.ho-time {
  white-space: nowrap;
  color: #6b7f76;
  font-size: 12px;
}
.ho-kind {
  display: inline-block;
  border-radius: 6px;
  padding: 1px 8px;
  font-size: 12px;
  background: #e6ede7;
  color: #344e40;
  white-space: nowrap;
}
.ho-kind[data-kind='更正附页'] {
  background: #fdf6e7;
  color: #7a5310;
}
.ho-kind[data-kind='重签新稿'] {
  background: #e8eefc;
  color: #274690;
}
.ho-status {
  display: inline-block;
  border-radius: 999px;
  padding: 1px 10px;
  font-size: 12px;
  white-space: nowrap;
  background: #eef1f0;
  color: #445;
}
.ho-status[data-status='已生成'] { background: #eef2ff; color: #35408f; }
.ho-status[data-status='已交'] { background: #fdf6e7; color: #7a5310; }
.ho-status[data-status='已签收'] { background: #eaf6ee; color: #1d6b3a; }
.ho-status[data-status='已撤回'],
.ho-status[data-status='已作废'] { background: #fdeeea; color: #9b2c1e; }
.ho-held-tag {
  margin-top: 3px;
  font-size: 11px;
  color: #9b2c1e;
}
.ho-owed {
  min-width: 150px;
}
.ho-owed-tag {
  display: inline-block;
  border-radius: 6px;
  padding: 2px 8px;
  font-size: 12px;
  background: #fdeeea;
  color: #9b2c1e;
  border: 1px solid #e3b3ab;
}
.ho-owed-tag[data-owed='交班人'] {
  background: #eef2ff;
  color: #35408f;
  border-color: #b9c4ec;
}
.ho-ok-text {
  color: #1d6b3a;
  font-size: 12px;
}
.ho-actions {
  min-width: 230px;
  gap: 4px 10px;
}
.ho-actions .link {
  font-size: 12.5px;
  min-height: auto;
  padding: 2px 0;
}
.ho-sign-btn {
  font-weight: 700;
}
.ho-danger {
  color: #b42318 !important;
}
.ho-warn {
  color: #9a6700 !important;
}
.ho-appendix-form {
  margin-top: 14px;
  border: 1px dashed #d8b25f;
  background: #fffdf6;
  border-radius: 10px;
  padding: 14px 16px;
}
.ho-appendix-form h4 {
  margin: 0 0 6px;
  color: #7a5310;
}
.ho-form-hint {
  margin: 0 0 10px;
  font-size: 12.5px;
  color: #6b5a2e;
}
.ho-field {
  display: block;
  margin-bottom: 10px;
}
.ho-field span {
  display: block;
  font-size: 12px;
  color: #50665e;
  margin-bottom: 4px;
}
.ho-field textarea {
  width: 100%;
  border: 1px solid #9eafa4;
  border-radius: 6px;
  padding: 8px;
  font: inherit;
  resize: vertical;
}
.ho-detail {
  margin-top: 16px;
  border-top: 2px solid #e6ede7;
  padding-top: 14px;
}
.ho-detail-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
}
.ho-detail-head h4 {
  margin: 0;
  font-size: 16px;
  color: #173c32;
  font-family: 'IBM Plex Mono', monospace;
}
.ho-detail-state {
  padding: 18px;
  color: #50665e;
}
.ho-chain,
.ho-events,
.ho-snapshot {
  margin-top: 14px;
}
.ho-chain h5,
.ho-events h5,
.ho-snapshot h5 {
  margin: 0 0 8px;
  font-size: 14px;
  color: #344e40;
}
.ho-chain-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.ho-chain-item {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
  border: 1px solid #e0e7e3;
  border-radius: 8px;
  padding: 8px 12px;
  background: #fafcfb;
  font-size: 12.5px;
}
.ho-chain-no {
  font-family: 'IBM Plex Mono', monospace;
  font-weight: 700;
  color: #173c32;
}
.ho-outstanding {
  margin-top: 8px;
  border-left: 4px solid #b42318;
  background: #fdeeea;
  border-radius: 0 8px 8px 0;
  padding: 8px 12px;
}
.ho-outstanding-item {
  margin: 4px 0;
  font-size: 13px;
  color: #7a2018;
}
.ho-timeline {
  list-style: none;
  margin: 0;
  padding: 0;
  border-left: 2px solid #cfdbd5;
}
.ho-timeline li {
  position: relative;
  padding: 4px 0 10px 16px;
  font-size: 12.5px;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: baseline;
}
.ho-timeline li::before {
  content: '';
  position: absolute;
  left: -6px;
  top: 9px;
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: #175849;
}
.ho-timeline time {
  color: #6b7f76;
  font-family: 'IBM Plex Mono', monospace;
  font-size: 11.5px;
}
.ho-event-detail {
  flex-basis: 100%;
  color: #50665e;
}
.ho-snapshot-table th,
.ho-snapshot-table td {
  font-size: 12px;
}
</style>
