# 医院节点后端与适配器合同

合同标识：`his-qc-rule-integration.v1`。后端源码及在线CLI已接登记、采集、审核、文本编译、原子发布/回读/回滚，并通过真实HTTP和隔离双PG测试；现场是否部署仍须探测。实际调用按 [在线工具流程](online-workflow.md) 与服务器模板执行，下面的总体设计不代替实际DTO。注册程序能力和现场运行验收尚未完成。离线 `publish --bundle` 不执行活库发布。

源码已实现的路径：`GET /capabilities`、`POST /source-bindings`、`POST /captures`、`GET /snapshots/{id}`、`GET /operations/{id}`、`GET /requests/{id}`、`POST /drafts`、`GET /drafts/{id}/match?offset=0&limit=20`、`PUT /drafts/{id}/review`、`POST /drafts/{id}/attestations`、`POST /drafts/{id}/validate`、`POST /drafts/{id}/compile`、`GET /releases/{id}`。完整前缀见下文。实际部署必须探测；特性开关默认关闭，缺迁移/触发器/精度/权限不自动建表。其余路径仍planned。

已实现的发布路径还包括`POST /publishes`、`GET /active-release?scene=1&quality_type=...`、`POST /releases/{id}/verify`、`POST /rollback-plans`和`POST /rollbacks`。发布需第二个显式兼容迁移；缺迁移/保护/表权限时单独返回发布能力未就绪。回滚计划要求`reason_code/reason`，写入不可变计划与操作意图。配置发布和来源回读分别记回执，成功发布回执不被后续核验改写。

线上审核证据为结构化字段定位与原文摘录：`his_path/his_excerpt/revision_id/qc_path/qc_excerpt/conclusion`。服务器核对实际摘录并记录认证作者；full候选的独立复核须由另一认证主体提交且绑定决策摘要。当前文本执行能力不能代替尚未接入的首复诊、事件和文书程序能力。compiled包含按评分组的配置目录模板，必须绑定本次原授权文书引用才能推理；发布不代表实际运行入口已采用，当前`supports_runtime_adoption=false`。

## 1. 执行边界与能力发现

- HIS业务库只读。导入、草稿、映射及发布写入的是对应医院节点的QC配置库，不写HIS正式评分，也不运行导入的SQL声明。
- 医院、来源实例和来源代次由节点配置、授权身份及适配器核验。请求中的scope只能缩小已授权范围，不能自我授予医院或连接权限。
- 临床材料与结果留在医院节点；本技能发布的是规则配置。通用技能包不得含实际连接地址、密钥、病例、患者标识、病历正文或医院已批准映射。
- 普通编辑只生成草稿/新revision；发布内容不可变。运行时按release固定revision，不能被实时规则编辑静默覆盖。
- 自动化工具可作为审核者。若用户已授权指定目标的整套导入/匹配/发布流程，不再额外要求无来源的逐项人工批准；对证据不足的条目保留blocked/manual。用户只要求设计、对照或dry-run时，不获得活库发布授权。

适配器只使用能力发现返回的路由与合同，不猜测新API已部署，不用直接UPDATE旧catalog代替缺失能力。

`GET /api/v1/qc-rule-integration/capabilities` — **源码已实现，部署后探测**

最小响应字段：

```json
{
  "contract_version": "his-qc-rule-integration.v1",
  "implementation_state": "publication_available",
  "authenticated_hospital_id": "configured-hospital",
  "authenticated_actor_id": "configured-actor",
  "source_adapter": {"code": "registered-adapter", "version": "1"},
  "authenticated_scope": {
    "hospital_id": "configured-hospital",
    "source_instance_id": "configured-source",
    "source_generation": 1,
    "adapter_code": "registered-adapter",
    "adapter_version": "1"
  },
  "operations": ["capture", "import", "draft", "match", "review", "validate", "compile", "publish", "readback", "rollback"],
  "supports_atomic_publish": true,
  "supports_request_status": true,
  "supports_catalog_row_cas": true,
  "supports_source_revalidation": true,
  "schema_revision": "installed-schema-revision",
  "engine_revision": "installed-engine-digest",
  "review_policy": "ai_evidence_review",
  "limits": {"max_snapshot_bytes": 16777216, "max_items": 10000}
}
```

