---
name: qc-ai-evidence-fidelity
description: qc-ai 病案质控证据链完整性与原生语义保真口径（2026-10-26 qc-evidence 发布多轮返工提炼）。设计、修改、评审或排障 qc-server/medqc-etl 的质控证据抽取与消费、质控问题原文定位时使用：reviewed source facts、临界值/诊断/手术证据、门诊勾选框、共享绑定义书、签名与提交时钟、LLM 质控漏项重试、ETL-only 规则集成与本地规则目录、external_views_v2 透传视图与队列别名、elementCode/Name/Path 锚点解析与 qc-problem-locate IPC；也覆盖病历生成 HIS 模板字段语义契约（字段 code 随机不可信、按 display_name 映射临床语义、legacy 现病史_出院变体、字段回填）。触发词：质控证据、证据不完整、布尔推断、原生语义、时钟精度、勾选框、绑定义书、规则目录重复、qri_external、缺证零行、定位原文、问题定位、锚点、elementCode、qc-problem-locate、历史问题 title-only 定位、住院 df-web-zhuyuanysz 定位线、savedNavigation、已保存文书导航、patient bridge、患者桥、moBanLx、文书类型码、outpatient_record、LOCATE_DOCUMENT_MISMATCH、定位选不中文书、病历生成、模板字段语义、字段回填、现病史_出院、合同无效、整单被拒、validateAssessments、等了半天没有结果、首页字段扣分、BFF 验收。本技能为**完整口径**；定位 IPC 契约（`qc.evidence.locate.local` / `qc-problem-locate`）速查见 `qc-ai-evidence-locator`。
---

# qc-ai 质控证据链完整性与原生语义保真

2026-10-26 qc-evidence 完整性发布提炼（同日 18 个 commit，critical-value 与门诊文书证据各返工 4 轮以上）。反复出现的模式：证据在抽取层被截断、过滤、布尔化或丢精度 → 验收发现质控结论与 HIS 实际不符 → 修复方向都是「完整保留原生值」。下次新增证据 family、新规则或改 reviewed source 链路时，先按本口径自检。

## 证据抽取口径：搬运而不判断

1. **不布尔化状态**：（错误）把临界值处理状态、诊断标志折叠成 true/false 或「已处理/未处理」二元；（正确）按原枚举透出并解释语义，未知值原样传给规则层。实证提交：explain native critical-value handling states without boolean inference、preserve native diagnosis question-mark flag semantics。
2. **不推断未发生**：零行/缺文书 ≠ 事件未发生。family 缺证标 unavailable；查到为空就记录为空（代码口径 "zero rows remain recorded zero"），区分「查到为空」与「没查到」；空留观不推断未发生，recorded-row 域不等于真实世界完整性。
3. **保留时钟精度**：源时间戳微秒精度与原生秒级证据并存，不做归一化丢弃（retain source clock precision alongside native second-level evidence）。
4. **选中与未选中都是证据**：legacy XML 勾选框只取已勾选会漏判，未勾选状态同样保留（preserve selected and unselected legacy XML checkbox facts）。
5. **完整对象 + 全部分发**：文书对象要完整 body 不截断；每条已审核的原始绑定义书都要分发到规则评估，共享门诊文书不能漏（include shared outpatient documents and exact file bodies、dispatch every reviewed original bound document to rule evaluation）。
6. **对齐 native query 语义**：ETL「有效记录」口径必须与 HIS 原生查询一致，不自创过滤或状态排除（align active critical records with native query semantics）。

## 规则与模型调用

- LLM 质控输出漏项：**原预算内逐条重试缺失项**，不整体重跑（retry omitted model items individually within original budget）。
- 本地规则捕获须与 legacy runtime catalog 合并去重，不能整套复制造成规则重复评估（capture complete local rules without duplicating legacy runtime catalog）。
- 同操作员的规则审查必须显式授权并审计（audit explicitly authorized same-operator rule review）。

## 合同与协议底线

细节以 repo `medqc-etl/docs/reviewed-external-views.md` 为单一来源，此处只列红线：

- external_views_v2 透传视图：不允许过滤/JOIN/聚合/状态排除，无效/撤销记录也保留；缺视图→该 family 标 unavailable，不回退旧表、不把缺证当零行；`pg_get_viewdef` 与登记 SELECT 逐字比对，`pg_rewrite/pg_depend` 依赖必须只含登记原表，带引号标识符不做大小写归一化。
- 队列别名协议隔离：新模式任务用 `qri_external_*` 别名；旧 transport 收到别名立即终态拒绝（`EXTERNAL_VIEW_TRANSPORT_REQUIRED`），不许先跑旧原表读取再等 Node 报错。
- **视图列合同顺序敏感**：每次快照前用 live view 的列名列表与登记列表逐位比对，列名集合或顺序变化即让该 family `unavailable`，reasonCode `EXTERNAL_SOURCE_VIEW_COLUMNS_CHANGED`（`medqc-etl/src/medqc_etl/reviewed_external_views.py`）。这不是缺证或数据问题，也不要改 ETL 放宽校验；应把节点视图与 ETL 对齐到同一代登记定义（以视图包登记列/ETL 期望列为准）后再复验。活链路验收同时断言 scene1/2 family `available`、`modelCalls=0`、`formalScoreWrites=0`（2026-10-27 199 r5→r6 实证）。
- `sourceObservationClocks` 只证明 observedAt 与数据库时区同源，不冒充未执行的 family 元数据查询证据；本地测试通过 ≠ 现场建视图/授权/env 切换已完成。

