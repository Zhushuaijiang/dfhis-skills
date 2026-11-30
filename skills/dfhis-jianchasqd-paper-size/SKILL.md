---
name: dfhis-jianchasqd-paper-size
description: DFHIS 住院检查申请单纸张尺寸旧技能入口。遇到 A4 打成 A5、横向纸张、原始大小、paperSize/pageSize、批量混合纸张或参数默认值时，读取 dfhis-jiancha-sqd-paper-size 正本。
---

# 检查申请单纸张技能入口

> 已并入 `dfhis-jiancha-sqd-paper-size`（2026-10-22 技能库整理）。本文件仅保留旧名兼容。

统一读取 [dfhis-jiancha-sqd-paper-size](../dfhis-jiancha-sqd-paper-size/SKILL.md)。本文件仅保留旧名兼容，不再维护重复正文。

2026-10-21 复核 DFHIS-32807 会话尾段发现，旧版把独立批量页误算为已改造入口；入口矩阵、实际回退值与勘误均以正本为准。

门诊检查申请单二维码/条形码链路另见 `dfhis-jianchasqd-print-chain`；发版流程见 `his-workflow-harness`、`his-release-merge`。