此例仅示意合同，不是实际能力回执。缺API、404、版本不符或任一发布必要能力为false时，`live_publish`应返回`backend_required`或`capability_unavailable`，保存离线产物；不得输出`published`。离线profile中写`supports_atomic_publish:true`也不能代替该受认证回执。

操作账本须持久保存无秘密的规范化请求意图及完整摘要，worker重启可恢复真实scene/type范围。领取任务使用数据库时钟、租约token和递增代次；旧worker不得迟到提交。采集结果不仅同scope，还必须与该操作的实际意图、指定项目/配置摘要相符。

## 2. 作用域、版本与内容摘要

所有对象绑定以下scope：

```text
hospital_id + source_instance_id + source_generation
adapter_code + adapter_version
scene + requested_quality_type
```

原请求质控类型和共享后的`definition_type_id`分别保存。评分组、科室/病种范围及完整共享链来自HIS快照，不能由名称相似推断。类型共享循环、截断和重复主键属于结构错误，拒绝封存。完整读取到的缺失/作废原生规则属于可记录的来源缺陷，允许快照封存，受影响项目blocked/manual。

关键摘要：

| 摘要 | 覆盖内容 |
|---|---|
| `snapshot_digest` | 规范化的完整规则/字典快照、来源身份、适配器和规范化合同版本 |
| `scope_configuration_digest` | 实际请求类型/共享链/评分组及来源所依赖的配置集合 |
| `check_contract_digest` | 检查条款、条件、时限、文书/事实要求；不含可另行版本化的扣分值 |
| `scoring_contract_digest` | 普通分、单否/等级、次数、分类层级分值及原计分算法版本 |
| `qc_revision_set_digest` | 固定QC定义、提示词、执行器、来源要求及版本集合 |
| `review_digest` | 与本scope和snapshot绑定的完整逐项决策、证据、缺口及审核身份 |
| `compiled_plan_digest` | 实际项目、顺序、固定revision、参数、表达式、来源/去重与计分引用 |
| `release_digest` | scope、全部固定摘要、编译合同和兼容条件 |

JSON解析拒绝重复键、NaN/Infinity和隐式类型转换。数值采用精确十进制；NULL、0、合法0分单否、普通分和单否分分别保留。原文与原始字段保留审计；允许的首尾空白规范化必须有版本，不能删除否定字、比较符、阈值或临床时点。

## 3. 适配器输入和权限

适配器由显式登记的`adapter_code/version`选择，只能通过既有只读连接及固定读取能力取数据。profile可引用凭据环境变量名或credential_ref，不得保存凭据值。

适配器返回：来源身份凭据、完整性声明、规则类型和共享关系、评分分类/项目/顺序、计分合同、原生规则观察、文书绑定、适用范围、字典/来源合同摘要。不同厂商可实现同一输入合同，但不能直接把原SQL或任意脚本变成检查执行器。

离线快照必须自己带显式scope和来源凭据。profile不能给未知来源文件补写医院身份从而伪造可信快照。旧式审计文件需要专门的转换适配器，输出“来源待核”时只能做候选分析，不能获得发布资格。

## 4. 接口规划

路径基址均为`/api/v1/qc-rule-integration`。下列为完整目标合同；源码可用子集见文首，其余仍为 **planned**。