## MinIO 正文回读与 H5 原文锚点（2026-10-27 用户纠正）

- HIS/MinIO 源端配置统一由 Web 的 ETL 设置维护，worker 每轮刷新；只给页面加字段而 worker 仍固定读 `ETL_MINIO_*` 不算完成。新凭据使用独立 `ETL_RUNTIME_CONFIG_KEY` 加密保存，API 不回显，旧环境变量仅作兼容回退，不复用 JWT。
- 下载 XML/RTF 后必须按 HIS 原生 `document_text` 合同校验并生成规范文本投影；畸形或不支持的格式 fail closed，不能把去标签后的残缺正文当完整成功。
- `original_content` / `emr_content` 始终保留原始文件，不用规范文本覆盖。规范文本供模型阅读，原文供证据回查和 H5 定位；`doc_id`、元素 `code/name`、嵌套结构和原文摘要都是后续锚点合同。验收须真实覆盖 RTF、legacy `<doc><node>`、原生 `xTextDocument`、输入域、勾选状态和元素 ID 保留。
- 门诊即时质控的 `emr_content` 是清洗后的纯文本，不含 XML，后端不能从它还原原生元素 ID。桌面端必须把当前编辑器模板字段的原生 `code/display_name/path/text` 作为白名单 `element_anchors` 随请求提交，后端优先按这些锚点返回 `elementCode/Name/Path`；空栏目也必须保留，否则“体格检查为空”永远只能全文匹配失败。验收要同时核对最新 API 响应锚点非空、实际运行 App 的 asar 含透传代码，不能只看重新发起了质控。
- **`DFNODE_*` 是结构化回填生成的节点路径编号，不是原生元素 CODE**（2026-10-27 用户以 `DFNODE_2` 与 `XIANBINGSHI` 对照纠正）。`dfaiStructuredWriteback.describe()` 必须另保留 `native_code=node.info.code`，回填仍用 `code=DFNODE_*`；质控请求、桥接白名单归一和实时快照 ACK 全程透传 `native_code`，定位优先 `findInputFieldByCode(native_code)`。不得再把 `DFNODE_*` 当编辑器 CODE，也不要用名称/正文猜测替代原生 CODE。
- 首次打开患者或病历质控 Tab 时，历史问题通常没有锚点，必须能直接定位，不要求先重新质控。`QcWorkspace`/详情页把 `problemTitle` 经 IPC 和 `dfaiHisQcPageTools` 传到定位器，`readDfaiCurrentQcDraft` 同时提供当前模板 `fields`；定位器按标题与当前实际字段名唯一解析原生 CODE，再按编辑器区间选中。目标分支没有结构化回填底座时，只移植可消费的定位改动，不强加孤立 `dfaiStructuredWriteback.js`。
- 不逐字段枚举定位映射：即时链按问题标题与当次文书全量实际 `elementName` 动态匹配，重名则拒绝选择；历史语义差异只能作兜底。手工/批量链按证据原文在全量 XML anchors 中找最小区间，不能用主诉/体格检查等固定清单限制其他模板。动态 EMR 字段优先用 `emrFields.contentInterval`，名称搜索只作兼容回退且必须唯一，重名仍失败，不自动选第一处。定位结果在窄窗口用右下角浮动通知，不能只放列表顶部。
- 响应锚点非空仍可能到页面变成空值：桌面端 `mapOutpatientProblemToIssueShape()` 必须同时透传 `elementCode/Name/Path`；HIS 注册包装也必须传锚点：`dfaiElectronAgentTools` 应是 `(ctx,evidence,current,anchor)=>locateQcEditorEvidence(current,evidence,anchor)`。逐段核响应→mapper→IPC→HIS 定位器，并覆盖 `DFNODE_2→XIANBINGSHI`、无锚点历史问题、真实注册链，不能只测 schema 或定位函数本体。
- **原生 CODE/定位修复的交付面是「多端 + 三条 HIS 线」**：qc-ai 桌面端（`dfaiStructuredWriteback` 的 `native_code` 透传、`problems.ts`/`main.js` 映射）、qc-server 锚点解析、HIS 门诊医生站 `df-web-menzhenysz`（定位器/桥接白名单）必须同批改；HIS 侧同一提交需分别从 `release_2.15.3_250515`（15.3）、`release_2.15.3_SP20_261013`（SP20）、`RC_2.16.1_250514`（16.1）拉分支 cherry-pick，漏一条线的医院仍会「定位原文」失效。只验 API 锚点、桌面端 asar 或单线构建都不等于 HIS 页面可用。住院线 `df-web-zhuyuanysz` 同构落地（2026-10-27 b21febb7/be7ace4d）：定位器与页面工具在 `src/pages/bingRenTabs/bingLiWenShu/services/`（`dfaiQcEvidenceLocator.js`、`dfaiHisQcPageTools.js`），`dfaiSavedQcNavigation.js`+`dfaiQcSavedEvidenceGuard.js` 与门诊 `menZhenBl/services/` 是**同源双副本，改一处必须同步另一处**；按现场在用版本线（rc16/release15/sp20 等）分别拉分支移植，发布证据归档 `artifacts/inpatient-evidence-navigation-20261027/`（含 rollback1857 基线对照）。
- 锚点发布的终态验收是活链路：真实 HIS 门诊患者页（如 199 :8015 门诊医生站）打开病历并发起质控后，经 CDP 11337 连到运行中助手窗口点「定位原文」，断言页面出现「定位成功」并留前后截图（配方见 [[qc-ai-desktop-client]] CDP 节）；程序化变体（2026-10-27 住院实证 `verify-inpatient-live.cjs`，比点按钮更可自动化）：`chromium.connectOverCDP` 连运行中助手的调试端口，按页面 URL 含 `index.html` 找 assistant 页，`assistant.evaluate(v => window.qcDesktop.invoke('qc-problem-locate', v), payload)` 直驱 IPC；HIS 侧另起 headless Chrome（channel 'chrome'）并 `addInitScript` 置 `window.chrome.isDfHisLauncherStart = false`（否则 HIS 按 Electron 启动器走别的分支），登录 199 :8015 → 选病区医生站 → `/apps/10/zyBingRenLb` → 测试住院科室 → 双击患者，first/current/cross 三连断言 `located===true` 并全程截图；API 响应锚点非空、asar 含透传都只是中间证据，不等于定位可用。5188 发布还需实际上传 ZIP 二进制；只 `startUpload/completeUpload` 会构建报 `NoSuchFileException`，必须读取版本日志确认后再构建部署。多分支连续构建/打包时必须切回目标分支并核对 `dist/config.json.commit` 与线上 `/apps/04/config.json`，部署状态 2 不能掩盖打错版本线的制品。

