# AI 上下文文档

该目录存放给后续 AI 协作使用的上下文文档。

这些文档的特点是：

```text
偏工程状态
偏执行约束
偏命令和配置
偏后续任务衔接
```

## 建议通过文档说明按需读取

1. [v0.md](v0.md)
2. [v0_summary.md](v0_summary.md)
3. [v1.md](v1.md)
4. [v1_summary.md](v1_summary.md)
5. [v1_next_steps.md](v1_next_steps.md)
6. [v1_manual_judgments.md](v1_manual_judgments.md)
7. [tika_usage.md](tika_usage.md)
8. [deployment_plan.md](deployment_plan.md)

## 文档说明

### v0.md

当前阶段实施规划。

用于回答：

```text
v0 要做什么？
哪些事情暂时不做？
解析结果应该输出到哪里？
parse quality 指标有哪些？
v0 完成标准是什么？
```

### tika_usage.md

Apache Tika 使用上下文。

用于回答：

```text
Tika 用哪个镜像？
Docker 如何启动和停止？
Python 如何调用 Tika？
Tika 常见错误如何排查？
后续部署时 Tika 应该如何放置？
```

### v0_summary.md

v0 阶段完成总结。

用于回答：

```text
v0 实际完成了什么？
当前验证指标是什么？
哪些能力属于当前边界？
下一阶段应该做什么？
```

### v1.md

v1 阶段实施计划。

用于回答：

```text
v1 是否只做分块和 embedding？
是否要加入 query eval？
需要计算哪些检索指标？
Chunk / Query / Retrieval Result schema 如何设计？
v1 如何为后续 hybrid retrieval 和 reranker 做 baseline？
```

### v1_summary.md

v1 阶段当前完成情况。

用于回答：

```text
v1 实际完成了什么？
当前 chunk / query / metrics 数量是多少？
当前 embedding 是否已经使用真实 bge-m3？
哪些结果只能视为 smoke eval？
```

### v1_next_steps.md

v1 剩余计划。

用于回答：

```text
v1 是否已经结束？
接下来应该补 query、测参数，还是上 reranker？
为什么当前更应该先做分块策略对比？
```

### v1_manual_judgments.md

v1 人工相关性评价说明。

用于回答：

```text
人工 judgment 文件是什么？
queries.v1.smoke.jsonl 和 judgments.v1.manual.jsonl 有什么区别？
当前人工分析暴露了哪些固定分块问题？
```

### deployment_plan.md

部署规划。

用于回答：

```text
Python 和 Tika 是否应该分服务？
云服务器如何选择？
Docker Compose 如何组织？
本地实验如何演进到服务器部署？
```
