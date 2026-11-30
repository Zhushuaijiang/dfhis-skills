---
name: qc-ai-vte-rules
description: DFHIS-32963 VTE 评分规则与执行域的归属分工、鉴权口径、执行栈与排障路径。用于 VTE 规则维护界面归属（df-web-vte 系统82 ↔ qc-ai 平台分工）、HIS 调 qc-ai 无共享密钥（仅 X-Operator-Id/Role/Hospital-Id 头）、exec_type=sql/json/llm 执行引擎与 exec_mode 判定、试跑四态（命中/未命中/数据不足/不适用NA）、规则 SQL 表映射（mr_disease/mr_operation）、qc_rule_exec_config/qc_rule_sys/vte_qc_worker 落库形态、VTE 入口不可见三连排查、152 vte_* 表与 medqc 落地表现状、RLS/domain_scope 隔离、is_enabled 未启用导致全量 0 条假通过、21 项指标 SQL 状态与派生修复、医院阈值缺失 NO_DATA、成熟队列分母与 observation_cutoff_at 口径裁决（W95/W97/W103）、工作台九端点 VTE_WORKBENCH_READ_UNAVAILABLE 根因=df_bingli 数据源账号缺 vte_% 表授权（pg_stat_activity+has_table_privilege 排障、按表属主分通道 GRANT、读响应防泄漏契约）。触发词：VTE、vte_rule、biz_domain=VTE、enable_vte、vte_guizebd、规则管理、na_hits、qc_rule_exec_config、vte_sql_compiler、vte_qc_worker、qc-server/.venv、apply_migrations.sh、-k vte 回归汇总行、无关 ETL 用例判读、ResponseMessage 解包、encounterRef 映射、VTE_WORKBENCH_MISSING_VISIT、vte_chufagz、vte_pgshiji、vte_trigger_config_source、触发规则配置、NO_TIMING_ROW、W96、W104、时机时限派生、df_yiliaogl 越层、指标 recompute、recompute_indicators、SQL_ERROR、SOURCE_UNBUILT、NO_DATA、vte_indicator_dict、指标字典、W95、W97、indicator_parameters、宽分母窄分母、authProvider、getAuthorization、qiankun 挂载鉴权转发、apiBase、/api/<服务名> 路径形态、winbff-binglizk、lc-binglizk 差分、懒加载 chunk 校验、MethodArgumentNotValidException、NET-SENT、W100、W101、CHECK 约束加宽、ck_vte_pgrz_lx、vte_pgrz、约束名不符、23514、迁移回滚验证、W103、VTE_WORKBENCH_READ_UNAVAILABLE、df_bingli 数据源、has_table_privilege、GRANT 授权矩阵、run_152_owner、响应防泄漏、JdbcVteWorkbenchReadRepository；199 门户真实端点探针（门户→网关链路、apiBase 未解析不得中止、前缀扫描+actuator 对照组、ROUTE-ABSENT 判定词表、看门狗预算、跨环境证据标注、门户直跳 /apps/82/）；VTE 外部视图与 ETL 租户/院区双语义、ETL_VTE_SOURCE_CAMPUS_ID、VTE_SOURCE_HOSPITAL_CODE_UNKNOWN、QCTEST tenantid 回滚与量表复合唯一键冲突、规则 SQL 全量核对误判陷阱（正则抽表别名误取、布尔 IN 列表里的 '0' 字面量假阳性、active+inactive 都要扫、「0 处需改」也是结论）；智能评估页面报 ValueError 但规则试跑命中（ETL_VISIT_REFRESH_UNAVAILABLE、id:invalid_integer、doc_id 映射自增 id、就诊补采失败）；手术 ETL 视图 medqc_inpatient_surgery_info_view 状态过滤 zhuangtaibz IN (1,6,7)；纯 HIS 侧 VTE 发布包与 qc-installer 联动顺序（his-vte-init-manifest.json、02a/02b/02c 拆分、08b 院区 `__YUANQU_ID__` 与 08c 桶别名 `__OSS_BUCKET_ALIAS__` 参数化、sync-v2-templates-to-oss.sh、先于 his-init.sh 探测 vte_pingfenmb 执行、新医院上线防踩坑清单/8仓联动/his-vte-nginx.conf.template）。
---

# qc-ai VTE 评分规则域（DFHIS-32963）

权威口径文档在 qc-ai 仓库 `yunxiao/DFHIS-32963/rules/07–17` 号（尤其 12/13/17 号定稿）；本技能只留跨会话不变的口径与排障路径，不复制文档细节。

## 三分工（12 号定稿，不再变）

- **人写规则＝qc-ai 平台**「VTE 防治→规则管理」页：SQL/LLM 提示词/版本/试跑/发布的唯一编辑入口（复用既有 `QualityControlPoints.vue`/`SqlExecConfigForm.vue` 能力）。不要去 df-web-vte 重做编辑器。
- **人配业务＝HIS `df-web-vte`（VTE 系统 82）**：Word 第 9 章 6 个维护页签＋「规则管理」页签，共 7 页签一个工作台；`82020003` 是**整个工作台**的功能/菜单入口，不是独立规则菜单。术语「HIS」必须指「HIS 中的 VTE 系统 82」，不能读成主数据系统 19。
- **机器跑规则＝qc-ai** 执行面 E1–E3（`/api/v1/vte-qc/tasks/start`、`/tasks/status`、`/rules/preview`）。规则正文不走视图、不走 ETL、不落 HIS 表。

## VTE 工作台读接口分层（W88 裁决，2026-11-12）

来源：qc-ai `artifacts/vte-dev-plan-20261109/wave2/W88_LAYERING_DECISION.md`（W85 工位实测 + 总控复核）。

```
df-web-vte（前端，只调 BFF）
  ↓  /lc-vte/*
df-bff-binglizk（鉴权 + 受控转发，无 DB）
  ↓  Feign（mic-lc-bingliku-api）
df-mic-bingliku（JPA/QueryDSL，直读 df_yiliaogl 的 vte_*）
  ↓  HIS 库 df_his / schema df_yiliaogl
```

- **BFF 没有 JDBC**：df-bff-binglizk 的 `runtimeClasspath` 只有 `dfapp/dfcore/dfcloud/dfmessage/dfredis` 等 starter ＋ `mic-*-api` Feign 契约，resources 下 5 个 bootstrap，无直连数据源。任务书写「在 BFF 的 `/lc-vte` 下直查 df_yiliaogl 的 VTE 表」属于分层写错，照此派单做不出来——定归属前先核 runtimeClasspath 有无 JDBC 驱动/数据源。
- **通用问法**：凡「VTE 工作台取数」先问数据在哪个库——HIS 库（`df_yiliaogl` 的 `vte_*`）→ mic 服务读、BFF 转发；qc-ai 库（`medqc.*`）→ qc-server 读、BFF 转发。不要把两者混在一个服务里，也不要在 BFF 里直连数据库。
- 最小改动落点＝已有 JPA/QueryDSL 与既有 VTE 仓储的 mic 服务（`df-mic-bingliku` 已含 `BingLiVteSource2Repository` 等）；前端仍只经 BFF（X04 红线：浏览器不得直调内部端点）。
- 不变约束：空数据返回空集合（不是 null）、缺值落 null 不推导；`revision` 必须保留「未选中也保存」的行（K28 语义）；tenantid 过滤、参数化查询、只读、不写库。

## W91/W92 BFF 集成契约：envelope 解包与标识映射（2026-11-12 定稿）

来源：`artifacts/vte-dev-plan-20261109/wave2/W91_INTEGRATION_ARBITRATION.md`（W92 BFF 已按此实现 f185f12，12 测试绿；W93 前端适配任务书）。

- **C2 envelope**：BFF 原样透出 mic 的 HIS 标准 `ResponseMessage{returnCode, returnData}`（不二次包装——`ResponseMessage` 是全站既有 `@ResponseResult` 包装，为 VTE 单改 envelope 会破坏站内一致性）。前端**只在 `workbench.bff.mjs` 一处**统一解包：`returnCode===1` 取 `returnData`；`returnCode!==1` 必须抛业务错误（带后端 message/码），**不得降级成空数组**（否则后端鉴权失败会显示成「无数据」掩盖问题）；`returnData` null/缺失 → 空集合（「成功但无数据」合法态）；无 `returnCode` 的裸形态（既有 mock/测试）原样使用。解包函数一处实现全仓复用，不在每个资源处各写一遍 if；HTTP 层（http.mjs）只取 JSON 不解包。
- **C1 标识映射在 BFF 层**：前端只发 `encounterRef`/`assessmentId`（W70 契约冻结）；BFF 解包 `encounterRef.internalEncounterId` 优先、空则 `sourceEncounterId`，都空 → 拒绝 `VTE_WORKBENCH_MISSING_VISIT` 不转发；`assessmentId` 直接透传为 `huanZhePgMbId` 查询参数；mic 端点签名保持 `bingRenZyId`（HIS 内部命名，不外泄到前端）。
- **C4 头透传**：mic 侧 `getTenantId()` 从 RequestHeaders 取——BFF Feign 调用必须带原始 `tenantid` 头，重复头按 `HisQcTenantHeaderFilter` 语义去重（实测 `"0, 0"` → `"0"`）；`yuanQuId` 存在则透传备用（VTE 表尚无院区列，不参与过滤）。
- **排查口诀**：前端「界面永远空」先查 envelope 是否已解包——W93 勘察发现 `workbench.bff.mjs` 按裸数据 `itemsOf(timeline.data)` 解析，真实 BFF 返回整包 `{returnCode,...}` 时取不到数组，看着像没数据实为解包缺失。

## df-web-vte 在 HIS 宿主里的鉴权链与 API 形态（2026-11-12 W100 读路径打通实证）

来源：`artifacts/vte-dev-plan-20261109/wave2/VTE_BACKEND_DEPLOY_RECEIPT_20261112.md` §8（根因链逐层实测，非推断）。

- **qiankun 子应用鉴权注入是三层契约，缺一即「前端根本不发请求」**：宿主传的是 `props.authProvider`，子应用 request `createInstance` 的选项名却是 `getAuthorization`，而 `src/main.js` 的 qiankun 挂载调用**根本没转发**任何一个 → 鉴权链全空。症状判据：E2E `NET-SENT`（前端是否真的发请求）count=0，而不是 4xx——独立 dev server（localStorage token）能跑、嵌进宿主就哑，先查 props→请求层选项名的传递链。修复模式（W100，`src/integrations/host-auth.mjs`）：`resolveGetAuthorization(props)`＝getAuthorization 优先、authProvider 回退、只接受函数，main.js 挂载调用补转发；commit `77ca1c6`、发布 `web-vte-test #18`，上线校验＝入口包 hash `vte.61798f6a…`→`vte.3755e9a7…` 且包内 authProvider/getAuthorization 各 1 处。修复后 W94 真实门户 E2E 12/17→14/17、`NET-SENT` PASS。**续层口径（宿主 HIS 上下文头注入、qiankun 沙箱 realm 分裂、合并后守卫、签发方 404）见 `dfhis-vte-system`「W100/W102 token 之后的第二层」与「W102 复验」两节，本技能不重复正文。**
- **HIS 前端真实 API 形态是 `/api/<服务名>/...`，不是裸 `/lc-vte/...`**：HIS 前端 baseURL=`/api`、服务名作为下一段路径，BFF 实际 URL＝`/api/winbff-binglizk/lc-vte/*`（部署单元是 winbff-binglizk）；不带服务名前缀直打 8015 nginx 得 405＝路由形态问题，不是部署失败。df-web-vte 的 apiBase 曾错配 `lc-binglizk`（Spring MVC 无该路由，全 404），**差分实测两前缀**（lc 全 404 / winbff 全 200）一次定位；E2E 探针必须用 winbff 前缀（PROBE-CONTRACT/PROBE-DIFFERENTIAL 失败即因仍用 lc 前缀）。
- **401 是上线证据不是失败**：未登录真实请求得 401 `{"exceptionPosition":"his-gateway","returnCode":70001,"身份认证…"}`＝路由存在、网关鉴权前置拦截；拿既有端点做对照组（新旧端点行为一致）即可证新端点已随镜像上线。不能因为要「看到数据」绕过鉴权。
- **线上 dist 校验必须定位真实加载的 chunk**：W94 曾据入口包 0 处 `returnCode` 误报「W93 未部署」，实测适配代码在懒加载分块 `workbench.ee919558….js`，本地 dist 与线上同一文件均含 `returnCode=1`。宣称「某适配没上线」前先确认该代码在入口包还是懒加载分块，并在真实加载的文件里 grep。
- **W101 已定位未闭环（状态以回执为准）**：`NET-200` 失败＝HTTP 200 但 body 是 `MethodArgumentNotValidException`——BFF `VteWorkbenchReadReq extends VteScopeReq` 的 `bingRenId/bingRenJzId/门诊住院标志` 均 `@NotBlank/@NotNull`，前端只发 `encounterRef`，**Bean 校验在 W91 C1 解包逻辑之前就拒了**。修法方向：DTO 接受两种形状、解包与必填校验前移到 Service、`encounterType` 映射不出即拒绝（不默认 2）。

## W103 工作台读链路根因：数据源账号 df_bingli 授权矩阵与响应防泄漏（2026-11-13）

来源：`artifacts/vte-dev-plan-20261109/wave2/READPATH_GRANT_RECEIPT_20261113.md`（152+199 实证）。

- **工作台端点齐报 `[VTE_WORKBENCH_READ_UNAVAILABLE]`（returnCode=0）先查数据源账号的表授权，不是代码缺陷**：mic-lc-bingliku 的 JDBC 数据源账号是 **`df_bingli`**（账号/角色，注意与同名 schema 区分；`pg_stat_activity` 实查 152 上该账号持 13 条 PG JDBC 连接即证）。`df_yiliaogl` 的 vte_% 表授权矩阵只有 df_waibujk/df_yiliaogl/df_zhushuju/jk_zhongzhen 等 9 个账号、**不含 df_bingli** → 任何查询 `permission denied`，被统一包装成读不可用；199 同款（6 条连接、SELECT 全 f）。排障姿势：`pg_stat_activity` 找持连账号 → `has_table_privilege(...,'SELECT')` 矩阵回读 → 按表属主分通道 GRANT → 回读矩阵全 t 才算闭环。
- **新建 vte_% 表的 GRANT 清单默认要带上 df_bingli**：只授 df_waibujk/df_zhushuju（历史授权面）不够，mic 读链路走 df_bingli。GRANT 按表属主分通道：df_yiliaogl 属主 16 张走属主账号（152 工具 `artifacts/vte-w56-infra-20261111/run_152_owner.py`，复制 df_zhushuju 直连版改 `-U df_yiliaogl`，口令运行时从环境参考文件读、不落盘）；df_zhushuju 属主表（152 三张 vte_chufagz/vte_guizebd/vte_guizemz、199 两张 vte_guizebd/vte_guizemz 走 `q199w.sh`）走 df_zhushuju 通道；199 无 `df_yiliaogl.vte_chufagz`（该表仅 152 建，HIS 侧可选维护副本）跳过属预期。授权类 SQL 用 `\gexec` 按 tableowner 过滤生成 GRANT，避免逐表手写漏授。**2026-11-16 起作废**：VTE 后端已迁 `df-mic-yiliaogl`，152 回收了 `df_bingli` 对 `df_yiliaogl` 的 schema USAGE 和全部 `vte_*` 表级授权（回收后 0 条，df-web-vte `docs/ENVIRONMENT_REGISTRATION.md` 11-16 节）。上一条里 `df_bingli` 的事实和下一条「三件套」里 `GRANT … TO df_bingli` 属旧病历库链路，不要照做；新表授权按现网「角色×表」矩阵对齐，见 `dfhis-data-change-sql`「必须避开的坑」第 8 点。
- **响应防泄漏契约（上一轮补丁返工教训）**：读仓储异常**不得**把 `ex.getMostSpecificCause().getMessage()` 等驱动/SQL/schema 细节拼进响应——既有单测 `JdbcVteWorkbenchReadRepositoryTest.timeline_dataAccessFailure_refusesExplicitlyWithoutFailEmptyOrLeak` 明确响应文本不得带出 SQL/schema/驱动细节。正确形态＝响应保持通用文案 `[VTE_WORKBENCH_READ_UNAVAILABLE]`，完整堆栈写服务端日志。动 `JdbcVteWorkbenchReadRepository` 错误处理前先跑该契约测试（修复 df-mic-bingliku `74dc2e71`，RC_2.16.1_250514 `7315d36f`，Jenkins lc-bingliku-test #250 发布）。
- **GRANT 后配置端点先呈 EMPTY-OK 不是又坏了（2026-11-13 当时基线，同日已被真实种子覆盖）**：vte_pingfenmb/xm/jingji 双环境 0 行、yufangcs/huanzhepgmb 仅零星 QCTEST 行——读链路刚通、真实字典未种子时，空集合是合法态，别据此重开排障。2026-11-13 真实字典已落两环境（见下节「真实字典种子」）；此后配置端点再看到 0 行，先核是否被清、是否连错租户/环境，不要回到「授权矩阵」重排。
- **上一轮只授表级 SELECT 还不够：跨 schema 读要三件套（2026-11-13 W103 第二根因）**：①表级 `GRANT SELECT` ②**schema 级 `GRANT USAGE ON SCHEMA df_yiliaogl TO df_bingli`** ③读 `df_waibujk.medqc_vte_*_view` 时视图本身另授 `SELECT`。缺 ② 的报错与缺 ① 不同——是 `permission denied for schema df_yiliaogl`，且**只出现在服务端日志的原始 cause 里**（响应仍被包装成通用文案 `[VTE_WORKBENCH_READ_UNAVAILABLE]`），只看响应分不出哪一层缺授权，必须查服务端日志（VictoriaLogs）原文；缺 ③ 的症状是基表已授但直查视图仍因视图引用权限失败。回读口径＝`has_schema_privilege` + `has_table_privilege` 双矩阵全 t 才算闭环（152：df_yiliaogl 属主 16 张 + df_zhushuju 属主 3 张 + USAGE + 2 张 df_waibujk 视图；199：16 + 2 + USAGE + 2 视图）。
- **属主通道执行迁移文件会被 `CREATE SCHEMA` 打回整事务**：迁移脚本以 `BEGIN…COMMIT` 包裹、首句是 `CREATE SCHEMA IF NOT EXISTS` 时，无库级 CREATE 权限的账号（152 上 `has_database_privilege(df_yiliaogl, df_his, CREATE)=f`）报 **42501 permission denied for database df_his** 并**中止整事务**——`ON_ERROR_STOP=1` 下只看到 `BEGIN` + 一条错误，后续语句全部回滚。正确做法＝改逐语句自动提交重放（语句文本与迁移文件逐字一致），已存在 schema 的 `CREATE SCHEMA` 视为语义空操作；属主不是发起账号的表（`vte_chufagz` 属主 df_zhushuju）走属主通道补注释/索引/种子，其余列按属主分别回读。
- **回读 0 行 ≠ 列/对象不存在**：`information_schema` 对当前账号**无 SELECT 权**的表不可见——同一查询在属主通道返回列名、在非属主通道返回 0 行。判「列缺失」必须用属主通道或 `pg_catalog` 回读，不能拿 0 行当缺失证据（与 `qc-ai-199-preprod`「错库 0 行不等于对象不存在」同族）。

