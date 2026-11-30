---
name: qc-ai-client-release
description: qc-ai HIS 智能体桌面客户端的自动更新管线与平台化发布。用于 electron-updater 下载停滞/无进度排障、手写 latest.yml/latest-mac.yml feed、版本号规则、mac 通道 ad-hoc 构建；以及平台控制台「客户端发布」（上传/发布/灰度 stable-beta/下载统计/节点下发/种子镜像导入）的链路口径与部署坑。触发词：检查更新、下载进度不显示、正在后台下载、客户端发布、灰度、latest.yml、update feed、客户端上传更新功能。桌面端本地构建/打包/安装排障见 [[qc-ai-desktop-client]]。
---

# qc-ai 客户端自动更新与平台化发布（2026-09-24 实证，0.1.2609237–2609242）

## 下载停滞/无进度：先查网络中间设备，别在渲染层空查

**事故证据**：Windows 客户端 v0.1_260923.7 下载 0.1.2609239 时状态永久停在「发现新版本，正在后台下载…」，无进度无报错。服务端 feed（yml/blockmap/Range）全 200/206 正常，`ss` 证实零字节在传。

**根因**：医院网络中间设备静默挂死差异化下载（blockmap Range 分段）的连接；electron-updater 对下载无任何超时，无限等待。进度推送代码链路本身是好的。

**自愈三件套（0.1.2609240，commit ac9759e，main.js）**：
1. `disableDifferentialDownload=true`——全量 GET；blockmap 从此不需要，feed 目录每版只放 exe + latest.yml 两件。
2. 停滞看门狗：90s 无字节进展自动 cancel + 重新 `checkForUpdates`（≤3 次，之后报「更新包下载多次无响应」）；download-progress/update-available 事件重臂，手动检查重置计数。
3. electron-updater logger 落盘 `api-logs/updater-<日期>.log`（复用 _apiLogQueue）——打包 win 上 console 不可见，日志是唯一现场。

**排障口径**：先取现场 `api-logs/updater-日期.log` + 服务端 `ss` 在传连接列表，再怀疑代码。

**2609237 前置**：`download-progress` 事件节流（≥1s 或 ≥5% 才推渲染层 IPC），渲染层面板显示进度条+速度；`update-downloaded` 出「立即安装新版本」按钮，不点则退出时自动装（自 qc-ai-desktop-client 并入，2026-10-26）。

## feed 格式铁律（手写 latest.yml 时）

- 用 electron-builder canonical 格式（顶层 path/sha512/size + files[] 数组）；sha512 = 二进制 digest 的 base64 **单行**——shell openssl base64 会 64 字符折行毁掉 yml，用 python 算。
- `files[].url` 与 `path` 必须带 `file/` 前缀（8574b40）：electron-updater 相对 feed URL 解析，节点下载端点是 `/api/v1/client/updates/{platform}/file/{file_name}`，裸文件名会 404。
- 上传顺序 exe → latest.yml，传完再通知用户（窗口期点检查更新会 404）。
- 版本号正则 `^\d+\.\d+\.\d{6}\d?$`：同日修订只能是数字，字母后缀（如 0.1.2609242b）被 422。
- **版本提交必须成对改 `version` 与 `displayVersion`**（2026-09-28 实证）：界面版本号（设置页/底栏 `@dongfang 版本`）经 `get-app-version` 优先读 `package.json.displayVersion`，只 bump `version` 会导致界面显示旧版本号（0.1.2609281 发布漏改，UI 仍显示 v0.1_260924.2，补发 0.1.2609282 才纠正）。displayVersion 格式：`v0.1_<yMMdd>.<当日修订>`（如 0.1.2609282 → v0.1_260928.2）。
- 1.10 下载中心 latest.json 的 `downloads.*.path` 必须是**无前导斜杠**的相对路径，否则 `_safe_release_path` 返回 None、产品卡消失（/downloads/his-ai-assistant/windows 404）；size/sha256 用服务器端 stat/hashlib 实算，勿硬编码勿占位符。
- **构建不产 latest.yml**（自 qc-ai-desktop-client 并入，2026-10-26）：`npm run dist:prod` 无 publish target，feed 必须手写；`path` 与上传后改名的 exe 文件名一致，sha512 对改名后的文件计算。
- feed 目录两件套 `latest.yml` + exe（2609240 起差异化下载已关不需 blockmap；≤2609239 老包拉更新仍会请求 blockmap，多传无害）；1.10 静态目录 `static/downloads/his-ai-assistant/update/win/`（Flask `/static/` 直出），feed 与下载中心双轨并存；验证三查 = latest.yml 可达、exe sha256 与本地一致、老包 blockmap 200。

