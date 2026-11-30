---
name: dfhis-data-change-sql
description: 编写、评审或回写 DFHIS/HIS/医共体需求的「数据变更」SQL 时使用；覆盖云效数据变更字段内容规范、PostgreSQL 简洁 DDL/DML 写法、字典/参数/规则种子脚本、附件与字段一致性、交付前自检与门禁脚本（check_data_change.py，发云效/上传附件前必须退出码 0）。出现「脚本在附件」「见附件 xxx.sql」「do $$ 匿名块」「begin/commit 包裹」「存储过程/函数套 SQL」等写法时，用本技能纠正为可直接执行、可读的普通 SQL。也用于「找出加过索引的需求」「索引清单/索引审计」「评估 create index 是否有问题」这类全量只读盘点。加宽/重建 CHECK 约束（约束名不符、SQLSTATE 23514、值域枚举扩容）时同样适用。跨 schema / 可选 schema DDL（如 ALTER TABLE IF EXISTS、多 owner 执行与锁提示、非超管只读校验用 pg_catalog 替代 information_schema.columns 防漏表）时同样适用。种子/字典落库验收（逐表 count 对账、消费方 SQL 原样 join、分组求和对账、「按设计跳过」与漏插的区分）同样适用。发布包整合/上线脚本打包（多库多账号拆分、自动段/医院个性手工段分离与机器可读 manifest、移交上游安装器的脚本去重、首装与增量分场景、与现网参考库逐表逐列校准、排除测试与一次性脚本、触发器省略补偿、授权矩阵比对与跨 schema 授权口径、验收 SQL 实列核对、参考库导出种子环境字面量参数化与消费方真实参数核对）同样适用。
---

# DFHIS 数据变更 SQL 规范

来源：2026-10-22 用户明确要求——「SQL 变更不要写这么复杂，正常的 DDL/DML 语句就行了，不要一个 begin/commit 里套很多个 SQL、SQL 里套存储过程套函数，就是很普通的 update 的语句，包裹的看不懂」；「云效里的数据变更最好不要放附件，直接放数据变更字段里」。同一天连续三轮返工：先在 DFHIS-31833 上被指出，再被点名「这些类似需求都有这个问题」（32047 / 31946 / 32300 / 32270 / 32099），最后又要求「清理三份仓库 SQL 的 begin/commit」。**2026-10-27 再次复发**（DFHIS-32736/32724/32587/32171，用户原话「不要使用 begin ... 这种写法」「不能把脚本上传在附件里」），随后全量扫了近 2 个月 1357 条需求/缺陷、整改 68 条，配方见第五节。

## 一、硬性规则

1. **只写普通 DDL/DML**。允许：`alter table` / `create index` / `comment on` / `insert` / `update` / `delete` / 只读 `select`（校验）。禁止：`do $$ ... $$` 匿名块、`create function`、`create procedure`、触发器、`begin ... commit` 包裹、动态 `execute` 拼接 SQL。
2. **目标是 PostgreSQL**。用 PG 语法：`add column if not exists`、`comment on column ... is '...'`、`current_timestamp`、`insert ... select ... where not exists`。不要写 Oracle/MySQL 方言（`number`、`varchar2`、`sysdate`、`dual`）。注释统一用 `--`。
3. **云效「数据变更」字段直接写 SQL 正文**。禁止写「脚本在附件」「见附件 xxx.sql」「已上传云效附件」这类指针；字段必须让人一眼看出要执行什么。
4. **附件只是备份**。内容必须与字段完全一致；旧附件不能删时，在评论里写明「以本字段 + 新附件为准，旧附件作废」。
5. **三处一致**：`数据变更` 字段 = 附件 = 仓库内 `sql/` 或 `docs/sql/*.sql`。字段与附件不一致会被测试打回，见 `dfhis-reopen-lessons` 教训 1。
6. **可重复执行**。用 `add column if not exists`、`insert ... select ... where not exists` 实现幂等；种子数据「不存在才插入」+ 必要时一条 `update` 收敛。
7. **不越权写业务数据**。需求只要求加列/加参数/加字典项时，不要顺手 insert 业务行；业务数据维护写成注释里的示例 `update` 并注明「执行前替换为真实 ID」。
8. **租户与命名**。主数据（字典/参数）按 `tenantid = '0'` 交付；表名带 schema（`df_zhushuju.gy_canshu`）时保持与现场一致，不确定就沿用需求已有脚本写法，不要臆造 schema。

### 例外

确实无法用普通语句表达时（例如必须取会话级 advisory lock 的 CDSS 规则初始化），允许**单层、无自定义函数、无动态 SQL** 的最小 DO 块，并在交付评论里说明为什么普通语句做不到。不允许把大量判断、循环、函数嵌套进 DO 块。

## 二、写法对照

反例（`do $$` 匿名块判断列是否存在再 alter）：

```sql
do $$
begin
    if not exists (
        select 1 from information_schema.columns
        where table_schema = 'df_shenqingdan' and table_name = 'yj_jianchasqd' and column_name = 'bingrencw'
    ) then
        alter table df_shenqingdan.yj_jianchasqd add column bingrencw varchar(10) null;
    end if;
end $$;
```

正例（PG 原生幂等语法，一行一条）：

```sql
alter table df_shenqingdan.yj_jianchasqd
    add column if not exists bingrencw varchar(10) null;

comment on column df_shenqingdan.yj_jianchasqd.bingrencw is '病人床位（冗余，病人信息同步刷新）';
```

