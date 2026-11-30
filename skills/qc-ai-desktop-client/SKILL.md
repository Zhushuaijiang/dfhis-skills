---
name: qc-ai-desktop-client
description: qc-ai 桌面客户端（code-qc-client-vue3 / HIS智能体助手，Electron）本地构建、打包、安装与运行排障。用于 mac 上 App 被系统杀/闪退/exit 137/Gatekeeper AMFI 拦截、安装包环境装错（外网 vs 192.168.1.54 内网）、prod 包直连报 401（X-QC-Client-Key 集成密钥口径）、直连鉴权三层链 400/403（X-Platform-App-Id/X-Hospital-Id）、qcClientEnv 烧录环境与演练包、医院专属 Windows 安装包（hospital-packs/dist:hospital）、electron-builder 打 DMG/目录包、asar extract-file 校验内嵌配置、1.10 下载中心手工发布（latest.json）、品牌图标可配置（render-app-icons.js/signAndEditExecutable:false）、本地测试桥端口 17888。electron-updater 更新管线与平台「客户端发布」/灰度/feed 链路正本在 qc-ai-client-release，勿在本技能找发布细节。门诊推荐诊断必须同一张卡同时给出西医 ICD 和中医病名加证候，只有「只给出中医诊断」或「不要推荐西医」才只出中医。
---

# qc-ai 桌面客户端本地构建与 macOS 运行排障

项目：`~/workspace/dongfang/his/qc-ai/qc-ai/code-qc-client-vue3`（Electron，App 名"HIS智能体助手"）。
环境配置三份：`config.prod.json`（**2026-09-24 起默认 `http://192.168.1.54:3199`**，此前为公网 `https://qc.zhushuaijiang.cn`）/ `config.test.json`（内网 `http://192.168.1.54:8001`）/ 本地。本地桥固定 `127.0.0.1:17888`。

## 坑1：macOS Gatekeeper/AMFI 拦截未签名 App（两轮返工教训）

**场景**：本机（无开发者证书分发）启动自建 .app，秒退/被杀，弹"App 已损坏，无法打开"。

**错误做法**（2026-08-15 第一轮，隔天复杀）：
- 把 .app 解压到 `/tmp/` 或直接用 `release/mac-arm64/` 产物，只清隔离属性（`xattr -d com.apple.quarantine`）后 `open` 启动——当次能起，**隔天被内核 AMFI 直接 SIGKILL（exit=137），二进制随后被安全机制清除**。`spctl` 显示 rejected。这些目录下无论怎么 ad-hoc 重签都会被杀，不要反复试。

**正确做法**（2026-08-16 验证稳定）：
1. 构建正式 DMG（canonical 工艺产物）；
2. 从 DMG 把 .app 拷到 `/Applications`（系统已信任的安装位置）；
3. `xattr -cr "/Applications/HIS智能体助手.app" && codesign -f -s - --deep "/Applications/HIS智能体助手.app"`；
4. 直接启动二进制（`Contents/MacOS/HIS智能体助手` 后台跑，日志重定向 /tmp）。

与 0.1.260726 当初安装成功路径一致。旧版先备份（如 `HIS智能体助手.app.bak-<版本>`）再覆盖。

**判定证据**：进程 exit=137（SIGKILL）+ `spctl --assess` rejected → Gatekeeper/AMFI，不是第三方杀软（那类是弹窗拦截/文件隔离，见 `code-qc-client-vue3/docs/杀软误报与代码签名指引.md`，该文档只覆盖 Windows）。另注意杀软会反复删 node_modules 里的未签名 Electron 运行时二进制——开发模式跑不起来的常见根因。

## 坑2：发布 DMG 是 prod 配置，本地测试必须重建 test 包

**场景**：本地装好的 App 对话报 TLS 错误（`qc.zhushuaijiang.cn ... disconnected before secure TLS connection was established`）。

**根因**：环境标识 `qcClientEnv` 在**构建时**由 `-c.extraMetadata.qcClientEnv` 烧进 app.asar 的 package.json（detectAppEnv 优先级：`QC_CLIENT_ENV` 环境变量 > 内嵌 qcClientEnv > NODE_ENV）。发布到下载中心的 DMG 用 prod 构建——把它装到内网测试机上就是装错了环境。

**正确做法**：
1. 本地测试重建：在 `code-qc-client-vue3` 跑 `npm run build`（`package-electron.js --dir` + `qcClientEnv=test`）。`package.json` 的 `mac.target` 仍是 dmg/zip 时，`after-sign-macos.js` 会把 `--dir` 也当成分发包并拒绝无 Developer ID 签名；本地无证书时必须走脚本里的 `QC_MAC_ALLOW_ADHOC_PACKAGE=1`，不要直接 `electron-builder --mac` 打 DMG。
2. 验证内嵌标识（勿凭记忆断定），**必须在临时目录里抽**（原因见坑3）：
   ```bash
   d=$(mktemp -d) && cd "$d" && npx asar extract-file "<项目绝对路径>/release/mac-arm64/HIS智能体助手.app/Contents/Resources/app.asar" package.json && grep qcClientEnv package.json
   ```
3. 替换 /Applications 后按坑1 重签再启动；终验可再（在临时目录）asar 抽 `config.test.json` 确认 `baseURL: http://192.168.1.54:8001`。

## 坑3：`asar extract-file` 把文件抽到当前目录——在项目根运行会覆盖项目同名文件（同会话踩了两次）

**场景**：在 `code-qc-client-vue3/` 根目录跑 `npx asar extract-file <asar> package.json`（或 `config.prod.json`/`config.test.json`）校验打包产物内嵌配置。

**错误做法**：直接在项目根执行——`extract-file` 把抽取的文件写到 **CWD**，与项目同名即静默覆盖 `package.json`/`config.*.json`；事后 `rm` 清理又容易把项目原文件一并删掉。2026-08-16 两次踩中：症状是全量测试突然挂 4 个用例（`package.json`/`config.test.json` 被毁）或 `git status` 冒出已跟踪文件改动，均在用户报错/跑测试后才发现。

**正确做法**：先 `cd "$(mktemp -d)"` 再 extract-file（asar 路径写绝对路径），不要在项目根抽。若已损坏：`git checkout -- package.json config.test.json` 可完整恢复。

## 坑7：同一界面版本号不能证明安装的 App 是最新代码（2026-08-24 回归）

**场景**：源码已合入“文档上下文 + `workflow_actions` 动态下一步”，但现场截图仍只有旧版固定“病历草稿”，且生成结果只使用 HIS 空模板。已安装 App 的 `CFBundleShortVersionString` 与新包相同，若仅看页脚版本号会误判为“已更新，只差重启”。

**根因**：`package.json`/`Info.plist` 的显示版本未随该热修复变化；此前安装的是旧构建目录中的 App。显示版本只说明发布编号，不能证明 `app.asar` 内包含当前提交和渲染层代码。2026-08-24 又暴露了更深一层：远端 `origin/master` 的 clean 工作区比本地 `master` 落后 6 个已提交功能，另有一批未提交的漫游记忆/UI 实现；直接用远端 clean 基线打包，反而把较新 App 降级了。另一个容易误报的点是：为隔离构建临时软链 `node_modules` 后才运行 `write-build-info.js`，该未跟踪软链会让构建记录变成 `dirty`。

**交付闸门**：

1. 打包前先四方对账：本地 `master`、`origin/master`、当前安装 App 的 `build-info.json`、工作区 `release` App 的 `build-info.json`。比较 Git 祖先关系和功能标记，先把本地主分支上真实的新功能高质量提交、合并远端、全量回归并推送；不得以“远端 clean”代替产品基线判定。本仓库用户已明确要求直接在 `master` 修改，不再为日常修复切功能分支或以隔离 worktree 代替主分支基线。
2. 主分支提交后，在客户端目录无额外未跟踪项时执行 `node scripts/write-build-info.js`，必须得到目标 `buildSha` 且 `dirty:false`。不要在生成身份前创建未跟踪的 `node_modules` 软链。
3. 在临时目录解开**最终安装到 `/Applications` 的** `app.asar`，同时核验：`package.json.qcClientEnv === "test"`、`build-info.json` 的 SHA/clean 状态、`config.test.json` 指向 `http://192.168.1.54:8001`，以及渲染 bundle 含 `workflow_actions` / `推荐病历` / `推荐体征`。动态按钮属于 renderer，不能只在 `main.js` 搜索。
4. 关闭旧 App 后先备份旧 `.app` 和 `assistant-conversations`，再替换、`xattr -cr`、ad-hoc 重签、`codesign --verify --deep --strict`、启动并检查 `127.0.0.1:17888/health`。重签可能使旧 safeStorage 密钥不可用，备份和不可读密文隔离仍是必做项。
5. 对医生的结论应报“已安装的构建 SHA + 运行态桥健康”，不要只报页脚/`CFBundle` 版本；若形成对外可下载发布，仍应单独递增显示版本以避免人工核验歧义。

## 坑4：footer/header 是 `-webkit-app-region: drag` 拖拽区，里面放按钮必须显式 `no-drag`（2026-08-18 设置齿轮点击无效）

**场景**：给主窗口底部状态栏（`.app-footer`）加设置齿轮按钮，渲染正常、hover 正常，**点击完全无响应**。

**根因**：`.app-footer` 整区设了 `-webkit-app-region: drag`（main.css），拖拽区内的子元素点击被 Electron 窗口拖拽吞掉。main.css 注释里早有同类记录（header 不要在父容器设 drag）。修复：按钮样式加 `-webkit-app-region: no-drag`；`test/vue_main_review.test.js` 有静态回归测试守护。

**验证 Electron UI 真实点击（无需 macOS 辅助功能权限）**：Orca computer-use 没授权时，用 Chromium CDP 代替——启动 app 时加 `--remote-debugging-port=11337`，`curl :11337/json` 拿页面 ws，Node（v22 内置 WebSocket）发 `Input.dispatchMouseEvent`（mousePressed/Released，走真实输入管线，能命中 app-region 测试）+ `Runtime.evaluate` 断言 DOM。**验完务必不带调试端口重启**（开端口是安全隐患）。DOM 的 `.click()` 绕过原生命中测试，证明不了拖拽区问题，必须用 dispatchMouseEvent。

**同一入口的可见性回归（2026-08-24）**：底栏从深色渐变改成浅色主题表面后，`App.vue` 的 `.footer-settings-btn` 若仍用白色图标（`rgba(255,255,255,.85)`）+ 透明背景，会在右下角几乎隐形，即使按钮和 `no-drag` 接线都正确。必须把控制件作为独立可见元素：至少 `32×28px` 点击区、主题色前景、半透明主题色底与边框，并为 hover/focus 提供反馈；不要只靠 hover 才显示。回归测试同时断言尺寸、主题色 `color/background` 与 `-webkit-app-region: no-drag`。

**主窗口默认贴在光标所在屏幕右侧（2026-09-29）**：HIS 打开助手时，380×840 的主窗口没有坐标，系统把它放在中间，挡住门诊病历。`createWindow` 在首次显示前用 `mainWindowRightBounds` 贴到该屏工作区右缘，上沿留 12px；矮屏或窄屏把窗口收进工作区。`showWindow` 不再改位置，医生拖走后保持。回归：`test/main_window_placement.test.js`。不要把这次默认位置做成每次弹出都吸回右侧，也不要因此默认打开图钉置顶。

**无边框主窗口拖动不能用渲染层 `screenX` 兜底（2026-08-26 返工）**：主窗口只有标题左侧一小块 `drag` 时，小窗里医生很容易按到非拖动区，表现为“经常按住不能移动”。一度尝试在 renderer 捕获 pointer，用起始 `screenX/screenY` 计算偏移后通过 IPC 调 `BrowserWindow.setPosition`；窗口移动会同步改变 renderer 的屏幕坐标，形成正反馈，真实鼠标可把窗口瞬间推到屏幕边缘。正确实现是让完整 `.header-primary-row` 使用 Electron 原生 `-webkit-app-region: drag`，标题/Logo 继承拖动，`.header-right` 及其全部按钮、菜单显式 `no-drag`，并用静态测试守护。真实验收必须从只拖动区域发出系统鼠标 down/drag/up，再比较窗口前后 bounds 是否等于拖动增量；CDP `element.click()` 只能验菜单逻辑，不能证明原生拖动。

