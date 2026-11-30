---
name: qc-ai-vte-review-station
description: DFHIS-32963 VTE 多工位开发的第五审查工位（只读总审/质量门）工作法。用于担任工位5 做只读审查、收工对账、Gate 验收报告、下一波派单建议、CSV/台账状态核对、写集越界检查、钉钉完成播报判定时使用；覆盖回报双段制（先发 status 全文再发 worker_done 三句摘要）、完成宣称红线（代码交付≠部署完成、dry-run≠已执行、外部门禁未闭合不可发完成播报）、台账证据双向过期须回核实代码、跨仓契约巡检与合并态审查、门禁登记刷新与巡检/稽核双跑、非生产实执授权与对外发送通道、W75 四档验收基线（REAL_CLOSED/FRONTEND_ONLY/MOCK_ONLY/CONTRACT_ONLY）、目标库推导链与「表存在≠指标可发布」。触发词：工位5、第五审查工位、只读审查、收工对账、派单建议、写集越界、GATE_A_ACCEPTANCE、FINAL_WAVE_AUDIT、EXTERNAL_GATE_REGISTER、check_vte_crossrepo_contract、audit_vte_evidence_claims、vte_gate_patrol、worker_done、钉钉完成播报、门禁巡检、W75 四档验收、REAL_CLOSED、表不存在、目标库推导链、表存在≠指标可发布、可发布性门禁、publishability。
---

# VTE 第五审查工位（只读质量门）工作法

来源：2026-11-09 DFHIS-32963 wave1 连续 19 个派发审查任务实证（本会话 ec2b1219）；2026-11-10 W8-5/W5-5b 收工对账补充「暂存快照对账」节，W13/W14/W15 巡查与合并态审查补充「跨仓契约巡检」「合并态审查」两节，W17-5/W18-5 补充「裁定回执与 P1 校准」节，W20-W34 补充「门禁登记刷新与巡检/稽核双跑」节，W49-5b/W50-5 补充「全量口径分解」「范围外登记与口径跟踪件」「worker_done 降级」三处，W49-4b/W51-4 补充「未落盘契约引用」「分布探针」「门禁巡检器」三处；2026-11-11 W54/W55/W56/W61/W62/W64 CONTROL 补充「对外发送通道」「非生产实执授权」「门验收包基线陈腐」「worktree toplevel 豁免」四处；2026-11-12 W75/W77 补充「W75 四档验收基线」节（四档台账判据、错库推导链、表存在≠指标可发布）。VTE 开发是总控 + 五工位 Orca 并行模式，工位5 只读：不改代码/CSV/测试/migration、不提交、不发布。项目 wave2+ 与 15 个外部门禁未闭合，后续会话大概率继续当工位5，按本方法执行。

## 回报双段制（orca orchestration）

- **错误做法**：把完整结构化报告塞进 worker_done（body 只容三句话，报告会被截丢）；或只留在本会话终端（总工看不到）。
- **正确做法**：先用 `orca orchestration send --from <自己handle> --type status --task-id … --dispatch-id …` 发报告全文拿到 messageId，再发 worker_done 三句摘要（做了什么/发现什么/剩什么）并引用 messageId。派单基线与总工可达路径见项目记忆 `vte-review-station-and-chief-session`（Run 邮箱 run_db5cef656fca，勿直投 UUID）。**验收所需的实跑证据（如测试 0 failed）跑不出来时 outcome 必须=failed 或 escalate，不能 succeeded＋正文写「没跑成」**——2026-11-09 工位1 曾因此被同一任务重派约 35 次（通用纪律见 **orchestration**「worker_done outcome honesty」）。
- **Dispatch 已被总控标记 `completed` 后再补发 worker_done 会降级为 status**：Orca 把消息落成 `type=status`（payload 仍含 taskId/dispatchId/outcome，`read=0`，非 Rejected），任务状态不变。在收工报告「快照后补记」如实登记「补发已降级为 status」，不要重复补发、不要写成 worker_done 已投递（W49-5b 实证）。

## 固定报告结构

每个发现一行五元组：**发现 — 证据路径(file:line) — 严重度 — 建议派单(哪个工位) — 外部阻断**。派单建议每项写：前置状态、独占写集、触发条件、终态证据、失败停止条件。收尾必答「是否可发钉钉完成播报」。

## 完成宣称红线（审查打回判据）

- 代码/文档/测试交付 ≠ 部署完成；migration 交付 ≠ 已执行；DDL 探测 PASS ≠ DBA 批准 ≠ DDL 已执行（三层状态框架详见 **qc-ai-vte-rules**）。
- dry-run 清单 ≠ 清理已执行；QCTEST 造数结果 ≠ 真实患者验证；skip/xfail ≠ 通过；✔（已裁决）≠ 已完成；签字/临床验收未发生 ≠ 门禁闭合。
- 全部外部门禁 0 闭合时，**完成播报判定=不可发**，只可发「阶段进展」口径并禁用「完成/上线/已部署」字样——发完成播报即虚假交付宣称。

## 台账证据双向过期（派单前必重新核代码）

- **错误做法**：转述 CSV/台账状态当现状。CSV 证据列两个方向都会过期。
- **实例（2026-11-09）**：CSV 说 A09「仅缺真实外部证据」，实查 `qc-server/app/core/vte_context.py:94,400` 仍走 `_LICENSE_SQL` 裸 SQL——代码缺口仍在；反过来 CSV 记「未开始」的任务，ORM/schema 可能已落地（`hospital_license.py:34`、`schemas/auth.py:84/110`）。
- **正确做法**：对每个要派单/要验收的任务，grep 当前工作树核实两侧代码再下结论；台账只当线索不当证据。
- **计划文档里的条数同样是会过期的证据**：派单书/执行计划中的「X 条 ☐/✔/◐」必须回 CSV 实测重算，不得沿用上一版文档数字。实证（2026-11-10 W8-4 V3 勘误）：V3 写「55 条 ☐」，CSV 实为 53（☐50+✔3+混波 P0 注明）；修订稿把拆分数写进正文，下一手才不会按单一数字继续传递。

