---
name: his-workspace-batch-pull
description: HIS 多仓聚合工作区定时批量 git pull 更新（batch-pull-repos.sh）。用于执行 "Every run, update the HIS multi-repository workspace" 类定时任务、更新 dongfang/his 聚合代码目录、跑 his代码拉取 脚本、解读 Summary ok/failed/skipped/total 计数、定位失败仓库、处理 couldn't find remote ref 陈旧分支失败、untracked working tree files would be overwritten by merge 本地脏文件阻塞失败、Not possible to fast-forward 分叉失败（远端强推/历史重写，或本地独有提交与未提交改动）、"does not appear to be a git repository" 本地 bundle/路径 remote 失效失败、整轮几乎全部失败 ok=0 的全局连接故障（Connection closed by 198.18.x.x port 22、Could not read from remote repository）、单仓 HTTP remote 无非交互凭据失败（could not read Username terminal prompts disabled 切 SSH）、后台运行时完成通知退出码与脚本真实退出码不一致、用户授权后按“以服务端为准”清障（核查本地未推送新提交、备份对齐与重跑复测验收）时使用。
---

# HIS 聚合工作区批量 pull（定时更新任务）

> **正本提示**：本文件是正本。`~/.claude/skills/his-workspace-batch-pull/SKILL.md` 多次落后为 2026-10-24 旧快照，与本文件不一致——2026-11-18、11-24（会话 `1ac2ea70`）、11-25（会话 `afdf066b` 第 35 行）、11-26（会话 `a96f6eed` 第 35、50 行）连续踩中加载到 `.claude` 旧副本的问题（缺少退码保护、超时与清障规范，导致仍照旧写法追加 `echo exit=$?` / 后置解析脚本，后台通知误报 `exit code 0`）。11-26 是定时任务（`Every run, update the HIS multi-repository workspace`）首轮即加载旧副本——定时会话同样绕不开；该次靠回读任务输出文件里的 `exit=1` 才没把通知的 `exit code 0` 当真。2026-11-29（会话 `0daabb60` 第 36、52 行，定时任务）第 5 次复现：照旧副本自带的命令模板给脚本尾接 `; echo exit=$?`，**前台运行同样断退出码链路**——工具结果 `is_error=false`（退出码已是 echo 的 0），靠 stdout 文本 `exit=1` 才读回真实退出码，本次未误报属侥幸；旧副本模板本身含 `echo exit=$?`，加载到旧副本时不靠自觉、直接按本正本命令执行。技能加载器优先给 `.claude` 路径时若内容缺失/陈旧，按本文件口径为准；不要反过来参考 `.claude` 副本。2026-11-25 复核实测：`.claude` 副本仍停留在 2026-10-24 旧快照（42 行，无独有内容），且程序化写入 `~/.claude/skills/*` 会被 harness 判 sensitive file 拒绝（2026-10-30～11-25 多次复现；11-26 评审 agent 改用最小补丁 Edit——只去掉命令尾部的 `; echo exit=$?` 并加一行指向正本——同样被拒，报 `requested permissions to edit ... which is a sensitive file`），无法由评审 agent 自动同步；需用户在终端手动执行 `cp ~/.agents/skills/his-workspace-batch-pull/SKILL.md ~/.claude/skills/his-workspace-batch-pull/SKILL.md` 覆盖（副本随技能包刷新也可能回退）。会话里加载到的技能缺少“保留脚本退出码”段或“单仓 HTTP remote 凭据缺失”一条，说明副本仍落后，直接读本正本路径。

## 场景
定时/自动化任务：执行 batch-pull-repos.sh 更新 `/Users/jianzhu/workspace/code/dongfang/his` 多仓聚合工作区，报告最终 Summary 行和失败仓库名；脚本非零退出时只定位失败原因即停，不自动修复。