**全局字号用 CSS `zoom` 时不要反向放大 body（2026-08-26）**：为小/中/大字号设置 `body { zoom: var(--ui-scale) }` 已会调整布局视口；若再写 `width/height: calc(100% / var(--ui-scale))`，大号字体会出现右侧和底部空白。body 保持 `width/height: 100%`，只施加 zoom；运行态同时量 `innerWidth`、body/patient-card `getBoundingClientRect()` 并配截图，确认视觉宽度铺满。字号偏好持久化到 localStorage 后，应在大号和恢复中号两档各验一次，并以无调试端口的正常启动收尾。

## 本地 AI 会话记录：必须加密 JSONL，并按临床范围隔离（2026-08-22）

### 质控导航失效和会话全零（2026-10-30）

- “病历质控”高亮但仍显示 AI 对话时，先查实际 Vue 根节点：`AssistantWorkspace` 若新增同级 `AppDialog` 变为多根 fragment，父组件上的 `v-show` 不会生效，且未知 `activePanel` 会回退 AI 对话。应让整个组件保持单一元素根，同时继续挂载以保留未发送草稿；真实组件的 `v-show` 切换和草稿保留要用行为测试验证，不能只用正则断言父组件存在 `v-show`。
- 会话 JSONL 报损坏时，先无明文地统计文件长度、JSON 结构、零字节数和摘要，分别检查用户指定的机器、可用备份与密钥。2026-10-30 Windows 现场文件保留原长度却全部为零，不能从全零内容恢复历史，也不能用另一台 Mac 的会话冒充恢复。用户明确无需备份后，确认文件完全为零再重置，用户实测新建后核验加密 JSONL 可写；历史不可恢复需如实说明。
- 存储层对坏行应保留原始字节、允许读取其余完好 scope；正式写入先 fsync 临时文件并复核字节，再原子替换，损坏临时写不得覆盖原文件。仍须声明存储故障根因未证实，完整业务和真人操作验收不能由单测替代。

**来源**：HIS智能体助手需要像 Codex 一样在重启后恢复会话，用户明确纠正了“自动推断会话分类”的产品假设：分类必须由医生手工创建和移动。

**实现规则**：

1. 使用主进程 `assistant_conversation_store.js`，通过 Electron `safeStorage` 加密后写入 `userData/assistant-conversations/assistant-conversations.jsonl`；JSONL 中仅可见不可逆 scope hash 和密文，标题、消息、患者标识、文件夹名称均不得明文落盘。
2. 安全存储不可用（包括 Linux `basic_text`）时必须 fail closed：不保存，不能退回 plaintext/localStorage。目录权限 `0700`、文件权限 `0600`，原子 rename 写入。
3. 会话作用域固定为操作者、医院、患者、就诊、就诊场景；无患者的普通助手使用操作者 + 医院 + `workspace` 的 standalone 作用域，绝不与患者会话混用。
4. 持久化文字消息、可导入推荐卡，以及会话标题、服务端 conversation id、手工文件夹。推荐卡含诊断、医嘱、组套、体征、病历回写、治疗方案，以及已导入下标和短摘要；只留白名单字段。附件原文、工具结果、workflow 按钮、语音录音、输入草稿、运行中请求不落盘。上限：30 天、32 个 scope、每 scope 100 个会话、每会话 50 条消息。
5. 侧栏提供手工新建/删除文件夹、会话重命名、移动、单条删除和当前患者全部清空；删除文件夹时只把会话移至“未分类”。不要调用模型或关键词自动分类。
6. 新 IPC 必须同时满足 `main.js` 的 `assertTrustedIpcSender` 和 `preload.js` 页面白名单；回归至少覆盖密文不含病历明文、scope 隔离、删除、旧 v1 文件迁移和安全存储不可用。
7. **Vue 状态跨 IPC 不能直接传 `ref`/reactive 数组**：Electron structured clone 会报 `An object could not be cloned.`。发送前必须将 folders、collapsed ids 等显式映射/展开为普通 JSON 对象和数组；在真实安装包中检查页面没有该错误且 `assistant-conversations.jsonl` 会生成。该规则不限于会话存储：DFHIS-31942 的跨文书复用曾把 `documentReuseSelectedIds.value` 直接作为 `mapping_ids` 传给 IPC，导致医生点击“应用到当前草稿”后克隆失败；应写成 `[...documentReuseSelectedIds.value]`（嵌套对象则递归转普通 JSON），并用最终安装包真实点击正向写回路径，静态测试只验证按钮接线不够。
8. 恢复本地会话是异步的：恢复完成前禁用新建文件夹、重命名、移动、删除和新会话，避免晚到的 load 覆盖用户刚做的操作；这类结构变更应同时立即写盘，不能只依赖 400ms 防抖。
9. **默认不恢复上一会话**（2026-08-22 产品口径）：首屏固定创建空白新会话，用户点击会话列表后才调用 `assistant-conversation-list` 读取标题/文件夹/时间索引；选中历史会话才调用 `assistant-conversation-load-thread` 取正文。索引读取在主进程只解密当前 scope 的 JSONL 行，未加载正文的会话在结构保存时必须保留原有消息，不能写空覆盖。
10. **切患者后推荐卡仍须可勾选导入**（2026-09-29）：`AssistantWorkspace` 以 `assistant-scope-${scopeRevision}` 重挂，内存里的 `recommendations` / `treatmentPlans` 会丢。展示正文在落盘前已剥掉 json 围栏，只存 `text` 时切回来就变成不能导入的纯文本。保存与 `assistant_conversation_store.normalizeMessage` 必须经 `assistant_persisted_cards.js` 带上卡片白名单；索引保存（`messagesHydrated: false`）不得把已落盘卡片覆盖掉。已经只剩纯文本的旧会话补不回卡片，需要重新生成。回归：`test/assistant_conversation_store.test.js` 与 `test/chat_recommendations.test.js` 的「切患者」用例。

## 文档已读后的动态下一步：原文不能只留在首轮请求（2026-08-24）

**场景**：医生上传并阅读 DOCX/PDF 后，AI 回答已经引用了文档内容；点击底部固定的“病历草稿”却只把当前 HIS 的空模板和聊天摘要送去生成，结果草稿为空或漏掉附件事实。截图中的回答还会写“请回复‘回填病历’”，迫使医生手输命令，动作与 AI 结论脱节。

**根因**：`sendChat` 在首轮请求完成后清空 `thread.attachments`，而会话持久化又正确地不保存附件原文；后续病历草稿只扫描 `AssistantMessage.text`，拿不到只在主进程首轮提取过的附件文本。把文档正文持久化到聊天记录虽能“修复”功能，却会违反本地会话的最小保存边界。

**正确实现**：

1. AI 最终回答可追加受控 `workflow_actions` JSON 围栏（如 `record_draft`、`verify_document_match`、`visit_history`）；前端仅解析白名单 type，按钮文案和行为由客户端固定，未知项丢弃。不要根据回答里恰好出现“回填”等文字用正则猜行为。
2. `record_draft` 只生成待确认的可编辑草稿，绝不直接写入 HIS；草稿卡片仍由医生核对后显式点击回填。
3. 将本轮**已发送文档**仅保存在 renderer 的非响应式内存 Map，并按 `assistantMessageId + threadId` 关联；点该回答下的动作时再取回原始附件。切换患者、清空或删除会话必须清掉 Map。`serializeChatThreads` 不持久化附件原文；可导入推荐卡见「本地 AI 会话记录」第 10 条。
4. 草稿生成请求由主进程统一组装：实时读取当前 HIS 文书快照 → 再提取关联附件原文 → 补入近期对话 → 交给模板驱动生成器。服务端提示词需明确当前非空字段是基线，附件有明确事实时不能因模板为空而漏掉；冲突无法安全合并时保留当前值或留空。
5. 每次改动同时覆盖 turns 主链与 `/assistant/chat` 回落提示词；动态 JSON 围栏在 UI 被剥离，不得展示给医生。回归覆盖：白名单解析、JSON 隐藏、运行时附件不落盘、点击回填带附件、主进程读取当前文书并重新提取附件，以及服务端提示词。完成后跑客户端 tests/typecheck/build 与服务端 pytest。
6. 产品语义使用“推荐病历”，不要再把通用入口或动态按钮命名为“病历草稿/回填病历”；按钮表示生成预览，卡片内的二次确认按钮才叫“回填到当前病历”。协议层可继续保留 `record_draft` 以兼容旧端。
7. 当前 HIS 文书只能作为已有内容基线和冲突保护，不能单独产出推荐项。生成请求必须锚定用户点击的那条 AI 回答及其关联附件；主进程返回实时字段基线后，renderer 只展示相对基线新增或变化的字段。若模型只是复述初始模板，预览应为空并明确说明，而不能冒充 AI 推荐。
8. 冲突状态必须走结构化字段（如 `review_required: true`），禁止从回答自然语言正则猜测。有冲突但仍有可用内容时仍输出 `record_draft`，按钮显示“推荐病历（需确认）”，冲突字段保持当前值或空值；最终写入仍须医生显式确认。
9. 体征也复用同一动态动作原则：若本轮已有来源明确、属于当前患者的安全体征，AI 应直接输出既有 `vital_record` 确认卡，让医生一键“回填到生命体征区”。下一步接诊栏不再渲染「推荐体征」：静态按钮已去掉，`visibleWorkflowActions` 也会滤掉 `vital_recommendation`，避免模型吐出该类型时按钮又出现。解析层仍认识这个类型；真正写入仍走体征确认卡。
10. 点击 `vital_recommendation` 必须复用该回答关联的运行时附件 Map 与当前患者上下文，来源优先级为当前实时面板 > 当前病历 > 明确匹配当前患者的附件；不得混合冲突数值、不得从回答自然语言用正则抽取体征、不得直接调用 `vital.record`。动作只生成既有 `vital_record` 卡片，真正写入仍由医生显式点击卡片确认。
11. 客户端所有结构化协议必须共用同一围栏语法和已知根边界：兼容 `json` 大小写、语言标记前后空格及无标记围栏，但只有 `diagnosis_recommendation`、`order_recommendation`、`orderset_recommendation`、`vital_record`、`record_writeback`、`workflow_actions`、`task_todo`、`treatment_plans` 等已知根才可被消费。服务端目录、过敏和治疗方案守卫必须识别客户端能识别的全部格式，避免兼容格式绕过安全校验。
12. 已知协议根若结构无效或 JSON 被截断，不得退回 Markdown 原始代码盒；应隐藏协议块并生成对应的安全重试动作。未知普通 JSON 和不含协议标记的非法代码块保持可见。`vital_record` 只兼容扁平对象或恰好一个旧版 `items` 候选，绝不递归搜索或合并多个体征来源；提示词同时固定扁平 schema，兼容解析不能替代输出约束。
13. 协议改动的回归矩阵必须覆盖全部推荐类型、一个围栏内多契约、标准/大写/空格/裸围栏、数组根、空条目、截断 JSON、多个冲突体征候选，以及服务端对相同变体的目录/过敏守卫。发布后还要在最终安装的 `app.asar` 中查到兜底文案与卡片文案，并读回运行容器的守卫源码哈希；只验证理想格式或 `/health` 不算交付完成。

## 常用胶囊 = 本地个人技能（2026-08-22）

用户希望把已完成的会话任务沉淀成首页可点击的常用胶囊时，不能只把按钮存在渲染层或 localStorage；必须在主进程复用 `desktop_agent/skill_catalog.js` 的个人目录 `~/.dfworkbuddy/skills/personal/<id>/` 生成受控 `skill.json` 与 `SKILL.md`。这样胶囊既能在首页复用，也会进入下一轮智能体的本地技能目录。

