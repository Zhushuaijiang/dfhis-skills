---
name: qc-ai-unified-catalog
description: qc-ai 统一开单目录（medqc_catalog_item / catalog.match）的数据管线、召回与身份口径。用于助手开单/医嘱推荐、catalog.match 召回 0 行或召回错行、检验与影像类别错分（血常规被归 exam）、X 线/检验项目名称对不上、医院专属目录命名差异、目录数据修复后不生效、medqc-etl 目录字典任务（dict_drug/lab/exam/treatment/material/diagnosis）排障、推荐卡片 item_id 校验被剔除等场景。
---

# qc-ai 统一开单目录：召回（宽）与身份（严）两层口径

来源：2026-10-28/29 会话（commit 56433752…51e50fb7，开单推荐锚定统一目录后连修 7 轮）。决策正文见 `qc-server/docs/decisions/0053-order-entry-parity-and-directory-identity.md`。

## 数据管线

- 六类共表：qc-server 侧目录表 `medqc_catalog_item`，category ∈ drug/lab/exam/treatment/material/diagnosis。
- 写入：medqc-etl 任务 `dict_<category>`，源视图 `df_waibujk.medqc_dict_<category>_view`（迁移 `20261028_catalog_dictionary.source.postgres.sql`），键 `(category, item_id)`，`replace_allowed=False`——按类别隔离合并，重跑一个类别不会替换其他类别。
- 源表映射：drug=`df_yaokufang.gy_yaopinmccd`（价格取 `gy_yaopinjg` DANJIA1 最新一条）、lab=`df_zhushuju.lcgy_jianyanxm`（别名取 dayinmc）、exam=`lcgy_jianchaxm`（别名取 jianchaxmjc）、treatment/material=`gy_shoufeixm`（shoufeixmlxid 21/24）、diagnosis=`gy_jibing`。
- 生效链：目录数据修复 → 改源视图/源数据 → 重跑对应 dict_ 任务 → 服务端 catalog.match 才见新行；统一目录更新以客户端版本列车发布（commit 51e50fb7 "release unified catalog update as 2610291"，版本号即客户端 0.1_261029.x）。只改一侧就验证是常见返工点。

## 召回要宽：临床名称变体

**场景**：医生口语/HIS 名与目录规范名不同，catalog.match 命中 0 行（如「血常规（全血细胞计数）」vs 目录「血常规(五分类)」、「C反应蛋白测定」vs「C反应蛋白(CRP)」、「胸部X线摄影（正位）」vs「X线摄影成像胸部正位」/「胸部正位片」）。

**错误做法**：只拿原始查询串做精确/子串匹配；召回不中就去放宽身份判定。

**正确做法**（`qc-server/app/services/catalog_search_service.py` `_query_variants`）：查询侧先生成变体再匹配——去括号内容；剥结尾「检查/检验/测定/检测/试验/分析」；压平空格/连字符/间隔号；X线查询做语序重排（「部位+X线摄影（体位）」→「x线摄影（成像）+部位+体位」→「部位+体位+片」）。匹配列：item_name/generic_name/national_name/aliases/search_codes。

**医院专属目录条目**命名与通用字典不同（lab 和 xray 都实际发生过），召回不中先怀疑叫法差异，扩充变体或 aliases，不要动身份判定。

## 身份要严：召回命中 ≠ 同一项目

**场景**：模型拿"相似目录行"冒充候选，或把剂型不同的药当同一种；推荐卡片 item_id 服务端校验被剔除。

**错误做法**：用子串包含、相似度或"搜索能搜到"作为等价证明；为放宽匹配删除剂型/复方/缓控释限定；拿空 national_name 或未解释的数字剂型代码推断等价；采信模型臆造的同义词。

**正确做法**（`assistant_turn_service.py` `_order_project_name_matches` / `_order_drug_identity`）：
- 非药品只允许**表现性后缀**差异（括号演示后缀 CRP/CT/五分类/全血细胞计数等、「检查/测定」类结尾、xray 语序归一「x线摄影成像→x线摄影」+「部位体位片→摄影+部位+体位」）。
- 药品只认同目录行的 item_name，绝不删任何剂型/复方/缓控释限定；目录搜索召回（含 matched_query/broadened）不是身份映射。

## 类别口径：lab vs exam

**场景**：血常规、C反应蛋白被模型归入 exam（影像检查）。

**错误做法**：按名称含「检查」判断，或为凑当前类别错分项目。

**正确做法**（turns 提示词口径，`assistant_turn_service.py`）：lab=实验室检验（血常规、CRP、生化、免疫、微生物）；exam=影像或功能检查（CT、DR、MRI、超声、心电图）；treatment=治疗处置。血常规/CRP 禁止归 exam。order planning 只允许本轮勾选类别（服务端注入「本轮允许类别/仅允许类别」）。

## 排障路径（召回 0 行 / 错行 / 类别错分）

1. 先查 `medqc_catalog_item` 是否有该行——ETL 是否重跑、源视图是否含该行（库尔勒等 199 环境注意 ETL 快照边界）。
2. 查询变体覆盖不到医院叫法 → 扩 `_query_variants` 或目录 aliases；参数化样例见 `qc-server/tests/catalog_search_service_test.py::test_clinical_name_variants_recall_real_dictionary_rows`，身份用例见 `assistant_order_entry_parity_test.py`。
3. 类别错分 → 查 turns 提示词类别口径段是否同步。
4. 名称对不上 → 查身份归一函数，区分表现性后缀与实质差异；不要反向放宽。

## 关联

- 客户端推荐卡渲染、版本列车、发布链路 → `qc-ai-desktop-client`
- 199 预生产环境与 ETL 数据边界 → `qc-ai-199-preprod`