## 关键事实（脚本位置与行为，2026-10-17 实测）
- **脚本不在工作区根目录**，实际在 `his代码拉取/` 子目录：`/Users/jianzhu/workspace/code/dongfang/his/his代码拉取/batch-pull-repos.sh`（同目录还有 clone-all-repos.sh、pull-his.sh）。任务提示写 "./batch-pull-repos.sh ... from .../his"，照抄会直接找不到文件。
- 脚本用 `find <root> -type d -name .git` 递归发现全部仓库，逐仓执行 `git pull --ff-only --autostash origin <当前分支>`。**仓库数不固定**（2026-10-17 约 85 → 2026-10-24 为 87 → 2026-11-16/17 均为 90 → 2026-11-18 为 91）：`find` 会连带扫进嵌套检出目录，除 `.worktrees/*` 外还有 `qc-ai/artifacts/<run>/repos/*`——QC 流水线每次产出新检出 total 就变大，别把 total 当常量比对。
- 输出格式：每仓一个 `==> <相对路径>` 头 + git 原始输出；结尾一行 `Summary: ok=N failed=N skipped=N total=N`；failed>0 时退出码 1。**不写任何日志文件**。日志首行是 `Found N Git repositories under: <root>`，N 即 total。
- **`skipped` 是脚本自己跳过的检出，不是失败、不影响退出码**（2026-11-26 核对脚本源码）：`skip: not a valid work tree`（`git rev-parse --is-inside-work-tree` 失败）或 `skip: detached HEAD; use --branch to pull a specific branch` 都计入 skipped；没有 `origin` remote 的检出则打 `fail: remote 'origin' not found` 并计入 failed。常态 skipped=1 的实例是 `qc-ai/artifacts/outpatient-qc-source-fidelity-20261029/build-source`（detached HEAD）。核对 skipped 仓名：`awk '/^==> /{repo=$2} /skip:/{print repo" -> "$0}' /tmp/batch-pull.log`。

## 正确做法
1. **加载本技能后直接执行下面这条命令，不要再 `ls` 根目录或探测脚本是否存在**（路径已实测；2026-11-16 仍先 `ls batch-pull-repos.sh` 浪费一轮）。全量输出必超工具截断限制，**首次执行就必须**重定向到文件再解析——失败后再重跑脚本用 grep 过滤是二次浪费：脚本跑完一仓就丢该仓上下文，过滤救不回来，且每跑一轮就多付一轮全部仓库的 fetch 成本（重复执行本身安全，已更新的仓库是 no-op，但纯为取输出的重跑毫无意义）：
   ```bash
   /Users/jianzhu/workspace/code/dongfang/his/his代码拉取/batch-pull-repos.sh \
     /Users/jianzhu/workspace/code/dongfang/his > /tmp/batch-pull.log 2>&1
   ```
   **保留脚本退出码与超时设置。** 让脚本作为工具调用的最后一条命令，工具会直接回传它的退出码。追加 `echo exit=$?` 或后置 `grep`/`python3` 解析会让工具拿到最后一条命令的退出码。在 zsh 中用 `status=$?` 捕获退出码会触发 `read-only variable: status`。2026-11-21 实例中，脚本已写出完整 `Summary`，外层命令才因这次赋值中止。遇到同样的报错时，先确认日志属于本轮，再用其中的完整 `Summary` 和失败仓块完成报告，无需重跑。（会话 `0f41d4ca` 第 57、60、72 行）**后台运行（`run_in_background`）与复测重跑同理**：完成通知里的退出码取的也是整条命令最后一个命令的。2026-11-24 实例（会话 `1ac2ea70` 第 73、79 行）：命令末尾带了 `; echo exit=$?`，通知报 `completed (exit code 0)`，输出里却是 `exit=1`、`Summary: ok=0 failed=89 skipped=1 total=90`。2026-11-25 实例（会话 `afdf066b` 第 255、257、271 行）：首次运行设了 `timeout: 600000`，清障后复测重跑却漏设超时，沿用 120s 默认值被转入后台，且末尾接了 `rc=$?; echo ...; python3 ...`，后台通知再次报 `completed (exit code 0)` 而脚本实际 `exit=1`。整轮常跑 5～11 分钟（2026-11-24 全失败一轮 09:00:44 → 09:11:57，约 11 分钟），**首次跑与清障复测跑**都要显式给足超时（≥600s）或直接后台运行并等完成通知，命令仍以脚本结尾、不接 `echo` 或后置解析脚本。**已踩中时不必重跑**：通知里的退出码作废，改读通知 `<output-file>`（旧写法下内容就是 `exit=N`）并解析 `/tmp/batch-pull.log` 的 Summary 定性（2026-11-26 会话 `a96f6eed` 第 88 行即如此补救）。

   **`| tail -N` 是最隐蔽的变体，不要用**：Summary 固定是最后一行，`tail` 后必然幸存，看起来"结果已经拿到了"，但失败仓名和每仓 fatal 明细全被切掉，只能再跑一轮。2026-11-17 连续两次 `| tail -60` 后又跑一次重定向，同一脚本一共执行三遍（每遍约 90 个仓的 fetch）。判断"输出够不够"的标准不是有没有 Summary，而是**能否直接列出每个失败仓及其原因**。
