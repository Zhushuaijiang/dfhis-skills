---
name: cors-browser
description: 打开「跨域浏览器」——启动一个关闭了同源策略 / CORS 限制的独立浏览器实例，用于本地前端开发与联调。当用户要求打开跨域浏览器、关闭浏览器跨域限制、disable CORS、绕过同源策略做本地联调、调试跨域接口（如 http://localhost 前端调用其它域名/端口的本地后端）时使用。仅限本地开发测试，禁止用于登录敏感账号或日常上网。
---

# 跨域浏览器（CORS / 同源策略已关闭）

## 适用场景
本地前端开发时，前端页面（如 `http://localhost:5173`）需要直接请求另一个域名或端口的本地后端/接口（如 `http://192.168.x.x:8080`、自签 HTTPS 服务），浏览器同源策略会拦截。本技能启动一个**独立**的浏览器实例，关闭同源策略（CORS）限制，便于联调。

## ⚠ 安全红线（必读）
1. **仅限本地开发/测试**。该实例关闭了浏览器的同源保护，不要用来登录银行、邮箱、工作账号等敏感服务，也不要用于日常上网。
2. 使用**独立的 user-data-dir**（隔离的 profile），不会污染你日常浏览器的主 profile、已登录账号和 Cookie。
3. 用完即关。它是一个临时调试实例，不是你的常规浏览器。

## 关键原理
现代 Chrome / Edge / Brave 等 Chromium 内核浏览器**会忽略** `--disable-web-security`，除非同时传入一个**独立的** `--user-data-dir`。本技能的脚本始终带上独立 `--user-data-dir`，保证 `--disable-web-security` 真正生效。所以不要只手动传 `--disable-web-security`——那样通常无效。

## 如何调用
脚本位于本技能目录下，直接执行即可：

```bash
bash ~/.claude/skills/cors-browser/scripts/open_cors_browser.sh [选项] [url]
```

或先加可执行权限后直接调用：

```bash
chmod +x ~/.claude/skills/cors-browser/scripts/open_cors_browser.sh
~/.claude/skills/cors-browser/scripts/open_cors_browser.sh [选项] [url]
```

默认会自动探测浏览器（优先 Google Chrome），并以名为 `cors-dev` 的隔离 profile 启动，打开 `about:blank`。

## 常用示例
```bash
# 打开跨域浏览器（空白页）
~/.claude/skills/cors-browser/scripts/open_cors_browser.sh

# 打开本地前端页面（如 Vite/Vue/React dev server）
~/.claude/skills/cors-browser/scripts/open_cors_browser.sh http://localhost:5173

# 指定浏览器（chrome|chromium|edge|brave|arc|vivaldi）+ 打开页面
~/.claude/skills/cors-browser/scripts/open_cors_browser.sh -b edge https://localhost:3000

# 用独立 profile（互不影响 Cookie/localStorage，多套环境并行调试）
~/.claude/skills/cors-browser/scripts/open_cors_browser.sh -p siteA http://localhost:8080

# 自签 HTTPS 证书报错时，加上 --insecure 同时忽略证书错误
~/.claude/skills/cors-browser/scripts/open_cors_browser.sh --insecure https://localhost:3000

# 只打印将要执行的命令，不真的启动
~/.claude/skills/cors-browser/scripts/open_cors_browser.sh --dry-run http://localhost:8080
```

## 选项与环境变量
| 选项 | 说明 | 对应环境变量 |
|------|------|--------------|
| `-b, --browser NAME` | 指定浏览器：`chrome`/`chromium`/`edge`/`brave`/`arc`/`vivaldi`，默认自动探测（优先 Chrome） | `CORS_BROWSER` |
| `-p, --profile NAME` | user-data-dir 目录名，默认 `chrome-cors`；不同名字互不影响 | `CORS_PROFILE_NAME` |
| `-u, --url URL` | 打开的页面；也可把 URL 作为裸位置参数传入 | — |
| `--insecure` | 额外传 `--ignore-certificate-errors`，用于自签证书的本地 HTTPS | — |
| `--dry-run` | 只打印命令不启动 | — |
| `-h, --help` | 查看帮助 | — |

profile 存放根目录默认 `/tmp`（即默认 user-data-dir 为 `/tmp/chrome-cors`，系统重启后会被清空，适合临时调试），可用 `CORS_PROFILE_ROOT` 覆盖。

## 执行说明
- 脚本采用**直接调用浏览器二进制**的方式启动（而非 `open -na`）。原因：当 Chrome 已用默认 profile 运行时，`open -na --args ...` 可能挂到已有实例上而忽略这些 flag；直接用二进制 + 独立 `--user-data-dir` 能可靠地拉起新实例。默认等价命令（macOS）：

  ```bash
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
    --disable-web-security \
    --disable-site-isolation-trials \
    --user-data-dir="/tmp/chrome-cors" \
    [url]
  ```

- 脚本以 `nohup ... &` 后台拉起并立即返回，不会阻塞终端；该实例独立于你日常的 Chrome。
- Chrome 顶部会出现「You are using an unsupported command-line flag: --disable-web-security」横幅，属正常现象，正是跨域已关闭的标志。
- 仅支持 macOS（脚本解析 `.app` 内的二进制）。Linux/WSL 请直接用浏览器二进制并带上相同的 `--disable-web-security --disable-site-isolation-trials --user-data-dir=<dir>` 参数。

## Claude 使用约定
1. 触发本技能时，先用 `--dry-run` 或直接读脚本确认将要执行的命令；除非用户明确要求，**不要**擅自弹出浏览器窗口，先告知用户即将启动。
2. 若 `/Applications` 下没有探测到任何受支持浏览器，提示用户安装 Chrome/Edge/Brave 或用 `-b` 指定已安装的浏览器，不要静默失败。
3. 用户给出本地前端地址（如 `localhost:5173`/`localhost:8080`）时，把它作为 URL 参数传入，方便直接进入待联调页面。
4. 一次只启动一个实例即可；需要多套登录态/多环境并行时，用不同 `-p` profile 名区分，不要混用日常浏览器主 profile。
