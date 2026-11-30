# 质控映射、模型与清单

## 父子文书类型

1. 权威字段：`df_bingli.mb_mobanlx_v2.fuleimblx`，不是 `mb_mobanxx` 的同名列。
2. 源视图增加 `parent_mobanlx`，ETL 映射到 `hospital_doc_parent_type`。同码不同父类拒绝，空父类忽略，不能用 `MAX()` 任意选父类。
3. `qc_rule_integration_capture.py` 与 `his_qc_etl_rule_capture.py` 两个适配器都必须读取父类。只改原生适配器会让 `dfhis-etl-rules` 快照缺字段。
4. 来源摘要只纳入当前质控类型实际使用的父子关系，避免无关版本失效；但 `MZBL` 等共享父类也影响门诊，必须重新采集、审核、发布类型 5，不能只发 50/60。
5. 只有字典明确登记的子类可以扩展；未登记子类继续拒绝。发布前完整执行 capture → review → attest → validate → compile → publish → readback，不能直接改 catalog JSON。

## 模型部署与 HTTP 生命周期

- 第一次真正模型批次可能才暴露空 `model_deployment_revision`。登记实际不可变部署基线，不冒充权重哈希；Compose 同时透传 API 和 worker。
- `/v1/models` 成功不代表 `chat/completions` 可调用。先跑两次无患者内容的最小合成请求，再跑真实批次。
- 全局 `httpx.AsyncClient` 不得跨事件循环复用。典型现象是第一次成功，第二个 `asyncio.run` 出现 `RuntimeError`，外层只看到 `TRANSPORT`。按当前 loop 选择客户端，创建时加锁；不要通过改模型地址或加代理掩盖。
- 真实验收同时检查原子完成、证据引用、推理证书、实际模型调用和错误码；`MACHINE_ATOMS_INCOMPLETE` 不是临床待核，可能是调用或返回合同失败。

## 能力清单

- 同一业务场景的不同事件可以有各自启用 profile；只有同一事件多个启用 profile 才冲突。
- 缺少真实事件证据就保持 `configured_no_evidence`，不能用另一次直接接口调用冒充每个事件。
- 门诊、住院的机器缺陷、通过、待人工、NA、配置阻断分别报数，不凑 90%，不把已发布或模型已调用当临床通过。