**意图拦截必须本地短路，且说法要覆盖全（2026-08-23 事故）**：用户在对话里说「回写病历的操作固化成技能」，意图正则只认「做成/保存为/添加为…常用胶囊」没拦住 → 指令发给 LLM → turns 里模型循环调工具烧满 8 轮上限无正文 → 回落 `/assistant/chat` 又因患者上下文缺 operator 且该路径无兜底默认值，被服务端 400「客户端智能体请求必须提供 X-Operator-Id」。修复三件套：① 意图识别抽到 `src/shared/assistant/capsuleIntent.ts`（含「固化/沉淀/保存/存/创建(成|为)技能」说法与问句排除，可单测，测试 `test/capsule_intent.test.js`）；② `callClinicalAgentAtOrigin` 的 /assistant/chat 回落头补齐与 turns 同口径的 `|| 'doctor'` / `|| 'DOCTOR'` 兜底；③ 验证打包产物时不要 grep 函数名（会被压缩）或整句中文（正则是分段写的），要用正则字面量片段（如 `沉淀成|固化成`）——压缩器不会改写正则源码。

1. 首页提供“＋常用”手工新增、编辑、二次确认删除，并允许同名或显式指定的自定义胶囊覆盖默认胶囊。
2. 仅当用户在对话中明确说“帮我做成常用胶囊按钮”等确认语时才自动沉淀；取上一条用户任务作为执行指令，不自动依据聊天关键词创建。
3. 生成前从指令中剔除当前患者姓名、患者/就诊/病历编号；技能正文固定声明“仅当前患者上下文、不得跨会话复用”。个人技能目录/文件分别使用 `0700`/`0600`，通过 staging + rename 原子写入，拒绝 symlink 和非胶囊目标覆盖。
4. 新 IPC 同时列入 `preload.js` 白名单并以 `assertTrustedIpcSender` 限定 `index.html`；目录元数据传给服务端的 catalog entry 不得包含胶囊 prompt，prompt 仅在用户受信任的 renderer IPC 与被显式加载的技能正文中出现。
5. **个人包同步边界**：胶囊新增/编辑/删除后，主进程使用可信 HIS 操作者、当前医院和当前科室/病区上下文同步到同院 `qc-server /assistant/personal-skills/sync`；正文只在医院执行节点保存，中央控制面仍只管理共享发布包的摘要与回执。若 HIS 身份或节点不可用，UI 必须明确显示“本地已保存、医院技能库待同步”，绝不能伪造同步成功。

### 短窗口里「快捷校验」上面的入口被顶栏挡住（2026-09-29）

**场景**：助手窗口不够高，或先打开「查看目录」把「☰ 常用」顶上去，再打开常用菜单。菜单从按钮向上长，高度按半个视口。顶栏盖住语音病历、诊断推荐、中医诊断，第一眼只剩快捷校验；菜单内容往往还没到半个视口，所以自己不出现滚动条，上面的项点不到。

**正确做法**：浮层挂到 `body`，按顶栏下沿和底栏上沿钳制（`placeChatActionsPopover`）。上方放得下这组接诊入口时仍向上展开，避免盖住刚打开的目录；放不下就改到按钮下方。菜单内部滚动，滚动条整段都在窗口里。回归是 `test/chat_actions_popover.test.js`。不要再把浮层锚在按钮上方再配半个视口高度。

**大号字体还会把第一行裁进患者栏（2026-09-29）**：全局字号是 `body { zoom: var(--ui-scale) }`，大号是 1.12。`getBoundingClientRect` 已是视口像素，若把这个数直接写成 `bottom` / `max-height`，zoom 会再放大一次，菜单上沿钻进患者栏，只剩「语音病历」的底边。落位必须把视口像素除以 `getComputedStyle(document.body).zoom` 再写入样式。顶沿取 `.app-header` 与 `.patient-context-trigger` 的较大下沿。回归：`large font zoom keeps 语音病历 below the patient header`。

### 推荐卡「导入到诊断区」跟正文同一字号（2026-09-29）

卡片正文是 12px。导入按钮若用 12px 字加 `padding: 5px 12px`，再吃到父级 `line-height: 22px`，会比诊断行和下面的类别胶囊大一圈。按钮保持 `font-size: 11px`、`line-height: 20px`、`padding: 0 8px`、`white-space: nowrap`、`flex: 0 0 auto`，状态文案占剩余宽度。不要把下一步胶囊一并改小。回归：`recommendation_reimport.test.js` 的「导入按钮跟卡片正文同一字号」。

### 导入诊断和医嘱后按钮仍可再点（2026-09-29）

医生把推荐诊断导入诊断区、或把推荐医嘱回填到开立区之后，HIS 里仍可能删掉这些条目。卡片如果把已导入行锁死，或全部导入后拿掉按钮，回到助手就无法再导入。

诊断卡「导入到诊断区」和医嘱卡「回填到开立区」成功后保持原来的勾选和按钮，再点会把当前勾选再送一次。治疗方案的「回填到开立区」同样不锁。回填成功后不要在治疗方案卡片上展开「已回填 N 项到开立区」以及剂型默认给药方式、频次未匹配的长说明；医生认为这段多余。已选合计、「回填到开立区」和「安全与目录提示」保留。病历回写、生命体征和「在 HIS 打开组套」仍按已处理条目收起按钮。诊断区里还在的病名，门诊页面按编码跳过；医嘱再点会再开一条。回归：`test/recommendation_reimport.test.js`。

### 门诊下一步按钮再小一号，且不放推荐体征（2026-09-29）

医生截图里红框是最后一条门诊回答下面的「下一步：」：查历史就诊、中医诊断、推荐医嘱、推荐病历。这排看起来偏大，是因为 `.assistant-next-steps button` 写了 12px 和 `padding: 4px 10px`，特异性压过后面的 `.gen-chat-action-btn`。要改小就改这条，或在它后面写 `.assistant-next-steps .gen-chat-action-btn`。间距还要压过同特异性、更靠后的 `.gen-chat-actions { gap: 7px }`，所以用 `.gen-chat-actions.assistant-next-steps { gap: 4px }`。不要改欢迎胶囊 `.assistant-default-actions`（min-height 30px）和「回填到当前病历」。

「推荐体征」从这排去掉。只删静态按钮不够：模型若输出 `vital_recommendation`，同一排会按动态动作把按钮画回来。`visibleWorkflowActions` 要同时滤掉该类型。`askVitalRecommendation`、`vital_record` 确认卡和「回填到生命体征区」保留。回归：`test/vue_assistant_review.test.js` 断言工作区不含 `🫀 推荐体征`，且滤掉 `vital_recommendation`。已打开的助手要重新打包后才会变成这一排。

### 既往就诊参考不重复当前在院位置（2026-09-29）

医生已经在患者栏看到病区、科室和床号。「既往就诊参考」下面不要再写「当前在院：病区 · 科室 · 床号（在院）」。没有既往就诊卡片时，也不要为了这条在院位置把整块标题留着。就诊卡片上的「当前在院 / 既往住院」标签仍可保留。回归：`test/chat_recommendations.test.js` 断言源码不含 `当前在院：` 和 `patient-history-inpatient`。

### 推荐诊断必须同时带中医病证（2026-09-29）

门诊病历已经写下中医四诊时，推荐诊断卡仍只有西医 ICD。原因是 turns 第 7 条、门诊无目录对话和两条语音诊断提示词都规定：没点名中医就只出西医；问题里一出现中医，就改成只出中医病证。默认提问不写中医，所以卡上没有病名和证候。

推荐诊断（快捷栏、对话里的推荐诊断、语音病历第一阶段）要在同一张卡的 items 里同时给出西医 ICD 和中医病名加证候。语音病历点「生成病历」成功后会自动走 `voice-diagnosis-recommendation`，这一步必须至少一条中医病名加证候；口述没写舌脉也不能省。卡片在病历结果下面的「本患者推荐」，生成时滚进视野。西医条目 `tcm_flag` 为 false。中医条目 `tcm_flag` 为 true，`icd_code` 留空，`syndrome_name` 填证候；`method_name` 只在病历写明治法时填写。证候不能单独成一条。诊断区里已有的西医诊断、病名和证候不要重复。只有问题写明「只给出中医诊断」或「不要推荐西医」时才只出中医；🌿 中医诊断入口保持这样。

客户端提问和服务端这几段提示词要一起改。只在提问里加上中医、服务端仍是旧句时，西医行会被拿掉。已打开的助手连的是 3199，改本地源码不会出现在当前窗口里。回归：`tests/assistant_turn_system_prompt_test.py` 的 `test_diagnosis_recommendation_includes_tcm_and_western_together`，以及 `test/chat_recommendations.test.js` 里「同一张卡片同时给出西医 ICD 和中医病名加证候」出现 4 次、中医专用函数仍含「不要推荐西医 ICD」。页面上一行病名加证候的导入口径见 `dfhis-menzhenysz-frontend-map`。

同一张卡同时有西医和中医时，清单必须分成「西医诊断」「中医诊断」两组，行上分别标「西医」「中医」。中医证候单独显示，不要拼进病名再和依据挤在同一行，否则「风热犯表证」会被依据从中间拆开。只有西医时不加分组标题。回归：`test/recommendation_reimport.test.js` 的「中西医混在同一张诊断卡时分组显示」。

病名必须完整可见（2026-09-29，v0.1_260929.7 截图「急...」）。窄窗口里病名和「J06.900 · 主诊断 · 依据」挤在同一条 nowrap 上时，病名 `min-width: 2em` 会先被挤成省略号，依据仍占大半行。病名放在 `.rec-card-headline`，`white-space: normal`，不要 `text-overflow: ellipsis`；编码和依据放到下一行 `.rec-card-detail`，仍可单行省略。回归：同文件「诊断病名单独成行」。

## 住院助手必须是单一 AI 对话入口（2026-08-23）

**场景**：住院患者打开助手时，顶部仍出现“病历生成 / AI对话”切换条；若直接只保留 AI 对话，又会误删住院仍需要的病历生成与回填能力。用户要求住院默认显示 AI 对话、去掉顶部切换条；语音病历和诊断推荐仅在门诊展示。

**正确做法**：在 `src/features/navigation/permissions.ts` 的患者上下文权限矩阵中，住院（非 `defaultWithoutInit` 且非门诊）保留 `ai-chat` 和受 `enable_mr_gen` 授权的 `gen`，但 `App.vue` 对有住院患者时不渲染 `MainNavigation`，避免顶部 Tab。住院初始化强制默认进入 AI 对话；`AssistantWorkspace.vue` 在输入框上方的快捷操作行（与门诊“语音病历 / 诊断推荐”同一位置）提供明确的“病历生成”入口，生成页提供“返回 AI 对话”。语音病历与手动诊断推荐仍须以 `isOutpatientCareSetting` 同时限制按钮渲染、语音面板渲染和入口函数，避免 IPC/旧状态绕过界面条件。回归覆盖住院默认 AI 对话、授权病历生成可进入且顶部 Tab 隐藏、门诊入口仍可见，并重打 test mac 包验证内嵌环境。

## 当前住院文书必须作为对话上下文直传（2026-08-23）

**场景**：医生已在 HIS 打开“入院记录”，页面桥接会话也已注册该文书模板和字段正文，但 AI 对话仍提示 `query_medical_documents` / `synthesize_medical_documents` “技能工具执行失败”，误称无法读取文书。

**根因**：桌面主进程在住院 `resolve-agent` 路由固定传 `currentDocument: null`。服务端模型因而回退到质控库历史文书工具；该库缓存并不等同于医生当前编辑器中的文书，且运行时可能未接入。

