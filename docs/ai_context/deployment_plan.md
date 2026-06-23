# RAG 项目部署规划

本文档用于规划后续如何把当前学习型 RAG 项目从本地实验迁移到云服务器部署。

当前项目处于 v1 本地实验阶段：v0 解析基建已经完成，v1 已经跑通本地 dense retrieval baseline，但评测实验和服务化部署尚未完成。

部署规划先作为架构约束和演进方向，不要求现在一次性完成上线。

## 1. 部署目标

本项目后续希望支持：

1. 在服务器上运行文档解析、分块、embedding、检索和评估流程。
2. 将 Python RAG 流程与 Apache Tika 文档解析能力整合部署。
3. 支持常见文档上传与解析，包括 Markdown、doc/docx、pdf、html、txt 等。
4. 支持向量检索服务，例如 Qdrant。
5. 保留实验指标，包括解析质量、Recall@k、MRR@k、NDCG@k，以及后续生成阶段的 Faithfulness 等指标。

部署不是当前 v0 的核心任务，但代码结构应从一开始就避免和本地路径、单进程脚本强绑定。

## 2. 云服务器选择

推荐选择普通云服务器或虚拟机：

```text
Google Cloud: Compute Engine VM
阿里云: ECS 云服务器
腾讯云: CVM 云服务器
```

不建议项目早期直接选择：

```text
函数计算
Serverless 平台
高度托管的单服务 PaaS
```

原因是本项目后续会包含多个常驻服务：

```text
Python API
Apache Tika Server
Qdrant
Postgres 或 SQLite
Redis 可选
```

这些服务更适合先用一台 Linux 云服务器和 Docker Compose 管理。

## 3. 推荐服务器配置

学习版和小规模测试：

```text
系统: Ubuntu 22.04 LTS 或 Ubuntu 24.04 LTS
CPU: 2 核起
内存: 4GB 起，建议 8GB
磁盘: 40GB 起
网络: 开放 SSH，后续按需开放 API 网关端口
```

如果后续在服务器本地运行 embedding 模型：

```text
CPU embedding: 建议 8GB 内存以上
GPU embedding: 需要单独购买 GPU 实例
API embedding: 普通 CPU 服务器即可先跑通
```

项目早期建议优先跑通流程，不急于购买 GPU。

## 4. 总体部署架构

推荐架构：

```text
用户 / 管理端
  -> Python API 服务
  -> 文档类型判断
     -> Markdown: Python 内部解析
     -> doc/docx/pdf/html/txt: 调用 Tika Server
  -> ParsedDocument
  -> Chunk
  -> Embedding
  -> Vector DB / BM25 Index
  -> Retrieval / Rerank / Evaluation
```

服务拆分：

```text
rag-api
  Python 主服务，负责业务流程、解析调度、分块、embedding、检索和指标计算。

tika
  Apache Tika Server，负责通用文档解析。

qdrant
  向量数据库，用于 dense vector 检索。

postgres
  可选，用于保存文档元数据、实验记录、评估结果。

redis
  可选，用于异步任务队列、解析任务状态、批处理调度。
```

## 5. 为什么 Tika 独立部署

Apache Tika 是 Java 项目，但本项目不需要改写为 Java 项目。

推荐方式：

```text
Python 服务通过 HTTP 调用 Tika Server
```

不推荐：

```text
把 Tika 嵌进 Python 进程
为了 Tika 单独写一套 Java 业务服务
让 Python 和 Java 共享同一个进程生命周期
```

原因：

1. Tika 本身已经提供成熟 HTTP Server。
2. 文档解析是高风险入口，独立容器更容易限制资源。
3. Python 仍然是 RAG、embedding、retrieval、evaluation 的主语言。
4. 后续部署、重启、扩容和排错更清晰。

## 6. Docker Compose 目标形态

后续推荐使用 Docker Compose 管理服务。

目标结构：

```yaml
services:
  rag-api:
    build: .
    ports:
      - "8000:8000"
    environment:
      TIKA_ENDPOINT: http://tika:9998
      QDRANT_URL: http://qdrant:6333
    depends_on:
      - tika
      - qdrant

  tika:
    image: apache/tika:latest
    ports:
      - "9998:9998"

  qdrant:
    image: qdrant/qdrant:latest
    ports:
      - "6333:6333"
    volumes:
      - qdrant_storage:/qdrant/storage

volumes:
  qdrant_storage:
```

