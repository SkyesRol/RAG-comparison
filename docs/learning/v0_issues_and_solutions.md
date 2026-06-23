# v0 问题复盘与解决方案

本文档记录 v0 阶段实际遇到的问题、原因分析和解决方案，作为后续学习与复盘材料。

## 1. PowerShell 中文显示乱码

### 现象

读取 Markdown 或 JSONL 时，PowerShell 输出中文出现乱码。

例如：

```text
RAG 椤圭洰...
```

### 原因

文件本身是 UTF-8，但 Windows PowerShell 的控制台编码可能不是 UTF-8。

这是终端显示问题，不代表文件内容损坏。

### 解决方案

使用 Python 按 UTF-8 读取并验证 JSON：

```python
import json
from pathlib import Path

rows = [
    json.loads(line)
    for line in Path("data/parsed/docs.v0.jsonl").read_text(encoding="utf-8").splitlines()
    if line.strip()
]
```

必要时用 `unicode_escape` 输出检查：

```python
print(text.encode("unicode_escape").decode())
```

### 学习结论

解析质量判断不能只看终端显示，要确认文件编码和 JSON 可读性。

## 2. pytest 没有安装

### 现象

运行：

```bash
python -m pytest -q
```

报错：

```text
No module named pytest
```

### 原因

当前运行时缺少开发依赖。

### 解决方案

安装依赖：

```bash
python -m pip install -r requirements.txt -r requirements-dev.txt
```

安装后测试通过：

```text
7 passed
```

### 学习结论

项目应显式区分：

```text
requirements.txt
requirements-dev.txt
```

运行测试前需要确保 dev 依赖安装完成。

## 3. Docker 权限问题

### 现象

运行 Docker 命令时出现：

```text
permission denied while trying to connect to the docker API
```

### 原因

Docker Desktop 未启动、当前终端无权限，或沙箱环境不能直接访问 Docker API。

### 解决方案

1. 启动 Docker Desktop。
2. 登录 Docker。
3. 在需要时使用提权命令访问 Docker。
4. 确认容器状态：

```bash
docker ps --filter name=rag-tika
```

### 学习结论

Docker 命令能被找到，不代表 Docker daemon 可访问。

需要分别确认：

```text
docker 命令存在
Docker Desktop 正在运行
当前用户有访问权限
```

## 4. Tika txt 返回空文本

### 现象

Tika Server 可用，但解析 `tika_smoke.txt` 后 `canonical_text` 为空。

warning：

```text
empty_text
```

### 原因

Python 请求 `/tika` 时没有传合适的 `Content-Type`。

PowerShell 手动调用时加上：

```text
Content-Type: text/plain
```

即可正常返回文本。

### 解决方案

在 `pipeline/parse_tika.py` 中根据文件名推断 MIME 类型：

```python
import mimetypes

def _content_type(path: Path) -> str:
    guessed, _ = mimetypes.guess_type(path.name)
    return guessed or "application/octet-stream"
```

请求 `/tika` 和 `/meta` 时带上：

```python
headers={
    "Accept": "text/plain",
    "Content-Type": _content_type(path),
}
```

### 学习结论

HTTP 文档解析接口不只是上传 bytes，还要正确传 MIME 类型。

## 5. Tika 输出 `[image: ]`

### 现象

解析 docx 简历时，文本开头出现：

```text
[image: ]
```

并导致标题被识别为 `[image: ]`。

### 初始误判

直觉上认为文档里没有图片，所以怀疑 Tika 解析错误。

### 实际排查

检查 docx 内部 zip 结构后发现：

```text
word/media/image1.png 451x8
word/media/image2.png 727x2
word/media/image3.png 727x2
```

这些图片非常扁，更像分割线或版式装饰，不是内容型图片。

### 解决方案

在 `normalize_tika_text()` 中删除独占一行的图片占位：

```text
[image: ]
[image: decorative]
```

清理后：

```text
image_markers: 0
title 不再被 [image: ] 污染
```

### 学习结论

Tika 的 `[image: ]` 不一定代表内容型图片。

应区分：

```text
装饰图片 -> 清理
语义图片 -> 后续提取、OCR、caption、参与多模态 RAG
```

## 6. docx 中存在超长空格

### 现象

简历中有类似：

```text
前端 / AI Agent 工程师 • 上海                                                                 10/2025 - 04/2026
```

