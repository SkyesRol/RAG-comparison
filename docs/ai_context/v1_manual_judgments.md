# v1 人工相关性评价记录

本文记录 `eval/judgments.v1.manual.jsonl` 的用途和含义。

## 文件位置

```text
eval/judgments.v1.manual.jsonl
```

来源：

```text
docs/ai_context/关于每个 query 命中的chunk相关性评价.md
```

## 作用

该文件记录人工对 v1 检索结果 top10 的逐条相关性评价。

它不同于：

```text
eval/queries.v1.smoke.jsonl
```

区别：

```text
queries.v1.smoke.jsonl
  是检索前预设的 gold chunks。

judgments.v1.manual.jsonl
  是检索后，人工对每个 rank 命中结果的实际评价。
```

## 相关性等级

```text
0 = 不相关
1 = 部分相关、背景相关、上下文相关
2 = 核心证据，可直接回答 query 或应作为 gold hit
```

## 当前人工观察结论

```text
Q1:
  检索到了多个相关 chunk，但固定 512 字符分块导致关键流程被切断。

Q2:
  模型找到正确文档区域，但完整答案 chunk 排在 rank5。

Q3:
  检索效果较好，top10 基本都来自正确文档。

Q4:
  简历 docx 没有 section，固定字符分块切断 Agent 相关内容，导致排序不理想。

Q5:
  rank1 精准命中，后续结果多为同文档上下文或噪声。
```

## 后续用途

可以用于：

```text
重新计算基于人工 judgment 的 NDCG / MRR
分析每个 query 的排序问题
更新 eval/queries.v1.smoke.jsonl 中的 gold chunks
指导 v2 chunk 策略优化
指导 v2 BM25 / hybrid / reranker 对比
```