### 真实字典种子已落 152/199（VTEREAL-，2026-11-13）

**场景**：配置端点 EMPTY-OK 后补真实 VTE 字典（量表模板/评分项/禁忌/预防措施/评估时机）。

- **结果与身份**：7 张 `df_yiliaogl.vte_*` 字典表共 **153 行（152）/ 151 行（199）**，统一 `tenantid='0'`、主键前缀 `VTEREAL-`（真实配置行不加 QCTEST 前缀）、`zuofeibz=0`；两环境各重跑一次均 `INSERT 0 0`/`UPDATE 0`（幂等）。回滚按 `VTEREAL-%` 前缀**子表先删**，不碰 QCTEST 行。字典为平台级租户 `'0'`；单院租户上线时按租户复制行、`mubandm`/`xiangmudm` 编码保持不变（消费 SQL 按 `xm.tenantid=:tenantId` 过滤）。
- **内容权威三级（防手抄错）**：docx 设计文档＝条目名/分值/分档的**内容权威**；`SCALE_THRESHOLD_MATRIX.md`＝分档边界裁决；W79 `catalog.json` 与 r22 数据集只用于**编码与规则绑定引用**（生成器直读 catalog，不手抄条目名）。catalog 与 docx 的 8 处分歧（Caprini 肥胖阈值/输血项、Queensland 家族史与产前 12/14 位、高风险 5 vs 4 行等）按 docx 落库并在 `zidongpfgz` 内嵌标注待裁，不静默二选一、不改 r22 定义。
- **199 少 2 行不是失败**：`vte_yufangcsfl` 的 `(tenantid, flmc)` 唯一键被 QCTEST-FL-01/02 占用，两条 VTEREAL 分类行按 `INSERT…WHERE NOT EXISTS` 幂等跳过；种子内嵌**自愈重挂 UPDATE**（`vte_yufangcs.yufangcsflid` → VTEREAL 分类，仅当 VTEREAL 分类存在），QCTEST 行清理后重跑种子即自动归位（本次 0 行 no-op）。**不要为腾位删/改 QCTEST 行，也不要放宽唯一键。**
- **尚未种子（别猜条目）**：Padua / Wells-DVT / Wells-PE / PESI / IMPROVE 在 docx 只有阈值、没有条目清单 → 不落库；Khorana 标注「暂时不管」、HAS-BLED 仅参考显示。补种须等临床清单确认后按同模式进行，编码已在 catalog/r22 冻结。`vte_pgshiji` 的 152 特有列 `shixian_xs`/`chufagz_id` 本次留空，节点-规则挂接属后续工作。
- **证据**：`artifacts/vte-dev-plan-20261109/wave2/DICT_SEED_REAL_20261113.md`、`artifacts/vte-dict-seed-real-20261113/`（seed/rollback/readback SQL、生成器与两环境执行/回读原始输出）。

## W96/W104 触发规则配置与时限来源（2026-11-12，均归 medqc）

- **错误做法（W87）**：qc-server 配置源 SQL 写 `FROM df_yiliaogl.vte_chufagz`——qc-server 连的是 medqc 库（199 为 `medqc_preprod_20260830`），看不到 HIS schema，运行时必失败、配置表永远不生效；且违反 X03「qc-ai 不得直读 HIS 业务表」。**通用规则**：qc-server 侧任何运行时/配置 SQL 只能引用 `medqc.*`；HIS 表数据只能经 ETL 落地后在 medqc 落地表读。
- **正确归属**：配置归平台 `medqc.vte_chufagz`（3199 已建＋23 条种子：时机6/医嘱5/检验5/药品2/诊断5）；HIS 侧 `df_yiliaogl.vte_chufagz` 保留为可选维护副本（152 已建＋灌 23 条），将来经 ETL 同步，**当前不作运行时来源**。配置加载实现为 `qc-server/app/services/vte_trigger_config_source.py`（fail-safe：缺表/空表/读失败回退 W73 JSON 内置规则集，degraded 显式原因、失败不缓存、绝不降级为「无规则」）；测试断言同步 schema 并加「不得出现 df_yiliaogl」守卫。
- **W104 时限来源纠正（覆盖旧「等 vte_pgshiji 落地」口径）**：场景＝`TIMING_CONFIG_SQL` 引用不存在的 `medqc.vte_pgshiji`，导致配置加载降级。**错误做法**：直接等待 ETL 或补建时限表，未先核对既有配置是否已经承载时限。**正确做法**：从 `medqc.vte_chufagz` 的时机行派生，保持消费者的 `pgshijiid / chufagz_id / shixian_xs` 行契约；`guizeid` 与消费者匹配键 `W73_NODE_{candidate_id}` 同构，无需映射表，不新建 `medqc.vte_pgshiji`：

  ```sql
  SELECT guizeid AS pgshijiid, guizeid AS chufagz_id, shixian_xs
  FROM medqc.vte_chufagz
  WHERE zuofeibz = 0 AND guizulx = '时机'
  ORDER BY shunxuh, guizeid
  ```

- **时限语义与验收**：表缺失＝`TABLE_ABSENT`，表在但无时机行＝`NO_TIMING_ROW`，读取异常＝`LOAD_FAILED`；存在时机行且 `shixian_xs IS NULL`＝不限时，不与缺配置混同。24 小时只是种子值，不固化成代码常量。验收至少断言时限 SQL 不再引用 `vte_pgshiji`、六种节点的别名键正确、空时机行返回 `NO_TIMING_ROW`，并保持上述回退与 NULL 语义。
- **来源与证据边界**：qc-ai 提交 `c7e5ba67`，`artifacts/vte-dev-plan-20261109/wave2/W104_TIMING_SOURCE_ARBITRATION.md`（199 实库回读记录＋来源裁决）；消费者匹配键已回源 `TriggerConfigDeadlineResolver.resolve_deadline` 核对。此为已确认的实施口径，不代表读取改造已提交或已部署，完成状态仍须独立回执。
- **A 通道（HIS `df_yiliaogl`）DDL 属主边界（2026-11-12 实测，补上方 df_zhushuju 口径）**：199/152 的 `vte_pgrz` 等既有表属主是 `df_yiliaogl`；`df_zhushuju` 能连库、对该 schema 有 CREATE（可建新表），但 ALTER 既有表报 `must be owner of table vte_pgrz`，`SET ROLE df_yiliaogl` 报 permission denied（无 role membership）→ A 通道 ALTER/属主类 DDL 必须 `df_yiliaogl` 属主账号或 DBA 执行；df_zhushuju 通道只够建新表（如 vte_chufagz）与菜单/参数 DML。另：MCP 只读 schema 工具当前可用环境只有 152 与 184（四川测试），**没有 199**——199 的 A 侧结构证据只能走 199 自有只读通道（`q199.sh`），不得把 152/默认环境的结果标成 199；199 B 侧 `medqc` 结构走 3199 服务容器 env 推导链（见 **qc-ai-199-preprod**）。

- **前端侧入口分工（2026-11-25，df-web-vte `4b641199`，DFHIS-32963）**：评估时机维护页已移除「触发规则标识」输入框，本页只维护评估时机、提醒级别、提醒方式、评估时限与启停状态。**错误做法**：要改某评估时机的触发规则，去 df-web-vte 维护页找触发规则字段（已不存在）。**正确做法**：触发规则只在智能体平台【VTE 防治 → 规则管理】维护并绑定（规则管理页落表 2026-11-25 已按 `e9c01aa5` 源码核实：`qc_rule_sys.trigger_timing_codes` jsonb＋`medqc.vte_timing_dict`，见下文「评估时机绑定与 E5 运行期事件求值」节；仍勿与上面 `medqc.vte_chufagz` 时限来源口径混同）。历史 `triggerRuleId` 留在 `extra` 原样保留且不参与脏检查；事件卡展示规则编码 `ruleCode`（BFF 归一 `ruleCode`/`rule_code`，`EventCard` 的 `data-testid="event-rule-code"`）。证据等级＝HEAD 源码行＋用例标题（`MaintConfigEditor.vue`、`EventCard.vue`、`workbench.bff.mjs`、`config-forms.test.mjs`）；未执行测试，152 发布未核实。

## 评估时机绑定与 E5 运行期事件求值（qc-ai `e9c01aa5`，2026-11-25 评审）

**场景**：HIS 端维护评估时机（`df_yiliaogl.vte_pgshiji` → V6 视图 `df_waibujk.medqc_vte_timing_dict_view`），qc-ai【VTE 防治 → 规则管理】给规则多选绑定时机；打开住院患者 VTE 工作台时 HIS BFF 调 `POST /api/v1/vte-qc/events/evaluate`（E5），只跑绑定了 `trigger_timing_codes` 的活跃 SQL 规则。来源＝隔离 worktree `qc-ai-vte-timing-dfhis32963` 提交正文＋源码 Grep（`vte_event_evaluation_service.py`、`vte_rule_service.py`、两份迁移）；未读服务全文、未跑测试，迁移在 199/152 是否执行未核。

- **落点**：绑定存 `qc_rule_sys.trigger_timing_codes`（jsonb 数组，默认 `[]`，GIN 索引）；字典落 `medqc.vte_timing_dict`。迁移 `qc-server/migrations/add_vte_timing_dict_and_rule_timings.postgres.sql` 同时给 `vte_assessment_event.timing_id` 补列、把 `v_vte_rule_open` 升到 33 列（**只在末尾追加**，原 32 列顺序与定义不动）。规则管理新增 `/timings`、`/timings/sync` 与 `timing_code` 筛选（jsonb `@>` 包含，另有转字符串 LIKE 的分支）；「同步 HIS 时机」＝向 `etl_sync_request` 投递 `vte_timing_dict='*'` 并唤醒 worker。
- **错误做法**：把字典任务加进 `VTE_TASKS` / `REQUIRED_VTE_TABLES`——会改五表门禁契约（见下「VTE 表合同是两侧共同 opt-in」）。**正确做法**：留在可选字典任务集 `VTE_OPTIONAL_DICT_TASKS`、按需全量 merge（`scoped_requests.FULL_MERGE_DICT_TASKS`）；`medqc-etl/tests/test_vte_timing_dict_sync.py` 有守卫用例（同时断言它在 `VTE_HOSPITAL_ID_TASKS` 内），改任务清单先跑它。
- **种子**：`seed_vte_trigger_timing_rules.postgres.sql` 只给 15 条既有 SQL 规则初始化时机编码，且仅当当前为 `[]` 时写入——重跑不覆盖人工绑定；新增规则默认不参与 E5，要到规则管理页手动绑定。
- **边界**：与 W104「时限」是两套来源（时限仍从 `medqc.vte_chufagz` 时机行派生；E5 是否读它未核）。原 HIS 侧发布包 `05b` 已于 2026-11-27（`f9669fd`）移交 `qc-ai-compose-init` 统一迁移管理，不再在 `df-web-vte` 保留双源副本。

## W95/W97→W103 指标 SQL 派生、医院参数与口径边界（2026-11-12）