2. 失败仓识别：Summary 行不含仓库名，失败仓只出现在 `==> <repo>` 块内的报错下方：
   ```bash
   grep '^Summary:' /tmp/batch-pull.log
   awk '/^==> /{repo=$2} /fatal:|error:|fail:|CONFLICT/{print repo" -> "$0}' /tmp/batch-pull.log
   ```
3. 报告 = Summary 行 + 失败仓名 + 一行原因，然后停止（任务约定不自动修复）。
4. **用户授权“以服务端为准”清障规范**：只有用户明确授权修复（例如回复“以服务端为准”）才动仓库；且不能把笼统指令当成无条件对所有失败仓执行 `reset --hard`：
   - **先盘点再动手**：对每个失败仓检查 `remote -v`、`branch -vv`、`status -sb`、`git worktree list`，并对比远端与本地最近提交日期、`origin/<branch>..HEAD` 及工作区脏文件 mtime 与服务端内容差异。
   - **区分无歧义仓与高风险仓**：
     - 无歧义仓（本地分支已合并/滞后于远端、脏文件早于或等同服务端、HTTP/本地路径 `origin` 切回现存 SSH 远端）：先留本地备份（本地建 `backup/local-*-<yyyyMMdd>` 分支 + 脏文件/patch 拷至 `/tmp/his-pull-backup-<yyyyMMdd>/<repo>/`）再切主干或 `reset --hard origin/<branch>`。切分支前确认该仓真实主干（如 `backend/base/df-his-api` 主干是 `dev` 而非 `RC_2.16.1_250514`）且目标分支未被 linked worktree 检出。
     - **有未推送较新本地提交或活跃未提交改动的仓暂停单独确认**：不要静默覆盖。2026-11-25 实例（会话 `afdf066b` 第 189、243、245 行）：用户要求“以服务器端代码为准”，但核查 `qc-ai` 发现真实远端 `gitlab/master` 仅到 2026-11-19 (`ad280079`)，本地 `master` (`82cb676e`) 却有 4 个未推送的 11-21~22 提交与 11-22 未提交改动（仓内 `4b569e64: REPO_STATE_LOCAL_REMOTE_DIVERGENCE.md` 也明确禁止直接 `reset --hard`/`clean`）。先修完其余 7 个无歧义仓，再把本地/远端提交对比单独呈给用户确认，用户最终选“暂不改动 `qc-ai`”。
   - **清障后必须重跑全量脚本复测验收**：不能只看单仓 pull 成功。全部清障时以 `Summary: ... failed=0` 且 exit 0 为收工证据；若用户明确保留某些仓不动，则以**其余已修仓全部 `ok`、仅用户保留仓留在 `failed`**为验收依据（2026-11-25 实测 `Summary: ok=88 failed=1 skipped=1 total=90`，仅 `qc-ai` 失败；次日定时运行复验 `ok=89 failed=1 skipped=1 total=91`，7 个已修仓无一复发）。

