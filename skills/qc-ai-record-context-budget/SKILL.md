---
name: qc-ai-record-context-budget
description: 病历生成（record generation）prompt 上下文组成、截断口径与预算判据，以及"正文为空只有标题＋病历生成中断"的排障（2026-11-06 根治已落地：修复后若后端日志"病历生成成功"但页面仍弹"生成中断"，问题已移到前端结果映射阶段，勿再回头查预算）。评估"病历生成丢了多少依据"或能否换小上下文模型（千问 2.5 70B / 30K / qwen 语境窗口）时使用；含调 LOCAL_LLM_MAX_TOKENS、DEFAULT_MAX_TOKENS、做上下文预算器的落点。触发词：病历生成中断、只有标题、病程记录生成失败、病历生成上下文、prompt 长度、丢依据、30K、千问、小上下文模型、token 预算、max_tokens 下调、上下文预算器、来源二次注入、生成成功但页面中断。
---

# 病历生成上下文与预算口径（qc-ai）

来源：2026-11-06 会话考古（用户评估"千问 2.5 70B 30K 能不能用"），以下数值均为当日 qc-ai 仓代码实证，改代码后按锚点复核。

## 两条生成链路

| 链路 | 主文件 | payload 特点 |
|---|---|---|
| 住院病历生成 | `qc-server/app/services/medical_record_generation_service.py` | 摘要化数据 + HIS 模板字段 + 模板自带提示词/节点说明 |
| 门诊语音病历 | `qc-server/app/services/outpatient_emr_generation_service.py` | ASR 转写全文 + 前端补充 + 固定 JSON 输出协议，较轻 |

## 住院链路组成与截断（防"以为已经全量"的错误假设）

数据先经摘要层 `ai_record_template_data_fetcher.py` 再拼入 prompt：

- 单来源最多 20 行（`MAX_ROWS_PER_SOURCE=20`，`ai_record_template_data_fetcher.py:53`），**单字段最多 4000 字符**（`MAX_TEXT_LENGTH=4000`，同文件 `:54,91-95`）。
- 查询按 `MAX_ROWS_PER_SOURCE+1` 拉取再取前 20 条并记 `rows_truncated`（`:263-271`）。

历史文书 fetch 常量在 `medical_record_generation_service.py:68-73`：医嘱 20 / 检查报告 10 / 检验报告 10 / 病历记录 5 / 手术 10 / 检验子项 20。但**真正拼进 prompt 的比这更少**：检查报告只取最近 3 条、结论每条约 80 字（`:1089,1101-1111`）；主要医嘱取前 5（`:1118`）；入院记录结构化解析失败时原文兜底截 4000 字符（`:1039-1040`）。

## 关键风险：模板来源二次注入 + 无总预算

- 模板配置的数据来源会把原始病历/医嘱/检查/检验原文**再次**拼入 prompt。单来源上界 `20 行 × 4000 字符 ≈ 80000 字符`；启用多个"病历文书"来源时 prompt 可达数万字符以上。
- 整条链路**没有 prompt 级总长度截断或按优先级压缩**。发送前的 `cap_max_tokens_for_context`（`llm_service.py:139-166`）只砍输出：估算 = max(字符数, 字符数×2/3)（中文按悲观 1 字符≈1 token），`reserve = max(1024, limit/32)`；可用空间不足时**直接把 `max_tokens` 置 1** 并告警——输入内容不会被裁剪，只会生成不完整。症状端表现见下文「排障速查」。
- 门诊语音链路同样无总预算，长转写会触顶。

## 排障速查：正文为空只有标题＋「病历生成中断」（2026-11-06 实证，修复前状态；根治见下节）

场景：住院病历生成只产出标题（如"日常病程记录"），正文空，右下角"病历生成中断，请重新生成"。根因就是上面"关键风险"的 1-token 输出被流式门槛再兜一道：

1. `cap_max_tokens_for_context` 可用空间 <1 → `max_tokens=1`（`llm_service.py:156-166`）。
2. 流式通道要求 `finish_reason == "stop"`，否则抛错（`llm_service.py:538-540`），再统一改口"模型流式生成失败或输出未完整结束"且**错误详情已隐藏**（`:550-553`）。
3. 服务端 SSE 把异常固定转成 `event: error`（文案"病历生成失败，请重试或联系管理员"）：`medical_record_generation.py:288-299`。
4. 客户端**丢弃服务端 message**，所有 error 一律渲染成"病历生成中断"：`code-qc-client-vue3/medical_record_stream.js:45`。标题 delta 是报错前的最后输出，"能看见 ≠ 成功"。

判别三步（这症状看着像模板缺失/未授权/模型坏了，先别往那边查；**先取 3199 调用元数据再下根因结论——2026-11-06 实证：靠截图推测先后给出"来源太多压预算→来源太少不可生成→缺当前医嘱检验"三轮错误假设，全被用户追加截图证伪，最终 completion_tokens=15 一个字段定案**）：

- 其他文书（入院/出院）能否正常生成？能 → 通用链路、模型、授权正常，收窄到**该模板的数据源配置**（实证"日常病程记录"模板 14 项来源全选，历史文书原文整段二次注入）。
- 客户端 api-logs 只能证明模板配置与授权 ENABLED 正常；**根因不在客户端日志里**（`~/Library/Application Support/qc-client-vue3/api-logs/<日期>.log`，路径详见相邻技能 `qc-ai-desktop-client`）。
- 找服务端留痕：`settings.LOG_FILE` 同目录 `ai-call-records/metadata.json`，budget 字段 `promptChars / requestedMaxTokens / effectiveMaxTokens`（`his_qc_inference_context.py:144-149` 写入；`effectiveMaxTokens=1` 且 promptChars 数万即命中）。发线请求按公式 `effectiveMaxTokens == max(1, min(requested, contextWindow − promptChars − reserve))` 复核（`his_qc_inference_context.py:192`），不符直接拒发 `HIS_QC_INFERENCE_WIRE_MISMATCH`（`:210-214`）。