**场景**：修 21 项 VTE 指标（CORE-01~11＋EXT-01~10）的复算错误并核对 SQL 与服务口径。工具 `scripts/vte_acceptance/recompute_indicators.py`（**仓库根 scripts/**，不在 qc-server/scripts；本机 psycopg2 不可用时脚本自动落 remote 执行器经 1.10→1.54 双跳），`--all --start --end --hospital-id XJ-KUERLE-YGT --derive-db --out /tmp/wxx.json`。

- **运行态与业务结论分开**：`SQL_ERROR` 表示执行失败，不仅限于旧稿错列；`SOURCE_UNBUILT` 表示来源表未建。`NO_DATA` 须读原因：合格分母为空或医院参数缺失/无效都可触发，不能统一归因为空表、承诺 ETL 首灌即恢复。对账时 NO_DATA 记 `NOT_PROVABLE`、`match=null`，不能拿两边都没数据当匹配。`SQL_OK` 且分子为 0、missing 等于分母，仍不能解释为零事件。
- **派生修复**：错误做法是照抄字典 `sources` 的表/列名，或为凑指标新建派生结论列（`compliant_flag`/`abnormal_flag`）。正确做法是先回读实库 `information_schema.columns`，在已有原始证据上派生，同步 SQL 与字典实际来源，遵守 W82 零 DDL 约束；未经裁决替换的临床证据维度保留 `plannedSources` 待审，不能静默删掉。
- **医院阈值（纠正旧常量 CTE 做法）**：EXT-04/05/06 需要疗程、复评窗口、机械预防时长参数时，错误做法是内置 7 天/24 小时/1080 分钟，再称“医院签署时改常量”。正确做法是从 `medqc.system_runtime_config` 读取 `vte.EXT-04.minCourseDays.{hospital_id}`、`vte.EXT-05.reassessmentHours.{hospital_id}`、`vte.EXT-06.targetMinutes.{hospital_id}`，只接受有效正数；缺失、非数字或非正值使查询无聚合行，归 `NO_DATA` / `hospital_configuration_missing_or_invalid`，不补默认值、不记 0。`indicator_parameters` CTE 只承载读取后的参数；键契约见 `artifacts/vte-metrics-spec/HOSPITAL_PARAMETERS_W103.md`，参数值须由医院确定，技术契约不构成审批。
- **证据语义铁律**（与试跑四态同族）：`REJECTED`＝复核驳回＝证据无效，不入合计；`PENDING`＝待核查，不判阴性/未完成；`risk_level_after IS NULL`＝尚未形成结论，不判异常；`wear_duration_minutes IS NULL`＝缺失，不判不达标；missing 如实单列，不用 0 掩盖。分母和未成熟计数须逐指标核对；旧“EXT-07 属同期全部出院宽分母、immature 只计扩展表覆盖人次”已不适用：W103 的 EXT-07 SQL 从出院队列判成熟后入分母，成熟但无来源行记 missing，未成熟人次单列。该实现仍是待临床裁决的候选口径。
- **cutoff 差异不能靠单方改口径消除**：场景是 SQL 与服务对账时多个显式观察截止时间不一致。错误做法是为对齐 SQL，直接把服务改成“取最晚 cutoff”并用测试通过作依据；W103 已撤回该改动。正确做法是记录服务 `maturity_cutoff` 当前取首条非空、EXT-07 SQL 当前取 `MAX(observation_cutoff_at)` 的差异及受影响分母，待临床裁决后统一实现与测试；不能把任一现行行为宣布为已批准口径。
- **验证姿势**：真实扩展表无数据时，用本地一次性 postgres:16 最小表与合成行覆盖分支，SQL 逐例对账，用后即删；实际复算仍须逐项保留状态、原因与计数。`verify_dict.py` PASS、SQL 无执行错误及 exit 0 只证明相应技术检查通过，不证明临床冻结或完整验收；发布门禁见 **qc-ai-vte-review-station**「可发布性门禁」。残余口径缺口以 `INDICATOR_FREEZE_W103.md` §7 逐项核对，不用测试结果替代裁决。

**来源与证据等级**：qc-ai 提交 `90d44a00`、`artifacts/vte-metrics-spec/INDICATOR_FREEZE_W103.md` §3/5/7、医院参数契约；已用 Read 核对 EXT-04/05/06/07 SQL 与 `qc-server/app/services/vte_indicator_service.py` 的 `maturity_cutoff`。本次沉淀依据提交、报告及源码回读，不新增实跑、部署或临床审批声明。

## 鉴权（09 号定稿：无共享密钥）

- HIS→qc-ai 不用共享密钥：Nacos `qc.ai.integration-key` 已全删，**不恢复、以后也不要加**；VTE 端点**绝不挂** `authorize_platform_node_request`（默认分支硬要 `X-QC-Client-Key`）。
- 出站头仅 `X-Operator-Id` / `X-Operator-Role-Code`（`auth.py` 强制 `.upper()`，HIS 库里角色码小写是坑）/ 可选 `X-Hospital-Id`（只做与部署医院一致性校验，不接受调用方指定）/ `X-Trace-Id`。qc-ai 侧认 `require_vte_call_context()`＝部署医院＋`enable_vte` license＋角色。**例外（2026-11-15 用户裁决）**：E4 一键智能评估的 suggest/score 不挂该门，见「E4 一键智能评估」节；其余 VTE 端点仍按本条口径。
- 地址：浏览器→HIS BFF 云计前缀 `/lc-vte/`；Java→qc-ai 出站取基础配置「AI质控地址」origin。两条通道别混。
- **出站地址是「现查」，没有静态地址项（2026-11-13 wave2 整改，feature `4dedaca` / RC `99c8c64`）**：Java 侧**不再有** `@Value("${qc.vte.base-url:}")` 这类 Nacos 静态项；每次调用现查 HIS 基础服务地址配置 `gy_dizhipz`（`diZhiMc='AI质控地址'`、`diZhiLx=2`、未作废）取**恰 1 条**，只取 **origin**（scheme+host+port：路径一律丢弃、拒 user-info/query/fragment、默认端口省略、scheme/host 归一、IPv6 保方括号），再拼固定前缀 `/api/v1`。**无缓存**（每次调用都查，单测断言两次调用两次查询）。
  - 三类显式拒绝，**绝不静默取第一条**：0 条=`HIS_VTE_ADDRESS_UNCONFIGURED`、>1 条=`HIS_VTE_ADDRESS_AMBIGUOUS`、值解析不出=`HIS_VTE_ADDRESS_INVALID`；**查询本身失败**（null 响应/失败响应/Feign 抛错）是 `HIS_VTE_ADDRESS_QUERY_FAILED`，**不得冒充「未配置」**，探测路径只吞上面三类地址态。
  - path 语义**不含** `/api/v1` 前缀（VteForwardService 传的是 `/vte-rules…`、`/vte-qc…`）；path 已带 `/api/v1/` → 显式 `IllegalArgumentException` 防重复拼接，不靠约定。
  - **旧 Nacos 键 `qc.vte.base-url` 变成死配置**：改它不生效，运维会误判「配了没生效」而白排查。上线后须从 winbff-binglizk 的 Nacos 删该键（属配置管理员/总控动作，技术侧不碰 Nacos）。**「VTE规则地址」独立登记项暂不新增**——08 §3.1 是条件句「若 VTE 需独立部署」，当前 VTE 与质控共用同一 qc-ai 实例；将来真独立部署时新增的是 `gy_dizhipz` 行，不是 Nacos 静态项。
  - 边界：本轮只改 `vte` 包，`aiqc` 包零改动；未做 152/199 实机验证，发版后预期行为＝未配置时报 `[HIS_VTE_ADDRESS_UNCONFIGURED]`（A1 读路径映射为 `[HIS_VTE_UPSTREAM_UNAVAILABLE]`），配置后命中 `<origin>/api/v1/vte-rules|vte-qc/...`。

## 落库与执行栈

- 规则正文 SQL **不在 `rule_definition`**，在 `qc_rule_exec_config.config_json.check_sql`（`SqlExecConfigPayload`：check_sql/params/time_limit_hours/result_mapping/severity_policy）；LLM 轨在 `qc_rule_sys.llm_prompt_explanation`。
- 引擎只认 `exec_type='sql'`（`rule_execution_router` 非 sql 直接抛 ValueError）；VTE 事件/实时提醒规则走 HIS `vte_guizebd`＋A10 规则快照解释，**不进执行引擎**。
- VTE 导入形态（脚本 `qc-server/scripts/vte_scoring_rules_import.py`）：`qc_rule_sys`（tag/biz_domain='VTE'，is_enabled 全关）＋ exec_config（初始 exec_type='json'，engine='vte_condition_json_v1'；编译后 exec_type='sql'，engine='vte_sql_v1'）＋ `vte_rule_change_audit`（值域全小写；auth_channel 只收 platform/his_bff）。
- 导入脚本命名避开仓库 `.gitignore` 的 `import_*.py` 规则，否则永远不进 git（首版被吞，改名后才提交）。
- **`qc-server/scripts/check_*.py` 同样被 `qc-server/.gitignore:199` 的 `check_*.py` 命中**：新建巡检脚本后 `git add` 直接报 `paths are ignored`（是报错不是静默跳过）。正解是在既有三条 `!scripts/check_<具体名>.py` 例外（write_route_auth/read_route_auth/secret_hygiene）旁补一行 `!scripts/<新名>.py`（2026-11-10 W15-3 已补 `!scripts/check_vte_crossrepo_contract.py`）；`git add -f` 虽能入库，但文件仍处忽略态，后续 `git add <目录>` 照旧跳过。巡检器用法、四类漂移判读与「静态形状≠联调」边界见 **qc-ai-vte-review-station**「跨仓契约巡检」节。
- **全量执行前对数**：导入默认 `is_enabled=false`，而 `_fetch_rules` 只取启用规则——漏启用时 E1 全量拿 0 条直接返回 CLEAR（假通过）。开跑前 `select count(*) ... where biz_domain='VTE' and is_enabled=true` 应等于期望条数。
- **RLS 坑**：data-modifying CTE 串联两表时 `WITH CHECK` 看不到同命令刚插的行——必须拆同事务多条语句。
- 编译器 `qc-server/scripts/vte_sql_compiler.py`：算子 all/any/cmp/dx/exists/guard/value；数值 `safe_num()` 防脏文本；文本枚举展开 LIKE 候选。
- exec_mode 口径：**导入期** A 诊断/数值判断（54）＋B 补充结构化字段（87）＝141 条 sql；C＋D＝27 条 llm。**2026-11-06 r20–r22 严格审计定稿：170 规则 = 118 SQL + 52 LLM**（22 条 SQL 结构性不可判按版本化流程转 LLM；SPS-08 数值比较从 LLM 改回 SQL；实库复核 rules=170 llm_supported=52 active_sql=118）。`is_llm_supported` 是/否须与 exec_mode 对齐（导入脚本 LLM_MODES 用整串比较永不命中曾致全「否」）；A1 列表与前端筛选带 exec_mode=sql|llm。
- **SQL↔LLM 转轨判据（r22 审计实据）**：只有「中文自由文本（药名/手术名/诊断名/检查结论）、基因检测中英同义、检验证据源取错」这类结构性不可判才转 LLM；**数值比较类必须留 SQL 轨**——SPS-08 肌钙蛋白留在 LLM 曾把真值 0.010/ULN≤0.11 判成「升高」（LLM 数值幻觉假命中），回 SQL 轨正则取 reference_range 末尾 ULN，检验行存在但 ULN 不可解析时 `usable` CTE 返回 UNKNOWN 而非假 CLEAR；判定形态错（如 CAP-31「数值型比布尔枚举」）是修 SQL，不算转轨。

## 试跑四态铁律（HIT/CLEAR/UNKNOWN/NA）

- 行级 verdict：命中行（severity≠UNKNOWN/NA）→ HIT；0 行→ CLEAR；关键数据源缺失→ UNKNOWN（不计分、不计问题，evidence 记缺失项）。**绝不把查不到当通过。**
- **NA＝第四态「不适用」（r19 起）**：产科等规则按患者性别动态判 `severity='NA'`（UNION ALL 追加不适用分支）；引擎 `_split_unknown` 三路 `(real, unknown, na)`，NA 不进 hits、不改 verdict，独立 `stats.not_applicable_count`；`vte_qc_call_log.na_hits` 留明细；CLEAR 含 NA 时任务 reason 写明「其中 N 条不适用」，单条日志 reason 必须写「不适用：…不要读成已评估通过」。
- 按「有无返回行」判 verdict 是 r9 已修缺陷：UNKNOWN 行要拆到 `unknown_hits`（verdict=UNKNOWN），否则真实患者会把数据不足误报成 HIT。
- 试跑 E3：patient_id 必填、visit_id 可选（评估项类 CTE 按 visit_id 过滤，缺省即 UNKNOWN）。

## 规则规格七坑（导入/patch 前核对，r19 实证，⑥⑦ 2026-11-06 补）

- **miss 判反**：`miss = NOT EXISTS(item AND selected=1)` 等于把 hit 取反，CLEAR 永不可能（BLM-10/BLS-14/BLS-19/CAP-22/CAP-26/CON-12/OBS-01 曾全中）；正解 `NOT EXISTS(item)`（行存在即已采集该评估项，未选=阴性 CLEAR），v2→v3 已修。**K28 限定修正（2026-11-09 只读实测，真实语义未终审）**：199 源表 `vte_huanzhepgxm` 是「未选中也保存」全量落行口径（119 行造数 xuanzebz 0:1=114:5、NULL 0，100% QCTEST）；若真实 HIS 同口径，上面「正解」的 miss 分支永不触发——118 条 active SQL 中 75 条引用 `vte_assessment_item`、73 条 miss=NOT EXISTS 语义（样例 BLM-10/BLS-14/BLS-19）。这 73 条已冻结待 L13 真实开录复测，确认后逐条版本化改「行存在且 selected=0」；**在此之前别按旧「正解」新写/改评估项类规则**（证据 `artifacts/vte-dev-plan-20261109/wave1/K28_R1_READONLY_REPORT.md`）。
- **OBS 类必须带性别/妊娠门**：`AND ((SELECT gender FROM p) IS DISTINCT FROM '男')`；不要用 `<> '男'`——性别 NULL 的患者会被整个排除成阴性（76 岁男性曾误命中 OBS-03/14/23/25，25 条已补门）。
- **分值四态文案≠漏配**：禁忌类 29 条 `score_raw=''`＝显式 `deduct_score=0.00`（不计分、不生成治疗禁用结论），不是漏配；PES-01 分值是动态 `age_years` 返回值；`_score_text` 四态：禁忌标志/动态分值/未配置分值/固定分值。
- **造数/提取 item_code 的正则不能限定字符集**：`'([a-z0-9_]+)'` 会漏含中文代码（devices__石膏、neuraxial_events__腰穿/硬膜外椎管麻醉、clinical_events__创伤/其他严重肺病）；用 `'([^'']+)'` 全覆盖（114→119 项，CAP-22/BLS-14 才转 CLEAR）。
- **规则 SQL patch 姿势**：容器内脚本写库，新 SQL 先以真实参数 `EXPLAIN` 校验；`version_no+1`＋旧版 `is_active=false`＋`vte_rule_change_audit` 留痕（operator 如 `qc-ops-sqlfix`/`qc-ops-na`）。
- **⑥ 直连查 VTE 规则必先 `SET qc.biz_domain`**：`qc_rule_sys`/`qc_rule_exec_config` 是 `FORCE ROW LEVEL SECURITY`（`relforcerowsecurity=t`，policy `biz_domain = COALESCE(current_setting('qc.biz_domain'),'QC')`）——**表属主也受约束**，qc_migrator 直连不 SET 时 VTE 规则查 0 行，看着像「168 条规则被删光」；所有 VTE 规则脚本开头先 SET，再怀疑删库。
- **⑦ 数值比对禁用模糊 item_name**：`l.item_name LIKE '%血小板%'` 命中 8 种含「血小板」字样的项目（患者没有血小板计数、只有「AA血小板最大聚集率=29.1」时被 `ORDER BY report_time DESC LIMIT 1` 取到后判 `29.1 < 50` HIT，BLM-11/BLS-17 各假扣 3 分）；正解 `l.item_code='0101028' OR l.item_name IN ('*血小板','血小板计数')`（199 预发血小板计数码 0101028，1610 行/1195 患者）。模糊 LIKE 只取候选，判定必须落到 item_code／逐项核 item_name 语义。

## 引擎域隔离

- VTE 执行走独立 `vte_qc_execution_service`（`domain_scope('VTE')`，缓存带域），**不改** `llm_qc_service.py` 既有 19 处 QC 查询；其缓存键 `(doc_type)+'_nodeleted_exec_v2'` 不含域，VTE 不能共享实例缓存。
- `qc_rule_exec_config` **无物理 biz_domain 列**（不大写该列进 ORM），VTE 查询 join 父规则兜域；质控 `/qc-rule-exec-configs/*` 跑默认 QC 域＋质控权限，VTE 不复用。

## LLM 轨运行事实（hispre@2024 晚实查）

- 独立脚本/测试脚本发 LLM 前必须 `AIServiceConfigService.load_and_apply(db)` 再读 llm_settings；否则落到容器 env 死值（旧 `LLM_BASE_URL` 已从容器 env、operator.env、compose.json 删除）→ 30s connect 超时。**LLM 端点权威＝管理台 DB AI 配置**（当前 `http://192.168.1.161:8080/v1` qwen3.8-flash-next-iq3_s）。
- `_materials()` 材料源现为 **8 类**（就诊/入出/过敏史、评估项、检验结果、检查报告结论、首页诊断/手术、住院手术明细、预防措施、住院医嘱/用药 `inpatient_order_patient` 相关药优先、LIMIT 30/单块 3600 字）。只给评估项＋诊断＋手术的旧 3 类时，转 LLM 的药名/检验/过敏类规则拿不到任何证据→全 UNKNOWN（已属 LLM 轨的 SPS-07/08 曾恒 UNKNOWN 即此因，不是模型能力问题）。
- **截断语义（r22 定稿）**：`MATERIAL_MAX_CHARS=16000` 全局总预算、单块默认 `BLOCK_MAX_CHARS=4000`（评估项 3000/检查报告 3200/用药块 3600）；**单块截断只在本块内留痕（附「本类材料超长已截断」提示＋`digest.block_caps_applied` 计数），不置全局 `digest.truncated`**——单块截断若误置全局标记，模型会读成「全部材料不可信」而拒下结论；`digest.truncated` 仅在全局总预算耗尽（块被丢弃或裁剩）时才置位，专项修复见 commit `11f8b3e3`。材料全量进 `input_materials`/`materials_digest` 留痕，冒烟核对调用日志 `with_meds=true` 条数与 `med_orders` 计数。
- 提示词三铁则：中文语义归一但 evidence 必须引用材料原文；字段为空≠否定；材料不足 clear=false。接口返回 `(prompt, materials, digest)` 供调用日志存证；`vte_qc_call_log` 规则编码列名是 `qc_point_code`。
- `LLMService` 超时抛的是 `CancelledError`（BaseException），兜底分支不能只 `except Exception`，UNKNOWN 原因要透出到 error。
- **温度定稿（江哥 2026-11-06）**：`DefaultLlmRunner` 传的 `temperature=0.0` 从未生效——`llm_service.py` 写的是 `request.temperature or DEFAULT_TEMPERATURE`，`0.0` falsy → `0.0 or 0.7` 恒 `temperature=0.7/top_p=0.7`（top_p 请求值被整体忽略）。定稿**不改 0**：9 条规则漂移属已知接受项，缓解只走提示词强化或同 digest 一致性校验，`DefaultLlmRunner`/`simple_chat` 一行不动。`x or DEFAULT` 这种 falsy 写法是全局隐患，核其他请求参数时留心。
- **K27 漂移基线（2026-11-10 W35-1）**：无模型 endpoint 时只能证明「确定性材料组装/摘要稳定」，不能测真实模型漂移；基线件 `qc-server/tests/vte_k27_drift_baseline_test.py`、`wave1/K27_DRIFT_BASELINE.md`、`artifacts/vte-k27-prompt-packs-20261110/`（6 个 QCTEST 材料包 Q1-Q6 + `registry.json` 按文件字节 sha256）。材料包形状 `materials {contractVersion, menZhenZyBz, timeZone, clockTrusted, observedAt, states[], records[]}`，`_semantic_material_text` 会跳过 `document_text` 行。**测试入参坑**：`eventTimeRequirement` 非空时材料清单必须含 `document_text`（校验器要求），否则用例直接失败；造 premise 时补上。真实漂移监测需模型 endpoint + 采样策略，属门禁后续。

## 规则 SQL 表映射（r17 §4 ＋ r9 修正）

- diagnoses→`df_jj_zhuyuan.zy_zhenduanzl`（icd10/zhenduanlb/quezhenbz/zhenduanrq/fabingrq/zuofeibz 已核实）；operations→`mr_disease`/`mr_operation`＋`inpatient_surgery_info`（`mr_operation.operation_level` 是 integer 要 `::text`）；medications→`yz_yizhuzx`；患者主索引→`zy_bingrenxx_gdxx`。
- **别用 `inpatient_case_diagnosis`/`inpatient_case_operation`**——旧 QC 遗留表、不在 medqc-etl TASKS、全库恒 0 行，被误读成"数据不足"曾致 124/141 条假 UNKNOWN。
- 排障口径：规则 SQL 大面积 UNKNOWN 时依次核 ①所用落地表在 medqc-etl TASKS 且容器 site-packages 已更新、②`SELECT count(*)` 实际行数、③是否为遗留假表。manual.* 等评估界面字段来自 HIS `vte_huanzhepgxm`（表单未上线前恒 UNKNOWN，属等数据不是缺陷）。直查该表注意：真实表 23 列**没有 `huanzhepgjlid` 列**，回溯就诊走三跳 `pgxm.huanzhepgmbid → pgmb.huanzhepgjlid → pgjl`（`medqc-etl/vte_k28_probe.py` 的 K28_KEY_COLUMNS 曾按直连列假设写、对真实 schema 报 column does not exist，修复归 ETL 侧；2026-11-09 K28 实证）。
- **判「数据缺口」前先核项目名口径（2026-11-06 定稿）**：本院 BNP 项目名是「N端-B型钠尿肽前体」（290 行）/「B型钠尿肽前体测定」（14 行），不是 `脑钠肽/BNP`——搜不到≠不存在；BLM-03 eGFR 定稿：全院检验只有 `*肌酐`、无 eGFR 项目，规则 SQL 写法本身正确，**不换算肌酐、不改判定依据**，恒 UNKNOWN 属真实数据缺口，等 LIS 回传 eGFR 后自动恢复，代码未改。
- **三方言双向编译器（qc-web-vue3 `src/utils/vteSqlTranspile.ts`，映射改后必须再生成）**：HIS 业务表 SQL（拼音表，产品唯一编辑入口——2026-11-09 江哥纠正「产品只认 HIS 拼音业务表，不认英文视图」）↔ `df_waibujk.medqc_*_view` 视图 SQL（编译中间层）↔ `medqc.*` 引擎 SQL；编译＝按表查映射换名，不重新生成逻辑。映射是实库生成物：199 库 `pg_get_viewdef`＋ETL `TaskSpec.aliases` → `artifacts/vte-field-mapping-20261109/field_map.py --build` → `artifacts/vte-sql-maintenance-20261109/sync_web_mapping.py` → `src/utils/vteSqlMapping.json`；视图或 aliases 一改必须重跑这两步，否则前端映射静默过期。全量 118 条生效规则双向逐字节往返由 `src/utils/__tests__/vteSqlTranspile.test.ts` 覆盖（另有 `vteHisSqlRoundtrip.test.ts`），验证走全量往返，不手工抽查。
- **反译成 HIS SQL 必须展开真实 JOIN 才能实库直接跑（2026-11-22 `690a2569` 三要点）**：①多表视图（`vte_assessment_item`/`vte_prevention`/`mr_disease`）的关联列不在主表（`bingrenjzid` 在 `vte_huanzhepgjl`、`flmc` 在 `vte_yufangcsfl`、`chuyuanrq` 在 `zy_bingrenxx`），to_his 按视图定义展开真实 JOIN 链（JOIN 条件带 `tenantid`，`mr_disease` 允许主从顺序互换）并加表别名限定，输出可直接粘贴 DataGrip 在 HIS 库原样跑通；正向编译自动折叠回 `medqc.*` 单表。列映射按 FROM/JOIN 段逐一确定，绝不全局替换（`visit_id` 在 VTE 多表同名）。②视图硬编码 `NULL::text` 列（如 `allergy_history`）投影输出 `NULL::text AS <列名>`，不输出主表不存在的裸列名。③`zy_bingrenxx.nianling` 存「89岁」须按视图同款 CASE 解析整岁、gender 用 `xingbiemc`（`xingbiedm` 存 '1'/'2'）、补 `AND quxiaorybz = 0`，HIS 库试跑结果才与引擎一致。
- **手术 ETL 视图状态过滤口径（2026-11-26 `3bd4325b` #13）**：场景——排查 VTE 术前/术后节点触发或 `medqc.inpatient_surgery_info` 与 HIS `df_shenqingdan.sm_shoushuxx` 手术记录不一致。错误做法：沿用旧版 `jk_waibujk_medqc_etl_views.sql`（及旧离线包快照如 `artifacts/xj-jiayin-release-20261120/...`）中的 `x.zhuangtaibz = ANY (ARRAY[6, 7, 10])`。正确做法：`df_waibujk.medqc_inpatient_surgery_info_view`（`jk_waibujk_medqc_etl_views.sql:512`）与 `seed_vte_trigger_timing_rules.postgres.sql:174,210` 统一为 `zhuangtaibz IN (1, 6, 7)`（`ARRAY[1, 6, 7]`）；已部署旧院区库如曾用旧脚本建视图，升级 VTE 时须重建该视图再补跑 ETL。

## VTE 入口不可见三连排查（2026-11-05 逐轮修通）

1. `update medqc.hospital_license set enable_vte=1`（199 唯一医院 XJ-KUERLE-YGT）——前端菜单按 entitlement_key=`vte` 过滤；
2. qc-server `permission_service.py` 的 `FRONTEND_MENU_PERMISSIONS` 白名单登记 `vte-rules`/`vte-rule-management`，否则保存角色权限报「未知权限编码」；
3. 平台壳 `PlatformLayout.vue`→`shellBusinessMenu.ts` 的 `buildBusinessMenu()` 是**硬编码分组**，要加 `vte-rules` 分组＋ `menuPermissionMap['VTE 防治']`＋ `ROLE_CONFIGURED_MENU_KEYS`（管理员也需显式授予，非自动放行）。

只改其一不动其三，侧栏「VTE 防治」就是不出现；验收窗须重登/刷新。

## QCTEST 造数与回归（2026-11-05）

- 种子 `qc-ai/artifacts/vte-full-run-test/gen_seed_vte.py`：1 条评估记录＋1 张 Caprini 量表＋全部规则 `item_code` 的并集，挂在真实就诊上、全 `QCTEST-` 前缀，经真实 ETL merge 生效；勾选 `manual__hit` 可造 LLM 轨 HIT，验完即清理。
- **`item_name` 必须中性**：拿规则名当项目名会带「阳性/阴性」字样，被 `item_name LIKE '%阳性%'` 类规则（如 CAP-29/30）判成假阳性命中——造数前先看目标规则用什么字段/模糊匹配再取词。
- **造数/改源后必须重跑 ETL merge 再验证**：medqc-etl **只 merge 不 replace**，改了源端 `xuanzebz` 勾标却不重跑 `vte_assessment_item`＝落地表不更新，规则曾因此 0 行假阴性（VTE-XC-02 重跑 ETL 后才命中）；验证命中/清零前先核落地表 `count(*)` 已覆盖本次造数/改动。
- **单患者造数会盖住验证缺口（2026-11-06 江哥质疑返工实证）**：仅 1 例造数患者试跑时 UNKNOWN 只有 8/143≈5.6%、效果像很好；真实患者分层抽样 100 例 + 12 例端到端后 UNKNOWN 高达 45.9%、27 条 LLM 规则 324/324 全 UNKNOWN（根因＝`_materials` 当时只给 3 类材料）。**交付/汇报结论前必跑 `artifacts/vte-full-run-test/batch_patient_test.py` 分层抽样复测**，UNKNOWN 按「结构性必须模型判／SQL 口径写错／真实数据缺口」三类归因，不拿造数数字外推；「结论好看」可能只是被造数患者掩盖，如实报归因。

## 产品/演示前必核：已开发未开发与发布陷阱（2026-11-06 实查，唯一口径 rules/20 号）

**三层状态框架（对外沟通口径）**：设计/DDL 写了 ≠ 代码部署了 ≠ 业务有数据了。qc-ai 已到第二层（r22 上线、170 条实跑 ERROR 0）；HIS 应用功能连第一层都不全；第三层（医生真录 VTE 数据）全项目都没有——UNKNOWN 45.9% 的根因就是真实患者 `vte_assessment_item` 0 行。逐任务清单见 `/Users/jianzhu/workspace/yunxiao/DFHIS-32963/rules/20-产品版功能分工与开发任务清单_已开发未开发及表结构.md`（该目录非 git 仓库，交付后不 commit）。

- **A5 发布契约（2026-11-07 r23 定稿，双拦截取消）**：r22 状态发布 100% 被拦——payload 必填致平台页裸 POST 422、service 强校验 `req.approver`（`VTE_RULE_SCHEMA_INVALID`）、强校验 `his_wai_bu_zjd_bm` 非空（实库 170 条全空，`VTE_PUBLISH_MAPPING_REQUIRED`）。r23 定稿（镜像 `vte-a5-publish-r23-20261107`，源码 `af1a897c`）：① payload 可省略（`VteRulePublishRequest` 空体可构造，裸 POST 进业务层；旧 BFF 带 body 形态不变）；② 审批人**一律取登录态 `actor.operator_id`**，请求传的 `approver` 忽略并写审计（响应 `approver_source='login_context'`，防客户端伪造）；③ 映射缺失**不再卡发布**，降级非阻塞 `publish_warnings` 随响应返回；硬校验挪到结果回写（T-Q04）边界实现。响应带 `approver/approver_source/publish_warnings` 三字段。10 号契约文档「HIS BFF 代理必传 approver/必填映射」旧口径已由 20 号修订索引作废，别按旧契约要求必传。废弃字段用普通 Field＋description 说明，别用 `Field(deprecated=True)`——服务端每次读 `req.approver` 都刷 DeprecationWarning。
- **A5 发布冒烟/单测姿势（r23 定稿，artifacts/vte-a5-publish-r23/）**：真实入口冒烟在 qc199-pg-qc-server 容器内 httpx.ASGITransport＋依赖覆盖（`get_database_session`→`AsyncSessionLocal`、`require_vte_platform_actor`→测试 VteActor）绕 JWT，三断言：裸 POST=404 `VTE_RULE_NOT_FOUND`（又变 422 即契约回归）、带 body 旧形态 404 不被改坏、真实规则发布 200 且登录态审批人＋警告可见。**同一进程内全部请求与 DB 访问必须同一 asyncio 事件循环**——同步 TestClient 与另起 `asyncio.run` 混用会让 asyncpg 报 `attached to a different loop`；首跑偶发 `MissingGreenlet` 重跑稳定（生产 HTTP 路径不受影响）。单测替身模拟 active exec_config 必须用 `SimpleNamespace` 带齐 `_exec_item()` 展开的全部字段，裸 `object()` 属性访问即炸。
- **`enable_vte` ORM/响应接入已收口（2026-11-09 工位1 A09，改动在工作树、未提交）**：`hospital_license` 模型带 `enable_vte`（deferred 列），auth/hospital_license 响应 schema 与 auth/license_service 路径已显式回传该字段；`vte_context.py` 的 `_LICENSE_SQL` 裸 SQL 已撤、VTE 端点走统一 license 读取（缺列/异常 fail-closed、医院隔离不变）。仍属外部门禁：真实库/199 回读、迁移执行、部署、授权签发前端入口——不标完成。
- **RLS 分界**：FORCE RLS 只罩 `qc_rule_sys`/`qc_rule_exec_config` 两张共享表；VTE 自有 8 张表不挂 RLS，靠服务层强制 `hospital_id`；`create_vte_etl_landing_tables` 自检注释「期望 7 行」已与实况不符，别拿它当校验。
- ~~新鲜度回执是弱校验~~（2026-11-08 前旧口径，已被 X06 运行契约取代）：旧实现只查任务 done＋采信 HIS 自报 state。现按 fail-closed 契约校验，见下方「X06/X14 运行契约」节；qc-ai 仍不主动发起补采，HIS BFF 先补采再注入三元组的要求不变。
- **VTE 端点鉴权只有部署兜底**：09 号无共享密钥、不挂平台鉴权；「限 HIS 内网来源」是网关/nginx 部署前置、代码里没有——换环境部署先补网关策略。
- **VTE focused 单测已成套（2026-11-09 工位1 三波交付；写/跑前先读「契约测试防伪绿五铁律」与「测试环境」节）**：`qc-server/tests/` 下 vte_* 2026-11-09 基线 10 个文件（rule_publish、exec_config_schema、wave1 auth/execution 契约、qc_task contract、wave2 integration gate、wave3 E2 scope、X14 静态契约、A09 license、K26 cleanup；2026-11-10 新增见下节「VTE 测试文件清单已扩」，跑前按全集枚举）；其中真实 PG 并发/集成类（wave2 integration gate）自 2026-11-10 起可本地闭环——`VTE_INTEGRATION_PG_DSN` 指向一次性本地 PG 即真跑（X14 门测试 8 passed/8 skipped），无 DSN 时仍 SKIPPED-PG/INTEGRATION-PENDING 不算绿，统计必须全集枚举（多工位会并行新增 vte_*_test.py，沿用旧文件清单会漏算被总控打回）；全链路回归仍靠一次性冒烟脚本（batch_patient_test / e1_full_test）。
- **HIS 侧从零开发实证（别再评估为「改造已有模块」）**：`df-web-vte` 是 Vue 2.7 空壳（仅 Workbench/Placeholder/ComponentCheck 3 视图＋3 路由，README 自述临床业务未开发）；BFF `df-bff-binglizk` 搜 vte/VteCallContext 全 0 命中，现有 `AiQcController.receiveResult` 只服务病历质控；结果回写 `vte_qc_result_sink` qc-ai/HIS 两侧都未实现。
- **DDL 交付 ≠ 落地**：16 张业务表＋5 视图 199 实查存在，但 `vte_guizebd`/`vte_guizemz` 的 DDL 已随 07 号交付而 199 全库不存在；01–06 六份环境登记脚本只有定义、无执行记录。
- **82020003 菜单口径冲突未决**：07 号登记「规则管理」＋ `/rules`，12 号定稿「82020003＝7 页签工作台」——执行任何菜单/权限脚本前先核现状。**2026-11-25/27 更新**：按发布包 `02a`/`02c` 与 152 现网，`82020003` 已定给系统 82「VTE配置维护」(`/config`，`gongnenglb=1`)，医生站/护士站患者菜单走临床系统下的独立功能 ID（152 为 `10170031` / `12710031`，已拆入 `02c` 手工挂接）；原 `docs/sql/06` 把 `82020003` 挂给医生站患者菜单会撞主键，不要再照它执行。`02a` 默认装配 `8202`/`82020001`/`82020002`/`82020003`，若现场策略只开放配置维护可在验收后按 `02a` 注释将 `82020001`/`82020002` 菜单 `zuofeibz` 置 `1`；证据等级＝仓库脚本自述，本评审未连库核对。
- **旧文档结论不可直接引用**：16 号 §5.2「/api/v1/vte-rules 404」、迁移脚本头「尚未在任何环境执行」、11-05 evidence「规则 0 条/源端视图 0 行」都是交付当时快照；引用前按当前库复核（2026-11-06 实查：170 条启用、`vte_qc_call_log` 8996 行、audit 312 行、源端 V1=1/V2=119/V3=2 均为 QCTEST 造数）。

## 数据与库现状（2026-11-05 落地后）

- 152 `df_his`@192.168.1.154:5432：`df_zhushuju.vte_*` 16 张（授权 df_waibujk）＋ `df_waibujk.medqc_vte_*_view` 5 张（执行器 `code/df-web-vte/docs/sql/apply_152_vte_ddl_dualuser.py`）。
- 2026-11-11 实执后 152 与 199（192.168.199.102:5432/df_his）对象态一致：A04 两表 `df_yiliaogl.vte_guizebd`/`vte_guizemz`（relkind=r、只追加触发器 tgtype 27/34、rows=0）＋ A07 菜单 82020003 `/config` 与 vte-configuration 权限均已落库并 verify 90/90；写通道见 **qc-ai-199-preprod**「登录三通道」（199 用 `q199w.sh` 写账号 df_zhushuju，`q199.sh` 是只读 df_waibujk 版），152 走本机 psycopg2 直连。
- medqc：5 张 VTE 落地表＋`vte_rule_change_audit`/`vte_qc_task` 已迁移；`vte_qc_task` 幂等键 `UNIQUE(hospital_id, request_id)`、30 分钟结果缓存；2026-11-09 起叠加 request_hash/lease 字段与冲突语义，见下方「X06/X14 运行契约」节（那两个独立迁移尚未在任何环境执行）。
- V1–V5 全 0 行＝HIS VTE 业务模块未上线，不是缺陷；E1/E3 剩余 UNKNOWN 归因：53 条等 `vte_assessment_item`、8 条患者实际缺检验/检查；152 体征数据为零（`df_cdr.hl_shengmingtzxx` / `df_bingli.hl_tiwendan` 均 0 行），V6 vital_sign 视图（可补备 `hl_shengmingtzxx`，无 sao2 列）待业务确认后才做。
- **落地表 `hospital_id` 三套身份（2026-11-05 r18 前硬阻断）**：HIS 源端 `tenantid='0'` ｜ medqc 应用/授权身份 `XJ-KUERLE-YGT` ｜ ETL env `ETL_HOSPITAL_ID=DF_RMYY`（只喂 doc_type 字典）。落地表直搬 tenantid 会落 `0`，规则按 `XJ-KUERLE-YGT` 查恒 0 行（HIS 真上线也查不到）。修复＝medqc-etl `ETL_VTE_HOSPITAL_ID`＋`VTE_HOSPITAL_ID_TASKS` 常量覆盖（现运行镜像已带，实测落地 XJ-KUERLE-YGT）；新建 ETL 落地表时同样先核对三套身份归属。
- **VTE 迁移/DDL 执行姿势**：RLS 迁移（如 `add_qc_rule_domain_rls`）禁用超管执行，用表属主 `qc_migrator`（`docker exec -i <pg> psql -U qc_migrator`）；外部视图脚本的 `DO $$` 授权整块必须按表 owner 拆事务（df_waibujk 整块跑会 ROLLBACK 整个事务：先以 df_zhushuju 授 16 张基表，再以 df_waibujk 建视图）；`df_zhushuju` 在 `df_his` 库没有 CREATE 权限，schema 已存在就不要 `create schema if not exists`（权限检查先行会报错）。
- **仓内旧脚本别直接在存量环境执行，纯 HIS 侧发布包以 `docs/sql/release-DFHIS-32963/` 为准（2026-11-25 整合，2026-11-27 `f9669fd`/`0d278e1`/`0dc2d24` 收口入库）**：与 152 现网比对，原 `docs/sql/09`、`16` 的视图仍是 `<别名>.tenantid AS hospital_id`、没有 `zy_bingrenxx` 关联（直接跑原 `16` 会让 V4 视图退化）；原 `06` 把 `82020003` 挂给医生站患者菜单会撞主键；原 `16` 回填硬编码 `VTEREAL-SJ-*`。**2026-11-27 收口后职责边界**：该目录现已收敛为**纯 HIS 侧唯一正本**（仅 `df_his` + MinIO/OSS），提供机器可读清单 `his-vte-init-manifest.json`（步骤/属主/占位符/SHA-256/`postApplyChecklist`）；原 `03`/`04b`（`df_waibujk` V1–V6 视图）已移交 `qc-installer` 的 `his-init.sh`，原 `05a`/`05b`（`medqc` 迁移）已移交 `qc-ai-compose-init`（64 条迁移含 `063`/`063a`/`063b`/`064`），仓内已移除重复副本；原 `02` 已拆为自动段 `02a`（仅 1 占位符 `__YUANQU_ID__`）与手工个性段 `02c`（医生/护士站菜单挂接 + 首批账号授权，12 占位符，未替换安全写 0 行）。**错误做法**：仍按旧文档找 `02`/`03`/`04b`/`05a`/`05b`，或在 `his-init.sh` 之后才跑 HIS VTE 建表（`his-init.sh` 探不到 `df_yiliaogl.vte_pingfenmb` 会误关 `ETL_VTE_ENABLED` 并跳过 V1–V6 视图），或对未采购 VTE 的医院执行本清单。**正确做法**：
  - **新医院冷启动（场景 A，不跑 `04a`）**：`qc-installer` 须用**默认关闭的显式开关**（如 `enable_his_vte_init=false`）控制，未采购 VTE 禁跑。已采购 VTE 时严格三阶段：① **先于 `his-init.sh` 探测 `df_yiliaogl.vte_pingfenmb` 之前**，按 `his-vte-init-manifest.json` 执行 `autoExecute` 9 步（`df_yiliaogl`：`01`→`01b`→`06`→`07`；`df_zhushuju`：`02a`［`__YUANQU_ID__`］→`02b`［`__QC_AI_BASE_URL__` + 5 项 `gy_canshu`：`病人列表_VTE显示配置`/`病人列表_VTE入口_启用`/`病人列表_VTE信息栏_启用`(历史兼容)/`VTE_系统设置`/`enable_vte`，4 项前瞻壳开关默认不入库勿开］；`df_bingli`：`08`→`08b`［14 张院区模板 `yuanquid` 参数化为 `__YUANQU_ID__`，未替换安全回落 `'1'`，`RCBCJL`/`VTEBCJL` 保持跨院区 `NULL`/`''`］；`df_oss`：`v2-templates-oss/08c`［桶别名参数化为 `__OSS_BUCKET_ALIAS__`，未替换默认 `'DCMB'`，末尾附 `df_oss.bucket_manager` 回读校验］）+ `v2-templates-oss/sync-v2-templates-to-oss.sh` 幂等上传 21 个模板正文对象；② 跑 `qc-installer`（`his-init.sh` 建 V1–V6 视图并授权 → `qc-ai-compose-init` 跑 64 条迁移）；③ 核对目标医院主数据后手工替换占位符跑 `02c`（任一账号获授应用 `820102` 后自动启用）。
  - **存量 VTE 增量升级（场景 B）**：`df_yiliaogl` 跑 `04a`→`06`→`07`、`df_bingli` 跑 `08`，`df_waibujk` V4/V6 视图与 `medqc` 迁移交由 `qc-installer`。
  - **新医院上线防踩坑清单（`postApplyChecklist` + `README.md` §六，2026-11-27 `0dc2d24` 补齐）**：① **必须同步发版的 8 个 HIS 仓库**——后端 4（`df-mic-yiliaogl`、`df-bff-binglizk`、`df-mic-bingliku`［EMREditor `xCheckBox` 解析与批签撤签］、`df-mic-lc-zhuyuan`［`ZhuYuanYiZhuShuJuLyEnum` 新增 `47-VTE预防措施`］）＋前端 4（`df-web-vte`［`82.zip`］、`df-web-main`［qiankun `82` 注册、CA `documentSigner` 下发、措施导入页签］、`df-web-zhuyuanhsz`、`df-web-zhuyuanysz`［措施医嘱导入 `shujuly=47` 与作废病历联动］）；② **HIS Nginx** 按 `docs/nginx/his-vte-nginx.conf.template` 配 `/api/winbff-binglizk/lc-vte/` `proxy_read_timeout >= 240s`（模板设 `300s`，防同步 ETL 120s + 规则求值 94s 触发 504），`/apps/82/` 入口页与 `config.json`/`runtime-config.json` 禁强缓存，静态资源缺失直返 404 严禁回落主壳 `/index.html`；③ **出站与授权**：`gy_dizhipz.VTE_QC_AI_BASE_URL` 全表仅允许 1 条有效记录且不含 `/api/v1`，qc-ai 正式 `.lic` 开 `enable_vte=true`，非 RFC1918 网段访问须在 qc-ai `.env` 配 `VTE_HIS_ALLOW_CIDR`；④ **参数与列缓存**：正式开通 `病人列表_VTE显示配置` 与 `病人列表_VTE入口_启用`（参数分工见 `dfhis-bingrenlb-vte-display`）后必须清 Redis `GONGYONG:CANSHUXX:*`（见 `dfhis-canshu-getlist-cache`），老用户病人列表需勾选 VTE 或点「重置列」；⑤ 医院本地化人工配置（`02c`、预防措施映射本院医嘱项目、本院 CA 签名核验）。
  - **触发器与证据边界**：`vte_guizemz` 防篡改触发器按数据变更规范仍不进包（应用层只追加 + `ck_vte_guizemz_zf` + 最小权限补偿）；建后按 `README.md` §5.2 只读验收 SQL 复核（"已执行成功"≠已落库）。证据等级＝已读入库文件（`f9669fd`/`0d278e1`/`0dc2d24`：`README.md`/`his-vte-init-manifest.json`/`02b`/`08b`/`08c`/`his-vte-nginx.conf.template`/`sync-v2-templates-to-oss.sh`），未连库实跑；目录内 `evidence/01`、`02` 仍为 2026-11-25 拆分前历史报告，拆分后未重跑静态/实库校验，且 `README.md` §1 摘要仍残留「4 项」、§2 步骤表 8/9 行占位符仍残留「无」（以 `his-vte-init-manifest.json` 及 SQL 正文为准）。通用打包规范见 `dfhis-data-change-sql`「必须避开的坑」第 8 条，安装器侧顺序联动指针见 `qc-ai-hospital-first-install`。
- ETL 空源快照 no-op 放行口径与 ETL 双落点发布注意见 **qc-ai-199-preprod**。
- **VTE 表合同是两侧共同 opt-in（2026-11-07 定稿 1ddb7071，3199 批量全军覆没实证）**：`ETL_VTE_ENABLED` 未设时 ETL worker 与 qc-server 表合同都＝15 张轻合同（不含 5 张 `vte_*` 表），显式 true 才整 20 张；改表清单必须同时动 medqc_etl manifest 与 qc-server `his_qc_etl_source.table_contract()/KEY_COLUMNS/VTE_TABLES`，两侧默认值漂移的表现＝「补采 done 但回执被拒、批量/HIS 评分前全失败且 ETL 零报错」。根因清单与诊断入口见 **qc-ai-199-preprod**「2026-11-07 批量质控连环四根因」。

## X06/X14 运行契约（2026-11-09 第一/三波工位1 收口）

- **新鲜度 fail-closed（X06 定稿）**：`EtlSyncFreshnessResolver`（`vte_qc_execution_service.py`）绝不采信调用方自报 `FRESH`；回执必须在服务端复核 `etl_sync_request` done＋manifest/sourceDigest/observedAt 一致（observedAt 必须等于 manifest 观察时间）。**STALE/UNAVAILABLE 是两个独立的安全负向态**：调用方显式降级时原样保留（短路不查库是设计行为，不是漏查）；缺回执/回执校验失败一律 `UNAVAILABLE→UNKNOWN`，绝不映射成 CLEAR。第一版曾把 STALE 归并进 UNAVAILABLE 且缺回执零查询短路，总控跑同一套 focused tests 抓出 9 failed 打回——**教训：动 freshness/verdict 语义前先跑既有契约测试再动手，STALE 不能吞并**。
- **F5 口径B＝DEC-03 canonical hash**：`canonical_e1_request_hash()`（`vte_qc_task_contract.py`）哈希的是**业务意图**——业务字段＋`source_digest`＋稳定 manifest identity；**故意排除 `etl_refresh_request_id`/`observedAt`/manifest 全文波动**。错误做法（第一波初版）：把「ETL 回执变化」算进冲突条件——ETL 每次刷新都会让同一业务请求误判 `IDEMPOTENCY_CONFLICT/409`。正确口径：同 hospital_id＋request_id＋同 hash→复用原任务；同 request_id 但 source_digest/稳定 manifest identity/患者/就诊/场景变化→409；存量任务无 request_hash 不静默复用，直接冲突。
- **X14 异步执行面**：E1 HTTP 只入队返回 task_handle，**请求内绝不跑 170 条规则**；状态机 queued/running/succeeded/failed/expired。worker 面：`claim_task`（领 queued＋回收 lease 过期的 running）、`heartbeat_task`（按 task_handle＋lease_token 校验，错误 token 不延长 lease）、`run_once`/`drain`/`run_resident`；`retry_task` 把 terminal failed 放回 queued，超 attempt 上限写 `VTE_WORKER_DEAD_LETTER`，不吞异常、UNKNOWN 不当成功。**heartbeat 必须用独立 session factory**——执行规则期间不能并发复用同一 `AsyncSession`。入口 `qc-server/app/workers/vte_qc_worker.py`；「函数存在」≠「worker 已部署」：部署接线/Compose 模板见 `artifacts/vte-dev-plan-20261109/wave1/vte-worker-deployment.contract.md`，仍与旧 `qc_batch_worker.py` 隔离、禁止 HTTP 内隐式启动后台任务。
- **迁移门禁**：`add_vte_qc_task_request_contract.postgres.sql`（request_hash/source_digest/table_manifest）与 `add_vte_qc_task_async_execution.postgres.sql`（lease_token/lease_expires_at/heartbeat_at/attempt_count/retry_count/last_error/request_payload）在 199/152/生产**仍未执行**；真实 PG 行为已在本地闭环实证（2026-11-10 W8-1，一次性 postgres:16 容器：双连接并发 claim 恰 1 胜出（FOR UPDATE SKIP LOCKED）、容器重启 lease reclaim attempt 1→2 租约换新、`VTE_INTEGRATION_PG_DSN` 门测试 8 passed/8 skipped/0 failed，证据 `artifacts/vte-x14-localpg-evidence-20261110/`）——本地实证可引用，「迁移已执行」仍只指 199/152/生产环境。
- **K26 legacy json 退役口径**：VTE GUC 下 `qc_rule_exec_config` active json=166，其中与 active sql 同 rule_id 的 dual-active **精确 114 条/114 规则**（version_no=1、effective_to NULL、create_by=vte-import-script）；52 条 active json 是 LLM 轨不得碰。引擎只消费 active sql/LLM 判据不读 json，所以退役＝**隐藏（is_active=false＋effective_to=now）而非删除**。脚本 `qc-server/scripts/vte_retire_legacy_json.py`：默认 dry-run 输出清单＋sha256；apply 事务内重查并要求与清单 sha 完全一致否则拒绝；三重防御条件 id/exec_type=json/version_no=1/create_by=vte-import-script；rollback 按 action＋清单 sha 恢复。
- **`ck_vte_audit_action` 白名单坑**：`vte_rule_change_audit.action` 有 CHECK 约束（`create_vte_rule_platform.postgres.sql:92`，现有值 create/update/import/publish/toggle/delete/exec_config_*/test_exec/read_denied），**不含 `retire_legacy_json_v1`**——不改迁移直接 apply 必撞约束。新审计动作必须先扩白名单迁移并过 DBA/发布门禁，禁止降级写成其他 action 绕过；K26 因此保持 ◐，152/199 双环境执行与回读未做（**2026-11-11 W56 已更新此状态：199 已实做完成、152 无 medqc 目标库，见下节「K26/K28 真实执行纪律」**）。
- **契约测试防伪绿五铁律（2026-11-09 第三工位四波返工实证 ＋ 2026-11-10 W5-3 第五条，写 VTE 测试前先读）**：① E1 已是两段式——`start_task` 只入队，admission 断言 `execution.calls == 0`；显式 worker `run_task` 后才 `== 1`。沿用旧同步期望跑 focused suite 曾 9 failed 被总控打回。② fake store 不能证明 PostgreSQL 原子唯一键/`IntegrityError` 冲突回收：并发类用例写**无条件** `pytest.xfail("INTEGRATION-PENDING: …")` 且不标 strict——fake 环境会 XPASS(strict) 报警，把测试 double 当实现完成；反过来 strict xfail 在代码落地后必须人工摘除（worker lease 字段进 ORM 后未摘曾 XPASS 报警），摘前核对证据归属（模型字段存在≠迁移已执行）。③ HTTP 头反例不能用 `\n`：真实 FastAPI/Starlette 头值装不进换行、断言不会触发；用应用 regex 真能拒的非法头（如含空格 `his user-1001`），别把构造不当误报成应用缺陷。④ 「测试已通过」≠「代码已实现」：门禁分类固定 CONTRACT / SKIPPED-CONTRACT（实现未冻结，如 DEC-03）/ SKIPPED-PG / SKIPPED-NETWORK / SKIPPED-PRODUCER / INTEGRATION-PENDING，严禁 mock 转绿；跨工位词表单一属主——IDEMPOTENCY_CONFLICT 等常量从工位1运行代码导入（禁写死字符串），F1 manifest 词表动态解析工位2 `ETL_SOURCE_MANIFEST_CONTRACT.md`，测试文件不复制词表。⑤ **自读源码的登记自检用例会把断言自身的字面量算进统计**：`assert "X" in src` 里的 `"X"` 本身也出现在源码文本中，按字符串包含/计数断言必然 1 failed（W5-3 P1 预埋首版三处自引用断言）。正解：计数锚定行首（`re.findall(r'^\s*X', src, re.M)`），或用运行时拼接针（相邻字面量拼接 / `'-'.join(...)`）让完整字面量不以原形态出现在源码里；改完重跑收集+实跑。
- **带进程内缓存的 service 测试两纪律（2026-11-10 A09 工位1 实证）**：① 缓存是模块级单例（如 A09 `_VteLicenseSnapshotCache`），fake 用例复用同一 `hospital_id` 会跨用例、甚至同用例内互相污染——autouse fixture 每用例清空缓存；同一用例要断言 enabled/disabled 两态必须换 `hospital_id`（同 id 挂两套 fake DB 与缓存「按 id 键存」语义直接冲突，A09 曾靠增补既有用例修复）。② 「真实库回读门禁」不必等 199：本地一次性 PG（`docker run --rm` postgres:16、127.0.0.1 高位端口，明令禁碰 199/152/线上容器）＋ DSN 门控测试（如 `VTE_A09_PG_DSN`，无 DSN 显式 SKIPPED-PG 不算绿）即可把真实回读/缓存命中与失效/跨医院隔离在本地闭环（配方 `artifacts/vte-a09-realpg-evidence-20261110/a09_drill.py`）。缓存设计语义（TTL＋写路径失效＋失败/缺行不缓存的 fail-closed）属 repo 代码事实，不在此重复。
- **本地一次性 PG 从 baseline 建库前置链（2026-11-10 W8-1 实证，下个本地 PG 演练直接复用）**：`deploy/one-click/database/qc/baseline/001_medqc_schema.sql` 面向 199 的 PG17——`SET transaction_timeout = 0;` 是 PG17 专属 GUC，postgres:16 直接 apply 即报错，先 `grep -v '^SET transaction_timeout = 0;$'` 过滤再 apply（VTE 迁移本体零改动）。baseline 还缺两列须补前置：`qc_rule_sys.his_wai_bu_zjd_bm` 来自 `20261029_his_etl_context_columns.postgres.sql`（`add_qc_rule_biz_domain` 的前置）、`etl_sync_request.result_manifest` 来自 `add_etl_visit_manifest.postgres.sql`（freshness verify/门测试需要）。全序：filtered baseline → his_etl_context_columns → add_etl_visit_manifest → add_qc_rule_biz_domain → create_vte_rule_platform → add_vte_qc_task_request_contract → add_vte_qc_task_async_execution（现成脚本 `artifacts/vte-x14-localpg-evidence-20261110/apply_migrations.sh`）。配套两坑：① `vte_wave2_integration_gate_test.py` 要求证据 JSON **顶层**直接有 `concurrent_submissions`/`durable_task_count`/`duplicate_outcome` 三键，嵌套进子对象＝1 failed——修完必须重建库全链重跑，保证证据出自最终真实运行；② 证据目录里的 `.log` 被 `.gitignore` 命中，`git add <目录>` **静默跳过**（rc=0 无提示），README 引用的证据链断档却不自知——`git add -f` 强制补，落盘后用 `git diff --cached --name-only` 核对暂存清单。③ **含 seed 转正**：同一一次性 PG 再跑 `e2_seed_optional.sql`（五个占位符 sed 填 QCTEST 值后 `grep -c '<QCTEST'` 必须为 0）并导出五个 `VTE_E2_*`（`VTE_E2_EXPIRED_TASK_HANDLE`/`VTE_E2_EXPIRED_TASK_HOSPITAL_ID`、`VTE_E2_TASK_HANDLE`/`VTE_E2_TASK_HOSPITAL_ID`/`VTE_E2_OTHER_HOSPITAL_ID`，OTHER 必须≠任务医院否则直接 fail）→ gate 由 8 passed/8 skipped 变 **10 passed/6 skipped**（#11 过期任务 UNKNOWN、#12 跨院 404 转 PASS），与无 seed 态并记；演练日志落 `/tmp`，不污染已 staged 的证据目录。④ **本机 Bash 工具是 zsh，不对未修饰变量做分词**：`PSQL="docker exec -i …"; $PSQL` 报 `(eval):1: command not found: docker exec -i …`（exit 127）；用数组 `PSQL_CMD=(docker exec -i …)` + `"${=PSQL_CMD}"`，或直接写全命令。⑤ **运行手册/证据文档禁止落凭据**：DSN 示例写 `<PASSWORD>` 或中性示例口令，不把派单里的凭据占位 token 抄进文档；落盘后 grep 该 token 计数必须为 0（W9-3 runbook 初稿误抄占位 token，自查替换后才交付）。
- **测试环境（venv 易失，先查再跑，2026-11-10 补）**：qc-server VTE focused tests 跑专用 venv 的 `python -m pytest`（默认 python 无 pytest：`/Users/jianzhu/.local/bin/python: No module named pytest`；Python 3.13）。历史 runner `/tmp/vte-wave1-venv`、`qc-server/.venv-test` 到 2026-11-10 双双已被清理（同日 03:18 起 `/tmp/vte-wave1-venv` 又被并行工位重建并在位——「曾被清理」不等于「现在没有」）——**venv 是易失状态：跑之前先 ls 确认，没了就在任务写集外（/tmp）重建**（`python3 -m venv /tmp/<新名>-venv && pip install pytest`；qc-server 用例 import app 还需 fastapi/sqlalchemy/httpx，装到能 collect 为止），不要把「环境没 pytest」当终点。2026-11-10 快照：`qc-server/.venv/bin/python` 可用（app 依赖＋pytest＋pytest-asyncio 齐全），`cd qc-server && .venv/bin/python -m pytest tests/<file>` 即跑，下个工位先查它还在不在。**跑不了测试绝不能报 outcome=succeeded**：2026-11-09 深夜 K26 断言修复任务，工位每轮只静态核对＋worker_done succeeded（正文写 pytest 不可用），总控验收门（实跑 0 failed/0 xpassed）永不满足，同一任务被重派约 35 次/30 分钟，会话被烧穿两次 compaction；正确姿势＝跑不了就 outcome=failed 或 escalate/ask 给出解锁选项（重建 venv／给 venv 路径），同一任务第 2 次重派时把「重派循环本身」当发现上报，不做第 3 次相同轮（通用纪律见 **orchestration**「worker_done outcome honesty」）。交付前先在 venv 跑同一套 focused suite 再汇报，别等总控先跑出 failed 打回。**统计基线必须全集枚举**：多工位并行会在 `tests/` 新增他工位的 `vte_*_test.py`（如工位3写死上一波 6 文件清单，漏算并行新增的 `vte_wave3_e2_scope_contract_test.py`，把 84 报成 74 被总控打回更正）——汇报前先枚举当前全集中跑，不沿用上一波的文件清单。**派单书给的预期数字同样只是线索**：W8-3 任务书写「10 passed（含 2 条 dash 真跑）」，实测 `--collect-only` 与实跑均为 3 条 dash 用例——矩阵按实测 3 登记并在回执点名偏差，不按 2 虚记。转正后基线会整体迁移、必须整轮重跑：wave2 门带 DSN 后主 focused 九文件从 97/10/3 → 99/8/3（含 seed 101/6/3），无 DSN 的普通环境该文件回落 6 passed/10 skipped；两态各自标注选择集与环境并记，不得互相冒充。