## 统计与越界核对

- 测试统计（如 qc-server 84/10/3、ETL 25/25）必须本机实跑复核，不轻信转述；不同 venv/总控环境收集口径可能分叉（曾出现 scoped 11/18 vs 17/23 双口径），不擅自判「统计造假」，登记 CI 复核项定一。全集枚举教训见 **qc-ai-vte-rules**「统计基线全集枚举」。scoped 口径分叉的根因之一：`qc-server/scripts/run_scoped_regression.py` 的 qc/vte 族是**显式文件清单**（FAMILIES C1…C15b 一族一文件，非目录级 glob）——新测试文件落盘后不手工加族，单跑全绿、scoped 回归却静默不跑（2026-11-10 W35-3 实证：`tests/test_vte_crossrepo_checker.py` 不在 C 族清单，登记「需手工加入 C 族」待办）；核对口径分叉先查这里。
- **「双器全绿 / 全量 N passed」先分解成本单可复跑命令，再决定能不能引用**：把总控给定事实分「本单独立实证」与「未独立复核」两栏；全仓命令本身跑不成绿（站点 venv 缺依赖导致 collection error、域外既有 e2e locator 冲突、他域硬编码绝对路径失败）时，只报定向子集实数，并把这些域外失败单列，禁止用子集 0 failed 概括全量，也禁止把总控事实写成已复核。远端 ref 无法 `git ls-remote` 时同样只登记「按总控事实，未独立复核」（W49-5b：全仓 pytest 9 个 collection errors、`npm run test:e2e` 既有 strict locator、HSZ 全仓 2 个 `/Users/ygd` 绝对路径失败，均非本波用例失败但足以推翻「全绿」）。
- **「全部/均为/一律」必须先跑分布探针（W49-4b 两处返工）**：C12 审查稿曾写「22 条产科规则全部 `auto_mode=B`」，运行时按值分组实为 B=14/A=8；又曾写「中文字段来自 notes」，实测 `gestational_age_weeks` 不存在、中文项来自 `qc_point_name`。凡要写全称判断，先对当前文件跑一次按值计数（jq/正则分组）或逐行 grep，报告写实数与分布；样例命中不能推广成全体。同单另一类错是分项拆分之和 ≠ 总数（补救项写 2+3+2+2+3 实为 12 而总数 10），落盘前做一次加法自检。
- 写集越界检查：`git status`（`--untracked-files=all`）逐文件对照各工位声明写集；他流脏改动（如 source-evidence/evscope2 的 his_qc_*）不算越界但要在报告里点名禁碰。共享 artifacts 目录是所有工位共同写区。并行 worktree 巡查按「实改集==白名单 / ⊆白名单 / 共享面零改动」三判据，不按「两树互不写对方目录」判，细则见 **multi-agent-wave-dispatch** §1。
- **写集白名单按线独立授权**：总控给一条线（如 history 线）扩展的白名单（B24 双签组件）只对该线生效，并行线（workbench）仍按原白名单判，触碰共享组件即 P1；合并态巡查按各线当前口径分别判，不做两线白名单并集后放行（W14 O-2 裁定）。
- 校验脚本优先跑仓库内既有 checker（如 `wave1/check_contract_recon.py`、`wave1/validate_wave1.py`、CSV 结构断言、`git diff --check`），不自造口径。

## 收工快照对账：暂存区 × 回执 × 同窗自洽（2026-11-10 W8-5/W5-5b 实证）

**场景**：波次收工审查，各工位报告交付完成，签字会/冻结会即将召开。

**错误做法**：只按工作区磁盘或回执文本验收——文件在磁盘就记"已备"，本地测试跑过就记"已修复"；不看它是否进入本批次的 git 暂存快照。

**正确做法**：