- 反例（`begin/commit` 里套一堆 SQL + 发布断言 DO 块）→ 正例：拆成若干条独立语句依次执行，断言改成脚本末尾的只读 `select` 校验查询。
- 反例（`insert ... where not exists` 之外再套 `if exists` 守卫 + `raise exception`）→ 正例：只保留 `where not exists` 幂等守卫；占用冲突在脚本注释里写「若目标 ID 已被占用需人工确认」。
- 反例（EasyRules/CDSS 规则种子：三层 `if exists ... raise exception` 防占用）→ 正例：普通 `insert ... where not exists`，把「不同租户 ID 冲突需人工处理」写进注释。源案 DFHIS-31833。

### 必须避开的坑

**1. 改老需求的脚本，权威版本在需求分支，不在 RC/release 副本。**
2026-10-22 DFHIS-32099 实证：把脚本简化后内联进「数据变更」字段时沿用了 `RC_2.16.1_250514` / `release_*` 上的旧副本，写的是 2026-08 误建列名 `tuiyaowyyy`；实体 `YZ_YiZhuZx.tuiYaoYy` 与 09-07 重打开修订版用的都是 `tuiyaoyy`，只有需求分支/hotfix 分支带修正。字段和附件已发更正评论返工一次。
正确做法：动老需求脚本前，先 `git show <各分支>:<path>` 逐分支 `grep -c` 关键列名/关键值，确认哪条分支是最新修订版，以需求分支或 hotfix 分支 tip 为底稿；RC/release 上的旧副本单独记为待 cherry-pick 项。

**2. 「老列存在才回填」不能写成普通 UPDATE。**
PostgreSQL 解析整条语句，`update t set new_col = old_col` 在 old_col 不存在的库上直接 42703 报错，不是运行期才跳过。不要为这一句恢复 `do $$` 块：把回填写成脚本末尾的**注释语句 + 执行条件说明**（「若现场执行过旧脚本，手动执行以下三句」），脚本主体保持到处可跑。

**3. 种子 INSERT 先对现场库核 NOT NULL 列，本地 Docker 基线通过 ≠ 现场能插。**
2026-11-09 DFHIS-32978 实证：`gy_canshu` 参数种子在本地 Docker PG 校验通过，到 152 真库执行 23503——`xitongbz`、`zhujianid` 均 NOT NULL 而脚本没给（zhujianid 补 `<单号>_01` 序号，xitongbz 沿用存量行惯例值）。本地 Docker 基线的表约束可能与现场不一致，INSERT 类语句交付/执行前先 `information_schema.columns` 查目标表的 `is_nullable`，缺省列一律显式补值。

**4. 参数种子补丁：收敛条件与 SET 列必须一一对应，业务键无唯一约束时不能用 ON CONFLICT。**
2026-11-10 DFHIS-32963 B23 `gy_canshu` 参数种子复核实证（种子原文与 W32 补丁均踩到）：
- 错误写法：`SET canshuzhi = '', queshengzhi = '' WHERE ... (canshuzhi IS NULL OR canshuzhi <> '' OR ...)`——本意“收敛为默认空值”，实际会把医院已配置的来源=1/2 值一起清空；开通后重跑还会静默关闭功能。
- 更隐蔽的写法：多列空白条件用 `OR` 串起来、再一次性 `SET` 多列为空——只要一列是 NULL/空白，另一列的非空值也会被连坐清空（`canshuzhi` 有值、`queshengzhi` 为 NULL/空串是常见现场形态）。写“仅收敛空白/非破坏”之前先用真值表逐列代入验证，不只看注释。
- 正确做法：**逐列独立 UPDATE**（`SET canshuzhi = '' WHERE ... AND (canshuzhi IS NULL OR btrim(canshuzhi) = '')`；`queshengzhi` 同理），或收敛条件用 `AND`（仅当目标列全部已空才执行）；开通段写 `canshuzhi` 时同时把 `queshengzhi` 置空（消影子值）；B 段后禁止重跑 A，关闭走回滚。
- 幂等：152 `df_zhushuju.gy_canshu` 的业务键（`yingyongid + canshuid + tenantid`）无唯一约束、PK 是 `zhujianid`，`ON CONFLICT (业务键)` 会因无匹配约束报错；用 UPDATE-first + `INSERT ... WHERE NOT EXISTS` 兜底（行缺失 INSERT 默认注释，按执行包要求 P1=0 行时停止、不自行建行）。WHERE 必须带 `yingyongid`/`canshuid`/`tenantid`；152 无 `yuanquid` 列，199 执行前用 `information_schema.columns` 复核列结构。
- 回滚：用执行前 P1 回读值填 `__PREV_VALUE__` / `__PREV_QUESHENGZHI__` 占位符（原值 NULL 用 NULL 变体），A/B/RB 各段加批次 START/END 标记。参数两列语义见 `dfhis-default-value-parameter`，VTE 场景见 `dfhis-bingrenlb-vte-display`。

**5. 加宽 CHECK 约束：必须按实库约束名删除，新增更宽的 CHECK 不会放宽值域。**
PostgreSQL 对同一列的多条 CHECK 取交集，`DROP CONSTRAINT IF EXISTS <猜的名字>` 一个都不命中时脚本照样 exit 0，运行时继续 SQLSTATE 23514。交付前用 `pg_constraint` + `pg_get_constraintdef` 回读实库的真实约束名与定义，只删已识别的旧约束、同事务内建新约束并回读；本地 stub/夹具的约束名必须逐字复刻实库，否则验证假绿。完整案例（152 `ck_vte_pgrz_lx` 漏删）、回滚原子失败判据与演练配方见 `qc-ai-vte-rules`「CHECK 约束加宽迁移与回滚验证」。