| 操作 | 方法与路径 | 请求关键字段 | 返回与约束 |
|---|---|---|---|
| 捕获来源 | `POST /captures` | scope、期望适配器版本、request_id | 只读HIS，返回operation_id；完整完成后sealed snapshot_id/digest |
| 导入已有快照 | `POST /snapshots/import` | scope、快照载荷/院内对象引用、内容摘要、provenance、request_id | 只写QC配置库；核来源和完整性，重复内容幂等 |
| 查询捕获/导入 | `GET /operations/{operation_id}` | 已授权对象范围 | pending/running/succeeded/refused；不能仅凭入队认定sealed |
| 创建草稿 | `POST /drafts` | scope、snapshot_id/digest、base_release_id、request_id | draft_id、draft_revision、原项目完整集合 |
| 生成候选 | `POST /drafts/{draft_id}/match` | expected_draft_revision、候选策略版本 | 一对一/组合/部分/冲突候选，不自动approved |
| 提交审核 | `PUT /drafts/{draft_id}/review` | expected_draft_revision、全量逐项review、review_digest | CAS更新；所有原项目有决策，AI身份及证据可审计 |
| 验证 | `POST /drafts/{draft_id}/validate` | expected_draft_revision、review_digest、验证模式 | 逐项与全局约束报告、阻断集合、validation_digest |
| 编译 | `POST /drafts/{draft_id}/compile` | expected_draft_revision、validation_digest、目标合同版本 | 不可变候选release及compiled_plan_digest，尚未激活 |
| 发布 | `POST /publishes` | 见下一节 | request_id/operation_id，原子激活回执 |
| 查询变更请求 | `GET /requests/{request_id}` | scope、请求身份 | 已注册载荷摘要、状态、终态回执；同key不同载荷409 |
| 查询现行版 | `GET /active-release` | 服务端核准scope | 当前release_id/digest及catalog_revision |
| 回读版本 | `GET /releases/{release_id}` | 已授权scope | 完整固定元数据、原项目顺序/计分摘要、映射和编译摘要 |
| 核验采用 | `POST /releases/{release_id}/verify` | 期望摘要、非临床校验模式 | 运行加载器采用版本、编译结果与发布存储是否一致 |
| 回滚计划 | `POST /rollback-plans` | scope、target_release_id、当前active/CAS、原因 | 重核当前来源和治理状态，生成候选；不直接激活 |
| 回滚执行 | `POST /rollbacks` | 计划摘要、expected_active、expected_catalog_revision、request_id | 与发布相同原子性、幂等与回读合同 |

`capture/import/draft/review/compile`也有副作用：只在授权的QC配置范围内执行。活库验证若要真实调用模型、HIS正式保存或患者查询，需要该任务明确包含相应动作；结构/合同验证不应偷偷新增临床推理。

## 5. 审核与允许发布的状态

每个HIS项目保留独立三类状态：

1. 覆盖：`full / partial / unmapped / conflict / manual`。
2. 审核：`draft / reviewed / rejected`。
3. 执行：`ready / blocked / disabled`。

AI可完成语义审核，但必须读取实际条款、评分说明、提示词、条件、参数、适用性和来源要求，留下可定位字段摘录及简洁结论，不导出隐含推理过程。名称相似度只排序候选。

`full + ready`必须满足全部必要分支有明确固定revision、适用前提和证据合同。初复诊/年龄/手术/事件等前提需要显式原子，不能只在提示词声称已有。组合表达式不可为空、不可循环，必要原子unknown不能自动全项pass。未启用/未核准来源不能因为覆盖full就被强行执行。

允许发布含明确blocked/manual项目的包，以支持“能核验的执行，其余提醒”；但所有原项目必须出现、缺口明确、blocked项目不能生成自动扣分。发布回执必须分别报告原项总数、full项、ready项、blocked项，不能用联接数量作为真实覆盖率或可扣分率。

对复合检查、单否、相反否定字、时限起点或旧算法与条款冲突，技能采用独立复核阶段；可用独立AI工具/agent完成。运行环境无法提供独立复核时保留该项blocked，不凭“同一AI再读一遍”宣称独立通过，不因此阻断其他可核准项目的包发布。

## 6. 原子发布、CAS与幂等

发布最小请求：

```text
scope
candidate_release_id + release_digest + compiled_plan_digest
expected_active_release_id
expected_catalog_revision
expected_source_scope_digest
expected_review_digest + expected_validation_digest
request_id
```