- **主交付物逐件对 `git status --short` + `git diff --cached --name-only`**：`??`（untracked）或 `AM`（暂存版≠工作区版）＝高危遗漏——批次快照里没有该件，签字材料引用的"已备/已修复"就是库内不存在的证据。实证：K19 三件全 untracked、entrypoint.sh 的 dash 守卫修复只在工作区而暂存版仍是坏版本，三处回执却都宣称已修复。处置二选一：会前原子链补 `git add`（工作区修复版与暂存版必须同一字节），或把材料措辞逐字降级为"工作区已备、批次快照未含"。
- **证据文件先确认"在库"再引用**：`.gitignore` 会静默吞掉模板件（实证 `.env.template` 被 `qc-server/.gitignore:229` 的 `.env.*` 命中）。用 `git ls-files --error-unmatch <path>` 判追踪；未追踪的模板件先 `git add -f` 再引用。修复与验证配方见 **qc-ai-199-preprod**「VTE worker 部署三件套」。另一实例（2026-11-10 W34-3）：`qc-server/.gitignore:186` 的 `test_*.py` 默认忽略一切 `test_*.py` 命名的 pytest 文件（仅 187-193 行少数 `!` 白名单例外）——新测试文件撞上该命名就"pytest 本地全绿但文件不在库"；VTE 测试按仓内惯例命名 `vte_*_test.py` 可直接避开，必须用 `test_*.py` 时按任务指定名 `git add -f` 并在回执披露。
- **派单说「在途」的契约不得按预期文件名引用（W49-4b 返工）**：playbook §五曾直接引用 `E03_INTERCEPT_LEVELS_CONTRACT.md`、`F03_F04_F05_DOCUMENT_SYNC_CONTRACT.md` 及若干 `*.vue` 源文件名，但这些文件在本检出根本不存在（对应契约当波仍在途），12 行引用被迫重写。引用任何文件前先 `git ls-files --error-unmatch <path>` 或 Read 实证；骨架/建议文件名显式标注「骨架建议，非源码文件」，在途项写「在途（未落盘）」，不写进证据引用列。
- **同窗自洽**：签字材料 / 台账镜像（TASK_EXECUTION_EVIDENCE_INDEX）/ TEST_MATRIX / CSV / 校验器必须同属一个暂存快照。同一快照内 CSV 与证据索引对同一项口径矛盾（如 X05 一处"8 passed/合计33"、一处"夹具未生成未跑"），会前必须二选一统一；文档落后测试件一代同样算不自洽。
- **状态迁移逐行核对**：暂存 CSV 与波前基线逐行 diff；本波只允许派单/裁决授权的迁移（如 X01 ☐→☑，授权链写在状态说明列），其余行零迁移。状态列与建议状态列分开核（台账统计口径见 **qc-ai-vte-rules**「台账 CSV 统计口径」：唯一台账 177 行、统计「状态」列、162 行旧清单禁引），证据列刷新不得被当成迁移。
- **sha256 抽检引用件**：台账互引的短前缀按磁盘实算复核；引用 pin 陈旧按 multi-agent-wave-dispatch §8.6 处理——引用方在写集内则同步更新，不在写集内只上报不代改。
- **他流混入按 diff 内容判，不按文件名判**：同名文件曾出现在他流未暂存清单不等于他流（实证 `license_service.py`：+225/-4、62 处 vte 关键词、非 VTE 仅缓存语法行 → 纯 VTE 改动）；逐件看 diff 归属后再放行。
- **本地真实 PG / 一次性容器证据 ≠ 199/生产回执**：可作门禁前置证据，不可据此迁移 CSV 状态或宣称闭环（W5-1 A09 本地 realpg 13 步全 PASS 仍保持 ☐）。
- **低危选择性债如实留痕**：原评估即"可补引/不阻断"的项，复核仍未修时记 FAIL/未修并留复查窗口，不为凑全绿改口径（W8-5 F-7 K21 未引 observation.json）。

**触发条件未发生时的审查姿势（P1 kickoff 实证）**：要审的仓/首 PR/签字尚未出现时，不假装完成审查，也不空转等待；做预防性巡查（冻结边界 grep、写集归属、词表逐字符、CSV 迁移合规），并在报告登记"触发时复审义务"（首个 PR 出现、门签字落地后按同一单复审）。

**写集越界交付**：文件头自标归属只证明意图，不证明授权；越界交付（如任务书写"不含 tests/"却交了 tests/）只登记待确认，处置规则见 **multi-agent-wave-dispatch** §1「写集是字面授权」（W5-1 O-1）。

**审查报告自身落盘**：写集仅本报告；落盘即 `git add` 本文件（不 commit），防共享工作区同步/清理抹除（W8-5 首版曾被抹除后重写）。

## 范围外登记与口径跟踪件（W50-5 实证）

**场景**：把「当前版本不做」的条目或产品未答问题收口成可验收/可跟踪的登记件，不实现功能、不改 CSV/门表。

- **范围外登记终版**：每条写四要素——不做什么、为什么（引 CSV/裁决/门表原句）、验收边界（给验收单可直接引用的一句话）、谁负责另派（责任方+触发条件）；另列验收边界声明、另派路径、签字栏（全空=未裁决）。判定拆两条：登记件本身可关闭；对应功能项仍需继续（CSV 保持 ☐、不计 15 门、**不播报完成**）。范围外记录≠完成，签字空白不得写「已裁决」。
- **口径/产品答复跟踪表**：状态字典只三值「未发/已发未回/已回」；「模板在盘/申请包在盘」≠ 已发，必须有发送批次+发送人+日期+回执引用才记已发；**默认只登记不发送，但派单授权发送时工位5 可自己实发**（W54 实证，见下节）；推荐选项≠产品答复；关闭条件=全部已回，或产品书面范围外裁决+范围外记录（与 K25 同口径）。期望时点只锚签字会议程/派单前，不编造日期。
- **在途件与快照后补记**：在途交付物未落盘时，用有超时的文件监视取「0 事件」作为「未交付」证据，不按 `dispatched` 状态或口头承诺验收；以某时刻快照写的对账报告，正文保留快照判定，最终校验时新到的 worker_done/任务状态变化追加「快照后补记」节，不回改原表（W49-5b §6 先例）。

## 跨仓契约巡检（W15-3/W16-3 实证）

**场景**：验收 df-web-vte 各 worktree 的 mock/DTO 与 `docs/spec/04-contracts.md`、`wave1/B23_DISPLAY_CONTRACT.md`、`SCALE_ITEM_SCHEMA.md` 的字段/词表一致性；合并前或收工前做只读巡检。