### 2026-11-11 文件回读：按文书隔离失败，身份门禁变体未部署

- **场景**：当前 manifest 中文件型文书正文为空，需要从 MinIO 补齐；曾形成“对象正文不含患者姓名/住院号就改用同文书类型内联正文”的候选实现。
- **错误做法（候选实现，未部署）**：把正文包含患者姓名或 `case_no` 当身份校验，对象读取失败时从 `ws_binglijlnr` 取同类型最新内联正文，或用 `<html>/<div>/<table>` 字符串识别模板并改读对象。该变体只留存在 `artifacts/his-qc-coverage-20261111/file_readback.undeployed-identity-gate.py.bak`，不在当前 `file_readback.py`；此处不推断撤回原因，若要恢复必须先重新评审文书归属与身份口径。
- **正确做法**：只按当前 manifest 的精确 `doc_id` 和已登记对象元数据回读，只填 `coalesce(content,'')=''` 的目标行，UPDATE 继续带同一空值守卫。单份文书缺元数据、读取/解码/正文抽取失败时记录该文书 `unavailable` + `reasonCode` 后继续，已恢复的其他正文照常提交，不能因一份不可读回滚整次就诊；回执保留不可用原因。回归：`medqc-etl/tests/test_file_readback.py::test_one_unreadable_document_does_not_discard_the_visit_other_bodies`。

## 问题定位：锚点解析契约与桌面端定位 IPC（2026-10-27）

定位链的实现与回归在 `document_text.py` 的 `element_anchors/resolve_element_anchor/resolve_problem_element_anchor`（qc-server 与 medqc-etl **各有一份同源副本，改一处必须同步另一处**）、`outpatient_qc.py` 的 `_attach_problem_element_anchors`、桌面端 `problems.ts` 与 `main.js` 的 `qc-problem-locate` 处理器。五条原则：

