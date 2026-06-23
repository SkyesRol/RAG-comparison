# RAG Comparison

这是一个学习型 RAG 项目，目标是从常见项目文档出发，逐步实现：

```text
文档解析 -> 分块 -> embedding -> 检索召回 -> rerank -> 指标评估
```

当前重点是 v1：在已完成文档解析基础上，继续完善 dense retrieval baseline 的评测实验。

## 当前能力

- Markdown 解析为统一的 `ParsedDocument`
- Apache Tika Server 接入，用于 txt/doc/docx/pdf/html 等常见格式
- 解析结果输出为 JSONL
- parse quality 报告
- fixed_512_overlap_80 分块
- BAAI/bge-m3 dense embedding
- 本地 JSONL embedding 存储
- numpy cosine dense retrieval
- Recall / MRR / NDCG / Precision 指标
- query review HTML
- 人工逐 rank 相关性评价记录

## 文档入口

项目文档已经分为两类：

```text
docs/ai_context/
  给后续 AI 继续工作的上下文文档。

docs/learning/
  给自己学习、复盘、理解 RAG 流程的文档。
```

推荐先看：

1. [docs/ai_context/v0.md](docs/ai_context/v0.md)
2. [docs/ai_context/tika_usage.md](docs/ai_context/tika_usage.md)
3. [docs/ai_context/v1_summary.md](docs/ai_context/v1_summary.md)
4. [docs/ai_context/v1_next_steps.md](docs/ai_context/v1_next_steps.md)
5. [docs/learning/RAG项目规划.md](docs/learning/RAG项目规划.md)

## 快速运行

安装依赖：

```bash
pip install -r requirements.txt -r requirements-dev.txt
```

启动 Tika 后运行解析：

```bash
python -m pipeline.parse --config configs/v0.yaml
python -m pipeline.parse_quality --config configs/v0.yaml
```

运行 v1 dense retrieval baseline：

```bash
python -m pipeline.chunk --config configs/v1.yaml
python -m pipeline.embed --config configs/v1.yaml
python -m eval.run_retrieval_eval --config configs/v1.yaml
python tools/generate_v1_query_review.py
```

运行测试：

```bash
pytest
```

如果 Tika Server 没有启动，Markdown 主线仍然可以运行；非 Markdown 文件会被记录到 `results/parse_errors.v0.jsonl`。

当前 v1 指标来自 5 条 smoke query，只能用于验证链路和定位 case，不能作为稳定 benchmark 结论。
