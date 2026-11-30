# AI工具一键执行工作流

“一键”的入口是用户向AI提出目标范围，AI工具连续完成可执行阶段并给出可复核产物；不是让相似度算法直接批准映射，也不是省略来源/版本/发布校验。

## 1. 当前包与后端就绪度

| 能力 | 当前交付方式 |
|---|---|
| 离线来源校验、候选检索、对照报告 | 包内参考CLI，可在不连接医院环境时执行 |
| AI逐项语义审核 | AI读取真实定义，填写版本绑定review；不能用候选分数代替 |
| 本地review验证、release编译与发布计划 | 参考CLI；明确标识离线结果 |
| 院内完整捕获/导入、原子发布和回读 | 后端已有实现与隔离验证；现场必须探测schema、许可及接口能力 |
| 修改HIS正式评分、自动采纳缺陷 | 不属于技能发布动作；仍走HIS原人工确认和保存 |

七表（六张配置＋操作账本）、管理接口和在线编排已有代码及真实HTTP/隔离双库测试，当前没有证明现场已部署。在线执行先读 [在线工具流程](online-workflow.md)。能力发现缺失时交付离线包及具体缺失能力；不得直接写旧catalog JSON制造“发布成功”。

## 2. 自然语言调用

可使用的目标表达：

```text
为指定医院的门诊类型导入当前HIS规则，与QC规则匹配并形成对照，只做dry-run。

为指定医院、来源和质控类型执行导入、匹配、对照、校验及发布；已明确的缺口保留待核，完成后回读验证。

继续上次中断的发布，先查询原request_id，不重新生成请求。

该院评分标准变更，导入新快照并只调整受影响类型，给出差异和发布结果。
```

先读取任务已有授权、profile及节点元数据，能自行确定的医院/来源/类型不重复询问。若目标环境确实不唯一或发布超出原授权，只收敛缺失范围；不要重新询问已经授权的步骤。

“设计技能包”“只对照”“dry-run”不包含本次活库发布授权；未来明确要求指定scope全流程时，按该任务授权执行，不额外套一轮人为审批。

## 3. Profile与来源准备

profile是院内私有运行配置，不随通用技能zip分发。实际字段格式见[data-contract.md](data-contract.md)。当前参考profile合同为`his-qc-integration-profile.v1`，包含：

- 医院、source_instance_id、source_generation、adapter_code/version。
- 允许操作的场景和原请求质控类型，以及allowed_output_root。
- 后端能力发现地址或已登记连接引用；凭据仅用环境变量名/credential_ref。
- 操作模式及本轮授权范围。profile声明不能替代后端实际授权。

实际连接地址、密钥、完整快照、review和运行回执放在运行目录或院内对象存储，不写入通用包。日志只输出固定错误码、作用域摘要、计数和产物路径，不打印凭据或患者材料。

离线snapshot必须带自己的显式scope。profile与snapshot完全匹配才继续。未知来源旧JSON不能只靠补hospital_id获得发布资格，需来源适配器重新核验。

## 4. 当前离线参考流程

参考入口：

```bash
python scripts/runtime.py run --profile /private/profile.json --snapshot /private/snapshot.json --out /private/run-dir
```

AI按以下顺序完成：

1. 检查scope、来源完整性、JSON数值/主键和输入摘要。无法确定来源则停止可写阶段。
2. 在运行目录导入/记录快照，生成全项目候选和对照报告。候选默认未批准。
3. AI读取HIS检查条款、分类要求、评分说明、原规则观察和QC完整提示词/条件，逐项决定full/partial/unmapped/conflict/manual，记录简洁依据和明确缺口。
4. 对复合、阈值、否定字、单否和来源条件作独立复核；无独立复核证据的高风险项保留blocked，其他已核准项继续。
5. 将review绑定原snapshot摘要、scope及全部原项目；使用同一运行目录继续验证和编译：

```bash
python scripts/runtime.py run --profile /private/profile.json --snapshot /private/snapshot.json --review /private/review.json --out /private/run-dir
```

6. 校验输出包确实保留所有项目、分值合同、固定QC定义和blocked状态，交付对照表及发布计划。

离线CLI产物为：`imported-snapshot.json`、`comparison.json`、`comparison.csv`（UTF-8 BOM）、`review-template.json`、`report.md`、`publish-plan.json`和`checkpoint.json`；提交review后增加`accepted-review.json`、`release-bundle.json`。AI填写review前读取该次模板及[data-contract.md](data-contract.md)，不编造item_key或定义摘要。

命令成功只表示对应离线阶段完成。未提供review时状态为`awaiting_ai_review`；review验证及编译后仍为`backend_required`、`published:false`。没有后端回执时，结果必须写“离线包就绪，未发布”。

离线 `publish` 命令仅验证包摘要并明确阻断活库操作；真实在线发布使用 `runtime.py online`：

```bash
python scripts/runtime.py publish --bundle /private/run-dir/release-bundle.json
```

离线返回码4及`backend_required`表示该离线命令没有调用后端，不是已发布；不会发网络请求。`run`完成本地阶段返回0，合同拒绝返回2。在线客户端与后端已有实际隔离验证，现场仍须通过能力探测、许可和独立主体审核门禁。

重复运行应按输入内容和review摘要幂等恢复。输入变化时旧review必须拒绝，不能偷偷换新snapshot标签继续使用。

## 5. 在线后端的一键流程（部署后按能力探测启用）