- **工具**：`qc-server/scripts/check_vte_crossrepo_contract.py`（只读、可重复；默认扫 df-web-vte 主检出 + `~/orca/workspaces` 下各 worktree 与显示层；退出码 0=零漂移、1=有漂移、2=巡检基础设施错误——2 先修源文件/解析再重跑，不得记成漂移或 PASS）。**退出码必须在重定向后立刻取 `$?`**：`cmd 2>&1 | tail -1` 拿到的是 tail 的 0，W29 曾因此把 `drift=1` 记成 `exit 0`；正确姿势 `cmd > /tmp/x.log 2>&1; rc=$?; tail -1 /tmp/x.log`，并同时解析 `drift=N`，两者都绿才 PASS。
- **`--report` 是全量重生成，不会保留人工附录**：W20-3/W21-3 连续两轮复跑都冲掉 W17-3 的「快照谱系 + 附录 A」，只能重补。**错误做法**：看到 `REPORT_WRITTEN` 与 ZERO-DRIFT 就把报告视为完整交付。**正确做法**：运行前先 Read 并保存人工段落；生成后按本次实测更新并回补快照谱系/历史漂移附录，核对这些锚点仍在再 `git add`。后续改工具时优先把机器生成主体与人工 addendum 拆成两个文件，消除这类重复返工（2026-11-10 W20-3/W21-3 实证）。
- **判读四类 DRIFT**：①契约键缺失/变体键（`scaleVersion` vs `version`、`documentVersion`、`objectType`）；②越出冻结枚举（`riskCode` 只 high/mid/low；未知/未评估写 null+completeness，禁止 `unknown`/`QCTEST-RISK-*` 占位字符串；`answerState` 四值、`sourceKind` 三值）；③跨 worktree 同名 mock 逐字节分叉（先对齐再合并，但**先判祖先关系**：同仓主检出与 worktree 持不同 HEAD 时，一方 HEAD 是另一方祖先＝在途切片，记 NOTE 不算 DRIFT，互不为祖先才是真分叉——2026-11-10 快照 #5→#6 实证，该判定把「在途切片分叉」从 DRIFT 类摘除后工件归零）；④`ItemAnswer` 缺「项目文字/选项/分值快照」字段（P2 明细/打印前补，不阻塞当前显示）。
- **「在途切片 NOTE 豁免」硬条件是 `len(repos)==1`（同一 `git rev-parse --show-toplevel`），不是单纯祖先关系（W64-UI-CONTROL 2026-11-11 实证）**：主检出 `/Users/jianzhu/workspace/yunxiao/DFHIS-32963/code/df-web-vte`（HEAD `c2bea99`）与 orca worktree `~/orca/workspaces/df-web-vte/vte-b-workbench-p1`（HEAD `2f61f54`，是 `c2bea99` 的下游）各持一份 `src/adapters/*.mock.mjs`——`2f61f54` 本是 `c2bea99` 的后代，按理在途切片；但两 worktree 的 toplevel 不同，`len(repos)==2` 直接落到 DRIFT 分支（脚本 :893–917），与祖先判定无关。处置不是改检查器豁免口径，而是由前端属主把主检出 fast-forward 到 worktree tip（或反过来把 worktree 合入主检出），使两份文件字节一致后再复跑取 ZERO-DRIFT；qc-ai 侧不代改对方仓，回执如实登记「前端 worktree 对齐缺口，台账侧无需再改」。
- **边界**：PASS 只证明字段/词表静态形状，不证明真实链路、联调或 UI 渲染。每次运行重新枚举现场并写明运行时刻（「按末次运行态登记」）——两次运行之间他工位会落新文件，不缓存首次清单（W15-3 首跑后 workbench 新落 `history.mock.mjs`）。
- **修复归属**：mock/DTO 归 df-web-vte 各 worktree 属主，显示层归 df-web-zhuyuan* 实施工位；qc-ai 侧只读，不代改对方仓。
- **drift 命中先核检查器谓词是否陈旧，再发 ask / 定性对方缺陷（W33-3 实证）**：产品代码重构（如对象字面量改 `const` 赋值 + shorthand）会让检查器的行形态谓词陈旧、把正常实现误报成 DRIFT（初判「hsz fromVteSystem 缺语义」实为三条语义全在，检查器只认旧写法）。处置顺序：①对被点名的产品文件**逐行独立复核**（非照抄检查器初判），确认语义是否真缺；②确认是检查器陈旧时，不发 ask、不改对方仓一行；③修检查器把谓词改成「不依赖单一行形态」的语义比对（同时接受各合法写法），脚本注释标注兼容；④修完在 /tmp 副本做**负例自测**——把副本里的真值改成假值，检查器必须抓到 DRIFT（NEGATIVE_OK），证明修的没放水；伪场地用后即删，真实仓全程不触碰；⑤修复前后各跑一轮留两轮向量（修复前 exit1/drift1 → 修复后 exit0/drift0），如实登记「检查器缺陷」而非「产品漂移」。

## 门禁登记刷新与巡检/稽核双跑（W20-W34 实证）

**场景**：波次收工后刷新 `wave1/EXTERNAL_GATE_REGISTER.md`（15 门：G-B×7/G-C×3/G-D×5，闭合状态 0/15），并复跑巡检器/稽核器取当前向量。