- **空锚点是合法结论，不是失败**。RTF/纯文本/XML 解析失败 → `element_anchors` 返回 `[]`；evidence 为空、或最短文本候选出现同长度并列 → `{}`；问题标题匹配到重名 elementName → `{}`；未知栏目 → `{}`。任何一步都不得退化成「取第一处/最相似处」，只能是空锚点后回退全文匹配。
- **标题驱动 + 白名单别名**。问题锚点按「问题标题包含 elementName」匹配、最长名优先；只对「现病史/病史」「处理意见/诊疗意见」做别名兜底，且必须唯一命中。自定义模板字段按 elementName 直接命中，不需要固定字段枚举（实证：现病史原生 CODE=`XIANBINGSHI`、`ZHILIAOJH`=诊疗意见、`CUSTOM_ALLERGY_DETAIL` 均能解析）。
- **原文引用逐字保真**。`locateEvidence()` 保留原始空白（HIS 按编辑器真实文本区间精确匹配，折叠空白即找不到）；超过 `MAX_LOCATE_EVIDENCE_LENGTH=2000` 整条丢弃、不截断（半句话会定位到错误位置）；`LLM分析-…`/`LLM综合分析-…` 是历史落库占位符，不能当证据。**历史问题无证据走 title-only 定位**（2026-10-27 be7ace4d 返工：首轮实现把无证据一律拒绝，历史问题既打不开定位也没入口）：证据为空但 `recordId`+`problemTitle` 齐备即合法派发，两者皆无才 `HIS_QC_EVIDENCE_INVALID`，超 2000 仍整条拒绝；主列表 `canLocateProblem` 同步放开（evidence 合法或 recordId+标题齐备），详情窗口「查看定位」按钮仍要求 evidenceText。回归：`test/qc_problem_locate_handler.test.js`「历史问题无证据时可按文书身份和问题标题定位」。
- **IPC 只读、固定工具、代际隔离**。`qc-problem-locate` 只派发 `qc.evidence.locate.local`（contract `his-qc-local-locate.v1`，超时 12s），渲染层不能自定义工具名或传文档正文；证据空且无 recordId+problemTitle、或超 2000 → `HIS_QC_EVIDENCE_INVALID`；详情窗口必须带打开时的 `contextEpoch`，缺失或过期 → `STALE_PATIENT_CONTEXT`，换患者后晚到的旧响应不得写入新页面；旧 HIS 页面无该工具 → `TOOL_NOT_ADVERTISED` 并提示升级，不假装成功。
- **评分结果锚点复用同一解析器，且不是校验门禁**。LLM 原始文书评分行（`his_qc_original_document_score._reference_entry`）在逐字原句通过 `reference_anchor_not_in_source / reference_anchor_ambiguous / reference_anchor_mismatch` 校验后，由服务端对同一不可变文书调用 `resolve_element_anchor(source, primary)` 附加 `elementCode/Name/Path`；模型只给原句，不自报元素 CODE。解析为空（RTF/纯文本/同长度并列）时保留空锚点，评分行照常成立——锚点只服务 HIS 定位，不能用「无锚点」拒收合法证据。回归：`qc-server/tests/document_text_anchor_test.py` 的 `_reference_entry` 用例。
- **已保存文书导航必须过守卫链，不得伪造凭证**。HIS 侧 `dfaiSavedQcNavigation` + `dfaiQcSavedEvidenceGuard`（门诊/住院两仓同源副本）：未保存或状态未知的编辑器 → `HIS_QC_UNSAVED_EDITOR` 全挡；打开途中 encounter 任一 scope 字段变化、实际加载的 recordId/template 与目标不符、外来 proof → `HIS_QC_SOURCE_CHANGED`；客户端克隆评分或非 `document_text` 材料 → `HIS_QC_EVIDENCE_NOT_VERIFIED`，不得开记录；超时 `HIS_QC_NAVIGATION_TIMEOUT` 不回落缓存正文，在途围栏 `HIS_QC_NAVIGATION_BUSY` 保持到原生加载真正完成。本地历史行可用 `requireVerifiedTask:false` 复用同一守卫（sourceKind 仅 saved），title-only 定位也只在这条通道合法；严格已验证任务仍要求证据。回归：两仓 `tests/hisQc/savedNavigation.test.js`。

文书归属校验遵循「能确定才拒绝」：门诊/急诊与住院类名互斥、数字 `recordId` 不同才报 `HIS_QC_LOCATE_DOCUMENT_MISMATCH`（带当前/应有文书名）；`病历文书/其他文书/历史质控问题/质控问题/其他` 及别名差异属不确定，交给 HIS 原文匹配，不提前挡。回归入口：`qc-server/tests/document_text_anchor_test.py`、`outpatient_problem_anchor_test.py`、`qc-ai/code-qc-client-vue3/test/qc_problem_locate_{behavior.vitest.ts,handler.test.js,wiring.test.js}`。

## 定位导航的文书身份与患者 bridge 路由（2026-10-27/28 同链返工 4 轮）

2026-10-27~28 住院定位链连修 4 轮（810f2a6c → 210560ec → d6002bed → 88e57aad），两条教训与「DFNODE_* 不是原生 CODE」同族，但发生在**文书级与通道级**，元素级规则覆盖不到：

- **文书身份用 HIS 原生类型码，不自造标识**。（错误）QC 导航/选中目标文书行时用 sourceDomain、文书名或自造类别枚举去匹配 HIS 文书列表 → 匹配不上或选错文书。（正确）`documentTypeCode` 直接承载 HIS 原生码：住院 = 模板类型码 `moBanLx`（兜底 `fuleiMBLX`），门诊已保存文书 = `outpatient_record:<bingLiLbId>`，门诊草稿 = `outpatient_record`；target 契约 `his-qc-evidence-target.v1` 的 `recordId/documentTypeCode/templateId` 必须与页面实际选中行逐字段比对（HIS 侧 `dfaiHisQcPageTools`/`dfaiQcDocumentEvidence`），不符即拒，不许按名称模糊放行。改口径时 HIS 侧与桌面端/服务端的契约测试必须同批对齐（88e57aad test: align QC locator document type contract），只改一侧测试仍绿不等于链路正确。
- **定位必须挂在当前患者 bridge 会话上，不得旁路**。patient bridge 是 HIS 页连本机 Electron 助手的会话通道（住院 `dfaiElectronInpatientPatientBridge`，channel `inpatient_agent`，session_id+channel_token 注册并轮询 agent tools；registrationKey 按 encounter 判定，换患者 detach+close——旧会话 close 被 409 拒是正确防串患者；poll 失败指数退避重试、presence 恢复重连）。（错误）定位链路绕开 bridge 自建旁路，或 bridge 断开后定位不重连 → 助手找不到当前患者的页面工具，定位无从派发或打到旧患者。（正确）QC locator 复用同一 bridge 会话派发定位/导航（门诊 210560ec reconnect、住院 d6002bed route through patient bridge 同构），不单独开会话。排查「定位没反应/选错患者」时先确认 bridge 在线与 sessionId 归属，再查锚点解析。