**6. 种子行可能被同名残留静默跳过：「0 行插入」不等于「已落库」，必须回读行数。**
2026-11-13 DFHIS-32963 VTE 字典种子实证（152/199）：种子用 `insert … where not exists`，而部分表的唯一键是 `(tenantid, 业务名)`（如 `vte_yufangcsfl` 的 `(tenantid, flmc)`）。199 环境残留的测试行 `QCTEST-FL-01/02` 占用了同名分类槽位 → 种子 INSERT **不报错、也不插入**（第二次执行同样报「0 行插入」，看着像幂等通过），实际缺 2 行分类，其下 7 条措施被挂到了测试分类下。若只看「脚本 exit 0」就宣称种子已落库，回读时才发现缺口。
- 正确做法：①`where not exists` 的存在性判据必须与表的**唯一键逐字对齐**（唯一键上含占位残留行的，判据不能只按业务名）；②执行后**逐表回读 count**（种子行数 vs 期望行数）并对账，不能只看「重复执行 0 行插入＝幂等」；③存在残留占槽时，在种子脚本里内嵌一条**自愈重挂 UPDATE**（按种子前缀把子行改指向本次种子分类），残留清理后重跑种子即自动归位，无需手工改数；④回滚脚本按种子前缀逐表 DELETE（**子表先删**），不碰测试残留行；⑤测试残留数据单独列清理计划——它会长期占槽并静默改变种子行为。
- 零 DDL 纪律：种子只 INSERT/UPDATE，不 CREATE/ALTER/TRUNCATE；交付前 grep 校验。