## 解析口径（坑）
- **输出里有 `fatal:` ≠ 该仓失败**。`Summary` 基于每仓 pull 退出码。先用错误行筛出候选仓，再回看有歧义的完整 `==>` 仓库块，按块去重后与 `failed` 对账。2026-11-21 的原始日志中，`df-mic-message` 一度报 `fatal: The remote end hung up unexpectedly`，同一块最终输出 `Already up to date.`，因此计为成功。（会话 `0f41d4ca` 第 72、95 行）**反过来也别因为某仓曾被当成"瞬时例子"就忽略它的真失败**：2026-11-17 `backend/base/df-his-api` 在 feature 分支 `feature/vte-config-yiliaogl-20261115` 上真的 `fatal: Not possible to fast-forward, aborting.`（fetch 正常、无 forced update），说明当前分支不一定是 RC。判据始终是 Summary 计数 + 该仓块内是否出现终止性 fatal（`Not possible to fast-forward` / `couldn't find remote ref` / `does not appear to be a git repository` / `untracked working tree files would be overwritten`），不是仓名。
- **失败仓若在 auto-memory 里有历史条目，先对照"同一机制复发"还是"换机制新实例"再报告**。同仓可以先后以不同机制失败（2026-11-12 实例：`backend/bff/df-bff-binglizk` 2026-10-26 是 untracked 阻塞、11-12 变成 fast-forward 分叉）；报告时点名机制类别，不要只写仓名让读者误以为旧故障没修好。
- **陈旧分支检出会常驻失败，但具体实例会换，别把仓名写死在结论里**：任何被 `find` 扫到的仓库（含 qc-ai 主仓本体——其 fix/outpatient-qc-p0p1p2 于 2026-10-28~29 失败两轮后 10-30 自行恢复，实例会自生自灭，更说明只认 memory 当前记录；嵌套检出同理）留在远端已删除的分支上，每次运行必报 `fatal: couldn't find remote ref <branch>`。属预期噪音，报告注明原因即可；根治需删掉该检出目录或重指现存远端分支（需用户确认）。当前失败实例以项目 auto-memory `batch-pull-repos-script-location` 记录为准（该仓的 MEMORY.md 每次会话加载），报告前先对照，已知噪音不必当新故障排查。
  - 已修复实例（勿再引用为现行失败）：`.worktrees/lc-zhuyuan-build-merge`、`backend/lc/df-mic-lh-zhuyuan`，2026-10-21 以服务端为准修复（删陈旧本地分支重指现存远端分支 / reset 到服务端 tip 并留 `backup/*` 本地备份分支），2026-10-24 复测未复发。
  - 新常客模式：QC 产物检出 `qc-ai/artifacts/<run>/repos/*` 钉在 fix 分支上，fix 合并后远端即删，检出从此每次必败（2026-10-24 首现：`qc-document-pending-20261023` 的 df-web-menzhenysz / df-web-zhuyuanysz）。QC 每跑一轮都可能再添一对。