- **`-k vte` 会按参数化用例 id 选中无关 ETL 用例（2026-11-12 W81 回归实证）**：**场景**——`cd qc-server && .venv-test/bin/python -m pytest tests -q -k vte` 汇总行出现 `1 failed / 862 passed`，失败项是 `tests/his_qc_etl_home_fields_test.py::test_added_fact_changes_invalidate_snapshot_digest[mr_other-is_vte_assess-0]`，只因参数 id 含 `is_vte_assess` 被选中，真实失败点在 `app/services/his_qc_etl_source.py:509` 的 409「本次就诊补采完整性回执缺失或身份不匹配」，与 VTE 写集无关。**错误做法**——把这条 failed 算成 VTE 回归红、为凑「三件全绿」改写集外 ETL 测试或文件、或在回执里隐去。**正确做法**——把失败用例全部参数单独实跑（本次 6 个参数同类失败）证明与本次写集无关，核对该文件/服务不在写集且未改动，回执贴真实汇总行 + 失败定位 + 「交总控定夺」，不越写集修、不冒充全绿；`-k` 选择集按实测枚举，别按用例名字面推断归属。共享检出下的回执纪律见 **multi-agent-wave-dispatch** §8 第 10 条。

## visit 刷新回执桥：vteSourceManifest 与两套 request 身份（2026-11-10 manifest bridge）