- **门表只刷「当前证据」，不刷闭合状态**：派单通常只授权「门表 + 本单 CLOSEOUT」两个写集。只改证据列/表后注记，闭合状态保持 0/15；下游就绪证据必须写明「不改变本门 199/演练缺失事实」。在途件标「在途（未落盘）」并写落盘后核点；落盘后改为「已落盘挂链」+ commit/sha/测试实数（W21-5→W22-5：G-C/G-D 两处「编制中」在 W21-1/W21-4 落盘后改为已落盘挂链）。
- **门表 sha 全量对齐**：`grep` 出门表所有旧 sha 句，逐条替换为 `git ls-remote origin refs/heads/<branch>` 实证的最新 tip；报告 diff 行数与「状态行零改动」，保留历史锚点，不删旧证据句（W31-5：diff 11/7、状态行 0 改动）。
- **逐门/☑行体检**：逐门核「索引行 + 载体文件 + 断言数」三件；☑ 行按全量三查（W30-5：24 行 24/0/0）。只登记不改证据归属。
- **巡检器取数姿势**：`check_vte_crossrepo_contract.py` 输出 `rows/pass/note/drift`。取 RC 必须 `cmd > /tmp/x.log 2>&1; rc=$?`（在重定向后立刻取 `$?`），**不要 `cmd | tail -1` 后取 `$?`**（那是 tail 的 0；W29 曾把 `drift=1` 记成 `exit 0`）。同时解析 `drift=N`：`drift>0` 一律 DRIFT-FOUND，即使 rc=0 也要查；rc 与 drift 都绿才 PASS。
- **drift 先归因再定性**：W29 drift=1 是 hsz `fromVteSystem` 面（W25-3 新增检查面）而非代码漂移。先读 drift 行定位面/属主/文件，再写「已知/待修/责任工位」，不把 exit 0 当零漂移。
- **15 门可重复巡检器 `qc-server/scripts/vte_gate_patrol.py`（W51-4 新增）**：只读解析 `EXTERNAL_GATE_REGISTER.md`，逐门输出四件事——状态（已开/未开）、证据新鲜度（最近 sha256+时间+`NEW|STALE|MISSING`）、开门第一步是否可执行（带命中规则名）、阻塞类型（`BLOCKED_BY_*`）。参数 `--json` / `--out` / `--baseline`（与上版 JSON 比门状态漂移，落 `changes`）/ `--as-of`（固定巡检基准日）/ `--stale-days`（默认 7）。退出码：0 正常、1 登记册或基线缺失/解析为空、2 有未开门（`--fail-on-blocked`）、3 有陈旧证据（`--fail-on-stale`）、4 有缺失材料（`--fail-on-missing`）；照旧在重定向后立刻取 `$?`。口径要点：闭合只认门表「当前状态」的闭合措辞且不含 `未/阻断/待/缺/暂`，dry-run/QCTEST/skip-xfail/✔ 一律不算已开；**材料缺失只算 `artifacts|qc-server|medqc-etl|wave1/` 前缀的未解析引用**，他仓文件名/表名/行号记 `unresolved` 不计缺失（否则日报虚报缺件）；新鲜度优先 `git log -1 --format=%cI`，无提交才用 mtime（检出/拷贝会重置 mtime）；「第一步可执行 ≠ 门已开」，日报必须分列（W51-4 实跑：15/15 门齐、已开 0、可执行 3）。
- **稽核器**：`qc-server/scripts/audit_vte_evidence_claims.py`（`--json` 机读；exit 0 仅当无 FAIL）。输出 PASS/FAIL/SKIP 与逐条 FAIL；典型 FAIL＝文档步数 26 vs 实测 28（A1.3）、远端 tip sha 陈旧（C2）。未清零时按「未清零原因+责任工位+预期时点」如实写，禁止写「已完成」；双跑 exit code 与标准三校验（validate_wave1/check_contract_recon/git diff --check）分开记（W32-5/W33-5）。
- **稽核器自身不得硬编码被核数值（W32-1/W34-1 两轮返工）**：W29-1 首版把「文档声称 26 步」写死在 A1.3、把 `claimed='49f98810'` 写死在 C2，文档属主一更新就假 FAIL。正确：步数/PASS/N/A 三元组从 TEST_MATRIX 的 X08-CHAIN 行正则解析，固定提交 sha 从 TEST_MATRIX、两仓当前 feature=RC sha 从 `CSV_STATUS_MIGRATION_W26.md` §7/时点链解析；解析失败→FAIL/SKIP 并打印原文行，不放宽成 PASS。**发现一处硬编码后必须全脚本扫一遍**（`grep -E '[0-9a-f]{7,40}'` 与固定计数），一次清完——W32-1 只修 A1.3、W34-1 才被要求补扫 C2 与其余 sha，属二次返工。多仓 sha 比对接受 origin ref/本地 checkout HEAD/历史祖先（祖先=SKIP，不算 FAIL）；文档仍写 26 而证据 28 时，稽核器应 FAIL 并写「文档待更正」，由文档属主改，不靠放宽变绿。
- **先复跑再改档**：收到「已清零/已修复」表述，先自己双跑取当前向量再改报告（W34-5 复跑 `278/250/28/0` 才把 W33 §B 的未清零改为清零；稽核器仍 exit 1 则继续如实登记）。
- **他单暂存件的空白/失败按原文登记**：`git diff --cached --check` 报的 trailing whitespace 若属他单暂存件（如 W22-1/W23-1 的 `migration_apply.log`），只在 CLOSEOUT 校验节原文登记，不代改、不判本单失败（W23-5/W25-5 先例）。

## 合并态审查（W14 合并态，W15-5 实证）

**场景**：集成 worktree 已合入部分线（如 history-only），要判合并态是否可收。

- **错误做法**：拿任务书针对全部线的 V-1~V-7 直接判 PASS；或把未合入线的实现缺失当缺陷。
- **正确做法**：先实查 HEAD / merge parents，确认哪条线已合；已合线判据按实测 PASS；未合线相关判据只能 `◐ PARTIAL` 或 `NOT-PROVABLE`，并登记**后合方复验义务**——后合线合入后由同一工位复跑全清单（双入口渲染、写集并集等式、构建 chunk 体量尤其）。
- **配套判据**：`git status --porcelain` 0 行（build 只写 gitignored `dist/`，跑后复核）；`git branch -vv` 无 upstream = 未 push（本地提交≠已推送）；已 push 只是事实不是缺陷，先核操作者与授权（见下节）；路由壳是否指向真实组件单独核（Placeholder 零引用）。
- **远端引用与内容等价**：本地 `git branch -a` 看不到目标分支，先排除 remote-tracking 未 fetch——用 `git ls-remote origin refs/heads/<branch>` 只读实证分支存在性与 commit（FINAL_PLAN_CLOSEOUT_V6 D-V6-1：feature 分支实际与 RC 同 commit，曾因未 fetch 误判）；cherry-pick/RC 同步会重写 hash，内容等价用 `git patch-id --stable` 逐笔比对（W15B：`1cafe11c`/`1cee3f42` 与旧值双 IDENTICAL），不能只比 commit message。
- **结论措辞**：只能写「history 线在案全绿」这类限定语，不能写成「集成完成」；未合线、渲染层无浏览器证据、仍为占位壳的 chunk 都要在结论中列明。

