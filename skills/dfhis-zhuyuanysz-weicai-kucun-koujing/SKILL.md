---
name: dfhis-zhuyuanysz-weicai-kucun-koujing
description: DFHIS 住院医生站卫材开立保存误报「库存不足」旧技能入口。已并入 dfhis-yizhu-kaili（2026-11-10）；遇到父子库存校验库房不同源、kuCunYyId、一科室多二级库、UDI/SPD 显式选库、DFHIS-32995/DFHIS-33003 时，读正本「卫材保存库存校验库房口径」节。
---

# 已并入 `dfhis-yizhu-kaili`

> 合并日期：2026-11-10（技能库整理）。DFHIS-33003 与 DFHIS-32995 为同一父子双链路口径；双字段机制、一科室多库、UDI/SPD、缺属性/失效上下文边界、确定性复现与验证组合均已并入 [dfhis-yizhu-kaili](../dfhis-yizhu-kaili/SKILL.md) 的「卫材保存库存校验库房口径（实际二级库 vs 归属库房，DFHIS-32995）」节。本文件仅保留旧名兼容，不再维护重复正文。

留存要点：子表单确认取医嘱属性真实二级库 `kuCunYyId`，父页面 `checkKuCun` 不能只取医嘱/费用归属库房；两者不同源即“界面有库存、保存报库存不足”。

护士站同类症状是另一仓另一链路，见 [dfhis-zhuyuanhsz-haocai-kucun-tishi](../dfhis-zhuyuanhsz-haocai-kucun-tishi/SKILL.md)。
