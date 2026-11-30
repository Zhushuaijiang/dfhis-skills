---
name: his-repo-change-inventory
description: 盘点某需求（DFHIS-/ORIGIN- 编号）在本机跨了多少仓库、落在哪些分支、各提交多少次。用于用户说"拉取最新的仓库代码，看看这个需求改了哪些仓库和分支，每个仓库提交了几次代码""统计一下这次需求改了哪些仓""哪些仓还没推送""改动量盘点"时；含本机两套代码位置（_git-cache 共享 clone + orca/workspaces 任务 worktree）的枚举与按 gitdir 去重、只 fetch 不 pull 的理由、净提交/原始提交双口径与 patch-id 去重、多条发布线 cherry-pick 重复的说明口径。
---

# 跨仓需求改动盘点（仓库 / 分支 / 提交数）

## 场景
用户给出一个需求号（如 DFHIS-32963 VTE），要一份"改了哪些仓库、哪些分支、每个仓提交了几次"的清单，通常用于交付汇报或发版前核对。产出是表格 + 口径说明，不改任何代码。

## 本机代码位置（2026-11-16 实测，macOS）
- **共享 clone**：`/Users/jianzhu/workspace/yunxiao/_git-cache/<repo>`（云效/Orca 的 git 缓存，origin → gitlab，20+ 仓库）。**只读**：只允许 `fetch`，禁止 checkout/切分支/清理——其上挂着需求相关的 linked worktrees。
- **Orca 任务工作区**：`/Users/jianzhu/orca/workspaces/<repo>/<task-slug>/`。它通常是上述 clone 的 linked worktree：`git rev-parse --git-common-dir` 会解析回 `_git-cache/<repo>/.git`，同一仓库的多个任务目录共享一个对象库。
- 结论：**只扫 `_git-cache` 或只扫 `orca/workspaces` 都会漏仓/漏分支**。先枚举两处，再按解析出的 common gitdir 归一——同 gitdir 的多个工作区算**一个仓库**，不要按目录数报"改了 N 个仓"。
- 另有历史聚合目录 `/Users/jianzhu/workspace/code/dongfang/his`（约 90 个仓库，由 `his-workspace-batch-pull` 维护），命中的仓可能不在前两处。

## 正确做法
1. **先定仓库范围**：按业务域列出候选仓，再用提交反查补漏。跨端需求实测面很宽（VTE 2026-11-16：`df-web-vte` / `df-web-main` / `df-web-zhuyuanhsz` / `df-mic-bingliku` / `df-bff-binglizk` / `df-his-api` / `df-mic-yiliaogl` 共 7 个交付仓 + 关联仓 `qc-ai`）。
2. **每仓只 `git fetch origin --prune`，不 `pull`**：这些工作区普遍有未提交改动、分离 HEAD、ahead/behind 分叉（发版仓检出常年停在旧 tip 且带本地改动），`pull/merge` 会制造冲突或覆盖现场。用户说"拉取最新代码"时按 fetch 执行，并在回复里明确说明"已 fetch 更新远端引用，未强制 pull 及原因"。
3. **抓提交**：`git log --all --no-merges --since=<起> --format='%h %ci %d %s' --grep='<需求号>'`。需求号常只出现在部分提交里，缺失时改用业务关键字（如 `VTE`）+ 时间窗，再人工核 diff，不要因为 grep 不到就报"该仓无改动"。
4. **双口径计数**（必须同时给，用户问"提交几次"时两个数都可能被当成答案）：
   - **净提交**：跨分支按 patch-id 去重——同一改动被 cherry-pick 到 15.3 / 16.1 / RC / SP 多条发布线后 SHA 不同、内容相同。用零上下文更稳：`git diff -U0 <parent>..<sha> | git patch-id --stable`。
   - **原始提交**：各分支 commit hash 直接汇总。
   - 说明是否排除 merge 提交（`--no-merges`）；两种口径的数字差异要一句话解释，否则会被当成统计错误。
5. **补两块现场状态**：每仓未推送提交数（有 upstream 用 `git rev-list --count @{u}..HEAD`，无 upstream 用 `git rev-list --count origin/<branch>..HEAD`）、当前工作区脏文件。这两项是"代码是否真的交付出去"的关键，别只报总数。
6. **输出**：表格 `仓库 | 角色 | 需求相关分支（附最新提交日期）| 净 / 原始`，下附合计、口径说明、未推送清单。

## 坑
- **`--all` 的统计范围 ≠ 合入判定**：`--all` 会把其他发布线、其他任务 worktree 里的同内容提交一起算进来。盘点数量可以用它；但"某分支是否已含该修复"仍只认 `git merge-base --is-ancestor` + 目标树回读（同 `his-release-merge` 陷阱 20）。
- **最新工作往往不在 `feature-<需求号>` 主分支上**：团队习惯按环境/功能再拆分支（`feat/<号>-e4-smart-assessment`、`feature/vte-config-detail-20261115`、`feature/vte-source2-yiliaogl-20261115` 等，后缀带日期）。只统计主需求分支会显著少算。
- **`qc-ai` 的 origin 是迁移 bundle**（`/Users/jianzhu/.orca-migration-stage-*/final/qc-ai.bundle`），真实远端是 gitlab。fetch 报 `does not appear to be a git repository` 时先 `git remote -v`，不要当网络问题排查。
- 集成分支（如 `RC_2.16.1_250514`）已包含各仓合入的提交，**不要和需求分支重复累加**——它只能作为"最新代码在哪条线"的说明，不能计入净提交合计。
- `qc-ai` 这类关联仓的提交里常有大量 docs/台账/回执提交，与代码提交混在一起；报数时单独标注，别让总数看起来像代码量。

## 关联技能
- `his-release-merge`：合入/包含判定、patch-id 等价、多发布线 cherry-pick 口径的正本。
- `his-workspace-batch-pull`：`_git-cache` 之外的聚合目录整仓 pull 任务与其失败分类。
- `gitlab-network-delivery`：fetch 遇到域名路由、代理或认证故障时的通用恢复；盘点仍保持只读，不因恢复网络而 push。
- `dfhis-vte-system`：VTE 域仓库集合、后端归属迁移（bingliku→yiliaogl）。
