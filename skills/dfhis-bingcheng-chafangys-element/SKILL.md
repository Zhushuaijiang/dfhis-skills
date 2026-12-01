---
name: dfhis-bingcheng-chafangys-element
description: 设计、修改或评审 DFHIS 病区医生站病程记录「病程信息」弹窗所选医生落库并自动填入病历元素（查房医师姓名）时使用；也用于病程模板内置元素按名称绑定、修改病程记录标题、批量新增病程、导入病历、病历元素库登记元素、给 ws_binglijl 记录加列、DTO_WS_BingLiJl 加字段的相关需求或排障。触发词：病程记录、查房医师、查房医师姓名、主治医师元素没自动提取、病程信息弹窗、修改病程记录标题、批量新增病程、编辑抬头、bianJiTt、insertCourse、contentData、moBanXuanZe、selectBingChengXx、BingChengBase、updateBingChengMc、mb_zsk_shujuyuan、ws_binglijl、DTO_WS_BingLiJl、chafangysxm、ZSK_ZhuZhiYS、元素树双击插入。来源工单 DFHIS-33378（2026-12-01，塔城市人民医院；已交付开发测试）。
---

# 病程记录「查房医师姓名」元素自动提取

口径以本文件为唯一来源。状态：**已交付开发测试**（2026-12-01，交接麻利旺）；实际改法与验证见文末「修法与验证（已交付）」。

## 适用场景

- 病区医生站写查房记录：模板选择后弹「病程信息」，选了医生，标题前面带上了医生姓名，但正文里的医师元素还是空的占位符（没自动提取）。
- 事后在「修改病程记录标题」里换了修改人，正文里的医师不跟着变。
- 同类可复用：给病程模板新增一个「取本次弹窗所选值」的内置元素；给 `ws_binglijl` 记录加列并让保存、列表自动贯通；在病历元素库登记新元素。

## 错误做法

- 字面理解「自动提取 = 数据绑定」，去新增 `mb_shujubd` 数据绑定行 + 动态查询 SQL：这个值来自本次弹窗选择、不在库里可查；每个环境都要配 SQL，每次打开文书多一次 Feign 调用。
- 只改模板，把「主治医师」换成别的现有元素：现有医师元素的值是患者的主管/主治医师，不是本次所选医生。
- 先发服务、后加列：实体加了属性而列不存在，该实体的所有查询都会报列不存在。
- 只重编 `lc-bingliku`、不重编 `winbff-jichufw`：BFF 透传的是共享 DTO 的旧快照，保存时新字段被丢掉。契约与快照排障见 `dfhis-shared-api-contract`。
- 改业务仓里废弃的 `*-api` 副本（工作区红线）；以主检出（hnxx 线）的前端代码为准（`getShuJuBdData` 在 RC 返回的结构与 hnxx 线不同，一切以 RC 基线为准）。

## 页面归属与现状链路（RC 基线实读，转录自需求合同）

- 页面所有者是 `df-web-zhuyuanysz` 的 `src/pages/bingRenTabs/bingLiWenShu/`；门诊医生站 RC 线没有同型弹窗；连续记录、文书流程没有医生选择。
- 四个入口共用「病程信息」：
  - 模板选择：`dialog/moBanXuanZe/index.vue`（`setTemplate`，665-703）；
  - 批量新增病程：`components/wenShuTree/batchAdd/selectBingChengXx.vue`（`handleSubmit`，232-309）+ `batchAdd/index.vue`；
  - 导入病历：`components/wenShuTree/index.vue`（`selectBingLiXx`，1103-1125）；
  - 修改病程记录标题：`dialog/updateBingChengMc.vue`（76-131）+ `js/BingChengBase.js` 的 `updateBingChengMc`（2013-2050）。
