---
name: dfhis-session-lookup
description: 根据 DFHIS-xxxx 需求号反查"哪个 agent / 哪个会话在处理这单"。给出 Mac 上 ~/.claude/projects（及 ~/.codex/sessions 会话库）的定位配方，归档目录（~/workspace/yunxiao/DFHIS-xxxx/）→ Claude jsonl 用户首条 prompt 判棒次。用户问"DFHIS-xxxxx 是哪个 agent 做的"、"找某需求对应的会话/session"、"这单谁在跟"、"之前处理 XX 单的是哪个智能体"时使用。本机个人技能，不进团队池。
---

# 按需求号定位历史 Agent 会话

给一个 DFHIS-xxxx 号，反查"这单当时是哪个 agent 在哪个会话里做的"。本机 Mac 上跑过多套 agent（claude-agent-teams、grok-build-plan、codex 等），每个需求可能多棒接力；本技能固化了已验证的查找路径。

## 一、最权威入口：归档目录（90% 命中）

每个云效需求归档到 `~/workspace/yunxiao/DFHIS-xxxx/`，**先看归档文档里的元信息**：

```bash
# 一行拿分析归属
grep -iE 'analyst|agent|claude|grok|codex|session' ~/workspace/yunxiao/DFHIS-xxxx/PRD_AND_CODE_ANALYSIS.md | head -10
```

- 报告头一般有 `Analyst: agent（<负责人> 名下）`、`Archive generated at`、棒次备注（"上一棒 claude-agent-teams 会话 ID: xxx" 之类，第二棒交接时写得很清楚）
- `evidence/yunxiao-comment*.md`、`comments_raw.json` 里也能看出棒次：多条交付评论 = 多棒接力

## 二、Grok 会话定位（grok-build-plan 系）——⚠️ 已下线

**2026-11-07 实测：`~/.grok/sessions` 已被整目录删除（Grok 从本机退役），本节配方只适用于历史日期的回放取证，新查询别再探这个目录。** grok-build-plan 棒次的归属改走「一、归档目录」证据 + 「三、Claude 会话定位」； 新会话的跨 agent 定位可用 `~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl`（行格式与抽取配方见 work-summary 技能数据源 4）。

会话库：`~/.grok/sessions/<URL编码的cwd>/<session-uuid>/`，每个会话一个目录，关键文件：

| 文件 | 用途 |
|---|---|
| `summary.json` | **首选索引**。字段：`session_summary`（一句话标题）、`agent_name`（如 grok-build-plan）、`agent_id`、`current_model_id`、`created_at` / `updated_at`、`last_turn_summary`、`generated_title` |
| `chat_history.jsonl` | 完整对话；首条 `"type":"user"` 行通常就是 todo pool 认领 prompt 或 review handoff prompt，里面有"上一棒 claude-agent-teams 会话 ID: xxx"这种交接指针 |
| `prompt_context.json` | working_directory、shell、build_timestamp |
| `plan.json` / `signals.json` | 辅助 |

**按需求号扫全部会话（推荐配方）**：

```bash
# 在 yunxiao 工作区下扫所有会话的 summary.json
cd ~/.grok/sessions
for d in *yunxiao*/*/summary.json; do
  grep -l 'DFHIS-32650' "$d" 2>/dev/null
done

# 或者一次 jq 出来全部 DFHIS-xxxx 归属
find ~/.grok/sessions -name summary.json -path '*yunxiao*' -exec sh -c \
  'jq -r "[.info.id, .session_summary, .agent_name, .agent_id, .created_at, .updated_at] | @tsv" "$1" 2>/dev/null' _ {} \; \
  | grep '32650'
```

注意：
- 工作区目录是 URL 编码的 cwd，如 `D%3A%5CMacRestore%5Cworkspace%5Cyunxiao` 或 `%2FUsers%2F...%2Fyunxiao`
- `session_summary` 一般是「DFHIS-xxxx <标题> 落地 / 独立审核落地 / handoff」格式，按号搜最稳
- 多个会话都命中同一号是正常的（一棒主做、一棒复核），**按 `created_at` 排序，早的一般是主实施棒，晚的是复核棒**；但要判棒次得看 chat_history 首条用户 prompt 里的 handoff 指针

## 三、Claude 会话定位（claude-agent-teams 系）

会话库：`~/.claude/projects/<项目目录编码>/*.jsonl`，每个文件一个会话，文件名即 session_id。

**反查配方**：

```bash
# 按 session_id 直接定位（当上一棒交接里给了 UUID 时最快）
find ~/.claude/projects -name 'b3fcf4d3-*.jsonl'

# 按需求号扫首条用户 prompt（todo pool 认领 prompt 含 DFHIS 号）
grep -l 'DFHIS-32650' ~/.claude/projects/-*-workspace-yunxiao/*.jsonl
```