契约速查版（his-qc-local-locate.v1 六条要点、文书身份取值、错误码表）见 [qc-ai-evidence-locator](../qc-ai-evidence-locator/SKILL.md)；两技能同链维护，改定位契约须两处同步。

## 门诊即时质控的文书编码来源（2026-10-29）

- **原生编码在 `moBanXx.moBanLx`，不是 `bingLiMbObj`**。HIS `getCurrentTemplate` 必须把该值透传为 `document_type_code`，桌面端将其作为 `doc_type`；`doc_type_name` 只承载模板名称。错误做法包括把 `门诊病历(复诊)` 名称当编码，以及从 `bingLiMbObj.mobanlx` 取一个不存在的字段，二者都会使严格映射失败或空值。
- ETL 已同步 `MenZhenBL / MZBL1 / RCBC` 等原生编码时，只在「病历文书配置」关联标准“门诊病历”，不新增中文别名。验收必须同时核对真实桥快照的 `document_type_code` 和客户端实际质控结果；仅配置映射或 Jenkins 成功不能证明链路已通。199 实证：桥快照为 `MenZhenBL`，真实分析匹配 45 条规则，客户端不再显示“未进行文书类型映射”。15.3/SP20/16.1 三线同步修改与回归。

## 病历生成：HIS 模板字段语义契约（2026-10-28）

桌面端把 HIS 当前文书动态模板字段传给 qc-server 生成病历并回填（`medical_record_generation_service._build_his_template_fields_block` 注入 → `app/services/his_template_semantic_contract.py` 解析）。与「DFNODE_* 不是原生 CODE」「文书身份用 moBanLx」同族的第三条教训——**语义锚点用 HIS 原生可见文本，不用自造或随机的内部标识**：

- **字段 code/模板 ID 不能当语义锚点**。（错误）按字段 code 或模板 ID 映射临床含义——各院模板字段的 code 是随机值（RANDOM-9 之类）、模板 ID 漂移，换院即失效。（正确）按 `display_name`（兜底 `name`）文本映射到五个临床语义角色：入院情况/现病史、诊疗经过、出院情况、手术内容、病理诊断；display_name 与内部 name 冲突时以 display_name 为准。输出块保留原字段名不改写（回填靠「【字段名】：」逐段匹配），语义只写进指令。
- **出院记录存在 legacy 三字段变体**：模板仅有 `现病史_出院`（=入院情况）、`手术内容`、`病理诊断` 三个字段时，后两者实际承载诊疗经过与出院情况——仅当缺显式目标字段且该字段唯一时才改映射；模板已有显式「诊疗经过/出院情况」、出现重复字段或其他文书类型时一律按字面语义，重名拒绝不做猜测（不自动选第一处）。
- **语义指令同时写清边界**：入院情况不并入入院后内容；诊疗经过不因未手术而留空填「无」；无手术/病理依据的字段留空不编造；「签字/签名」字段一律留空由医师本人签。
- 回归：`qc-server/tests/his_template_semantic_contract_test.py`、`medical_record_generation_his_template_fields_test.py`（legacy 回填仍保留原字段码）。

## 排障提示

### 检查与检验报告对比的空结果（2026-10-29）

- 报告数量、带正文或结果的数量、可比较数量须区分。检查按钮须与实际对比共用项目、方式、部位匹配规则；检验按钮须排除无结果申请，不凭申请总数宣称可比较。
- 无同类复查时保留原检查正文与详情入口；检验仅一份时保留其结果值。重复项目或异常筛选为空须说明具体条件，并提供查看全部结果入口；不能说成没有报告或已成功对比0项。缺失项目身份不得合并，不同单位和标本不得混为同一趋势，数值0不是缺失。
- 回归须经工具注册表验证归一化动作（原始tool转换为tool_name）、详情入口、患者隔离，并通过Web代理调用实际聊天接口。仅测原始工具字典不足。
- 实证：qc-ai `artifacts/report-comparison-fix-20261029/`，4份不同项目检查报告都有正文；按钮按总数生成、实际对比过滤为空是已确认原因。127项本地回归、3199候选与运行环境检查/检验链路、聊天接口HTTP200通过。

- 验收反馈「质控结果与 HIS 不一致」时，先按上面 6 条逐项核对证据抽取面，再怀疑规则逻辑；本轮 10+ 轮 fix 中多数根因在证据被过滤/推断，而非规则本身。
- 199 预发发布、overlay 与 smoke 归因见 [[qc-ai-199-preprod]]（其「2026-10-26 原始精度」小节记录了同轮 clock overlay 因 copy2 mtime 引发的发布返工，属发布侧、不在此重复）。

关联：通用证据纪律（证据分级、失败处理、边界声明）见 his-evidence-prompt-guide；本技能是其「先取证再下结论」在 qc-ai 证据链上的领域落地。

## 2026-10-29 批量快照 Decimal 与旧文书正文文件