## mac 通道（f7ae782）

- feed 文件 `latest-mac.yml`、产物 zip；客户端 `deriveConfigFromBaseURL` 按 `process.platform` 推导 `/api/v1/client/updates/{win|mac}`；显式 `updateFeedUrl`（OSS/CDN）仍可覆盖。
- ad-hoc 联调构建口令：`QC_MAC_ALLOW_ADHOC_PACKAGE=1 CSC_IDENTITY_AUTO_DISCOVERY=false npm run dist:mac:qc199`（after-sign 脚本无此 env 拒绝未签名包）。
- 未签名 mac 包自动更新在安装阶段必败，真正生效仍需 Developer ID 签名。

## 平台化客户端发布架构（P1+P2，2026-09-24 上线 1.54）

控制台（qc-web-vue3 ant-design-vue，`/platform/client-release`）→ platform-server（FastAPI + alembic，存盘 + DB 元数据，版本不可变）→ 推字节到各医院 qc-server 节点（`POST /api/v1/platform/client-release/apply`，X-QC-Client-Key/X-Client-Sha256 等头，节点校验 size+sha256 后原子落盘）→ 节点供 feed → 客户端零配置从 baseURL 推导。医院客户端只能到本院节点，绝不直连平台。

**灰度口径**：版本带 channel（stable/beta）；节点用 `CLIENT_RELEASE_CHANNEL` env 订阅，feed **实时计算**「最新已接收且 channel ∈ {stable, 本节点通道}」的版本（不在 GET 时写库；回滚=重推并刷新 received_at）；beta 推全节点但只在 beta 节点点亮。下载统计走节点 `download_count` 自增 + 平台按需拉取合并（`receipts?with_stats=true`），不回推，回执 append-only。

**挂卷方案被用户否决（教训）**：第一版用 bind 卷持久化平台 `/app/data`，用户明确拒绝——「挂卷很麻烦，每次发布怎么挂卷？每个服务器地址都不一样」。**正确做法=种子烤进镜像**：发布数据（manifest.json + `<platform>/<version>/<file>`）随平台镜像 `COPY seed/client-releases /app/seed/client-releases`，容器首启幂等导入并自动下发节点（已有=跳过、缺字节=补齐、内容冲突=不覆盖），挂卷从此只是可选保险。

**验收与凭据（自 qc-ai-desktop-client 并入，2026-10-26）**：license remap feature_key `client_release` → `llm_chat`；验收三件套 = 推送回执 `ok`（applied_version 一致）+ 节点 feed 200 + feed 吐出字节 sha256 与发布包一致（首轮 90882198 字节全过）。commits：一轮 158c282（platform-server）/ 1c1ad78（qc-server 节点）/ ebbaee1（客户端 feed 推导）/ bb72f65（控制台模块）；二轮 7f6c227（platform）/ 43d80a7（节点）/ a756697（控制台平台页签+通道）/ f7ae782（客户端 darwin）/ c6f2185（push 汇总兼容 dict 与 ORM 行）/ 8574b40（files[].url 前缀热修）。

## 部署坑