现场规避（修复前口径，保留备查）：让用户取消"入院记录/出院记录"等历史文书来源，只留患者基本信息、诊断、当前医嘱、检查/检验结果。另：本地回归测试用 `qc-server/.venv-test/bin/python -m pytest`（含 pdfplumber==0.11.10 等与项目运行一致依赖；`.venv`/系统 python3 缺它会让 pytest 收集报 ModuleNotFoundError——那是场地问题不是代码问题，2026-11-06 用户纠正；qc-server/.gitignore 只有 `.venv-test/` 一行，别处无文档）。

## 修复后口径（2026-11-06 根治已落地）

commit `6a649f7a`（当日推 gitlab/master，已发布 192.168.1.54:3199），病历生成链路改成**发送前按预算裁剪输入**，不再拿"压 max_tokens"兜底：

- `_fit_source_values_to_budget`（`medical_record_generation_service.py:921-969`）：输入上限 = `total_context_tokens − output_tokens − max(CONTEXT_OUTPUT_RESERVE, total//32)`；超限先 `clean_prompt_text` 清理 XML/HTML，再按来源二分裁剪 `_clip_source_values`（`:909-919`：每源保留头部，尾部追加「[本来源内容已按上下文预算截断]」）——HIS 字段输出协议不动；固定部分（system+模板骨架）本身就放不下时抛 `ValueError` 显式失败，**不再压出 1-token 输出**。调用点 `:1541`。
- 输出预算改用 AI 配置的输出预算而非上下文容量（`:46-55`），从源头防止输出被压。
- 通用 `cap_max_tokens_for_context`（`llm_service.py:156-166`）的 max_tokens=1 兜底**仍然在**，his_qc_* 打分链路仍走它；只是病历生成链路保证 prompt 先被裁剪进预算，不再触发该兜底。上文"关键风险"小节对打分链路仍然成立，勿全文作废。
- 发布形态：切换前发现 3199 已被并发发布推进到 `qc-ai-api:vte-materials-r20-20261106`（601ba26a），**拦截了自己的首次切换**、改 FROM 该现运行镜像重建候选（overlay 4 文件）再切换——上线镜像 sha `2c83cf26…`，批次门禁 0/0，旧容器保留回滚；来源测试 29 passed、流式生成测试 26 passed。

**修复后新表现（2026-11-06 尾段出现一次，未闭环——接手先读）**：后端日志显示「病历生成成功」、截图里标题+病程正文都有，页面仍报"病历生成中断"。此时问题已不在 prompt/预算/来源/授权，而在**前端把生成结果映射回 HIS 当前模板字段**的阶段（占位符/字段/结构校验），入口 `code-qc-client-vue3/medical_record_stream.js`；本轮用户转去库尔勒交付，映射失败原因未定位。

## 30K 小窗口模型可用性判据

默认配置（`qc-server/app/core/llm_config.py`）：`DEFAULT_MAX_TOKENS=6000`、`LOCAL_LLM_MAX_TOKENS=24576`（**:67，≠30K**）、`CONTEXT_OUTPUT_RESERVE=1024`；trace 记账也按 `context_window=LOCAL_LLM_MAX_TOKENS` 取值（`medical_record_generation_service.py:1575`）。

输入预算公式：`30000 − max_tokens − reserve`；输出 6000 时输入上限约 22976 token。

| 病历生成输入（字符） | 30K 可用性 |
|---|---|
| 5K～12K | 稳定 |
| 12K～18K | 基本可用 |
| 18K～23K | 边界，输出会被压缩 |
| >23K | 生成不完整风险高 |
| 来源原文二次注入达数万字符 | 无法保证（可能剩 1 token 输出） |

正确做法：换 30K 模型时定位"受控输入下可用"——把实际输入目标压在 18K 内（最多 22K），`DEFAULT_MAX_TOKENS` 从 6000 调到 4000～5000，并同步改 `LOCAL_LLM_MAX_TOKENS`（只改模型参数不改它，预算仍按 24576 计）。常规入院记录/首次病程/查房这类摘要化数据能跑；开了多个"病历文书"来源的模板不稳。

## 下一步方向（做预算器时）

6a649f7a 的裁剪是"每源等权对半二分、只留头部"，不带优先级。下一步若要"按优先级裁剪"（保留 HIS 当前病历字段、入院记录核心段落、诊断、关键异常结果；先裁历史文书、普通医嘱、重复来源），在 `_fit_source_values_to_budget`/`_clip_source_values` 一层加权重落点，仍不要依赖发送前 cap 兜底（它只砍输出）。

## 2026-11-06 来源配置数量与旧种子错误

页面“可选来源”是模板配置行数，不是患者实际文书数；近全量字典配置不能靠 prompt 截断掩盖。库尔勒的只读审计、专项修复和逐项回读配方统一见 [qc-ai-kuerle-release 的来源配置](../qc-ai-kuerle-release/references/source-scope.md)，本节不再重复维护实现细节。

## 关联

- 质控（打分）链路的小窗口/拆批/`[CONTEXT_WINDOW_PENDING]` 口径见仓内 `docs/architecture/document-text-context-policy.md`——那是 qc 打分链路，与本文的病历生成链路是两回事，勿混淆。
- 证据链完整性口径见相邻技能 `qc-ai-evidence-fidelity`。