- ETL 配置解析刻意以 Decimal 保留评分精度；批次 JSON 快照入库前须仅把有限 Decimal 按 `str` 精确编码（包括尾零与指数），并验证存储前后 `configurationDigest` / `source_digest` 一致。不得转 float，也不得用不加类型限制的 `default=str` 吞掉其他无效对象。回归覆盖高精度、尾零、指数、重复提交和 claim 回读；NaN/Infinity/非 JSON 对象拒绝。
- 住院存储元数据接口不能只关联 `wenjianid_xml`：旧文书可能只有 `wenjianid_nr`。以 XML 优先、正文文件为 null/空值兜底，保持视图列序/类型、有效文书及文件标志口径不变，不猜对象路径、不扩 ETL 源账号权限。199 实证15份漏读文书均有正文文件指针，修复后该就诊30份对象（16 XML、14 RTF）均可完整解析。
- `<node checked="false"><node ...>...</node></node>` 是实际保存形态。保留“未选中模板备选、不是患者事实”的标记并包围整个子树，递归保留子字段和 tail；不能因存在子节点拒绝整篇文书，也不能删去未选中语义。未知 checked 值及未知标签继续拒绝。ETL 与 qc-server 解析器源文件必须逐字节一致。
- 证据：qc-ai master `e03fa63`、`aba0ae4`；源视图增量迁移 `medqc-etl/migrations/20261029_inpatient_document_body_object.source.postgres.sql`；`artifacts/batch-submit-decimal-20261029/`。
- 生产者/消费者字段集合必须联测：文件回读现已发布 `documentFormat`、`normalizedTextChars`、`normalizedTextDigest`；消费端不能仍按旧对象行字段集合拒绝所有成功回执。只接受完整旧集合或完整新集合；新集合必须用同一原文重新解析，逐项核格式、长度类型与数值、SHA256，部分新增字段/未知字段/篡改均拒绝。新增测试直接调用实际 ETL `enrich_document_contents` 生成回执后消费，不能全依赖需要环境变量而默认跳过的 golden fixture。实证修复 `700c9fe3`，真实就诊回执从 `DOCUMENT_PROCESSING_UNVERIFIABLE` 恢复为 snapshotReady 19；154项后端回归通过。
- 完整质控结果不再适用旧摘要级 1 MiB 上限：153原项目、多文书引文和完整规则计划会在模型全跑完后触发 `task_complete_result_limit`。保持有限容量并统一三层：完整结果8 MiB、含请求与ETL回执的加密明文封装32 MiB、Fernet密文48 MiB；不截断原文证据、不仅改写入端而遗漏解密读取端。正向回归覆盖超过旧上限的原文完整入库/加密往返，反向回归按新边界继续拒绝；同时断言结果+请求+16MiB ETL快照小于封装边界、封装经Fernet膨胀仍低于密文边界。实证 `c5394961`，227项后端测试通过。
- 对批量质控修复的“完成”必须覆盖：原表单提交→ETL全部材料与生产回执核验→模型执行→完整结果落库/加密缓存→任务终态→页面打开结果。下拉可选或接口202不能替代整链路验收；仅测小结果会漏掉最终大结果保存失败。临时暂停全量同步等维护设置在验证后必须恢复并回读。

- 本轮完整验收终态：批次406c26324e0148e2b3486cc1afab1502 completed、1 succeeded/0 failed，153原项目；完整结果1148927字节确实超过旧1MiB，已加密保存并回读核摘要/推理证书/当前引擎版本，统计投影done；页面结果可打开。结果partial为待人工核对，与批次执行失败必须区分；全量同步维护开关已恢复true并回读。证据 `artifacts/batch-submit-decimal-20261029/runtime/batch-verification-final.json`。


## 2026-10-29 模板空输入域与模型非缺陷结论准入

- 用户要求统一排查，不能让模板结构导致质控误报。真实门诊15:02审计prompt含“；；”，HIS可见两分号间有“工作性质描述”占位；父域getText删空控件后才形成重复标点。日志正文已脱敏，不能据脱敏日志“没有该字串”判断输入原文。
- 门诊即时QC用原生structure_template节点图建立只读模型投影；原fields.text与定位锚点不改。嵌套空域保留显式边界，空域标签只留元数据，不进入临床叙述，防模型把模板有该字段等同于必填。首次修复将空域名称写进标记后，又诱发“工作性质缺失”误报，已改为匿名结构标记。
- 每个父域按子节点当前值重建的raw须与父域原text等价；缺子节点、循环、重复归属、陈旧结构、超长内容都停止分析，不能退旧缓存或截断后宣称完整。真实书写的连续标点保留，不做全局分号合并；allowed_values备选项不作患者事实。不得将DFNODE结构路径当原生元素CODE。
- 模型把Pass/Unknown/Not Applicable放进problems数组的情况已真实复现；不能只按数组位置赋扣分值。outpatient_qc_review校验显式中英判定、互相矛盾的结论、规则说明冒充病例观察、无可信出处的标点引用、只凭嵌套空域推断整段遗漏。明确通过/不适用不入缺陷，未知/矛盾项待核对不扣分；待核对存在时不自动覆盖历史问题状态，原始模型审计照留。客户端展示明确问题数及待核对提示，不把未知当全通过。
- 证据：master至8c23f3c3（已推gitlab/master），artifacts/outpatient-qc-source-fidelity-20261029/；投影14项、准入19项、后台历史状态保护1项；本机v0.1_261029.5干净来源9e123fb2、签名校验通过（本地ad-hoc，非公开分发）。服务端仅门诊入口/准入模块overlay，保留其他模块与回滚。本次不宣称全部临床判断医学正确。
- 用户随后讨论“语音病历生成时接入同规则，避免再点质控”：当前generate_from_asr尚未调用QC，只处理生成/JSON/模板结构。建议后续服务端同规则生成约束+自动独立复检，有依据的文字修正可自动，缺失病史/未做查体必须提示追问或待补，不能为了通过规则编造阴性事实。此项尚属方案，勿误报已实现；结果复用绑定患者/就诊、文书内容与规则版本，医生修改后重新校验。