1. **Preflight**：能力发现、身份/scope、适配器和schema版本、原active及整行catalog CAS；生成plan。
2. **Capture/Import**：适配器只读HIS；导入QC规则配置库；完整封存snapshot。
3. **Match**：生成候选与未覆盖列表；全部原HIS项目保留。
4. **Review/Compare**：AI读取完整定义、核条件和计分，产生review及对照；独立复核复杂项。
5. **Validate**：校验固定revision、参数、表达式、来源、分值/单否/封顶、跨院引用、原项完整性和实际引擎合同。
6. **Compile**：形成不可变候选release和plan digest；此时尚未激活。
7. **Publish**：在授权scope内提交完整摘要、原active、整行catalog revision和幂等key。后端单事务激活与编译写入。
8. **Readback**：核活跃版、全项目及摘要、其他类型索引和运行加载器采用版本。
9. **Report**：输出published_verified或具体未完成状态，不将已导入、已编译、已返回202当作发布成功。

执行进度写checkpoint。读步骤可有界重试；变更超时进入outcome_unknown，先按原request_id查询，禁止换key盲发或直接回滚。发生真实CAS拒绝后重新读取并验证，不能覆盖另一工具新发布的类型。

## 6. 产物与恢复依据

产物的逻辑职责如下，具体文件名可由参考CLI提供：

| 产物 | 必须携带的关联 |
|---|---|
| plan | 本轮任务范围、授权动作、目标scope、当前版本和预期变化 |
| snapshot/import receipt | 来源scope、完整性、适配器/字典、snapshot摘要 |
| candidates/comparison | 全部原项目、候选、HIS/QC分值、条件差异、匹配依据，不能只有成功项 |
| review | snapshot摘要、scope、逐项决策、固定QC引用/摘要、审核者及缺口 |
| validation | review摘要、每项及全局约束结果、阻断原因 |
| release | 固定scope、输入/review/validation/compiled摘要、不可变版本引用 |
| publish receipt | request_id、载荷摘要、old/new active、catalog revision、终态 |
| readback receipt | 实际active与运行采用版本、完整性/摘要核对结果 |
| checkpoint | 已完成阶段、输入指纹、原request_id和可恢复状态，无临床正文/凭据 |

对照必须区分“全局库原有规则”和“本院复制/扩展规则”；不使用本院派生条款自证全局库已覆盖。分值不同并非唯一差异，未知项不计完整覆盖，也不据此断言全局不存在对应。

## 7. 换医院和后续变更

- 新医院重新捕获本院HIS、类型共享、评分组、文书及适用范围。通用能力和语义模板可复用；上一医院的ID、分值、字典编码、启用/批准状态不得直接继承。
- 同院换库/恢复并重建ID时核来源代次；生产与预发独立来源实例。IP相同、项目ID相同不足以证明同源。
- 仅分值变化：新计分快照和release，检查能力revision可复用，但旧完整计分结果不直接采用。
- 条款/时限/前提变化：受影响映射重审，未核准保留blocked。
- QC通用能力升级：各医院生成候选版本并独立发布，不静默改变现行版本。
- 病历材料变化：本次就诊结果失效；规则配置不因此产生伪新版本。
- 回滚先核当前HIS来源。旧来源已过时则不能强行激活旧包。

## 8. 安装、升级与分发包

可移植zip以单一技能目录为根，允许内容：

```text
his-qc-rule-integration/
  SKILL.md
  agents/openai.yaml
  scripts/                  可运行参考工具与确定性测试
  references/               后端合同、运行说明及被入口明确引用的规范
  assets/                   无实际医院实例值的profile/数据模板（若提供）
  package-manifest.json     包版本、文件清单、逐文件摘要与兼容合同（若提供）
```

不得打包实际profile、运行目录、snapshot/review/release实例、凭据、缓存、node_modules、__pycache__、绝对路径symlink或临床材料。安装时拒绝路径穿越、重复路径和指向包外的链接。

升级采用新目录校验后替换技能目录，先校验manifest及脚本测试，保留上一包版本作恢复；院内profile和运行记录放在技能目录外，不被升级覆盖。升级技能不等于升级医院active release，新发布仍需其后端合同与本轮范围授权。

不同AI工具发现机制不同，安装到其支持的skills目录；`SKILL.md`和Python标准库参考CLI保持可移植，不要求任何工具使用硬编码的本机仓库路径。

## 9. 技能包最少行为验收

| 输入/操作 | 期望 |
|---|---|
| 正常离线run | 全项目候选、对照、review模板/验证与明确未发布状态 |
| 重复run同输入 | 幂等恢复；不产生假新版本 |
| snapshot缺scope或与profile不符 | 拒绝可发布阶段，不用profile伪补身份 |
| review绑定旧snapshot/其他医院 | 拒绝编译发布 |
| 未知QC编码/定义摘要改变 | 拒绝full-ready，保留具体差异 |
| partial、conflict、manual | 不升为full，不生成无依据扣分 |
| NaN、重复JSON键、重复HIS身份 | 拒绝输入 |
| NULL普通分、0分单否 | 保留原值和计分类型，不补零/不当作空 |
| imported SQL声明 | 只保存观察，不执行 |
| 后端不存在或capability不足 | backend_required，离线产物保留 |
| POST响应丢失 | outcome_unknown，以原request恢复 |
| 回读摘要/运行版不一致 | readback_failed，不报发布完成 |
| zip/install/update | 无实例秘密、临床数据或越界路径；升级不覆盖院内profile |

上述参考测试证明工具的确定性行为；真实数据库事务、双入口一致性、结果复用与HIS回填另按后端和产品验收，不混为同一结论。
