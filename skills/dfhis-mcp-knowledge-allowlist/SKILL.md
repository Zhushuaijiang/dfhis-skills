---
name: dfhis-mcp-knowledge-allowlist
description: HIS 知识库 MCP（his-knowledge, http://192.168.1.10:9020/mcp）的 knowledge allowlist 配置与工具暴露规则。已并入 his-mcp-knowledge（2026-10-22）；排查工具数量与官网描述不符、"只有 N 个吗"、确认哪些工具被限制暴露或新增 allowlist 规则时，读 his-mcp-knowledge 正本。
---

# 已并入 `his-mcp-knowledge`

> 合并日期：2026-10-22（技能库整理）。allowlist 配置、档位数量（knowledge-external 19 / knowledge 48 / 全量 75）、`visible_tool_count`、`KNOWLEDGE_TOOLS` 新增与 `his-mcp.service` 重启步骤、医院离线部署禁止原样下发，均已并入 [his-mcp-knowledge](../his-mcp-knowledge/SKILL.md)。本文件仅保留旧名兼容，不再维护重复正文。

留存要点：服务名 `his-knowledge`；未写入 `mcp_access.py` 的 `KNOWLEDGE_TOOLS` 的工具，服务端仍然注册但对客户端不可见——这是"工具数对不上"的常见根因。
