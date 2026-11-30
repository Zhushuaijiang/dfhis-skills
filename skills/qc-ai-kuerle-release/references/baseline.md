# 已验证基线（2026-11-06，历史信息）

下一次必须先读取现场实际版本，以下仅用于比较，不是强制目标版本。

- 现场：`root@172.21.43.50`，经 `Administrator@119.3.123.58:2288` 跳板。认证使用用户已提供或已配置的受保护凭据，技能不保存密码。
- 医院：`XJ-KUERLE-YGT`；HIS 应用 `04`；HIS 来源 `http://172.21.43.53:8015`、`http://api.his.com`。
- 部署根：`/root/his-zhinengti/HIS智能体镜像-arm64`。
- qc-server：`qc-server:release-20261106-11f8b3e3-arm64-r11`。
- ETL：`medqc-etl:release-20261106-11f8b3e3-arm64-r3`。
- 初始化器：`qc-ai-compose-init:release-20261106-11f8b3e3-arm64-r3`。
- 运行 50、归档 60、门诊 5 已重新发布并回读；真实门诊和住院事件均取得实际结果，未写 HIS 正式评分。
- 22 个近全量字典来源模板已专项修复；其他模板保留。出院记录 22 项含 `ChuYuanJL`，入院记录 7 项含 `RuYuanJL`。
- VTE 未启用；医生完成事件因缺少合法质控类型未启用。首页/APG/客户端发布不属于本次基线。
- 最终离线包：`release-20261106-11f8b3e3-kuerle-arm64-r11.tar.gz`，SHA256 `f2cff3ca7fb00754baa9dd72228b75b8e214b34a2dbc5af68f573f0e3caa5733`。
- 基础源码 `11f8b3e38bf958153fcb18cc17a2f98ee154bea3` 与后续受审 overlay 分开记录，不能当成同一提交的完整内容。

## 回滚证据位置

现场 `operations/` 下保留各次切换 journal、完整 inspect、回滚容器和来源修复 `before.json`。这些文件可能含环境或医院配置，只能留在现场 root-only 目录，不能进入技能包、公开日志或通用离线包。
