---
name: dfhis-199-release
description: DFHIS 199 本地 15.3 预发布与 5188 HIS 发布助手流程。用于“发布 199”“5188 发布”“更新预发布版本”、检查或临时修改共享 2sftp Job 分支与上传目录、执行构建下载更新并回读结果；发布后必须恢复共享 Job 临时配置，业务验收不能由版本更新状态替代。
---

# DFHIS 199 本地15.3预发布加速发布

199 环境（`http://192.168.199.101:8015`）通过 `192.168.1.10:5188` HIS 发布助手发布。用于「发布 199」「5188 发布」「更新预发布版本」时；也用于改 Jenkins 共享任务分支后发布。

## 凭据（已就位，不再问用户）

- 本机凭据文件 `~/.agents/credentials/his-local-15-3-preprod.json`（`baseUrl/username/password`，0600）；脚本自动回退读取。
- `release-admin` 是系统管理员，可用 `/api/jenkins/batch-update` 临时改共享 `*-2sftp` 任务的分支/上传目录。
- 发布助手默认目标 `release_2.15.3_250515` + `/root/DFHIS/HIS更新/测试中版本/`；`automation.download/publish` 均为 true，发布完成会驱动运维系统下载并更新服务。

## 快速流程（推荐，不再重复 inspect）

1. **凭据**：直接读上面的本地 JSON 登录拿 Cookie，不要重新问用户。
2. **服务→Job 映射**：`/api/services` 返回全部 `*-2sftp`；常见映射：
   - `web-menzhenysz-2sftp` → `df-web-menzhenysz`（产出 `04.zip`）
   - `web-guahaosf-2sftp` → `df-web-guahaosf`（产出 `23.zip`）
   - `jj-guahao-2sftp` → `df-mic-jj-menzhen`
   - `lc-menzhenjz-2sftp` → `df-mic-lc-menzhen`
   - `ykf-jichuyw-2sftp` → `df-mic-yaokufang`
   - `winbff-guahaosf-2sftp` → `df-bff-guahaosf`
   - `winbff-linchuangmz-2sftp` → `df-bff-lingchuangmz`
   - `winbff-linchuangzy-2sftp` → `df-bff-lingchuangzy`
   - `agg-*-2sftp` → `df-agg-*`
3. **检查分支/目录**：`check --services "<svc1,svc2>" --state <state.json>`；`check` 只读校验，返回各 Job 的实际分支和上传目录。若某 Job 不在 15.3 主线/测试中版本，需要先批量改配置（见下）。
4. **发布**：`execute --services "<svc1,svc2>" --state <state.json> --allow-mutations --confirmation BUILD`。
5. **轮询**：`task --id <taskId> --state <state.json>`；直到 `done.ok=true`。每段约需：构建 1–3 分钟/服务、程序下载约 4 分钟、版本更新约 8–10 分钟，整单 5 个服务约 20 分钟，2 个服务约 15 分钟。**不要**把等待轮询放进前台 sleep 里塞回会话；用 Bash `run_in_background` + `disable_timeout` 或后台通知。

## 加速要点（实测 2026-11-18）

- 分支/目录已经正确的 Job 可直接 `execute`，省掉一次 `check`。
- 修改共享任务配置后再发布：调用 `/api/jenkins/batch-update`（POST，JSON `{serviceNames:[<jobName>],branch,uploadDir}`，只支持 `*-2sftp` 名，不是仓库名）；把旧值记录到需求目录，**发布完成或中止后立即恢复并回读确认**，不得把临时切换留在共享任务上。
- 已存在的共享任务不能接受 CLI `--branch` 覆盖；必须先把 Job 配置改到目标分支+目录才能 `check` 通过。
- `runtime.activeRun` 非空时不能发起新发布，先 `task` 轮询到 `done`。
- 版本更新阶段卡在 `已选择服务器版本目录`/`等待更新服务完成` 属于正常；只有 `Target page ... has been closed` 这类错误才算失败（前次 `15.3_20261118_11` 即失败在此）。

## 验证线上版本

- 运维系统 API `http://192.168.199.100:10081/api/**` 需要 `satoken` 登录态，本机无现成凭据；发布助手事件里 `运维系统版本更新.ok=true` + `已更新` 字样即可作为已生效证据。
- 需要业务级证据时，用 `dfhis-e2e-reuse` 的登录配方 + 真实接口（如 `verify-refund-199.js`）在 199 上跑；不要以"已更新"冒充业务验证。

## 坑

- `check`/`execute` 的 `--services` 支持短名（自动补 `-2sftp`），但必须存在于 `/api/services`；写错名报 `Missing/ambiguous service`。
- `execute` 需要 `--allow-mutations` 和 `--confirmation BUILD`，否则脚本拒跑。
- 有进行中的 shared task 时 `activeRun` 非空，新的 `execute`/`check` 会报 `Another shared task is active`，只能等待。
- `node` 本机是 22.23.3；脚本 fetch/AbortSignal 可用。