**错误做法**：把外层队列 `requestId` 当 `vteSourceManifest.request_id` 用；把 `status=disabled` 的空家族读成「源确认缺失」；把 `late_update_candidate` 当拒收。

- **形态**：visit 级 ETL 回执＝既有 `etl-visit-manifest.v1` ＋嵌套 `vteSourceManifest`（五表 `etl-vte-source-manifest.v1`），与 visit 刷新在**同一 HIS 源事务**采集；嵌套 manifest 绑定队列 `request_id` 与请求的 `visit_id`（可得时）。契约正文见 `artifacts/vte-dev-plan-20261109/wave1/ETL_SOURCE_MANIFEST_CONTRACT.md` §Visit refresh bridge。
- **两套身份不可互替**：外层队列行的整数 `requestId` 是现有 qc-server visit 合同要求的回执身份；内层 `vteSourceManifest.request_id` 是源 manifest 采样身份，worker 有队列请求时把后者绑定到前者。`observed_at`/`source_digest`/`source_watermark` 均取同一源快照，跨快照拼接即视为无效回执（与 F5 canonical request hash 不冲突：后者哈希业务意图，故意排除 `observedAt`/manifest 波动）。
- **开关语义（fail-closed）**：`ETL_VTE_ENABLED=true` 时五表全采后才提交，缺视图/缺必需列/未知源医院/缺水位/重复键/digest 失败都在 `done` 前阻断；`=false` 时回执 `etlVteEnabled=false` 且必须带五条 `status=disabled`、`complete=false`、`blocking_reasons=["VTE_ETL_DISABLED"]`；若 `requiredTables` 要求任一 VTE 表则阻断 `VTE_ETL_DISABLED_REQUIRED`——**不得返回成功的空家族冒充「源确认缺失」**（与 STALE/UNAVAILABLE→UNKNOWN 同族）。
- **全量 merge 与 late_update_candidate**：VTE 路径按当前 key mode（`source_id`，复合键切换后 `hospital_source_id`）全量 upsert，不是增量；旧 `updated_at` 的更正仍会被复制；`late_update_candidate` 只是「digest 变了但最大 `updated_at` 未前进」的新鲜度警告，不是拒收。
- **真实回执断言**：工具与 G-B1 前提见 **qc-ai-199-preprod**「VTE producer 回执断言」节；合成自测通过不得记成五表采样闭环。

