---
name: df-medical-insurance-ledger-batch
description: df-medical-insurance 迁移台账存量批次收口的操作流程与 overrides 写入坑。当需要把旧系统 df-web-yibaogl 的 discovered 动作/API 批量归类进 curated/overrides.json 收口存量、跑 inventory 门禁与 pnpm verify 全量门禁，或写台账遇到 Schema 校验失败（retired 缺证据字段、ID must match pattern）需要排障时使用。
---

# df-medical-insurance 迁移台账批次收口

场景：医保系统全量重写主线（`~/workspace/dongfang/df-medical-insurance`，旧仓 `df-web-yibaogl` 仅作验收基线）持续收口 discovered 存量。一个批次 = 一个旧页面/动作簇的归类写入。实测来源：2026-09-03 存量推进会话单日 6 批次 161 项收口（A35-52.2/A35-54/A29-1c/1d/A30-20b/A35-55）。

## 1. 台账三层结构

```
docs/migration-ledger/
  generated/     # 脚本从旧仓扫描生成：actions.json / apis.json（记录的权威 ID 来源）
  curated/       # overrides.json（人工归类层，本技能的写入对象）+ overrides.schema.json
  effective/     # migration-status.json（generate 后的合成结果，只读）
```

记录 ID 格式：`<recordType>:<20位hex>`，如 `action:255b40da998212fcd5ce`、`api-call:963b1c7a5c74facc493b`、`api-operation:8f207f48d9e331040b82`。

## 2. 批次标准流程

1. **选簇**：查 effective 台账剩余 discovered 的分布（按 legacyComponent 聚类），选证据充分的页面动作簇。
2. **取证**：读旧仓页面源码逐动作核实语义（toolbar 方法 → 调的端点 → 是否空壳 stub），读对应新侧设计文档（docs/slices/）拿目标合同端点作 targetApi/targetProvider。
3. **取完整 ID**：从 `generated/actions.json` / `apis.json` 用 python 过滤 `legacyComponent`/`normalizedEndpoint` 拿**完整 ID**，直接复制进脚本。
4. **写 overrides.json**：python 追加 records，插入前用 `existing = {r['id'] for r in cur['records']}` 去重断言。
5. **门禁三连**：`pnpm inventory:generate && pnpm inventory:check && pnpm inventory:test`（expected: pass 136 / fail 0，台账分布 Counter 核对增减数）。
6. **文档同步 + 全量门禁**：更新 `docs/migration-ledger/README.md` 首段统计（逐段累加的叙述格式）与 `docs/delivery-gates.md` 批次条目；`pnpm verify` 丢后台（约 25 分钟，后端 1000+ Testcontainers 测试），趁运行期继续下一簇取证。

## 3. 实测坑（都返工过，写前先看）

### 坑 A：lifecycle 阶梯式必填字段（schema allOf/if-then 强制）

`overrides.schema.json` 按 lifecycle 逐级要求，缺了 `inventory:generate` 直接报 `人工覆盖层 Schema 校验失败`：

| lifecycle | 追加必填 |
|---|---|
| `classified` 起 | `domain`、`decision`（preserve/merge/retire） |
| `business_confirmed` 起 | `businessEvidence`、`oracleIds` |
| `technically_verified` 起 | `technicalEvidence` |
| `cutover_ready` / `retired` | `rollbackPlan`、`cutoverRunbook` |

**`retired` 是全阶梯叠加**：需 domain + decision + businessEvidence + oracleIds + technicalEvidence + rollbackPlan + cutoverRunbook 全套。2026-09-03 A29-1c 首写 10 条 retired 缺证据集被拒，参照既有 retired 记录格式补齐后通过。**写 retired 前先 dump 一条已有 retired 记录当模板**；空壳按钮（`weiKaiFa` 暂未开发 notify stub）的 businessEvidence 用 source=production-observation + 旧行号 + confirmedBy/confirmedAt。

### 坑 B：ID 必须 20 位 hex，禁止手抄截断 ID

schema pattern `^[a-z-]+:[0-9a-f]{20}$`。A29-1d 首写用了 12 位截断 ID（`action:255b40da9982`），报 `must match pattern`；回滚方式：按 `len(r['id'].split(':')[-1]) != 20` 过滤删除本批坏记录再重插完整 ID。

**部分插入失败的重试**：脚本可能在断言前已插入部分记录（实测 2 条 API 已入库、22 条 action 被拒）。重试时保留去重断言（`assert not (rid in existing)`），让它拦截已入库的，只补缺失部分——不要盲目整批重插。

### 坑 C：内联 python 写长 JSON 时 dict 字面量别混关键字参数风格

`{"targetProvider": X, oracleIds=ORACLE}` 这类混写是 SyntaxError，且脚本失败前可能已写入半批数据——失败后必须先核对台账实际变更数再重跑。

## 4. 切片选择口径（"后端不动"约束下）

- 优先：纯台账治理（旧页面动作 + 已有设计文档承接的簇）；后端契约已存在且前端已实现 → 直接 `technically_verified`。
- 放弃：需要动后端才能收口的（如 catalog-download 11 条路由需服务端 profile 补类型闭集）；**被写契约卡住的切片**（实例：input-code-preview 后端契约+前端 client 都在，但疾病草稿契约不含输入码字段，消费故事立不住 → 弃选）。
- 空壳动作（`weiKaiFa` stub、已退役自动匹配）→ `retired`，证据 = 旧代码行号 + 无请求体。
- 语义魔数显式化是归类惯例：如 `tiJiaoBz` 0/1/2/3 拆成 submit/cancelSubmission/audit 三个幂等 operation。

## 5. 关联

- 续接被打断的主线会话（含巨型 codex rollout 提取）→ `codex-session-resume`
- 本主线"自主推进不抛选择题"的用户偏好 → `~/.agents/memory/MEMORY.md`
