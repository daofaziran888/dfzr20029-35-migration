import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'
import PrintDocumentView from '@/views/PrintDocumentView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    {
      // 对外打印稿：独立干净文档，不套工作台侧边栏，DOM 中无内部备注与办理按钮。
      path: '/print/:moduleKey/:draftNo',
      name: 'print-document',
      component: PrintDocumentView,
      meta: { bare: true },
    },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