**正确做法**：住院路由在完成患者上下文解析后，校验 `hisEmrBridges.zy.rendererSnapshot()` 的 epoch、患者和住院号完全一致，再调用 `hisEmrBridges.zy.requestCurrentDocumentSnapshot(context)`，将受信快照交给 `callClinicalAgentAtOrigin`。住院桥会直接返回已注册的当前字段文本；读取失败时仅降级到同一桥会话的 cached snapshot。服务端 turns 提示词必须规定：请求含当前文书快照时，阅读、生成、补写和修改一律先用该快照，禁止先按同名文书查询质控库；生成结果使用快照中原样 `fields.code`，医生明确确认后才调 `document.writeback.confirm`，保存/签名仍由医生在 HIS 完成。

**入口与验证**：住院“病历生成”按钮放在 AI 输入框上方的快捷操作行，直接发起“基于当前打开文书生成待确认回填草稿”的 AI 对话，而不是打开脱离对话的生成页。回归至少断言主进程不再传 `currentDocument: null`、请求了住院快照、服务端提示词包含快照优先与回填约束；再跑客户端全量测试、类型检查、渲染构建、服务端 turns 提示词测试，并重打 test mac 包。

### `document.list` 空列表不是“当前没打开文书”（2026-09-11）

**事故证据**：医生已在病区医生站打开入院记录编辑器，助手却回答“当前未打开任何住院文书”。当日日志里 `document.list` 成功且 `total_count=0`，同时整天没有一次 `EMR 会话注册: source=zy`（只有 `zyAgent`/`ward`）。

**根因**：
1. `document.list` 查的是已保存文书目录，新建未保存草稿不会出现；模型把空列表当成编辑器没打开。
2. HIS `onMobanClick` 点模板新建文书时，`selectTemplate` 完成后没有 `$emit('activateWenShu')`；`bindDocumentEditor` 又在模板加载前就同步过一次，`collectTemplate` 当时为 null。旧桥把“无 current”直接 `stop` 且不重试，文书编辑桥永远注册不上。
3. 桌面 `readCurrentInpatientDocumentForAssistant` 曾用 `visit_id || case_no` 比对住院号，病案号与 `bingRenZyId` 不一致时会把已有快照丢掉。

**正确做法**：当前打开文书只认 `hisEmrBridges.zy` 快照。`document.list` 工具说明和 turns 提示词必须写明：空列表 ≠ 未打开。HIS 模板加载完成后必须再同步一次；编辑器已挂上但字段未就绪时有限重试，就绪后取消退避立即注册。住院号只比 `visit_id`。现场验收看启动日志出现 `source=zy` 且带文书名，问“当前打开的是什么文书”应直接答入院记录，而不是空列表。

### 门诊问「是否住院」回「就诊历史未接入 / 页面工具超时」（2026-09-11）

**事故证据**：门诊医生站打开患者后问「这个患者是否住院了？」，助手回答「就诊历史查询功能当前尚未接入（HIS 页面工具执行超时）」。页脚仍是 `v0.1_260831`。当日 `api-logs`：`turns/start` 后约 8 秒 `continue` 且 `results:1`，全天 **零条** `POST /api/v1/his/mz-agent-tool/pull`。HIS Origin 是 `http://localhost:9001`，不是 152/199 已发布包。

**根因**：
1. 模型已经调了 `visit.history`；桌面在 enqueue 时就启动 8s 定时器，文案是「HIS 页面工具执行超时（待接入）」。页面没 pull 时也会走这条，不是「HIS 没这个接口」。
2. 「已读取 HIS 诊断」走的是独立诊断 IPC，不能证明 turns 的页面工具通道在跑。通道活着的证据是反复出现 `mz-agent-tool/pull`。
3. 页脚版本号不能证明已更新（见坑7）。更新住院医生站 Jenkins 不会改门诊 `df-web-menzhenysz`。
4. 已发布门诊包里有 `visit.history` 字符串，但没有 `last_inpatient`；跨门诊/住院主档补丁若未合入门诊发布包，即便 pull 通了也答不出住院病区/在院。

**排障**：先对当天 api-log 查 `turns/start`→`continue` 间隔和是否有 `mz-agent-tool/pull`。无 pull = 本机 HIS 页没在跑工具长轮询（确认 Origin、是否本地 9001、门诊病历页是否重新打开）。有 pull 无 ACK = 页面执行超过 8s 或 ACK 失败。再读 `/apps/04/config.json` 的 branch/commit，并在门诊 chunk 里搜 `last_inpatient`。

### 住院患者工具桥不能冒充当前文书编辑桥（2026-08-30，DFHIS-31942）

住院助手有两条独立会话：`channel=inpatient_agent` 注册患者级工具和 `agent_tools`，用于历史、概览、清单等能力；无 channel 的住院 EMR session 注册当前编辑文书的 `record_id`、名称、指纹、模板与字段。前者即使携带 `document.record_id`，也不会写入 `hisEmrBridges.zy.rendererSnapshot()`，不能作为文书写回权威目标。

### 住院会诊查询的两个 ID 必须互斥（2026-08-31，DFHIS-31942）

`/lc-shenqingdanzx/huiZhenDan/getListByBingRenZyId` 的服务契约要求 `bingRenZyId` 与 `jiuZhenId` 恰好提供一个；两者都为空或同时非空都会被拒绝。住院助手的 `consultation.list` 只能提交 `{ bingRenZyId: encounter.visitId }`，不能为了兼容把同一个值复制到两个字段。门诊或其他调用方如使用 `jiuZhenId`，也必须省略 `bingRenZyId`。实现时应抽取纯参数构造函数，回归测试断言完整请求对象且不存在另一个属性；发布 HIS 前端包后还要通过真实网关复验接口。

验收 `document.reuse.apply` 时必须同时注册两桥：工具命令仍从 `zyAgent` pull/ack，目标文书围栏从 `zy` 编辑桥读取。若只注册患者桥，主进程正确返回 `STALE_TARGET_DOCUMENT`；不得为了让测试通过而移除或放宽该校验。正向验收至少断言：预览摘要与所选 mapping ID 原样进入页面工具 `arguments`、界面明确“尚未保存”、命令流中没有 save/sign/submit。页面工具协议字段名是 `command.arguments`，不是 `command.args`。

## 多来源患者切换：来源快照必须晚于激活态赋值（2026-08-25）

**场景**：门诊、住院各打开一个患者时，顶部下拉能展开，点击另一患者却看似无效；主面板实际已经按最后一次 HIS 操作进入住院快捷任务，但顶部仍把门诊标为当前。

**根因**：`sendPatientContextPending` 在更新 `activePatientContextSource` **之前**就发送 `patient-context-sources`。渲染层因此保存了旧激活态；医生再点真正已激活的来源时，主进程命中幂等分支直接返回，又不重发快照，形成“真实上下文已切换、选择器显示未切换”的分裂状态。静态断言“函数里调用过快照发送”无法发现这个时序问题。

**正确做法**：

1. 普通 pending 必须先按 `activate` 语义决定 `activePatientContextSource`，再发送整表来源快照；后台登记来源也要在返回前发送一次快照。
2. 清除后台来源时立即发送删除后的快照；清除当前来源并回落另一来源时，由回落激活发送权威快照，无可回落来源则发送空快照。
3. `patient-context-switch-source` 的“已经是当前来源”幂等分支也重发一次权威快照，用于自愈旧包遗留的渲染状态。
4. 回归测试必须断言“激活赋值 < 来源快照 < 非激活提前返回”的源码顺序，并覆盖清除回落与幂等自愈；交付再跑客户端全量测试、类型检查、渲染构建，最终安装包读回 `buildSha` 与该顺序标记。真实双来源 UI 仍需重新打开两个 HIS 患者后按用户实际点击路径验收。

## HIS 主壳患者激活不能只监听患者对象（2026-08-31，DFHIS-31942）

**事故**：从住院病人列表进入住院医生站后，桌面助手已经运行，但没有收到 `/api/v1/his/zy-patient-init`；随后助手调用 `/api/v1/his/emr/session` 被 409 拒绝为“当前患者上下文无效”。Chrome 历史可见页面已经从 `/apps/12/bingRenLieBiao` 进入 `/apps/10/zy_*/yiZhuKaiLi`，患者接口也具备 `bingRenZyId`、`bingRenId`、`bingAnHao`、`zhuYuanCs`，因此不是患者数据缺失。

**根因**：`df-web-main` 的患者桥优先使用滞后的 `activeApp.xiTongId` 判断站点，且 `App.vue` 只监听 `activePatient`。列表进入患者页面时，患者对象可能先更新，而 `activeCaiDan`、`$route`、`activeApp` 随后才收敛；首次判断失败后没有第二次激活机会。

**正确做法**：站点候选按当前患者菜单 `activeCaiDan.xiTongId`、路由 `/apps/{xiTongId}/...`、最后才是 `activeApp.xiTongId` 的顺序解析并去重；住院/门诊判断选择各自支持的候选站点，角色也必须从同一当前站点导出，避免把医生误识别成列表护士角色。主壳同时监听 `activePatient`、`activeCaiDan`、`$route`、`activeApp`，用 `$nextTick` 合并同一轮重试，再由患者桥的幂等键保证同一患者只发送一次。回归必须覆盖“菜单已切换但应用滞后”“仅路由已切换”“住院切门诊”“非法站点拒绝”和重复激活幂等，并执行 `df-web-main` 生产构建确认激活端点进入产物。

**跨版本移植注意**：`release_2.15.3_250515` 的桥还导入 `@/config/apps`，并在站点校验之后保留“只凭 `mz_/zy_` 前缀激活”的旧兜底。新提交从 16.1 cherry-pick 到 15.3 即使显示无冲突，这段目标分支独有代码也不会自动删除，会让非法站点回归用例失败。移植时必须运行同一套回归测试、在测试运行器中映射该别名，并移除绕过站点校验的旧兜底后再做生产构建；不能把“自动合并成功”当作语义一致。

### 关闭后重开同一患者必须失效成功指纹（2026-08-31，DFHIS-31942）

**事故证据**：桌面日志先出现 `POST /api/v1/his/zy-context/close`，1.5 秒后同一患者页面持续重试 `POST /api/v1/his/emr/session` 并被 409“当前患者上下文无效”拒绝，期间没有新的 `POST /api/v1/his/zy-patient-init`。首次进入患者已成功，说明不是站点识别或患者字段缺失。

**根因与修复**：主壳桥把已成功的患者指纹永久留在 `lastAcceptedFingerprint`；住院子页面关闭时会独立清空 Electron 上下文，但主壳不知道远端状态已失效，同一患者重开后把初始化误判为本地幂等命中。不能简单删除全部去重，否则 `activePatient`、菜单、路由等 watcher 会形成请求风暴。应对主壳患者 Tab 集合生成稳定签名（仅患者 Tab、去重、排序），成员变化时把本轮同步标记为 `force`：关闭最后一个患者时清空本地桥状态，重新加入同一患者时绕过已成功指纹再次发送初始化；同一生命周期内普通 watcher 仍复用成功结果和在途请求。回归必须同时覆盖“同患者普通重复只发一次”和“关闭/重开强制再发一次”，现场验收要求日志顺序为新 `zy-patient-init` 成功后 `emr/session` 成功，且不再连续 409。

## 本机二进制文档必须走独立提取工具（2026-08-22）

**场景**：用户在助手中直接给出桌面 `.xlsx` 路径并要求汇总，模型调用
`desktop.fs.read` 后得到“仅支持 UTF-8 文本”的错误，错误要求用户手动转 CSV。

**根因**：`desktop.fs.read` 是有 observation/version 语义的纯文本读写基础工具，
其 `TextDecoder(..., { fatal: true })` 拒绝二进制是正确边界；把 PDF/Excel 支持硬塞进
它会破坏文本编辑与编码校验。此前工具目录没有供模型选择的文档提取能力。

**正确实现**：保留 `desktop.fs.read` 的 UTF-8 约束，新增只读
`desktop.document.extract`。它必须先从 `DesktopWorkspaceAuthority` 消费稳定 snapshot，
不允许解析器按路径二次打开；支持 PDF、DOCX、XLSX/XLS、TXT/MD/CSV/JSON，输出受 60k
字符与 15KiB 单次工具结果限制、带 `next_offset_chars`、`sha256`、`observation_id` 及
`untrusted_file_content` 标记。Excel 输出应保留工作表名和 TSV 行列结构。服务端
`CLIENT_TOOL_CATALOG`、Electron `DESKTOP_CLIENT_TOOL_NAMES` 和 turns 的并行只读列表要
同时登记；turns system prompt 明确规定常用文档必须选 extract、不能选 fs.read。

