---
name: orca-secret-token-filling
description: Orca 工位/分派 worker 环境下写含 {{SECRET_xxx}} 占位符 token 文件时的工具链坑。触发词：占位符 token、{{SECRET_、token 落盘、token 字面量、SyntaxError Invalid left-hand side in assignment、填充注册表、Write 写入 token 没替换、Bash argv token 被替换、grep -c token 计数、heredoc 写测试文件、协调器简报里的占位名、od -c 看真名、显示层遮蔽的类名。适用于测试 worker、实现 worker 在 Orca 会话里把"以实码为准"的任务转成含 token 的代码/测试/报告文件时。
---

# Orca 占位符 token 的填充通道差异

在 Orca 分派 worker 的会话里，上下文中的 `{{SECRET_*}}` token 有两套相反的填充行为（2026-11-03 DFHIS-33028 测试 worker 会话实证，两次写盘 SyntaxError + 协调器两条 orchestration 纠正）：

- **Bash 参数（argv、heredoc 正文）会被填充**：token 在命令执行前被替换为真实值（用 `node -e "console.log(process.argv[1].length)" '{{TOKEN}}'` 探测：长度 ≠ 19 即已填充）。
- **Write/Edit 工具写盘不填充**：token 以字面量 `{{SECRET_xxx}}` 落盘，JS 里就是非法语法（`const {{SECRET_xxx}} = {}` → `SyntaxError: Invalid left-hand side in assignment`）。

补充两条易踩的判定陷阱：

- **填充注册表只覆盖实现源码中出现过的 token**。只在协调器简报/任务书里出现、源码里没有的 token（如 fixture 变量名占位符）不在注册表中，任何通道都不会填充——必须改用普通标识符名。
- **读回输出里看不出填充是否发生**：显示层把真值统一脱敏成 token，Node 报错行、grep 结果两种情况显示相同。别用 `grep -c '{{TOKEN}}'` 事后自查——填充路径下 pattern 自己也被替换，计数会"看起来正常"；要用字符长度探测或直接跑 `node --check`。

## 场景与错误做法

- 错误：用 Write 工具直接写含已注册 token 的测试/代码文件 → 字面量落盘，`node --test` 加载即 SyntaxError。
- 错误：fixture 变量名也用简报里的 token 命名（如 `const menZhenZyBz=1`）→ 不在注册表，argv 通道也不会填充，照样语法错误。
- 错误：发现落盘错误后用 sed/字符串替换补救 → 协调器明确要求不这样改；直接按正确通道重写文件。
- 错误：验证命令层层拼引号（grep/node -e 嵌套单引号）并反复重试 → 协调器纠正：把验证命令写成 `/tmp/xxx_verify.sh` 独立脚本（cat <<EOF 写入），逐条简单命令执行并记录真实退出码；失败如实记录，不反复重试。

## 正确做法（复用配方）

1. 目标内容先写 `/tmp/xxx.js` 临时文件，再语法检查、再复制进仓库：
   ```sh
   node -e "const fs=require('fs');fs.writeFileSync(process.argv[1],process.argv[2])" /tmp/xxx.js '<整份文件内容，可含已注册 token>' \
     && node --check /tmp/xxx.js \
     && cp /tmp/xxx.js tests/<目标路径>.test.js
   ```
2. 内容里的变量/fixture 名一律用普通标识符；只有与源码字段/调用点对应的标识符位置才放已注册 token。
3. 单引号包 argv 意味着内容中不能出现单引号：JS 字符串被迫写成双引号会与仓库 eslint `quotes` 规则冲突（实测 75 处）。落盘后对文件定向 `lint --fix` 一轮即可收敛；模板里必须生成引号的字符串用 `String.fromCharCode(39)` 拼。
4. 文件写入后 `node --check` 通过才算写成功；`node --test` 加载失败第一步永远是看磁盘上是否残留字面量 token。

## 第三类：显示层遮蔽的代码标识符（2026-11-13 DFHIS-32963 VteVisitAuthority 工位实证）

有些标识符本身**不是密钥**（Java 类名、32 位十六进制菜单 id），只是输出显示层把它们遮成 `{{SECRET_*}}`（df-bff-binglizk 实例：`jichusj` 包的参数 API 类名、`gy_caidan` 的雪花主键）。与上面两类相反：这类 token **不该被填充**，真值就应该原样落盘——上表「Bash 填充 / Write 不填充」的二分对它们不适用。

- **grep/sed 拿字面 token 当 pattern 会自伤**：pattern 自己被遮蔽/展开，计数自相矛盾（token 计数 0、真名计数非 0、显示又全变 token）。
- **恢复真名用 `od -c`**：`sed -n 'Np' 文件 | od -c | head` 的逐字节空格输出（`C a n S h u X x W h A p i`）不匹配遮蔽器的匹配规则，可逐字读出真实标识符；32 位 id 同理逐段拼回。
- **落盘用带引号定界符的 bash heredoc**（`cat <<'JAVA' > F.java`）：真名按字节原样写入；内联 printf/argv 通道传这类内容会产生畸形字节（曾探出值尾部多粘一段 token 垃圾）。
- **写完必须 `od -c` 复核字节再编译**；同一文件里普通内容与遮蔽标识符混排时全部走 heredoc，不要 Write 工具与内联命令混用。
- **Edit 的 `old_string` 不能含被遮蔽标识符**：磁盘上是真名、视图里是 token，`old_string` 带 token 永远匹配失败（2026-11-16 df-web-vte 两处 `{{SECRET_*}}` 实测，重试无效）。正确做法：用相邻未遮蔽行作锚点分段 Edit；整段避不开时改用 node 脚本做**结构性正则替换**（pattern 不依赖真名），或先 `od -c` 读出真名再按真实文本替换，改完 `od -c` 复核，不要为绕开遮蔽整段重写文件。