## 守卫型 seed SQL 冒烟：先证负例前置成立（2026-11-10 W11-2 实证）

**场景**：交付带幂等/前置/医院隔离守卫的 seed（`e2_seed_optional.sql` 的 `VTE_SEED_PRECONDITION` / `VTE_SEED_HOSPITAL_ISOLATION` 等），要在一次性 PG 上证明「守卫真的会中止」。首轮三处「守卫不触发」全是测试方法错误，SQL 零改动即全过——**守卫不报错时先查测试方法，别先改 SQL**。

- **泄漏用例撞 PK**：想造「同 handle 落在错误医院」直接 INSERT → 撞 `task_handle` 唯一键失败；setup 又 `>/dev/null 2>&1` 吞掉报错，泄漏行从未存在 → 守卫自然不触发。正解：先 DELETE 正确行，再以错误医院插同 handle（模拟「占位符替换写反」）；负向步骤不要吞输出。
- **sed 作用在已替换文件上**：在 filled 版上 sed 造「两医院同值」反例——占位符早已替换光，sed 无匹配文件不变，守卫比较的是两个不同值。正解：从原始占位符版生成反例，跑前 `grep -c '<QCTEST'` 必须为 0。
- **DDL 前缀让缺表守卫永真**：把单表 `CREATE TABLE IF NOT EXISTS` 拼在 seed 前跑「缺表」用例 → 脚本自己把表建回来，前置守卫永远通过。正解：缺表守卫只用**纯 seed 脚本（无 DDL 前缀）**在无表库上跑；带 DDL 版只用于建库+插数。
- **通用判据**：只 grep 期望错误码而不看 setup 结果＝假绿；先证「行存在／值真同／表真无」三件前置，再看守卫输出。
- **禁词断言分两类**：数据文件（seed JSON/SQL）必须零出现，schema/契约文档要显式写明排除原因——一刀切 `assert 'X' not in 全部文件` 会被文档里的说明句打红（W13-2 禁 Khorana）。

## 工位1 2026-11-10 续片：测试清单、HEAD 漂移与 X05 生成器路径

- **VTE 测试文件清单已扩**：`qc-server/tests/` 除既有 10 个 vte_* 外，2026-11-10 又落 `vte_a09_snapshot_cache_test.py`、`vte_a09_realpg_gate_test.py`、`vte_b23_consumer_contract_test.py`（PREEMBED-B23，11 条 strict xfail）、`vte_c01_eval_contract_test.py`（PREEMBED-C01，10 条 strict xfail）；`medqc-etl/tests/test_x05_scale_dict_v2.py` 属 ETL 线。汇报统计前先 `ls` 枚举全集，别沿用旧清单或旧数字。**PREEMBED 转正条件**：对应实现合入后必须逐条摘 strict xfail 并实跑，XPASS 报警不等于通过。
- **HEAD 既有失败先判漂移再动手（W12-1b 实证）**：接手时测试红，先用 HEAD 版代码/服务复跑，确认是否本次引入。若 HEAD 上同样失败且根因是期望集合未跟上已合入字段（如 `enable_vte`），只对齐测试期望（补字段、deferred 列显式 refresh、用例改名），不改生产语义；若实为生产缺陷则停下登记，不代改。复跑要报定点用例/所在文件/全家回归三层数字。
- **X05 合成夹具生成器不在 `medqc-etl/src`**：实际路径 `artifacts/vte-full-run-test/x05_synthetic_fixture.py`；既有 `medqc-etl/tests/test_x05_synthetic_fixture.py` 用 `importlib` 从该路径加载。任务书写集若猜 `medqc-etl/src/medqc_etl/x05_synthetic_fixture.py`，不要为凑写集造转发模块（双份真相源），直接改实际生成器并在回执披露写集偏差。
- **本地一次性 PG 重跑纪律（W8-1 补充）**：`001_medqc_schema.sql` 非幂等，重建完整链前必须 `DROP DATABASE`/`CREATE DATABASE` 后从头 apply，别在原库上补跑 existing schema；asyncpg 下 `:param::jsonb` 会与命名参数语法冲突，绑定参数改用 `CAST(:param AS jsonb)`。
- **C02 量表匹配本地闭环与转正条件（W22-1 实证，2026-11-10）**：场地＝一次性 `postgres:16` 容器（`vte-c02-it-pg`，127.0.0.1:55434，`--rm`，禁碰 199/152/线上）；迁移链 filtered baseline 001 → `20261029_his_etl_context_columns` → `add_qc_rule_biz_domain` → `create_vte_rule_platform`；`artifacts/vte-full-run-test/audit_dataset_r22.json` 170 条目录元数据只读导入 `medqc.qc_rule_sys`（biz_domain='VTE'）170/170。归类计数 CAPRINI 37/QUEENSLAND 25/PESI 19/SURGERY_BLEEDING 19/PADUA 11/REFERENCE_INTMED 11/WELLS_DVT 10/WELLS_PE 7，禁忌 29＋组合 2 属非匹配域。演练 8/8 合成用例＋4/4 优先级复合＋参考视图隔离负例全 PASS，证据 `artifacts/vte-c02-engine-local-20261110/`；门测试 `vte_c02_engine_local_test.py` 由 `VTE_C02_PG_DSN` 门控（本地 14 passed / 无 DSN 14 skipped）。**验证坑**：匹配用例必须断言「选中的量表」，不能只断 verdict——首轮 S8 出血域误走主量表 resolve 通道被判 PADUA，但判定值恰好 `NOT_HIGH=NOT_HIGH` 相等，只看值会假绿；出血域须走独立 Surgery-only 通道，参考量表（HAS-BLED/intmed）不得翻转判定。**边界/转正**：试跑侧匹配器≠生产引擎；生产缺 scale-match 元数据与 `app.services.vte_c02_scale_match`，`vte_c02_scale_match_test.py` 为 PREEMBED-C02 strict xfail，转正条件＝匹配元数据迁移＋resolver provider 落地后逐条摘 xfail 实跑。

## X08 六环验收与共享字典裁决（2026-11-10 W23-1/W25-1，含本地演练坑）

**六环验收链**：配置 → 评估 → 临床双签 → 病程 → 打印 → 列表标识，必须同一 `hospital_id + patient_id + visit_id` 上下文串走完；单环 PASS 不能推出整链 PASS，任一环缺证据/上下文断裂/状态不明，整链只能停。证据目录 `artifacts/vte-x08-chain-20261110/`（`CHAIN_EVIDENCE.json` steps=28、27 PASS+1 N/A、ring4 `integration_note` 带 INTEGRATION-PENDING；`x08_chain_drill.py` + `apply_migrations.sh` + 日志）。

- **规则字典跨院读配置 = N/A，不是 UNKNOWN，也不是 PASS**：VTE 规则字典按 A03/K15 设计为**全院共享**（标准规则库共享）；跨院隔离只约束患者级数据，环6 患者级跨院读 0 行已证明该管的地方管住。若契约把「跨院读配置期望 4xx」写进环1，属**契约期望错误、实现正确**：改为 N/A 并在契约加「裁决记录」（日期/裁决人/原期望/实测/结论/影响面），重跑演练让 `ring1_configuration.status=N/A`；不要留悬空 UNKNOWN，也不要拿 PASS 冒充。
- **X08 本地演练四坑（一次性 PG16 上实证）**：①审计表 append-only 触发器会拒绝批量 DELETE——保留审计行，断言用「≥N」而非精确等值；②`uq_etl_sync_request=(task, source_key, status)` 会让 drill 与 pytest fixture 抢同一行——先按 `source_key` 删合成行再跑；③「异 body」负例可能先被 freshness 层拒——改 `rule_snapshot_version` 让 hash 变而回执仍有效，才能测到幂等冲突分支；④`VteRuleError` 不是 `HTTPException`——捕获两者并读 `.code`，只抓 HTTPException 会漏真实业务码。
- **服务端分档器缺口（W31-1/W33-1 勘察）**：qc-server 侧只有 `_score_text` 扣分文案，**没有分数→风险分档引擎**；分档边界只在 `wave1/SCALE_THRESHOLD_MATRIX.md`、`vte_scale_threshold_seed.json`、`df-web-vte` 前端 `scoring.mjs` 三处（19/19 档一致，0 不一致）。后果：X08 环2 只能拿前端算分、B23 摘要靠上游写入、批量质控无法自算。W33 裁定材料推荐 A 路线（服务端新增纯函数分档器并纳入 X08 环2），最终待总控裁；实现前别假设后端能算分/分档，未知量表要 fail-closed 而不是默认低危。

## 一次性 PG16 建表演练（契约 DDL 实跑，2026-11-10 W48-2 三轮实证）

**场景**：把契约文档里的 canonical DDL 在 `postgres:16-alpine` 一次性容器里真建一遍（表/约束/索引/正负例），产出 pytest 可断言的回执 JSON + 原始日志。本机无本地 `psql`/`postgres`/`initdb`（W48-1 记录），一切 psql 走 `docker exec`。证据目录按派单/用户指定（`artifacts/vte-c06c07-pg-20261110/`），不自造目录名。

- **canonical DDL 单一来源**：DDL 放在契约文档 `<!-- W48-2-DDL:BEGIN -->`/`END` 标记块内；演练脚本与 `vte_table_contract_test.py` 都从该块提取并比对 SHA-256，禁止文档一份、脚本一份。
- **镜像 VOLUME 会偷建匿名卷**：`postgres:16-alpine` 声明 `VOLUME /var/lib/postgresql/data`，即使设 `PGDATA=/tmp/...`，Docker 仍在该路径挂匿名卷——只凭 PGDATA 判「无卷」是假证据。用 `--tmpfs /var/lib/postgresql/data:size=64m` 覆盖；判据是 `docker inspect .HostConfig.Tmpfs` 且 `.Mounts` 无 `Type=volume`/非空 `Name`（tmpfs 不列在 `.Mounts`，空 `.Mounts` 不能单独当证据）。
- **`pg_isready` 会在 initdb 临时服务上假就绪**：entrypoint 初始化时先起临时 server 建库建用户，`pg_isready` 已回 0，随后 `psql -d <目标库>` 仍连不上或库不存在。就绪轮询改用 `docker exec <c> psql -U <u> -d <目标库> -c 'SELECT 1;'` 直到输出 `1`（脚本内 90s 超时）。
- **单列拼接再 `ORDER BY 1,2` 必炸**：catalog 约束查询把整行拼成一个字符串表达式后 `ORDER BY 1,2`，PG 报 `ERROR: ORDER BY position 2 is not in select list`。改 `ORDER BY 1`，或把 `conrelid::regclass::text, conname` 作为独立表达式排序。
- **Docker 版本 ≠ PostgreSQL 版本**：`docker version` 的 `29.8.2` 是 Engine 版本；PG 版本必须容器内 `SHOW server_version`（W48-2 实测 `16.15`）。回执分两列写，别把 Engine 版本当 PG16 证据；容器销毁用 `docker ps -a` 复核 `--rm` 生效。
- **负例判据**：`psql -v ON_ERROR_STOP=1` 的 SQL 错误退出码是 3；按「退出码非 0 + 期望错误片段（约束名 / duplicate key）」判负例成立，全部负例被拒才算 PASS。
- **Docker Desktop 假活**：`docker version` 报 HTTP 500、`curl --unix-socket ~/.docker/run/docker.sock /version` 超时、而 `docker desktop status` 仍显示 running，说明引擎已挂；`docker desktop restart` 后等 `docker version` 恢复输出再开工。
- **从容器内连宿主机/局域网 PG 别走 `host.docker.internal`**：Mac Docker Desktop 把它解析到 VM 网关 192.168.65.254，不是宿主 LAN 口，连 152/199 的 5432 会 `Connection refused`。正解：宿主侧直接 `psql`/psycopg2 连 LAN IP（W54 152 通道即此走法）；确需容器内出网就直连 LAN IP，别依赖 `host.docker.internal`。
- **演练包要覆盖「作废→重灌」复活路径，不能停在「空库建→soft-del→验收空」**：W54 152 实执教训——A07 菜单回滚是 `zuofeibz=1` 软删，reapply 的 `UPDATE ... WHERE gongnengid=... AND tenantid='0'` 能命中作废行，但若 UPDATE 没把 `zuofeibz` 回 0（或谓词把 `zuofeibz=0` 当隐含条件），行会停在停用态，verify final 的 M-01~M-11 活性行 11 项全 fail。apply 包的 rollback→reapply→verify final 三步必须在 PG16 演练里真跑一遍，证实「作废行能被重灌回活性」，才算授权实执前的闭环；否则把 reapply 写进 README 也不能发。**2026-11-11 已闭环**：`A07_MENU_FINAL_W52.sql` 的 gy_gongneng/gy_caidan 两个 UPDATE 已追加 `zuofeibz = 0`（文件头标 W54 修订）；152 与 199 双环境实跑 apply→verify present 90/90→rollback→verify absent 90/90→re-apply→verify final 90/90 全绿，apply 包 `wave1/A04_A07_APPLY_PACK_W53/`，回执 `artifacts/vte-a04a07-prodapply-20261111/EXECUTION_RECEIPT.md`。
- **`df_zhushuju` 账号在 `df_his`@152/199 同时对 `df_yiliaogl` 和 `df_zhushuju` 两 schema 有 CREATE**：A04（df_yiliaogl 建表）与 A07（df_zhushuju 菜单 DML）可用同一账号一条通道执行，不必切账号。precheck 先回读 `has_schema_privilege` 再排队。
- **verify 包先跑负向探针证明断言会咬人（W51-2b/W53-2 演练口径）**：apply 前先跑一次 `verify.sql`（对象未建）应得 rc=3、断言 N 项未过——证明断言不是恒真，再按 建桩 schema/种子 → apply → `verify expect=present` → rollback → `verify expect=absent` → reapply → `verify expect=final` 全链各步全绿才收。
- **行为类断言可能要求表属主权**：`DISABLE TRIGGER`、跳过 append-only 触发器的 UPDATE/DELETE 探测等步骤，非属主执行会报错——verify 应把该步写成「非属主时记 `skipped: current_user is not table owner` 并降级为 catalog 存在性回读」，不要因一步 rc≠0 判整个演练失败；实环境用属主或继承角色执行。
- **菜单/权限类回滚口径按表有无 `zuofeibz` 列分流**：`gy_gongneng`/`gy_caidan` 用 `zuofeibz=1` 软删（回滚不动物理行），`gy_jueseqx` 无活性列只能物理 DELETE——verify absent 两类的判据分别是「无活性行」和「行不存在」，别用同一把尺子。

## CHECK 约束加宽迁移与回滚验证（W103 实证，2026-11-12）

**场景**：把 `df_yiliaogl.vte_pgrz.caozuolx` 的值域从 SIGN/VIEW/PRINT 扩到含 CREATE/MODIFY/VOID，交付 `qc-server/migrations/add_vte_pgrz_operations.postgres.sql`（A 通道，执行权在总控/DBA）。

