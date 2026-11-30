# 离线参考执行器的数据合同

本页对应当前可运行的本地工具。院内7表（6张配置＋操作账本）、来源认证和原子发布服务另见backend-contract；本地结构校验不能证明输入确实来自某家医院，也不能证明AI语义判断正确。

## Profile

```json
{
  "contract_version": "his-qc-integration-profile.v1",
  "scope": {
    "hospital_id": "hospital-demo",
    "source_instance_id": "his-source-demo",
    "source_generation": 1,
    "adapter_code": "synthetic-demo",
    "adapter_version": "1"
  },
  "allowed_output_root": "./outputs",
  "requested_types": [{"scene": 1, "quality_type": "OP-DEMO"}]
}
```

示例全部为合成标识，不是现场配置。真实profile应来自已核验的院内节点/运行配置。连接凭据只用受保护的环境变量或凭据引用；本包不携带凭据值。

## Snapshot

```json
{
  "scope": {
    "hospital_id": "hospital-demo",
    "source_instance_id": "his-source-demo",
    "source_generation": 1,
    "adapter_code": "synthetic-demo",
    "adapter_version": "1"
  },
  "his_items": [{
    "id": "ITEM-DEMO",
    "type_id": "OP-DEMO",
    "group_id": "GROUP-DEMO",
    "text": "本合成字段是否填写",
    "score": "0.30",
    "veto": false,
    "veto_score": null
  }],
  "qc_rules": [{
    "code": "RULE-DEMO",
    "name": "合成字段完整性",
    "prompt": "检查本合成字段是否填写，仅返回判断与证据，不决定扣分。",
    "enabled": true
  }]
}
```

scope必须在snapshot中独立存在并与profile完全匹配。旧快照未声明来源实例/代次时，先由真实来源适配器核验并生成规范输入；不得在脚本里复制profile.scope作为已验证来源。

同类型/组中的HIS ID必须唯一；QC编码必须唯一。分值保留精确十进制字符串或合法数值，NULL和0不同，单否分与普通分分开。禁止重复JSON键和NaN/Infinity。

输入可以携带更多原文、条件、来源与计分字段，AI语义审核必须读取完整来源，而不是只读本页的最小示例。任何参考执行器未保留的关键业务字段都必须在适配器规范化或后端编译之前补齐；不能把最小示例当作完整生产请求。

本院规则必须显式携带匹配当前scope的owner_hospital_id或originHospitalId。全局规则不能混带其他医院owner；不能通过把本院规则放进全局数组绕过医院归属核对。

## Review

第一次run生成每项稳定item_key、QC实际定义摘要与review-template。AI根据原文复核后填写：

```json
{
  "contract_version": "his-qc-rule-review.v1",
  "scope": {"hospital_id":"hospital-demo","source_instance_id":"his-source-demo","source_generation":1,"adapter_code":"synthetic-demo","adapter_version":"1"},
  "snapshot_digest": "使用本次run实际生成的摘要",
  "semantic_author": "ai",
  "decisions": [{
    "item_key": "使用模板中本项目实际生成的键",
    "coverage": "full",
    "rule_refs": [{
      "code": "RULE-DEMO",
      "definition_digest": "使用候选中实际生成的定义摘要",
      "prompt_digest": "使用候选中实际生成的提示词摘要"
    }],
    "evidence": ["写入HIS原条款与QC定义相符的具体依据，不以相似度作为批准理由"],
    "applicability": {"state":"verified","conditions":["本次检查范围内该合成字段确属必填"]}
  }]
}
```

摘要和item_key由工具提供，不手算或编造。该代码块展示字段结构，其中说明文字不是可提交的摘要。

review须逐项覆盖完整原集合。full必须有当前实际QC定义引用、非空语义依据和已核验适用条件。partial/unmapped/conflict/manual保留明确待核；停用或无可执行配置的规则不能因语义full自动变执行ready。

execution_gate与scoring_gate分开：缺少合法HIS分值时，可以保留检查能力候选，但计分资格仍待补，不能拿QC默认分顶替。所有临床状态仍为not_evaluated。

快照或规则定义变化后旧review应拒绝使用。规范化、数值和组合条件的校验是确定性检查；AI判断是否正确仍需按ai-matching独立复核，不能声称一个校验器替代了临床/语义验收。

## 产物与阶段

执行器输出本地快照/摘要、候选、review模板、对照CSV/JSON、校验状态及待发包；文件名以脚本实际输出为准。发布计划包含包摘要、作用域和待实现后端动作，状态必须是dry_run或backend_required。

同一输出目录已有接受的review时，不带--review重跑将校验并恢复它；缺失或摘要变化则拒绝恢复，不能留下“待审核”状态与旧待发包并存。输入变化应使用新运行目录，不能覆盖原checkpoint身份。

当前工具不发起网络请求、不写HIS或QC活库、不调用模型、不修改正式评分。真实capture/import/publish/readback必须由后端合同实现，使用已核验授权和来源证明，不能将当前离线文件改名为正式发布回执。
