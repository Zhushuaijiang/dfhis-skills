---
name: df-auth-shell-delivery
description: "实现、生成、联调、发布或交付 df-auth-shell 东昉产品开发平台及其 Vue/Spring Boot 产品工厂时使用；覆盖 df-product 清单、npm tarball/Maven BOM 仓外消费、双模式 SSO、fat JAR 生命周期、OIDC 启动顺序、HIS 152 mTLS 和 macOS Bash 验证。"
---

# df-auth-shell 交付守则

适用于 `D:/MacRestore/workspace/dongfang/df-auth-shell`。先遵循仓库 `AGENTS.md` 与 `docs/development-standards/`，本技能只补充真实 P4 联调发现的非显然故障路径。

## 产品工厂端口传播

- `df-product/v2` 清单是前端、独立 BFF、API 与部署制品端口的单一来源，并用 `platformRelease` 精确绑定发行；v1 只允许双读和显式迁移。模板不得保留设备样板或首个产品的固定端口。
- 每次新增或修改 `create-df-product` 模板，要在临时 workspace 生成一个端口不同于现有样板的产品，并断言 Vite 的 `/bff`、`/oauth2`、`/login/oauth2` 代理都指向清单 `bffPort`。
- 浏览器验收必须同时覆盖 Shell 内微应用和产品独立入口；独立入口应使用自己的 BFF/client/Cookie，并可复用 Auth Center 会话完成 SSO。

事故证据：2026-08-26 P4 医保样板的清单 BFF 端口为 `7300`，生成 Vite 配置却沿用了设备样板 `7200`。Shell 模式可用掩盖了独立模式的 HTTP 500；修复方式是模板替换 `__BFF_PORT__`，并用生成器回归测试同时断言正确端口和旧固定端口不存在。

## 平台发行与仓外消费

- workspace 的 typecheck/build 不能证明 npm 包可发布。每个公开包都要 `pack`，检查 tarball `package.json` 无 `workspace:`、`file:` 或本机绝对路径，并逐项确认 `main`、`types`、`style`、`exports` 指向的文件真实存在。
- Vue/Vite UI 包必须验证 tarball 的根 `dist/index.d.ts`，不要只看 Vite JS/CSS 构建成功。`vite-plugin-dts` 在 monorepo tsconfig 下可能生成 `dist/<package>/src/index.d.ts`；用 `entryRoot: 'src'`、明确 `outDir` 和 declaration rollup 固定消费者路径。
- 仓外 npm 验收要把全套 `@df/*` tarball 建成临时 overrides。只把生成项目的顶层依赖改成 file tarball 不够，包内精确传递依赖仍可能去公司 registry 拉取，从而 404 或错误复用已发布旧包。
- Java 验收要先把 parent 支持 POM、BOM 和公开 Starter 部署到临时 file repository，再用全新的 `maven.repo.local` 编译仓外产品。仅在 reactor 中 `mvn install` 会掩盖已发布子 POM 找不到 monorepo parent 的问题。
- 产品 BOM 只包含产品公开消费面：auth API/starter、BFF starter、HIS connector API/client starter；`df-his-sdk` 属于 Auth Center→Bridge 内部适配器，Auth Center、Shell BFF、Bridge、Gateway 等部署应用都不得进入 BOM。

事故证据：2026-08-27 P6 首次仓外验收发现 `@df/shell-ui` 的 package `types` 指向 `dist/index.d.ts`，tarball 却只有嵌套声明；修正声明 rollup 后，第二轮又发现 `@df/product-runtime` 的 `@df/platform-sdk` 传递依赖仍访问 registry。最终以 tarball exports 检查、全套临时 overrides、Maven file repository 和全新缓存完成独立前端双模式构建及 BFF/API 编译，并纳入 `./scripts/verify.sh`。

## 公司 Maven 发布闭环

- 平台公共 Java 制品发布到医共体同款 `df-starter`，`df-mic-api` 只保留给医共体 API 契约。凭据只能来自用户或 CI Maven settings 的同名 server，不得写入 POM、脚本或日志。
- 根 reactor 发布必须用精确 `-pl` 白名单列出 parent 支持 POM、BOM 和五个公开 artifact；禁止 `-am`。即使今天依赖图安全，未来新增依赖也会让 `-am` 静默扩大发布面。
- 启用 `deployAtEnd=true`，默认发布脚本只写临时 file repository；必须使用显式 `--publish` 才能写公司仓库。发布前运行全门禁，发布后用空全局 settings、全新 `maven.repo.local` 和仅含 `df-starter`/Central 的临时 settings 构建生成的仓外 BFF/API。
- 远端验收逐项检查全部公开 GAV 的 `_remote.repositories`、仓库专属 snapshot metadata 和时间戳 snapshot value。Maven 本地缓存会把下载结果规范化为 `*-SNAPSHOT.jar/pom`，不要错误要求本地保留远端时间戳文件名。

