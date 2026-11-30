---
name: dfhis-frontend-flex-height-chain
description: >-
  DFHIS 前端列表页 flex 高度链旧技能入口。已并入 dfhis-frontend-scroll-boundaries（2026-11-27 技能库整理）；遇到列表页 calc(100% - Npx) 写死扣减、筛选区增行/折行导致分页栏与滚动条被裁切、min-height: 0 与 <dx-data-grid height="100%"> 高度链问题时，直接读取正本 dfhis-frontend-scroll-boundaries。
---

# 已并入 `dfhis-frontend-scroll-boundaries`

> 合并日期：2026-11-27（技能库整理）。列表页 `calc(100% - Npx)` 改用 flex 纵向高度链 + `min-height: 0` + `<dx-data-grid height="100%">` 包裹层（DFHIS-33340，`yiZhuXm.vue`）与校验清单已并入 [`dfhis-frontend-scroll-boundaries`](../dfhis-frontend-scroll-boundaries/SKILL.md) 的「flex 高度链」节。本文件仅保留旧名兼容，不再维护重复正文。

## 场景

列表页结构是「筛选栏 `df-search-bar` + 列表 `df-ptr`（内含 `<dx-data-grid>`）+ 分页 `.df-pagination`」。给筛选区加条件（单行变多行）后，页面底部的横向滚动条和分页栏整体被挤出可视区，用户看不到分页、无法翻页。

实例（DFHIS-33340，199 环境测试，2026-11-26）：主数据管理「医嘱项目管理」，页面 `df-web-zhushujugl` `src/pages/yiZhuZiDian/yiZhuXm.vue`（路由 `/yiZhuZiDian/yiZhuXm`，`df-web-main/src/config/apps/apps.prod.js` 注册）。提交 `5f71ca57`（DFHIS-32521）把筛选区改成 3 行（约 130px），列表容器仍是 `:style="height:calc(100% - 70px)"`，合计 `100% + 60px`，分页栏与表格横向滚动条被裁掉。

## 错误做法

- 列表容器高度写死扣减常量：`height: calc(100% - 70px)`。这个数字只对当时的筛选栏高度成立，筛选区每加一行就溢出一行的高度；中小分辨率下筛选条件折行同样会溢出。
- 发现溢出后只把 70 改成 130——仍是只对当前分辨率有效的常量，下次加条件或换分辨率再坏。
- 只看数据条数，或用 `querySelector('.df-pagination')` 非空判断「分页正常」；分页栏在视口外时 DOM 里仍然存在，非空不等于可见。

## 正确做法

用标准 flex 纵向高度链，让列表区拿「剩余高度」而不是「算出来的高度」：

1. 右侧容器 `display: flex; flex-direction: column; overflow: hidden;`，内容区 `flex: 1; min-height: 0; display: flex; flex-direction: column;`。
2. `.df-ptr` 列表区 `flex: 1; min-height: 0; display: flex; flex-direction: column; overflow: hidden;`，移除写死的 `height: calc(100% - 70px)` 与 `calc(100% - 60px - ...)`。
3. 用一个包裹层（`flex: 1; min-height: 0; overflow: hidden;`）包住 `<dx-data-grid height="100%">`，让 DevExtreme 表格拿到精确的剩余像素高度，才会正确渲染纵向/横向滚动条。
4. 分页栏、详情面板、底部导入栏等固定高度块设 `flex-shrink: 0`，保证始终可见。
5. 每一层都要有 `min-height: 0`：flex 子项默认 `min-height: auto`，内容会把容器撑高，少一层就会在底部被裁。
6. 顺带把非标准的 `<row>` 标签改成 `<df-row>`。

## 验证

- 单测：对页面模板做静态断言（本单 `tests/yiZhuZiDian/yiZhuXmLayout.test.js`）——不存在写死扣减高度，关键容器带 flex 与 `min-height: 0`。
- 真实页面量几何：`.df-pagination` 的 `bottom <= viewportHeight`、`dx-data-grid` 存在可滚动容器；在标准分辨率和一个中小分辨率各量一次（筛选栏可能折行）。只跑 `yarn build` 通过不能证明分页可见。

## 评审清单

- diff 里出现新的筛选条件、`df-search-bar` 改多行，或任何 `calc(100% - Npx)`：同时核对该页列表容器的高度来源。
- 排查建议（本技能给出，尚未执行过）：全仓搜索 `calc(100% -` 可找出尚未暴露的同类页面，筛选区一加条件就会复发。

## 证据与边界

来源：工单 `DFHIS-33340` 的 `PRD_AND_CODE_ANALYSIS.md`（合同状态 `code_pushed_pending_release_validation`，已推 `hotfix-DFHIS-33340`，基于 `origin/RC_2.16.1_250514`）自述。沉淀时未读 diff、未跑单测与构建、未打开页面；199/目标环境发版后的复验结果未回传。`origin/release_2.15.3_250515` 同样存在该写法是工单的推断，是否 cherry-pick 未定。

## 关联技能

- `dfhis-frontend-unit-test-guide`（模板静态断言的测试基线）
- `dfhis-devextreme-keepalive-mosaic`（DevExtreme 表格在容器切换下的渲染问题）
