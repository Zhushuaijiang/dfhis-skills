---
name: his-qc-rule-integration
description: 对接HIS与qc-ai两库规则，执行院内配置导入、语义匹配、计分对照、版本校验、映射发布和回读；适用于新医院接入、规则变更及映射升级，不用于直接保存患者正式评分。
---

# HIS 与 qc-ai 规则整合

## 目标

从真实来源建立“本院HIS评分项目 → 已核验QC检查能力 → 本院计分合同”的版本化映射。HIS保留检查项目、分值、封顶、单否和等级，qc-ai提供判断与证据。批量和HIS入口必须使用同一发布版本。

后端源码已实现7表、可信来源采集、审核、按组文本v2编译及原子发布/回读/回滚。可移植在线工具已接完整管理接口并在真实HTTP和隔离双库验证；文本结果另有Python/Java接收与原评分草稿链、HIS双次复用及推理/缓存版本隔离证明。注册程序、ETL独立来源和身份v3链路已有实现及隔离验证；实际部署后的复用/回填仍须逐环境核验；发布配置不等于现场采用。现场须探测能力，不能把离线包或本地测试当线上闭环。

## 接任务后

1. 解析用户要求的医院、来源、场景、原质控类型和操作范围。复用已明确的配置与授权；连接信息通过现有节点配置/凭据引用获取，不能猜医院、复制其他院ID或把密码写进包。
2. 先读 [运行流程](references/runbook.md)。涉及活库接入/发布时再读 [后端合同](references/backend-contract.md) 和 [实施边界](references/implementation-contract.md)，涉及建表时读 [七表设计](references/data-model.md)。
   在线操作使用 [在线工具流程](references/online-workflow.md)，运行 `scripts/runtime.py online --help` 查看实际命令。后端未部署相应能力时保留待发状态。
3. 按当前已支持能力执行，不把设计的API当作线上存在的接口。新院没有适配器时，完成来源盘点和待接清单，不能为取得成功响应绕过来源校验。

新增ETL独立来源/注册程序时先读 [ETL v3升级边界](references/etl-v3-rollout.md)。

## 一键工作流

“一键”指AI工具完成一次任务的全链编排，不是相似度算法自动批准。用户要求“为指定院导入、匹配、对照并发布”时，在该授权作用域内连续推进，不重复索要逐项确认；只要求分析/设计时不执行活库激活。

1. **来源核验与读取**：探测当前医院、来源实例/代次、适配器及后端能力；完整只读读取HIS规则及QC定义，绑定独立可验证的来源身份。不能用profile给未标识的文件补造来源权威。
2. **导入**：保存院内QC配置快照，不写HIS业务规则或患者正式评分。区分不完整读取等结构错误与完整观察到的源配置缺陷，后者按项目blocked/manual保留。
3. **候选匹配**：运行本地参考执行器或后端匹配接口生成候选。保留所有原项目、实际ID和分组；相似度只排序，不自动产生full/ready。
4. **AI逐项复核**：按 [匹配判据](references/ai-matching.md) 对照完整条款、提示词、程序声明、适用性、来源及计分合同。把审核写入绑定本次快照摘要的review；每项明确full/partial/unmapped/conflict/manual。证据不足就保留待核，不能用复制HIS标题的本院规则自证全局覆盖。
5. **对照与校验**：输出原文/分值/候选/证据/差异/处理结论。校验跨院、来源代次、所有项目覆盖、QC定义摘要、参数、原子组合、去重/封顶及审批范围。复杂冲突和拟发布full项目安排独立AI复核；它是技术质量检查，不默认要求人工逐项批准。
6. **编译待发版本**：将已审核项与明确blocked项一并编入版本包，固定QC revision、原HIS评分合同和依赖摘要。发布配置成功不等于所有项目已完成质控。
7. **发布**：仅在用户授权的环境，调用经能力探测的院内原子发布接口，绑定完整包hash、预期当前版本和幂等键；禁止直接改catalog JSON或执行导入的HIS SQL。
8. **回读验收**：核对当前active release、编译摘要和项目/原子集合。响应超时进入outcome_unknown，先查同一请求；不得换key重复发布或盲目回滚。跨端运行验证与配置发布分别记状态。