## 裁定回执与 P1 校准（W17-5/W18-5 实证）

**场景**：巡回发现登记白名单外的新文件、worktree 被清理、远端出现未通知的 push、共享检出有先于本轮工作的脏文件。

- **白名单外文件先问授权，不直接判 P1**：文件不在工位5登记白名单、但在派单原文授权面/总控变更集里时，按「待总控确认授权原文」登记（O-2 先例）；确认后写入报告「裁定落档」，并把累计裁定整理成自包含的「口径 vN」（哪条线、哪些文件、依据哪次裁定），后续巡查引用 vN，禁止把并行线白名单并集后放行。W17-5：B15/B19 三件（`ScoreBand.vue`/`ScoreReminderCard.vue`/`scoring.mjs`）经总控确认授权（实证在 `c424d6c`/`26783f6`）后补入 workbench 面白名单。
- **worktree 生命周期 ≠ 内容丢失**：审查对象可能被总控按用户「一个需求一个分支、别搞乱七八糟分支」指示主动清理。worktree 消失不要直接判 P1「审计可追溯性」；先核 canonical HEAD 与 origin 同一 commit、ahead/behind=0，内容等价即以 canonical HEAD 为 durable 审计锚点，生命周期状态无需回写（W18-5 F-1 回执）。
- **未通知的 push 先查操作者与授权**：remote reflog 出现新 push 时先核时间/操作者，并向总控要授权来源；授权证据到位前只写「待裁定/需操作者回执」，不判 P1。W18-5 F-2：总控按用户「光合并不行啊，还得推送」执行 fast-forward `89a4495..26783f6`，reflog 与回执吻合。
- **共享检出脏文件按归属排除**：先确认是否先于本轮工作、是否在变更集内；不在变更集且总控裁定属他流在途的，登记为「巡查排除项」，不纳入 VTE 写集、不代改、不判越界。W17-5：`docs/sql/06-doctor-patient-vte-menu.sql` M + `__pycache__/` 归主壳患者菜单既有流。
- **P1 回执的闭合写法**：总控给出授权/操作者/时间证据后，在报告原发现旁加附注或新增 addendum 回填（保留原发现，不静默改判/删除），`git add` 报告并按 dispatch 回执；不阻断的构建 warning 只登记（W18-5 F-3 13 条 warning 不阻断）。

## 跨系统交付契约：单一生产者与契约自测（W54-INTEGRATION 返工实证）

**场景**：起草/审查 qc-ai 与外部系统（HIS BFF、VTE 前端、外部护理/医嘱系统）之间的交付契约文档（如 `F07_CONTRACT.md`）。

- **一条契约只写唯一 producer**：双生产者（如契约同时允许 qc-ai 服务端与前端各自直接 POST 外系统）会产生重复投递与 operationId 归属争议。定稿形态＝qc-ai outbox 持有 operationId 并作为唯一 producer 投递；前端只经 K15/BFF 提交触发，前端适配层至多 replay 同一份 outbox 记录，不得独立构造 POST。
- **契约内嵌样例必须机器可验**：样例 contentHash/签名等字段用 `printf`/`len` 实测长度与字符集（sha256 必须恰好 64 位小写 hex）；契约文档随附一条自测断言（校验样例字段格式/词表），防止文档里的假样例被当实现依据。
- **协同方评审会以 `type=status` 消息在任务中途到达**：收信别只等 worker_done 回合；对 mid-task status 评审按裁决改契约（本单即 F07 双生产者→单生产者＋64 位 hash 修复）。

## 对外发送通道与实发登记（W54 实证）

**场景**：派单授权工位5 把 15 项外部请求（DEC-01/02/03、L02/L08/L13/L15③、F08/G06、K25、X10、J03/J04/J07 样例、≥30 例回放、U-5）推给外部方。此前口径是「工位只登记不发送」；W54 起工位5 自己实发并登记回执。

- **双通道**：云效工作项评论（DFHIS-32963 工作项 id `860556298e419707c45e57ae51`，MARKDOWN 正文，接口返回 commentId 回填）＋钉钉群「东昉HIS智能体技术问答」自定义机器人 webhook（errcode=0 即送达凭据，无 messageId 概念；`isAtAll=false`，无手机号不 @ 人）。
- **一条汇总覆盖多项**：不必逐请求单发——一条云效评论 + 一条钉钉消息覆盖 EXT-01~15 全部请求，登记表逐行写「见实发块」，实发块统一落 commentId/messageId/发送时间/收件方/覆盖范围。
- **已发 ≠ 已回**：发送后状态=「已发未回」，回执引用列只在真实回复落地后回填；0/N 回收就如实写 0/N。
- **正文红线**：不含口令/连接串/token/证书/网关签名密钥，不含真实患者标识，不含内网地址细节。
- 登记载体：`wave1/W54_SEND_LOG_<date>.md` 分「通道表 / 发送登记 / 实发块 / 回执登记 / 边界声明」五节。

## 非生产实执授权（W54 裁决记录）

**场景**：15 门外部门禁 0/15 未开，但用户口头授权「不要停在等门打开」，要求在 152 开发 / HIS 199 预发 / qc-ai 3199 预生产真实执行 DDL/DML（A04 两表 + A07 菜单）。