- overlay 镜像打种子时 FROM 必须用独立中间 tag（如 `-base`）再覆盖正式 tag，否则 COPY 套娃（`/app/seed/client-releases/client-releases/...`）。
- 平台容器 uid 10001/gid 999：docker cp 或卷恢复出来的目录属 root，上传 500 PermissionError——`docker exec -u root ... chown -R 10001:999 /app/data/client-releases`。
- alembic 迁移有 schema-only 测试门禁（禁 `op.execute`/INSERT）：改表用 `op.batch_alter_table`（sqlite 不支持直接 ALTER CONSTRAINT）；模型字段宽度必须与迁移一致（`alembic check` 抓 drift）。
- admin_api.py 新增 import 注意与 mcp_plugin 同名函数碰撞（`publish_readiness` 静默覆盖 → `as client_release_readiness` 别名）。
- jsdom 测 ant-design-vue：a-table 空态文案不进 `wrapper.text()`（断言 `findComponent({name:'ATable'}).props('dataSource')`）；a-modal teleport 到 body（断言 `document.body.textContent`）。

关联：[[qc-ai-desktop-client]]（本地构建/打包/安装排障与下载中心发布流程）；部署现状与 dogfood 数据见项目记忆 client-release-mac-beta-live、client-published-192-168-1-10。


## 默认交付必须发布最新客户端（2026-09-30 用户明确要求）

用户指出修复到 260930.4 但平台 Windows current_version 仍为 260929.3。客户端修复/功能交付默认包含：最新 master 源码与 package.json 版本对账 → prod 正式包构建 → app.asar 内嵌版本/SHA/dirty:false/桥契约校验 → 平台上传并 stable 发布 → 推送回执与节点 feed/字节哈希校验。用户本指令已授权后续该项目客户端交付的标准发布链，不反复询问是否发布；不包含无关服务发布或安全门禁绕过。无 Developer ID 时仅推进 Windows 正式发布，macOS 依 his-ai-release 签名门禁报告阻断。


### 下载中心同步与平台版本独立显示（2026-09-30）

用户明确要求 192.168.1.10:18800 也同步最新客户端，不能只发布 1.54 平台。默认交付同时更新医院平台 stable/节点 feed 与 1.10 产品 latest.json、releases.json、update/win/latest.yml，并对两处真实下载的字节验 SHA-256。1.10 用静态 feed，url/path 是同目录安装包名；医院节点 feed 则用 file/ 前缀，勿混用。正式 Mac 缺 Developer ID/公证时遵循 his-ai-release 门禁，保留旧 Mac 产物，但给每个平台 downloads 项写各自 version；下载中心 orca_release_downloads._normalize_download 保留 version，capability.html 优先 download.version，防止 Windows 升版后 Mac 旧包被错误标成新版。修改模板后仅重启 hermes-bot-manager.service 以清 Jinja 模板缓存，备份元数据及模板；不碰 Orca 产品安装包。


## 复用构建目录的依赖嵌套（2026-10-30）

Windows Linux 构建脚本 `cp -a /previous/node_modules /project/node_modules` 只可在目标不存在时执行。复用目标会生成 node_modules/node_modules；electron-builder 可能生成缺少更新器依赖的 ASAR，静态版本/hash/合同校验仍通过。构建必须使用独立新目录并在复制前后断言不存在嵌套目录。verify-his-release-artifact 已增加永久拒绝此布局的守卫（b7e16d6b）。

发布顺序必须是：从实际 EXE 提取 ASAR → 版本/源码/布局核验 → 用包内 electron-updater 对真实候选字节完成本地下载 → 才上传并激活平台和下载中心 → 真实医院 feed 再验下载。不能先发布再跑包内更新器。若已激活后发现坏包，使用平台标准 rollback（新意图及节点回执），下载中心持锁原子恢复备份元数据；保留不可变坏版本字节供审计，发新修订号，不覆盖原版本。
