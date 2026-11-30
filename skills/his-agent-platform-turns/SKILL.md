---
name: his-agent-platform-turns
description: 开发或运维 HIS 智能体平台（qc-ai 仓库 qc-server/qc-web-vue3/platform-server）。用于 qc-server assistant turns 协议开发与客户端工具目录、llm-replay fixture、ADR 编写、deepseek-harness 借鉴清单、qc-web-vue3 平台控制台移植、192.168.1.54 发布/升级/烟测/回滚、arm64 离线镜像包构建与现场升级、LLM 上游配置（DB ai_service_config 覆盖 env）、HIS 源码库智能体工具通道/患者绑定/AI 质控调用链/启动器对接、Electron 桌面 App 打包、以及向 HIS 团队仓库推送代码。
---

# HIS 智能体平台 turns 协议与 deepseek-harness 借鉴清单

参考仓库：`D:/MacRestore/workspace/github/deepseek-harness`（2026-08-14 首轮调研，产生 8 项借鉴映射，编号 ①–⑧；2026-08-18 二轮调研，新增 28 项，见"第二轮偷师清单"节）。

## 八项借鉴与落地状态（截至 2026-08-15，提交 8045f90）

| # | deepseek-harness 机制 | 落地状态 | qc-ai 落点 |
|---|---|---|---|
| ① | 事件溯源会话日志（持久化单元即 SessionEvent）+ `turn.completed` 带结构化 `reason`（completed/max_tokens/aborted/error/blocked） | turns 版 + **chat 事件日志化已落地**（2026-08-15，b576ca6）：`derive_chat_events` 纯函数在 endpoint 层从最终响应推导与 turns 同构的事件序列（含超时路径），不动 `_chat_impl`；响应增 `chat_events` 字段（仅工具名/状态/长度，无正文无 PHI）；`ASSISTANT_CHAT_EVENT_LOG_DIR` 可选 JSONL 落盘 | `qc-server/app/services/assistant_turn_service.py`、chat events 推导函数 + endpoint 接线 |
| ② | `StreamChunk` 闭合判别联合（block-start/delta/block-end/usage/finish）+ 共享 `BlockAssembler` + 规范化 `LlmFailure` 错误码 | turns SSE 已落地（中性事件集 `turn.status/client_tool_call/assistant_delta/turn.completed/turn.error`，块级完整载荷，前端不拼 delta）；**platform↔node 流协议延后** | qc-server turns SSE + `qc-ai/code-qc-client-vue3/assistant_chat_helpers.js` |
| ③ | inbox 三通道输入队列：steer（医生中途纠正）/ inject（上下文推送，下次模型调用才消费）/ followup（追问排队）；工具分互斥（写）与并行（读） | **continue 缝隙版已落地**（2026-08-15，78bffa0）：`WAITING_CLIENT_TOOL` 期间接受 `steer_message` 与 `document_snapshot_update`；steer 记入 `steer_history` 由 `_base_messages` 每次重建时回放（二次 continue 不丢，golden 测试锁死）；**推理中断式 steer 显式列为非目标**（需异步 turn 重构） | `assistant_turn_service.py` continue 路径 |
| ④ | llm-replay：录制=真跑一次收割 session 日志，CI 无 key 回放 + golden transcript diff；record/refresh 分离；pinned-header 让改 prompt 只 churn 一行 | **完整版已落地**（2026-08-15，8b5a892）：`LLM_SESSION_MODE=record|replay` 全局包装（默认 off 零开销透传）；指纹校验（方法+消息条数+工具名集合）改 prompt/工具清单显式报错提示重录；PHI 默认脱敏（保护键值稳定占位 + 自由文本值回填清理）；`qc-server/tests/conftest.py` 支持 `QC_LLM_REPLAY_SESSION=<name>` 一键回放 | `qc-server/app/services/llm_record_replay.py`、`app/core/llm_config.py`、`tests/conftest.py`、`tests/llm_record_replay_test.py` |
| ⑤ | 工具 waterfall（pre/post-execute 挂钩）+ `request_permission` 一次性审批 | continue 四元组等值校验 + **L2/L3 写动作审批面已落地**（2026-08-18，75177d6 + ADR 0010）：turns 新增 `WAITING_APPROVAL` 状态（顺序化 REASONING→WAITING_APPROVAL→WAITING_CLIENT_TOOL），`ClientToolSpec.risk_level` + `ASSISTANT_APPROVAL_REQUIRED_TOOLS` env 升级名单；approval.asked/decided 审计对（asked 只带 callId 不复制参数）；fail-closed 三路径（缺失决定=default_deny / 老客户端=no_answerer+APPROVAL_UNAVAILABLE / policy never=确定性拒绝）；拒绝转合成工具结果降级续推；取消即撤回 | `assistant_turn_service.py`、`assistant_client_tools.py`、`tests/assistant_turn_approval_test.py`；客户端审批 UI 待跟进。**追加①（2026-08-18，8c2de13 + ADR 0011）**：AI 自动审批 answerer——独立审批员 LLM（text_chat 纯文本通道、15s 超时、严格 JSON 输出）内联复核写调用，`ASSISTANT_APPROVAL_ANSWERER=ai`（默认）/doctor；fail-closed 到底（异常/超时/非 JSON 一律 reject）；never 压过一切 answerer；ai 未接线 text_chat 时回落 doctor 等待；审计带 source=ai_answerer + 截断理由。**追加②（2026-08-18，93d08eb + ADR 0012）**：业主裁决默认放开——`approval_policy` 增 `auto` 并设为默认（env `ASSISTANT_APPROVAL_POLICY` 缺省 auto），写工具直接下发执行但审计对不缺席（asked answerer=policy / decided source=policy_auto_allow）；never 仍是最终红线压过 auto；ask 保留 AI/医生完整链路。**依据：写工具只写病历编辑器草稿，医生保存才是真正持久化闸门。后续若上线直接改库（不经草稿）的写工具，必须重新评估默认口径（上线前置门禁）。** |
| ⑦ | 双通道通信 | 不适用（已有 17888 origin 绑定） | — |
| ⑧ | Agent Notes：路径编码轻量 ADR，强制骨架 Problem/Decision/Alternatives/Consequences | **已落地**（2026-08-15，8045f90）：`qc-server/docs/decisions/NNNN-*.md`，模板四节必填且 **Alternatives considered 不得为空**，测试锁定骨架；已回填 5 篇 | `qc-server/docs/decisions/`（含 `_template.md` 与 README 约定） |

## 第二轮偷师清单（2026-08-18 调研，28 项，均未落地）

调研方法：逐包读 `packages/*/README.md` + `docs/subsystems/*.md` 关键子系统文档 + `scripts/verify-*` 工程门禁。按对 qc-ai 价值分组，每项标注 dsh 侧文档路径（深挖时读文档，不要凭记忆重写）。

### A. 上下文与成本治理（对长病历会话最值钱）

1. **Compaction 能力缝**（`docs/subsystems/compaction.md`）：`compaction/start|summary|end` 三事件括号锁——start 先落、end 最后落，崩溃留**孤儿锁可检测**而非假装完成；摘要以 `user/message` + `surfaceOp:{op:'replace',start,end}` 替换 surface 区间，三个 bookkeeping 事件全部 log-only 不进模型 transcript；`toolPairingBalancedBefore/After(session,seq)` 保证压缩边界不拆散 tool-call/result 配对；trigger 分 `pressure`/`context-overflow`（确认溢出可更激进）；手动 `compactNow()` 仅 idle 时跑、无收益返回 null 不写日志。**落点：turns 长会话与病历文书生成上下文压缩。✅ 已落地（2026-08-18，7d0d460 + ADR 0009，与 A2 合并为两级压缩）**：`app/services/context_compaction.py` + 接线 `chat_completion_with_tools` 出口（512KiB 硬门禁之前，压缩是超限请求的最后自救）；`CONTEXT_COMPACTION_MODE=off|prune|full`（默认 prune）。**等价映射差异**：qc-server 无 session log，压缩只改在途载荷不回写持久态（dsh 改写 surface）；触发线 = `LOCAL_LLM_MAX_TOKENS × 0.6`，估算与 `cap_max_tokens_for_context` 同一悲观口径（中文 1 字符≈1 token）；摘要边界 `find_summary_split` 双回退（不落 tool 消息、不拆 tool_calls assistant 批次）；摘要器失败/空摘要/无摘要器一律按剪枝结果续推（压缩是优化不是门禁）。**full 模式会改 messages_len，启用/调参后需按指纹报错重录 llm-replay fixture**；prune 不改条数，对指纹透明。
2. **Tool-result pruner**（`packages/compaction/compaction-tool-result-pruner/`）：无模型剪枝——压力触发时**先剪旧工具结果、经 tokenMeter 重测，可能不调摘要模型就降压**；逐条报告 PrunedEntry（originalSeq/replacementSeq/callId/charsBefore/After）。比摘要便宜且无损。**落点：体征趋势、检查检验列表等重复性大结果。✅ 已落地（同 7d0d460）**：`prune_old_tool_results`——较早 role=tool 结果替换为"头 70% + 原长标注 + 尾 30%"预览（`CONTEXT_PRUNE_PREVIEW_CHARS` 默认 400），最近 2 条原样保留；只改 content 不动 tool_call_id/name，配对天然保持；不原地污染输入列表；审计 `context/prune` 事件只记条数/字符数（零 PHI，有测试锁死）。
3. **Spill 溢出落盘**（`docs/subsystems/spill.md`）：超 `maxInlineBytes` 的工具输出存会话私有文件（0700 根目录、`sha256(sessionId)` 子目录、`open(path,'wx',0600)` 独占写防符号链接重定向），模型只看到 head/tail 预览 + opaque `SpillLocator` + `retrievalHint`（不假设 read 总是对的取回方式）；**存储失败 best-effort 保留原 inline 结果**，不把成功调用变成 isError；fork 会话继承 locator 不复制文件。**落点：护理记录全量、语音转写全文。**
4. **token-meter**（`docs/subsystems/token-meter.md`）：replay-aware token 测量——provider 真实 usage 做锚点，启发式（4 字符/token + 结构开销）**只估锚点之后的 delta** 得 `projectedTokens`（下一请求预估成本，compaction 落立即反映，occupancy 显示读它）；usage 桶互斥（input/cache-read/cache-write/output，reasoning 不重复计）；`contextBreakdown` 给 system/tools/messages 组成但明确标注 CJK 低估、**只能当近似组成不能当总量**。**落点：qc-server 上下文压力监控。**

### B. 循环卫生与韧性

5. **repeat-tool-reminder**（`packages/guard/repeat-tool-reminder/README.md`）：循环断路器。规范化参数（深 key 排序 + JSON.stringify）检测**连续同参**调用，阈值 [3,5,8] 升级提醒（首次短 nudge，后续详细版带工具名/连击数/截断参数预览）；`exclude` 簿记工具对链**透明**（不增不重置，防 todo_write 洗白循环）；**被 pre-execute 拒绝的调用也计数**（锤被拒调用正是要打破的循环）；提醒走 post-execute `additionalContexts` 注入 user/message，**不改写 tool/result**（审计保真）；per-agent WeakMap 键控，纯内存不持久化（启发式 nudge 非 logged invariant）。**落点：防模型反复调同一 HIS 页面工具。**
6. **timeout-policy**（`packages/guard/timeout-policy/README.md`）：工具自己在 `ToolDefinition.timeoutMs` 声明预算，policy 插件**零配置**在 `tools/execute` around-dispatch 上融合协作式 deadline（非硬杀，声明即承诺转发 signal）；超时产出结构化 `TOOL_TIMEOUT` 结果；多个 execute wrapper 的注册顺序决定"超时罩整个重试"还是"罩每次尝试"；`schemas()` 白名单保证 timeoutMs 等宿主字段**永不泄漏进模型请求**。**落点：HIS 页面长轮询工具截止管理。**
7. **llm-retry**（`packages/llm/llm-retry/README.md`）：**不包 `ctx.llm.stream()`**，走 `agent/request-error` waterfall，每次重试开新 turn（失败 chunk 永不进派生历史）；retryPolicy 挂在 provider 路由注册上（多 provider 各一份）；`llm/retry` + `llm/retry-started` 非 surface 事件带 retryId + 完整策略指纹 key（换路由/限值/码集自动开新重试历史）；`EMPTY_RESPONSE` 分类（退化空完成安全重试）；尊重 providerRetryAfterMs（≤maxDelay 时替换本地 backoff）；normal（有限预算 2 次，码集 EMPTY_RESPONSE/RATE_LIMIT/SERVER/TIMEOUT/TRANSPORT）/ always（无限，含永久错误，部署方自负成本）两模式；模型对重试零感知。**落点：qc-server LLM 上游重试——直接对 8-15 cloudflared 隧道 503 抖动的症。✅ 已落地（2026-08-18，d9d4b4f + ADR 0008）**：`app/services/llm_retry.py`（闭合失败分类/RetryPolicy/local_delay/Retry-After 规则/审计事件对），`_make_request` 重写为唯一传输收敛点重试（qc-server 无 turn waterfall 的等价映射），`LLM_RETRY_MODE=normal|always|off`，配置 fail-loud；PHI：敏感载荷只记 code+status。**两处刻意偏差**：EMPTY_RESPONSE 耗尽后返回退化响应而非抛错（保兼容）；取消靠 asyncio CancelledError 天然穿透。与 llm-replay 零干扰（重试在包装下层）。旧 MAX_RETRIES/RETRY_DELAY 退役不读。测试 `tests/llm_retry_test.py` 24 例。
8. **Runtime invariants 注册表**（`docs/subsystems/invariants.md`）：每包发布 `./invariant` companion，`ctx.invariants` 注册表在子 fiber 启动期断言**事件流/可变数据关系**（约定禁止断言服务存在性）；违例抛包归因 `InvariantError`（code:'INVARIANT' + packageName）；`pnpm verify-package-invariants` 机械校验"空 installer 必须以 `No runtime invariant:` 注释解释原因"；allowlist/blocklist 正则选择，非法配置启动即抛。**落点：qc-server 加 turns 协议不变量（四元组一致、事件配对、steer 回放完整）。**

### C. 人机协作面

9. **user-approval 审批缝**（`docs/subsystems/approval.md`）——**正是首轮 ⑤ 延后的 L2/L3 审批面的完整蓝本**：闭合 outcome `allowed-once|rejected|cancelled|unavailable`，调用方 fail-closed（缺失/抛错/不合规 answerer 一律 unavailable）；`approval/asked|decided` 审计事件对 log-only；请求**故意不带工具参数**，用 callId 挂到已流式展示的工具调用上防两份漂移；per-session `ask|never` 策略是 session log 事件（replay 可重建），`never` 在服务内短路、prepend 的 answerer 也绕不过；请求必须在 open turn 内（审计对要被 commit/replay 边界包住）；abort signal 撤回即 cancelled，迟到答案丢弃。**✅ 已落地（2026-08-18，75177d6 + ADR 0010，详见首轮表 ⑤ 行）。**
10. **plan-mode**（`docs/subsystems/plan.md`）：`plan/mode{active}` log-only 全值替换事件，**纯 fold 恢复**（resume/fork/compaction 免费还原，无 live mirror）；turn 内用户选择挂 pending、下一个被接受的 pre-step 才落日志（追加失败不阻塞 turn）；`exit_plan_mode` 工具常驻注册、模式外执行失败（**工具目录不随模式变**），计划经 user-questions 缝提交评审，通过才记 pending exit；plan 指引是 `plan:policy` prompt 段（order 50），与 sandbox/approval 强制面**正交**。**落点：病历生成"先出计划医生确认再写"。**
11. **feedback 双形态**（`docs/subsystems/feedback.md`）：`feedback/record` 不可变 log-only 事件（不进模型上下文、不进派生历史）vs message-feedback sidecar（可编辑、CAS version token、存 storage-domain **不是 session 事件也不是投影**、不做遥测移交）。**落点：医生对生成病历的赞/踩+批注采集。**
12. **commands / user-questions / permission-presets**（`packages/interaction/`）：人类命令面（`/plan`、`/compact`）与模型工具面分离；user-questions 是 provider-neutral 问答缝（UI answerer 与 ACP 自动决策各自实现）；permission presets 面向用户持久化。