**验证**：至少用真实 XLSX 验证工作表/中文单元格能提取，确认同一文件继续被 `fs.read`
拒绝；再跑客户端工具测试、服务端 catalog/prompt 测试、`npm run build`，并用
`npx asar list` 确认 `document_extractor.js` 与 `xlsx`、`mammoth`、`pdf-parse` 均在成品
`app.asar`。PDF 扫描件或没有可用文字映射的文件仍需 OCR 链路，不能把乱码当有效正文交给模型。

## 无患者问答说「没有操作电脑的权限」（2026-09-23）

**事故证据**：没有患者时对话走 `POST /api/v1/llm/qa`。医生先要「写一个游戏，打地鼠，使用单个 html」，再说「直接运行」「帮我打开运行」。模型回答「我无法在对话中替您打开或运行文件——我没有操作您电脑的权限」。当日 api-log 里这三问都是 `/llm/qa`，没有进入 turns 工具环。

**正确做法**：短指令（帮我打开、打开运行、直接运行，或「写一个…纯 html / 打地鼠」）在 `askGenAssistant` 入口由 `desktop_agent/local_open.js` 处理。对话里已有完整 HTML 就写入 `~/.dfworkbuddy/outputs/` 并用 `shell.openPath` 打开，回答直接是「已在本机打开」。还没有 HTML 时，先向模型要一个 html 围栏，保存成功后再打开。判断前先剥掉「只查询 / 先出方案 / 确认后执行」包装只看医生原话——**三档模式已于 2026-09-24 整体移除（见下节），新包不再产生该前缀，此剥离仅剩旧包输入防御意义**；模式说明里的「不要写入 HIS」不触发本机技能目录的口径不变。点名路径只打开用户主目录、临时目录里的 HTML、PDF、文本和图片；不打开 shell、应用包和凭据文件，不跟随符号链接。打开病历、运行中的医嘱不触发。病历和医嘱仍不从这里写入 HIS。没有 `analysis_status` 时不要显示「查询 · 仅查询」。回归是 `test/local_open.test.js`。只改提示词让模型承认有权限是错的，`/llm/qa` 没有本机工具。

**macOS 临时目录符号链接会让这条回归失败（2026-09-30）**：`os.tmpdir()` 常常是 `/var/folders/.../T`，`fs.realpath` 后变成 `/private/var/folders/...`。`isAllowedOpenPath` 只用 `path.resolve`，不跟随符号链接，打开临时目录里的 HTML 会在 realpath 复查时被拒绝。因此 `named html under the home or temp directory opens without rewriting` 在这台 Mac 上失败，与实时转写改动无关。修允许根时要同时收下 `realpath` 后的目录。

## 三档写入模式门禁自相矛盾：已整体移除，默认最高权限（2026-09-24 用户拍板，0.1.2609234）

**事故**：0.1.2609233 装机后，医生勾选推荐诊断点「导入到诊断区」仍被拒（「还没有方案，请先出方案」），三张截图三种模式全失败。用户拍板：「我建议不要 3 种模式了，默认就是最高权限即可」。

**根因**：三档模式（只查询/先出方案/确认后执行）是不闭合的状态机——`hisWriteAllowed` 锁了 6 处写入口（推荐卡导入/回填病历/文书复用/语音回填/医嘱/处置导入），且 `confirm` 档额外要求先有 `pendingPlan`；而推荐诊断卡（`diagnosis_recommendation` 等）走独立链路**根本不产生 pendingPlan** → 任何模式下推荐卡写入都是死路。模型侧还叠加「【只查询】禁止写入」前缀，连模型都被要求拒绝写入。快捷开立 QuickOrderBar 走 `props.hisWriteEnabled` 同门，门禁解锁后自动放行，无需单独改。

**修复（commit f4d3ecc，567/567）**：
1. 输入框下方模式单选组 + `plan-confirm` 卡片整条移除；`hisWriteAllowed` 恒放行；发给模型的前缀移除。
2. 写入确认语义 = 医生勾选 + 点击导入按钮本身——比绕一圈「先出方案再确认」更符合直觉，安全兜底不丢。
3. **设计教训**：权限门禁设计时必须枚举全部真实写入路径的状态来源；某入口不经过门禁假设的状态（如 pendingPlan）时，门禁对它必然死锁。以后新增写入口或恢复任何写入门禁，先对门禁矩阵做一次「该入口的状态从哪来」核对，并优先采用「动作即确认」而非两段式确认。

`local_open.js` 的模式前缀剥离逻辑保留为旧包输入防御（新包不再产生该前缀）。

## 品牌图标与窄窗口弹窗（2026-09-24，0.1.2609236/2609239）

**快捷方式显示 Electron 原始图标的根因不是图标文件**：electron-builder 配置里 `signAndEditExecutable: false` 会连「往 exe 嵌入图标资源」一起关掉，NSIS 快捷方式指向光板 exe 自然是默认图标。排查图标问题先看这个开关（必须 true），别先怀疑 ico 本身。换图标后 Windows 仍显示旧图 = 系统图标缓存，注销重登或重启资源管理器即刷新，不是包没换对。

**品牌图标可配置（医院部署留口）**：`node scripts/render-app-icons.js --source 任意logo.png`（PNG 走 PIL 渲染管线，白底圆角磁贴自动合成，win ico / mac icns / 托盘图全套）；医院专属包在 `hospital-packs/<医院>.json` 加 `"icon": "hospital-packs/xx.png"`，打包自动换图、打完恢复默认。**暗病**：icns 生成清单混入脏数据（邮箱地址当文件名）会导致 mac 图标从未真正重新生成——改图标后必须验证 icns 内容真的变了。

**窄窗口弹窗关闭按钮被裁的三层防御**（技能市场弹窗实测）：宽度兜底 `min(860px,100%)` + `max-width:100%`；头部允许换行（搜索框给 min-width）；关闭按钮 `margin-left:auto` + `flex-shrink:0`。修之前先确认弹窗是否已在 `<teleport to="body">` 里（QuickOrderBar 自己包过技能市场），重复包 teleport 会改变定位；容器内 100% 宽的弹窗本来不溢出，保持原样。

## 门诊桥仲裁死锁：一直「正在连接当前 HIS 病历…」（2026-08-23）

**症状**：助手底部永久显示「正在连接当前 HIS 病历…」，AI 对话回复「会话中没有当前病历文书快照、document.writeback.confirm 等 HIS 实时读写能力未接入」→ 回填/快捷开立全不可用；但对话本身正常（走服务端，不依赖桥）。

**根因链**：HIS 门诊页面桥 `mz-context/open` 被桌面端仲裁 409（门诊槽位已有激活患者，三元组＝医院+患者+就诊 不一致即拒绝，防多窗口抢占死循环）→ 页面每 1.5s 静默重试全失败 → `mz-emr/session`（快照+agent_tools 清单）永远注册不上。典型触发：同一患者复诊/新挂号后 visit 变化、旧标签页关闭但槽位未释放。

**排查**：`grep "mz-context/open" api-logs/<日期>.log`——同一患者对的 409 只落一条 `[上下文仲裁拒绝]`（去重防刷屏），重试风暴在日志里"看不见"，别被平静的日志骗了；再看 `mz-emr/session` 是否有 `[注册被拒]`。

**修复（当日落地）**：main.js 仲裁分支加两个接管通道，判据是 `his_emr_bridge.js` 纯函数 `evaluateMzOpenTakeover`：①same-patient-new-visit（同院+同患者仅就诊不同，且 open 的 Origin 与当前通道一致→同一页面在新就诊恢复通道）；②stale-channel（桥 45s 无已认证活动＝持有旧上下文的页面已消失，僵尸槽位无条件接管）。接管会落 `[通道接管]` 日志。测试：`test/his_emr_bridge.test.js` 行为断言 + `test/patient_context_pending_wiring.test.js` 接线断言。

**旧版 App（无接管逻辑）现场解卡口诀**：HIS 里重新打开目标患者（触发 mz-patient-init 权威切换）→ 切换患者再切回 → 重启助手（清空槽位，页面 1.5s 自动重连）。避免多窗口同时开不同患者。

## 坑6：漫游引导静默失效的三层叠因排查（2026-08-23 深夜）

**场景**：「胶囊保存了但服务端没有」——bootstrap 引导全天零请求，无任何日志。

**三层叠因（全部修掉）**：
1. `getActiveMutationContext()` 不传 epoch 时 `assertRendererEpoch` 恒抛错（`!epoch` 恒真）→ bootstrap 静默 return。操作者级同步**不绑患者就诊**，用免 epoch 的 `getActiveOperatorContext()`。
2. 该访问器不能复用 `deriveActiveMutationContext`（完整性闸门要求 case_no，门诊 open 的 pending 没有 → 恒抛）；**直取槽位 pending**，open 重连时操作员可能缺位（userInfo.yongHuId 未就绪）→ 回落 `finalEvents` 终态事件的权威 operator。
3. **同步异常被 `.catch(() => undefined)` 吞掉最致命**：一次 `options.xxx`（参数实为解构）ReferenceError 让整条引导无声消失。排查铁律：**先给每个静默出口钉一次性诊断日志**（`logMemoryBootstrapDiag` 每原因每进程一次），不要静态猜。

**排障链**：进程日志无 memory-sync → api-log 全天零 bootstrap 请求（fetch 未过 writeApiLog 不代表没发，要看服务端 access log）→ 钉触发点日志 → 钉字段级诊断（source/pending/hospital/operator 布尔）→ 钉函数入口+异常日志。最终一击即中。

## 坑5：ad-hoc 重签会让 Keychain 里的加密密钥失效（2026-08-23 事故）

**场景**：反复 `codesign -f -s - --deep` 替换安装（S0/P1/P2 一天换了 4 次包）后，App 反复提示「无法解密本地会话记录」。

**根因**：Electron `safeStorage` 在 macOS 的密码存于 Keychain（服务名 `<App名> Safe Storage`），条目 ACL 绑定应用签名身份；每次 ad-hoc 重签 CDHash 变化，旧条目失效甚至被清掉 → 旧密文永久不可恢复，且报错在加载路径上循环出现。

**正确做法**（已落地于 `assistant_conversation_store.js`）：
- 解密失败 ≠ 存储不可用：`_recoverUnreadableLines()` 逐行试解密，可读行重写回 JSONL、读不动的密文行隔离到 `.unreadable-<时间戳>.bak`（密文无密钥无用，仅留取证），经 `takeUnreadableNotice()` 一次性提示「历史会话记录无法恢复」，绝不报错循环。
- **同样的惰性教训**：模块顶层构造的存储类绝不能立即调 `safeStorage.isEncryptionAvailable()`——app ready 前调用会同步抛错，曾致主进程静默悬挂（进程活着、日志全空、桥不监听）。可用性探测必须惰性到首次使用。

**测试**：`test/assistant_conversation_store.test.js` 两条自愈用例（全量不可读隔离+一次性提示+新密钥可写；写路径自愈保留新密钥 scope）。

## 切换后端只改 base URL：503、401、502 必须分层排查（2026-08-31）

**事故证据**：桌面端从 152/现网切到 `192.168.1.54:3199` 后，临床智能体先返回 503；开启 199 私有模型后又返回 401。服务端直连 chat/turns 已经 200，不能据此宣称桌面端恢复，最终还必须经过桌面安装包与 Web 入口验收。

**排查顺序**：

