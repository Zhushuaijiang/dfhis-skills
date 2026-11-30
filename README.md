# DFHIS Skills（东昉 HIS 云效需求与缺陷交付技能库）

本仓库托管东昉 HIS / DFHIS、病案质控 AI（qc-ai）、医共体（YGT）以及云效需求/缺陷端到端交付相关的全部 Agent Skills。

- **同步时间**：2026-11-30 11:27
- **收录技能**：**215** 个（共 778 个文件），结构详见 [SKILL_INDEX.md](SKILL_INDEX.md) 与 [skill-index.json](skill-index.json)

## 目录结构

```text
dfhis-skills/
├── README.md
├── SKILL_INDEX.md          # 分层技能总索引与入引用统计
├── skill-index.json        # 机器可读技能清单
└── skills/
    ├── yunxiao-requirement-archiver/   # L0 云效归档、worktree 与回写
    ├── his-workflow-harness/           # L0/L1 构建、参数切换校验、E2E 与发布脚手架
    ├── dfhis-company-environment/      # L1 环境目录与三层参数缓存一致性工具
    ├── dfhis-*/                        # L2 HIS 业务领域与排障技能
    ├── qc-*/                           # L2-QC 病案质控 / VTE 专题技能
    └── ygt/                            # L2-YGT 医共体平台技能
```

## 快速安装到本地 Agent 目录

```bash
# 同步到 ~/.agents/skills（Antigravity / 通用规范目录）
mkdir -p ~/.agents/skills
cp -R skills/* ~/.agents/skills/

# 如需同步到 Claude Code / Codex：
mkdir -p ~/.claude/skills ~/.codex/skills
cp -R skills/* ~/.claude/skills/
cp -R skills/* ~/.codex/skills/
```

## 质量门禁自检

```bash
node skills/dfhis-company-environment/scripts/his-param-consistency.mjs selftest --json
node skills/his-workflow-harness/scripts/his-workflow.mjs selftest --json
```
