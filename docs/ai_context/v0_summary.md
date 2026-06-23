# v0 阶段总结

本文档记录当前 RAG 项目 v0 阶段的完成情况，供后续 AI 协作和工程接续使用。

## 1. 阶段目标

v0 的目标是建立文档解析基础设施，而不是完成完整 RAG 问答。

核心问题：

```text
原始文档能否被稳定读取？
解析结果是否能统一为 ParsedDocument？
文本是否非空、可追踪、可进入后续 chunk 和 embedding？
Markdown 结构是否能保留？
Tika 是否能解析常见非 Markdown 文档？
parse quality 是否能被记录？
```

## 2. 当前完成项

已完成：

```text
项目骨架
依赖文件
v0 配置文件
ParsedDocument / Section / ParseWarning schema
Markdown parser
Apache Tika parser
统一 parse runner
Tika 专用 normalize
parse quality 报告
pytest 测试
样本文档烟测
Tika Docker 连通性测试
文档目录整理
```

当前不属于 v0 范围：

```text
正式 chunk 策略
embedding
Qdrant 建库
BM25
reranker
正式 query eval set
Faithfulness 等生成质量指标
```

## 3. 当前关键文件

配置：

```text
configs/v0.yaml
```

核心代码：

```text
pipeline/schemas.py
pipeline/normalize.py
pipeline/parse_markdown.py
pipeline/parse_tika.py
pipeline/parse.py
pipeline/parse_quality.py
```

测试：

```text
tests/test_schemas.py
tests/test_normalize.py
tests/test_parse_markdown.py
```

AI 上下文文档：

```text
docs/ai_context/v0.md
docs/ai_context/v0_summary.md
docs/ai_context/tika_usage.md
docs/ai_context/deployment_plan.md
```

学习文档：

```text
docs/learning/RAG项目规划.md
docs/learning/v0_issues_and_solutions.md
```

## 4. 当前数据样本

当前样本目录：

```text
data/raw/samples/
```

已测试样本：

```text
rag_project_notes.md
Tiiny 硬件连接与服务接口文档.md
tika_smoke.txt
Front End Developer Resume (1).docx
```

说明：

```text
Markdown 样本用于验证 Markdown parser。
txt/docx 样本用于验证 Tika parser。
```

## 5. 当前 Tika 状态

已拉取镜像：

```text
apache/tika:3.3.1.0
```

当前容器名：

```text
rag-tika
```

当前本地服务地址：

```text
http://127.0.0.1:9998
```

健康检查：

```text
GET /version -> Apache Tika 3.3.1
```

Python 检查：

```python
from pipeline.parse_tika import check_tika_available

check_tika_available("http://127.0.0.1:9998")
```

预期：

```text
True
```

## 6. 当前验证结果

最终 pytest：

```text
7 passed
```

最终 parse runner：

```text
num_files: 4
num_parsed: 4
num_failed: 0
tika_available: true
```

最终 parse quality：

```text
parse_success_rate: 1.0
non_empty_text_rate: 1.0
markdown_heading_detection_rate: 1.0
num_warnings_by_code: {}
```

当前 `section_detection_rate` 不是 1.0，原因是：

```text
Markdown 文档会生成 sections。
Tika 解析的 txt/docx 当前只输出 canonical_text，不生成 sections。
```

这属于当前实现边界，不是解析失败。

## 7. 当前数据结构状态

### ParsedDocument

```text
doc_id
source_path
file_type
parser
title
metadata
canonical_text
sections
parse_warnings
```

### Section

```text
section_id
section_path
level
start_char
end_char
text
```

### ParseWarning

```text
code
message
severity
```

当前 warning code 包括：

```text
empty_text
too_short
possible_scanned_pdf
encoding_suspicious
no_sections_detected
tika_server_unavailable
unsupported_file_type
parse_exception
```

## 8. Markdown 解析策略

当前 Markdown parser 使用标题结构划分 section：

```text
#      -> level 1
##     -> level 2
###    -> level 3
####   -> level 4
```

规则：

```text
每个 heading 生成一个 section。
section 从当前 heading 开始，到下一个 heading 前结束。
section_path 保存标题层级。
代码块里的 # 不会作为 heading。
```

注意：

```text
父标题 section 当前不会聚合所有子标题内容。
例如 “1.3 鉴权流程” 和 “步骤1/2/3” 会分别成为 section。
```

后续 v1/v2 如需更好的检索效果，可以在 chunk 阶段处理父子聚合。

## 9. Tika 解析策略

当前 Tika parser：

```text
检查 /version
PUT /tika 获取文本
PUT /meta 获取 metadata
根据文件后缀设置 Content-Type
使用 normalize_tika_text() 清理文本
输出 ParsedDocument
```

当前 Tika 不生成 sections。

原因：

```text
docx/pdf/html 的标题层级识别不能简单等同于 Markdown heading。
需要后续单独设计结构恢复策略。
```

## 10. Normalize 策略

当前通用 normalize：

```text
normalize_text()
```

用于 Markdown 等较干净文本。

当前 Tika 专用 normalize：

```text
normalize_tika_text()
```

清理内容：

```text
删除独占一行的 [image: ] 等图片占位
压缩 4 个以上连续空格或 tab
将行首的 • / · bullet 统一为 -
删除不可见控制字符
保留段落换行
```

注意：

```text
normalize_tika_text() 不用于 Markdown parser。
```

## 11. 常用命令

运行测试：

```bash
python -m pytest -q
```

运行解析：

```bash
python -m pipeline.parse --config configs/v0.yaml
```

生成质量报告：

```bash
python -m pipeline.parse_quality --config configs/v0.yaml
```

启动 Tika：

```bash
docker start rag-tika
```

停止 Tika：

```bash
docker stop rag-tika
```

查看 Tika：

```bash
docker ps --filter name=rag-tika
```

## 12. v0 完成判断

当前 v0 可以视为完成。

理由：

```text
Markdown 解析链路已跑通。
Tika 解析链路已跑通。
docx/txt 非 Markdown 样本已解析成功。
ParsedDocument JSONL 可生成。
parse quality report 可生成。
pytest 已通过。
Tika Docker 可用。
核心上下文文档已整理。
```

## 13. 下一阶段建议

下一阶段为 v1：

```text
固定分块 + embedding baseline
```

建议 v1 优先做：

```text
Chunk schema
fixed_512_overlap_80 分块
chunk 输出 JSONL
选择 embedding 模型
少量 query smoke test
为后续 Recall@k / MRR@k / NDCG@k 做准备
```

暂时不要急于做：

```text
复杂语义分块
reranker
正式 benchmark
生成式问答
Faithfulness
多模态 RAG
```