1. 503 且服务端日志为「当前隔离进程已禁用外部智能体服务」时，先查目标 qc-server 的 `DISABLE_EXTERNAL_INTEGRATIONS`，不要误查患者、License、PostgreSQL 或 ETL。启用前必须在容器内验证 `LLM_BASE_URL/models` 200 且 `DEFAULT_MODEL` 存在。
2. 开关修复后变成 401，分别对桌面成品 `app.asar` 中实际生效的 `clientIntegrationKey`、152 qc-server、199 qc-server 计算 SHA-256 指纹；只比较指纹，不输出密钥。双验证入口若承诺「只改 base URL」就必须接受同一桌面集成密钥；正式医院包则每院独立生成并与客户端配套交付。
3. qc-server 容器重建后同时重启对应 qc-web，让 Nginx 重新解析后端容器别名；健康检查不能只测 SPA `/health`，还要从桌面所在机器请求 `/api/v1/assistant/turns/start`。
4. 验收至少包括：容器 healthy、外部集成开关、模型发现、直连 chat 200、直连 turns 200、`Mac/Windows -> Web 入口 -> qc-server -> 模型` 完整链路 200。查看桌面 `api-logs/<日期>.log`，确认真实患者重试不再出现 503/401/502。

**一键部署约束**：测试双环境的 profile 生成器必须显式断言 152 key 非空、199 复用 152 key，并保持 152 外部集成关闭、199 在私有模型预检通过后开启；否则下一次重建会把在线修复覆盖掉。

**199 qc-server 只读根文件系统，不能 `docker cp` 整文件覆盖（2026-09-11）**：`qc199-pg-qc-server` 带 `--read-only`，`docker cp` 报 `container rootfs is marked read-only`。正确做法是从**当前运行镜像**抽出目标 py，只打提示词/工具说明补丁，`FROM <当前镜像>` 打新 tag，再用原 env/网络/`127.0.0.1:48202`/数据卷 recreate，旧容器 rename 为 rollback，并重启 `qc199-pg-qc-web`。禁止把当前 qc-ai 工作区整文件覆盖进旧镜像：workspace 的 `assistant_turn_service.py` 会 `import mcp_runtime`，`qc199-clinical-ai-fix-20260902` 没有该模块，容器会 `restarting unhealthy`。现网 `qc-server:8001` 禁止动。
**口径反转（2026-09-24 实证）**：容器经 09-20 `qc-server:template-limit-20260920` 镜像 recreate 后已非只读根文件系统，`docker cp <py> qc199-pg-qc-server:/app/app/core/ + docker restart` 可直接生效（与 `qc-ai-199-preprod` 技能 overlay 热拷节一致）；但 **docker restart 保留拷贝层、容器 recreate（镜像重建/compose recreate）会丢**——1.54 现有兜底补丁 d9c5e6c 即此状态，下次镜像构建必须把该提交带上，重建后要重验「有密钥无边界头 200」探针。

## prod 包直连 401「未提供有效认证凭据」：X-QC-Client-Key 口径与新 prod 策略（2026-09-24 当日返工）

**事故**：0.1.2609231 发布当天，用户的新 prod 包连 1.54:3199 全部请求报「临床智能协调调用失败：HTTP 401：未提供有效认证凭据」，同机 test 包正常；且连接自检显示通过。当日返工三轮（恢复 prod 默认密钥 + 默认地址改 3199 + 自检加集成认证探测）重发 0.1.2609232。

**根因链**：qc-server 直连模式（无 JWT）要求请求头 `X-QC-Client-Key == 服务端 QC_CLIENT_INTEGRATION_KEY`（`qc-server/app/core/auth.py verify_client_integration_key`，值比对失败 401）。1.54 qc199-pg 栈服务端配的就是开发默认值 `qc-client-integration-dev`（与 test 包内置一致，`docker exec qc199-pg-qc-server env` 实证）。而 `config.prod.json` 在 b95d629（9-13 配合医院打包门禁）把 `clientIntegrationKey` 清空——prod 包不发该头，服务端开了校验就必拒。`/health` 不鉴权，所以旧自检 200「全绿」照样 401：**自检通过 ≠ 可用**。

**错误做法**：① prod 模板密钥留空、赌「医院包/平台网关会注入」——演示机、医生机直接装下载中心 prod 包直连 3199 时必然 401；② 自检只探 `/health`，对鉴权层盲区；③ 没有 1.54 免密时猜服务端 key 值——其实由「test 包今天能过」即可反推服务端 key 与 test 内置一致，登录只是坐实。

**正确做法（新策略，commit 3c03ef6 + 39df540）**：

1. `config.prod.json` 与 `config.test.json` 共用默认集成密钥（仓库存量开发值，直连模式认证用）；医院专属包仍是覆盖式注入每医院随机密钥 + asar 指纹校验（`package-hospital-client.js` 显式禁 dev key），恢复 prod 默认 key 不影响医院打包——打包前照旧做密钥指纹预检（见医院包节）。
2. prod 默认 `baseURL` 已改 `http://192.168.1.54:3199`（qc199 栈 nginx），其余端点由 `deriveConfigFromBaseURL` 按 baseURL 重派生并统一走 `/client` 路径；用户手填 `override-config.json` 时合并保留 `...derived.backend`，内置 key 不丢。注意 `voiceMrTranscribeBaseURL` 是死配置，代码只读 `voiceMrFileTranscribeURL`。
3. **连接自检含「集成认证」探测（自检全绿 = 真的可用）**：用最小合法 body（`hospital_id`/`patient_id`/`visit_id` = CONNECTIVITY_CHECK；该端点 StrictContract `extra=forbid` 且无别名，必须 snake_case）POST `patient-context/resolve`。关键顺序：该端点 `_authorise_actor` 在 handler 体内而非 FastAPI 依赖里，422 body 校验**先于** 401 鉴权——探针必须带合法 body 才能探到 401，空/坏 body 只会拿到 422 造成误判。判读：401 = 密钥不一致；403 = 医院+License 边界不匹配；400「平台应用标识」类 = 缺/错 `X-Platform-App-Id`。**注意：直连鉴权是三层链（见下节），探针/自检拿到非 401 只证明认证层通过，不等于业务可用**——0.1.2609232 的自检就是在这里误报全绿，用户装机实测仍 400 才暴露边界头缺失（当日第二轮返工，见下节）。

## 直连鉴权三层链与服务端缺头兜底：修好一层 ≠ 可用（2026-09-24 尾段返工）

**事故**：2609232（已带默认集成密钥 + 自检认证探测）发布后用户装机实测仍失败（「继续修复，还是存在这个问题」）。密钥层已过，第二层接着拦：qc-server 还要求 `X-Platform-App-Id`（400 平台应用标识）与 `X-Hospital-Id`（医院 + License 校验）。2609233 先在 `config.prod.json` 硬编码补齐边界头应急；用户随后拍板产品口径「**只要服务通了，APP 就可以任意调用**——不然每个医院的每个 APP 都不一样太麻烦」，改走服务端兜底（commit d9c5e6c）。

**三层链**（`platform_node_auth.authorize_platform_node_request`）：`X-QC-Client-Key`（401）→ `X-Platform-App-Id`（400）→ `X-Hospital-Id` → 医院+License（403）。turns/start、/mcp/tools、resolve/platform、chat/platform 走它；resolve（非 platform）和 /chat 只走 `_authorise_actor`。**排障时逐层换判词：401 查密钥、400 查应用头、403 查医院绑定，不要修好一层就宣告可用**。

**服务端兜底（d9c5e6c）**：缺头（非显式非法头，非法仍 400）时绑定本部署——医院取 `ASSISTANT_CLINICAL_HOSPITAL_ID`（库表页面配置 > env），应用取 `ASSISTANT_PLATFORM_APPLICATION_ID`（缺省 `deployment-default`）。这是「一个包走天下」的正解：客户端不再需要每部署硬编码边界头；2609233 的 `platformApplicationId/hospitalId` 硬编码只是过渡，下个版本移除。

**验证口径**：用 `GET /api/v1/assistant/mcp/tools` 当探针——与 turns/start 同鉴权链且零副作用：有密钥无边界头应 200（修复前 400）、无密钥应 401。自检探针（patient-context/resolve）只能证明认证层。

## HIS 诊断区就是当前已确认诊断，不得在助手二次确认（2026-08-31 用户纠正）

**事故证据**：HIS 门诊诊断表已有勾选主诊断“头痛”，助手虽然能通过 `diagnosis.list` 回答，却仍显示“确认诊断后可自动匹配组套”和“推荐诊断”按钮。用户明确纠正：HIS 中本来就是确认诊断，直接拿来用，不需要再次确认。

**正确做法**：

1. 页面桥就绪后调用既有 `current-diagnosis-list` / `diagnosis.list`，把返回诊断直接作为权威已确认集合；保留 `is_primary`，优先级高于语音推荐或聊天推荐的导入集合。
2. 该集合直接解锁药品、诊疗、检验、检查、卫材和组套匹配；已有 HIS 诊断时隐藏默认 `diagnosis_recommendation` 下一步与硬编码“推荐诊断”按钮。
3. turns 与普通 chat 提示词必须同口径：当前诊断查询直接回答，不要求再次确认，不主动补充、修改或推荐；仅当医生明确要求新增、修改、鉴别或重新推荐时才进入推荐流程。
4. HIS 诊断读取必须绑定医院、患者、就诊、epoch 和页面 session。患者/session 改变时立即清空；异步结果返回后再次核对状态版本与 session id，旧患者结果不得复用。
5. 验收不能只看单测：真实 `turns/start` 应下发 `diagnosis.list`，提交 HIS 主诊断后 `continue` 返回 `COMPLETED`；最终文案包含现有诊断，且不含“再次确认/推荐诊断”。升级最终安装 App 后再从 `api-logs` 证明 Web 入口的 start/continue 均为 200。

来源决策：`qc-server/docs/decisions/0032-his-diagnosis-as-confirmed-source.md`。

## 通用 prod 包与 qc199 演练包必须显式分名（2026-08-31 打包返工）

**事故证据**：统一发布脚本先因项目缺少 `dist:mac:prod` 使用兜底 `files: ['**/*']`，把开发依赖打入 `app.asar`，macOS ZIP 接近 900 MB；改成通用 prod 后又发现 `config.prod.json` 按安全边界不含测试集成密钥，若直接覆盖当前 199 客户端会从可用链路退化为 401。

**交付规则**：

1. 项目必须提供自己的 macOS 生产打包命令并沿用 `package.json build.files` 白名单，禁止让通用发布脚本退回 `**/*`。
2. builder 的 `release/qc-client-vue3-*` 产物要通过确定性 staging 脚本归一到 `dist/qc-client-setup-<version>.<ext>`；脚本找不到源产物时 fail closed，不能人工猜文件。
3. 当前 199 演练包必须使用 `qcClientEnv=test` 且命名含 `qc199-test`；正式医院包按医院独立注入密钥和服务地址。~~通用 prod 包不含演练密钥~~——**该口径已于 2026-09-24 反转**：prod 模板与 test 共用默认集成密钥（详见下节「prod 包直连 401」），本节当年的"prod 不含密钥"判断正是后来 401 事故的政策根因。两者禁止同名覆盖或对外混发。`app_config.js` 不得在启动时硬 `require('./config.hospital.prod.json')`：2026-09-11 漏打该文件导致 test 包主进程 `Cannot find module`、App 打不开。医院配置改为可选加载，test 包缺文件也要能启动。
4. 安装前同时读取最终 `app.asar` 的 `package.json.qcClientEnv`、`build-info.json`、配置中“密钥是否存在”（只报布尔/指纹，不输出明文）和 renderer 功能标记；安装后检查用户 `override-config.json` 仍指向目标环境、License 200 且医院正确。
5. macOS 没有 Developer ID 时只允许明确标为本机验证的 ad-hoc 包，不能发布下载中心；覆盖 `/Applications` 前先退出进程、保留带版本的 rollback App，复制后做 `codesign --verify --deep --strict` 再启动。

## 启动后验证三件套

### 病历回填确认超时：先检查模板注册（2026-09-20）

