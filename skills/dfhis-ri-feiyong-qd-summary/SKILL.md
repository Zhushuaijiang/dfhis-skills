---
name: dfhis-ri-feiyong-qd-summary
description: DFHIS 日费用清单汇总旧技能入口。遇到 小计与合计不符、核算项目重复、数量0金额残行、yiBaoZfBl 分组键、fillSummaryAmountByDetail 回填双算、feiYongQd/feiYongQdOpt 汇总分支问题时，读取 dfhis-daily-fee-statement 正本。
---

# 日费用清单汇总技能入口

> 已并入 `dfhis-daily-fee-statement`（2026-10-30 技能库整理）。本文件仅保留旧名兼容。

统一读取 [dfhis-daily-fee-statement](../dfhis-daily-fee-statement/SKILL.md)。原「病区护士站日费用清单汇总链路」正文（getFeiYongListHzByConditions 五汇总分支、坑1 截图URL≠真实组件、坑2 医保字段进分组键、坑3 前端回填双算、排障口径）已整体并入正本「汇总链路、分组键与前端回填」节，以那边为单一来源，本文件不再维护重复正文。

来源 DFHIS-32882（2026-10-26，周口永兴）；同类残留先例 DFHIS-24130（休宁县中医医院）。门诊侧金额口径见 `dfhis-outpatient-amount-consistency`；同仓护士站链路见 `dfhis-tuiyao-qingling-chain`。
