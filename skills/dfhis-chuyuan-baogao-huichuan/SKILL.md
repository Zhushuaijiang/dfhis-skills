---
name: dfhis-chuyuan-baogao-huichuan
description: DFHIS 出院后三方（医联智慧/KayiCloud LIS/PACS）检验/检查报告回传 40001 旧技能入口。遇到出院回写 40001、病人已出院、zaiYuanZt、yiJiJiFei 补费、jianChaBaoGaoFromOuter、saveJianYanBg、审核补计费时，读取 dfhis-jianyan-jiancha-chuyuan-jifei 正本。
---

# 出院后报告回传技能入口

> 已并入 `dfhis-jianyan-jiancha-chuyuan-jifei`（2026-10-28 技能库整理，同一需求 DFHIS-32904 的定位版与交付版合一）。本文件仅保留旧名兼容。

统一读取 [dfhis-jianyan-jiancha-chuyuan-jifei](../dfhis-jianyan-jiancha-chuyuan-jifei/SKILL.md)。三方入口端点、ZaiYuanZtEnum 口径、不改清单、V2 修复口径与交付状态均以正本为准。

旧版关联仍有效：`dfhis-ruyuanzb-zhuanyuan-feiyongrq`（预入院实时计费链）、`dfhis-bingan-jieshou-guiangbz`（病案接收 zaiyuanzt）、`dfhis-dfsapi-waibujk-wire-format`（外部接口 wire 格式）。