注意：这里是规划示例，不是当前 v0 必须立即使用的最终配置。正式落地时应固定镜像版本，避免生产环境使用 `latest`。

## 7. 本地到服务器的演进路线

### 阶段 A：本地开发

```text
Python 脚本
本地 Tika jar 或 Tika Docker
本地 data/ 目录
JSONL 输出
```

目标：

```text
验证解析链路
验证 ParsedDocument schema
验证 parse quality 指标
```

### 阶段 B：本地 Docker Compose

```text
Python API
Tika Server
Qdrant
```

目标：

```text
验证多服务通信
验证容器内路径和配置
验证服务启动顺序
验证数据卷持久化
```

### 阶段 C：云服务器 Docker Compose

```text
购买 VM / ECS / CVM
安装 Docker 和 Docker Compose
上传项目
配置 .env
docker compose up -d
```

目标：

```text
让服务在公网或内网稳定运行
支持远程上传文档
支持远程查看解析结果和评估结果
```

### 阶段 D：生产化增强

```text
Nginx / Caddy 反向代理
HTTPS
鉴权
对象存储
任务队列
日志采集
备份
监控
```

目标：

```text
提升安全性、稳定性、可观测性和可维护性
```

## 8. 配置管理

当前 v0 使用：

```text
configs/v0.yaml
```

后续部署建议改为：

```text
configs/base.yaml
configs/local.yaml
configs/prod.yaml
.env
```

关键配置项：

```text
TIKA_ENDPOINT
QDRANT_URL
EMBEDDING_MODEL
RAW_DATA_DIR
PARSED_DATA_DIR
RESULTS_DIR
MAX_UPLOAD_MB
PARSE_TIMEOUT_SECONDS
```

Python 代码应优先从环境变量读取部署相关配置，再回退到 yaml 默认值。

## 9. 数据与持久化

需要持久化的数据：

```text
原始文档
ParsedDocument JSONL
Chunk JSONL
向量数据库数据
BM25 索引
评估结果
实验配置
错误日志
```

早期可以使用服务器本地磁盘：

```text
data/
results/
qdrant_storage/
```

后期可以迁移到：

```text
对象存储: 原始文档和解析产物
Postgres: 元数据、任务状态、实验结果
Qdrant volume: 向量索引持久化
```

## 10. Tika 安全边界

文档解析属于高风险入口，部署时必须注意：

1. 限制上传文件大小。
2. 设置解析超时。
3. Tika 独立容器运行。
4. 限制 Tika 容器 CPU 和内存。
5. 不让 Tika 直接暴露公网。
6. 只允许 Python API 在内网调用 Tika。
7. 对解析失败、空文本、疑似扫描 PDF 等情况记录 warning。

后续 Docker Compose 中应考虑：

```text
mem_limit
cpus
internal network
restart policy
healthcheck
```

## 11. 当前阶段的选择

当前项目已经越过纯 v0 解析阶段，进入 v1 检索实验阶段。

已完成：

```text
本地 Tika Server 接入
Markdown parser
ParsedDocument JSONL
fixed_512_overlap_80 chunk JSONL
BAAI/bge-m3 embedding JSONL
本地 numpy dense retrieval
5 条 smoke query 指标
HTML review
```

当前不要急于部署上线。

原因：

```text
query set 数量还很少
chunk 策略只有固定字符近似分块
向量结果仍是本地 JSONL，尚未接入 Qdrant
还没有 Python API 服务
还没有异步任务、上传接口、鉴权和持久化元数据
评估指标还不能代表稳定 benchmark
```

当前实现优先保证本地实验链路可复现。等 v1 的 query set、分块对比和指标记录稳定后，再进入 Docker Compose 服务化更合理。

## 12. 云端拉取 Tika 镜像时需要考虑什么

本地当前可以直接使用：

```text
apache/tika:3.3.1.0
```

云服务器部署时也可以在服务器上拉取同一镜像，但需要注意：

```text
固定镜像版本，不使用 latest
国内云服务器可能需要镜像加速或私有镜像仓库
不要把 Tika 端口直接暴露公网
给 Tika 容器设置 CPU / 内存限制
设置 healthcheck 和 restart policy
Python API 通过 Docker Compose 服务名 http://tika:9998 调用
```

也就是说，当前开发阶段直接拉镜像运行即可；正式部署时不是重新设计 Tika，而是把它纳入 Docker Compose，并补齐安全、资源和网络边界。
