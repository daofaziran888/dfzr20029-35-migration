<template>
  <div class="print-page" data-testid="print-document-page" :data-draft-no="draftNo">
    <div v-if="loading" class="print-state" data-testid="print-loading">正在读取打印稿…</div>
    <div v-else-if="errorMessage" class="print-state print-error" data-testid="print-error">
      {{ errorMessage }}
    </div>

    <article v-else-if="draft" class="print-sheet" data-testid="print-sheet">
      <header class="sheet-head">
        <div class="sheet-brand">网络舆情智能预警平台 · 信息源核对</div>
        <h1 class="sheet-title" data-testid="print-title">
          {{ draft.title }}<template v-if="draft.kind && draft.kind !== '原稿'">（{{ draft.kind }}）</template>
        </h1>
        <div class="sheet-no-line">
          <span>打印稿编号：<strong data-testid="print-draft-no">{{ draft.draft_no }}</strong></span>
          <span v-if="draft.parent_no">关联旧稿编号：<strong>{{ draft.parent_no }}</strong></span>
          <span class="sheet-status-tag" :data-status="draft.status">{{ draft.status }}</span>
        </div>
      </header>

      <section class="sheet-meta" aria-label="打印范围">
        <dl>
          <div><dt>出具时间</dt><dd>{{ draft.created_at }}</dd></div>
          <div><dt>交班人</dt><dd>{{ draft.operator || '交班人' }}</dd></div>
          <div><dt>筛选范围</dt><dd data-testid="print-scope">{{ draft.scope?.summary || '全部来源' }}</dd></div>
          <div><dt>来源条数</dt><dd data-testid="print-count">{{ draft.item_count }} 条</dd></div>
        </dl>
      </section>

      <section v-if="draft.correction_note" class="sheet-correction" data-testid="print-correction">
        <h2>更正说明</h2>
        <p>{{ draft.correction_note }}</p>
      </section>

      <section class="sheet-table-wrap">
        <table class="sheet-table" data-testid="print-table">
          <thead>
            <tr>
              <th v-for="column in draft.columns" :key="column" scope="col">{{ column }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(item, index) in draft.items" :key="String(item['编号'] ?? index)" :data-testid="`print-row-${index}`">
              <td
                v-for="column in draft.columns"
                :key="column"
                class="print-cell"
                :class="{ 'cell-code': column === '编号' }"
              >
                {{ formatCell(item[column]) }}
              </td>
            </tr>
            <tr v-if="!draft.items.length">
              <td :colspan="draft.columns.length" class="sheet-empty" data-testid="print-empty">
                当前筛选范围没有匹配的信息源，本稿为空清单。
              </td>
            </tr>
          </tbody>
        </table>
      </section>

      <section class="sheet-sign" aria-label="接收签收">
        <p>请接收部门核对上表中的<strong>编号、名称与状态</strong>后签收：</p>
        <div class="sign-lines">
          <span>接收部门（盖章）：<i></i></span>
          <span>接收岗签收人：<i></i></span>
          <span>签收日期：<i></i></span>
        </div>
      </section>

      <footer class="sheet-foot">
        <p>
          本稿为可交接收部门核对的对外打印稿，仅含来源名称、编号、状态等既有公开栏目；
          内部工作说明与日常办理操作不在本稿范围内。来源名称中的格式文字按原文印制。
        </p>
        <p class="sheet-foot-no">打印稿编号 {{ draft.draft_no }} · 生成于 {{ draft.created_at }}</p>
      </footer>
    </article>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'

import { getPrintDraft } from '@/api/handover'
import type { PrintDraft } from '@/data/types'

const route = useRoute()
const moduleKey = String(route.params.moduleKey ?? 'source')
const draftNo = String(route.params.draftNo ?? '')

const draft = ref<PrintDraft | null>(null)
const loading = ref(true)
const errorMessage = ref('')

function formatCell(value: unknown): string {
  if (value === null || value === undefined || value === '') return '—'
  // 一律按原文文本输出：**、#、<b> 等格式字符不会被解析成标签或样式。
  return String(value)
}

// 说明：本路由是独立的“对外打印文档”，DOM 中不放任何按钮，也不在加载时自动唤起
// 打印对话框——它本身按 A4 打印样式排版，既是打印预览面，也可直接由浏览器
// （Ctrl/Cmd+P）打印或由自动化脚本另存 PDF；自动 window.print() 会让同一页面的
// CDP printToPDF 进入“Page is already being printed”状态，故不在此触发。
onMounted(async () => {
  try {
    draft.value = await getPrintDraft(draftNo)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '打印稿读取失败'
  } finally {
    loading.value = false
  }
})
</script>

<style scoped>
.print-page {
  min-height: 100vh;
  background: #e9ecef;
  padding: 28px 16px;
  display: flex;
  justify-content: center;
}
.print-state {
  margin: 80px auto;
  padding: 24px 32px;
  background: #fff;
  border: 1px solid #cfd8d2;
  border-radius: 10px;
  color: #33483f;
  font-size: 15px;
}
.print-error {
  color: #b42318;
}
.print-sheet {
  width: min(960px, 100%);
  background: #fff;
  padding: 40px 48px 36px;
  border-radius: 6px;
  box-shadow: 0 10px 40px rgb(15 23 42 / 18%);
  color: #111;
  font-size: 13.5px;
  line-height: 1.7;
}
.sheet-head {
  border-bottom: 2.5px solid #173c32;
  padding-bottom: 14px;
  margin-bottom: 16px;
}
.sheet-brand {
  font-size: 12px;
  letter-spacing: 0.18em;
  color: #50665e;
}
.sheet-title {
  font-size: 26px;
  margin: 6px 0 10px;
  letter-spacing: 0.02em;
  color: #173c32;
}
.sheet-no-line {
  display: flex;
  flex-wrap: wrap;
  gap: 18px;
  align-items: center;
  font-size: 13px;
  color: #33483f;
}
.sheet-status-tag {
  margin-left: auto;
  border: 1px solid #173c32;
  color: #173c32;
  border-radius: 999px;
  padding: 1px 12px;
  font-size: 12px;
}
.sheet-meta dl {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px 20px;
  margin: 0 0 16px;
}
.sheet-meta dl > div {
  border: 1px solid #d8e0db;
  border-radius: 6px;
  padding: 8px 10px;
  background: #f7faf8;
  min-width: 0;
}
.sheet-meta dt {
  font-size: 11px;
  color: #6b7f76;
}
.sheet-meta dd {
  margin: 2px 0 0;
  font-weight: 600;
  word-break: break-all;
}
.sheet-correction {
  border: 1px solid #b58a3c;
  background: #fdf6e7;
  border-radius: 6px;
  padding: 10px 14px;
  margin-bottom: 16px;
}
.sheet-correction h2 {
  font-size: 15px;
  margin: 0 0 4px;
  color: #7a5310;
}
.sheet-correction p {
  margin: 0;
  white-space: pre-wrap;
}
.sheet-table-wrap {
  border: 1px solid #9fb3a8;
}
.sheet-table {
  width: 100%;
  border-collapse: collapse;
  table-layout: auto;
}
.sheet-table th,
.sheet-table td {
  border: 1px solid #c3cfc8;
  padding: 7px 9px;
  text-align: left;
  vertical-align: top;
  word-break: break-word;
  overflow-wrap: anywhere;
  font-size: 12.5px;
}
.sheet-table th {
  background: #e6ede7;
  color: #1d3a2f;
  font-size: 12.5px;
  white-space: nowrap;
}
.print-cell {
  white-space: pre-wrap;
}
/* 编号列保持整串不折行，保证 PDF 可检索文字里编号完整（SOURCE-0006） */
.cell-code {
  white-space: nowrap !important;
  font-family: "IBM Plex Mono", "SFMono-Regular", Consolas, monospace;
  font-weight: 700;
  color: #173c32;
}
.sheet-table tbody tr:nth-child(even) td {
  background: #fafcfb;
}
.sheet-empty {
  text-align: center;
  color: #6b7f76;
  padding: 26px 10px !important;
}
.sheet-sign {
  margin-top: 26px;
  border-top: 1px dashed #9fb3a8;
  padding-top: 16px;
}
.sheet-sign p {
  margin: 0 0 14px;
}
.sign-lines {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 26px;
  font-size: 14px;
}
.sign-lines span {
  display: flex;
  align-items: flex-end;
  gap: 6px;
  white-space: nowrap;
}
.sign-lines i {
  flex: 1;
  display: inline-block;
  border-bottom: 1px solid #33483f;
  height: 1.4em;
}
.sheet-foot {
  margin-top: 26px;
  border-top: 1px solid #d8e0db;
  padding-top: 10px;
  color: #6b7f76;
  font-size: 11.5px;
}
.sheet-foot p {
  margin: 2px 0;
}
.sheet-foot-no {
  text-align: right;
}

/* 打印 / 另存 PDF：去掉屏幕外壳与阴影，按 A4 输出 */
@page {
  size: A4;
  margin: 12mm;
}
@media print {
  .print-page {
    display: block;
    background: #fff;
    padding: 0;
    min-height: auto;
  }
  .print-sheet {
    width: auto;
    padding: 0;
    border-radius: 0;
    box-shadow: none;
  }
  .sheet-table th {
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }
  .sheet-meta dl > div,
  .sheet-correction,
  .sheet-table tbody tr:nth-child(even) td,
  .sheet-status-tag {
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }
}
</style>