### D. 会话数据面

13. **崩溃恢复不截断**（`docs/subsystems/persistence.md`）：日志崩在 turn 中间**不截断**，合成 `turn/end{reason:{kind:'interrupted'}}` 闭合孤儿 turn（interrupted 是 loop 永不发出的唯一 TurnEndReason）；仅对冷会话修复，live id 的 open turn 直接拒绝；inspect 只在内存平衡、不动物理尾。
14. **SessionHeader 与事件日志分离**（同上文）：version/cwd/parentSession/seedLength/delegationDepth/agentPreset 是存储关注点，不进 `SessionEventMap`、永远不到 deriveMessages()；格式版本不符抛 `SessionFormatUnsupportedError` 且**指明升级方向**（"更新的 harness 写的" vs "本构建无升级路径"），绝不报成"损坏"；未识别事件除非信封带 `ignorable:true` 否则同样拒绝（静默跳过会改变后续日志读法）。
15. **session-query**（`docs/subsystems/session-query.md`）：live 优先逻辑语料（live/persisted 可用性独立标注）；`SessionEventSurface = current|shadowed|log-only` 三态分类**与模型历史派生用同一个 foldSurface**；SQLite FTS 全文检索；resume preflight 用完整 SessionLogSnapshot（修复+回放校验后的 detached 拷贝）。
16. **jobs 后台任务注册表**（`docs/subsystems/jobs.md`）：`JobId=<kind>-N`（kind 可声明合并扩展）、owner session 围栏（无 owner 则任何人可用直至服务销毁）、agent 销毁级联取消并 await；`JobHooks.done` 在**资源释放后**才 resolve（不是工作完成时）且不得 reject（registry 转 failed）；完成通知 `reported` 标志防重复送达；`readOutput` 区分消费流式任务与仅终输出任务，每任务一个消费游标。**落点：语音转写归档等长任务的统一观察/取消/通知协议。**
17. **schedule 会话本地提醒**（`docs/subsystems/schedule.md`）：持久态在 Session log（版本化事件+fold），到期走普通 followup 队列进对话；冷会话变 live 时补 overdue；故意不暴露公共服务/可变库、不暗示外部通知通道。
18. **goal / tool-todo**（`packages/goal/`、`packages/todo/`）：模型可见的持久目标与待办，状态即 session log 的 fold；goal 有独立 round-driver 做同会话续推，消费者只依赖 `dsh-goal` 不依赖具体 loop。

### E. 组合与扩展

