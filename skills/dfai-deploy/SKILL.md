---
name: dfai-deploy
description: Run the DFAI production-style remote deployment on 192.168.1.54. Use when the user asks to "走发布", "联机运行发布", "运行 /opt/build.sh", "dfai 发布", or gives the SSH target root@192.168.1.54 with the build script path /opt/build.sh.
---

# DFAI Deploy

## Workflow

Use this skill only for the existing DFAI deploy host and script. Do not make code changes, commits, pushes, or environment edits unless the user explicitly asks for them in addition to deployment.

1. Start the remote deployment:

```bash
/opt/homebrew/bin/sshpass -p 'cloudhis@2123' ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null root@192.168.1.54 '/opt/build.sh'
```

Run from the current workspace if available:

```bash
D:/MacRestore/workspace/dongfang/his/dfai
```

2. Poll the running command until it exits. Do not send a final answer while the deploy session is still running.

3. Treat these warnings as non-blocking unless followed by an exit failure:

- `Failed to create bin at /opt/dfai/node_modules/.bin/service`
- Sass legacy JS API warnings
- Browserslist data warnings
- Tailwind `purge`/`content` warning
- Vue `>>>` or `/deep/` deprecation warning
- Vite chunk size warnings
- PWA maximumFileSizeToCacheInBytes warnings
- `PM2][ERROR] Process or Namespace main not found`

4. If the command exits non-zero, inspect the failing section and fix only deployment-environment issues that are clearly safe and already known for this host, such as missing non-interactive PATH or service dependency installation in `/opt/build.sh`. Then rerun `/opt/build.sh`.

Known remote script requirements:

- `/opt/build.sh` must make `pnpm` available in non-interactive SSH sessions, typically with `export PATH=/usr/local/src/node/bin:$PATH`.
- The service build requires dependencies before `pnpm build`; the script should run `pnpm install --force` in `/opt/dfai/service/`.
- Private npm access should already be configured on the host via `/root/.npmrc`.

5. Success criteria:

- `/opt/build.sh` exits with code `0`.
- The output reaches `开始重启项目`.
- PM2 reports app `dfai-v2.5.0` with status `online`.
- PM2 saves the process list successfully.

## Final Response

Respond in Chinese. Keep it concise and include:

- whether `/opt/build.sh` succeeded
- that `admin`, `chat`, and `service` built and deployed if shown
- PM2 app name, status, version, and PID when available
- any blocker if deployment failed