- 根因（代码层）：医生下拉 `props {key:'ZHIGONGID', value:'ZHIGONGXM'}`，选中后整行进 `formData.yiSheng`，但只在模板类型「编辑抬头」`bianJiTt=1`（或未定义走默认分支）时把 `ZHIGONGXM` 拼进标题，医生 ID 被丢弃；记录没有对应列；修改标题弹窗只回姓名。
- 保存链按名拷贝：前端 `getBaoCunSJ` 深拷贝整条记录提交 → `winbff-jichufw/bingli/saveBingLiJl`（BFF 原样透传共享 DTO）→ `lc-bingliku` `BingLiJlController.saveBingLiJl` → `ConverterUtil.beanConverter(DTO, DO)` → `beanConverter(DO, 实体)` → `bingLiJlRepository.save`；批量新增 `saveBingLiJlList` 直接 `beanConverter(DTO, 实体)`。版本链保存：旧行作废、插新行。
- 列表 `getBingRenBlJl/getBingLiJlByConditions` 用 `DfProjections.bean(DTO, 实体根, ...)`：实体加属性即自动带出，服务层、仓储不用改（先例 DFHIS-30220 给 `ws_binglijl` 加 `waiBuId/laiYuan`，提交 `a0f4b344`，只改共享 DTO + DO + 实体）。

## 病程内置元素按名称绑定机制

- 插入病程：`BingChengBase.selectTemplate` → `addBingLiJlRecord` → `bingLiByMoBanID` → `showMbKjNR` → `showMoBanYeMeiNR`（827-942）：`contentData = [{name, text}, ...]` 加数据绑定结果后交给 `insertCourse`，按元素名称填值。「病程标题 / 记录时间 / 病程时间」就是前端直接提供的三个内置元素。
- 打开未完成病程（`wenshuzt===0`，`xianShiBingChengJL` 471-587）每次都重绑；已完成的不重绑。
- 「修改病程记录标题」现状只改内存记录与文档，随下一次保存落库，不触发即时保存（对「病程标题」元素同样如此）。
- 已运行期证实（DFHIS-33378 交付轮）：真实 RichEdit 里同一病程插入两个「查房医师姓名」元素后按名绑定，两个元素都被填入同一姓名（`fieldCount=2`，读回值一致），同名多元素可被一次绑定。

## 病历元素库与设计器

- 元素库是 `df_bingli.mb_zsk_shujuyuan`。152 现网「主治医师」`xiangmudm=ZSK_ZhuZhiYS`，文本型系统元素（`xitongbz=1`），同目录还有「主管医师」「住院医师」。
- 模板设计器 `df-web-mobanbjq` 的 `moBanWh/compoments/editorDesign.vue`（RC 388-420）只能从元素树双击插入：`inputFields.create(pos, {code: xiangmudm, name: xiangmumc, ...})`。**必须先登记元素**，模板维护人员才能把它放进病程模板；医院模板换成新元素属实施配置，不是代码交付物。

## 方案口径（决策台账 D-01 至 D-07）

1. **记录加两列**：`df_bingli.ws_binglijl.chafangysxm varchar(200)`（查房医师姓名）、`chafangysid varchar(50)`（查房医师ID），均可空。列类型口径取 152 现网同类列：姓名类 `jilurenxm/xiugairenxm/shenherenxm` 均 varchar(200)，ID 类 `jiluren/xiugairen/shenheren` 均 varchar(50)。实体、DO、共享 DTO 用同名驼峰属性 `chaFangYsXm`、`chaFangYsId`。
2. **元素登记**：「查房医师姓名」登记为系统文本元素，与「主治医师」同目录同属性，幂等 insert；运行期按元素名称绑定，不新增数据绑定服务或动态查询 SQL。
3. **绑定条件**：只有医生姓名被拼进标题时（`bianJiTt=1` 或默认分支）才保存并绑定；`bianJiTt=0/2` 医生不可选，两列为空、不绑定，避免把上一个模板残留的选择带进不该带医生的病程。
4. **修改病程记录标题**：沿用「随保存落库」的现状语义，只新增「重绑该病程内全部查房医师姓名元素 + 更新记录两字段」；弹窗 `props.key` 要改成 `ZHIGONGID` 才能拿到 ID；清空修改人则元素与两列一并清空。
5. **契约先行**：先改共享仓 `df-his-api`（`dev`）`mic-lc-bingliku-api` 的 `DTO_WS_BingLiJl`，发布 SNAPSHOT 后消费方重新编译。
6. **导入病历**：复用同一「病程信息」弹窗，只顺带保存两列，不做元素重绑。
7. **范围**：只限病区医生站；「选择历史病历」新增病程的路径不选医生，不改；不改保存时机，不新增参数和开关。