后端先验证身份/授权、capability和scope，再重核来源及固定定义。request_id必须与完整规范化载荷摘要绑定：相同key同载荷返回同一请求；相同key不同载荷拒绝。

事务要求：

1. 取得作用域激活锁，并锁定医院单行catalog（`SELECT … FOR UPDATE`或等价全行CAS）。不同类型更新同一行时也不能丢失另一类型索引。
2. 核对expected active、整行catalog revision、来源scope digest、review及validation摘要。
3. 写不可变release；仅切换目标scope的active引用；保留其他scope索引；生成完整编译catalog。
4. 在同一事务内提交新active、catalog/revision和幂等终态回执。任一步失败全部不激活。

已发布内容不能原地改写，draft编辑使用自己的revision CAS。相同scope唯一active；跨院本院revision、来源代次错误或未核准参数均拒绝。

### 结果未知时

POST超时或连接中断先记`outcome_unknown`，随后按原request_id查询。不能换key重发，也不能据此自动回滚。只有后端给出确定的拒绝/未提交状态后，才可基于最新CAS和重新校验创建新请求；同key重试仅按后端已声明的幂等合同恢复同一结果。

轮询有界：使用服务端retry_after或有限退避，达到本轮等待预算保留`outcome_unknown`和恢复所需request_id，不把超时写成成功或失败。恢复时从该请求状态继续，不能跳过回读。

CAS冲突是明确未提交时，可重新读取现行版并重新合并、验证候选。目标scope以外出现新发布时不得用旧整行catalog覆盖它。

## 7. 回读验证与完成判据

发布HTTP 200/202不是完成。必须分别核对：

- 受认证scope与原计划一致；active release、release digest、compiled digest、catalog revision与请求回执一致。
- 实际运行加载器读取固定QC revisions，不再live覆盖。
- 原项目完整集合、顺序、HIS计分摘要、blocked清单与候选一致。
- 其他类型的active索引未被本次发布丢失；当前来源代次、适配器与字典仍相符。
- 发布存储与运行采用均可独立回读；失配时记录`readback_failed`，保留请求和回执，不自动宣称已回滚。

完成状态：`published_verified`。离线编译完成使用`offline_bundle_ready`，后端缺失使用`backend_required`，不能与线上成功混用。

回滚也重核当前HIS来源。过时快照不能强行激活；必要时按当前来源重建候选release。回滚是新变更请求，有独立request_id与回执，既有结果不能改版本标签伪装命中新release。

## 8. 后端最少验收

| 用例 | 必须观察到的行为 |
|---|---|
| 两院相同HIS项目ID | 配置、review、release及结果隔离 |
| 同院预发/生产或来源新代次 | 不复用旧snapshot/review/release |
| 同一捕获重复导入 | 内容和来源相同仅产生一个sealed版本 |
| 源截断/重复ID/共享循环 | 拒绝sealed，旧active不变 |
| 已完整观测的缺失原生绑定 | 可导入，项目blocked/manual，不假装可执行 |
| 两种类型并发发布 | 不丢失其他类型索引；冲突确定拒绝或正确串行 |
| 同key同payload重试 | 同一结果，不重复激活 |
| 同key不同payload | 409，零变更 |
| 提交成功但响应丢失 | 以原request查询恢复，不重复发布/不盲回滚 |
| 原子固定定义摘要漂移 | 拒绝发布，不能只刷新摘要 |
| full缺必要原子/空表达式 | 拒绝ready；保留原项目 |
| 部分包包含blocked项 | 可在明确状态下发布；blocked项不得扣分 |
| 回滚目标来源已过时 | 拒绝直接激活，要求当前来源候选 |
| 普通编辑全局提示词 | 已发布固定revision不变 |
| 发布后运行加载器读错版 | 回读失败，任务未宣称完成 |

参考CLI的测试不能替代这些服务端事务、授权、真实HIS接收和回填验收。