**7. 改视图口径时实取原 DDL，按列结构准备回滚。**
- 凭实体或旧脚本重写视图容易改变 `UNION`、`DISTINCT`、类型转换或关联口径。先用 `select pg_get_viewdef('<schema>.<view>'::regclass, true)` 取得目标库定义。调整筛选时只改目标分支，逐个核对同名变体（如 `_sg`）的既有语义。
- `CREATE OR REPLACE VIEW` 要求原有列的名称、顺序和类型一致，新增列只能追加到末尾。新增投影会参加 `UNION` 和 `DISTINCT` 判重。对照新旧查询，并用原先等价的多条来源记录和需要保留差异的记录各做一组回归。
- 脚本头部标明库、schema 和属主，视图变更按属主权限执行，文末以注释提供回滚。只改筛选时可用原定义替换。若回滚需删除新增末列，按依赖关系重建旧结构并恢复属主、授权和注释。DML 种子回滚逐表删除，先子表后父表。
- DFHIS-33285 中，两份病案导入视图放宽 `jiluly` 筛选即可读到目录行，病案同步还需要传递并保存来源。SQL 的只读差分覆盖了原有行数和合成去重样例，现场迁移及回滚需另行验证。[过敏史录入与病案同步](../dfhis-domain-zhuyuan-yizhu/references/dfhis-guominshi-luru.md#3-病案首页导入)

**8. 发布包整合不能照搬开发期累积的脚本：以现网参考库为准，按「目标库＋执行账号」拆文件，首装与增量分场景。**
2026-11-25 DFHIS-32963（VTE）实证：要把 HIS 侧 `docs/sql/01..16` 和 qc-ai 侧 `qc-server/migrations` 里 17 个 VTE 迁移打成一套发布包。

- **场景**：需求跨两个库（HIS `df_his` 与 qc-ai `medqc`），历史上按工位零散加脚本，现在既要给新医院首装，又要给已部署的医院增量升级。
- **错误做法**：把历史脚本按编号拼接；信脚本注释里的表数和口径（脚本记 23 表 344 列，152 现网实为 24 表 363 列）；按文件所在目录判断它改哪个库；只做了静态检查却在回执里写「已验证」。
- **正确做法**：
  1. 先取现网参考库的目录（表/列/视图/约束/索引/授权）逐项比对再定稿。这次比出 7 处分叉：旧视图脚本缺就诊表关联，会把 `hospital_id` 从院区退化成租户；菜单功能 ID 与现网撞主键；同名 CHECK 约束在两份脚本里名字不同；回填硬编码某个环境的主键前缀；5 张新表在现网没给主数据账号只读授权（发布包按「遗漏」补授；是遗漏还是有意未授未核，见第 8 点）。
  2. 一个文件只对一个目标库、一个执行账号（`df_yiliaogl` / `df_zhushuju` / `df_waibujk` / `qc_migrator`）；同一次升级跨账号，就拆成 a、b 两段。
  3. 分「全新首装」和「存量增量升级」两套执行顺序；增量段的内容必须已包含在首装脚本里，首装不跑增量段；执行前给只读预检 SQL，执行后给只读验收 SQL。
  4. 逐个读脚本里的 schema 前缀来定目标库——迁移目录里也有实际改另一个库的文件（本次 3 个 `add_vte_*` 迁移改的是 HIS `df_yiliaogl`）。
  5. 排除项写进「原脚本 → 去向」映射表并给原因：从未执行且已被取代的、测试造数/清理的、一次性迁移的、硬编码某环境主键和账号的。
  6. 去掉触发器和函数后，单列「省略项与补偿控制」（CHECK 约束、最小权限授权、应用层约束）；安全审计要求数据库层强制时，由 DBA 另开变更单。
  7. 验证状态如实写：本地容器起不来，就只写「静态词法校验＋禁用写法扫描＋与现网目录比对」，并写明未对真实库执行写操作。
  8. 授权按「角色×表×权限」全矩阵双向比：现网少授不等于遗漏，多授不是改进。表、列、约束、索引都对上，不代表授权对上。现网有而包里没有，首装环境会少授权，读链路报 42501；包里比现网多授，是权限放宽。用 `information_schema.role_table_grants`（或逐角色 `has_table_privilege`）导出现网矩阵，与包内 `grant` 逐项对账，矩阵写进证据文件。放宽项要么删到与现网一致，要么列进待确认决策并写明理由。同一次发布包的校验证据只比了表/列/约束/索引，授权只提了主数据账号 19→24 张一项（理由「便于运维回查」），没进待确认决策；现网保留项里还有 `df_bi` 对 `df_yiliaogl` 的 schema USAGE 等历史授权（df-web-vte `docs/ENVIRONMENT_REGISTRATION.md` 2026-11-16 节），包内没有对应 `grant`。这两项未核实，也未下结论。
     - **业务服务不得靠跨 schema 表授权拿别的域的数据**（2026-11-16 用户纠正，DFHIS-32963 VTE 归属迁移）：当时为了省一次接口调用执行了 `grant select on df_zhushuju.gy_keshi to df_bingli`，用户连否三次（「这很明显不对」「绝对不能这样调用」「绝对不行」）。正确做法是调归属服务的既有接口（如 `gy-jichufw`），不改归属服务、不新增重复接口；发现一处越权授权，要全量排查同类并列出剩余清单。ETL、BI 等既有只读通道不在此列，按现网矩阵对齐；「顺手多授一点便于回查」算待确认的放宽，不算改进。
  9. **安装器自动段与医院个性手工段分离 + 机器可读清单（2026-11-27 DFHIS-32963 `f9669fd` 实证）**：同属主主数据脚本既含标准化登记（仅 1 个环境占位符如 `__YUANQU_ID__`/`__QC_AI_BASE_URL__`）、又含医院个性化挂接（临床工作站菜单 ID、首批账号）时，不要混在一个文件里逼安装器或运维二选一；应拆为可自动段（`02a`/`02b`）与现场手工段（`02c`），占位符语句统一加 `NOT LIKE '__%'` + `EXISTS` 守卫保证未替换时安全写 0 行，并配套机器可读 manifest（步骤、属主、占位符、SHA-256）供安装器解析。已移交上游安装器或统一迁移链的跨库视图/目标库脚本直接删掉重复副本并在映射表写明归属，避免双源漂移。
  10. **README/回执里的只读验收 SQL 须逐列对照同包 DDL/INSERT 核对（2026-11-27 `0d278e1` 返工实证）**：重构提交后 3 分钟即因 README 中 `gy_dizhipz`/`gy_canshu` 验收查询列名不对二次返工；写验收 SQL 禁止凭记忆猜列名，须核对同包真实列（如 `df_zhushuju.gy_dizhipz` 实列为 `dizhipzid`/`dizhimc`/`dizhi`/`dizhilx`，`df_zhushuju.gy_canshu` 为 `canshuid`/`canshums`/`canshuzhi`/`queshengzhi` 且无 `zuofeibz`）。
  11. **参考库导出种子须全包扫环境字面量与消费方真实参数，占位符按有无默认值分两种守卫（2026-11-27 DFHIS-32963 `0dc2d24` 返工实证）**：
      - **错误做法**：只在主数据脚本（`02a`/`02b`）参数化占位符，把从参考库（152）导出的病历模板 `yuanquid='1'`（`08b`）和 OSS 桶别名 `'DCMB'`（`08c`）写死；参数种子按旧文档写了历史兼容参数（`病人列表_VTE信息栏_启用`），漏了前端实际消费的入口开关（`病人列表_VTE入口_启用`）；补占位符/参数后只改了 manifest 与 README 总览表，忘了同步同页顶部摘要和执行步骤表（`0dc2d24` 提交后 `README.md` §1 摘要仍留「4 项」、§2 步骤表 8/9 行占位符列仍留「无」）。
      - **正确做法**：① 写 `gy_canshu` 种子前逐项回读消费方源码核对真实参数名，并在脚本头注释写明改参后清 Redis 精确键名（见 `dfhis-canshu-getlist-cache`）；② 从参考库导出的所有种子（模板/OSS/字典）统一扫 `yuanquid`、桶别名、域名等环境敏感字面量——**无安全默认值的必填占位符**（如 `__QC_AI_BASE_URL__`、医院菜单 ID）用 `WHERE '__X__' NOT LIKE '__%'`（未替换安全写 0 行，fail-closed），**有通用默认值的可选覆盖占位符**（如模板 `__YUANQU_ID__` 回落 `'1'`、OSS 桶别名 `__OSS_BUCKET_ALIAS__` 回落 `'DCMB'`）用 `CASE WHEN '__X__' NOT LIKE '__%' AND '__X__' <> '' THEN '__X__' ELSE '<默认值>' END`，并在脚本末尾附目标库配置表回读校验（如查 `df_oss.bucket_manager` 核对 `bucket_id` 一致）；③ 增删参数、占位符或表列后全文件核对 DDL 表注释、manifest 与 README 摘要、总览表、步骤表、验收 SQL 一致（实证：`01-his-df_yiliaogl-tables.sql:232` 在 #21 追加 `binglijlid`/`xinzengbljlid` 两列后，表注释仍留 `(23 列)`、`README.md:20,107` 与 manifest 仍留 `363 列`）。
- 完整清单、映射表与只读验收 SQL 见 df-web-vte 仓 `docs/sql/release-DFHIS-32963/README.md` 与 `his-vte-init-manifest.json`（2026-11-27 `f9669fd`/`0d278e1`/`0dc2d24` 已入库并收敛为纯 HIS 侧正本；本评审未实跑，`evidence/` 仍为 11-25 拆分前产物）；VTE 侧三阶段执行顺序与上线防踩坑清单见 `qc-ai-vte-rules`「VTE 迁移/DDL 执行姿势」。

**9. 跨 schema / 可选 schema DDL 与非超管校验查询：用 `ALTER TABLE IF EXISTS`，校验改查 `pg_catalog` 别查 `information_schema.columns`。**
2026-11-26 DFHIS-33333（6 张 `ca_qianmingxx_*` 表 `qianmingyzhash` 扩容为 `text`）Code Review 返工实证（v1→v2）：
- **场景**：单份数据变更 SQL 同时改多个业务 schema 的表（如 6 表分属 6 个独立 owner，其中 `df_yiliaogl` 并非所有院区都部署，`local-standard` 仅部署 5 张），并在文末附只读校验 `SELECT`。
- **错误做法**：直接写 `ALTER TABLE <schema>.<table>`（未部署可选 schema 的院区整文件/事务执行直接报错中断）；漏写跨 owner 执行权限与锁说明；文末校验查 `information_schema.columns`（PostgreSQL 对该视图内置按当前角色权限过滤，非超管账号会静默漏查无权 schema 的表——`local-152` 非超管账号实测只返回 5 行，静默漏掉 `df_yiliaogl.ca_qianmingxx_ylgl`）。
- **正确做法**：
  1. 跨 schema / 含可选 schema 的表结构变更每条均用 `ALTER TABLE IF EXISTS <schema>.<table> ...`（PG 14.8 与 13.23 实测：即使整个 schema 不存在也只返回 NOTICE 跳过，不报错中断）。
  2. 多 schema 独立 owner 时，脚本头部注释写明使用超管（如 `postgres`）或按 schema 切换各自表 owner 执行；并提示即使 `varchar(n) -> text` 仅改目录元数据不重写表文件，仍需短暂获取 `ACCESS EXCLUSIVE` 锁、建议低峰期执行。
  3. 跨 schema 只读列型校验改查 `pg_attribute` + `pg_class` + `pg_namespace`（过滤 `a.attnum > 0 AND NOT a.attisdropped`，用 `format_type(a.atttypid, a.atttypmod)` 输出列型），`local-152` 非超管校验由 5 行补全为 6 行。

## 三、云效回写步骤

1. 生成简洁 SQL，落盘到需求目录 `sql/`（同时作为附件内容来源）。
2. 回写字段：`update_work_item` → `updateWorkItemFields.customFieldValues = {数据变更字段id: SQL正文}`。只改数据变更字段，不顺带动状态/负责人/参与人；增量交付用 `--append-data` 合并既有内容。
3. 上传附件作为备份（`create_workitem_attachment` 或 `upload_yunxiao_attachment.py`），内容与字段逐字一致。**2026-10-27 用户再明确：不要再给「数据变更」脚本传附件，脚本只写在字段里**；历史上已存在的附件删不掉，只能在评论里声明作废。
4. 读回校验：重新 `get_work_item`，确认「数据变更」字段文本与 SQL 正文一致。
5. 评论写明「字段已内联简洁 SQL + 旧附件作废 + 取值未变」，不要只发一句「已更新」。

### 三个自动拦截点（2026-10-27 接入交付流程）

门禁不靠自觉，已经挂在交付路径的三个必经动作上，不通过就走不下去：

| 动作 | 拦截位置 | 行为 |
| --- | --- | --- |
| 上传 `.sql` 附件 | `yunxiao-requirement-archiver/scripts/upload_yunxiao_attachment.py` | 先跑门禁；不通过直接 `exit 3`，提示"禁止把该脚本当附件上传"；通过时额外提示"正文必须同时写进数据变更字段" |
| 回写「数据变更」字段 | `update_yunxiao_completion_fields.py` | 写字段前对正文跑门禁；不通过 `exit 1` 并列出问题；只有脚本超 16,000 字符、数据库函数体等明确例外才可加 `--skip-data-change-gate` |
| 交付/发布流程 | `yunxiao-requirement-archiver`（交付前）、`his-workflow-harness`（Jenkins/deploy 前）、`requirement-delivery-flow`（Delivery Closure）、PRD 模板 6.4/10 清单 | 流程文本强制"先写字段+过门禁，再评论/附件/回写/发布" |

任何一环失败都不得声称交付完成；把门禁输出原样贴进交付评论或 PRD 证据表。

### 字段长度上限 = 16,000 字符（2026-10-27 实测）

`update_work_item` 超限直接 400：`字段【数据变更】长度不能超过【16,000】个字符`。

- 写之前先算 `len(sql)`；>16,000 不要尝试截断（截断 SQL 比指针更危险）。
- 超长脚本处置：字段写「超过字段上限、无法内联」+ 脚本摘要（头几行注释）+ 附件名，正文保留在附件；这类是唯一允许提附件的场景，且必须在评论里说明原因。
- 实测规模参考：14KB 文本（≈11.3K 字符）可写入；21K 字符被拒。

## 四、验收与自检

验收（可复用配方）：本地起临时 PostgreSQL 16 容器，整文件执行**两遍**——首跑成功、二次执行报 `already exists` 但不算失败即为幂等通过；再核对列型与行数（单 schema 超管容器可查 `information_schema.columns`，**跨 schema 或非超管账号交付脚本的文末只读校验必须改查 `pg_attribute` + `pg_class` + `pg_namespace`**，防权限过滤静默漏表，见坑 9），容器用完删除。落库数字写进交付评论。

**先把门禁跑通，再动云效**（本技能自带脚本，交付流程已强制引用）：

```bash
python3 ~/.agents/skills/dfhis-data-change-sql/scripts/check_data_change.py --file sql/DFHIS-12345.sql
python3 ~/.agents/skills/dfhis-data-change-sql/scripts/check_data_change.py --dir /path/to/DFHIS-12345   # 目录内 sql/*.sql
python3 ~/.agents/skills/dfhis-data-change-sql/scripts/check_data_change.py --work-item DFHIS-12345       # 查线上字段+附件（需本地归档 raw.json）
```

退出码 0 才能继续发布；脚本里不得出现数据库密码、令牌或患者敏感数据，门禁通过后的执行证据（本地跑两遍的结果、落库核对）写进 PRD 与交付评论。非 0 会把问题逐条列出（禁用写法行号、超长字符数、纯指针、非 PG 方言、无字段类型）。`--strict-pointer` 连"提到 .sql 但不带 SQL"也算失败。

门禁按**整份文件原文正则**扫描、不剥注释：脚本头注释里写「禁止 `do $$` / `begin;`」这类说明本身会被判成禁用写法（DFHIS-32978，2026-11-10 实证）。注释描述规范时不要出现字面量，写成「禁止匿名块/事务包裹」即可，否则只能删注释才能过门禁。

交付前自检清单：
- [ ] `check_data_change.py` 退出码 0。
- [ ] 全文搜索 `do $$`、`create function`、`create procedure`、`begin;`、`commit;`——命中即改写。
- [ ] 没有 Oracle 方言关键字（`number`、`varchar2`、`sysdate`、`dual`）。
- [ ] 加列都用 `add column if not exists`；种子都用 `insert ... where not exists`。
- [ ] 字段里能直接看到全部要执行的语句，不需要点开附件。
- [ ] 字段、附件、仓库 SQL 内容一致。
- [ ] 租户、schema、表名与现场一致（对照需求已有脚本或实查结果）。
- [ ] 脚本末尾如有 Redis 缓存刷新要求，用注释写清精确键名，禁止模糊批量删键。

### 种子/字典类数据变更的验收口径（2026-11-13 DFHIS-32963 VTE 字典实证）

**场景**：给量表模板、评分条目、分类字典做大批量种子 INSERT（本次两环境各 150+ 行），需要证明「落库了」且「内容对」。

- **错误做法**：只看「脚本 exit 0 + 第二次执行 0 行插入＝幂等通过」就宣称种子已落库、内容正确——count 对得上不代表内容对，0 行插入也可能只是被同名残留静默跳过（见坑 6）。
- **正确做法（三层验收，逐层不能省）**：
  1. **逐表 count 对账**：种子行数 vs 期望行数，并与执行前的基线行数分别列（区分「本次新增」与「表内既有」）。
  2. **用消费方 SQL 原样 join 验一次**：把消费端配置 SQL 的 join 与过滤条件（如 `⋈ ON 主键 AND 两侧 tenantid 相等 AND 租户过滤 WHERE …`）**原样**贴进回读脚本，确认出列契约成立（出列齐全、过滤不误杀）；自己另写一条"看起来等价"的查询不算数。
  3. **分组求和对账**：条目按档位/分级求和与权威阈值逐档一致（如 16×1 + 8×2 + 10×3 + 4×5 = 82），把"内容对"变成可复算的等式；只对 count 不对内容。
- **「按设计跳过」与「漏插」必须分开登记**：本次两环境行数不同源于 2 条分类行按设计跳过——须在回执写明原因与条数，否则下一个接手的人会把缺口当漏插重做，或把"少 2 行"当失败。
- **生成纪律**：条目名、分值等易抄错的字段**从冻结清单生成**（脚本直读 catalog/JSON，不手抄），来源引用（文档段落行号、图号、裁决号）随行写入 JSONB 字段或 INSERT 注释，便于日后追溯"这条为什么是这个值"。
- **跨机执行密钥纪律**：在远端宿主侧读密钥文件再 `docker exec psql -U <属主账号>` 执行，密码不进命令行、不落进证据文件。

### 迁移里附权（grant）的属主边界（2026-11-13 DFHIS-32963 VTE 配置治理实证）

> **2026-11-16 更新，先读**：本节给 `df_bingli` 加写权限，是 VTE 后端还在病历库时（11-13）的做法。VTE 后端迁到 `df-mic-yiliaogl` 当天，152 已回收 `df_bingli` 对 `df_yiliaogl` 的 schema USAGE 和全部 `vte_*` 表级授权（回收后为 0 条），并回收 `df_yiliaogl` 对 `df_zhushuju.gy_keshi` 的 SELECT（df-web-vte `docs/ENVIRONMENT_REGISTRATION.md`「2026-11-16 迁移代码推送状态与数据库授权回收」）。不要再照本节给 `df_bingli` 补授 VTE 表权限；属主查法、回读和回滚边界仍然有效。跨 schema 授权的口径见「必须避开的坑」第 8 点。

- **场景**：新服务以 `df_bingli` 连 `df_yiliaogl`，配置域表此前只给了 SELECT；新增 publish 写入需要 INSERT/UPDATE，附权必须写进迁移脚本。
- **先查属主再发 grant**：`select tablename, tableowner from pg_tables where schemaname='df_yiliaogl.'`，只对**脚本执行账号自己拥有的表**附权。治理表给 SELECT/INSERT/UPDATE；整组替换语义的表（如预防措施医嘱 `vte_yufangcsdyyz`）另给 DELETE。
- **错误做法与指纹**：在 `df_yiliaogl` 连接里 `grant select on vte_chufagz to df_bingli` 报 `ERROR: 42501: permission denied for table vte_chufagz`——该表属主是 `df_zhushuju`。此时**不要**换超级用户/换连接账号硬提权，也不要因为这条失败删掉整段附权。正确做法：把属主不是本账号的表（本次 `vte_chufagz`/`vte_guizebd`/`vte_guizemz`）从脚本移除，注释写明「属主 df_zhushuju，缺只读授权须由属主单独执行」，并把该前置登记为未验证项；执行前也可先用 `has_table_privilege('df_bingli','<表>','SELECT,INSERT,UPDATE')` 实查已有权限，避免把"已授权"重复执行成噪音。
- **回滚只 drop 本需求新建的表，不回撤对既有表的 grant**：撤权会误伤其他已依赖该授权的路径；在回滚脚本头注释写明这条边界。
- **执行证据要取真实退出码**：`psql … | tee out` 返回的是 tee 的状态，SQL 失败也会"成功"。用 `set -o pipefail` 或显式取 `${PIPESTATUS[0]}`，并在回执里贴 `EXIT=` 与 psql 输出；两环境列/权限不要互相假设（本次 152 有 `scale_version`、199 没有）。

## 五、复发记录与全量整改配方（2026-10-27）

同一天用户再次点名：DFHIS-32736 的「数据变更」里是 `begin … do $$ … raise exception` 大包裹；DFHIS-32587 / DFHIS-32171 / DFHIS-32724 也存在同类问题（32587、32171 甚至只写了「脚本名 + 见附件」）。按要求把**近 2 个月**（2026-08-27 起）云效需求与缺陷全量扫了一遍，共命中 68 条并逐条整改。结论：这不是个别写法问题，是交付习惯问题，必须按下面的配方自查/整改。

### 扫描配方（可复用）

1. `search_workitems(category="Req,Bug", spaceId="ef1714938822a5e4090b6229c7", spaceType="Project", updatedAfter=<2个月前>, includeDetails=True, perPage=200)` 翻页取全量（近 2 月 Req 963 + Bug 394 条）。
2. 逐条 `list_workitem_attachments` 取 `*.sql` 附件（并发 8）；解析 `customFieldValues` 里的「数据变更」。
3. 打三类标记：
   - `EMPTY_FIELD_HAS_SQL_ATTACHMENT`：字段空、脚本只在附件 → 内联附件正文。
   - `FIELD_POINTS_TO_ATTACHMENT`：字段只有「xxx.sql（附件 ID …）/见附件/变更见附件」→ 内联正文。
   - `WRAPPER_SYNTAX`：字段含 `begin;`/`commit;`/`do $$`/`raise exception`/`create function` → 去包裹。

### 改写配方

- `begin/commit` 整行删掉即可（脚本本身是一串独立语句）。
- **纯断言型 DO 块**（只 `select count` + `raise exception`）→ 删掉，改脚本末尾的只读 `select` 核对语句。
- **DML 型 DO 块**按固定映射改写：
  - `if not exists(...) then alter table … add column …` → `alter table … add column if not exists …`。
  - `if exists(...) then update … else insert …` → `insert … select … where not exists(...)` + 一条 `update`（不覆盖医院已维护的 `canshuzhi`）。
  - `raise exception '未找到菜单/模型'` 守卫 → 普通 `update … where <条件>`，更新 0 行不报错，末尾用 `select` 核对。
  - 依赖 `declare` 变量取 max+1 生成主键 → 用 `(select coalesce(max(...),0)+1 from …)::varchar` 标量子查询 + `not exists` 守卫。
- 多版本附件（同名不同大小/时间）：以 `gmtCreate` 最新者为准；字段里已点名「附件 ID」的，以字段点名的版本为准（那是被验证过的版本），不要擅自换成更新的未验证版本。
- 只从「统一交付包.zip」里拿到的脚本：下载 zip、`unzip -j '*/sql/*.sql'`，内联后再按同样规则去包裹。

### 结构与执行验证

本地临时 PostgreSQL 16 容器整文件跑两遍（幂等）；没有真实 DDL 时用「报错驱动补结构」：按 `relation/schema does not exist`、`column … does not exist` 自动补 schema/表/列后重跑，直到通过——首跑成功、二跑只剩 `already exists` NOTICE 即通过。空库首跑只需确认报错是 42P01/3F000（对象不存在）而不是 42601（语法错误）。

### 三类例外（只能报告，不能硬改）

1. **工作项类型没有「数据变更」字段**（如 DFHIS-32847 / DFHIS-31902 / DFHIS-32881）：`get_work_item` 的 `customFieldValues` 里根本没有该字段，写不进去，只能报告。
2. **数据库函数体交付**（DFHIS-31900 的 `fun_getkeyongkucunsl`、DFHIS-32394 的取号函数）：本质是 `create or replace function`，无法普通化为 DDL/DML，保持原样并在评论说明。
3. **超过 16,000 字符**（DFHIS-31922 84K、DFHIS-31650 105K、DFHIS-31945 26K、DFHIS-32841 58K）：字段写原因+摘要+附件名。

### 回写注意

- 只改「数据变更」字段：payload 里同时带上原样的「服务端变更/客户端变更」值，否则会被写成空；**不要**顺带传状态，`update_yunxiao_completion_fields.py` 的 `--status-name` 默认是「开发测试」，会把已经走到「待测试」的单子回退（2026-10-27 在 DFHIS-32736 上踩过，需用 `activities` 查回原状态并改回）。
- 批量写用独立脚本直接 `update_work_item`（只传三个 customField），比复用完成字段脚本更安全。
- 每条发一条规范化评论，说明「脚本已内联、无 begin/commit/do $$、附件作废、以字段为准」。

## 六、索引交付清单审计（只读盘点，2026-11-12 实证）

**场景**：用户要「找出最近两个月加过索引的需求，列完整清单，千万不要出错」，或要判断已交付的 `create index` 有没有问题。这类任务只读，不写云效、不动数据库。

### 先立口径：三种"有索引"不是一回事

1. **交付过**：云效「数据变更」字段、`.sql` 附件、`.txt` 交付脚本里有 `create [unique] index`；
2. **生产执行过**：本审计无法从云效证明，报告里一律标"生产执行未核验"，不得写成"已加到生产库"；
3. **只是建议**：分析文档、评论、设计稿里的索引方案，尤其写了"下一迭代可选""本次不执行""评估后做"的，单列方案表，不计入主清单。

三个数（工作项数 / 索引定义数 / 生产物理索引数）分开报，禁止互相替代。

### 分类与排除（缺一项就会算错）

| 情况 | 处理 |
|---|---|
| `create [unique] index` | 主清单 |
| `alter table … add constraint` 的 PRIMARY KEY / UNIQUE / EXCLUDE，或 `create table` 内联约束 | 单列"约束补充"，不混入显式索引（主键不是性能索引） |
| 评论明确"撤销/作废"的索引附件 | 排除，并保留作废评论作证据 |
| 同工单多版本附件（同名不同大小/时间） | 当前交付版本进主清单，旧版本/差异定义进附录，不双计 |
| 同工单字段 + 附件 + 文档重复描述同一定义 | 按完整定义合并为一条，来源全部保留 |
| 无 schema 的设计稿与带 schema 的正式脚本 | 不因表名列名相同就合并或双计；标 `schema_explicit` |
| Doris `UNIQUE KEY (...)` 建表语法 | 是数据模型键，不是 PostgreSQL 索引，单列 |
| 描述里明确"不新增索引" | 显式排除，并在报告写明排除原因 |

### 解析必须用 PG AST，不要用行首正则

行首 `^CREATE` 会被 Markdown 前缀挡住；`using btree` 之后按正则取列会为空；`coalesce(a,'')`、`(a || b)` 这类带括号的表达式会被 `[^)]*` 截断（实证：某工单第一条索引漏计、某唯一索引表达式被截成半截）。正确做法：先剥离 `--` 注释与字符串字面量，再 `pglast.parse_sql`，从 `IndexStmt` 取 `idxname / relation(schemaname,relname) / indexParams / indexIncludingParams / whereClause / accessMethod / unique / concurrent / if_not_exists`，约束从 `CreateStmt`、`AlterTableStmt` 的 `Constraint.contype` 区分 PRIMARY/UNIQUE/EXCLUSION。

- 去重键：`(工作项id, kind, 表, 索引名, 列/表达式, include, 谓词, unique)`；`if not exists`、`concurrently` 不算定义差异，但每条证据都要保留这两个属性。
- 解析失败的语句单列 `parse_errors` 并逐条看，不得静默丢弃；`UNIQUE KEY` 类方言单独归类。
- 报告每条至少给：工单号、标题、类型、状态、负责人、表、索引名、完整列与 WHERE、来源（字段/附件名+附件ID/行号）、证据等级。
- 同目录早前草稿（旧数量、旧风险结论）必须在报告与目录入口显式标"作废/已被替代"，让新报告成为唯一入口；否则用户或下一个 agent 会把旧数字当结论（本次旧稿 46 项/183 条与"必失败/重复索引"结论均已作废）。

### 风险判断的边界（用户说"很多加索引都有问题"时尤其重要）

- 缺 `if not exists`、没写 `concurrently`、是 `unique`，**本身都不构成"必失败/锁表/有问题"**：新建空表与存量大表不同，`unique` 与主键不同。
- **表名 + 列名相同 ≠ 重复索引**：唯一性、WHERE 谓词、表达式、opclass、schema、是否配套删旧索引都要比。
- 输出写"待核查项 + 判据"，不写"必错""白白吃写入与存储"这类断言。

### 时间口径

窗口按**工作项更新时间**（`gmtModified`）取，不等于索引是窗口内新增：附件上传时间要另查 activities，可能远早于窗口（实证：某工单因近期更新入窗，索引附件上传于 4 个月前），报告必须写明这一边界。

## 七、关联

- 云效字段/附件/评论/流转：`yunxiao-requirement-archiver`（`references/delivery-workflow.md`、`references/field-writeback-rules.md`；批量只读扫描的 API 事实与附件落盘纪律见该技能「批量只读扫描」节）。
- 通用交付方法论：`requirement-delivery-flow`。
- SQL 附件不一致的历史教训：`dfhis-reopen-lessons`（`docs/process-lessons.md` 教训 1、11）。
- **门禁脚本**：`scripts/check_data_change.py`——`yunxiao-requirement-archiver`（交付前）、`his-workflow-harness`（发布门禁）、`requirement-delivery-flow`（Delivery Closure）都强制先跑它。
- CDSS 规则库初始化脚本（自取会话 advisory lock 的特例）：`dfhis-rule-cache-consistency`。
- 视图口径 + 列注释 + 动态查询数据集种子三合一实例：`dfhis-guominshi-luru`（见「必须避开的坑」第 7 条）。
- **取消默认值/清空参数**（`gy_canshu` 的 `canshuzhi` + `queshengzhi` 两列、代码兜底与其他消费方）：`dfhis-default-value-parameter`。
- 模板：`templates/data-change-template.sql`。