**上线顺序硬约束**：数据变更（加列 + 元素登记）→ 发布 API 快照 → 发布 `lc-bingliku` 与 `winbff-jichufw` → 发布前端 → 模板放置元素。

## 验收矩阵（写测试前对齐）

| 场景 | 期望 |
| --- | --- |
| 模板选择选医生（`bianJiTt=1`） | 标题为「医生 + 模板名」，`chaFangYsXm/chaFangYsId` 为所选值；`bianJiTt=0/2` 时两字段为空 |
| 批量新增、导入病历的病程信息弹窗 | 弹窗结果带两字段；待保存 DTO 两字段为所选医生，非病程类型为空 |
| 新增病程绑定元素 | `insertCourse` 收到的 `contentData` 含 `{name:'查房医师姓名', text:姓名}`；未透传医生时不含该项 |
| 打开未完成病程重绑 | `wenshuzt=0` 且 `chaFangYsXm` 非空时提供绑定项；姓名为空或 `wenshuzt≠0` 时不提供 |
| 修改病程标题换人 | 节内多个同名元素全部设为新姓名，「病程标题」仍被设置，记录两字段同步更新；清空修改人则元素与两字段清空 |
| 兼容 | 模板无该元素、未选医生、历史病历路径、连续记录、文书流程行为与现状一致 |
| 后端 | 真实 Hibernate + H2 下列 `chafangysxm/chafangysid` 往返一致；保存链按名拷贝到实体；共享契约候选 `javap` 能看到四个 getter/setter |
| 数据变更脚本 | 任意已含「主治医师」元素的环境执行两次均成功，两列存在、元素恰 1 行 |

## 本地验证注意

- 主检出 `df-web-zhuyuanysz` 当前在 hnxx 线（`release_2.15.3_hnxx_260122`），`node_modules` 按 hnxx 线安装（vue 2.7.14）；RC 锁 vue 2.6.12 且缺 `@df_scope/df-bui`，jest 需 mock 该模块。基线文件要先导出到任务目录再核对。
- 测试形态：纯函数用 `node:test`，方法与组件用 jest（真实方法 + mock 依赖）；数据变更脚本在本地 PG 执行两次验幂等。
- 本机 JDK 8（`~/.local/bin/gradle` 封装 Gradle 6.8.3）、JDK 11 可用；沙箱内 `df-his-api`、`df-mic-bingliku` 能否离线 Gradle 构建尚未探测。

## 关联技能

- `dfhis-wenshu-tree-bottom-clip`：同一页面（`df-web-zhuyuanysz` 病历文书 `BingLiWenShu` / `WenShuTree`）的布局裁切与无 Jest 仓的样式回归写法。
- `dfhis-shared-api-contract`：共享 DTO 加属性的契约仓归属、快照发布与消费方重编。
- `dfhis-data-change-sql`：加列 DDL 与元素登记 insert 的数据变更字段写法。
- `dfhis-cross-app-patient-context`、`dfhis-richedit-qiankun-sandbox`：病历文书跨应用打开与编辑器空白类问题。

## 证据与边界

- 来源：工单 `DFHIS-33378`（【塔城市人民医院】书写病程记录时主治医师这个病历元素没自动提取，父项 `ORIGIN-11834`，Project=云HIS项目，`todo_pool` 认领）的 `PRD_AND_CODE_ANALYSIS.md`（2026-12-01 14:20，`ready_to_build`，`blocking_questions` 为空）与 `CONTINUITY.md`。
- 修复已落地并交付（见文末「修法与验证（已交付）」）：三仓提交、流水线 `stage=ready`、云效「开发测试」；整链「新增病程→选医生→保存落库」UI 主流程仍未自动化验证，归测试环境部署后端并执行 SQL 后复验。
- 现网数据（列类型、元素库行）是 2026-12-01 14:10–14:11 的只读查询；代码行号对应 RC 基线，评审轮未重读源码、未跑任何东西。
- 线上状态（2026-12-01 17:00 后回读）：开发测试，交付评论 `24690683`，另有一条发布包命名补充评论。用户在本单给了一条长期指令——每个需求都必须强制通过 SQL 发布拦截规范（`--file` / `--work-item` 双门禁与发布包命名见 `dfhis-data-change-sql`），并于 17:17 要求门禁通过后做代码 review；二轮审查产生新提交时回填本节。