**判棒次**：首条 `"type":"user"` 的 `.message.content`（字符串型，数组型是 tool_result 噪声）若是 `Process the next actionable Yunxiao todo pool requirement... DFHIS-xxxx` 就是**主实施棒**；若是 `Orca Yunxiao review handoff: DFHIS-xxxx` 就是**复核棒**。

**Codex 会话补充定位**（2026-11-07 起随 Grok 退役加入）：`~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl`，按号提取滤噪后的首条真实用户提示 + `payload.phase=="final_answer"` 末条即可认定会话归属；目录按天组织、文件名内嵌本地时间。行格式与滤噪清单见 work-summary 技能数据源 4，不要套 Grok/Claude 配方。

## 四、棒次接力结构（Yunxiao 工作流的标准打法）

DFHIS 自动化流水线的默认结构是：

1. **主实施棒（claude-agent-teams）**——`~/.claude/projects/-...-workspace-yunxiao/<uuid>.jsonl`；认领 todo pool，做归档+排查+实现，回写第一条交付评论
2. **独立复核棒（grok-build-plan）**——`~/.grok/sessions/.../yunxiao/<uuid>/`；接手做 independent review，回写复核评论（评论 ID 一般比主棒大），不改代码则标记 needs_clarification

**会话间交接指针**：复核棒的 chat_history.jsonl 首条用户消息里必有 `上一棒 claude-agent-teams 会话 ID: <uuid>`，可互相跳转。

## 五、最小回答模板

找到后回答时给这张表：

| 棒次 | Agent | 会话 ID | 模型 | 时间 | 做了什么 |
|---|---|---|---|---|---|
| 主实施 | claude-agent-teams | `<uuid>` | Claude Code | <created_at 转 +8> | 认领 → 归档 → 排查/实现 → 评论 `<id>` |
| 复核 | grok-build-plan | `<uuid>` | grok-x-build-fast | <created_at 转 +8> | 独立复核 → 评论 `<id>` |

附会话文件绝对路径，方便用户自己打开回放。

## 六、坑

- **自动恢复要选需求工作区实例，不要只选目录**：同一个 yunxiao 路径可以对应根工作区与多个 DFHIS 需求工作区。恢复前加载 `orca-cli`，通过 `orca worktree list --json`（必要时加 `--limit`）查对应需求号、执行主机及完整 `id`，用 `terminal create --worktree id:<完整工作区ID>` 启动原会话；禁止用 `path:<yunxiao目录>` 或 `active` 代替已找到的需求工作区。恢复两棒时必须使用同一个需求工作区 ID。没有唯一匹配时先核实，不能默认落入根工作区。创建回执与 `terminal show` 的 `worktreeId` 均须等于预期 ID，确认后再发送继续任务。2026-10-08 DFHIS-32650 原会话恢复到根工作区的返工已按此纠正。
- **时间戳 UTC**：summary.json 的 `created_at`/`updated_at` 是 UTC，回答用户时 +8 换北京。
- **Mac 恢复副本**：`D:\MacRestore\` 是 Mac 数据恢复盘，所有路径里的 `/Users/jijiguowangdemac/...` 要映射到 `D:\MacRestore\...`；查实时工作别在恢复盘里改文件。
- **chat_history.jsonl 很大**：复核棒常 1～3MB，别整文件读；用 `Select-String -Pattern 'DFHIS-xxxx' -List` 或只读首条用户行。
- **mtime 不准**：恢复盘的 LastWriteTime 会被同步工具改成迁移时间，判会话先后用 summary.json 里的 `created_at`，不看文件 mtime。
- **多会话命中同号正常**：按 `created_at` 排序 + 看 chat_history 首条 prompt 判棒次；不要看到第一个命中就收口。

## 事故来源

- 2026-10-08：用户问 "D:\MacRestore\workspace\yunxiao\DFHIS-32650 对应的 agent 会话"，按本配方定位出 claude-agent-teams `b3fcf4d3-e30a-4b19-8d04-7c24914a9624`（主实施）+ grok-build-plan `01a0f018-06c1-7bd2-af66-944bc68e85ed`（复核），完整链路从归档文档 → grok summary.json → chat_history 首条 prompt → claude 会话 jsonl 反查，全程 5 分钟。本技能即固化此配方。
- 2026-11-07：生成周报顺带实测 `~/.grok/sessions` 已整目录删除（Grok 退役）——本技能"二、Grok 会话定位"从此不可实时执行，历史回放需求才可用；棒次定位改走归档证据 + Claude jsonl + Codex rollouts，已回填对应小节。