- **授权链写法**：任务书原文引用用户授权句 + 裁决文（`W54_DBA_EXECUTION_DECISION.md`）显式声明「是测试/预发执行依据，不代签 DEC-01/产品终名」；生产 8001/3002 仍是红线。
- **执行 ≠ 门禁闭合 ≠ CSV 迁移**：152 上 A04/A07 已真实落库（apply OK、verify present 90/90、X-01/02 实阻断），G-B7/G-C1 仍记未开，台账状态不动，完成播报判定不变。2026-11-11 起 199 预发同款落库并 present/absent/final 各 90/90 全绿，但门表仍 0/15、CSV 状态仍不动——**执行范围扩大不改变完成播报判定**。
- **验证链必须闭环**：apply → verify present → rollback → verify absent → reapply → verify final 六步留全日志；152 实测在最后一步翻车（M-01~M-11 菜单活性行 11 项 fail）——**软删（zuofeibz=1）+ reapply 的复活路径演练未覆盖过**，reapply 的 UPDATE 按 key 命中但活性列没回到 0，属真实的 apply-pack 幂等缺口。教训：验收「最终目标态」必须跑到 verify final 全绿才算闭环，rollback/reapply 链要在一次性容器里把「作废→重灌」这一步也演练过再授权实执。
- **幂等缺口已修，但规则要记住（2026-11-11）**：`A07_MENU_FINAL_W52.sql` 的 gy_gongneng/gy_caidan 两个 UPDATE 已追加 `zuofeibz = 0`（文件头 W54 修订），152 与 199 双环境六步链 present/absent/final 各 90/90 全绿（A04 幂等重建、A07 复位活性；199 首次 apply 即落修订版）。**通用规则：回滚用软删（zuofeibz=1）的注册表，re-apply 脚本必须在 UPDATE 里复位活性列**——`INSERT…WHERE NOT EXISTS` 遇行存在即跳过，只靠 UPDATE 命中 key 而不复位活性，行会静默停在停用态；re-apply 时 `UPDATE 0` 是幂等 no-op 属正常，判据看 verify final 的活性行数，不看 UPDATE 影响行数。回执 `artifacts/vte-a04a07-prodapply-20261111/EXECUTION_RECEIPT.md`。
- **通道**：152 走本机 psycopg2 直连（`df_zhushuju` 账号在 `df_yiliaogl` 和 `df_zhushuju` 两 schema 都有 CREATE，单账号可落 A04+A07）；199 经 hermes-prod→1.54→docker exec（`q199w.sh`，写账号 df_zhushuju；只读版 `q199.sh` 用 df_waibujk，改数据只能用 w 版）；3199 同通道。勿把密码写进回执/日志。

## 门验收包是固定基线快照，放行/部分放行后必陈腐（W54→W60 实证）

**场景**：`wave1/gate-packs/<门>/{README.md,verify.sh}` 在 W51-1 一次写定「门未开（0/15）」基线断言与材料清单；之后各工位持续在真实环境执行（W54 起授权实执），门表逐门改状态，但包文件无人授权改写。

- **错误做法**：放行/部分放行后还拿包当权威——`verify.sh` 的「门未开基线断言」必然误报 FAIL（门表口径串变了）；只查文件存在性的 `have` 还会把「内容已被取代」的材料当 PASS。
- **实证（2026-11-11 末盘）**：W54/W55 后 A07 定稿 SQL 从 `A07_MENU_SQL_W48.sql` 演进为 `A07_MENU_FINAL_W52.sql`（UPDATE 补 `zuofeibz=0` 复活列），G-B7 `verify.sh` 仍对 W48 底稿断言「3 条 ON CONFLICT」——定稿已改 `INSERT…WHERE NOT EXISTS` 幂等口径；G-B2/G-B3 的「迁移未执行/SKIPPED-PG×3」与「K26 未执行」基线在 W54/W56 实执后同样陈腐。
- **正确做法**：门包材料一律用「固化文件名 + 预期口径」双键验证；建包时把「放行后本包基线断言将失效」写进 README（G-B1 已有「若属实须由工位5 复核门表」先例）；每次门状态变更后在门表登记「对应验收包基线已陈腐」，由工位5 复核门表而不是改包迁就实况。verify.sh 只读断言永真前先想清楚：断言的是「文件在」还是「内容仍是当时的口径」。

## W75 四档验收基线（177 行台账统一口径，2026-11-12）

**场景**：多工位长期把「前端切片 + mock/契约 + 单测全绿 + ✔ 决策」写成 ☑；W77 又在同机另一 PG 组查库后误报「vte_* 表不存在/ETL 未部署」，被总控按服务容器 env 推导链纠正。审计、派单、完成播报必须先给每一行定档，不能沿用标题或台账状态列。

- **错误做法**：把终端口述、会议纪要、无 sha 的「已推」、☑、测试通过或代码存在当作完成；凭环境名/端口映射或 `docker ps | grep postgres | head -1` 猜目标库；以「表已存在」给指标项升 REAL_CLOSED。
- **正确做法**：以 `artifacts/vte-acceptance-w75/ACCEPTANCE_RUBRIC.md` 为统一口径，每行只落一档并写出证据路径、阻塞与责任方：
  - `REAL_CLOSED`：真实对象端到端读写，证据=命令+真实输出+落盘 sha/路径，且产出被上下游消费；涉库证据必须附目标库推导链（服务容器 → `DB_NAME`/`DB_HOST` → 网络别名/容器名 → PG 容器 → 库/schema）与复现命令。
  - `FRONTEND_ONLY`：前端真发布，但后端 adapter `INTEGRATION-PENDING`/mock、返回非业务载荷或写链未闭合。
  - `MOCK_ONLY`：mock/stub/夹具/合成冒烟/契约测试/QCTEST，以及 15 条 ✔ 决策行；合成证据封顶此档，不计完成。
  - `CONTRACT_ONLY`：契约/DDL/文档/签字申请/测试骨架；`available=false`/`source_unavailable` 的 fail-closed 骨架也属此档，不是指标落地。