- **错误做法（原 W84 脚本，共享 master 上仍是此版）**：按猜测的约束名 `vte_pgrz_caozuolx_check`/`ck_vte_pgrz_caozuolx`/`ck_vte_pgrz_caozuolx_w84` 逐个 `DROP CONSTRAINT IF EXISTS`，再 ADD 六值 CHECK。152 实库真实约束名是 **`ck_vte_pgrz_lx`**（`CHECK ((caozuolx)::text = ANY (ARRAY['SIGN','VIEW','PRINT']::varchar[]))`，同表另有 `pk_vte_pgrz`）——三个猜测名一个都不命中，旧三值约束原样保留。**PostgreSQL 对同一列的多条 CHECK 取交集**，新增更宽的 CHECK 不会放宽值域：脚本 exit 0、catalog 看着"有六值约束"，运行时 CREATE/MODIFY/VOID 仍 SQLSTATE 23514。
- **夹具假绿是根因**：`artifacts/vte-storage-spec/pg16_stub_his.sql` 的 vte_pgrz stub 用的正是 `vte_pgrz_caozuolx_check`，与迁移脚本猜的名字自洽，本地怎么跑都过。**规则**：本地 stub 的约束名必须逐字复刻实库 catalog（只读回读 `pg_constraint` + `pg_get_constraintdef`），并用实库名做负例控制——旧脚本跑三种写全失败、修正脚本六种写全成功，两段输出都留证。
- **正确做法**：同一事务内 `LOCK TABLE … IN ACCESS EXCLUSIVE MODE`（防并发改约束）→ 回读该表全部约束名/定义 → 只删「同表、同列、定义确认为旧三值或六值」的已识别约束 → 建六值 CHECK → 再回读定义。命中已识别名但列不符/定义不符、或出现未识别的操作类型 CHECK 时 `RAISE EXCEPTION` fail-closed，不动其他约束；拒绝用的单层 DO 块不含动态 SQL、不承担 DDL。
- **回滚语义**：默认注释、无 CASCADE，恢复 `ck_vte_pgrz_lx` 三值。已存在 CREATE/MODIFY/VOID 行时 `ADD CONSTRAINT` 报 23514 并使整个回滚事务失败、列与数据原样保留——**这是正确行为**：不许为让回滚成功去删/改写业务行，也不许把结构回滚说成数据恢复（DROP COLUMN 后显式版本值不可重建，重放只能回落 `LEGACY-PRE-W79`）。
- **演练必须执行迁移文件自身的回滚段**：驱动脚本从每份迁移末尾解注释取回滚 SQL，不另写一份"平行回滚"——平行那份没人发布，验过也不代表交付物对。结构一致性比较用排除 OID/attnum 的 catalog 快照哈希，forward / 二次 forward / rollback / 重复 rollback / replay 五态对齐（W103 实测 144/144 断言、117 步，一次性 `postgres:16 --network none --tmpfs` 容器，容器带归属 label 且用后即删）。
- **`IF NOT EXISTS` 跳过的对象不属于本迁移**：回滚不得 DROP 早已存在的表/列，也不得把"跳过了"当"本迁移建的"。
- **现状**：修正版只在隔离 worktree 提交 `7703b1a6`，GitLab 推送被审批阻断（远端 `ab5ac1fb`），共享 master 仍是漏删版。拿这份迁移对 152 执行前，先确认 master 已含 `ck_vte_pgrz_lx` 的删除与定义守卫；证据 `artifacts/vte-dev-plan-20261109/wave2/DDL_MIGRATION_W103.md`、`wave2/ddl/verify_w103_local.py`。

## 台账 CSV 统计口径（177 行唯一台账，2026-11-10 W24-4 更正）

- **唯一台账 = `artifacts/vte-dev-plan-20261109/23-评审修订版_开发任务清单.csv`（177 行）**；同目录 162 行 `开发任务清单.csv` 是旧清单，**非台账、禁止引用**（统计/播报/验收都不得用它）。
- **错误做法**：按「建议状态」（第 11 列）`Counter`——该列含「待核实」等文字/建议值，会得到 `☑21/◐13/☐119/✔15 + 特殊 8` 的假分布；该口径曾连续写进 V4→V7 四版收口文档，W24-4 总控对账才更正。
- **正确做法**：统计「状态」（第 5 列）。**2026-11-10 权威分布 = ☑22 / ◐10 / ☐130 / ✔15（合计 177）**；后续以磁盘实算为准，但文件身份与统计列不变。
- **复算命令**（改台账前后各跑一次，两次数字必须相同；合计必须 177）：

```bash
python3 -I -c "import csv,collections; rows=list(csv.DictReader(open('artifacts/vte-dev-plan-20261109/23-评审修订版_开发任务清单.csv',encoding='utf-8-sig'))); print(len(rows), dict(collections.Counter(r['状态'].strip() for r in rows)))"
```

- **本地实算与总控权威口径不一致时**：先核「哪个文件、哪一列、工作区还是暂存快照」；仍不一致就按总控对账口径写文档，回执登记复算命令与差异来源，不自行改数，也不把已对账的差异当新发现反复上报（D-V7-1 先例：本工位实读 21/13/119 与总控 22/10/130 不一致，登记一次后按权威口径更正）。
- **四态语义（2026-11-10 W26-4 总控裁定，迁移/播报都按此判）**：☑ 已交付＝交付物已在对应仓提交并**已推送 origin**，且有可复跑自动测试的实数 passed；◐ 部分交付＝已落盘但未推送，或仅 mock 且集成点仍 INTEGRATION-PENDING，或测试以 skip/xfail 为主未真跑；✔ 验证通过＝真实环境（非一次性容器、非 mock）端到端证据；☐ 未开始/外部阻塞＝无交付物或全部依赖外部门禁。外部阻塞行只在「状态说明」列补「阻塞于 <门>」，状态列不动。
- **状态迁移配方（W26-4）**：同单交付「迁移方案文档 + CSV 改动」，方案逐行写依据（文件/commit/测试实数/是否已推送）并给迁移前后 Counter 表，delta 必须与迁移行数自洽；只改「状态/状态说明」两列，证据列不重写；未推送、证据混合、他工位在途的行不猜，保留原态并在方案里写明待推/待裁原因；两件在同一原子链 `git add`。
- **格式保留（W49-5b）**：台账为 UTF-8 BOM + CRLF、15 列；只改「状态/状态说明」两列后，其余 13 列必须逐格零差异，并复读字节数/sha256/BOM/CRLF 计数确认无换行或编码漂移（读写一律 `python3 -I`，防工作区同名模块劫持）。禁止整文件重写后不做前后比对。
- **「CSV 第 N-M 条 ☐」必须钉死为「☐ 行序」，不是物理数据行序（W36-5 首版返工）**：任务书写「CSV 第 60-118 条 ☐」指**状态为 ☐ 的第 60-118 条**（F08 之后那批 ☐ 行），不是物理数据行第 60-118 行；按物理行切会混进 ◐/☑（首版 54 ☐/3 ◐/2 ☑，被总控按口径纠正为门内 27/口径 6/可做 24/已完成 2，W37-5 项数从 29 改 45）。台账正被并行迁移时物理行序会漂移、旧快照不可恢复，**用稳定锚点定位**（如「F08 之后的 ☐ 行」）并在文档头写锚点+读取时刻；复核时四类计数必须相加等于当前 ☐ 总数（W43 复核 可做24+门内42+已交付20+口径7=93）。

## HIS 侧 VTE 落库、参数登记与权限口径（2026-11-11 W54/W55 实执实证）

**场景**：把 VTE 的表/菜单/权限/参数真正落进 HIS 库（152 开发与 199 预发），并核对外部视图 ACL 与参数登记位。

- **参数登记位**：`enable_vte` → `df_zhushuju.gy_canshu`（`yingyongid='00'`、`tenantid='0'`，默认 `0`＝关，启用属产品/商务签发动作，不由技术侧代开；HIS 侧无 Java 读方，属「登记位＋运维取值处」，真正的消费侧是 qc-ai `medqc.hospital_license.enable_vte`）；`VTE_QC_AI_BASE_URL` → `df_zhushuju.gy_dizhipz`（外部地址注册表，与「AI质控地址」同表同形态；`DiZhiPzApi` 按 `diZhiMc + diZhiLx=2 + zuofeibz=0` 取，值是纯 baseURL）。
- **生产地址坑（已踩并纠正）**：既有「AI质控地址」行是**生产 qc-ai 节点地址（8001）**，不可当作 VTE 测试 origin 复用；VTE 测试 origin 用 qc-ai 199 预生产栈 `http://192.168.1.54:3199`。写错后已按令改回并回读确认，脚本头占位说明同步修正。生产 8001/3002 始终是红线。
- **两表幂等口径**：`gy_canshu`/`gy_dizhipz` 的 PK 是自增/雪花（无业务键唯一约束，`ON CONFLICT (业务键)` 会报无匹配约束）→ 用 `UPDATE` ＋ `INSERT…WHERE NOT EXISTS` ＋ `ON CONFLICT DO NOTHING`；`zhujianid`/`dizhipzid` 用 `md5` 派生 19 位稳定值，不假设唯一约束名。
- **外部视图应只读**：09 号脚本建的 `df_waibujk.medqc_vte_*_view` 5 张视图，`df_waibujk` 原本持有 `SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER` 全权——视图是只读出口，越权要 REVOKE 只留 `SELECT`（152+199 各 5 条，已执行并回读）。
- **新建表不在旧授权块内**：09 号授权块只覆盖 16 张基表，A04 新建的 `vte_guizebd`/`vte_guizemz`（owner=df_zhushuju）必须**显式** `GRANT SELECT ON df_yiliaogl.vte_guizebd, df_yiliaogl.vte_guizemz TO df_waibujk`；`ALTER DEFAULT PRIVILEGES` 不覆盖别的角色建的表。回读看 before=false→after=true，不看「脚本没报错」。
- **边界（别把执行当闭环）**：执行成功 ≠ 门禁闭合 ≠ 台账迁移。剩余真实阻断＝DEC-01/A07 产品终名签字（`gongnengmc` 仍带占位名，签字后只需名称差分 UPDATE）、`VTE_QC_AI_BASE_URL` 的 199 侧实值待授权后再执行、U-5 逐脚本签字文书、X12/X13 纯签字项、09 视图 ACL 的属主授权计数。回执 `artifacts/vte-w55-dba-20261111/W55_DBA_RECEIPT.md`、`artifacts/vte-a04a07-prodapply-20261111/EXECUTION_RECEIPT.md`。

## VTE 外部视图与 ETL 的租户/院区双语义（2026-11-13 实证）

**场景**：`df_waibujk.medqc_vte_*_view` 是 HIS 侧给 qc-ai ETL 的只读出口；同名 `hospital_id` 列在就诊视图与字典视图中属于不同码域。

- **错误做法**：四个就诊视图直接把基表 `tenantid` 当院区，或为满足院区过滤把基表 tenantid 改成 `'1'`。**用户裁决**：本场景 tenantid 是租户、保持 `'0'`；院区必须取真实就诊的 `yuanquid`，修复视图来源，不能靠改租户数据或绕消费 SQL 迁就错误合同。
- **正确口径**：四个**就诊维度**视图（`patient_assessment` / `assessment_event` / `assessment_item` / `prevention`）的 `hospital_id` 取真实院区 `zy_bingrenxx.yuanquid`，并 **INNER JOIN 真实就诊表**做跨院强校验（`ON zy.bingrenzyid = jl.bingrenjzid`，两侧同为 varchar、同一 id 空间；zy 按 `bingrenzyid` 无重号 → JOIN 1:1 不放大行数）。`scale_dict` 是**字典维度**（模板×项目，无 `visit_id`），`hospital_id=tenantid` 是字典口径，**保持不动**——判据是「该视图有没有就诊维度」，不是「改不改得动」。
- **两条硬坑（首跑实测）**：
  1. `CREATE OR REPLACE VIEW` **不允许改变列类型**——不写 `(zy.yuanquid)::character varying(20)` 会报 `cannot change data type of view column`；先回读现列宽再照抄。
  2. `pg_views` 导出的嵌套括号 JOIN 链人工配平易错（首跑 syntax error）——改写成平铺 FROM 链，语义等价。
  - 重建纪律：列名/顺序/类型完全保持；`CREATE OR REPLACE` 保留原 `relacl`，但**换表/新表后的授权要另行确认**——现网 `df_bingli` 对 `medqc_vte_assessment_item_view` 无 SELECT（HIS 读 item 视图本就 fail-empty），是既有缺口非重建引入；逐视图回读 `hospital_id` 分布 + visit 可回溯核对（`visit_traced == rows_total`）。
- **ETL 根因与已裁决解法**：旧实现对全部五视图统一比 `mapping.his_tenant_id`，四就诊视图输出院区 `'1'`、字典输出租户 `'0'` 时，单改 `ETL_VTE_SOURCE_TENANT_ID` 必有一侧报 `VTE_SOURCE_HOSPITAL_CODE_UNKNOWN`。必须按合同派生的 `VTE_VISIT_SCOPED_TABLES` 分类；`summarize_vte_rows` 与 `vte_source_audit_warnings` 共用 `expected_source_hospital_code(table_name)`，避免只修 manifest 留下常规 audit 旧口径。**旧技能中“可把 scale_dict 改成院区”的备选已被本次裁决否定，不再沿用。**

| 配置 | 码域与用途 |
|---|---|
| `ETL_VTE_SOURCE_TENANT_ID` | HIS 租户码；无就诊维度的字典源视图校验，本场景为 `'0'` |
| `ETL_VTE_SOURCE_CAMPUS_ID` | HIS 院区码；就诊源视图校验，取实际 `yuanquid`，本场景为 `'1'`，不可硬编码推广到其他院区 |
| `ETL_VTE_HOSPITAL_ID` | qc-ai 平台医院码；VTE 落地目标值，不能复用作院区码 |
| `ETL_HOSPITAL_ID` | 普通病历文书字典任务的医院码；不替代以上三项 |

- **校验与转换分开验**：两种已声明源码都可映射至平台医院码，不代表任一表可以混用两码。测试须覆盖字典 0＋就诊 1 同批通过、两类错码互换及未知码拒绝、非 0/1 配置、缺配置、两类行落地转换；manifest 与常规 audit 都要覆盖。
- **代码与配置配套发布**：启用 VTE 时缺任一码域报 `VTE_HOSPITAL_MAPPING_INCOMPLETE`，不得隐式回退到另一种码。旧代码加 campus 配置仍按旧逻辑校验；新代码缺 campus 配置会阻断。发布后用运行容器实际加载的 Settings 和 manifest 验收，不能把仓库测试通过当成现场部署完成。
- 证据等级：用户裁决、两环境源视图实查与定向/全量测试。视图重建证据在 `artifacts/vte-view-rebuild-20261113/`；双语义修复及发布边界见 `artifacts/vte-dev-plan-20261109/wave2/TENANT_ROLLBACK_ETL_SEMANTIC_20261113.md`（2026-11-13 本工位交付时仅完成代码推送，运行部署另行验收）。

### QCTEST 租户回滚先查复合唯一键

**场景**：将误填院区码的合成样本 tenantid 归回租户 `'0'`，同时保留样本供界面复验。

- **错误做法**：只查主键不重复就批量改 tenantid，或为绕撞键删样本、改真实字典、放宽约束。两环境实查 `vte_pingfenmb` 的 `uk_vte_pingfenmb_dm` 唯一键是 `(tenantid,mubandm)`；QCTEST 与 VTEREAL 的 CAPRINI 码原先分属不同租户，归零后会冲突。`vte_pingfenxm` 还需检查 `(tenantid,pingfenmbid,xiangmudm)`。
- **正确做法**：先限定相关 VTE 表，回读 `pg_indexes`/`pg_constraint`、目标租户中的候选业务键和精确样本主键；用精确主键＋旧值条件执行 UPDATE。冲突需在授权范围内处理合成码：本次经总控批准将合成模板码改为 `QCTEST_CAPRINI`，保留名称中的 QCTEST 标识，真实字典与 DDL 不动；这个特批不等于今后可任意改业务码。
- **验收不止 UPDATE 行数**：确认关联依赖主键而非待改业务码；回读 pgjl→pgmb→pgxm 及模板/项目关联命中数和租户一致性、两组复合键零重复、样本主键集合与总数不变、非目标行及 VTEREAL 摘要不变，再复验调用方显示接口。模板改码与租户修正可能命中同一行，不得把两次 UPDATE 回显累加成两条已修复样本。
- 证据等级：两环境实库约束与变更前后回读、总控显式批准、真实登录后的 B23 显示接口复验；见上方同一回执 §1–2、§5。长期技能不保存患者标识、凭据或整行原始数据。

## W60 双端点与 enable_vte 授权链（2026-11-11 实证）

- **H12/F07 后端已落 qc-server（工作树，未提交）**：`app/api/v1/endpoints/vte_h12_f07.py`（`/vte-qc/metrics/h12` 只读 + `/vte-qc/f07/trigger` 写）＋ `services/vte_h12_metric_service.py`/`vte_f07_trigger_service.py`＋ `tests/vte_h12_f07_routes_test.py` 21 passed。鉴权与 E1–E3 同链 `require_vte_service`（角色门 + license `enable_vte`）。H12 是评估覆盖口径（`assessed_flag`，X10 冻结前 `indicatorDictVersion=X10-PRE-FREEZE`、`rate=None` 绝不写成 0%）；F07 走既有 `VteF07Producer` outbox，`operationId=uuid5(hospital|assessmentId|revision)` 服务端生成，同键异体→409，BFF `ffa27ec` 转发依赖这两个端点。
- **W60-DBA 已把 `df_zhushuju.gy_canshu enable_vte` 在 199 打开（`UPDATE 1`，回读 canshuzhi=1）**：授权链＝HIS 参数行（登记位，默认 0，启用属产品/商务签发）→ qc-ai `medqc.hospital_license.enable_vte`（真正消费侧）；两环境都开，门才真通。
- **152 网关真实业务端点验收仍 401**：`his-gateway` 先鉴权后路由（见 **dfhis-company-environment**「his-gateway 探针口径」），无合法测试会话时真实 POST 只能停在 401；W60-JAVA 回执把「部署/镜像成功」与「业务验收未达成」分开写，不因前者写后者。放行选项：合法测试账号／明示放行只读口令配置／给已登录 token。
- **G-B2 门表已写「迁移已执行、演练已绿；放行签字/发布回执仍待」**——执行范围扩大不改变完成播报判定；152 无 `medqc` 目标库使 K26 双环境回读缺一半，G-B3 仍不闭合。

## K26/K28 真实执行纪律（2026-11-11 W56 199 实做实证）

**场景**：把 K26 退役与 K28 规则语义复核从「契约/清单」推到 199 预发库真实执行（apply→rollback→re-apply、逐条 EXPLAIN），并判定 152 侧能做与不能做的部分。证据根 `artifacts/vte-w56-infra-20261111/`。