- **本地 untracked 文件阻塞 merge 是第三类持久失败（error: 开头，非 fatal）**：`error: The following untracked working tree files would be overwritten by merge`。2026-10-28 首现：web/lc/df-web-menzhenysz、df-web-zhuyuanysz 的 untracked `tests/hisQc/evidenceElementLocator.test.js` 阻塞向 RC_2.16.1_250514 的 fast-forward。与上一条同属 QC 残留（QC 流程除留嵌套克隆外，还会往正式仓库留 untracked 的 `tests/hisQc/*` 测试文件）；只要远端分支继续前进就每次必败。报告注明原因即可；根治需移走或删除该 untracked 文件（在用户工作区内，先确认再动，不自动删）。识别时注意它不匹配 `fatal:`，技能第 2 步的 awk `error:` 模式能抓到。
  - **这类阻塞不只发生在前端仓**：2026-11-17 `backend/jk/df-sapi` 的 untracked `mic-sapi/src/test/java/com/df/cbhis/mic/sapi/service/impl/ShouShuMzServiceImplTest.java` 阻塞 RC_2.16.1_250514 快进（c634c379→97ff39d0），报同一句 `error: The following untracked working tree files would be overwritten by merge`，随后 autostash 生成并回放成功、工作树完好。看到后端 Java 仓报 `error:` 不要意外，按同一类别报告即可；是否清理该测试文件需用户确认。
  - **2026-11-05 已在 df-web-menzhenysz 按“以服务端为准”清障**：该 untracked 文件是服务端同版本文件的旧子集，备份到 /tmp 后删除，`git pull --ff-only --autostash` 成功。清障后 autostash 回放仍可能与本地同特性旧稿 WIP 冲突（本次 dfaiHisQcPageTools.js、dfaiQcEvidenceLocator.js）——这类冲突同样是“本地旧稿 vs 服务端完整版”，以服务端为准 `git checkout --ours <files>`，把 config.json 构建戳还原到 HEAD，再 `git stash drop`；丢弃的本地 WIP 先备份（本次在 `/tmp/his-pull-backup-20261105/`）。df-web-zhuyuanysz 同期已切到 release_2.15.3_250515（Already up to date），不再暴露该阻塞。清障后重跑得到 `ok=86 failed=0 skipped=1 total=87`、exit 0。
- **fast-forward 分叉是第四类持久失败（fatal: Not possible to fast-forward, aborting）**：两种成因——①远端强推/历史重写；②本地有独有提交或未提交改动、远端正常前进。①的情形：分支仍在远端但被 force-push 重写，本地旧 tip 与新 tip 分叉，`--ff-only` 必中止（2026-10-30 首现：backend/base/df-mic-message，RC_2.16.1_250514 被强推 a53590c→1ddcc7f）。识别特征：该仓 fetch 输出行带 `(forced update)` 标记。与 couldn't find remote ref 的区别：那边分支没了，这边分支还在但历史变了——别按陈旧分支口径报"分支已删除"。修复口径同 2026-10-21 df-mic-lh-zhuyuan 先例：以服务端为准 reset 到 origin tip，本地若有独有提交先留 `backup/*` 备份分支（需用户确认后执行）。
  - **2026-11-05 已按此清障并验证**：df-mic-message 先把本地 a53590c 建成 `backup/local-RC-32735-force-updated-20261105`，再 `git reset --hard origin/RC_2.16.1_250514`（tip 66f655d）。服务端其实 rebase/amend 了同一 DFHIS-32735 改动（1ddcc7f）并追加 DFHIS-33007 提交——所谓“本地独有提交”可能只是同一需求的旧版本，备份分支名带上需求号+日期（`backup/local-RC-<需求号>-force-updated-<yyyyMMdd>`）便于事后追溯。
  - **不是所有 fast-forward 失败都来自远端强推**：本地分支有独有提交或未提交改动、远端只是正常前进，同样报 `fatal: Not possible to fast-forward, aborting.`（2026-11-14 起常驻：`backend/bff/df-bff-binglizk` 的 RC_2.16.1_250514 本地 ahead 1 + 大块未提交 aiqc/ 改动，behind 数每轮变大）。判据：`git -C <repo> status -sb` 的 `[ahead N, behind M]`、`git -C <repo> log --oneline origin/<branch>..HEAD`；fetch 行没有 `(forced update)` 就不要写"远端强推"，结论写"本地分叉（本地提交/未提交改动与远端分叉）"。处置仍不自动做：需用户确认后备份本地提交（`backup/local-RC-<需求号>-force-updated-<yyyyMMdd>`）再 `reset --hard origin/<branch>`，或 rebase。
