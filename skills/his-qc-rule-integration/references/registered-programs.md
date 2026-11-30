# 注册程序定义的现有字段存储约定

使用现有 `qc_rule_sys.rule_actions` 与 `rule_conditions` 两个 Text 字段，不新增规则权威表或独立列。正常维护接口为 `POST /api/v1/qc-rule-sys`、`PUT /api/v1/qc-rule-sys/{rule_id}`；既有 Create/Update schema 接受 JSON 对象并序列化为数据库字符串。

必须同时维护以下两部分（`<definition>` 是完整、真实来源的 `his-qc-registered-program-definition.v1` 对象，不是提示词）：

```text
rule_actions = {
  "executor": "registered_program",
  "contractVersion": "his-qc-registered-program-storage.v1"
}
rule_conditions = {"registered_program": <definition>}
```

固定支持 `section_presence.v1`、`section_max_length.v1`、`first_visit_applicability.v1`。参数、来源要求、结果用途和说明均保存在 definition；不能按 HIS 项目标题、提示词或导入 SQL 自动生成这些参数。存在字段长度、码点、类型及精确键集合检查，不能保存脚本、动态 URL 或任意执行器取得能力。

缺少显式新 marker 的既有规则仍按旧文本规则捕获；marker 存在但版本、字段、JSON 或定义不合法时必须拒绝，不能静默退回文本执行。JSON 重复键和非有限数值拒绝。医院本地 catalog 已有的 `registered_program` 属性仅保留该载体的兼容能力；与两个标准字段同时声明时拒绝歧义，`qc_rule_sys` 不接受伪造的独立 `registered_program` 列。

`captured_program_definition` 只是严格解析器，不授予来源权限。只有适配器从真实库完整读取该行，经 `VerifiedCapture`、封存快照、固定 `QcRuleRevision`、逐项证据审核和不同身份独立复核，才能成为待发布程序定义。保存字段不等于审核或激活；变更后必须重新采集、审核、编译、发布。首复诊的原字段资格还须绑定实际 ETL 投影元数据；缺少捕获证据不能用自报 digest 放行。

本次仅实现存储合同及测试，没有写入真实医院规则、生成本院临床标准或修改现场配置。程序执行与上线边界参见 [ETL v3升级](etl-v3-rollout.md)。