- 事故证据：HIS 医生站已更新到 `398fb47a4`，助手仍报回填确认超时；本地 API 日志显示 `/his/emr/session` 注册先被“病历模板节点数量须为 1-256”拒绝，此后不再有新 pull/ack，而旧模板会话仍可提交回填。
- 排查顺序：对齐 session 注册、任务 pull、ack 的时间线，区分编辑器执行慢与任务根本未被领取；不要只提高 ACK 等待时长。
- 模板容量契约须同时覆盖桌面注册/回填上限、main 请求转发切片、后端 schema；本次统一为 1024，并验证 1024 接受、1025 拒绝、末尾字段可回填。
- 注册失败只能失效同 origin、同上下文 epoch、同医院和就诊的旧会话，同时清空 renderer 模板；异患者/异来源请求不得清除当前会话。
- 重启助手后若注册报“当前患者上下文无效”，需要 HIS 重新发起患者上下文握手。禁止为验证而直接刷新有未保存病历的页面；安装/健康检查通过不等于真实病历回填已验收。

| 检查 | 命令 | 预期 |
|---|---|---|
| 桥端口 | `lsof -nP -iTCP:17888 \| grep LISTEN` | 127.0.0.1:17888 监听 |
| 内网后端 | `curl -m 5 -o /dev/null -w "%{http_code}" http://192.168.1.54:8001/health` | 200 |
| 运行日志 | `~/Library/Application Support/qc-client-vue3/api-logs/<日期>.log` | 可实时查对话/语音请求 |

## 检验横向对比在对话里变成竖线文字（2026-09-22）

**场景**：住院助手回答「已横向对比 N 份检验报告」，项目被排成 `*亚硝酸盐[]： — | 阴性(1) | —` 的列表，而不是表。大窗查看里本来就有 `lab-compare-table`。

**根因**：`qc-server` `assistant_agent_service._render_tool_result` 把 `comparison` 拼成「对比时间：a | b」加列表；主窗口只把 `message` 当 Markdown 画。项目名前的 `*` 是检验数据自带的标记，列表语法会把它原样显示出来。

**正确做法**：对比结果输出 GFM 表格（转义 `|` 和 `*`，异常值加粗）。同一项目有两次及以上数值时画折线；医生要求图表、趋势图或图表对比时，即使每个项目只有一次结果，也按报告把数值画成柱状对比，不要只回复“数据不适合画图”。阴阳性不进数值轴。`做个图表对比` 在没有其他业务域关键词时走 `compare_lab_reports`；“把医嘱画成柱状图”不要改走检验对比。199 容器里这个模块往往只剩 `assistant_agent_service.pyc`；把同名 `.py` 放到 `/app/app/services/` 后重启 `qc199-pg-qc-server` 才会生效。不要动同机生产 `qc-server`（:8001）。图表组件在客户端，旧安装包只看到表格，需要更新助手。

## 关联

- 发布到 192.168.1.10 下载中心的流程与产物命名 → 项目 memory（client-published-192-168-1-10）
- 桌面端功能改动清单与测试入口 → 项目 memory（desktop-diarization-switch）
- 质控问题→HIS 原文定位契约（qc.evidence.locate.local / his-qc-local-locate.v1、患者级桥 zyAgent 路由、title-only）→ `qc-ai-evidence-locator`
- 统一开单目录（catalog.match）召回/身份/类别口径与 ETL 目录字典管线 → `qc-ai-unified-catalog`

## Electron IPC 通道审计：孤通道三分类，无 handler ≠ 缺陷（2026-09-16 IPC 36 补链 + 22 孤通道 triage 实测）

**场景**：对 code-qc-client-vue3 做通道级审计（channel-units 捕获集与主进程消费映射对齐）时出现"孤通道"——捕获集里有通道名但本仓无消费链路。见到无 handler 先分类取证，不要直接报缺陷。

**三分类判定法**（22 孤通道实测全覆盖，每类须有确凿证据才入档）：

1. **设计内推送**：preload 的 subscribe 白名单含同名通道 → main→renderer 单向推送，渲染侧本就不该有 handler（实测 push-subscribe ×20：患者上下文五件套 epoch 门控、三窗口数据下发、助手流式 progress/delta）。
2. **礼节性 ping**：全仓 0 个 `ipcMain.on/handle` 注册 + vue3 能力面 send 集不含（会被 assertAllowed 拒）→ 渲染侧探活/就绪通知，非缺陷（实测 `eval-report-window-ready`）。
3. **外部宿主通道**：调用点不在本仓渲染层，在 HIS web 前端（df-bui/df-web-bui 的 `thirdPartyApi.js`）经 `window.app.$electron` sendSync 直发 **HIS 侧** Electron 宿主 → 本仓 0 命中属正常（实测 `request-children`）。排查 qc-ai 与 HIS 桌面集成问题时记得这条隐蔽路径：`window.app.$electron` 是 HIS 前端打到 HIS 自己宿主的桥，与 qc-ai 通道面无关。

**判定顺序**：preload 白名单 grep（subscribe 面）→ 全仓 `ipcMain.(on|handle)` 注册扫描 → 残留通道对渲染层调用点 grep 并溯源到具体前端仓。逆向审计时在冻结基线上只读扫描（blob 取自冻结源），产物落 working/（annotations + orphans-triage + SUMMARY），不触门禁树。

## 下载中心发布流程（2026-08-17 实证，0.1.260821）

下载中心 = `192.168.1.10:18800`（bot_manager 静态目录，无上传 API，直接文件发布）：

1. 版本号 bump（package.json `version` + `displayVersion`），提交推送。
2. 构建双产物：Windows 对外发布用 **prod 构建 `npm run dist:prod`**（0.1.2609231 实证，产 `dist/qc-client-setup-<版本>.exe`，上传后改名 `his-ai-assistant-windows-x64-<版本>.exe`；`npm run dist` 默认 test 环境，只用于内网测试包）；macOS `npx electron-builder --mac zip --arm64 -c.extraMetadata.qcClientEnv=test`（产 `release/qc-client-vue3-<ver>-arm64.zip`）；**下载中心上架的 prod mac 包**用 `QC_MAC_ALLOW_ADHOC_PACKAGE=1 CSC_IDENTITY_AUTO_DISCOVERY=false npm run dist:mac:prod`（0.1.2609242 实证，产 `release/qc-client-vue3-<ver>-arm64.zip`，上传改名 `his-ai-assistant-macos-arm64-<ver>.zip`；ad-hoc 签名能装能跑，但 mac 自动更新会报签名错，属预期）。构建后校验产物：字节数 + sha256 + `file` 看 MZ 头 + `build-info.json` 对齐 HEAD 且 `dirty:false`。
3. 上传（SSH `root@192.168.1.10`，~/.ssh/id_rsa 免密）到 `/opt/workspace/github/hermes-agent-260623/bot_manager/static/downloads/his-ai-assistant/releases/<ver>/`，**改名**为 `his-ai-assistant-windows-x64-<ver>.exe` / `his-ai-assistant-macos-arm64-<ver>.zip`。
4. 更新两个清单（先 .bak 备份）：`latest.json`（version/published_at/notes/downloads 含 size+sha256）与 `releases.json`（releases 数组头部插入新条目 + latest 块，latest 块不带 notes）。
5. 验证：`/downloads/manifest.json` 显示新版本；`curl -r 0-1023 /downloads/his-ai-assistant/windows` 返回 206；首页含新版本号。注意首页版本号由 Flask **服务端渲染读 latest.json**（0.1.2609231 实证）：直接 curl 静态 `latest.json` 路径会 404，改完两个 json 直接看落地页产品卡即可；下载路由验证 Content-Disposition + 字节数 + 完整下载后 sha256 与本地一致。**直链验证已上传的 releases/feed 文件必须走 `/static/downloads/...` 前缀**（如 `/static/downloads/his-ai-assistant/releases/<ver>/<file>`、`.../update/win/latest.yml`+exe）：`/downloads/` 命名空间下只有 Flask 产品路由（`/downloads/his-ai-assistant/{windows,macos}`）和 manifest，`/downloads/his-ai-assistant/releases/...` 直链 404 是正常现象、不是文件没传上（0.1.2609242 实证踩过一轮）。别院 feed override 的完整地址 = `http://192.168.1.10:18800/static/downloads/his-ai-assistant/update/win`。

### 升级/重装语义：2609235 起 Windows 包自动更新，覆盖安装保留数据（2026-09-24 实证）

- **2609235 起 Windows 包内置自动更新**（electron-updater）：启动 45s 后首查、之后每 6h 静默检查 → 发现新版本后台下载（blockmap 差量）→ **退出 APP 即自动安装**；设置面板「检查更新」+「立即安装新版本」按钮。更新源走配置链 `QC_UPDATE_FEED_URL 环境变量 > 本机 override updateFeedUrl > config.<env>.json backend.updateFeedUrl`，feed 是纯静态目录（1.10 用 Flask `/static/` 直出零服务器改动；医院侧换 OSS/CDN 桶协议同构）。test 环境不配 feed（自动更新关闭，防开发机被自动更到 prod 包）。
- **≤2609234 的老包没有自动更新**，只能手动重装。**Mac 通道 0.1.2609242 起代码层已接通**（darwin 从 baseURL 推导 `/api/v1/client/updates/mac`、main.js 放行 updater），但 electron-updater 在 macOS 要求 Developer ID 签名+公证，本机/联调 Mac 包是 ad-hoc 签名（`node scripts/package-electron.js --dir`，`dist:mac` 是分发模式强制 Developer ID；联调构建用 `QC_MAC_ALLOW_ADHOC_PACKAGE=1 CSC_IDENTITY_AUTO_DISCOVERY=false npm run dist:mac:qc199` 放行 after-sign 拦截）——**未签名 Mac 包不会真正自动更新**，Mac 升级仍由人工构建替换 `/Applications`。老 Windows 包最后手动装一次 2609235 后即进入全自动。
- Windows 安装器是 NSIS 向导式（`oneClick=false`），新旧包 `appId` 相同（`com.dongfang.qc-client`）→ **不用先卸载，直接覆盖安装**；设置、`override-config.json`、会话记录、License 全在 userData，升级不动。
- 想彻底干净装：卸载旧版时**不勾「删除用户数据」**再装新包，配置照样在。
- 装后验证两点：footer 显示版本（`package.json.displayVersion`，如 v0.1_260923.4）+ 该版本特性标记（如 2609234 = 输入框下方无三档模式按钮）。
- 用户问「怎么更新/检查更新在哪」：主面板右下角齿轮 ⚙ → 设置面板「运行环境」按钮行 `[ 连接自检 ] [ 打开日志目录 ] [ 检查更新 ] [ 立即安装新版本(仅有新版时出现) ]`；Mac 版点「检查更新」会提示当前环境未启用自动更新（属预期，Mac 走人工升级）。

### 自动更新 feed 发布（2609235 起，win 三件套）

手写 latest.yml 的格式铁律（canonical 格式、sha512 单行 base64、`files[].url` 带 `file/` 前缀、先 exe 后 yml、版本号正则、version+displayVersion 成对改）、feed 两件套与验证三查，已于 2026-10-26 技能库整理并入 qc-ai-client-release（正本 `~/.agents/skills/qc-ai-client-release/SKILL.md`，未入池副本）「feed 格式铁律」节，以那边为单一来源；本技能不再维护重复正文。

### 0.1.2609237-2609240 增量（2026-09-24 版本列车，同日连发）

