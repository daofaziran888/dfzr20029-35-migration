# 网络舆情智能预警平台

采集多源舆情数据，用本地文本分类模型判断情感倾向与预警等级，低置信度转人工研判。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 信息源管理 | `source` | 信息源 | 源名称、源类型、URL |
| 采集任务 | `crawl` | 采集任务 | 任务名称、信息源、关键词 |
| 舆情收录 | `inbox` | 舆情条目 | 标题、来源、URL |
| 情感模型 | `model` | 模型版本 | 模型名称、算法类型、训练样本数 |
| 情感分析 | `predict` | 分析结果 | 舆情编号、预测情感、置信度 |
| 预警规则 | `rule` | 预警规则 | 规则名称、触发条件、预警等级 |
| 预警事件 | `alert` | 预警事件 | 事件编号、舆情编号、预警等级 |
| 专题追踪 | `topic` | 专题 | 专题名称、关键词组合、创建日期 |
| 人工研判 | `review` | 研判记录 | 舆情编号、研判人、研判意见 |
| 复核任务 | `task` | 复核单 | 任务编号、舆情编号、复核原因 |
| 标签字典 | `label` | 标签 | 标签名称、标签类别、判定说明 |
| 关键词库 | `keyword` | 关键词 | 关键词、词性、权重 |
| 舆情报告 | `report` | 舆情报告 | 报告名称、报告周期、统计范围 |
| 趋势分析 | `trend` | 趋势数据 | 分析日期、话题名称、热度值 |
| 标注反馈 | `feedback` | 标注记录 | 舆情编号、原始预测、人工标注 |
| 模型重训 | `retrain` | 训练记录 | 训练编号、训练样本、训练日期 |
| 敏感词管理 | `sensitive` | 敏感词 | 敏感词、级别、启用日期 |
| 竞品分析 | `compete` | 竞品档案 | 竞品名称、监测关键词、最新动态 |
| 信源核验 | `verify` | 核验记录 | 信息源编号、核验日期、核验方式 |
| 监控面板 | `dashboard` | 统计指标 | 统计日期、指标名称、指标值 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 信息源对外打印稿与交接清单

信息源管理（`source`）在日常工作台之外新增了一条**对外打印交接**链路，解决“浏览器打印预览把内部备注和办理按钮一起带出”的问题：

- 日常工作页 `/source` 仍展示全部字段（含内部`备注`）和每行办理按钮；表格首列新增统一编号 `SOURCE-####`（与`信源核验`模块的`信息源编号`口径一致），屏幕列表与打印清单共用同一编号规则。
- 点击页首`打印对外稿`时，前端同步取点击瞬间的筛选条件，后端按同一筛选重新查询并生成**快照打印稿**（落库到 `handover_drafts`），随即在新标签打开独立打印文档路由 `/print/source/{draft_no}`。该路由不套工作台框架，DOM 中没有任何按钮，表格只含`编号、源名称、源类型、URL、采集频率、负责人、是否启用、状态`等公开栏目；`备注`等内部字段在 `SourceService.INTERNAL_FIELDS` 投影边界处被剔除，来源名称中的 `**`、`<b>` 等格式字符按原文文本输出。
- 打印稿编号形如 `DY-SOURCE-YYYYMMDD-####`，生成结果立即回写页面内的`交接清单`面板（`SourceHandoverPanel.vue`）。**打开打印预览/打印文档只读取记录，不会把稿子记为已交**；交稿与签收是清单上的显式动作。
- 交接状态机：`已生成 → 已交 → 已签收`，另有`已撤回`（未签收、来信更正后撤回并改选范围）与`已作废`（已签收旧稿更正路径之二）。已签收旧稿的两条更正路径：
  1. `登记更正附页`：生成 `kind=更正附页` 且 `parent_no=旧稿` 的独立附页，附页单独交稿/签收；
  2. `作废并重签`：旧稿置`已作废`，按当前筛选生成 `kind=重签新稿` 的新稿（`parent_no=旧稿`），等待接收岗重签。
  已签收稿可`暂扣回执`；旧号记录详情中的“更正链与欠签核对”逐份标明欠签方（`交班人`待交稿 / `接收部门`待签收）。
- 主要接口（`app/routers/handover.py`，注册在通用资源路由之前）：
  - `POST /api/handover/print-drafts`（建稿快照，body：`module/filters/operator/kind/parent_no/correction_note`）
  - `GET  /api/handover/print-drafts?module=source`、`GET /api/handover/print-drafts/{draft_no}`（含 `chain` 更正链）
  - `GET  /api/handover/summary?module=source`
  - `POST /api/handover/print-drafts/{no}/{deliver|sign|hold-receipt|release-receipt|withdraw|void|appendix|replace}`
- 并发与范围切换：打印稿内容以点击时落库的快照为准；之后切换筛选、再次打印或刷新旧预览，都不会给已有稿子带入其他来源（后端建稿与查询均按编号读快照）。

## 工作台使用

分类器在本机用带标签的反馈样本构建 TF-IDF 向量，按余弦相似度寻找邻近样本。样本不足或类别分数接近时转人工复核，复核记录会进入后续预测。无需模型密钥。
