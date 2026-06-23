# RAG / Python / ML 知识补全

这份文档用于补齐本项目需要的背景知识。它不追求覆盖所有 NLP / 机器学习理论，而是围绕当前 arXiv 科研 RAG 项目，解释每个概念在工程里到底负责什么、为什么需要它、后面如何评估它是否有效。

## 1. 项目整体视角

本项目要做的不是简单调用一个 RAG 框架，而是从数据、解析、分块、检索、重排、生成、评测几个环节逐步搭建，并用指标证明每个改动是否真的带来收益。

整体链路:

```text
论文数据
  -> LaTeX 解析
  -> 文本分块
  -> embedding 向量化
  -> 向量库 / BM25 索引
  -> query 检索
  -> rerank 重排
  -> 拼接上下文
  -> LLM 生成答案
  -> 自动化评测
```

可以把它理解成两条线:

```text
离线建库线:
论文 -> 解析 -> 分块 -> 向量化 -> 建索引

在线问答线:
用户问题 -> 检索 -> 重排 -> 组装上下文 -> 生成答案
```

RAG 的关键不是让 LLM “记住”论文，而是在回答前先把相关证据检索出来，再让 LLM 基于证据回答。

## 2. RAG 是什么

RAG 是 Retrieval-Augmented Generation，意思是“检索增强生成”。

普通 LLM 回答问题时，只依赖模型参数里的知识和当前 prompt。RAG 会在回答前多做一步:

```text
先从外部知识库找相关资料，再把资料塞进 prompt，让 LLM 基于资料回答。
```

RAG 的价值:

- 降低幻觉:答案有外部证据支撑。
- 支持私有/新数据:模型没训练过的论文也能回答。
- 可追溯:能展示答案来自哪些 chunk。
- 可更新:更新知识库比重新训练模型容易。

RAG 的主要风险:

- 检索不到正确资料，LLM 就没有证据。
- 检索到了但排序差，核心证据被埋在后面。
- chunk 切得不好，证据被切碎或混入太多噪声。
- prompt 太长或上下文组装差，LLM 没用好证据。

所以本项目先重点评估检索，而不是一上来追求漂亮回答。

## 3. 数据、文档、chunk

原始数据是 arXiv LaTeX 源码。

解析后的文档可以理解成:

```json
{
  "doc_id": "2305.12345",
  "title": "A Survey of Retrieval-Augmented Generation",
  "sections": [...],
  "text": "完整论文正文..."
}
```

chunk 是从文档里切出来的小文本块。RAG 不会每次把整篇论文都塞给 LLM，而是先检索最相关的 chunk。

例如:

```json
{
  "doc_id": "2305.12345",
  "chunk_id": "fixed_512_c012",
  "chunk_strategy": "fixed_512_overlap_50",
  "section_path": ["Methods", "Retrieval"],
  "start_char": 18240,
  "end_char": 19680,
  "text": "HyDE generates a hypothetical document..."
}
```

重要概念:

- `doc_id`:来自哪篇论文。
- `chunk_id`:当前分块策略下的 chunk 编号。
- `chunk_strategy`:如何切出来的，例如固定 512 token。
- `section_path`:来自哪个章节。
- `start_char` / `end_char`:在解析后正文中的位置。
- `text`:真正用于 embedding / 检索 / 生成的文本。

`chunk_id` 可能随分块策略变化而变化，所以要保留 `doc_id + section_path + start_char + end_char` 这类稳定字段，方便后续重新对齐评测集。

## 4. Token 与 tiktoken

LLM 和 embedding 模型通常不是按“字”或“单词”处理文本，而是按 token 处理文本。

token 可以理解成模型眼里的文本单位。一个英文单词可能是一个 token，也可能拆成多个 token；中文、符号、公式也会被切成 token。

`tiktoken` 的作用是数 token。

在本项目里，它主要用于:

- 控制 chunk 大小，例如 512 token。
- 控制 chunk overlap，例如 50 token。
- 控制 prompt 长度，避免超过 LLM 上下文窗口。
- 粗略估算调用成本。

例子:

```python
import tiktoken

enc = tiktoken.get_encoding("cl100k_base")
tokens = enc.encode("What is retrieval augmented generation?")
print(len(tokens))
```

在 v0 固定分块里，`512 token + 50 overlap` 就需要类似 `tiktoken` 的工具来实现。

## 5. Embedding 是什么

embedding 是把文本变成向量。

文本:

```text
HyDE generates a hypothetical document before retrieval.
```

经过 embedding 模型后，会变成类似:

```text
[0.12, -0.03, 0.44, ...]
```

这个向量表示文本的语义位置。语义接近的文本，向量距离通常更近。

在 RAG 中:

```text
chunk text -> embedding vector -> 存入 Qdrant
query text -> embedding vector -> 搜索相近 chunk
```

embedding 检索擅长找语义相近内容。例如用户没有写出完全相同的关键词，但意思接近，向量检索仍可能找得到。

局限:

- 对罕见缩写、方法名、公式名可能不如关键词检索敏感。
- 模型不同，领域效果不同。
- chunk 太长或太短都会影响向量表达。

本项目默认 embedding 模型是 `BAAI/bge-m3`，后续用 SPECTER2 做领域模型对照。

## 6. BM25 与 rank-bm25

BM25 是一种经典关键词检索算法。它不是深度学习模型，而是基于词频、逆文档频率、文档长度等规则打分。

它回答的问题是:

```text
query 里的关键词，在这个 chunk 中是否出现？出现得是否有区分度？
```

`rank-bm25` 是 Python 里一个轻量 BM25 实现。

BM25 擅长:

- 方法名:HyDE、RRF、LoRA。
- 指标名:MRR、NDCG、Recall@k。
- 模型名:BGE-M3、SPECTER2。
- 罕见术语和精确缩写。

embedding 擅长语义，BM25 擅长词面匹配，所以 v1 会做混合检索:

```text
向量检索结果 + BM25 结果 -> RRF 融合
```

## 7. RRF 是什么

RRF 是 Reciprocal Rank Fusion，用来融合多个检索器的排名。

比如同一个 query:

```text
向量检索排名: A, B, C
BM25 排名: C, D, A
```

RRF 不直接比较两个系统的原始分数，而是根据排名加分:

```text
score(d) = sum(1 / (k + rank_i(d)))
```

常用 `k=60`。

它的好处是简单、稳定、不要求不同检索器分数同尺度。v1 重点看 RRF 是否提升 Recall。

## 8. Rerank 是什么

第一阶段检索通常先召回一批候选，例如 top-50。reranker 再对这些候选重新打分排序，取 top-10 给 LLM。

两阶段结构:

```text
第一阶段 retrieve:
快，负责多找一些可能相关的 chunk。

第二阶段 rerank:
慢，但判断更精细，负责把最相关 chunk 排到前面。
```

本项目默认 reranker 是 `BAAI/bge-reranker-v2-m3`。

reranker 通常是 cross-encoder。它不是分别给 query 和 chunk 编向量，而是把 query 和 chunk 放在一起，让模型判断二者是否相关。

对比:

```text
embedding 检索:
query -> 向量
chunk -> 向量
比较两个向量距离

reranker:
输入 query + chunk
直接输出相关性分数
```

reranker 更准，但更慢。所以它只处理第一阶段召回出来的少量候选。

## 9. PyTorch、transformers、FlagEmbedding、sentence-transformers

这几个依赖的关系可以这样看:

```text
PyTorch
  -> transformers
    -> FlagEmbedding / sentence-transformers
      -> 你的 embed.py / rerank.py
```

`PyTorch` 是深度学习运行时。负责:

- 张量计算。
- GPU / CPU 执行。
- FP16。
- batch 计算。
- 显存占用。

`transformers` 是 HuggingFace 的模型基础设施。负责:

- 加载模型结构。
- 加载 tokenizer。
- 加载模型权重。
- 提供 Transformer 模型的通用接口。

`FlagEmbedding` 是 BAAI/BGE 系列模型的官方封装。你会用它跑 `bge-m3` 和 `bge-reranker-v2-m3`。

`sentence-transformers` 是面向 embedding / reranking 的高层封装，API 更容易用。

你短期不需要深入训练神经网络，但需要知道:

```text
本地模型能不能跑、用 CPU 还是 GPU、batch 多大、显存是否爆掉，都和 PyTorch 有关。
```

## 10. Qdrant 是什么

Qdrant 是向量数据库。

它负责存储:

```text
chunk_id
chunk text
metadata
embedding vector
```

并支持根据 query 向量查找最相似的 chunk。

向量检索流程:

```text
query -> embedding vector -> Qdrant search -> top-k chunks
```

早期可以用 Qdrant 的 `:memory:` 模式或本地 Docker。项目后期如果加前端，Qdrant 也方便通过服务层展示检索结果。

## 11. 评测集是什么

评测集是人工确认过的标准答案集合。

它不是模型自动生成出来就可信的东西，而是:

```text
人工定义“对于这个 query，哪些 chunk 是正确证据”
```

一条评测样例:

```json
{
  "query_id": "q001",
  "query": "What is reciprocal rank fusion used for in hybrid retrieval?",
  "query_type": "factual",
  "relevant_chunks": [
    {
      "doc_id": "2305.12345",
      "chunk_id": "fixed_512_c012",
      "chunk_strategy": "fixed_512_overlap_50",
      "section_path": ["Methods"],
      "start_char": 1000,
      "end_char": 1500,
      "relevance": 2
    }
  ],
  "notes": "c012 directly explains RRF fusion."
}
```

流程:

```text
先人工/半人工构造评测集
再让不同 RAG 版本检索
最后自动计算 Recall / MRR / NDCG
```

人工负责定义什么是正确证据，程序负责判断模型有没有找回来、排得是否靠前。

## 12. relevance 与 query_type

`relevance` 表示 chunk 和 query 的相关等级。