- **强制判据**：单测/契约测试/冒烟不能越过 MOCK_ONLY 或 CONTRACT_ONLY；前端+mock 不闭环；并发中态写「待总控统一提交后复核」，不直接定档扣分；端点类还要回读 FastAPI 路由已挂进 `api_router`（W72 `vte_metrics` 漏挂由 `e35dce72` 修复），测试文件须真实进入 HEAD 才可引用「pytest 全绿」。
- **「表不存在」结论的前置条件**：环境拓扑与正确推导链只维护在 **qc-ai-199-preprod**「3199 qc-server 实连 PG 的判定法」；验收报告必须引用该链（服务容器 → `DB_NAME`/`DB_HOST` → PG 容器）并附 `to_regclass`/SELECT 复现输出，缺任一项结论不成立、不得引用。W77 初版在另一 PG 组误报「VTE 落地表不存在」已被总控纠正，证据：`artifacts/vte-acceptance-w75/W77_TOTALCONTROL_READBACK_CORRECTION.md`。
- **表存在 ≠ 指标可发布**：指标行升 REAL_CLOSED 还须数据档位正确（非 QCTEST）、样本量达到发布门槛、结局/治疗侧数据源存在。W75 实测目标库 9 张 `medqc.vte_*` 表已在，但真实评估仅 1 例 vs 分母 `inpatient_info_patient` 3242 人次，结局侧 9 张表无建表脚本，11 项 CORE 指标 0 项可发布；H09–H12 维持 CONTRACT_ONLY，不得因「表在」升级。证据：`artifacts/vte-acceptance-w75/H12_REAL_DATA_STATUS.md`。
- **复算与台账处置**：跑 `scripts/vte_acceptance/audit_ledger.py`、`replay_h12.py`、`target_db_readback.py` 后逐行复算；W75 快照为 REAL_CLOSED 20/177、FRONTEND_ONLY 29、MOCK_ONLY 25、CONTRACT_ONLY 103，台账 ☑43 中 23 条未达 REAL_CLOSED、建议回拨 ◐。`LEDGER_AUDIT_v1.csv`/`NOT_DONE_RANKED.md` 是当时快照，后续验收必须重跑，不得把旧数字当现状。

### 可发布性门禁：比率类结果先过代码门禁（2026-11-12 W81 策略）

「样本量不足不得发布」已从约定变成代码强制：`qc-server/app/services/vte_metric_publishability.py` 的 `evaluate_publishability(...)` 纯函数（输入分子/分母/待核查数/来源状态/字典状态/阈值，输出 `publishable` + `publishBlockers` + `publishabilityVersion` + 实际阈值 + 待核查比例）；指标服务在返回数值率之前必须先过门禁。策略文档 `artifacts/vte-metrics-spec/PUBLISHABILITY_POLICY.md`（W81 工位原版在共享 master 检出被并发回滚抹除，现版由总控按代码实测重建）。

- **阻断码（稳定枚举）**：`SOURCE_UNBUILT` / `SOURCE_UNAVAILABLE` / `DICT_NOT_FROZEN` / `SAMPLE_TOO_SMALL` / `NUMERATOR_TOO_SMALL` / `PENDING_REVIEW_RATIO_HIGH` / `COUNTS_UNAVAILABLE` / `INVALID_COUNTS`。
- **阈值不写死在函数体**：来自模块常量＋环境变量 `VTE_METRIC_MIN_DENOMINATOR`(30) / `VTE_METRIC_MIN_NUMERATOR`(5) / `VTE_METRIC_MAX_PENDING_REVIEW_RATIO`(0.2)，每请求 `from_environment()` 读取；非法值抛 `ValueError` → 500 `VTE_METRIC_PUBLISHABILITY_CONFIG_INVALID`，fail-closed 不静默换口径；待核查占比恰等于上限不阻断，超过才阻断。
- **不可发布时**：`available=false`、`rate`/`ratePercent` 为 null，但**计数必须保留供审计**——连计数一起抹掉等于销毁证据。
- **科室维度逐科室单独判定**，**不允许用全院样本量给小科室背书**；科室空/未知单列 `UNKNOWN_DEPARTMENT` 组，不丢弃、不并入其它科室。
- 字典未冻结（X10-PRE-FREEZE）时一切指标 `DICT_NOT_FROZEN`；门禁不改指南口径（分子/分母定义见 `vte_indicator_dict.v1.json`），只回答「这个数现在能不能发布」。
- **审查判据**：台账里任何「指标可发布」宣称都要能引用 `publishable=true` 且 blockers 为空的响应；否则按 W75 四档降档（`available=false` 的 fail-closed 骨架属 CONTRACT_ONLY），不得因「表在」升级。当前真实库状态：分子 1 / 分母 3242 → 不可发布。实现已在仓内，部署/上线状态以发布回执为准。

## 只读复审的资源纪律

- **错误做法**：为复核全量 Read 大文件（契约文档、整份 CSV、大报告）。
- **正确做法**：Grep 定位 + file:line 抽查关键段落；总工在派单里明确「不要全量加载大文件」时严格执行，报告直接在终端输出结构化结论。

## 交叉引用

- VTE 领域口径与防伪绿测试铁律 → **qc-ai-vte-rules**；199 环境操作 → **qc-ai-199-preprod**；orca 命令细节 → **orchestration**。
- 只读探针产出（K28/K26/X15 回执）一律带「PASS≠DDL≠已生效」红线声明与脱敏 JSON 证据，放 `artifacts/vte-dev-plan-20261109/wave1/`。
