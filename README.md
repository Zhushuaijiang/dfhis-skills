# DFHIS Skills（东昉 HIS 云效需求与缺陷交付技能库）

本仓库作为东昉 HIS / DFHIS、病案质控 AI（qc-ai）、医共体（YGT）以及云效需求/缺陷交付相关 Agent Skills 的**单一真源（Single Source of Truth）**。

- **收录技能**：**90** 个高密度跨平台通用技能（已完成单主题合并与全仓去本机路径硬编码，0 断链，支持 macOS / Windows / Linux 任意开发机直接使用），结构详见 [SKILL_INDEX.md](SKILL_INDEX.md) 与 [skill-index.json](skill-index.json)

## 治理架构：全局极简底座 + 工作区精准挂载

为避免全局 `~/.agents/skills` 堆积数百个技能导致上下文预算截断，本仓采用**两层挂载模型**：

1. **全局底座（`~/.agents/skills`，仅 22 个核心技能）**：只保留跨项目通用的云效归档、流程编排、环境参数缓存一致性、UI/SQL 门禁、凭据安全等底座，保证任意目录打开均不触发预算截断。
2. **工作区精准挂载（各工作区根 `.agents/skills.json`）**：指向本仓 `~/workspace/code/dongfang/dfhis-skills/skills`，通过 `include_only` / `exclude` 按子工作区按需加载（如 `his/backend`、`his/web`、`his/qc-ai`、`ygt`、`yunxiao`、`his-release-merge`）。

## 目录结构

```text
dfhis-skills/
├── README.md
├── SKILL_INDEX.md          # 分层技能总索引与入引用统计
├── skill-index.json        # 机器可读技能清单
├── scripts/
│   └── sync-skills.mjs     # 单向同步 + 断链/垃圾文件/selftest/工作区校验脚本
└── skills/
    ├── yunxiao-requirement-archiver/   # L0 云效归档、worktree 与回写
    ├── his-workflow-harness/           # L0/L1 构建、参数切换校验、E2E 与发布脚手架
    ├── dfhis-company-environment/      # L1 环境目录与三层参数缓存一致性工具
    ├── dfhis-*/                        # L2 HIS 业务领域与排障技能
    ├── qc-*/                           # L2-QC 病案质控 / VTE 专题技能
    └── ygt/                            # L2-YGT 医共体平台技能
```

## 日常维护与同步命令

```bash
# 1. 校验真源仓（frontmatter、0 断链、0 垃圾文件/截图、0 本机硬编码路径、selftest、工作区 skills.json），仅刷新仓内索引
node scripts/sync-skills.mjs --index-only

# 2. 校验真源仓并同步 22 个底座到 ~/.agents/skills
node scripts/sync-skills.mjs

# 3. 仅巡检不写文件（适合跨机器提交前检查；加 --strict-workspaces 强校验全部工作区配置）
node scripts/sync-skills.mjs --check-only

# 4. 如需同步底座到 Claude Code / Codex：
node scripts/sync-skills.mjs --sync-claude --sync-codex
```
