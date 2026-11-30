# 病历生成来源配置修复

## 先判配置，不判患者数据量

“已选 173/173 项可选来源”表示模板配置行数，不等于患者有 173 份文书。`MAX_ROWS_PER_SOURCE` 是另一层抓数限制，不能用来说明全量配置合理。

先运行：

```bash
docker cp scripts/audit_source_scope.py qc-ai-qc-server-1:/tmp/audit_source_scope.py
docker exec -w /app -e PYTHONPATH=/app qc-ai-qc-server-1 \
  python /tmp/audit_source_scope.py --max-count 100
```

仅输出模板名、配置数量、指定编码是否存在，不读取或打印患者正文。也可验证指定目标：

```bash
docker exec -w /app -e PYTHONPATH=/app qc-ai-qc-server-1 \
  python /tmp/audit_source_scope.py \
  --expect-count 出院记录=22 --require-code 出院记录=ChuYuanJL \
  --expect-count 入院记录=7 --require-code 入院记录=RuYuanJL
```

## 最小修复顺序

1. 比较当前 `default_bundle` / `build_his_catalog_plan` 的只读计划与实际行。若算法已给出按用途的少量来源，证明是旧种子错误，不要先改算法。
2. 检查 `source_doc_type` 集合，而不只看数量。典型错误是几乎覆盖全部字典却漏掉当前文书真正需要的编码；例如出院记录必须有 `ChuYuanJL`。
3. 普通预览可能把旧来源列为 `protected`，不要盲目一键全量重置。只对**近全量字典错误**（如约 95% 以上）做专项修复，保留提示词、节点、其他模板及个性化来源。
4. 用途不明确的项目不能猜。用模板目录元数据分类并复核；证明资料这类医学证明草稿可按证据使用 `certificate`，不是一律套 `generic_form`。
5. 保存完整前像与默认状态，单事务删除旧子行后插入已审核的新来源，模板版本只递增一次，更新来源状态摘要。目录读取先结束自身事务，再加配置锁；备份放在应用可写临时目录后复制到宿主机 root-only 目录。
6. 用真实 `get_source_options` 逐模板回读数量、目标编码和状态哈希，确认提示词/节点未变、无重复子行。页面刷新来源配置即可，无需重启。

## 不做的事

- 不把来源裁成“每类全部保留”的另一个极端；不同文书需要不同诊断、病程、手术、检查/检验资料。
- 不为减少数量而漏掉本类型目标编码，不把目标编码变成全量编码的补集。
- 不把医院当前模板配置打进通用离线包，也不通过 prompt 截断掩盖错误配置。