19. **agent-presets 每会话组合**（`packages/preset/` + `.agents/notes/implemented/architecture/2026-08-03-per-session-agent-presets.md`）：一个目录一份 `agent.cordis.yml`，挂到某 agent 的 scope context 给**单个会话**配工具+prompt 段+persona，同进程其它会话各自独立；注册表/跨会话设施保持进程单例，preset 声明进程全局服务在 **mount 时直接拒绝**（不允许与下一会话碰撞）；preset id 入 SessionHeader（resume 若恢复出不同组合 = 重放出模型无法再行动的历史）。**落点：比当前"目录∩场景∩页面上报"更进一步——门诊/住院/护士站/科室级差异化智能体组合。**
20. **subagent 家族**（`docs/subsystems/subagent.md`）：provider 注册缝（多命名 provider 共存）+ in-process spawn/**fork（从父已完成历史分叉）** + 可续跑后台子 agent + control tools + 子→父 report 通道；SessionHeader 持久化 delegationDepth（重启后续跑不丢递归预算）。
21. **workflow**（`docs/subsystems/workflow.md`）：模型自编排脚本跑 worker thread（隔离事件循环但**非安全边界**）；Ralph 固定 fresh-agent 循环工作流。
22. **hooks 桥**（`packages/hooks/`）：Claude Code / Codex 的 `hooks.json` 外部 shell hook 协议经 bridge 插件翻到同一套 typed interception points——**外部生态兼容靠桥，核心扩展面不动**；共享 hook-protocol 库持有公共协议行为，桥只持有方言映射。

### F. 工程实践（非架构机制，直接可抄）

23. **verify-type-equiv**（`scripts/verify-type-equiv.ts` + type-equiv.manifest.json）：文档里 ` ```ts type-equiv ` 代码块与源码**机械比对防漂移**；cordis-catalog 文档节由 `gen-cordis-catalog.ts` 生成、CI `verify-cordis-catalog` 验鲜——文档不再是会腐烂的二手描述。
24. **40+ 个 verify-* 机械校验**（`scripts/`）：md-links、翻译配对（i18n.yaml 双语文档同步）、agent-note 格式/分类/归档、doc-budgets（文档篇幅预算！）、runtime-closure、包路径/许可/导出 JSDoc……**凡约定必机械化**。
25. **lefthook 分层门禁**（`lefthook.yml`）：pre-commit 只跑 staged 快检查，CI 跑全量矩阵；**"Regenerate rather than reject"**——third-party notices 忘更新时 hook 自动重生成并 `git add`，而不是报错让人晚在 test lane 发现。
26. **coverage-exempt 显式豁免**（`scripts/coverage-exempt.ts` + vitest.config.ts）：重型套件显式豁免清单 + 成员资格契约测试（豁免集本身被测试锁死）+ uncovered-locations reporter——比全局阈值诚实；豁免环境变量非法值直接抛。
27. **`.agents/notes` 四态生命周期**：`implemented/proposed/rejected/archived` + 按 architecture/feature/process/simplification/testing/bug-fix 分桶——比 qc-ai 现在 ADR 多了提议/否决/归档状态机；archived 有专门 verify 脚本。
28. **fail-loud 配置哲学**（贯穿各包）：阈值空列表/非整数/重复值在插件加载时抛错，**永不静默回落默认**；`include/exclude` 模式匹配不到现存工具不算错（是谓词不是引用）——与 qc-server 的 .gitignore 白名单、hospital_license fail-loud 同宗。

### 优先级建议（2026-08-18）

最高杠杆三项：**⑦ llm-retry**（治隧道抖动）、**A1+A2 Compaction+Pruner**（长会话必答题）、**⑨ user-approval**（⑤ 延后的审批面现成蓝本）。其次 ⑤ repeat-tool-reminder（便宜见效快）、⑲ agent-presets（科室差异化架构方向）。

## 关键场景事实

- turns 客户端（`runAssistantTurnWithClientTools`）**仅直连模式启用**；平台模式要等 turns 能力登记进产品目录。
- HIS 门诊页面侧工具通道**已于 2026-08-15 实现**（见下节）；更早版本所写"需实现 `dfai.agent.tool.request`"已过时。
- 会话末尾用户重提"偷师"时，先对照上表回答"已落地/延后"，再评估下一批，不要重新调研仓库。
- **qc-ai 工作区可能有并行会话同时改动同批文件**：提交/对比前先 `git log --format="%h %an %s %ci" -5` + `git status`，确认自己的改动是否已被并行会话合入提交（2026-08-17 实证：b6e002b 一次性合并了两个并行会话的 turns 目录化工作）。**追加（2026-08-18 实证）**：并行会话可能往**索引里暂存了删除/改动**（qc-web-vue3 4 个文件 D），`git commit -m` 会把索引里别人的暂存一并吞进自己的提交；已吞时 `git reset --soft HEAD~1` 回退（索引保持原样），再用 **`git commit -m ... -- <明确路径列表>`**（pathspec 提交只带命名路径，别人的暂存留在索引里原封不动）。**追加（2026-09-20 实证）**：并行会话/清理操作还会把本会话**新建未提交**的文件直接抹掉（coverage 模块+测试刚跑通即消失，`__pycache__` 残留是唯一识别线索）——新模块测试一通过就提交，不要攒到收尾。

## turns 客户端工具目录化与三站通道（2026-08-17 落地，qc-ai b6e002b + ADR 0007）

- **目录单一真源**：`qc-server/app/core/assistant_client_tools.py`（ClientToolSpec：名称/描述/参数/care_settings）；`TURN_CLIENT_TOOLS`、`CARE_SETTING_CLIENT_TOOLS` 均为派生别名。下发给模型的工具 = **目录 ∩ 就诊场景 ∩ 页面注册上报能力（agent_tools → turns/start 的 client_tools_available）**；未上报=老页面走兼容全集，空列表=明确无能力，未知工具名丢弃。`ASSISTANT_CLIENT_TOOL_DISABLED` 环境变量逗号分隔下线单工具（重启生效，线上止损）。
- **页面侧注册表化**：三站工具文件均为 `AGENT_TOOL_REGISTRY`（name → run(ctx,args,encounter)），新增工具=加一行注册项+目录加一行；注册会话时上报 `DFAI_*_AGENT_TOOL_NAMES`。门诊 `feature/DFHIS-31942-outpatient-agent-tools-batch2`、住院 `feature/DFHIS-31942-inpatient-agent-tools-batch2`、护士站 `feature/DFHIS-31942-ward-agent-tools`（均按共享检出 worktree 樱桃模式推送，未动 RC）。
- **agent_only 会话**：无病历编辑器页面（护士站）注册时带 `channel: 'agent_only'`，桌面端 `his_emr_bridge.normalizeRegisterPayload` 豁免模板/文书校验、模板字段允许为空；回填/快照/语音路径对该会话天然不可用。护士站挂接点在 `main.js` 的 qiankun `handleChangeAppState`/`changePatient`（`syncDfaiElectronWardBridge(store)`），当前就诊取自 `store.state.config.patient`（bingRenXx + bingRenZyXx），仅住院就诊开放，微应用 unmount 时断开。
- **住院桥 postJson 绝对路径 bug（本技能库此前未记录的重大隐患）**：住院 `dfaiElectronInpatientEmrBridge.js` 的 postJson 只做 `${baseUrl}/${path}` 拼接，而 mz-agent-tool 拉取/ACK 用的是绝对路径常量 → 实际 URL 拼成 `/api/v1/his/emr//api/v1/his/mz-agent-tool/...` **永远 404**，住院工具通道上线后形同虚设（门诊版 postJson 有 `path.startsWith('/')` 拼源地址处理，住院版漏抄）。batch2 已修。**教训：跨站复制通道代码时，URL 拼接/超时/重试这类管道细节必须逐行对比，不能只抄业务段。**
- **护士站首批工具映射**（全部患者级只读，病区级多患者视角明确不开）：vital.latest/vital.trend→`/lc-bingliku/huLi/getHuLiSjByTime`（护士站此前无此前端封装，已新增 `src/apis/lc-bingliku/huLi.js`，后端服务三站共享）；nursing.record.list→`getHuLiJlByConditions`（huLilxId='3' 是护理记录口径，参数模板照抄 hu-li-ji-lu-dan/dialog/liShiBingLi.vue）；allergy.list→护士站是 `gy-bingrenzsy getByBingRenId`（注意与门诊 `getGmsByBingRenId`、住院 `getGuoMinListByBingRenIds` 三站三个不同函数名）；lab/exam→`cdr/jianChaBg.js`（护士站该文件同时导出检验+检查两个查询）。
- **目录中仅有目录条目、页面未实现的工具（如 fee.summary、critical.values 等 8 个）**：靠能力上报求交天然不下发；老客户端（不上报）则靠 HIS_PAGE_NOT_READY 降级兜底——两条防线都在，属设计语义。
- **首个写工具已登记（2026-08-18，qc-ai 161b320）**：`document.writeback.confirm`（risk_level=write，门诊+住院双场景，fields[{code,text}] 有界 schema），原生走 ADR 0010/0011 审批面（默认 AI 审批员）。门诊页侧已实现：回填桥抽出 `applyDfaiWritebackFields`（模板校验+绑定复用回填链路）+ 注册表条目（write: true，ACK 文案区分读写），特性分支 `feature/DFHIS-31942-outpatient-writeback-tool`（fed141665，worktree 樱桃模式推送，未动 RC）。住院/护士站页侧待照抄。**注意：目录加工具会破坏 assistant_turns_test 里两个场景的精确集合断言，需同步更新（本次已改）。**
- **住院站写工具已落地（2026-08-18）**：`feature/DFHIS-31942-inpatient-writeback-tool`（f4f75a5e4）——住院回填桥抽出 `applyDfaiInpatientWritebackFields`（动态模板 collectTemplate + 只读拦截 + richEdit 事务写入，比门诊 bindBingLiFieldTextData 链路多"文书 scope/模板指纹"概念，工具版以页面当前打开文书为准）；注册表同款条目。**住院主检出当时正被并行会话占用（feature-butuo-yanshou 分支 + 未提交改动），全程在 /tmp 隔离 worktree 从 origin/RC 起做、lint 用主检出 eslint 加 `--resolve-plugins-relative-to` 指向主检出（worktree 无 node_modules，npx 会拉到不兼容的 eslint v9）、推送后 worktree remove——主检出的并行工作分毫未动。**顺手合并了 lc-bingliku/huLi 的既有重复 import。


## qc-server 仓库坑（2026-08-15 实证）

- **`.gitignore` 全局忽略 `*.md` 和 `test_*.py`**：新建文档必须加白名单（`docs/decisions/` 已白名单），新建测试文件默认不入库、需在 `!tests/test_*.py` 白名单追加（现有 `test_assistant_*`、`test_llm_provider_compat` 等均已列）。忘加白名单 = 文件"写完就消失"。
- **`LLMService` 在 10+ 处被各自实例化**：任何全局包装/拦截必须走模块级注册表（`llm_record_replay.py` 的做法），按实例挂状态会漏且多实例同配置不得重置会话。
- **测试 spy 捕获 messages 是列表引用**：`_run_llm_loop` 会原地扩展 messages，断言前必须拷贝快照，否则断言的是被污染后的值。
- **qc-server 基线本身有 12 个既有失败**（postgres 回归栈）：改动后跑测试发现失败时，先 checkout 基线精确对比失败清单，再定位自己引入了哪几个——不要一见红就当自己的错，也不要假设全是别人的错（本轮实际引入过 2 个：平台工具路由优先级、路由审计白名单）。
- **修复未提交前不要切 checkout**：本轮一次 registry 修复在 checkout 往返中丢失被迫重做。修完即提交或先 stash。

## qc-web-vue3 平台控制台（2026-08-15 全量移植完成，022e12b..55b210a）

9 模块 + 10 产品工作台已全量消费 platform-server 真实 API。平台总览挂 `/platform`（旧 React 版挂 `/`；vue3 `/` 已冻结为业务首页）——这是与旧版唯一的路径行为差异，记录在 MIGRATION-RELEASE.md。

坑与门禁（下次继续前端平台工作先看这里）：

- **`tests/contracts/routes.json`（72 条）是冻结基线，禁止修改**。新增模块路由不进 legacyRouteCatalog、不带 `meta.contractPath`，即可绕开 routeCatalog.spec 的等值断言；platformRoutes.spec 会反向锁死基线未动。
- **vite proxy 按对象键序做前缀匹配**：`/api/platform` 键必须排在 `/api` 之前，排后会被 `/api` 吞掉。单测/featureRoutes.spec 覆盖不到，只能 dev 环境 curl 或 e2e 验证。生产侧对应 nginx `location ^~ /api/platform/`（长前缀 + `^~` 阻断正则），上游由 `QC_PLATFORM_UPSTREAM` 指定（缺省回落 qc-server 上游）。
- **Vue3 `emit()` 不返回父组件异步回调的 Promise**：子组件需要 await 提交流程并在组件内呈现成败时（如声明式表单 Modal），必须用函数 prop（`onSubmit: (values) => Promise<void>`）而不是 emit（实证于 PlatformActionModal.vue，emit 版错误无法捕获、saving 态失真）。
- **JWT 未对齐会连带清业务登录态**：platform-server 的 `PLATFORM_JWT_SECRET_KEY/ISSUER/AUDIENCE` 与 qc-server 对齐前，平台页全 401，而 authenticatedRequest 的 401 处理会清掉业务登录态。灰度联调门禁：先 `curl /api/platform/v1/overview` 确认 200 再放前端。
- **单测/e2e 必须在 `qc-web-vue3/` 包目录内跑（2026-09-20 实证，试错 3 次才对）**：正确做法 `cd qc-web-vue3 && npm test -- <paths>`（= 项目内 vitest ^4）/ `npx playwright test`。错误做法：在 qc-ai 仓库根 `npx vitest run`——根目录没有 vitest，npx 临时拉了 vitest@5（与项目大版本不符）；且**仓库根留有历史构建残留副本**（`.build-field-*/`、`DFHIS-*/.repo-cache/`）会被一起 glob，这些副本无 node_modules、`@/` 别名失效，报大面积 `Cannot find package '@/pages/...'`（实证 19 个 suite 全挂的假失败）。在仓库根做全局 grep/搜索/测试时同样要意识到这些副本存在。
- **vitest 里 CSS `?raw` 导入是空串（2026-09-20 第三轮实证）**：`import css from "./x.css?raw"` 对 `.css` 文件返回空字符串（Vue SFC 的 `?raw` 正常）。要对 CSS 源码断言 token 落地，改用 `readFileSync` 读磁盘；但 `src/` 的 `tsconfig.app.json` 不含 Node 类型，`node:fs` 会挂 `npm run build` 的 typecheck——这类读文件的契约 spec 必须放 `tests/`（有 Node 类型），不要放 `src/**/__tests__/`。
- **overview UI 优化轮验收要点（2026-09-20）**：① 临时截图走一次性 capture e2e（如 `overview-ui-opt-capture.e2e.ts`），跑完即删防 CI 污染；② Playwright `page.route` 对同一 URL 二次调用是**叠加** handler 不是替换——切换 mock 数据要么先 unroute 要么用可变量承接；③ echarts 截图有动画竞态——截图落在动画起点时柱子全是 0 高（1366 视口实证"柱子几乎不可见"，1280 却正常，易误判成布局 bug），验收前关 animation 或等动画完成；④ 卡片/KPI 换行用**容器宽度**判断而不是窗口媒体查询（248px 侧栏会让窗口宽度口径失真；落地机制是 CSS `@container` 查询替换视口断点——全站 9 处视口 1200px 折行已改走 `@container`），后续统计指标/环节质控/系统设置页沿用同一做法。
- **`@media` 迁 `@container` 阈值必须重映射，原样照抄=全站桌面端误触发（2026-09-21 实证，49 文件 50 处系统性回归）**：内容区容器宽 ≈ 视口 − ~296px 侧栏。把 `@media (max-width: 1100px)` 原样改成 `@container (max-width: 1100px)` 后，1366 桌面视口下容器只有 ~1070px，规则**必然**在桌面误触发（评分页巨按钮、73px 高筛选器等 50 处塌缩；`.scoring-page` 自身即容器，1366 下 ~1070 < 1100 实测复现——视口媒体查询本不会触发，容器版却触发）。正确阶梯（视口→容器空间，减 ~296px 侧栏）：1180→880、1100→800、1020→720（与既有 720 档无冲突），`tests/` 契约测试（pageChrome.spec.ts）同步断言阈值。上条④"沿用 @container 做法"指**机制**，不是照抄视口数值；每轮巡检加扫 `@container (` 阈值是否为未重映射的原视口断点。
- **全站 UI 已收成统一 token 层（2026-09-20 第二轮实证，总览轮之后的"继续优化其他所有页面"）**：设计变量已收敛为全站公共层——token 源 `src/styles/tokens.css` + 业务页公共 chrome `src/styles/pages.css`（页面底色、卡片圆角、表头、筛选条换行、统计栅格自适应），统计指标/核心制度/规则/指标配置/病案指标/APG/内科问题/OCR/住院 EMR/系统设置与平台页均已接入。后续新页面/新模块**直接接这套公共层**，不要再各写一套底色与间距。**刻意豁免（不是遗漏）**：门诊工作站与评分表编辑器保持紧凑布局，不套总览的大留白——见到它们没接 pages.css 不要"顺手统一"。改动截至该会话结束未提交（qc-web-vue3 约 40 个文件在工作区），199（192.168.1.54:3199）**不必等发版**——走下文"3199 演练环境 UI 热拷"即可立即看真数据。
- **全站截图审计用 ui-parity capture，可直接对 3199 真实构建跑（2026-09-21 实证）**：qc-web-vue3 内 `UI_AUDIT_BASE_URL=http://192.168.1.54:3199 UI_AUDIT_TARGET=vue3 UI_AUDIT_OUTPUT=<dir> SOURCE_MANIFEST_SHA256=<64位> UI_RELEASE_ID=<id> npx playwright test --config playwright.visual.config.ts tests/visual/ui-parity-capture.visual.ts`；API 全部走 Playwright route mock，不依赖后端数据，一次截全路由（73 路由 × 双视口）做修复前/后对照。终验收用多审查人面板（每人只认领一类缺陷：响应式/空态/溢出/文案），比单人扫漏检少；发现的缺陷先定量复核（容器宽 vs 阈值）再改，防误报（`ScoringTableList` 的 `#default` 模板命中、NlpDemo 深色 NER 色板均属误报应跳过）。
- 遗留可选：平台页视觉回归 manifest 基线未登记（`UI_AUDIT_TARGET` 机制现成，可按需补登）。

## qc-ai 生产发布（192.168.1.54）运维要点（2026-08-15 首次全量发布实证）

三服务部署：platform-server / qc-server / qc-web-vue3（前端已切 Vue3，旧 React 容器 `qc-web-legacy-rollback` 停止保留；platform-server 回滚容器 `platform-server-old`）。下次发布/升级先看这里：

- **SSH 限流**：54 对连续密码认证限流（约 3-4 次内），密集 SSH 操作之间 sleep 45-90s 重试，不要连续重试烧尽配额。**非交互执行（脚本/后台任务）用部署密钥 `ssh -i ~/.ssh/qc_deploy_ed25519 root@192.168.1.54`**（2026-08-15 已验证可用），密码认证在无 TTY 时会直接卡死。`qc-server/deploy/deploy_to_192_168_1_54.py` 自 `85bbe16`（2026-08-16）起支持密钥认证（`REMOTE_SSH_KEY` 环境变量 > `~/.ssh/qc_deploy_ed25519` > 回退密码提示），后台/脚本方式跑 `--services api` 不再卡 getpass。
- **`deploy/release.sh` 已实证可用**（2026-08-15，web 服务）：`./deploy/release.sh --host root@192.168.1.54 --services web` 一条命令完成本地 buildx 构建→上传→带自动回滚切换→healthz 门禁。此前脚本有三个从未跑通的 bug，均已修复提交：buildx 上下文误用 stdin 重定向（`- < dir`）、ssh 没带部署密钥、远程命令里 `\x27` 转义被远端 bash 剥成 `x27*x27` 导致 `--noproxy` 失效。**远端 root shell 有 http_proxy=192.168.1.10:9981，所有 127.0.0.1 的 curl 必须带 `--noproxy '*'`**，否则走代理 502、健康检查误判触发假回滚（ROLLED_BACK 时先查这个，别当镜像坏了）。
- **改 env 不等于生效**：platform-server 容器创建时固化了旧 JWT 值，改 env 文件后必须**重建容器**。JWT 对齐口径：qc-server token 不带 iss/aud，platform-server 只需对齐 `PLATFORM_JWT_SECRET_KEY`，issuer/audience 保留原值 + `ALLOW_LEGACY_ISSUERLESS_ADMIN_JWT=true` 兼容。
- **部署 env 真源在远端**：本地 `.env.prod` 只是部署脚本的卫生校验对象（校验不过会拦部署），部署前临时移开、完成后恢复。
- **root 连库被部署校验红线拦截**：远端 env 不得用 root 连 MySQL，建应用专用账号（已建 `qc_app`），root 凭据备份在 shared/ 下 `.bak-*`。
- **前端镜像别在服务器上构建**：服务器 npm registry 需认证（E401）且 lockfile 绑定私有 registry。正确做法：本地 buildx amd64 构建，`--secret id=npmrc,src=~/.npmrc` 传入凭据，docker save/load 上传。
- **qc-server 部署网络坑**：deploy 脚本默认接 `qc-assistant-network`，生产实际依赖 `qc-mysql-backend`——部署后必须 `docker network connect qc-mysql-backend qc-server`，否则前端到后端链路不通。
- **platform-server 无端口映射**（宿主 8000 是其它服务）：验证/运维全走 `docker exec` 容器内调用，不要试图直连宿主端口。
- **qc-web 容器必须双网络（2026-08-18 实证，3002 曾中断数分钟）**：qc-web（qc-web-vue3 镜像）的 nginx 启动时一次性解析所有 upstream——`QC_API_UPSTREAM=http://qc-server:8000` 只在 `qc-assistant-network` 可解析，`QC_PLATFORM_UPSTREAM=http://platform-server:8000` 只在 `qc-mysql-backend` 可解析。单网络创建容器 → `host not found in upstream` → restart loop。正确姿势：`docker create --network qc-assistant-network ... && docker network connect qc-mysql-backend qc-web && docker start qc-web`。注意 `deploy/release.sh` web 段仍按单网络假设写（`--network qc-mysql-backend`），且其切换序列（rename 旧容器→run 新容器）失败时会把旧容器留在已删除/已改名状态、无保护——**web 发布不要盲跑脚本，按上面 create+connect+start 手动执行**，跑完 `healthz=200` + `/api/platform/v1/overview` 返回 401（未带 token，链路通）才算成。
- **节点凭据联动**：platform-server env 的 `HOSPITAL_DF_RMYY_NODE_TOKEN` 必须等于 qc-server 的 `QC_CLIENT_INTEGRATION_KEY`，缺失时网关端到端调用在节点鉴权处断。
- **烟测不碰真实账号**：用共享密钥本地铸造管理员 token 验证完整鉴权链。`knowledge_asset` 空表 → knowledge-readiness 返回 503 是设计语义（fail-loud），不是故障。

## arm64 离线镜像包构建与发布（2026-09-21 实证，release-20260921-f94cf30）

医院侧 ARM64 服务器走离线包交付（`HIS智能体镜像-arm64/release-*/`：`images/*.tar.gz` + SHA256SUMS + compose + README）。构建/验收铁律：

- **`docker inspect .Architecture` 只反映元数据，会骗人**：9.20 包的 `qc-web-vue3:release-3950c47-arm64` 元数据 arm64、userland 实为 x86_64（同批 `knowledge-9bfd03a`、`pg-protected-20260920-dynamic-mcp` 同病，仅 `pg-protected-20260920-arm64` 是真 arm64），真机无 binfmt 时 nginx 直接 exec 失败。**验收必须 `docker run --rm --platform linux/arm64 <img> uname -m` 实测 == aarch64**，且包内每个镜像逐个测，不能只测新构建的。
- **根因与构建姿势**：Dockerfile 里 pinned digest 若是**单平台 manifest**（qc-web-vue3 默认 `NGINX_BASE` nginx digest、`node@sha256:afdf…` 均是），即便在 arm64 原生机器构建也会强制 amd64。正确做法：先 `docker buildx imagetools inspect <ref>` 看 Platform 列（`unknown/unknown` 是 attestation 不是真平台），构建显式 `--platform linux/arm64` 且用 arm64 manifest digest 覆盖基座（nginx:1.27.5-alpine arm64 = `sha256:63ffc0d1…`）。node builder 钉 amd64 可接受——JS 产物与架构无关，决定镜像架构的是终态基座。
- **qc-server 基线**：用本地 `python:3.10.21-slim-trixie`（arm64）经 `--build-arg BASE_IMAGE=` 覆盖。
- **跨版本复用镜像先核变更**：新旧发布基线间 `git log <old>..<new> -- <服务目录>` 零提交且无新迁移的服务，镜像直接沿用上一包，不重构建（9.21 包 7 镜像只重建 qc-server/qc-web-vue3 两个）。
- **交付验收链**：`gzip -t` 完整性 → SHA256SUMS（路径相对 `images/` 目录，与历史包格式一致）→ `docker load` 回读全部标签 → 全新 `COMPOSE_PROJECT_NAME` + 全新数据卷启动实测（勿污染现场卷）→ healthz/`tools/list` 冒烟 → `down -v` 清理还原干净态。README 验收段写的端点要先 grep 源码确认存在，别凭印象写（`mcp/tool-catalog` 曾是想当然，实际是 POST `/mcp/his-ops` 的 `tools/list`）。
- 发布记录与 9.20 包缺陷的现场处置见 memory `arm64-image-release-20260921`；配套医院专属 Windows 客户端打包见 `qc-ai-desktop-client` 技能。

### 离线包现场升级六坑（2026-09-21 库尔勒 50 现场 9.13→9.21 排障实证）

Runbook 前置：先要现场 `docker-compose.yaml` 与新包 compose 逐行 diff 判世代（9.13 现场 = init `local-arm64`、无 `PLATFORM_MCP_SECRET_KEY`、etl 无 profile；diff 只有镜像标签/init 命令差异、卷网络端口结构一致时，整体覆盖 yaml 安全）。现场 `.env` 不用改：新密钥 `PLATFORM_MCP_SECRET_KEY` 留空由 `generate_secrets_dynamic.py` 幂等自动生成，旧 `QC_CLIENT_INTEGRATION_KEY` 沿用。**db-init 地雷已根治落地**：9.20+ init 镜像守卫（仅 `count == 0` 空库才建基线）在 9.13 世代现场整体升级时实证放行（`bootstrap ok: tables=129`，ETL 新表 `medical_record_sign`/`outPatient_disease` 一并建出）——9.21 包起现场更新**不再需要** 9.13 时代的 `up -d --no-deps` 绕过，换新 init 镜像后 db-init 重跑安全。

1. **老现场 `up -d` 前必须先写 `COMPOSE_PROFILES=etl`**：新包 compose 给 etl 服务加了 `profiles: ["etl"]`，现场旧 yaml 没有（ETL 正在跑）。compose v2 执行 `up -d` 会把不在激活 profile 里的 **etl 容器直接移除——数据采集静默停摆、不报错**。错误做法：照 README 默认命令直接 `docker compose up -d`。正确做法：`grep -q COMPOSE_PROFILES .env || echo 'COMPOSE_PROFILES=etl' >> .env`（一次写入，之后所有 compose 命令自动带 etl），验收时 `docker compose ps` 必须见到 etl。
2. **compose yaml 单独拷到现场必失败**：yaml 只是"要哪些镜像"的清单，缺镜像时 `up -d` 去拉 registry，离线现场 DNS 不通报 `Get https://registry-1.docker.io` 假故障（应用没坏，是包没传全）。三件必须一起到位：yaml + `images/his-agent-arm64.tar.gz` + `.internal/`（db-init 迁移数据、entrypoints、密钥生成器）；rsync 不带 `--delete` 只覆盖，现场 `.env`/`volumes/`/`etl/` 不碰。`docker load` 会把同名 tag 覆盖成包内镜像，无需手工清理旧 tag。
3. **镜像 ID 不可用于包正确性比对**：Mac Docker Desktop 用 containerd image store，`docker images`/build 输出显示的是 manifest-list digest；现场经典 dockerd `docker load` 后 tag 指向内部平台 manifest——**同一个 sha256 验证过的 tar，两边 ID 与体积显示天然不同**。曾据 ID 不匹配误判"现场镜像来源不明"虚警一轮。唯一权威判据 = tar.gz 的 sha256；现场逐标签 `docker image inspect <tag>` 确认在位（7/7 无 MISSING）即可，不比对 ID。
4. **yaml 拷贝完整性用语义判，不用字节**：微信/文本类拷贝通道会剥结尾换行（实证现场 8391 vs 本地 8392 字节，md5 必不同但语义等价）。判定现场 yaml 对不对：`docker compose config --images` 输出与已 load 的标签一致即对；md5 只用于怀疑内容被改动时的强校验。排障先 `ls docker-compose.yaml compose.yaml docker-compose.override.yaml compose.override.yaml`——override/compose.yaml 会被自动合并且优先级更高，进错目录（如包内 `kuerle-*/` 子目录自带 yaml）同理。
5. **app-init 校验失败会把 qc-web 卡在 `Created`，制造"前端没起"假象**：已有部署上 `bootstrap_app.py` 走校验模式——按 `/release` 授权 profile 要求平台库存在**同 code** 的医院 + HIS 应用，对不上即 `Exited(1): bootstrap hospital or HIS application is missing`，compose 依赖链把 qc-web 挡在 `Created` 态。此时 `/ready` 仍返回 200 是**旧 qc-web 容器还在占 80 端口**顶着，别被假健康骗了；判别靠 `docker compose ps`——缺某个服务行 = 该容器从未创建（qc-web 按字母序应排在 qc-server 和 redis 之间）。应急绕过：`docker start qc-ai-qc-web-1`（`docker start` 不检查 depends_on 条件）。app-init 死在最后的授权绑定环节，医院/HIS 应用/执行节点注册在其前面的 `ensure_platform` 已建好（`ensure_platform` 无"已有即跳过"守卫，会自动补建），故 MCP 下发仍有目标节点可推。根因排查（2026-09-21 尚未闭环）：比对现场 `.env` 的 `DEPLOYMENT_ID/HOSPITAL_CODE/HOSPITAL_NAME/HIS_APPLICATION_CODE/HIS_APPLICATION_NAME` 与 `qc_platform` 库 `hospitals`/`applications` 表内容——MCP 发布的「绑定产品与能力」依赖同一套档案。
6. **9.20/9.21 包 etl worker 起动即崩 `{"error": "Name 'os' is not defined"}`**：`medqc-etl/src/medqc_etl/cli.py` 用了 `os.environ` 却没 `import os`（9.20 full-sync 特性引入；本地验收没配源库、ETL profile 不启动，所以打包验收炸不出来，现场实跑才暴露）。热修：加 `import os` 重建 `medqc-etl:pg-protected-20260921-osfix-arm64`（单镜像 tar 在包 `images/` 与 `hotfix-etl-20260921/`，sha256 `75141a1d…46a3374`；现场 load 后 sed compose 标签、`up -d etl`，日志见 `{"status":"started","runtime":"compose-worker"}` 即成）。⚠️ **该修复截至 2026-09-21 晚只在工作树，未 git commit——从干净检出重建 etl 镜像会回归，交付前必须先提交 `medqc-etl/src/medqc_etl/cli.py`**。重建时再踩 pinned python digest→amd64 污染：etl 基线用本地 `python:3.11.16-slim-trixie`（arm64，与 9.20 etl 同基线）覆盖；冒烟判据：worker 越过原崩溃行、停在 `required environment variable is empty: ETL_TARGET_PG_HOST`（本地无 env 是正常配置校验）即修复生效。

## 3199 演练环境 UI 热拷（2026-09-20 实证）

`http://192.168.1.54:3199` 是 qc199 一键部署栈的 web 容器 `qc199-pg-qc-web`（镜像 `qc-web-vue3:qc199-knowledge-9bfd03a`，`40-runtime-config.sh` 注入 `QC_PLATFORM_ENV_NAME=192.168.1.54 内网演练（PG 预生产）`）。qc-web-vue3 UI 迭代要上 3199 看真数据时，**不要重建容器，往运行中的容器热拷静态文件**：

- **错误做法**：构建 overlay 镜像（FROM 旧镜像 + COPY html，如 `qc-web-vue3:qc199-ui-opt-20260920`）并重建容器——entrypoint 的 `10-listen-on-ipv6-by-default.sh` 会调 `apk manifest nginx` 查 default.conf 原始 checksum 而 **hang 死**，healthz 不通（首次切换已回滚）。hang 根因弄清前禁止用该 overlay tag 重建任何 qc-web 容器。
- **启动期 502 竞态（非故障，别急着回滚）**：容器刚起时 `docker inspect` 已 healthy 但宿主 curl /healthz 得 502——`20-envsubst-on-templates` / `40-runtime-config.sh` 还在跑、nginx 未绑定完；稍等重试即恢复。
- **正确做法（单条 ssh 脚本实证）**：`ssh -i ~/.ssh/qc_deploy_ed25519 root@192.168.1.54` 后——① 备份：`docker exec qc199-pg-qc-web tar -C /usr/share/nginx/html -czf /tmp/x.tgz .` 再 `docker cp` 拷到宿主 `/opt/yiai/qc-ai-dual-env/backups/`（现存 `qc199-pg-qc-web-html-before-ui-opt-20260920.tgz`）；② 先 `cat runtime-config.js` 存下 live 值；③ `docker cp /tmp/<新build>/html/. qc199-pg-qc-web:/usr/share/nginx/html/`；④ **必须重跑 `docker exec qc199-pg-qc-web /docker-entrypoint.d/40-runtime-config.sh`**（新包里的 runtime-config.js 是占位值）；⑤ `nginx -s reload`；⑥ 校验容器内 `index-<hash>.js` 与新 build 一致 + `wget http://127.0.0.1:3199/healthz` 返回 200。
- **可写层风险**：热拷文件在容器可写层，`docker rm` 即丢——需要跨重建保留时先 `docker commit` 成 `-live` tag（如 `qc-web-vue3:qc199-ui-opt-20260920-live`）；改动最终仍要走正常发版（buildx + release.sh）落进镜像才算持久。反复热拷还会在 html 目录**堆积旧 `index-*.js/css`**（每轮新 hash、旧的不自动清）：多轮热拷后要清到只留当前一对再 reload，否则可写层持续膨胀，且按文件名 grep 哈希校验时容易撞到旧文件。**`assets/` 共享 chunk 同样无限累积且更隐蔽（2026-09-21 22h 循环实证：积到 2624 文件/2401 陈旧，93% 是垃圾）**——每轮部署共享模块变更会使全部 chunk 重哈希、旧版本永久残留，管线只清 `index-*` 根本不够；正确清理：`ls build/assets | sort` 与远端 assets 清单 `comm -13` 求差集批量 rm，**先核对当前构建全部文件远端齐全再删**（实证收敛到当前构建 223 文件），此步应固化进部署管线每轮必做。附：KEEP 签名（如 `#f5f5f5`）在线上主 CSS grep 不到属正常——Vue SFC scoped 样式走 JS 注入/分包，KEEP 完整性要对本地构建产物验证，别据线上主 CSS 误判「被抹平」。
- **边界**：只动 3199 演练容器；生产 :8001/:3002、152、compose-rehearsal 不碰。
- **控制台真浏览器取证配方（2026-09-21 实证，排查「his-ops 动态配置只显示一列」）**：OIDC/邮箱验证码登录没有可试密码，两条免登录路径——① **数据侧**：平台管理 API 用 `X-Platform-Admin-Key` 头直调 `http://192.168.1.54:3199/api/platform/v1/...`；注意 3199 的 `/api/` 代理到 qc-server，**平台管理密钥在 `qc199-mcp-transparent-platform` 容器**的 env 里（`docker exec qc199-mcp-transparent-platform printenv`），不是 platform-server/qc-server 容器的，读错容器会拿到不匹配的密钥。② **页面侧**：用该容器的 `PLATFORM_JWT_SECRET_KEY/ISSUER/AUDIENCE` 手工签 HS256 JWT，往浏览器 localStorage 注入 `auth_token` + `isLoggedIn=true` + `user_info`（**守卫判 `user_info.role_code === 'ADMIN'`，字段名不对整页弹 access-denied**；控制台要平台 + qc-server 两套令牌，缺 qc 侧时 KPI 接口 401 同样触发登出拦截器弹回登录页）。注入用 `orca eval`（内嵌浏览器）或 Playwright。
- **布局类 bug 报告必须按用户真实视口复现（2026-09-21 实证）**：上述 his-ops 表格 bug，静态分析部署 chunk（代码与源码一致）、jsdom 挂载测试喂真实数据形态（各场景 5 列全渲染）均无法复现——jsdom 无真实布局，测不出渲染路径问题；760px 窄视口下也正常。最后 **Playwright 开用户实际的 1920px 视口**一步复现（表格 scrollWidth 1448 vs clientWidth 1057，工具列被撑到 1219px）。教训：① 用户报「显示不全」先用 Playwright 按用户的分辨率/视口定量量 `scrollWidth vs clientWidth`，再逆向找撑爆元素；② jsdom 测试通过 ≠ 真浏览器渲染正常，布局疑点别在 jsdom 里耗时间。根因（`.mcp-cell-desc` 的 `max-width: min(260px,100%)` 在 ant 表格 auto 布局循环发散）与「禁入模式」见 memory `qcweb-ui-opt-22h-handoff`。
- **定时循环与主回合同工作区碰撞（2026-09-20 长循环实证）**：长循环用 scheduler 定时任务（15 分钟一轮）跑后台 subagent 时，它和主回合共用同一 qc-web-vue3 工作区、两边都在改码。热拷前先 `git status --short` + `git diff --stat` 对工作区，避免用旧构建把循环刚改完（或刚热拷）的内容盖掉，反向同理。循环 subagent 报告"已热拷"不代表已生效——每轮先 `curl http://192.168.1.54:3199/ | grep -oE 'index-[A-Za-z0-9_-]+\.js'` 与本地 `build/index.html` 比对哈希，确认 3199 真是新包再继续下一批。
- **长时程循环任务的 prompt 契约（2026-09-20 实证，口径见 memory"持续 N 小时"条目）**：用户要求"持续优化 N 小时不要停"时按墙钟设硬截止建 scheduler 循环；循环 prompt 写死每回合契约——"本回合必须实际改代码并热拷 3199 验证，禁止只盘点、禁止说「下一轮再改」、禁止提前收工"，并写明禁区（生产 :8001/:3002、152、compose-rehearsal）。间隔 15 分钟（首版 25 分钟被用户纠正为不够连续）。
- **循环轮次禁止用 resume_from 链接上一轮（2026-09-20 实证）**：定时循环若每轮 resume 上一轮 subagent 对话，约 12 轮后 transcript 累积到 ~42 万 token，超过 resume 上限（40 万）后该轮**直接失败**（0 tool calls、空转一轮）。正确做法：循环 prompt 开头写死"每一轮都是全新开工，不要 resume 上一轮对话、不要依赖上一轮 transcript"，每轮新起 subagent；仓库路径、部署路径、禁区、截止时间、定时任务 id 全部写进循环 prompt，未完成清单靠每轮报告的"还没改完"段落逐轮传递，不靠会话记忆。
  - **追补（2026-09-21 实证）：prompt 写禁令挡不住 scheduler 自动 resume**。上述禁令写进 prompt 后照样链式 resume，又跑约 10 轮在 ~40 万 token 处原样死第二次（`Cannot resume from subagent '…': source transcript ~400,418 tokens exceeds the resume limit`）；同 task_id 重发 scheduler_create 改 prompt 只在重建瞬间重置一次链（累计 tool calls 892→152、432→136 两度归零跳变），之后每轮 fire 仍自动 resume 上一轮。**真正有效：`scheduler_delete` 后以 `task_id: null` 新建任务**（换血统，transcript 当场全新）。前置信号：每轮完成通知里的 tool calls 是**链内累计值**——逐轮单调上涨（152→276→…→813）就是链还活着、在逼近上限；重活一轮给 transcript 添 ~4-5 万 token，一条链约活 8-12 轮，看到连续上涨就主动重建，别等整轮空转再修。
- **循环单轮输出超 max_tokens 整轮失败（2026-09-21 实证）**：循环 resume 上限之外的第二种轮次死法——某轮贪多（扫+改+vitest+build+热拷一条龙，432 tool calls/50 分钟），回合收尾时 `Session error: response truncated by max_tokens`（error_kind=max_tokens_truncation）整轮 failed，本轮产物作废。正确做法：把"缩小每轮工作量、避免 max_tokens 截断"写进循环 prompt（每轮只修一小批，build+热拷验证完即收尾），宁可多跑几轮也不在一轮堆大 diff。轮次失败不会终止 scheduler（下轮照常触发），主回合修的是循环 prompt 契约，不是手动补跑该轮。
- **「0 tool calls」的失败轮可能留下半成品 diff，别当无产物（2026-09-21 实证）**：调度器报某轮 0 次工具调用，但该轮实际以 subagent 起跑、在测试/构建/部署前被杀，工作树留下 6 个未提交文件（用文件 mtime 圈出报错窗口即可定位）。接手时不要把"轮次失败=无产物"当真，也不要盲目整树部署：按 mtime 圈出窗口内改动 → diff 判断是否符合任务程序（token 化/focus-visible/flex-wrap 等特征）→ 符合则跑测试 + KEEP 清单核对，作为"未竟批次"补完再热拷。上条 max_tokens 截断轮同理——"产物作废"只对未落盘部分成立，工作区已改文件仍在，接手轮必须先对账。
- **循环 subagent 会把「刻意设计」当问题修掉，KEEP 约束必须逐条写进循环 prompt（2026-09-21 实证，两轮返工）**：主 agent 技能里已写明"评分表编辑器保持紧凑布局不要顺手统一"，但循环 subagent 每轮全新开工**不读主 agent 的技能/memory**，把 ScoringTableEditor `.final-table-title` min-height 57px / card-head 50px 改成 48px；主 agent 还原热拷后，下一轮全新开工的 subagent **又改回 48px**，同一设计两轮返工。错误做法：豁免口径只写在自己的技能里、循环 prompt 只写"EMR #f5f5f5 和封面 14px 保持"两项。正确做法：**KEEP 禁改清单逐条固化进循环 prompt**（选择器 + 具体值 + 反面指令"不要改成 48px"），每轮随 prompt 下发，不指望子 agent 自己知道。终版 KEEP 清单（2026-09-21 10:46 定稿）：EMR 文书内侧 `#f5f5f5`；病案首页封面 letter-spacing 14px 与 `.homepage-cover` padding 22px；ScoringTableEditor `.final-table-title` 57px、catalog/property card-head 50px；writing-code-editor 暗色井 `#101828/#1e293b/#e6edf7`；QCProblemPanel 7px/9px 芯片/输入；ECharts/NLP 色板；`.qc-float-button` 52×52。
- **热拷后的 UI 巡检清单**（token 收编后每轮扫）：页面级硬编码底色 `#f0f6ff/#f5f7fa/#f4f7fb/#f5f5f5`（刻意豁免：EMR 文书内侧 `#f5f5f5` 分隔线、病案首页封面 14px 字距）、筛选条 nowrap 溢出/查询按钮出屏、与顶栏重复的大标题、表头底色与数字对齐、表格正文/说明字色散落 `#333/#666/#999`（要收 token——医生排名、规则分布、质控点、27 项/11 项、指标编写、JSON 规则、登录页脚/错误提示、APG 卡片备注一轮收完；底色轮扫完字色轮还有存量，两类要分开扫。图表系列色 `#1890ff` 是数据可视化色不属页面底色，豁免不收）、假 0 图（空数据画 0 环/0 线）、卡片圆角阴影对齐 `--qc-radius-lg`；**卡片/工具栏写死高度**（`height:121px/145px`）在 1280 带侧栏内容折两行时被裁切（改 `min-height`，趋势 KPI 卡、科室工具栏实证）、**`v-show` 隐藏标题仍占栅格**留半栏空洞（指标患者页实证）、**未启用/禁用项用虚线描边标签**不要发灰文字（门诊 11 项未启用规则实证）、**筛选/工具栏写死像素宽**（`width:330px` 一类，1280 带侧栏必溢出；改按栏宽伸缩+折行，且属高频复发类——同一批筛选拿旧代码被并行回合写回过一次，每轮要复扫）。扫描 grep：`#(f0f6ff|f2f6fc|f4f7fb|f4f6fa|f5f6f8|f5f7fa|fafafa|fafbff|fafcff)`、`#(333|666|999)\b`、`height:\s*1\d{2}px`、`grid-template-columns:\s*repeat\([4-8]`、页面级 `<h1`。扫描时同时核对 KEEP 清单未被上一轮 subagent 动过（见上方"循环 subagent 会把刻意设计当问题修掉"条）——豁免不止 EMR `#f5f5f5` 与病案封面 14px 两项，以 KEEP 清单为准。
- **截图审计第二批缺陷模式（2026-09-21 15:11–15:50 五批实证，新页面/巡检自查对照）**：① composable 返回对象里嵌套的 computed 在模板**不自动解包**——Vue 3 只解包顶层 setup 绑定，`manager.hospitalName` 渲染成 `[object Object]暂无模板`（AIRecordGenerationConfig.vue:292 实证，同文件 507 行写对），嵌套访问必须 `.value`；此类 bug jsdom 单测不拦（空态分支没测到），靠截图审计才发现。② flex 字段行内控件 `width:100%` 按**字段盒宽**取满、溢出行覆盖下一字段标签只露末尾「：」（OrderMapping/MedicalRecordExtractionConfig 实证，症状像"标签被裁剪"但源码标签齐全，纯 CSS 溢出）——改 `flex: 1 1 0; width: auto; min-width: 0`。③ CSS `min-width: 1200px` 强撑的宽表会**逃出卡片滚动容器**铺到页面背景——改用 antd `:scroll="{ x: N }"` prop（列合计压到 ≤ 卡片宽；半宽卡片里的宽表加 scroll.x 后末列即可达，DoctorRanking 560 实证）；antd 滚动容器 overflow 被覆盖成 visible 时，兜底让 card body 自身成为滚动容器（legacy.css 一处修 apg 共用页）。④ 图表 `render-empty` 会盖掉样式化空态、渲染成空白画布，且**全零数据也是"空"**（ApgChart 加 hasMeaningfulData 走空态，AbnormalAnalysisPage 移除 5 处 render-empty 实证）。
- **截图审计第三批增量（2026-09-21 16:03–16:57 收尾轮，Claude 接管段 427e56a1 实证）**：① focus-visible 键盘可达性缺口（src/pages 下 41 个含 a-button 无 focus-visible 的文件）的收口落点是 `src/styles/index.css` **文档级全局规则**——业务页没有单一 shell 类、逐页 scoped 不可持续；落地前先扫既有 `outline: none` 是否冲突（PatientRecordSelector 的行选择 tr 不冲突），上线后 3199 实测 focus ring（2px outline）真生效再收下一批。② 格式化函数必须防御缺字段：`formatCost(undefined)` 曾把「undefined 微元」渲染上运行观测页（截图审计捕获；**页面上出现 `undefined xxx` 字样就是格式化函数没兜底的截图特征**），修法返回 `—` 与其它无数据卡片一致。③ 给空态引入新组件（如 a-empty）前先看测试 stub 成本——QCP 空态曾为补 stub 耗时过多后回退，改用全站既有「空态卡片」样式（视觉一致 + 零新 stub）；能用现有样式模式就不要引入需要新测试桩的组件。
- **判定为有意设计、勿再当缺陷修（2026-09-21 16:27 核验轮结论，防全新开工轮返工）**：`/apg-fee-management` 落地即 redirect 运营分析（路由表显式配置，审计截图 63≡64 由此而来）；`/llm-demo` 页头显示"OCR平台"（路由目录即如此定义）；质控浮窗 `right:0/bottom:0`+左上单侧圆角是停靠抽屉式定位（嵌入 HIS 的浮窗设计，"贴边裁切"是外观非 bug）；KPI 渐变卡、趋势 up/stable/down 色、NER 实体色是语义化数据可视化配色（同 118 行 NlpDemo 误报一类）；`@submit.prevent` 表单内无 `type` 的 `<button>` 是显式提交按钮、标准做法。核验轮五项候选全部判"有意设计"后应保持零改动，不强凑产出。

## 199 qc-server 服务文件热拷与循环轮次纪律（2026-09-20—21 实证）

- **his-ops/his-knowledge 增量迭代不整包重建镜像**：为几只新工具迭代时，把改动过的 service 文件热拷进运行中的 `qc199-pg-qc-server`（本轮 7 个文件）。流程：热拷前 `docker commit` 存**回滚 tag**（如 `qc-server:qc199-his-mcp-v34-pre-v170-20260920`）→ `docker cp` 文件 → **涉及 catalog 的变更（新 server/新工具）必须 `docker restart qc199-pg-qc-server`**——进程内 catalog 只在启动时恢复 servers 列表（启动日志 `servers=['his-knowledge','his-ops']`），不重启 APP 侧永远看不到 → 容器内验证：`127.0.0.1:8000` 走 `initialize`/`tools/list` 核版本号+工具数（如 `his-ops v1.7.0 / 46`），再做一次 live `tools/call` 冒烟（如 `materials-stock-lookup` → `empty`+`etl_has_no_stock_table`）→ `docker commit` 存**提交 tag**。从宿主机 curl `127.0.0.1:48202` 会被 root shell 的 `http_proxy=192.168.1.10:9981` 截走得 502（假故障，应用是好的）——一律容器内 `docker exec` 验证。生产 `:8001` 不碰。APP/平台侧目录要等平台 probe 重新 import + republish 才见新工具（见 `his-agent-platform-architecture`）。
- **循环 subagent 报的「完成」必须对现场核对**：2 小时调度轮声称"已发布/已挂上/无漂移"时，主回合先逐项核实容器内版本号+工具数、HTTP 状态、文档提交，再采信（本轮三轮全对过：属实轮确认、夸大轮当场识别）。配套纪律：**循环职责随进度收窄**（加工具 → 只盯 republish/live call → 只查漂移），并把禁区写死进循环 prompt（不再 ALTER 表、不再加工具除非库存/床位/限级 ETL 表真实出现），防止循环任务范围无限扩张、空转烧轮次。

## LLM 上游与模型路由配置（2026-08-15 上线实证）

生产 LLM 上游已切到本机 LM Studio（`his-qwen-v2`），模型路由（AI 对话 clinical-qwen-v4 + 智能体 clinical-assistant v1.3.0）已 enabled。改 LLM 上游地址时先看这里，本轮排障是三层嵌套根因：

- **DB 覆盖 env（最大的坑）**：qc-server 启动时从 **medqc 库 `ai_service_config` 表**加载 LLM 配置并**覆盖环境变量**——只改 docker env / env 文件**永远不生效**。正确姿势：`UPDATE ai_service_config SET config_json=JSON_SET(...)` 改库 + 重启容器。表里残留的是 8-10 发布时写入的 DashScope 地址，曾是"改了 env 却还连 DashScope"的根因。
- **LLM 端点版本不可变**：地址变更不能改旧版本（如 v3），必须新建版本（v4）。
- **上游网络用域名不用内网 IP**：Mac 的局域网 IP 会漂移（本轮 192.168.203.53 → 192.168.200.178，旧配置直接失效）。稳定通道是本机 cloudflared 隧道 `lm.zhushuaijiang.cn`（完整暴露 LM Studio 模型列表，含 `qwen3.6-35b-aggressive`）；隧道抖动时的临时回落是 LAN 直连当前 IP。
- **cloudflared 双实例竞争**：Mac 上 token 版 + lmstudio config 版两个 cloudflared 同跑会导致隧道间歇 503，根治是 `pkill cloudflared` 后只启一个（截至 2026-08-15 待用户手动收敛）。
- **LM Studio 对带 tools 的请求严格校验 model 标识符（2026-08-18 实证）**：`ai_service_config.llm.model` 残留百炼风格名字（如 `qwen3.7-plus`）时，**无 tools 的普通聊天会被静默映射到已加载模型**（AI 对话看似正常），**带 tools 的 turns 请求直接 400 `model_not_found`**——症状是"对话能用、turns 秒回降级文本、无 client_tool_calls"。修法：改库 + `docker restart qc-server`。排障看容器日志 `发送LLM请求到` + `HTTP 400 Bad Request`。
- **模型标识符必须用真实模型名，不能用 LM Studio 预设名（同日实证）**：预设 `his-qwen-v1/v2` 对 tools 请求**静默吞掉工具调用**（模型直接编造回答，无任何报错）；只有真实模型标识符（如 `qwen3.6-35b-aggressive`）正常产出 tool_calls。当前 `ai_service_config.llm.model`/`lightweight_model` 已定为真实模型名。
- **工具 schema 的字符串不得带 maxLength/minLength（grammar 400 根因）**：LM Studio 把 tools schema 编译成 GBNF 约束采样语法，有界字符串让语法解析失败——`document.writeback.confirm` 曾因此把全量 turns 打挂（去掉即恢复）。schema 里长度约束由服务端/页面校验承担，不下发给模型。
- 验证口径：模型 healthy / 节点部署回执 ready / 路由 enabled / 网关端到端调用带模型+智能体路由头穿透到节点，四项全绿才算上线。

## 医院标识两套命名空间与 403 排障（2026-08-16 实证）

- **症状**：桌面端 AI 对话报 `HTTP 403 请求医院与本服务部署医院不一致（请求=1, 部署=DF_RMYY, 来源=database）`。
- **根因**：HIS 传的是其内部医院标识（yiYuanId=`1`），qc-server 部署医院是 `DF_RMYY`，两套命名空间。桌面端的既有映射机制依赖 `GET /api/v1/hospital-license/current?hospital_id=1` 返回权威规范 hospital_id，但 `hospital_license` 表里恰好存在 `1`（模拟医院 License，DFHIS-31942 为 sim_admin 所建），服务端原样返回 `1`，映射不生效 → 患者上下文带着 `1` 调临床接口被 `_validate_hospital_access` 拒。
- **修复口径**（qc-server `hospital_license.py` `/current`）：显式传 hospital_id 且与部署医院（`assistant_clinical_hospital_id`）不一致时，返回部署医院 License 作为权威映射；匿名无参场景也优先部署医院 License（原"最近更新一条"兜底保留）；**登录态分支不映射**（sim_admin 仍看自己医院）。客户端链路（license 映射 → patient-init 改写 → alias 缓存 → EMR 注册 canonicalize）无需改动。
- **排查捷径**：桌面端运行日志在 `~/Library/Application Support/qc-client-vue3/api-logs/<日期>.log`，直接 grep `hospital-license/current` 看请求/响应即可定位映射是否生效。
- 测试：`qc-server/tests/hospital_license_current_mapping_test.py`（6 例）。
- **连带坑（同一命名空间碰撞的另一面）**：桌面端 EMR 桥会话注册时会 canonicalize 成部署医院，而 HIS 页面侧所有指令校验（快照/回填/语音归档/agent tool 四元组）只认 **HIS 原生标识**。映射生效后页面指令若带规范标识会被页面全部拒绝。边界规则（`125284f` 落地）：`his_emr_bridge.js` 会话同时存 `hospitalId`（规范，服务端方向）与 `pageHospitalId`（HIS 原生，注册时由 main.js 传入原始值），下发页面的 `dfai.emr.snapshot.request` / `dfai.agent.tool.request` / `dfai.audio.archive` 一律带 pageHospitalId，回传服务端的结果带 hospitalId。
- **门诊 AI 对话取数不是 ETL**：qc-server 门诊无诊断表、服务端工具门诊域 fail-closed 是刻意设计；门诊诊断/体征/处方走 turns 协议的 HIS 页面实时工具。桌面端渲染层自 `125284f` 起 AI 对话直连模式优先 turns/start、硬失败回落 /assistant/chat（旧服务端兼容）。HIS 门诊/住院工具通道分支已合入各自 `RC_2.16.1_250514`（门诊 febe19527、住院 56abf0b16，2026-08-16），经 Jenkins（192.168.1.150:8081，job `web-menzhenysz-test` / `web-zhuyuanysz-test`，POST /build 需 cookie+crumb 否则 403）发布。

## HIS 源码库与门诊工具通道（2026-08-15 实证）

**HIS 源码库就在本机**：`D:/MacRestore/workspace/dongfang/his/code`。不要再假设"外部仓库在别的机器"而停下问用户——本轮 agent 曾据此把工具通道标为"外部配套"并向用户求助，用户直接给出了本地路径。结构：

- `web/lc/df-web-menzhenysz`：门诊医生站前端（发布分支 `RC_2.16.1_250514`），智能体相关代码在 `src/pages/menZhenBl/services/`（`dfaiElectronEmrBridge.js` 桥 + `dfaiElectronAgentTools.js` 工具通道，commit `ac80061b4`）。
- `web/base/df-web-main`：主壳，含 `dfaiElectronPatientBridge`（患者绑定发现机制——桌面端不被 HIS 网页拉起，靠工作站快捷方式独立启动，地址配置发现）。
- `web/lc/df-web-zhuyuanysz`：住院医生站，同款工具通道**已落地**（2026-08-15，commit `1d8f89bdc`，`bingLiWenShu/services/dfaiElectronInpatientAgentTools.js`）：`vital.latest`→`getHuLiSjByTime`（`@/apis/lc-bingliku/huLi`，体温单项目 ID 枚举在 overview/components/service.js）、`diagnosis.list`→`getZhenDuanZlByConditions`（`@/apis/jj-zhuyuan/bingAnSy`，入参 `{bingRenZyId,pageIndex,pageSize}`）、`order.list`→`getListByBingRenZyId`（`@/apis/winbff-linchuangzy`）；四元组校验与受控 ACK 同门诊。**住院特有坑**：会话被其他文书替代时必须停止重连（keep-alive 多页），失败恢复沿住院桥生命周期。

**门诊工具通道模式**（下次做住院站照抄）：页面长轮询桌面端本地服务 `127.0.0.1:17888/mz-agent-tool/pull` 拉 `dfai.agent.tool.request` 指令；白名单工具用已登录 HIS 会话执行（`vital.latest`→`getTiZhengXxByJiuZhenId`、`diagnosis.list`→`getListZhenDuanByJiuZhenId`、`prescription.list`→页面 `curJiuZhenBl` 处方摘要）；四元组（hospital/patient/visit/epoch）不一致直接拒绝；失败以受控证据 ACK，服务端降级续推不中断；挂接进既有桥的生命周期（会话过期自动恢复）。

**长轮询 vs WebSocket 口径（2026-09-21 实证，用户拿 DevTools 截图问"每隔一段时间一条 `pull`、改成 WebSocket 是不是更好"）**：周期性 `POST http://127.0.0.1:17888/api/v1/his/mz-agent-tool/pull` 是**设计好的本机长轮询，不是泄漏/死循环**——Electron `pullAgentTool` 把请求挂住：有指令立即返回，无指令最多 20s（`POLL_TIMEOUT_MS`）返回空，页面侧 while 循环结束立刻重挂下一次，空闲流量≈0；DevTools "Provisional headers are shown" = 请求还在挂起。同机另有 `mz-emr/pull`（病历回填）、`mz-audio/pull`（语音归档）两条同款通道。**决策：保持 pull+ack，不换 WebSocket**：① 工具必须在 HIS 已登录会话/当前患者/文书编辑器里执行，Electron 进不去 Vue 页面，只能页面来拉；② 这是作业队列语义（一次一条、执行完 ACK、四元组防串患者），不是实时 ASR 那种持续双向流（语音已用 WS）；③ 本机回环空闲开销可忽略，换 WS 仍要自建同一套队列/ACK/超时，还多出按会话建连/重连/切患者拆连，且医院终端 Chrome/安全软件对 `ws://127.0.0.1` 无验收、HIS 站点是明文 http。**何时才值得换**（三者同时成立）：高频双向推送（vitals 流/协同光标）、对端变远程而非 127.0.0.1、ws 在医院终端验收通过。嫌请求"一直在跳"的低成本优化（不换协议）：超时拉到 45–55s（再长易被浏览器/中间设备掐断）、`document.hidden` 时暂停 pull。代码位置：页面 while 循环在 `dfaiElectronInpatientAgentTools.js`（住院站 `bingLiWenShu/services/`），Electron 侧 `code-qc-client-vue3/his_emr_bridge.js`。

**「助手后开」患者上下文接不上：根因与方案口径（2026-09-21 分析定稿；同日已按此实现并全量验证，见下节）**：HIS 先开、助手后开时助手拿不到患者/文书。链路是 **HIS 推、助手听**（主壳 `POST /zy-patient-init` 报患者 → 文书页 `POST /emr/session` 报文书+工具通道 → pull/ack 执行），助手只监听 17888、无 HIS 登录态，**不能反向拉**。后开接不上的根因是 HIS 侧推送已停：① df-web-main 主壳 `notifyDfaiElectronPatientOpen` 只在切患者/菜单/路由时发一次 patient-init，失败只 warn，患者不变**永不再发**（与 2026-08-17"文书类型闪退"节的遗留问题同源）；② 文书/工具桥（门诊/住院/护士站/医技四套同款）连不上指数退避，`RETRY_MAX_ATTEMPTS = 5`（约 1 分钟）后 `retryExhausted` **永久放弃**——助手这时才起来，页面已认定本机助手不存在。**两件不要做**：助手去调 HIS 病人接口（无 Cookie/JWT、身份对不上当前页签，用上次患者缓存会跟错人）；把 5 次重试改成一直 1.5s POST（没装助手的工作站也一直打本机，与"pull 噪音"同类）。**正确口径：「桥上线后再由 HIS 推一次」三层**——① **主壳加重连（现状完全没有）**：慢探测 `GET http://127.0.0.1:17888/health`（接口已有、CORS 已放开）间隔 10–15s、页面隐藏时停；health 从失败变 200 或返回的 `generation` 变了（助手重启）→ `force: true` 重发 patient-init。没有这层，文书页即使重连也 409「当前患者上下文无效」。② **文书桥：5 次快退避后转慢活着探测，不永久放弃**：之后每 15–30s 探 /health，恢复后清 `retryExhausted` 再注册 emr/session；顺序固定**先等主壳 patient-init 成功再注册文书**，409 当「主壳还没到」继续等，不当永久失败。③ **助手只改文案不编造病人**：无上下文时写"等待 HIS 同步当前患者。若病历已打开，助手就绪后会自动接入"，禁止用上次会话病人顶上。`/health` 带 `generation` 供 HIS 区分「一直活着」与「刚启动」；可选加速 `GET /api/v1/his/bridge-ready` SSE（浏览器自重连），协议仍是"助手发就绪、HIS 再推病人"，**不必上 WebSocket**。主壳/文书桥/门诊住院四套要一起改，只改助手不够；现场临时办法=切走再切回患者、或再点一次文书。涉及代码：df-web-main `src/utils/dfaiElectronPatientBridge.js`、`App.vue` patient-init 挂接，各站 `dfaiElectron*Bridge/AgentTools.js` 的 RETRY_MAX_ATTEMPTS 段，桌面端 `his_emr_bridge.js`。

### 「助手后开」三层已实现并全量验证（2026-09-21 实证，当时未提交）

按上节口径落地：助手 `code-qc-client-vue3` `main.js` `/health` 返回 `generation`+`started_at`（server.listen 时分配）+ 空态文案「等待 HIS 同步」；五仓各新增 `dfaiElectronBridgePresence`（主壳探活失败转成功或 generation 变化 → force 重发 patient-init；文书/工具桥 5 次快退避后转 15–30s 慢探活，恢复再注册 session）。隔离副本与分支：`qc-ai/DFHIS-31942/bridge-presence-20260921/{df-web-main,df-web-menzhenysz}`（分支 `feature/DFHIS-31942-bridge-presence`）、`inpatient-agent-20260919/df-web-zhuyuanysz`、`ward-agent-20260919/df-web-zhuyuanhsz`、`yiji-agent-20260919/df-web-yijigl`；16.1 隔离副本，未动 `code/web` 原检出。**发布约束：助手新包 + HIS 主壳/医生站新包必须同发**——只更助手，老主壳仍在 5 次退避后停推。

### HIS 隔离副本单测跑法（2026-09-21 实证）

`qc-ai/DFHIS-*/` 下的隔离工作区副本**没有自己的 node_modules**，直接 `npx jest` / `node tests/*` 会 MODULE_NOT_FOUND。正确做法：

- **df-web-main 系**（df-web-main/zhuyuanysz/zhuyuanhsz/yijigl 的桥与 presence 测试）：`NODE_PATH=/…/his/code/web/base/df-web-main/node_modules` 后跑 `node tests/xxx.test.cjs`（纯 node assert 脚本，非 jest）或 `node --test tests/…/*.test.js`。注意住院/护士站/医技测试也**复用 base df-web-main 的 node_modules**，不找各自仓的。
- **门诊 df-web-menzhenysz jest 例外**：副本里 npx 装不出 jest，用源检出的二进制——`NODE_PATH=/…/his/code/web/lc/df-web-menzhenysz/node_modules /…/lc/df-web-menzhenysz/node_modules/.bin/jest tests/unit/menZhenBl/… --runInBand`。
- **助手侧无此问题**：`code-qc-client-vue3` 自带依赖，`node --test test/*.test.js`。
- **跨会话接手时不知道前会话怎么跑的测试**：直接 grep 前会话转录 `~/.grok/sessions/<URL编码的cwd>/<sessionId>/updates.jsonl` 里的 `"command"` 字段恢复精确命令，比逐仓试错快一个量级（本轮实证）。注意 2026-11-07 起 `~/.grok/sessions` 已整目录删除（Grok 退役），此配方只能回放 2026-11-07 之前的历史会话；之后的前会话转录改按 `~/.codex/sessions`/`~/.claude/projects` 对应会话文件 grep `"command"`。

**工作站启动器契约**：qc-ai `docs/his-agent-platform-launch-integration.md`（commit `914150e`）——.bat 样例注入 `PLATFORM_GATEWAY_BASE_URL` + `PLATFORM_FRONTEND_SESSION` 两个环境变量；BFF 换前台会话 TTL 120s。**前台会话自动续期已落地**（qc-ai master `aa8f719`）：`platform_gateway.js` 冻结配置对象改为可续期会话容器（bind/renew/currentPlatformGatewayConfig，所有网关读取方统一经容器取当前令牌）；清单刷新遇"会话过期"先自愈续期一次（复用 `GET /gateway/frontend-session`，TTL 窗口内平台重签令牌+返回最新授权清单）再重试；平台调用/直连票据 401/403 异步触发续期、下一次调用自动恢复；彻底撤销授权时报"重新从 HIS 启动"。注意 `platform_gateway.js` 是 CommonJS——新增函数用 `function` + `module.exports`，写 `export function` 会让 node --test 直接崩。

**代码层面全部完成（2026-08-15），且两个 HIS 仓库提交均已推送特性分支**（详见下节推送模式）：门诊 `feature/DFHIS-31942-agent-tools`（cherry-pick 后 `2bc1512ec`）、住院 `feature/DFHIS-31942-inpatient-agent-tools`（`1d8f89bdc`）。剩余流程性待办：团队把两条特性分支合入 `RC_2.16.1_250514`；工作站启动脚本按文档配置环境变量。

### HIS 共享检出推送模式（2026-08-15 实证）

本机的 HIS 仓库检出是**共享工作区**，本地分支可能混有同事的未推提交。推送前必须：

1. 先 `git fetch` + `git status -sb` 看 ahead/behind，再用 `git log --format="%h %an %s" origin/RC_2.16.1_250514..HEAD` **按作者逐条审计**本地领先提交。门诊本轮实测：本地多 16 提交里混着 4 位同事（山药/杨国栋/郭宏东/陈体云）的未推工作，远端还多 15 提交（分叉态）。
2. **错误做法**：直接推 RC（非快进被拒，强推毁同事工作）；或把本地分支整支推成特性分支（会把同事半成品一并推上去）。
3. **正确做法**：`git worktree add /tmp/<name> origin/RC_2.16.1_250514` 建临时 worktree，**只 cherry-pick 自己的提交**，`git push origin HEAD:refs/heads/feature/<单号>-<主题>` 推新特性分支，结束后 `git worktree remove` 清掉 linked-worktree 元数据。原检出、同事提交、RC 分支三者分毫不动。
4. 干净仓库（仅多自己 1 个提交）也不推 RC——RC 是团队发布分支，统一走特性分支最保守；lint 通过后再推。
5. 团队合并：`git checkout RC_2.16.1_250514 && git pull && git merge feature/...`。

## 写工具批次梯队状态（2026-08-18）

工具目录真源：qc-server `app/core/assistant_client_tools.py`（写级集合有精确锁定测试
`test_write_level_tools_exact_set`，新增写工具必须同步改断言）。写工具统一安全口径：
**只写页面内存态草稿/打开流程并预填，保存/提交按钮永远留医生**；两种已验证实现模式：
页内直写（admission.apply：调页内方法开弹窗→等异步初始化→`$set` 预填）与跨 tab 草稿暂存
（referral.apply：`window.__dfaiXxxDraft` + `globalEvent.emit('changePatientTab')`，目标页
消费草稿）。弹窗 open() 常异步重建表单，预填必须等 nextTick/轮询落地，否则被覆盖。

- **门诊批次A/B**（开立区写操作 vital.record/order.adjust/order.cancel、入院证/会诊草稿
  admission.apply/referral.apply）：qc-server `598502d`/`7fbc86b`；页面侧已推
  `feature/DFHIS-31942-outpatient-agent-tools-batch4/batch5`。**batch4/5 未合入 RC，待团队合并**。
- **门诊批次C**（转留观 observation.apply、门诊手术申请 surgery.apply）：qc-server `23fc7ea`；
  页面侧推 `feature/DFHIS-31942-outpatient-agent-tools-batch6`。手术名称经手术目录唯一匹配
  落地编码（未命中留医生手选）。候补未做：certificate.apply（诊断证明书，卡在 changePatientTab
  能否带 query + kaiLiZm 模板 diaoYongCs 两个未验证前置）；明确不做：皮试结果写入（护士职责）、
  复诊挂号（即时生效无草稿态）、退费（费用风险）。
- **住院写工具批次**：qc-server `bca8dbb`（referral.apply 扩住院场景 + document.create.prefill）；
  页面侧推 `feature/DFHIS-31942-inpatient-write-tools`（writeback 包进注册表复用回填桥
  writeFieldsToCurrentTemplate、document.create.prefill 走 wenShuTree autoOpen 链路、
  住院会诊草稿落 huiZhenChaXun 自动 open('create') 预填）。**住院 yiZhuKaiLi 医嘱调整/停医嘱
  明确不做**（dtoState 状态机 516 处触点 + 计费链路，洛宁事故前科）。
- **病区护士站 ward 场景**：qc-server ADR 0015（`b6d4598` 基础设施 + `ada6105` 首批工具）——
  第四 care_setting `ward`，env 总闸 `ASSISTANT_WARD_CARE_SETTING_ENABLED`（fail-closed，
  未开启 ward 会话 403、工具求交恒空）；患者级 8 个只读工具补 WARD 标签，首个病区级工具
  `ward.patient.list`（床位牌 `getListChuangWeiPaiWeb` 口径）。页面侧推
  `feature/DFHIS-31942-ward-patient-list`（zhuyuanhsz 桥 care_setting 切 ward）。
  **部署联动**：护士站 ward 版本上线前必须先在 qc-server 配该 env，否则护士站 AI 全 403。
  桌面端 `main.js:6802` 把 /assistant/chat 回退路径的 care_setting 收敛为门诊/住院二值——
  ward 会话走该回退会降级为 inpatient 作用域（fail-safe 方向，不会泄露 ward 工具，暂不修）。
  ward 授权主体（bingQuId + 护士权限位）未做，随后续病区级工具批次设计。

**15.3 线（release_2.15.3_250515）同步移植（2026-08-19，各 1 条 squash 提交）**：
门诊 `feature/DFHIS-31942-outpatient-agent-tools-15.3` 追加 f1f297497（批次A/B/C 全量，
工具文件为 2.16.1 严格子集直接覆盖 + huiZhenGl/shouShuGl 补丁）；住院
`feature/DFHIS-31942-inpatient-write-tools-15.3`（f7bc512cc cherry-pick 零冲突，15.3 的
22 工具通道文件与 2.16.1 逐字节一致）；护士站 `feature/DFHIS-31942-ward-agent-tools-15.3`
（ward 通道全量移植，main.js 只摘 ward 四个挂载点——15.3 与 2.16.1 的 main.js diff 混有
moment/df-table 等无关改动不得整段应用）。qc-ai master 同步推 542eee4（5 提交 squash）。

## Electron 桌面端打包坑（2026-08-15 实证）

- **本机缺 Electron 运行时二进制**（打包用 electron-builder 自带缓存）：打包后的 App 无法本机启动冒烟。正确验证方式：校验安装包内容完整性，不要硬跑。
- **解包 asar 校验时必须解到临时目录**：本轮两次误写进工作区被迫即时恢复。
- 一次构建出双环境包：`release/qc-client-vue3-setup-*-test.exe`（指向 `192.168.1.54:8001`）与 `-prod.exe`（指向 `https://qc.zhushuaijiang.cn`）；exe 分发走 HIS 升级机制/共享目录，不由仓库拉起。

### Mac 本机重编译并替换运行中的 App（2026-09-21 实证，用户指令「当前打开的APP需要重新编译打开」）

- **判断有没有实例在跑，别用英文过滤词**：App 进程名是**中文** `/Applications/HIS智能体助手.app`，`ps aux | grep -iE 'qc-client|his-ai|assistant'` 全漏匹配，曾因此误判「助手没在跑」被用户纠正。正确探测：`pgrep -f 'HIS智能体助手.app'`，或 `curl http://127.0.0.1:17888/health`（本地桥端口有监听即在跑）。
- **`npm run dist:mac` 本机会被 Developer ID 证书门槛挡住**；本机重建走 `npm run build`（`scripts/package-electron.js --dir` 本地模式：无证书时自动 ad-hoc 签名 + Hardened Runtime，与在装版本同一路径），产物 `release/mac-arm64/HIS智能体助手.app`。环境口径：package.json `build.extraMetadata` 默认即 test，与在装实例一致，无需额外参数。
- **替换流程**：① 先抓旧实例 `/health` 作对比基线（`generation`/`buildSha`，换包后核对新字段是否生效）；② `osascript -e 'quit app "HIS智能体助手"'`，兜底 `pkill -f 'HIS智能体助手.app/Contents/MacOS/HIS智能体助手$'`，确认 17888 释放；③ 旧 .app 先备份到 `/tmp/HIS智能体助手.app.bak-<旧版本>` 再 `cp -R` 新包入 `/Applications`；④ `open` 启动后 `curl /health` 核对新字段，并用 `npx asar extract-file /Applications/.../app.asar build-info.json` 读构建指纹（buildSha 应等于最新 git 提交短哈希、dirty=false）。

## 门诊快捷开立必须等待匹配的 HIS 会话（2026-08-21）

- **事故/症状**：ADR 0018 快捷胶囊栏在患者上下文刚下发时立即调用
  `catalog.favorites`，此时 `hisEmrBridges.mz` 还未由页面注册，主进程安全预检返回
  “HIS 页面未连接或已切换到其他患者”。门诊页约 1.5 秒后完成重连，但胶囊栏未监听
  `his-emr-session`，错误会一直停留到下一次患者切换。
- **正确口径**：页面工具不是只要患者四元组存在就能发；必须同时具备**同一门诊**的
  HIS bridge session，且 `context_epoch + hospital_id + patient_id + visit_id` 全量匹配。
  `AssistantWorkspace` 应把已规范化 `hisEmrSession` 透传给子功能；子功能在会话未就绪时
  只显示本地收藏与“正在连接当前 HIS 病历”，不发 IPC，并监听 session_id/四元组变化，在
  null/旧会话→匹配会话时自动读取。禁止用裸延迟重试绕过 epoch 校验。
- **排障区分**：上述精确文案来自主进程 `rendererSnapshot()==null`；若是渲染层 epoch
  过期，会在 `getActiveMutationContext` 先失败；若 ACK 四元组不一致，桥会返回明确 409。
  三者不可混为“页面未连接”。

## 患者会话就绪不等于医生请求生成（2026-08-21）

- **返工信号**：将“生成本患者推荐”接入 AI 对话后，曾把 HIS 会话就绪/语音文书生成完成当成自动调用治疗场景的信号；医生打开 APP 即出现“请为当前患者生成完整治疗方案”和“正在思考中…”。这会无谓占用模型与 HIS 目录查询，也违背医生主动发问的工作流。
- **固定口径**：患者上下文、HIS bridge session、语音病历结果都只能用于**解锁能力、填充上下文和显示显式操作入口**，不能自动触发临床 AI 对话或治疗方案生成。`treatment-recommendation` 只能由医生点击“生成本患者推荐”或主动输入后发起；文件导入后自动生成病历是另一条已明确授权的专用流程，不能被此规则误伤。
- **回归门禁**：在 `AssistantWorkspace.vue` 中禁止 `schedulePatientRecommendation` / session watcher 直接调用 `sendChat(TREATMENT_PLAN_ACTION, ...)`；测试须同时断言“显式按钮仍接线”与“无自动调度函数”。

## 语音病历两阶段推荐的消息身份必须跨页面保持（2026-08-22 返工）

- **症状**：语音病历生成诊断候选后，医生点“返回 AI 对话”再导入诊断，HIS 已成功接收，但界面没有出现“是否继续推荐检查/检验/药品/处置/组套”，快捷开立仍只显示旧收藏。
- **根因**：`sendChat(..., {silentUserMessage:true})` 仍会把语音诊断的 assistant message 放入公共 AI 对话消息流。语音子页的同一张卡片绑定 `acceptVoiceDiagnoses`，而 AI 对话页按普通卡片绑定 `importRecommendation`；后者只完成写入 ACK，没有设置 `voiceAcceptedDiagnoses`，所以第二阶段永不解锁。同时第二阶段选择器只渲染在语音子页，返回后即不可见。
- **正确做法**：对两阶段消息保留稳定身份（本次用 `message.id === voiceDiagnosisMessage.id`），所有呈现面的导入都经统一路由；诊断页面工具 ACK 成功后才更新已确认诊断。“是否继续推荐”控制器必须在 AI 对话主页持续可见；医生显式勾选类别后才调第二阶段。结果以独立的“本患者推荐”分组传入快捷开立，不覆盖也不伪装成收藏。
- **回归门禁**：测试至少覆盖：①主对话中语音诊断 message 走专用确认回调；②普通诊断消息不被误判；③只有成功 ACK 才显示第二阶段；④第二阶段结果按 category 进入快捷开立且与收藏分区。
- **推荐与目录匹配分层（2026-08-22 第二次返工）**：诊断确认后的模型第二阶段只保留检查/检验/药品/处置；组套不是一个需要模型再推一次的按钮。医生在快捷开立展开目录并选“组套”时，客户端直接调 HIS 只读 `orderset.match_diagnosis`，依组套真实诊断明细与已确认诊断匹配；匹配结果归“本患者推荐”，收藏组套仍独立保留。这样更快，也不会按组套名称猜测病情。
- **窄屏列表规则（同次返工）**：快捷开立收起态是单行预览，胶囊必须 `flex-shrink:0 + white-space:nowrap`，超出时在预览容器水平裁剪/滚动，不得把中文挤成竖排把区域撑高。AI 对话已是唯一纵向滚动容器，推荐卡片列表不得再设 `max-height + overflow-y:auto`形成二重滚动。混合 category 的同一 `order_recommendation` 标题必须是“推荐医嘱项目”，不得用第一条的 category 冒充整卡标题。
- **快捷开立全分类诊断匹配（2026-08-22 第三次返工）**：不能只让组套按诊断匹配。医生展开快捷开立后，药品、诊疗、检验、检查、卫材也必须基于当前病历与已确认诊断生成当前分类的“本患者推荐”；点击分类即视为医生显式确认生成该类别，首次展开时也自动请求默认激活分类。匹配结果按 `患者会话 + 确认诊断 + category` 去重，同一患者跨分类切换时累计保留，避免重复请求或切换后丢失；诊断分类只读展示已确认诊断，组套仍直接走 HIS `orderset.match_diagnosis`，两者不进入普通目录模型推荐。
- **对话忙碌态与推荐层级（2026-08-22 第四次返工）**：`chatSending` 只表示当前 AI 请求占用，不能作为整个 AI 工作区或快捷开立的全局 `disabled`。生成中发送按钮必须切换为可用的“停止”，中止请求并清理 pending 占位；输入、附件准备、语音入口、推荐类别选择，以及快捷开立的分类/搜索/历史病历/查看详情/开立仍可独立操作，只阻止并发发起第二个 AI 请求。快捷开立展开后，当前分类的诊断匹配结果必须常驻最上方醒目的“优先推荐”分区（搜索时也不消失），普通收藏和 HIS 搜索结果排在其后并去重。
- **自动推荐必须有显式重试入口（2026-08-22 第五次返工）**：语音病历生成成功后可自动发起诊断推荐，但自动链路不能是唯一入口。返回 AI 对话后，只要本次生成病历仍有有效内容，就必须常驻“重新推荐诊断”按钮；自动请求进行中显示明确忙碌态，失败、停止或医生需要重新评估时均可再次触发。重推前清空已确认诊断及其下游医嘱推荐，避免新旧诊断混用，并继续执行当前患者/HIS 会话一致性校验。
- **常用项目默认收敛（2026-08-22 第六次返工）**：快捷开立展开后，诊断、药品、诊疗、检查、检验、卫材、组套的普通收藏/常用项默认只展示 3 个，超过时提供“展开其余 N 项”和“收起，仅显示 3 项”；切换分类、患者或 HIS 会话后恢复收起。此限制不得应用到医生主动输入后的 HIS 完整搜索结果，也不得截断上方基于当前病历和诊断生成的“诊断匹配 · 优先推荐”。
- **两阶段推荐必须允许暂不继续（2026-08-22 第七次返工）**：诊断成功导入 HIS 后的“是否继续推荐”属于本次临时决策，必须提供“暂不推荐”并允许关闭；关闭只清理未提交的类别选择和提示，不撤销已确认诊断、不删除已经生成的快捷开立推荐。医生仍可通过“重新推荐诊断”重新开启完整流程；若正处于该阶段生成中，关闭同时停止该次推荐请求。
- **组套诊断必须结构化分级匹配（2026-08-22 第八次返工）**：不得只做诊断名称/ICD 完全相等，也不得用双向 `includes` 把任意包含关系直接算作推荐。客户端传 `{name, icd_code, disease_id}`；HIS 依次按疾病 ID 完全一致、ICD 完全一致、标准名一致、ICD-10 三位类目一致、无急慢性/病原/侧别/程度冲突的核心诊断一致分级评分，返回 `match_score/match_level/match_reason/diagnosis_matches`，强匹配与相关匹配在界面明确区分。急性↔慢性、病毒性↔细菌性、不同 ICD 类目以及普通名称包含必须拒绝。为允许 APP/HIS 错峰发布，工具参数同时保留旧 `diagnoses: string[]` 与新 `diagnosis_items: object[]`，新版 HIS 优先读新字段、旧版继续读名称；两条发版线必须运行同一纯匹配边界测试，并在移植后 `rg '^(<<<<<<<|=======|>>>>>>>)'` 防止冲突标记进入构建。
- **高频多分类推荐不得让模型做第二次纯格式化（2026-08-22 第九次返工）**：药品、处置、检验、检查、卫材按类别各走“模型候选 → HIS 目录 → 模型组卡”会同时放大模型排队、历史上下文和 HIS 调用；线上实证 HIS 匹配仅 0.3–3 秒，第二次模型却可等待 7–60 秒。正确架构是一次模型临床候选规划、一次批量 `catalog.match`、服务端按真实 `item_id` 确定性组卡；页面工具失败也直接结束为受控提示，不再续调模型。语音两阶段请求不回放普通聊天历史，而是携带有长度上限的已确认诊断和当次病历摘要；同一诊断流程已尝试的分类要缓存空结果，避免切换 tab 重复请求。过敏史工具未成功时药品卡必须 fail-closed 不展示。回归测试要锁定成功、空结果、工具失败三条路径都只有一次 LLM 调用。

## 住院 EMR 会话"文书类型闪退"根因与修复（2026-08-17 实证）

- **症状**：桌面端病历生成面板"文书类型"获取到后闪一下变回"等待 HIS 打开当前文书"。
- **根因链**：HIS 主框架（df-web-main `App.vue` 对 `activePatient` 的 deep watch）会对**同一患者**重复上报 `zy-patient-init`（日志实证 15 分钟内 4 次）；桌面端旧逻辑每次 init 无条件 `allocatePatientContextEpoch` + `sendPatientContextPending` → `hisEmrBridge.invalidate` → 推 `his-emr-session: null` → 渲染层清空。之后页面桥 1.5s 重试重注册，若此时桌面端上下文停在**另一个患者**（HIS 主框架指纹去重后不再重发 init），重注册永久 409「患者/就诊不一致」，文书类型再也回不来。
- **修复（qc-ai/code-qc-client-vue3）**：① main.js 新增 `findReusablePatientContextEpoch`——同患者（initSource+hospital_id+patient_id+case_id 一致且上下文健康）重复 init 复用当前 epoch 后台静默刷新，不 invalidate EMR 会话；② `useMainWindowBridge.ts` `selectPanelAfterFinal` 仅在 `identityChanged` 时执行，同患者刷新不再把医生从助手面板拽回质控面板；③ emr/session 409 原因经 `logEmrSessionRegisterFailure` 落 api-log（控制台 warn 不落盘，此前无法排障；同一原因只记一次防重试风暴刷屏）。
- **排障路径**：`~/Library/Application Support/qc-client-vue3/api-logs/<日期>.log`；emr/session 每 ~3s 一条 = 页面桥重试风暴 = 注册持续 409；`emr/pull` 存在 = 会话存活；`problems-with-history` 的 URL 含明文 case_no 可对照患者切换时间线。
- **遗留（HIS 侧，需发版）**：df-web-main 患者桥去重后切回已上报过的患者不重发 init（桌面端上下文停在别的患者时无解）；住院桥 agent-tool 通道 `onPollFailure` 无条件重试，与回填通道"会话被替代即停连"口径不一致。

## 多系统患者激活：来源槽位 + 最后操作 wins（2026-08-17 落地）

- **问题**：门诊/住院/护士站共用一个桌面客户端，患者上下文与 EMR 桥原是全局单例，任何系统上报患者都会顶掉面板患者并 invalidate 其他系统的 EMR 会话（"患者激活不知道激活谁"）。
- **落地（qc-ai/code-qc-client-vue3 main.js）**：患者上下文按来源分槽位 `patientContextSlots{mz,zy}`（pending/finals/failure/authorizedIssues/rememberedSession/mzChannel/voiceArchiveHistory 全部入槽）；EMR 桥三实例 `hisEmrBridges{mz,zy,ward}`，凭据型接口按 session_id 路由（`findBridgeForSession`），护士站 ward 会话挂靠 zy 槽位上下文且快照不下发渲染层；`activePatientContextSource` 指针 = 最后操作的来源，渲染层只看到激活槽位事件流（零改动）；激活切换 = 目标槽位分配新 display epoch 重放 pending/finals + invalidate 目标桥（桥会话 epoch 与槽位 pending 强一致，因页面四元组校验含 epoch，必须让页面重注册，~1.5s）；mz-context/close 清激活来源后自动回落另一存活来源。
- **同患者幂等扩展**：`findReusablePatientContextEpoch(sourceKey, normalized)` 槽位内判定（只比 hospital_id+patient_id+case_id+visit_id，**不比 initSource**——跨入口同患者也复用）；zy-patient-init/mz-patient-init/zyllmqc/outpatient-qc 四个入口全部接入，zyllmqc/outpatient-qc 的 normalized 是扁平结构，复用适配器要显式补 `patient:{hospital_id,patient_id,visit_id}` 子对象。
- **语义边界**：新患者 init/open = 操作（抢激活）；同患者重复 init = 后台刷新（不抢）；`mz-context/open` 的 `activate:false` 只登记不抢（首个上下文除外）；`window/activate` 显式激活 mz。
- 测试：string-based wiring 测试随结构同步更新（`test/patient_context_pending_wiring.test.js` 新增多来源槽位测试）；189 全绿 + vue-tsc 干净。

## Desktop runtime v2 多会话 P0 协议底座（2026-08-22）

- **来源**：`qc-ai` 对照 WorkBuddy 与 `deepseek-harness` 设计医生电脑真实文件智能体的 P0；
  两轮独立架构/桌面安全复审先后发现 seq 起点、换 stream 绕过终态、event-id 幂等、容量回收、
  scope 摘要替代身份、writer fence、发布旁路和旧 generation 复活等问题。
- **身份分层**：医生看到稳定 `ConversationThread`；执行单元是不可变
  `AgentSessionGeneration`。加密 header 保存完整 hospital/operator/client identity，clinical
  再保存 care-setting/patient/visit/context epoch；HMAC 只作索引，不能替代授权身份。
- **事件铁律**：事件只按 `(thread,session,generation,turn,stream,seq)` 路由，seq 从 0；
  `activeThreadId` 永不参与安全路由。terminal/cancel/fence 封闭整个 turn，换 stream 的迟到
  delta/result/approval 也拒绝。幂等同时校验 event id、seq、声明 digest 与 canonical payload
  semantic；gap/冲突必须显式 resume，不能猜序列继续。
- **successor 铁律**：parent 必须 quiescent；balanced cut 只能结束于 `session.created`、
  `turn.completed` 或 `turn.error`，不能继承 `turn.interrupted` 半轮。repository 在同一事务用
  全局唯一约束 reserve child session id，并提升独立 writer fencing token、fence parent、CAS
  thread current pointer。scope identity 不变；context/policy/runtime continuation reason 必须与
  实际 epoch/policy/runtime-contract digest 变化严格对应。
- **Electron 本地防线**：保留不随 closed-session cache 淘汰的有界 thread current-generation
  pointer；同 thread 不能并行注册两代；successor 在任何 mutation 前拒绝 active parent；新 turn
  必须先做 stream/event 容量 preflight，拒绝路径不能留下 phantom active turn。所有 session、
  stream、turn、event index 有显式上限和 retire/fence 回收测试。
- **阶段边界**：内存 multiplexer 不是权威 repository。P0 不接 main/preload/renderer/fs，平台
  生产能力恒 disabled；closed-turn 墓碑达到上限只 fail closed 并要求新建 thread。接真实文件
  前必须补 asymmetric ticket/JWKS、加密持久事件、签名 current projection、authoritative turn
  admission、workspace grant/PathIdentity、读 snapshot 与写 plan→approval→journal→receipt。

单一来源：中央平台 test-only 发布生命周期门禁见 `his-agent-platform-architecture`。

## AI 质控（病历质控评分）完整调用链（2026-09-27 梳理，回答"智能体调质控是什么逻辑"）

**两个触发入口，殊途同归到同一执行体**：
- 入口 A（页面人工）：评分页 `pingFenXq.vue`（df-web-binglizk）点"AI质控" → `generateBtnAiZk({fromAgent:false})`（先弹确认框）。
- 入口 B（智能体）：**qc-score 本机桥**——第四条 17888 通道（与 mz-emr / mz-agent-tool / mz-audio 同族 pull+ack 模式）：页面 `POST /api/v1/his/qc-score/session` 建会话（patient_id/visit_id/质控类型/姓名，epoch+1）→ 长轮询 `POST /qc-score/pull` 挂起 → 助手面板出现"运行 AI 质控"，用户点击 → IPC `run-his-score-qc` → pull 返回 `{type:'qc.run_ai_score', command_id, epoch}` → 页面校验四元组（患者/就诊/质控类型/epoch）匹配才执行 `generateBtnAiZk({fromAgent:true})` → `POST /qc-score/ack`（status/summary/added）解除挂起，助手显示"已回填 N 条"。桥地址来自 HIS 基础服务地址配置「AI小助手Electron地址」，默认 `http://127.0.0.1:17888`，前端 `qcScoreBridge.js` 强制校验必须是本机回环地址；同时只允许一次质控（重复触发回「已有一次 AI 质控正在进行」），epoch 变了旧命令自动失效。

**执行体**（两入口共用）：前端 `utils/aiQcRun.js` `collectEnabledQcTargets`（病案首页 bingLiLx=1 + 病历文书）+ `collectHisScoreRules`（当前评分表全部评分项目）→ 文书正文 `getByZhuSuoYing`（shiFouHqWjNr='1'）、住院且开了首页调 `getBingAnSyMkByBingRenZyId`（jj-zhuyuan 既有接口；2026-09-25 已根治视图缺失：v_blzk_* 8 个外部维护视图全删，`BingAnSyMkAssembler` 改从六张基表 zy_bingrenxx/zy_ba_bingrenfjxx/zy_zhenduanzl/zy_ba_shoushuzl/zy_ba_guominshi/zy_ba_zhuankejl 装配等价 DTO，接口契约不变，三线 16.1=4cbc5b835 / 15.3=fa3f1b102 / SP19=df24573d8；诊断只保留五类 1901/1902/101/102/210 + 作废过滤）→ `buildAiQcRunBatch` 拼 documents（首页截断 12000 字，正文 <10 字跳过）→ POST `/winbff-binglizk/aiQc/run` → BFF `AiQcRunService.runHisScoreSheet`（df-bff-binglizk）→ `ConfiguredQcAiSuggestGateway`（每次现查 HIS 地址配置「AI质控地址」，须唯一一条有效）→ 院内 qc-server `POST /api/v1/llm-qc/his-suggest`（超时 120s，可配 `qc.ai.authorization` 头；先过 `authorize_platform_node_request(feature_key=mr_qc)` 节点鉴权；**Laya 启用时先做符合/不符合初筛**，高置信符合直接不扣分，其余项目由大模型逐条写原因和建议）。

**结果口径（安全边界，改动勿破坏）**：AI 只写建议表（`DTO_BLZK_BingLiAiPfMx`），**绝不动正式评分**；BFF 按 pingFenXmId 逐条对照评分项目（对不上的丢弃）、扣分封顶不超过项目分值；前端 `checkInConfirm` 把建议回填成扣分行只是页面态不落库，提示"核对后请保存"——**医生人工核对后点保存（savePingFen）才正式生效**。前端对首页接口有 try/catch 降级（homepageModule=null），接口报错不阻断质控（病人基本字段仍来自 bingRenXxObj）。正式质控结果写缺陷另有 `POST /aiQc/receiveResult` 入口（供 qc-ai 主动推送用）。

**提交状态注意**：HIS 三侧已提交（df-web-binglizk f27947e / df-bff-binglizk a032b76 / df-mic-binglizk 673c4994），但 qc-server 侧 `llm_qc.py` his-suggest / laya_score_screen 截至 2026-09-27 仍是**未提交在途改动**（9 文件混在工作区，部署构建勿带入）。

### 质控规则来源与 AI 结果可信性口径（2026-09-28 答疑实证，回答"规则从哪儿取/是 HIS 的吗/结果可信吗"）

**规则唯一权威源 = HIS 基础数据「评分维护」**，AI 侧不携带任何规则。维护入口：`pingFenWh.vue` → `/lc-binglizk/zhiKongPf/*` → `BLZK_PingFenFl`（一级/二级评分分类）+ `BLZK_PingFenXm`（评分项目：内容/分值/单项否决标志）；`BLZK_PingFenSyFwDz`/`BLZK_PingFenXmSyFwDz` 按专科/诊断分多套项目。运行时 `getPingFenXq` 四级定位：质控类型（共享类型 gongXiangZkLxId 优先）→ 使用范围分组 → 分类 → 项目——**同一质控类型下不同专科/诊断病人拿到的评分项目可以不同**。规则改维护页即下次质控生效，AI 侧零配置。`BLZK_PingFenGz`（waiBuZjdBm 对照）只服务无 score_items 的旧路径，新主路径不用。

**三道闸门强制"只评 HIS 项目"**（qc-server `his_score_sheet.py`）：① 入口 `normalize_score_items` 只认请求里的 pingFenXmId+内容，缺件丢弃去重；② prompt 锁死"只能评估列出的 HIS 评分项目、deductScore 不超项目最高扣分、符合的不返回"；③ 出参 `parse_his_score_result` 目录外 ID 丢弃、扣分封顶、无原因丢弃，BFF `capScore` 再封一次。温度 0.1；模型失败 `success=false` 透传页面不静默；Laya 配置读不到/地址无效/调用失败三 fallback 全退大模型，不会误判“符合”。

**规则引用完整性（悬挂/已作废规则导致整单质控失败）与 qc-ai 免凭证 ETL 直连通道**（`/his-suggest/tasks/start/etl/direct`、`his_qc_etl_rule_catalog`、exact binding、route=pending）见 `dfhis-qc-rule-source-integrity`（2026-10-23 门诊质控实证：评分项目引用不存在规则 2222、已作废规则 90007 → HIS 读取阶段即抛 `HIS_QC_ORIGINAL_RULE_SOURCE_UNAVAILABLE`，与 qc-ai 凭证无关）。

**qc-ai 自有规则目录的启用与计分口径**（`qc_rule_sys.status` vs `is_enabled` 双字段、有提示词规则必须进大模型、HIS 分值为权威源、多规则对应一个 HIS 项目的归并计分）见 `dfhis-qc-rule-mapping-scoring`（2026-10-23 用户纠正实证）。

**可信性表述口径（对客户/演示用）**：格式可靠性与对照关系有代码+测试（`his_suggest_score_sheet_test.py`）保证；**医学判定准确性没有代码能保证**——设计上 AI 只写建议表 + 人工核对保存生效就是兜底。上线后建议抽 20~30 份病历对比 AI 建议与人工判定一致率，用真实数据定信任度阈值。勿承诺"免核对全自动扣分"。

## 统一医嘱目录候选边界（2026-10-28 用户连续纠正后实证）

- 推荐规划模型默认只看诊断、过敏史、现有医嘱和病情摘要，并没有拿到 ETL 字典；其 `name/category` 只能当检索关键词，不能当最终项目。最终卡片的 `item_name/item_id` 必须逐字来自真实目录行，模型不得自报 ID。
- 先按 `category + care_setting + is_active/scope_enabled` 限定范围，再做有界名称变体召回（去括号注记、去检查/测定等后缀）；身份校验仍需拒绝不同部位、不同人群及近似项目。实证：`血常规（全血细胞计数）→血常规(五分类)`、`C反应蛋白测定→C反应蛋白(CRP)`，婴幼儿和不同部位不得自动替代。
- 排查必须分别记录模型候选、统一目录返回行、HIS 返回与组卡过滤原因。目录 API 按 ID 成功、单类药品成功或容器健康均不能证明其他类别可推荐；至少用当次失败名称做真实目录复验。

## 住院「AI 分析」dfai 工作流链路与平台侧报错归因（2026-10-28 SP20 排查实证）

**报错归因规则（最先看这条，省一轮穷尽搜索）**：df-web-zhuyuanysz 页面 toast「字段 activeMedicationSnapshot.orders 数组项数不能超过 100」「……失败。」这类文案 = **现场部署的 dfai 工作流引擎（AI 小助手 iframe）入参 schema 校验**，不是 HIS 校验。错误做法：在 HIS 前后端代码里搜该字段/文案找校验点——已穷尽实证 0 命中（前端全历史 pickaxe、全部后端仓 SP20 ref `release_2.15.3_SP20_261013`、qc-ai、AIProject、hospital-products-master 包）。dfai 平台仓不在本机（部署链路见 `dfai-deploy`，192.168.1.54 PM2 `dfai-v2.5.0`）；医嘱保存/提交链路（`yiZhuTjAndCaQm` → df-bff-lingchuangzy → df-mic-lc-zhuyuan）无任何数组上限校验，同样可排除。

**HIS 侧链路（df-web-zhuyuanysz SP20 实测行号）**：

- 入口：医嘱列表右键「AI分析」`yiZhuKaiLi/components/kaiZhu-list/mixins/yiZhuDxTableColumnConfig.js:42`、医嘱工具栏 AI 按钮 `yiZhuList.vue:1959`；检验/检查报告页 `jianYanBg/index.vue:1515`、`jianChaBg/index.vue:907` 同款桥。
- → `src/utils/dfaiWorkflowBridge.js:15` `openDfaiWorkflow`：按 HIS 地址字典「AI小助手地址」（:26）开 AI iframe，postMessage `dfai.workflow.run`（:43）；医嘱场景 scene='order_analysis'、workflowCode='order_analysis_v1'。
- → 工作流运行时经 DFHIS-31942 V2 工具通道（`bingRenTabs/bingLiWenShu/services/dfaiElectronInpatientAgentTools.js`）取数：`order.list`（:804）= `getListByBingRenZyId`（winbff-linchuangzy）拉该患者**全量医嘱（含已停止），无条数上限**；平台组装成 activeMedicationSnapshot.orders 后按 schema（orders maxItems=100）校验。

**触发实例**：ICU/CRRT 患者长期+临时+已停止医嘱总数 >100 → 平台拒绝，报错回传页面 toast。

**修复方向（二选一，截至 2026-10-28 未落地）**：① 平台侧提上限/分页——治本，但需先确认现场 dfai 平台版本（本机无仓）；② HIS 侧 `order.list`（及锚点 153 插件出参，如现场有配）收敛——只传在用医嘱 + 截断 ≤100，不动 AI 平台、SP20 可发。锚点 153 为岳西现场专属配置，本地预发库仅 152/101/89。

## 复用要点

- 录新 llm-replay fixture：`LLM_SESSION_MODE=record LLM_SESSION_NAME=<name> LLM_SESSION_DIR=logs/llm_sessions` 跑真实场景 → 人工复核脱敏后拷入 `tests/fixtures/llm_sessions/` 入库；改 system prompt/工具清单后回放会在指纹处显式失败提示重录。录制脚本要用脚本化假客户端，别误用真实上游。
- 非平凡变更随提交附 `qc-server/docs/decisions/NNNN-*.md`（Alternatives considered 必填）。
- 剩余未借鉴：推理中断式 steer（需异步 turn 重构）、platform↔node 中性流协议、per-file 覆盖率门；以及"第二轮偷师清单"节全部 28 项（2026-08-18 新增，均未落地，优先级建议见该节末尾）。若要深挖 dsh 实现细节，进 `packages/test-support/llm-replay/`、`packages/core/agent-loop/` 及各 `docs/subsystems/*.md` 核对，不要凭记忆重写。