- **本地路径 remote（bundle 或本地仓目录）是第五类持久失败**：典型表现一是 origin 指向已被清理的本地 `.bundle` 文件（首例 2026-11-06：`qc-ai` 的 `origin` 为 `/Users/jianzhu/.orca-migration-stage-20261015/final/qc-ai.bundle`），fetch 报 `fatal: '<path>' does not appear to be a git repository` + `fatal: Could not read from remote repository`；典型表现二是 `.worktrees/*` 独立克隆的 `origin` 指向本机另一仓目录（2026-11-25 实测：`.worktrees/his-release-merge/DFHIS-32671-sp19-20261105` 的 `origin` 为 `/Users/jianzhu/workspace/code/dongfang/his/web/lc/df-web-menzhenysz`），叠加陈旧分支时报 `couldn't find remote ref`。诊断一步到位：`git -C <repo> remote -v` 先看 `origin` 是否为本地路径，同时检查本仓是否已自带名为 `gitlab` 的真实 SSH remote（`qc-ai` 与上述 `.worktrees` 检出均已有现成 `gitlab` remote，可直接复用其 URL，不必猜或跨仓查找）。修复 = 用户授权并确认本地无未推送新提交后，`git -C <repo> remote set-url origin <真实远端>` 重指。
- **失败仓计数按 `==>` 块去重，不按 `fatal:` 行数**：同一个失败仓块内可能打出多条 fatal——`qc-ai` 同时有 `fatal: '<bundle路径>' does not appear to be a git repository` 和 `fatal: Could not read from remote repository`（2026-11-18 实测）。grep 出 9 条 fatal、Summary 只有 failed=7 时，先按块归并再与 Summary 对齐，别把同仓第二条 fatal 当新仓。
- **同一仓库在聚合工作区里可能有多个检出，用同仓兄弟检出做交叉验证**：`web/lc/df-web-vte` 与 `web/lc/df-web-vte-p2fix` 是同一前端的两个检出（2026-11-18）。df-web-vte 报 fast-forward 分叉时，p2fix 检出同一分支正常 fast-forward → 证明远端分支健康、问题纯在失败检出的本地状态（该次 ahead 4 / behind 25 + 未提交 README/docs），结论直接写"本地分叉"而不必再 fetch 远端取证。排查 fast-forward 分叉与 couldn't find remote ref 两类失败，都可先看有没有同仓兄弟检出作对照。
- **整轮几乎全部失败（`ok=0` 或只剩个位数成功）且各仓块里是同一句报错 = 全局连接故障，不是 N 个仓库各自出问题（第六类，2026-11-24 首现）**：先看去重后的报错分布，再决定要不要逐仓套前五类，不要一上来逐仓排查：
  ```bash
  grep -v '^==> ' /tmp/batch-pull.log | sed -E 's/^[[:space:]]+//' | sort | uniq -c | sort -rn | head -40
  ```
  - 2026-11-24 实例（会话 `1ac2ea70` 第 79、91、100 行）：`Summary: ok=0 failed=89 skipped=1 total=90`、exit 1。85 个 SSH 远端仓全是 `Connection closed by 198.18.0.52 port 22` → `fatal: Could not read from remote repository.`；2 个 HTTP 远端仓 `backend/base/df-his-api`、`web/lc/df-web-zhuyuanhsz`（远端 http://192.168.1.206）报 `fatal: could not read Username for 'http://192.168.1.206': terminal prompts disabled`（2026-11-25 SSH 恢复后已实证 `df-his-api` 属单仓 HTTP remote 凭据缺失，见第七类）；另外 2 个失败是与连接无关的常驻项（sp19 worktree 的 couldn't find remote ref、qc-ai 的 bundle remote）。85+2+1+1=89，与 Summary 对平。
  - `198.18.x.x` 是本机代理 fake-IP 段（auto-memory 2026-11-10 记过单仓同款瞬时报错 `Connection closed by 198.18.0.43 port 22`）。全量同款 = 连接到了代理但被关闭；“到 GitLab 的网络/代理链路不通”是**推断、未探测**（任务约定定位即停），报告写“疑似链路不通”，不写成定论，也不去逐仓 `git status`。
  - 报告口径：Summary 行 + 开头一句“整轮连接故障、本轮没有仓库被更新” + 按原因分组列失败仓（大组放进代码块整段罗列，既满足“报告失败仓名”又不刷屏）+ 点名哪些常驻失败本轮被连接故障掩盖、真实状态未知。不重试、不修复。
  - `Could not read from remote repository` 同时是第五类（bundle remote）的尾行，计数按 `==>` 块归并，qc-ai 那条不算连接故障。
  - 下次运行若恢复到常态（如 11-19 的 `ok=82 failed=7`、11-25 的 `ok=81 failed=8`），按一次性网络中断看待；若再次整轮同款失败，按持续性网络/代理问题上报，不要当仓库问题排查。
