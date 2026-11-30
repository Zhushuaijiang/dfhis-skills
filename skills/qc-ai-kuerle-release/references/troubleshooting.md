# 快速排障表

先查左列，再决定是否修改。不要从全量重建、重新发规则或重跑患者开始。

| 现象 | 第一探针 | 最小处理 |
|---|---|---|
| 多份文书都显示 173 个来源 | `audit_source_scope.py --max-count 100`，比较当前默认计划 | 只修近全量字典错误，保留提示词和节点 |
| 出院记录材料缺少目标类型 | 查 `source_doc_type` 是否含 `ChuYuanJL` | 来源集合按用途重建，不能保留“除目标外全选” |
| `MACHINE_TYPED_SOURCE_SCOPE_INVALID` | 查父类表和两个采集适配器 | 同步父类，按已核验子类重新发布受影响类型 |
| 全部 `MACHINE_EXECUTION_GATE_BLOCKED` | 读取 active release 的逐项 reason codes | 未核验项保持 blocked，不改造成 pass |
| `MACHINE_ATOMS_INCOMPLETE` | 查模型 `modelStatus`、`executionFailureCode`、引用与原子完成状态 | 区分调用/合同失败和真实缺证，不先加来源 |
| `PRECOMPUTED_INFERENCE_DEPLOYMENT_REVISION_REQUIRED` | 读取实际模型配置和部署版本 | 登记真实不可变部署版本，API/worker 同步透传 |
| 第一次模型成功、第二次 `TRANSPORT` | 连续两个 `asyncio.run` 合成调用，记录异常类型 | 按事件循环隔离 AsyncClient；不要先查提示词 |
| `/v1/models` 200 但生成失败 | 查真实请求、响应协议、预算、客户端结果映射 | 分别定位生成、传输、结果映射，不能只换模型 |
| 科室提交审核冲突 | 按 eventName 统计启用 profile | 不同事件不合并计数，真实重复才冲突 |
| 镜像加载成功但业务失败 | 读实际运行镜像 ID、容器 StartedAt、真实请求 | 区分包、运行版本、配置、业务四层 |
| 线上是否还需手工拷贝 | 比较运行镜像和包内 manifest | 同版本已健康切换则不需要 |
| Docker 别名检查失败 | 比较原别名集合及当前容器短 ID | 允许 Docker 自动追加的当前短 ID，不丢原别名 |
| 读取目录后配置事务失效 | 查目录读取是否 rollback 了外层事务 | 先完成目录读取，再加配置锁 |
| 应用账号无法写 `/root` | 改容器 `/tmp` 临时备份后 docker cp | 宿主机 root-only 留备份，不扩大目录权限 |