- **2609237 后台下载进度 / 2609240 更新下载停滞自愈**：进度节流参数、根因（医院网络中间设备静默挂死差异化下载的 Range 连接，electron-updater 无超时永远等；服务端 `ss` 零在传即判据）、修复三件（`disableDifferentialDownload=true`、90s 停滞看门狗重试 ≤3 次、updater logger 落盘 `api-logs/updater-日期.log`，commit ac9759e）与排障口径，已于 2026-10-26 技能库整理并入 qc-ai-client-release（正本 `~/.agents/skills/qc-ai-client-release/SKILL.md`，未入池副本）「下载停滞/无进度」节，以那边为单一来源。
- **2609238 会话搜索 + 侧栏设置入口**：`taskList.searchChatThreads`/`buildThreadSnippet` 纯函数；侧栏 🔍 跨会话搜标题+正文带片段；侧栏底部设置入口走 `AssistantWorkspace` emit `open-settings` → `App.vue` settingsOpen。
- **2609239 弹窗窄窗口加固**：技能市场弹窗窄窗口下头部（标题+搜索+关闭）被裁出右缘。三层防御：弹窗宽 `min(860px,100%)`+`max-width:100%`；头部 flex-wrap（搜索框 min-width 160px）；关闭按钮 `margin-left:auto`+`shrink:0`。**勿重复包 teleport**：技能市场弹窗本来就在 QuickOrderBar 的 `<teleport to="body">` 里；组套明细两弹窗是容器内 100% 宽本不溢出，加 teleport 反而改变定位语义。

### 平台「客户端发布」链路：控制台上传 → 平台下发 → 节点 feed（2026-09-24 上线，0.1.2609241）

桌面端更新从此多了一条**平台驱动**的发布路径（与 1.10 下载中心手工发布双轨并存）。完整链路——拓扑（控制台上传 → platform-server 版本不可变存盘 → 推送各医院 qc-server 节点 → 节点 serve electron-updater feed → 客户端从 baseURL 推导、显式 updateFeedUrl 可覆盖）、license remap、验收三件套、mac 通道 + stable/beta 灰度 + 下载统计（2026-09-24 二轮上线）、挂卷否决与种子烤镜像、部署坑、全部 commits——已于 2026-10-26 技能库整理并入 qc-ai-client-release（正本 `~/.agents/skills/qc-ai-client-release/SKILL.md`，未入池副本）「平台化客户端发布架构」节，以那边为单一来源；本技能不再维护重复正文。

## 医院专属 Windows 安装包（2026-09-21 实证库尔勒 xj-kuerle-ygt / 0.1.2609211；2026-11-21 增佳音 xj-jiayin）

给具体医院打烧好院内配置的 Windows 包：配置 overlay `hospital-packs/<hospital>.json` + 集成密钥 `hospital-packs/<hospital>.secret`（不进 Git、不随包发医生机），脚本自动读 overlay+secret 派生配置。机械步骤以仓库 `hospital-packs/README.md` 为单一来源，以下是 README 之外的闸门：

- **新增医院包先查默认包与端口（2026-11-21 佳音返工实证，91de4c5c 漏端口 → 79b38ad7 补 `:3002`）**：`npm run dist:hospital` 不带参默认打 xj-kuerle-ygt（也吃 `QC_HOSPITAL_PACK`），给其他医院必须 `node scripts/package-hospital-client.js --pack <slug>`；抄库尔勒 json 时最易漏 baseURL 端口——库尔勒省略端口=80，佳音服务在 3002，漏端口烧出的包装完直连 80 连不上。提交前对照医院实际服务地址核对 `hospital-packs/<slug>.json` 的 baseURL/hospitalId/platformApplicationId 三项。
- **打包前密钥指纹预检（必做）**：`shasum -a 256 hospital-packs/<hospital>.secret`，与**现场服务器** `.env` 的 `QC_CLIENT_INTEGRATION_KEY` 指纹比对（该指纹记录在服务器交付包 README 里，如库尔勒 `79931e03…d93757`）。不一致先停——要么 secret 拿错，要么现场需先跑 `apply-client-integration-key.sh` 对齐；烧错密钥的包到现场必然 401 且难排查。
- **产物自检靠脚本日志**：`npm run dist:hospital` + `node scripts/package-allinone.js` 的日志会打印 asar 自检（baseURL/医院编码/平台应用编号/密钥指纹），逐项核对后再交付；不要只看"构建成功"。
- **交付验证口径**：4 个产物（allinone + Win10/11 x64 Electron 31 + win7-x64 + win7-ia32 Electron 22 兼容载荷）逐个验 MZ 头（`file`）+ sha256 + 与上一版体积量级对照；**未在真实 Windows 装机验证过安装运行时，必须如实写进交付 VERIFICATION.md 验证边界**，不宣称"已验证"。
- **现场提示（写进交付 README）**：装过旧 test 包且手填过覆盖地址的机器，装专属包前删本机 `override-config.json` 或设置页「恢复默认」，否则手填地址压过烧录配置。
- 关联：服务端 arm64 离线镜像包发布见 `his-agent-platform-turns` 的 arm64 节。


## 客户端顶部刷新不得作废同患者 HIS 页面桥（2026-09-30）

首次打开患者报“页面未连接”、日志已注册却卡片超时，先读 [患者工具桥与医院身份排障](references/patient-tool-readiness.md)。

来源：用户报告 260929.9 顶部刷新必发“患者尚未加载完成”/“HIS 页面未连接”；260930.3 修复并本机连续真实点击 3 次验证既往就诊卡片正常。

- 同患者刷新不能无条件分配新 epoch + sendPatientContextPending：该函数会清空 mzChannel、finalEvents 并 invalidate 桥，页面持有的上下文 token 随即失效。应复用当前有效 epoch，仅重读后台数据；失败/换患者仍须新建上下文，禁止绕过写操作身份校验。
- 同患者 mz-context/open 恢复通道也须复用 epoch，避免“桥注册等待 final → 重连清掉 final”的循环。
- HIS 原始 hospital_id 与 license 归一化后的 hospital_id 可能不同；复用判断分别比较当前 epoch 的完整 pending 身份和完整 terminal 身份，任一权威身份匹配即可，不能把两份身份的字段拼接。跨患者/就诊/失败 epoch 必须拒绝复用。
- 既往就诊卡片应监听患者 readiness（包括刷新 busy），loading 时不查询，ready 后自动重新读。只 watch 患者 ID/epoch 会漏掉同身份的 final。加载中仍允许顶部刷新恢复，防止永久禁用。
- 现场验证先证明桥已注册且卡片能正常读取，再连续真实点击刷新验证。客户端重启后 HIS 页尚未自动注册/模板未就绪属于另一前置问题，不能把此前已经断连的状态当作刷新修复的正向基线。
- 行为回归：test/patient_history_readiness.test.js（真实 Vue watch、原始/规范身份、刷新 IPC 保留 epoch）及 patient_reload/patient_context 系列。


### 门诊/住院双来源切换补充（2026-09-30，260930.4）

用户在 260930.3 反馈“打开住院，再切门诊仍断连”，截图同时显示门诊患者头部和住院患者导航。根因：activatePatientContextSource 仍分配 display epoch 并 invalidate 目标桥，门诊 mzChannel/页面 contextToken 绑定旧 epoch；若加载未完成，旧 epoch final 也被丢弃。导航缓存则未绑定当前患者。

- 来源激活是选取已有患者，不是患者身份变更。保留槽位 pending/final/failure 和各桥原 epoch/token，通过受信主进程的 source_activated 标记重放目标来源；Pinia 仅对此受信激活允许切换到较早 epoch，普通旧 pending/final 仍拒绝。重放后立即补推目标来源文书/患者工具快照。
- freshNavigationContext 同时核对当前患者+就诊，渲染 push 和 get 接口都使用该过滤，不能显示或发送另一来源患者的页上下文。没有当前患者匹配的导航时返回 null。
- 门诊页面旧版失败可能已置 _dfaiElectronEmrRetryExhausted=true：重新进入同患者 keep-alive 页面不清该状态；安装修复客户端后需一次完整刷新预览页面，清旧重试状态再验新版本。不能把这次恢复的只读调试调用当成产品自动恢复。Vue 包装组件可能覆盖 DOM.__vue__，排查需沿 $children 遍历找到实际门诊组件。
- 实际验收必须门诊→住院（概览成功）→门诊（既往就诊成功、导航对应门诊）→刷新。260930.4 已按该路径本机实测通过；只测同患者刷新不足以覆盖来源激活。行为测试：test/patient_source_activation.test.js（保留在途 epoch/token、Pinia 双向激活及迟到事件拒绝、导航患者/就诊隔离）。


## 医院统一品牌配置（2026-09-30，260930.5）

配置入口：医院节点 Web /logo-settings 的「医院统一客户端品牌」；管理员 PUT /api/v1/branding/client，公开 GET 只返回名称/PNG/欢迎文字，ETag/no-cache。服务端 uploads/client_branding/branding.json 原子持久化；客户端每30秒按节点地址隔离缓存，断网保留，上线同步名称、Logo、欢迎页、悬浮球、托盘/Dock及 Windows 已有快捷方式图标，不改安装/更新标识。内嵌签名应用包图标仍由医院专属包生成。真实验证通过后台保存临时名称+Logo后观察正在运行客户端，随后恢复测试前值；若用户随后改配置，不覆盖用户的新值。

现有节点 UI 含未入库的权限定制时，不以干净全量 Web 包覆盖。可从提交快照构建 vite.client-branding.config.ts 的附加 JS/CSS，在现有 index.html 同源引入，仅 /logo-settings 插入组件，完整新版已含组件时跳过。Vite lib IIFE 模式必须 define process.env.NODE_ENV='production'；第一轮附加入口因 process 未定义不挂载，HTTP200不能证明浏览器脚本执行成功，必须实看配置表单。

### 自定义图标必须替换整个悬浮入口外观（2026-09-30，260930.6）

260930.5 仅把自定义PNG放进默认蓝色球内部，用户指出与上传图标不一致。自定义分支须取消外层背景、边框、圆环伪元素及默认蓝色阴影；用完整48×48 contain显示图片，保留拖动/点击和角标。默认SVG分支保留原样，平台预览采用相同尺寸。真实验收看悬浮窗口截图，不只看标题Logo或配置预览。

## 病历生成必须按真实模板做通用语义解析（2026-10-28 两轮返工）

**事故**：出院记录生成后，“诊疗经过、出院情况”为空，正文全并入“现病史_出院”。第一轮用假设的字段名调用接口，仅检查这两个字段非空就误判通过；第二轮只给旧模板加定向别名，虽修好现场，但被用户纠正仍不是通用方案。

**根因**：该 HIS 出院模板只有 13 个内部字段，没有独立的“诊疗经过、出院情况”；内部字段“手术内容、病理诊断”在编辑器中分别显示为“诊疗经过、出院情况”。模型按内部字面值把前两者置空，并把病程并入“现病史_出院”。这不是患者无数据，也不能靠硬拆整段病史修复。

**正确做法**：
1. 先取当前 EMR 会话真实 `code/name/display_name/structure_template` 和生成预览，禁止用常见病历字段名自行假设契约。
2. 用共享语义解析器按每次请求的 `display_name/name/doc_type` 动态归一字段语义，`display_name` 优先；不得绑定医院、模板 ID、字段 code 或顺序。无法识别的字段保持字面含义，不强行归类。
3. 旧出院模板别名只能作为兼容回退：出院记录且存在 `现病史_出院`、没有直接目标字段时，才把唯一的“手术内容/病理诊断”解释为诊疗经过/出院情况；直接目标存在或用于其他文书时，保留手术和病理原义。
4. 输出标签及结构化结果仍使用原 `code/name/display_name`，保证按 code 回填；不要在生成后按关键词强拆或跨字段搬运正文。
5. 回归必须覆盖任意 code/顺序、显示名与内部名冲突、旧模板回退、直接字段抑制别名、普通手术/病理字段及未识别字段。真实验收同时断言现病史不含入院后治疗、诊疗经过和出院情况分别进入对应字段；仅“字段非空”不算通过。未实际回填、保存或签名时必须声明验证边界。
6. 排查生成接口测试环境时，Python 版本、依赖版本及 `LLM_BASE_URL` 均可造成非业务失败；先用项目匹配环境跑通基线，再判断本次改动。


## 常用弹窗和本人技能范围（.9）

用户要求常用列表与编辑表单独立弹窗、保存时选择个人/科室病区/全院；所有者接口、范围事务、缓存回显、窄屏验收与 Mac 钥匙串等待的处理见 [院内技能范围与常用弹窗](../qc-ai-199-preprod/references/assistant-skill-governance.md)。