- **审计表只追加 ⇒ 任何「按审计回滚/取数」的查询必须显式取「每个实体最新一条」**：**错误做法**：rollback 按 `action + hospital_id + selection_sha256 + phase=retire` 查审计行后整体恢复。**实证后果**：apply→rollback→re-apply 后同一 `exec_config_id` 留下多批 retire 审计，114 条清单的 rollback 查询返回 **228 行**、与 manifest 行数不匹配 → rollback 直接拒绝（守卫正确挡住了，但脚本已不可重复用）。**正确做法**：查询改 `SELECT DISTINCT ON (exec_config_id) … ORDER BY exec_config_id, id DESC`（每个配置只取最新一条审计），修复后**实测第二轮 rollback 成功、再 apply 回目标态**，重复周期才可用。通用规则：审计/日志表只追加时，任何按审计反查实体的 SQL 都要带「每实体最新一条」去重，否则多轮执行后行数膨胀会误触守卫。
- **K26 199 已实做，152 无目标库（覆盖旧口径「K26 保持 ◐／152·199 双环境未做」）**：199 `medqc_preprod_20260830` 实测 dual-active **114→0**、52 条 active LLM JSON 与 118 条 active SQL **零变化**、114 行只关闭不删除（`NOT active AND effective_to IS NOT NULL`=114）、`vte_rule_change_audit` 带 `retire_legacy_json_v1` 行且带选择集 sha256、两轮真实 rollback 均能恢复 114 dual-active。白名单迁移 `add_vte_k26_audit_action_allowlist.postgres.sql` 必须**先执行**（`ck_vte_audit_action` 原本不含 `retire_legacy_json_v1`），执行后回读约束含新 action 且旧 action 全保留。
- **152 侧是「无目标库」不是「没跑成」**：授权的 152 PostgreSQL（192.168.1.154:5432/df_his）内 `medqc*`/`qc*` 数据库计数为 0、`medqc` schema 与 K26 两表都不存在 → qc-ai 库类操作在 152 无落点，**不得在 HIS `df_his` 里硬造 medqc 表**；只有 HIS 对象类操作（菜单/参数/视图 ACL）能在 152 落。回执按「无目标库 + 证据」写，不写成执行失败或跳过。
- **K28 语义门禁：合成数据不得授权临床改写（73 条继续冻结）**：199 `df_yiliaogl.vte_huanzhepgxm` 119 行**全部 QCTEST**（119/119 显式 QCTEST、非 QCTEST=0、单一模板实例与创建时间、仅关联 1 条评估记录）→ 只能证明**夹具**是「未选中也保存」全量落行，**不能证明真实 HIS 客户端**；门禁态 `UNVERIFIED_SYNTHETIC_ONLY_DO_NOT_REWRITE`，73 条 `NOT EXISTS(item)` miss 规则继续冻结，不得凭 QCTEST 造数定案或批量改版。
- **K28 工具与 EXPLAIN 姿势（`qc-server/scripts/vte_k28_miss_semantics.py`）**：`--dry-run` 只读出 73 条清单（config/rule/version/SQL sha/真实 bind 名，**不输出 SQL 正文**）；`--explain --rule-code <one>` 一次只解释一条；`--apply --rule-code <one>` 才做版本化。EXPLAIN 用 `EXPLAIN (FORMAT JSON)` **不带 ANALYZE**、置于 `SET TRANSACTION READ ONLY` 事务内，bind 参数取自持久化 `medqc.vte_patient_assessment`；**患者/就诊标识只参与绑定并做 sha 摘要（`sample_sha256`），不写入证据**。实测 4 条（VTE-BLM-10/BLS-14/BLS-19/OBS-01）全部 `transaction_read_only=true / explain_analyze=false / writes_performed=false`。
- **bind 参数扫描器必须自己逐字符扫**：朴素正则会把 `value::numeric`、`'文本'`、注释里的 `:name` 当成绑定参数（实测把 `numeric/text/space` 认成参数名）。扫描要忽略单双引号内内容、行/块注释与 `::type` cast。
- **未来首次 `--apply` 的临床证据门禁**：证据文件必须含 `{real_his_client_full_row_save_confirmed:true, synthetic_only:false, reviewed_by, reviewed_at, source_environment:"HIS199_PREPROD_REAL_CLIENT"}`——**QCTEST 来源一律拒绝**；新 SQL 必须显式含 `selected=0`；一次一条、禁批量 UPDATE，旧版 `is_active=false`+`effective_to`、新版本 `version_no=max+1`、写 `vte_rule_change_audit`，改前改后各跑一次 EXPLAIN（版本化纪律见上「规则 SQL patch 姿势」）。W56 **未执行**该写路径，首次使用前仍需专项演练与代码复核。

## 199 门户真实端点探针工作法（E 工位 2026-11-13 实证）

**场景**：要在 HIS 门户（199 库尔勒预发）上验证 VTE 工作台读接口「端点到底存不存在」，且不能写库。证据根 `artifacts/vte-dev-plan-20261109/wave2/E_PROBE_199_20261113.md`。

- **探针只能走门户 → 网关**：BFF/mic 的 NodePort（9015/9041）**本机不可达**（101、102 均连不上）→ 一律走门户 `192.168.199.101:8015` 的 nginx 转发到网关 `:9000`。网关先鉴权后路由，未带 token 一律 `70001 身份认证失败`（口径见 **dfhis-company-environment**「his-gateway 探针口径」）。
- **门户登录下拉里没有 VTE 应用 ≠ 权限没开通**：199 门户登录后 52 个应用里**没有 82**（`gy_yingyong 820102` 停用标志），但直跳 `/apps/82/` 仍能加载子应用。**正确做法**：复用已登录标签页直接跳应用路径取证，不要因为下拉里找不到就改判「未开通/无权限」。
- **陈旧前端 ≠ 端点不存在**：199 上的 VTE 前端是陈旧占位构建（自身零端点调用，runtime-config 的 apiBase 仍是陈旧值）。**会话头要从门户自身的 `/api/` 请求里捕获**（本次 16 项），不要指望子应用发请求；「应用自发请求 0 条」属预期，不能写成「前端没接通业务」或「会话无效」。
- **apiBase 未解析不得中止**：5 个候选前缀全 404 时，**错误做法**是直接判 `VTE_API_BASE_UNRESOLVED` 收工（本次 e7 就这样丢了一轮）；**正确做法**＝按声明口径的主前缀继续逐端点取证，再加**前缀扫描**（枚举同族前缀找活的），最后用**同前缀 `actuator/health` 对照组返回 200** 把 404 钉在「服务内无映射」上（本次 e8 完成判定表）。
- **逐端点判定表纪律**：每行记 HTTP 状态、`returnCode`、返回 rows 数、错误码、判定标签；判定用固定词表（EMPTY-OK / DATA-OK / BUSINESS-ERROR / ROUTE-ABSENT / BLOCKED_CREDENTIAL / CONTROL-OK）。404 归属判别（Spring 404 的 `path` 是否已剥服务名前缀 = 请求是否已到后端）见记忆 `his-actuator-packingtime-build-fingerprint`。
- **看门狗预算**：全局看门狗 9 分钟上限；**二次登录后的空转等待会把预算吃光**（本次 e6 死于 `GLOBAL_WATCHDOG`）→ 登录成功后立刻进入取证，别再重登、别在同一次运行里重复走门户。
- **跨环境证据必须标注来源**：引 152 的结果作参照时写明「**同源参照，非 199 域内直证**」，不许把 152 的 200 写成 199 的结论。
- **写安全自证**：用「不存在 id + 空 items + 省 requestId」构造请求，前后各取一次行数快照（vte_huanzhepgjl=3、pgmb=4、pgxm=122、jinji=0、yufangcs=2、pgsj=0 前后一致）＝**未写库已证**；不要用真实写操作来「验证接口存在」。
- **凭据**：登录口令取值纪律（脚本不得静默回落到已禁用的旧通用口令）见 **dfhis-company-environment**「脚本化登录的凭据回落陷阱」。

## 规则 SQL 全量核对（找租户/院区引用）：两处误判陷阱与取证口径（2026-11-13 实证）

**场景**：视图/ETL 语义改动后（就诊视图 hospital_id 由 tenantid 改成院区），要逐条核对库里 active 规则 SQL、指标 SQL、触发配置 SQL 是否还引用旧码域（`tenantid` 列、院区码字面量、硬编码医院码），并给出「需改几条」的结论。证据根 `artifacts/vte-dev-plan-20261109/wave2/RULE_SQL_HOSPITAL_AUDIT_199_20261113.md`。

- **错误做法 1（别名误取）**：用朴素正则从 SQL 正文里抽表别名，再核「`<alias>.hospital_id = :hospital_id`」谓词完备性——会把 SQL 关键字当别名，首轮**误报 77 条**，修正后为 0。**正确做法**：别名集合必须从 FROM/JOIN 子句解析（或人工确认的表→别名映射），再用该集合逐别名核谓词；解析不可靠的 SQL 单列人工核，不进自动计数。凡是用正则从 SQL 抽结构/字面量，先用一正一反两个样本自测扫描器（与上「bind 参数扫描器必须自己逐字符扫」同族）。
- **错误做法 2（字面量误判）**：用全文 token 扫描判「这条 SQL 引用了租户码 `'0'`」——`IN ('f','false','0','否','无','n','no')` 这类布尔取值列表里的 `'0'` 是假阳性。**正确做法**：全文扫描只用来**产生候选**，命中数不是结论数；每个命中都要看上下文再定性。
- **取证口径**：正文取 `qc_rule_exec_config.config_json->>'check_sql'`（LLM 轨正文在 `qc_rule_sys.llm_prompt_explanation`）；PG `length()` 是**字符长度**不是字节长度，多字节 SQL 按字符切分；**active 与 inactive 行都要扫**（防旧版本翻转回流）；直连前先 `SET qc.biz_domain='VTE'`（FORCE RLS，见上）。
- **两类都判「无需改」**：A 类＝**绑定参数注入**（SQL 里写 `hospital_id = :hospital_id`，值由执行服务按 actor/deployment 注入，不是字面量，改视图语义不影响）；B 类＝按 `:patient_id`/`:visit_id` 定位就诊读落地表，而该落地表本身**没有** hospital/tenant 列（单院部署由数据边界保证，不是「漏过滤」）。
- **交付纪律**：「0 处需改」本身就是可交付结论——不要为凑工作量做版本化 patch 或写 `vte_rule_change_audit`；确需改的才走「规则 SQL patch 姿势」（新 SQL 先真实参数 EXPLAIN、`version_no+1`、旧版 `is_active=false`、审计留痕）。

## E4 一键智能评估：单量表规则作用域与「不加多余校验」裁决（2026-11-15 实证）

**场景**：医生在一张评估量表上点「一键智能评估」，qc-ai 复用既有 SQL/LLM 规则逐条目给四态建议并实时算分。证据：qc-server `f617a996`（分支 `fix/vte-his-channel-role-h12-tz-20261115`）、BFF `df-bff-binglizk` 的 E4 转发端点（**现行路径以 RC 版为准，见本节末「端点/契约订正」**）。

- **一次请求只跑一张量表的规则**（用户裁决：不要一次性跑全部规则，规则少才快）：请求带 `scaleCode`，服务端按该量表条目的 `source_item_code` 过滤规则。实测 CAPRINI 37 条目→26 条规则、PADUA 11→8、HAS_BLED 3→0；这是速度的主开关，不是靠缓存。
- **四态映射不得把「说不准」降成「不勾」**：HIT→PRESENT、CLEAR→ABSENT、UNKNOWN/ERROR/UNAVAILABLE→UNKNOWN、NA→NA；`answer_policy.unknown_never_becomes_clear=true`。选项码从量表 `answer_options` 按 `answer_state` 取，不得硬编码（SURGERY_BLEEDING 用 CONFIRMED_YES/CONFIRMED_NO，其他量表用 PRESENT/ABSENT）。
- **`NO_RULE` 与 `RULE_NOT_RUN` 必须分开**：条目有规则但本次没执行（模型轨未启用/无生效配置）≠ 该条目没有规则。服务端用「库里有、本次没跑」的 `known_rule_codes` 区分；两者都落 UNKNOWN + needs_confirmation，但原因文案不同。
- **鉴权裁决（用户原话「以后也不要加多余的校验，什么鉴权都不用加……自己给自己添堵？？？」）**：E4 suggest/score **不挂** `require_vte_service`（角色门/license/医院一致性都不加），actor 从请求 payload 还原、缺头不拦；有一个路由测试专门固化「没有任何身份头也能通」。这是内网联调阶段的明确产品决定；数据契约仍 fail-closed（新鲜度回执/manifest 校验不过就不给建议，不让假数据通过）。
- **Pydantic v2 别名坑**：`validation_alias=AliasChoices(...)` 只影响反序列化，响应字段名由 `serialization_alias` 决定；要 camelCase 出参必须逐字段同时写 `validation_alias` 与 `serialization_alias`，否则请求能收 camel、响应却回 snake。`stats` 这类纯 Dict 子键不受模型别名影响。
- **新鲜度链**：调用方回执 → `build_freshness_receipt`（合约不满足抛 `VteFreshnessContractError`，fail-closed）→ `verify_freshness_receipt`；无回执且 `auto_refresh` 才由服务端 `refresh_visit(transport='external_views_v2')`（回退 legacy），再验一次；都失败就 `available=false` 并给原因，不返回建议。
- **E4 只合并正在进行的就诊补采（2026-11-22 第二轮独立复审，修复 `82cb676e`）**。自动评估后如有新增诊断，60 秒内再点智能评估仍需读取新材料。旧实现按 60 秒窗口复用已完成的 ETL 回执，复审中两次评估都读到旧快照并标为 `FRESH`。服务端自动补采时，同一服务实例、医院、就诊场景、患者及非空就诊 ID 相同的并发请求可以等待同一个正在执行的刷新。刷新完成后的下一次补采重新采集，每次评估分别复核回执。`qc-server/tests/vte_llm_batch_strategy_test.py` 用不同 `source_digest` 断言连续请求采集两次、加入新诊断后建议从 `CLEAR` 变为 `HIT`，并检验并发仅采集一次、完成后再请求触发新采集。依据为提交记录和回归用例源码回读。
- **BFF 契约**：`VteForwardService` 路径常量 `P_ASSESSMENTS="/vte-assessments"`，请求体由 BFF 从 HIS 上下文补 `hospitalId/patientId/visitId/encounterType`（门诊住院标志 2→inpatient，其余 outpatient），E4 用只读上下文（`contextFactory.require(..., write=false)`）。
- **端点/契约订正（2026-11-16，以 RC 为准）**：feature 侧并行的 `/lc-vte/assessments/suggest` + `/assessments/score` + camelCase 请求体已在 VTE 归集时整体撤销（撤销提交 `a3ecf6a`，见 `dfhis-vte-system`「VTE 需求仓库×分支拓扑」节），BFF 只保留 RC 版 `e0ba90f5`+`36944e5`：**`POST /lc-vte/assessment/suggest`（单数）、出站 20 个 key 全 snake_case（`request_id`/`scale_code`/`auto_refresh`/`refresh_timeout_seconds` 等）、`E4_SUGGEST_SOCKET_TIMEOUT_MS=240000`**。旧文档、外部调用方、按复数端点写的用例一律改为单数；qc-ai 侧若同时配了 `validation_alias`/`serialization_alias`，收 snake 回 snake，别按 camelCase 断言。
- **建议态统计口径（2026-11-16 152 端到端实测）**：LLM 规则「材料不足（`clear=false`、无命中）」归 **UNKNOWN**（进 `unknownCount`/待确认），`unavailableCount` 只统计调用超时/取消/上游不可用。健康 PASS 的指纹是 `unavailableCount=0 / errorCount=0 / suggestionStates 全为 CLEAR 或 UNKNOWN`。**首轮全部 LLM 规则一起 200s 超时是上游共享单槽拥塞，不是代码回归**——原样重试第二轮 32–70s 即返回（实测 11 条全 UNAVAILABLE@200000ms → 第二轮 10 UNKNOWN + 1 CLEAR）。试跑/E2E 脚本要允许「一轮重试」并如实记录第一轮计数，否则会把拥塞误判成链路失败。

### 「规则试跑命中、页面智能评估报 ValueError」先查就诊刷新，不是 SQL 条件（2026-11-22 152 只读定位）

场景：同一就诊规则试跑返回「年龄=66 命中」，工作台点「智能评估」却报 `ValueError`，第一反应都是年龄段条件写错。证据等级：152 qc-server 日志 + 补采任务回执 + 源码静态核对；**只读排查，未改代码、未发布**。

- **两条路径的数据前提不同**：规则试跑直接读当前 ETL 快照；页面 `POST /api/v1/vte-assessments/suggest`（E4）默认先补采本次就诊（`refresh_visit`），刷新失败即中止，**根本不会执行规则 SQL**。所以「试跑命中 + 页面报错」先归刷新侧，不要改区间条件。
- **判读顺序**：qc-server 日志找 `ETL_VISIT_REFRESH_UNAVAILABLE`（`his_qc_etl_sync.py` 约 73 行包装）→ 查该就诊补采任务（外部视图 `qri_external_*` 与 legacy 回退两条）状态与 `error` 原文。2026-11-22 实测两条均 error，原文 `medical_record_patient rejected 2 rows; reasons={"id:invalid_integer": 2}`。
- **根因样式（已定位未修）**：`medqc-etl/src/medqc_etl/mappings.py` 约 136 行把源视图的字符串 `doc_id` 映射到目标表自增 bigint 主键 `id`，约 144 行又在生成列白名单里显式允许写该列 → HIS 字符串文书 ID 进 bigint，两条校验失败，**整次就诊刷新回滚**。修法方向：`doc_id` 落字符串业务列、`id` 不再从 HIS 文书 ID 取值；同步改错误契约测试，用该就诊（159613）验证「补采→建议」闭环。
- **页面文案会吞掉原始原因**：`vte_assessment_suggest_service.py` 约 514 行把任意刷新异常折成「服务端刷新本次就诊数据失败（ValueError）」，不带 ETL 原因；排障必须回日志与补采任务表取原文，不要按页面提示猜。
- 外部就诊刷新车道、空源 no-op、overlay 双落点见 **qc-ai-199-preprod**（2026-11-07 / 11-05 节）。

## 交叉引用

发布/overlay/switch_containers/空源 no-op → **qc-ai-199-preprod**；VTE 防治指标看板授权单页嵌入、qiankun 双层路由与 Vue 3 `postMessage` `DataCloneError` 防坑 → **dfhis-vte-metrics-embed**；桌面客户端 → **qc-ai-desktop-client**；Word 需求附件自动编号读法 → **yunxiao-requirement-archiver**；工位5 只读审查/收工对账/完成宣称红线/派单格式 → **qc-ai-vte-review-station**；HIS 门户脚本化登录的凭据回落 → **dfhis-company-environment**。
