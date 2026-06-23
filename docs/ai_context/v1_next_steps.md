# v1 后续计划：从工程链路走向可比较实验

本文档回答当前阶段的三个问题：

```text
v1 是否已经结束？
接下来 v1 还要补什么？
现在应该先做 rerank，还是先调整分块策略？
```

## 1. 当前判断

当前结论：

```text
v1 工程基线已经完成。
v1 评测实验尚未完成。
```

已经完成的是：

```text
ParsedDocument -> Chunk -> BAAI/bge-m3 Embedding -> Dense Retrieval -> Metrics -> HTML Review
```

还没有完成的是：

```text
足够覆盖 factual / keyword 的 query set
基于人工 judgment 的稳定指标
分块参数与分块策略对比
失败 case 的结构化归因
```

因此，当前 v1 可以作为第一条 dense retrieval baseline，但还不能作为稳定 benchmark 结论。

## 2. 当前事实状态

当前正式 baseline：

```text
chunk_strategy: fixed_512_overlap_80
chunk_unit: character-based approximation
embedding_model: BAAI/bge-m3
embedding_dim: 1024
retriever: dense_numpy cosine similarity
top_k: 10
```

当前数据规模：

```text
7 个文档
164 个 chunk
5 条 smoke query
```

当前产物：

```text
data/chunks/chunks.fixed_512_overlap_80.v1.jsonl
data/embeddings/embeddings.bge_m3.v1.jsonl
eval/queries.v1.smoke.jsonl
eval/judgments.v1.manual.jsonl
results/retrieval.v1.dense.jsonl
results/metrics.v1.dense.json
results/v1_query_review.html
```

注意：

```text
当前 embedding 仍存放为本地 JSONL 文件，尚未进入 Qdrant。
当前 HashEmbeddingProvider 只是 fallback，不是正式指标来源。
当前分块名沿用了 fixed_512_overlap_80，但实现上是按字符跨度近似，不是真正 tokenizer token。
```

## 3. v1 剩余任务

### 3.1 扩充 query set

当前 5 条 query 只能用于烟测。下一步需要扩充到 15-25 条，先不追求大规模，但要覆盖不同失败模式。

建议类型：

```text
factual
  查询某个明确事实、状态、流程、配置项。

keyword
  查询术语、接口名、模块名、技术名、指标名、英文缩写。

section_lookup
  查询某个主题在哪个文档区域被讨论。

definition
  查询某个概念、组件或字段的定义。
```

v1 当前优先补两类：

```text
factual
keyword
```

原因：

```text
factual 能检验 dense retrieval 是否能找回语义证据。
keyword 能暴露纯向量召回对精确词、接口名、缩写、字段名的弱点。
```

## 4. 指标计划

v1 剩余阶段继续以检索层指标为主：

```text
Recall@5
Recall@10
MRR@10
NDCG@10
Precision@5
Precision@10
```

下一步新增两类记录：

```text
strict_recall@5 / strict_recall@10
  只把 relevance = 2 作为命中。

judgment_based_ndcg@10
  使用人工对 top10 的逐 rank judgment 重新计算 NDCG。
```

这样可以区分：

```text
预设 gold 是否被找回
人工看 top10 后，真实排序质量到底如何
```

## 5. 参数实验计划

当前不需要一次性测很多参数，先做最小可比较矩阵。

建议 v1.1 参数组：

```text
fixed_384_overlap_64
fixed_512_overlap_80
fixed_768_overlap_120
```

每组都记录：

```text
num_chunks
avg_chunk_chars
embedding_build_seconds
query_latency_ms
Recall@10
MRR@10
NDCG@10
典型失败 case
```

重点不是找到完美参数，而是学习：

```text
chunk 变小是否提升精确定位？
chunk 变大是否减少语义截断？
overlap 是否能缓解相邻 chunk 割裂？
chunk 数量增加会带来多少 embedding 和检索成本？
```

## 6. 分块策略优先级

人工分析已经暴露出固定 chunk 的主要问题：

```text
关键流程被切到相邻 chunk
完整答案 chunk 排名靠后
docx 没有 section，导致标题与内容关系丢失
简历类文档的项目块被硬切断
```

因此下一步不建议直接把 reranker 作为主线。

推荐顺序：

```text
1. 先补 query set 和人工 judgment。
2. 对 fixed chunk 做 2-3 组参数对比。
3. 实现一个轻量结构感知分块策略。
4. 用相同 query set 对比 fixed vs structure-aware。
5. 如果 Recall@10 尚可但 MRR/NDCG 不理想，再引入 reranker。
```

理由：

```text
reranker 只能重排已经召回的候选 chunk。
如果 chunk 本身切断了答案，或者正确证据被拆成多个不完整片段，reranker 不能真正修复证据结构。
```

## 7. 下一种分块策略建议

下一步建议实现：

```text
structure_aware_v1
```

核心规则：

```text
Markdown:
  优先按 heading section 切。
  短 section 保持完整。
  长 section 再按固定长度切。
  chunk text 继续注入 section_path。

Tika docx/txt:
  先做段落级切分。
  尝试识别疑似标题行。
  保留相邻短段落合并。
  长段落再固定切。
```

该策略仍然是轻量启发式，不追求一次解决所有 docx 结构恢复问题。

## 8. rerank 何时进入

可以进入 rerank 的条件：

```text
query set 至少 15 条
已经有 fixed 与 structure-aware 两个分块 baseline
Recall@10 不低，但 MRR@10 / NDCG@10 明显不够
HTML review 能看出正确 chunk 已在 top10 或 top20 内，只是排序靠后
```

到那时 reranker 的目标很清楚：

```text
不负责找更多候选。
负责把已经召回的高相关 chunk 排到更前。
```

建议候选模型：

```text
BAAI/bge-reranker-v2-m3
```

主看指标：

```text
MRR@10
NDCG@10
Precision@5
```

## 9. v1 结束标准

v1 可以结束的条件：

```text
至少 15 条 query，其中 factual 和 keyword 都有覆盖
每条 query 有人工确认 relevant_chunks
至少完成 fixed_512 与一个改进分块策略对比
metrics 能稳定输出并可复现
HTML review 能用于逐条 case 分析
v1_summary.md 更新最终结论
```

v1 结束时应能回答：

```text
当前 dense retrieval baseline 的真实强弱是什么？
失败主要来自 embedding、分块、query 类型，还是文档解析？
下一阶段加入 BM25 / reranker 的理由分别是什么？
```
