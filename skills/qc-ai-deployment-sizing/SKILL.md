---
name: qc-ai-deployment-sizing
description: qc-ai（智能病历质控平台）新医院/新环境部署的服务器容量规划与配置清单。用于“部署 qc-ai 大概要什么配置”“50 人并发用多大机器”“整理一份简洁的服务器配置清单”“做一份可分享的配置清单页面”“磁盘多大够”“要不要 GPU”“PG 连接数/uvicorn worker 怎么配”。含单机 Compose 组件与端口、50 并发 16 vCPU/32 GB 基线、worker×连接池换算、磁盘 2 TB 口径（2026-11-18 用户定稿）、交付形态（终端表格 + 单文件 HTML 页）与“估算不是压测结论”的边界表述。不含具体环境发布（现场发布走 qc-deploy / qc-ai-199-preprod / qc-ai-kuerle-release；新医院离线首装走 qc-ai-hospital-first-install）。
---

# qc-ai 部署容量规划

回答“要什么配置”时，先给可执行的规格与参数，再给边界；不要用并发数直接推所有资源。

## 1. 先定部署形态

标准形态是**单机 Docker Compose**（`docker/docker-compose.yaml`）：

| 组件 | 说明 |
|---|---|
| PostgreSQL 17 | `postgres:17-bookworm`，数据卷 `postgres_data` |
| Redis 7.4 | 会话状态强依赖，不可省略 |
| qc-server | FastAPI/uvicorn，容器内 :8000 |
| qc-web | Web 入口，默认 :80 |
| platform-server | 平台/MCP，容器内 :8010 |
| medqc-etl | 一键包内 Compose worker；`etl.enabled` 默认 false，安装不导数据 |
| 数据卷 | `qc_logs`、`qc_uploads`（附件要计入磁盘） |

**AI 服务（LLM/OCR/ASR）不在这台机器上**：`ai.mode=external-services` 指向独立可信节点，因此医院服务端**不需要 GPU**。只有 `hospital-full`（本地 AI 节点包）才谈 GPU 与显存。

## 2. 50 人并发基线

| 项目 | 基线 | 依据 |
|---|---|---|
| 数量 | 1 台 | 应用 + 数据库 + ETL 同机 |
| CPU | 16 vCPU | PDF/Excel 解析、规则计算 + 并发请求 |
| 内存 | 32 GB | DB≈12 GB、应用≈8 GB、ETL+系统≈12 GB |
| 磁盘 | **2 TB SSD（NVMe 优先）** | 见第 4 节，用户 2026-11-18 定稿 |
| 网络 | 千兆内网 | 可达 HIS 只读视图与模型服务 |
| GPU | 不需要 | 推理在独立节点 |
| 系统 | Ubuntu 22.04/24.04 LTS x86_64 + Docker 24+/compose v2 | |
| 备份 | 独立存储 | 不与数据库同盘 |

说明：50 人“并发”多数时间在等模型返回，瓶颈通常是**数据库连接数、PG 参数、长任务排队**，不是 CPU 跑满；白天还要全量同步历史病历、或库到百 GB 级时，升 64 GB 或把 PG 拆独立机。

## 3. 并发关键参数（比硬件更容易翻车）

- **入口默认单进程 uvicorn**：`docker/entrypoints/qc-server.sh:54` 是 `exec uvicorn app.main:app`，不带 `--workers`。16 核要用满必须起 4～6 个 worker（或容器副本）。
- **连接数必须和 worker 一起算**：qc-server 默认 `DB_POOL_SIZE=10`、`DB_MAX_OVERFLOW=20`（`qc-server/app/core/config.py:80-81`）。N 个 worker ×（池+溢出）必须 < PG `max_connections`，否则加 worker 反而连不上库。建议每 worker `10+10`，4～6 worker → 80～120 连接。一键包渲染本来就把两个值都写成 10（`deploy/one-click/tools/render_runtime.py:245`）。
- **PostgreSQL 17 调参**（50 并发、32 GB 机器）：`max_connections=200`（默认 100 不够）、`shared_buffers=8GB`、`work_mem=16MB`、`effective_cache_size=20GB`。Compose 默认不带这些参数。
- Redis 默认配置即可，但会话状态依赖它，不能省。

## 4. 磁盘：不要用并发数推，也不要把 500 GB 写成正式配置

**场景**：用户问 50 人并发部署配置，首版把「500 GB NVMe」直接写进正式清单；用户追问「500G 够吗？是不是不够啊？」，随后定稿「直接改成 2T 硬盘就行了」。

**错误做法**：
- 用并发人数推导磁盘容量；
- 把 500 GB 当作可交付的正式规格，而不是“起步容量”；
- 拿源库大小当最终磁盘需求（漏了索引、质控结果、WAL、ETL 临时空间、日志、附件）。

**正确做法**：
- 磁盘只由**同步多少病历、保留多久、是否存 PDF/图片/录音**决定，与并发无直接关系；
- 交付口径：系统盘 100～150 GB + 数据盘 **2 TB SSD（支持扩容）**，备份独立存储，数据盘保持 ≥20% 空闲；医院若要长期积累全院病历或大量影像/录音，2 TB 也需另算；
- 没有实际数据量与增长率时，明确说“不能保证 2 TB 用几年”。

## 5. 交付形态

- 默认给**简洁中文表格**：硬件 / 软件与网络 / 并发参数 / 配套资源 / 边界，末尾一行“这是容量估算，不是 50 并发压测结论；上线前按『50 人交互 + 后台 ETL 同步』混合场景压测”。
- 用户要“可分享的页面”时，产出**单文件 HTML**（本机先例 `tmp/qc-ai-server-spec.html`，另出 `-standalone.html` 便于转发）：内嵌 CSS/JS，含「复制清单文本」按钮与可勾选的上线前确认清单（localStorage 记忆，try/catch 兜底），手机宽度单列可读。
- 页面里的规格数字与终端回答必须一致；磁盘改口径时两个文件都要同步改。

## 关联技能

- 发布/升级到 192.168.1.54 生产与 3199 预生产：`qc-deploy`、`qc-ai-199-preprod`
- 库尔勒现场与 ARM64 离线包：`qc-ai-kuerle-release`
- 桌面客户端安装包：`qc-ai-desktop-client`
