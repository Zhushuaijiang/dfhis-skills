---
name: qc-ai-hospital-license-chain
description: qc-ai 医院授权全链路——199(3199) 导出授权申请 → 1.10:18790 厂商授权控制台签发 .lic → 3199 导入续期。用于 license/授权/.lic/签发/续期/授权控制台/授权台账/enable_vte 产品开关/machine_code/deployment_id 相关的开发、排障与续期操作。
---

# qc-ai 医院授权链路（导出申请 → 控制台签发 → 院内导入）

权威细节（端到端验证记录、回滚容器名、发布步骤）：仓内 `artifacts/license-app-20261119/RELEASE_NOTES.md`。凭证不入技能：console admin 密码在 1.10 `/opt/qc-license-console/.env`。

## 链路（续期/新签都走这条）

1. 医院侧 `192.168.1.54:3199`：`GET /api/v1/hospital-license/application`（`qc-hospital-license-application/v1`，含 hospital_id / deployment_id / machine_code `MC-<16hex>` / requested_products / contact）；qc-web-vue3 系统设置→医院授权有「导出授权申请」按钮。
2. 厂商控制台 `http://192.168.1.10:18790`：`POST /api/applications/parse` 应返回 `ok:true, unknown_products:[]` → 编辑台账行（改到期日等）→ `POST /api/licenses/{id}/issue` 产出 `LIC-<医院>-<日期>.lic`。
3. 回院内 `POST /api/v1/hospital-license/import`（upsert，`created:false` 属正常）→ `GET /api/v1/hospital-license/current` 核对 products 与起止日期。

## 坑（场景 / 错误做法 / 正确做法）

- **改 console 密码或 env 后不生效**
  场景：改 1.10 上 `/opt/qc-license-console/.env` 后重启容器。
  错误：`docker compose restart`。
  正确：`docker compose up -d --force-recreate`——env_file 只在容器创建时注入一次。console 发布一律 `./deploy/deploy.sh hermes-prod`（重建容器，端口 18790）。

- **控制台行按钮点了没反应（`row is not defined`，2026-11-19 两轮修复）**
  `qc-license-console/app/static/app.js` 的 `loadLicenses()` 在 `rows.forEach` 渲染完表格后绑定行按钮。循环外的点击回调引用了循环参数 `row`，点击时触发 `ReferenceError`。首次改用 IIFE，实参仍在循环外读取 `row`。
  在渲染回调里建 `rowsById` 映射，点击时按按钮的 `data-id` 查找行数据。用 `qc-license-console/tests/license_row_actions.browser.cjs` 回归「编辑到期日 → 签发」，断言弹窗打开、台账显示新日期、签发结果的 `payload.end_date` 已更新。`pageerror` 用于捕获未处理的页面异常。绑定异常若被 Promise 捕获并转为 toast，操作结果断言仍能检出按钮失效。测试跑法：`qc-license-console` 自身无 node_modules，须借隔壁仓依赖——在 `qc-license-console/` 目录执行 `NODE_PATH=../qc-web-vue3/node_modules PLAYWRIGHT_CHANNEL=chrome node --test tests/license_row_actions.browser.cjs`，仓库零安装。
  台账更新后需要重新签发，医院导入旧 `.lic` 会保留旧期限。

- **新产品开关 DB 里有、页面不显示**
  场景：DB `enable_vte=true` 但授权列表/产品弹窗不出现「VTE 防治」。
  错误：只改 qc-server 加字段。
  正确：qc-web-vue3 侧同步补 `HOSPITAL_LICENSE_FEATURE_FIELDS` / `HospitalLicenseWritePayload` 与文案，否则前端序列化层直接丢弃该字段。

- **发布通道**
  错误：用 `qc199-image-release-executor` 发 3199 的 `qc199-pg-*` 栈。
  正确：`qc199-pg-*` 不在 executor 范围（executor 管的是 `qc-oneclick-v8-exact-etl-isolated-*`）——docker rename+run 手工换镜像，保留 `*.rollback-*` 旧容器可回滚。

- **前端仓库口径**
  `qc-web/`（React，HospitalLicenseManage.tsx）未同步授权功能，199 实际跑 qc-web-vue3；授权功能改动以 qc-web-vue3 为准，React 侧要么补齐要么明确废弃，不要两边各写一套。

## 已知安全缺口（改授权逻辑前先知道，别当 bug 修反了）

- `.lic` 仍是 HS256 共享密钥签名（199/152/console 同一把 64 位钥匙）：持院内密钥即可伪造厂商签名；升级方向 Ed25519/RSA-PSS。
- hospital 侧 `normalize_payload` 会剥掉 `deployment_id`/`machine_code`，靠 raw-payload fallback 放行——机器绑定实际未生效；要真绑定需保留字段并与 `get_or_create_deployment_id()`/`machine_fingerprint()` 比对。

相关：`qc-ai-199-preprod`（3199 环境与发布）、项目记忆 `vendor-license-console-1-10`。