```text
0:不相关。不能作为回答 query 的证据。
1:部分相关。提供背景、局部信息或辅助证据。
2:高度相关。可以直接回答 query，或包含核心证据。
```

`query_type` 表示问题类型。

```text
factual:
事实型问题。询问定义、方法、指标、结论等，通常 1 个 chunk 就能回答。

comparative:
比较型问题。需要比较多个方法、模型、指标或实验设置。

multi-hop:
多跳问题。需要跨多个 chunk、章节或论文组合证据。
```

这些字段后续用于分组分析:

```text
BM25 是否更适合术语型 factual query？
rerank 是否主要提升 comparative query 的排序？
query rewrite 是否只对 multi-hop 有帮助？
```

## 13. Recall、MRR、NDCG

这些指标用于评估检索结果。

### Recall@k

Recall 关注:

```text
该找回的相关 chunk，找回了多少？
```

公式:

```text
Recall@k = top-k 中命中的相关 chunk 数 / 评测集中所有相关 chunk 数
```

它回答:

```text
系统有没有把证据捞回来？
```

RAG 中 Recall 很关键，因为证据没被检索出来，LLM 就看不到。

### MRR

MRR 关注:

```text
第一个相关结果排在多前面？
```

单条 query:

```text
RR = 1 / 第一个相关结果的排名
```

多个 query 的 RR 平均值就是 MRR。

它回答:

```text
用户是不是很快能看到第一个有用证据？
```

rerank 往往会明显影响 MRR。

### NDCG@k

NDCG 关注:

```text
高质量证据是否排在前面？
```

它会考虑:

- relevance=2 比 relevance=1 更重要。
- 排名越靠前越重要。

可以先把它理解成:

```text
排序质量分数，通常 0 到 1，越高越好。
```

三者区别:

```text
Recall:找没找到。
MRR:第一个相关结果排多前。
NDCG:高质量结果整体排得是否合理。
```

## 14. 为什么 v0/v1/v2 分别看不同指标

v0 是纯向量 baseline，重点确认语义检索能否找回相关证据。

```text
重点看 Recall@10 / Recall@20。
```

v1 加 BM25 + RRF，目标是召回更多术语、缩写、关键词相关 chunk。

```text
重点看 Recall 是否提升。
```

v2 加 rerank，候选集基本不变，只是排序变化。

```text
重点看 MRR / NDCG 是否提升。
```

如果 v2 Recall 没明显变化但 MRR/NDCG 上升，这是合理现象，说明 reranker 没多找证据，但把证据排得更靠前了。

## 15. 自定义 LLM HTTP 接口

本项目不默认绑定 OpenAI / Anthropic SDK，而是通过 `httpx` 调自定义接口。

抽象上只需要一个函数:

```python
def generate_answer(prompt: str) -> str:
    ...
```

后续无论接哪个服务，只要保持这个函数返回字符串即可。

这能让检索部分和生成模型解耦:

```text
retrieve/rerank 负责找证据
generate 负责调用外部 LLM
```

前期评测主要看检索，可以先不深入生成质量。

## 16. Python 工程结构

建议把代码按职责拆开:

```text
pipeline/parse.py       LaTeX 解析
pipeline/chunk.py       分块
pipeline/embed.py       embedding
pipeline/retrieve.py    向量检索 / BM25 / RRF
pipeline/rerank.py      rerank
pipeline/generate.py    LLM 调用
eval/metrics.py         Recall / MRR / NDCG
eval/runner.py          自动化评测执行器
configs/                各版本配置
```

这样做的好处:

- 每个模块可以单独测试。
- v0/v1/v2 只换配置或 pipeline，不改评测逻辑。
- 面试时能讲清楚每个组件的责任边界。

## 17. 推荐学习顺序

不要先补完整 NLP 理论。更适合边做边学:

```text
1. 先理解 RAG 全链路。
2. 学 token / chunk / embedding / vector search。
3. 做 v0 纯向量检索。
4. 学 BM25 / RRF，做 v1 混合检索。
5. 学 reranker / cross-encoder，做 v2 重排。
6. 学 Recall / MRR / NDCG，贯穿每个版本评测。
7. 后续再补 query rewrite / HyDE / multi-hop。
```

每学一个概念，都问三个问题:

```text
它在 pipeline 里负责什么？
它解决了哪个问题？
它的效果用哪个指标证明？
```

## 18. 一句话地图

```text
tiktoken:数 token，用于分块和控制 prompt 长度。
PyTorch:跑模型，处理 GPU/CPU/FP16/batch。
transformers:加载 HuggingFace Transformer 模型。
FlagEmbedding:跑 BGE embedding/reranker 的封装。
sentence-transformers:embedding/reranking 的易用接口。
Qdrant:存向量并做相似度搜索。
rank-bm25:做关键词检索。
RRF:融合向量检索和 BM25 排名。
reranker:把候选 chunk 重新排序。
Recall:看证据找回多少。
MRR:看第一个相关证据排多前。
NDCG:看高质量证据整体是否排得靠前。
```