- **单仓 HTTP remote 非交互凭据缺失是第七类持久失败（2026-11-25 确诊）**：全量 SSH 正常拉取时，个别仓仍报 `fatal: could not read Username for 'http://192.168.1.206': terminal prompts disabled`（会话 `afdf066b` 第 152、164、218 行：`backend/base/df-his-api` 的 `origin` 配为 `http://192.168.1.206/df-his-backend/base/df-his-api.git`，非交互终端下无可用 HTTP 凭据；而同仓 SSH 地址 `git@gitlab.df-mic.com:df-his-backend/base/df-his-api.git` 可直接免密 `ls-remote`/`fetch`）。定位即停时归类为“HTTP remote 非交互凭据缺失”；用户授权修复时先 `git -C <repo> ls-remote <ssh-url>` 验证可达，再 `git -C <repo> remote set-url origin <ssh-url>` 切回 SSH（注意 linked worktree 共享 `.git/config`，修改会一并影响该仓所有 worktree），随后 `fetch --prune` 并按该仓实际主干（`df-his-api` 为 `dev`）切分支同步。

## 错误做法回顾
- 照任务提示在工作区根目录找 `./batch-pull-repos.sh` → 不存在，浪费一轮搜索。
- 直接前台跑脚本依赖工具回显 → 输出被截断，Summary 和失败仓信息全部丢失，只能重跑。
- 用 `| tail -60` 取输出 → Summary 因为排在最后一行而幸存，失败仓明细被切掉，误以为"已经拿到结果"，脚本白跑两遍（2026-11-17）。
- 把输出中的 fatal 行当失败清单 → 把瞬时网络抖动误报为失败仓。
- 加载了 `.claude` 过期副本 → 照旧命令追加 `; echo exit=$?` 或后置解析脚本，后台完成通知报 `exit code 0` 而脚本实际 `exit=1`（2026-11-24、11-25、11-26 连续复现）。
- 用户说“以服务端为准”就不核查本地/远端提交时间线直接全量 `reset --hard` → 会误删远端尚无的较新本地提交与工作树改动（2026-11-25 `qc-ai` 核查拦下，用户确选暂不改动）。
- 清障后复测重跑漏传大超时（沿用 120s 默认）且在脚本后接 `rc=$?; echo ...; python3 ...` → 跑满 120s 转后台且完成通知再次误报 `exit code 0`（2026-11-25 会话 `afdf066b`）。

## 关联技能
- `his-release-merge`：其"原始仓库只读、禁止 pull"原则针对发版合并操作；本技能的整仓 pull 是定时任务明示授权的维护例外，两者不冲突。
- `his-repo-change-inventory`：用户要的是"某需求改了哪些仓/分支/几次提交"时走那个技能（只 fetch 不 pull、按 patch-id 去重计数），不要用本技能的整仓 pull 去满足盘点需求——多仓普遍有脏工作区/分叉，pull 会制造冲突。