## 修法与验证（已交付）

**提交**（提交信息均为工单完整 URL）：
- df-web-zhuyuanysz `feature-DFHIS-33378` = `0a187a9e5e392635b9c9405adc1ab0e218ae1948`（基线 RC_2.16.1_250514 edec9e33e）
- df-mic-bingliku `feature-DFHIS-33378` = `9dc3b337c8a29dd8594b8b78456af98a29fd8e84`（基线 RC 69407e90）
- df-his-api `dev` = `34c2e710de70e5bcf9eede572ffdbfe32e864d9e`（origin/dev 回读已含）；`mic-lc-bingliku-api` SNAPSHOT 已 uploadArchives

**实际改法**：与方案口径一致。前端新增纯函数 `js/chaFangYs.js`（CommonJS，导出 CHA_FANG_YS_ELEMENT / extractChaFangYs / normalizeChaFangYs / pickChaFangYsForBianJiTt / buildChaFangYsBindData），模板选择、批量新增、导入、新增记录、打开未完成病程、修改标题六处按它取值/绑定；病程基类 5 个方法末尾追加 `chaFangYs` 透传；修改标题弹窗 `props.key=ZHIGONGID`、启动器加第 5 参传当前 ID。后端仅 DTO/DO/实体各 +2 个 String 属性 + 三方言 SQL 留档，服务层/仓储/BFF 零改动。

**验证**：
- 流水线 his-deliver `stage=ready`：6 项检查全绿（含仓外独立合同检查与编码方自写测试），Kimi 两轮评审 pass，GLM-5.4/Kimi 3.1 Pro 真实回执。
- 前端：独立合同检查 32 项（基线 32 红、候选全绿，`@babel/parser` 抽取真实方法配假 this）；候选 jest 3/3、node:test 7 通过；RC 锁文件依赖（vue 2.6.12）下 `yarn build` 通过。
- 后端：`BingLiJlChaFangYsTest` 4/4——真实 Hibernate+H2 列 `chafangysxm/chafangysid` 映射与往返、`DfProjections` 实体根投影带出新属性、单条/批量保存按名拷贝进实体；**已发布快照**下 `--refresh-dependencies` 复跑仍 4/4，且 javap 核验新解析 jar 含新属性；winbff-jichufw 随新快照编译通过。
- 数据变更：本地一次性 PostgreSQL 14.24 实跑两次（加列 + 元素登记）幂等；云效「数据变更」字段 = 附件 = 库内 docs/sql PG 脚本逐字一致。
- 运行期：152 真实壳 devDebug 挂最终 dist，可打开病程记录页签与编辑器；同名多元素按名绑定已验证（见上）。**整链「新增病程->选医生->保存落库」UI 自动化未完成，runtime_ui=not_verified**，归测试环境部署后端+执行 SQL 后复验。

**云效回写**：评论 24690683；附件 DFHIS-33378.sql（2508B）；客户端变更=df-web-zhuyuanysz：feature-DFHIS-33378，服务端变更=df-mic-bingliku：feature-DFHIS-33378 / df-his-api：dev；状态开发测试，负责人=唯一参与人=麻利旺（临床组当前迭代负载最低）。

**剩余风险**：MySQL/Oracle 方言脚本未实机执行；塔城模板放置新元素属实施配置；整链运行态待测试环境复验。

**本轮新踩的坑（复用价值高）**：
- 本地 dist 静态服务必须**代理 /api 到真实网关（152 走 8015 nginx，不是 :9000 直连）**，只做 SPA 回退会让所有接口返回 HTML，页面表现为「暂无数据 + 提示 undefined/服务错误」。
- Playwright 里给 `evaluate` 传「字符串函数 + arg」参数不生效，目标值要内联进表达式字符串。
- df-web-zhuyuanysz RC 构建有 Vue 版本守卫：用其它线的 node_modules（vue 2.7.14）会报 `Revalidate the native prop type adaptation before changing the pinned Vue version`；必须按 RC 锁文件装依赖（本机 `yarn install --frozen-lockfile` 15s 可装）。
- his-deliver 计划若没给「正确标识符样例」，编码模型会反复猜错（本次 `DfProjections` 包名连错两轮）；R1 评审能抓住被弱化的测试。大上下文单轮编码易超时，备拆单计划。