## 2026-10-29 文书提示词逐份审核与门诊配置生效

- AI病历生成配置须按文书职责、事件阶段、时序、可用事实和输出协议逐份审；入院/出院、术前/术中/术后、交班/接班、死亡记录/死亡讨论、知情同意、护理与量表不能共用一份通用任务。未知类型不猜用途，页眉不生成临床正文。不把“较新且已签署”当作跨事件冲突的统一裁决，也不把医嘱/申请写成执行。
- 当前133份已审，默认资料在record_prompt_profiles；后续smart-match只对新模板按类型生成默认提示词，不在启动或匹配时覆盖既有人工配置。当前未知ymzy/测试保守处理；11份门急诊来源仍挂住院表，提示词更新不等于来源已适配。
- 门诊语音generate-from-asr原先不读该页。现按部署医院读取唯一启用“门诊病历”配置；停用、歧义或不完整返回配置错误，保留固定JSON/当前HIS字段/事实底线。只复用提示词，不把误挂的住院来源带入语音；source_data/patient_data/patient_context只引用该次既有材料，不重复拼接事实全文。其他门急诊数据生成要另做visit_id取数合同，不能只换表名。
- 批量改配置先冻结完整前像（含节点、来源、状态和科室），锁定并逐行CAS，任一变化整批拒绝。只改提示词/变量说明与递增版本；发布后恢复也递增版本。显式review_record_prompts.py默认dry-run，--apply才写；保留初始、每轮计划、应用结果及after。隔离PG验证冲突、半途失败回滚、幂等和发布后恢复，不拿生产库做测试DDL。
- 提示词不能硬保证无Markdown或元占位。合成样例确实复现了[空]/[待补]；只在新AI草稿字段按整值归一[空]/[留空]/[待补]为空，原始模型审计、源文书、临床0值/否认/未查、句中词语及结构token不变。canonicalize_template_field_values为通用HIS字段出口，语音标准JSON也走同一纯函数；不要对document_text或编辑器原文做全局清洗。
- 证据：master f3cc8b55，artifacts/record-prompt-audit-20261029/；166项基线及PG恢复/变量兼容/结构回填等分阶段验证，不能把重复子集简单相加。133条API回读一致，8模块与源匹配，本轮没有自动QC模型调用、没有患者病历写入，不声称133类真实病例均已医学验收。

患者文书Tab覆盖医嘱页的导航归属与缓存激活守卫，见 [qc-ai-evidence-locator](../qc-ai-evidence-locator/SKILL.md)「患者文书 Tab 导航归主壳」（2026-10-29）；只改子应用菜单镜像不能完成主壳导航。

## 2026-11-08 HIS AI 质控「合同无效」：BFF 验收全有或全无（4+ 轮返工）

- **症状**：用户点「AI 质控」等约 20 分钟后页面显示「原质控后台任务身份、完整结果或进度合同无效」/没有结果。qc-server 侧其实跑完且有结果——被 BFF 整单拒收，不是模型或 ETL 失败。
- **根因（已证实）**：BFF `AiQcDocumentPreviewService.validateAssessments` 全有或全无——每条 pass/fail 行必须按 (recordId, documentTypeCode/moBanLx) 唯一匹配结果内一份 HIS 文书，且 evidence 是该文书正文去空白后的子串（`AiQcDocumentEvidenceValidator.originalPrimaryQuote`）；**任一行不满足即拒收整份结果**。qc-ai 发出的 11 条病案首页字段行 `recordId=""`、`documentTypeCode="病案首页"`，而 ETL 快照里根本没有首页文书（首页是结构化字段不是文书）→ 11 行全 no-matching-doc → 整单被拒。
- **错误做法（本轮重复 4+ 次）**：试图把首页行改引文格式让它「像文书证据」（etl_fields → etl_field_quote → document_text JSON 片段），每改一轮让用户再点一次质控验证——一次 20 分钟，浪费用户一整天。改格式解决不了「无可锚定文书」，方向本身错了。
- **正确做法 / 交付门禁**：**让用户点击之前先在服务端自验 BFF 验收**——对同一就诊 + live catalog 跑完整 `evaluate_etl`，逐行按 BFF 规则做 containment 检查：pass/fail 行必须唯一匹配文书且引文是子串；unknown 行不得携带 evidence/recordId/documentTypeCode。配方：QCBatchJob/Item → `prepare_encounter` → 最新 done `etl_sync_request` 的 manifest → `read_etl_snapshot` → `load_catalog` → `evaluate_etl`（带 LLMQCService）→ 逐行检查，`bad=[]` 才可交付（脚本形态见 /tmp/validate_fresh.py，结果归档 catalog-patch-result.json 的 bffContainmentValidation）。
- **处置与取舍**：catalog `homepageFieldEvidence.enabled=false`（revision 43b0289a），11 项首页字段降为机器参考检查、不再发 HIS 扣分行；HIS 行全部文书锚定。自验 fail 21 / unknown 132 / machine 41、bad=[]。**规则：某族 ETL-only 证据若无法满足 BFF 文书锚点合同，暂停该族 HIS 行输出（保留 advisory），绝不让一条不可锚定行拖垮整单。** 恢复首页扣分的前提是 BFF 原生接受字段级证据（跨服务合同变更需明确发布确认），不是在 qc-ai 侧硬凑格式。
- **连带坑**：增量 progress publish 不得重写已发布前缀（否则 `task_completed_changed`）：unified 计分项排除在增量发布外，最终 machine projection 不得改动已发布结果。
- 证据：qc-ai master e982f6f3 / e7be9774，`artifacts/his-qc-mapping-ledger-20261107/catalog-patch-result.json`（pauseReason、bffContainmentValidation）；BFF 15.3_20261108_1（SP20/16.1 已同步合并）。发布/轮询侧症状路由见 [[qc-ai-199-preprod]]。