事故证据：2026-08-27 P7 独立发布审查发现根 `mvn deploy -P rdc` 会发布全部 16 个模块，带 `-am` 的候选方案也会随未来依赖漂移误带内部应用。最终固定 7 个 GAV 白名单、无 `-am`、`deployAtEnd=true`，并将 `0.0.1-20260827.074121-1` 发布到 `df-starter`；全新缓存生成产品的 BFF/API 均成功构建，7 个制品的远端来源证据完整。

## 打包与启动生命周期

- 最终 `./scripts/verify.sh` 前，若服务直接从 `target/*.jar` 运行，先优雅停止这些服务。不得让 Maven `package` 替换正在执行的 Spring Boot fat JAR。
- 打包完成后先启动 Auth Center，轮询其健康端点到 `UP`；再启动需要获取 issuer discovery 元数据的产品 API/BFF，最后启动前端。
- 重启使用内存开发库的 Auth Center 后，要重新执行产品登记/激活，再走一次真实浏览器登录回跳；仅看旧页面或旧 Cookie 不算运行态验收。

事故证据：2026-08-26 P4 在运行服务时重新打包导致 BFF/API 随后返回 500；并发冷启动又使 BFF 在 Auth Center 就绪前解析 issuer 失败。正确收口顺序为“停服务 → 全量门禁 → Auth Center 健康 → API/BFF 健康 → 产品登记 → 前端 → 浏览器验收”。

## HIS 152 运行档案验证

- 实网 E2E 脚本除静态检查外，必须提供显式标记的本地全链自检：使用临时 PostgreSQL、正式视图 SQL、专用只读角色、旧验密契约桩和实际 mTLS 启动 Gateway、Bridge 与 HIS 模式 Auth Center。自检结果必须标记为 `LOCAL CONTRACT SELFTEST` 或等价名称，禁止记作真实 152 验收。
- 面向公司 macOS 开发机的 Bash 脚本要兼容系统 Bash 3.2。启用 `set -u` 时不要展开可能为空的数组（即使先写了 `local array=()`）；可选参数应使用显式 `if` 分支，且必须在实际系统 Bash 下执行完整脚本，而不只跑 `bash -n`。
- 自检凭据随机生成，只进入 0600 临时文件/config-tree 或子进程环境；进程 argv、日志、结果 JSON 和仓库不得出现口令。退出后检查临时数据库、桩服务、证书、Cookie 和日志均已清理。

事故证据：2026-08-26 P5 的 `his-152-e2e.sh` 已通过语法检查和单元测试，但首次全链自检在 macOS Bash 3.2 因空 `san_args[@]` 在 `set -u` 下报 `unbound variable`，证书尚未生成即退出。改为有/无 SAN 两个显式 keytool 分支后，本地 PostgreSQL → Gateway → 双 mTLS → Bridge → HIS 模式 Auth Center 表单登录全链通过，同时保留真实 152 视图未部署的外部门禁。

## 人员目录与 opaque 引用消费

- 业务明细若只拿到 HIS/Provider 的人员引用，前端不得把引用当作姓名、提交姓名回写或通过分页猜测人员；由产品 BFF 在当前已验签租户/院区上下文中调用统一 staff-directory resolve 接口，返回最小在职投影后再展示。解析失败必须保留脱敏业务结果并给出可理解的降级提示，不能回退旧 `zhiGongGl/getPage` 或 fixture。
- 新增 `operatorStaffRef` 等跨域字段时，同时补齐 canonical DTO、严格 wire/parser 合同、服务端权限/院区隔离测试、前端“不渲染内部引用”测试和 152 shadow-read oracle；仅增加字段或本地 mock 通过不算闭环。

事故证据：2026-09-03 医保结算详情接入 staff-directory 时，旧页面依赖 `zhiGongGl/getPage` 全量职工列表映射经办人。正确改法是服务端返回可选 `operatorStaffRef`，前端仅在缺少 `operatorName` 时按短时会话解析并显示 `displayName`；测试明确断言 `staffRef` 不出现在页面文本中，真实 152 视图和 shadow-read 仍保留为外部门禁。

## 完成证据

至少保留：全量门禁退出码 0、后端健康检查、产品诊断与激活结果、Shell/独立入口真实 SSO、已验签用户/租户/组织上下文、控制台 error 为 0，以及浏览器无 token/bearer 持久化。涉及 152 时仍须额外执行仓库规定的受控 HIS E2E。