### 原因

Word 使用空格或版式对象实现左右对齐。

Tika 转纯文本后保留了大量空格。

### 解决方案

在 `normalize_tika_text()` 中将 4 个以上连续空格或 tab 压缩为 1 个空格。

### 学习结论

Office 文档转纯文本后经常带有版式空白。

这类空白通常对 RAG 没有语义价值，可以保守压缩。

## 7. bullet 符号不统一

### 现象

docx 解析后出现：

```text
· AI 应用开发
• AI 应用开发
```

### 原因

Word、PDF、HTML 中 bullet 来源不同，转纯文本后符号不稳定。

### 解决方案

在 `normalize_tika_text()` 中将行首 bullet 统一为：

```text
-
```

示例：

```text
· AI Agent
```

变为：

```text
- AI Agent
```

### 学习结论

列表结构应尽量归一化，这有利于后续 chunk 和 embedding。

## 8. Tika 文档没有 section

### 现象

Markdown 文档可以生成 sections。

docx/txt 解析后：

```text
sections: []
```

### 原因

Markdown heading 是显式结构：

```text
# / ## / ###
```

但 docx/pdf/html 的结构复杂得多，Tika 当前只输出纯文本和 metadata。

### 解决方案

v0 暂不强行生成 Tika sections。

当前策略：

```text
Markdown -> 生成 sections
Tika -> 只生成 canonical_text
```

后续可以考虑：

```text
docx 段落样式识别
HTML heading 识别
PDF layout 分析
基于正则的标题检测
基于 LLM 的结构恢复
```

### 学习结论

不要把所有文档格式都强行套用 Markdown section 模型。

结构恢复应作为独立阶段设计。

## 9. Markdown 父标题 section 较短

### 现象

Markdown parser 当前每个 heading 都生成独立 section。

例如：

```text
1.3 鉴权流程
步骤1
步骤2
步骤3
```

会生成多个 section。

父标题 `1.3 鉴权流程` 不会自动包含所有步骤内容。

### 原因

当前实现规则是：

```text
section 从当前 heading 开始，到下一个 heading 前结束
```

### 解决方案

v0 保持简单。

后续 chunk 阶段再决定：

```text
是否聚合父子 section
是否只对叶子 section 分块
是否将 section_path 注入 chunk text
```

### 学习结论

section 解析和 chunk 策略不是同一件事。

v0 只负责保留结构，v1/v2 再决定如何用于检索。

## 10. 多模态图片语义暂未进入 RAG

### 现象

当前 Tika parser 会清理装饰性 `[image: ]`。

但如果文档中存在架构图、流程图、截图等语义图片，简单删除会丢失信息。

### 当前策略

v0 只处理明显装饰图片。

后续多模态 RAG 可考虑：

```text
提取图片
判断图片是否有语义价值
OCR
多模态模型生成 caption
caption embedding
image embedding
将 image_id 与 section/chunk 关联
```

### 学习结论

图片处理要分层：

```text
装饰图片 -> 删除
语义图片 -> 提取并结构化
```

不要在 v0 阶段把问题做复杂。

## 11. parse quality 指标理解

### 当前 v0 指标

```text
num_files
num_parsed
num_failed
parse_success_rate
non_empty_text_rate
avg_canonical_text_chars
median_canonical_text_chars
num_docs_with_sections
section_detection_rate
num_warnings_by_code
markdown_heading_detection_rate
tika_available
```

### 重要理解

这些不是最终 RAG 指标。

它们回答的是：

```text
文档是否成功转成可用于后续 chunk 和 embedding 的文本？
```

最终 RAG 指标会在后续阶段加入：

```text
Recall@k
MRR@k
NDCG@k
Faithfulness
Answer Relevancy
Context Precision
Context Recall
```

### 学习结论

v0 的指标是“解析质量指标”，不是“检索质量指标”。

解析质量会影响后续 Recall 上限。

## 12. v0 总体结论

v0 的核心经验：

```text
先把文档稳定解析成统一结构，再谈 embedding。
不要急于上复杂 RAG。
不同文档格式的结构能力不同。
Tika 能解决通用解析，但不能自动解决所有结构恢复问题。
normalize 是 RAG 前处理里非常重要的一层。
每一次清理规则都要保守，避免误删语义。
```

当前可以进入 v1：

```text
固定分块 + embedding baseline
```