### 2026-11-08 后续：BFF 不再重算，直接采用 qc-ai 结论（用户拍板）

- 用户明确口径：「BFF 根本不用再去重算了，直接拿 qc-ai 的结论」。原质控 ETL 链路里 BFF 的独立复核（`HisQcMachineSourceVerifier` + `machineSupportsSuggestions` + 文书原文/来源绑定回读）是整单拒绝的最后一层根因：实测 6550/6551/6552/6556 被 `exactMatch` 判 MATCH（评分标准文本尾部空白差异），一条不过即整单「合同无效」；首页 6561–6594 的 FACT_REFS 拒绝属参考项。
- 修复（15.3_20261108_5，BFF ef40da5；SP20 cb6d496 / 16.1 94bef03）：原质控链路只校验结果自身完整性（计数/状态/扣分范围/建议与 skipped 一致），机器报告按节点原样采用；不再回读 HIS 文书、来源绑定或重算机器事实。非原质控预览保持原校验。
- 诊断经验：`status()` 曾把 `finishOriginalTask` 的具体失败替换成通用 invalid()；已改为 `rejected(checked)` 把 `error/scoreReportUnavailableReason` 写日志并回显页面，机器核验器以 `permitReason` 记录拒绝项+具体 gate（MATCH/ATOM_*/PROOF_*/DOC_SCOPE/POLICY_MATCH）。
- 验收（DBA 登录态直驱 `/api/winbff-binglizk/aiQc/run`，不依赖人工点击）：节点 15 fail/138 unknown，BFF `success=true saved=true acceptedCount=15`，整单不再被拒。

### 2026-11-08 结果复用：content_digest 命中即秒回（避免重复 4–5 分钟模型跑）

- **现有 `source_digest` 不能当复用键**：`sha256(patient, visit, scene, tables)` 含 `inpatient_info_patient.id` 等自增代理列，且 `jsonb_agg` 无 `ORDER BY`。ETL 全量周期（`medqc-etl.timer`，每 15 分钟）走 delete_all+重灌（`medqc-etl/src/medqc_etl/runner.py:494`），序列整体平移、行序变化——业务内容没变摘要也会变；按就诊增量同步（`etl-requests.timer`，约 30 秒）保留 id。实测 3238 行、id 连续占 5688~8925。
- **复用键**：业务内容摘要（`business_content_digest`：排除落地 `id`、按业务键规范排序、覆盖全部投影行+文书正文+不可用身份）+ `payload_digest`（评分表/绑定）+ `catalogDigest` + `engineRevision` + 推理策略证书。存于执行记录 `evidence_manifest.reuse`（无需建表/加列），仅 completed 记录可用，过期默认 168h（`HIS_QC_SINGLE_REUSE_RETENTION_HOURS`）。
- **命中路径**：`evaluate_his_etl_task` 在 refresh+快照读取后、模型前查缓存，命中直接 `_reused_response`（`modelCalls=0`、`reusedFromRunId`、原结果逐项校验）；未命中照常跑并在 `finish` 冻结。查找/冻结异常一律兜底为正常评估，绝不影响结果落库。
- 实现：qc-server master `5e9e60b0`（`his_qc_etl_source.py`/`his_qc_etl_reuse.py`/`his_qc_etl_execution.py`/`his_qc_execution_records.py`，测试 `tests/his_qc_etl_reuse_test.py`）；199 容器 pyc overlay，回滚 `/opt/yiai/release-qc-single-reuse-20261108114406`。
- 验收：冻结 run `1389e8e4`（modelCalls=34）→ 同内容 run `c6278736` 22 秒返回（modelCalls=0，reusedFrom=1389e8e4），BFF `success/saved`，17 条扣分。