参考离线入口：

```bash
python3 scripts/runtime.py run --profile profile.json --snapshot snapshot.json --out output
python3 scripts/runtime.py run --profile profile.json --snapshot snapshot.json --review review.json --out output
```

首轮产出候选和待审事项，AI继续读取并生成review，再执行校验和待发包编译。离线执行不等于活库导入或发布。输入字段见 [数据合同](references/data-contract.md) 和脚本帮助。

## 同一管理员审核的显式站点策略

2026-10-26 用户原话：“就用相同的人就行”。不为满足身份门禁另建审核账号，不伪造不同审核主体。仍由独立 AI 内容复核实际来源、定义和逐项证据；同一管理员可以分别提交 review 与 attest。

后端 `QC_RULE_INTEGRATION_ALLOW_SAME_ACTOR_ATTESTATION` 默认 false。站点明确开启后，`capabilities.same_actor_attestation_allowed` 必须为真实布尔 true，在线工具才允许 operator/reviewer 使用同一真实账号（两个 credential ref 可引用同一 env token）。profile 自报许可无效，不自动批准，仍要求单独完整 attestation 文件、逐项 approve/evidence、review/decision digest 和当前草稿 revision。

审核账本保留真实 actor_id、review_author 与 `attestation_policy=site_explicit_same_actor.v1`。不同身份使用 `distinct_authenticated_actor.v1`。编辑 review 清空原 attestation/validation/compile；关闭开关后旧同账号证明不能用于新的验证/编译。启用站点策略不替其他医院放宽默认值、不绕过原评分保存守卫。

## 必须保持的边界

- 医院节点独立保存临床数据；通用包只带能力、合同、合成例子和工具，不带现场病例、真实连接地址或凭据。
- 身份至少区分医院、来源实例/代次、适配器及原请求质控类型；请求类型和共享评分定义不能合并。
- 共享类型按原HIS实际合同解析；当前DFHIS取原请求行共享字段一次，完整链另存诊断，不递归改选链尾评分表。
- QC默认扣分不回写HIS，不覆盖全局规则给某家医院改分；NULL不补0，单否分、普通分、等级与分类分分别保存。
- 无QC规则不判断；无映射、无规则、缺证、执行失败分别表达。注册通用执行器不能代替本院QC规则来源，不能编造未列明的临床字段或阈值来凑覆盖。
- full是检查合同覆盖，不是模型调用成功；部分原子成功不能将整项unknown变pass。事件未发生、材料未取得、确实空值必须分开。
- 规则参数/提示词/程序变化产生新版本。已发布包和在途批次不能被live编辑覆盖；紧急停用仍须及时阻断执行和采用。
- 新院只复用通用能力和审核模板，项目ID、科室/病种/文书编码、分值和批准状态重新建立。
- HIS与QC-AI独立，系统间业务数据通过外部接口视图，由ETL同步。初复诊等临床字段缺失时修视图/ETL，不新增HIS临床传参，不要求HIS再传值对证，不直读HIS业务表形成运行旁路。原字段类型、默认与转换必须有证据；缺证保持unknown。
- 回填继续使用原HIS格式和人工确认；本技能不授予正式评分写入权限，不因技能执行成功绕过原HIS保存守卫。

## 交付判定

分别报告 `captured / imported / candidate_generated / reviewed / validated / compiled / published / readback_verified / his_reuse_verified / his_backfill_verified`，只将真实完成的阶段标成功。未实现后端写明 `backend_required`，不得把离线发布计划当发布回执。

提供可读对照、机器可用的审核/发布包、摘要和回读回执。若尚无合法分值、来源或等价能力，保留明确项目级原因；不得压分母、删原项、重贴旧结果版本或把待核当作通过。
