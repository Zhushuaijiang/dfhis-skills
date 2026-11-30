# ETL独立来源与注册程序升级

新版适配器为 `dfhis-etl-rules/1`。HIS临床资料与原评分配置只经外部接口视图由ETL同步，Node不直接连接HIS业务库。源配置变更须重新捕获/审核/发布；新院不能沿用本院ID和批准状态。

能力探测必须确认节点七表/不可变及激活守卫、ETL独立配置任务、新版来源适配器、产品许可和审核主体均就绪。首次部署包含节点SQL及HIS源视图，不是只更新平台Alembic或上传三个镜像。API、批处理worker和ETL必须协调升级且不能中断在跑批次。

`section_presence.v1`、`section_max_length.v1`和`first_visit_applicability.v1`是固定白名单执行器，不是自动生成的医院规则。仅真实持久QC定义、严格参数和实际来源证据经过独立审核后可执行。原NULL、字符串“0”、常量或默认补0不能当原整数；NA不能当临床通过。字数单位是Unicode码点。

文本版本保留v2，含程序的编译版本显式v3。HIS以v3身份请求取得结果，本地核原文、原评分合同和可信投影，不向QC传临床上下文补证。旧embedded ETL回执只能作为历史证书，交付必须验证当前fresh来源。

在线工具沿原capture/import/match/review/validate/compile/publish/readback流程运行；独立attest必须来自真实获授权且不同的审核主体，不以另一字符串用户名冒充身份。只有一个可用主体或产品未开通时保留明确未就绪状态，不改许可/建管理员绕过。

部署和真实验收是独立状态；本技能zip不包含医院profile、密钥、临床病例或现场release，不证明某医院已经部署。

程序定义复用现有QC维护字段，具体格式见 [注册程序存储](registered-programs.md)。保存不等于审核或激活。
