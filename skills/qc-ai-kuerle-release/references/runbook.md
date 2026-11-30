# 最短发布与部署流程

目标：能只改配置就不换镜像，能只 overlay 一个文件就不全量重建，能一次验证就不重复排队。

## A. 线上更新

1. **定界**：记录医院、主机、用户目标、目标提交或 overlay、实际容器和 Compose。区分“只读核对”“配置修复”“线上切换”“只生成离线包”。
2. **预检**：真实镜像/容器 ID、健康、挂载、环境、网络别名、入口、动态 IPAM、批次门禁。保存 root-only inspect；敏感信息不回传。
3. **先小后大**：先只读 SQL、配置 API、模型元数据和合成请求，再决定改源数据、ETL、采集器、运行代码还是提示词。不要因为旧会话长时间排查就跳到大范围改代码。
4. **构建**：FROM 当前镜像，最小文件 overlay。目标 Python 编译核验，非目标文件逐字节比较；共享 API/worker 使用同一镜像。ETL 必须同时覆盖实际安装路径。
5. **切换**：执行 `scripts/switch_release.py --plan <private-plan.json` 预检，确认 `status=dry_run` 后用 `--execute`。旧容器和原配置保留，失败自动回滚。不能直接 `docker-compose up` 覆盖回滚容器。
6. **持久化**：Compose 只改目标镜像和必要透传字段，校验 `config --quiet`。保留医院、模型、MinIO、来源、VTE 和审核策略。
7. **业务验收**：真实 `get_source_options`、映射回读、真实门诊/住院事件、模型合成调用及能力清单。只有真实终态才能报完成。

## B. 只做离线包

1. 读取已部署镜像和 ID，不从旧 tar 或干净源码猜“最新”。
2. `docker save` 七镜像：qc-server、ETL、初始化器、platform、Web、PostgreSQL、Redis。API/worker 可共用同一 qc-server 镜像。
3. 更新 `BUILD-MANIFEST.json`，区分基础源码提交与实际 overlay，不把 dirty 工作树伪称一个提交。
4. `gzip -t`、SHA、`docker load` 回读全部标签及 ARM64 架构，执行包内 `load-images.sh`。
5. 检查脚本 LF、无 `._*`、无 `.env`、无凭据、无患者数据。再生成最终压缩包并做内外层 SHA 校验。

## C. 线上与包的关系

线上先完成最小 overlay 切换时，完整包只是同版本的交付和备份，不需要用户再手工拷贝更新。新部署才使用完整离线包；新医院数据仍在本院生成，不能拿库尔勒数据库快照或审核实例移植。

## 版本与配置

- `references/baseline.md` 只记录已验证历史基线。下一次先读实际运行镜像，不直接复用 r11/r3。
- Compose 的模型部署版本必须同时透传给 API 和 worker。`model_deployment_revision` 是不可变部署标识，不是模型名或权重哈希；权重改变要显式换版本。
- 完整 Env、数据库备份和 inspect 只留在现场 root-only 运维目录。技能包和离线包不包含这些资料。
