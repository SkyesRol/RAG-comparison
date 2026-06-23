# LaTeX 解析问题深度复盘

> 范围：从 arXiv source 包进入 `pipeline/parse.py`，到生成 `data/parsed/docs.v0.jsonl` 与失败日志为止。
> 目标：解释本项目中 `IndexError`、`RecursionError`、PDF-only source、多文件 LaTeX 解析不完整等问题如何产生，如何排查，以及当前方案如何修复。
> 所有结论均基于当前源码和本轮运行结果，关键处标注 `文件:行号`。

## 0. 名词与角色速查

| 角色 | 所在文件 | 职责 |
| --- | --- | --- |
| `PaperMetadata` | `pipeline/schemas.py:6` | 记录论文 ID、标题、摘要、source 路径等输入元数据 |
| `ParsedDoc` | `pipeline/schemas.py:28` | parse 阶段的统一输出，包含 `canonical_text` 与 `sections` |
| `Section` | `pipeline/schemas.py:20` | 记录章节路径、章节文本与字符范围 |
| `parse_source()` | `pipeline/parse.py:342` | 单篇论文解析入口：校验 source、解压、找主 tex、展开 input、进入 LaTeX 解析 |
| `parse_latex()` | `pipeline/parse.py:286` | 将 LaTeX body 转成 `ParsedDoc` |
| `safe_latex_to_text()` | `pipeline/parse.py:245` | 对 `pylatexenc` 的安全包装，处理 `IndexError` / `RecursionError` 降级 |
| `chunk.py` | `pipeline/chunk.py:145` | 读取 `ParsedDoc`，把 `canonical_text` 切成 chunk；依赖 parse 的文本质量 |
| `parse_errors.v0.jsonl` | `results/tmp/parse_errors.v0.jsonl` | parse 失败日志，本轮只剩 PDF-only source 一条 |

## 1. 一句话全景

```text
arXiv source 包
  -> extract_source 校验并解压
  -> choose_main_tex 选择主 .tex
  -> expand_tex_inputs 展开 \input / \include
  -> document_body 截取正文
  -> SECTION_PATTERN 切章节
  -> safe_latex_to_text 调 pylatexenc，失败时清洗/分段/粗提取
  -> ParsedDoc(canonical_text, sections)
  -> chunk.py 基于 canonical_text 继续分块
```

本次 bug 的核心不是单个异常，而是：真实 arXiv source 比 MVP parser 预期复杂得多。如果没有容错，一个坏宏、坏环境、深层公式或 PDF-only 文件都可能让整篇论文退出解析。

## 2. 解析链路如何执行

### 2.1 输入来自 metadata

`PaperMetadata` 规定了 parse 阶段最重要的输入字段：`doc_id`、`arxiv_id`、`abstract`、`source_path` 等 `pipeline/schemas.py:6`。`run()` 逐行读取 `metadata.v0.jsonl`，把每条 metadata 转为 `PaperMetadata`，再调用 `parse_source()` `pipeline/parse.py:361`。

```python
rows = read_jsonl(metadata_path)
docs: list[ParsedDoc] = []
for row in rows:
    metadata = PaperMetadata.model_validate(row)
    try:
        docs.append(parse_source(metadata))
    except Exception as exc:
        append_jsonl(error_path, {...})
```

这里的设计是“单篇失败不影响批处理”：异常会写入 `results/tmp/parse_errors.v0.jsonl`，而不是中断所有论文 `pipeline/parse.py:365`。

### 2.2 source 包校验与解压

`parse_source()` 先检查 `source_path` 是否存在，然后创建临时目录，调用 `extract_source()` 解压 `pipeline/parse.py:342`。

```python
source_path = Path(metadata.source_path)
if not source_path.exists():
    raise FileNotFoundError(...)

with tempfile.TemporaryDirectory(...) as temp:
    extract_source(source_path, temp_dir)
```

现在 `extract_source()` 增加了 PDF 文件头检测：如果 source 文件前 8 个字节以 `%PDF` 开头，直接报错 `pipeline/parse.py:87`。

```python
header = source_path.read_bytes()[:8]
if header.startswith(b"%PDF"):
    raise ValueError(...)
```

为什么要这样做：本轮遇到 `2606.18158.tar.gz`，文件名像 source 包，但内容开头实际是 `%PDF-1.3`。如果不检测，后续会把 PDF 二进制当文本解析，可能产生“看似成功但正文是乱码”的假成功。

### 2.3 主 tex 选择

解压后，`find_tex_files()` 扫描所有 `.tex` 文件 `pipeline/parse.py:108`。`choose_main_tex()` 会给每个 tex 打分：包含 `\documentclass` 加 2 分，包含 `\begin{document}` 加 1 分，再按文件大小打破平局 `pipeline/parse.py:114`。

```python
has_documentclass = int("\\documentclass" in text)
has_begin_document = int("\\begin{document}" in text)
score = has_documentclass * 2 + has_begin_document
```

这个策略足够轻量，但不是完美。复杂项目可能有多个入口文件，或者主文件只负责引入章节。于是下一步必须处理 `\input` / `\include`。

### 2.4 多文件 LaTeX 展开

真实 arXiv 项目经常长这样：

```tex
\begin{document}
\maketitle
\input{sections/abstract}
\input{sections/intro}
\input{sections/methods}
\input{sections/results}
\input{sections/conclusion}
\end{document}
```

旧逻辑只读主 tex，不展开 `sections/*.tex`，所以会只得到一个“外壳”。本轮 `2606.18062` 之前只有约 744 字，展开 input 后恢复到约 36k 字。

当前 `expand_tex_inputs()` 会解析 `\input{...}` / `\include{...}`，补 `.tex` 后缀，读取本地文件并递归展开；同时用 `seen` 集合避免循环引用 `pipeline/parse.py:137`、`pipeline/parse.py:152`。

```python
resolved = resolve_input_path(base_dir, include_path)
if resolved in seen:
    return "[Skipped recursive input: ...]"
child_text = read_text(resolved)
return expand_tex_inputs(child_text, resolved.parent, child_seen)
```

这一步对 RAG 很关键。没有它，chunk 和 embedding 会基于残缺正文，后面评测再漂亮也只是建立在错误数据上。

#### 案例：`2606.18062` 的 `missing input`

这篇文章里，`arxiv.tex` 先 `\input{sections/appendix}`，而 `sections/appendix.tex` 里又继续引入：

```tex
\input{tables/used_model}
\input{tables/codebook}
\input{tables/codebook_counts}
\input{prompts/stage1_prompt.tex}
\input{prompts/stage2_prompt.tex}
\input{prompts/scorer_prompt.tex}
```

旧逻辑只按“当前子文件目录”找相对路径，于是它会把 `prompts/stage1_prompt.tex` 误判成 `sections/prompts/stage1_prompt.tex`，最终写入：

```text
[Missing input: prompts/stage1_prompt.tex]
```

这不是源文件真的缺了，而是路径解析策略太窄。对多层 `\input` 工程，单纯依赖当前目录不够，应该先试当前目录，再回退到项目根目录做补充搜索。

我把 `resolve_input_path()` 改成同时尝试 `base_dir` 和 `root_dir`，并把 `root_dir` 递归传下去。修完以后，这篇文章的 `missing input` 变成 0，`stage1_prompt`、`stage2_prompt`、`scorer_prompt` 都进入了 `canonical_text`，`quality_score` 也恢复到 `0.9742`。

这类 bug 很值得记住，因为它不是“解析器崩了”，而是“解析器悄悄少读了一段内容”。对 RAG 来说，这比直接报错更危险。

### 2.5 截取正文与识别章节

`document_body()` 只保留 `\begin{document}` 到 `\end{document}` 之间的内容 `pipeline/parse.py:181`。之后 `SECTION_PATTERN` 查找 `\section`、`\subsection`、`\subsubsection` `pipeline/parse.py:21`。

```python
SECTION_PATTERN = re.compile(
    r"\\(?P<level>section|subsection|subsubsection)\*?\s*\{...\}",
    re.DOTALL,
)
```

如果没有任何章节匹配，旧逻辑会把整篇 body 一次性丢给 `latex_to_text()` `pipeline/parse.py:293`。这正是 `RecursionError` 的高风险入口：整篇文档可能包含大量嵌套公式和宏，单次解析压力很大。

如果有章节，则逐段调用 `safe_latex_to_text()` 转章节标题和章节正文 `pipeline/parse.py:309`、`pipeline/parse.py:320`。

## 3. `IndexError` 如何产生

### 3.1 现象

本轮最早看到的失败日志包含：

```json
{"arxiv_id": "2606.18237", "error_type": "IndexError", "message": "list index out of range"}
{"arxiv_id": "2606.18193", "error_type": "IndexError", "message": "list index out of range"}
{"arxiv_id": "2512.23457", "error_type": "IndexError", "message": "list index out of range"}
```

进一步单篇 traceback 显示，错误发生在 `converter.latex_to_text(section_body)` 这一类调用上，底层进入 `pylatexenc.latex2text` 的 `macro_node_to_text` 或 `environment_node_to_text` 后抛出 `IndexError`。

### 3.2 最小示例

真实论文里常见这类 LaTeX：

```tex
\section{Method}

\newcommand{\score}[2]{\operatorname{score}(#1, #2)}

We compute \score{x} for each candidate.

\begin{figure}
  \centering
  \includegraphics[width=.9\textwidth]{figs/main}
  \caption{Pipeline with \score{q}{d}.}
\end{figure}
```

这个片段有几个风险：

- `\score` 定义需要 2 个参数，但正文里可能只给 1 个。
- `figure` 里有 `\includegraphics`、`\caption`、自定义宏混合。
- `pylatexenc` 不是完整 LaTeX 编译器，不能像 `pdflatex` 一样完整加载宏包和宏展开语义。

旧逻辑相当于：

```python
section_text = converter.latex_to_text(section_body)
```

如果 `pylatexenc` 内部认为某个宏应该有第 2 个参数，但解析出来的参数列表只有 1 个，就会访问不存在的列表位置，产生：

```text
IndexError: list index out of range
```

这就是“源码不一定错，但 parser 的宏理解能力不够”导致的异常。

### 3.3 在本项目里的成因链

```mermaid
flowchart TD
    A["section_body 包含复杂 LaTeX"] --> B["旧逻辑直接调用 pylatexenc.latex_to_text"]
    B --> C["pylatexenc 尝试解析宏 / 环境参数"]
    C --> D{"参数数量或环境结构符合预期吗？"}
    D -->|是| E["转成普通文本"]
    D -->|否| F["访问不存在的参数位置"]
    F --> G["IndexError: list index out of range"]
    G --> H["整篇论文 parse 失败，写入 parse_errors"]
```

## 4. `RecursionError` 如何产生

### 4.1 现象

本轮 `2606.18158` 最早报过：

```json
{"arxiv_id": "2606.18158", "error_type": "RecursionError", "message": "maximum recursion depth exceeded"}
```

后续检查发现它本地 source 实际是 PDF，不是 LaTeX source；但 `RecursionError` 这个机制本身仍然值得理解，因为复杂 LaTeX 也可能触发。

### 4.2 最小示例

复杂公式可能长这样：

```tex
\[
\left(
  \frac{
    \left[
      \sum_i
      \left(
        \frac{
          \operatorname{softmax}
          \left(
            \frac{QK^\top}{\sqrt{d}}
          \right)
        }{
          1 + \left(\frac{a}{b}\right)
        }
      \right)
    \right]
  }{
    \left(1 + \left(1 + \left(1 + x\right)\right)\right)
  }
\right)
\]
```

`pylatexenc` 需要递归进入每一层 group、math node、macro node。如果嵌套过深，或者遇到不完整结构让解析器不断进入下一层，就会超过 Python 的递归深度。

旧逻辑中最危险的路径是没有识别到章节时：

```python
canonical_text = latex_to_text(body)
```

这会把整篇 body 一次性交给 `pylatexenc` `pipeline/parse.py:293`。一旦 body 里有极深嵌套公式或异常环境，就可能出现：

```text
RecursionError: maximum recursion depth exceeded
```

### 4.3 在本项目里的成因链

```mermaid
flowchart TD
    A["整篇 body 或超长 section_body"] --> B["pylatexenc LatexWalker 递归解析节点"]
    B --> C["math / group / macro / environment 嵌套层数增加"]
    C --> D{"递归深度低于 Python 限制吗？"}
    D -->|是| E["继续解析"]
    D -->|否| F["RecursionError"]
    F --> G["旧逻辑未捕获，整篇论文失败"]
```

## 5. PDF-only source 问题：比失败更危险的是假成功

本轮最终唯一失败是：

```json
{"arxiv_id": "2606.18158", "error_type": "ValueError", "message": "source archive is a PDF, not LaTeX source: data\\raw\\2606.18158.tar.gz"}
```

这是我们主动加的质量门槛。原因是 `2606.18158.tar.gz` 文件开头实际是：

```text
%PDF-1.3
```

如果不检查，解析器可能会把 PDF 压缩流当 Latin-1 文本读取，然后生成几十万字符的乱码 `canonical_text`。这会污染后续 chunk、embedding、检索和评测。现在 `extract_source()` 在进入 tar/gzip 解包前先判断 PDF 文件头 `pipeline/parse.py:87`。

这个经验很适合面试讲：工程上“能跑完”不等于“结果可信”。parse 阶段必须有质量门槛。

## 6. 当前解决方案如何工作

### 6.1 高风险环境清理

当前定义了一组高风险环境：`tikzpicture`、`pgfpicture`、`picture`、`axis`、`scope`、`lstlisting`、`minted`、`verbatim` `pipeline/parse.py:25`。

`strip_noisy_environments()` 会把这些环境整体替换为空白 `pipeline/parse.py:208`。代价是图形、代码块的细节可能丢失；收益是避免它们拖垮整篇论文解析。

### 6.2 宏定义清理

`strip_macro_definitions()` 会清理 `\newcommand`、`\renewcommand`、`\def`、`\Declare...`、`\usepackage`、`\documentclass` 等声明 `pipeline/parse.py:219`。

原因是这些声明本身不是正文证据，而且最容易让轻量 parser 对宏参数产生误判。清理它们能降低 `IndexError` 概率。

### 6.3 粗粒度 fallback

如果正常转换和清理后转换都失败，`safe_latex_to_text()` 会按空行分段逐段转换 `pipeline/parse.py:256`。单段失败时，调用 `rough_latex_to_text()` `pipeline/parse.py:263`。

`rough_latex_to_text()` 的策略是：

- 保留常见文本包装命令里的内容，如 `\textbf{...}`、`\emph{...}`、`\caption{...}` `pipeline/parse.py:232`。
- 把 citation / ref 统一成 `<cit.>` `pipeline/parse.py:234`。
- 把图片替换为 `<graphics>` `pipeline/parse.py:235`。
- 尽量保留数学定界符里的原始文本 `pipeline/parse.py:236`。
- 最后删除剩余 LaTeX 命令和花括号 `pipeline/parse.py:239`。

这不是无损解析，但对 RAG v0 很实用：宁可损失一部分公式/格式，也不要让整篇正文无法进入检索链路。

### 6.4 输出仍然保持统一 schema

最终输出仍是 `ParsedDoc`，字段包括 `doc_id`、`paper_title`、`abstract`、`canonical_text`、`sections`、`parser_version` `pipeline/schemas.py:28`。这保证了后续 `chunk.py` 不需要知道 parse backend 是 `pylatexenc`、fallback，还是未来的 LaTeXML。

## 7. 对 RAG 的影响

parse 不是孤立模块。它决定后面所有 chunk 的文本来源。

`chunk_doc()` 直接读取 `doc.canonical_text` `pipeline/chunk.py:105`。它用 `tiktoken.decode_with_offsets` 建立 token 到字符的映射 `pipeline/chunk.py:64`，再生成 `Chunk.text = canonical_text[start_char:end_char]` `pipeline/chunk.py:123`。

也就是说：

```text
parse 丢掉的公式 / 表格 / caption
  -> chunk 里也没有
  -> embedding 无法编码这部分信息
  -> retrieval 不可能召回这部分证据
  -> eval 如果标了这类问题，会误判检索能力
```

这就是为什么我们在 `docs/version_gaps.md` 里记录了 LaTeX fallback 的有损风险，并规划后续评估 LaTeXML。

## 8. 一般人如何排查这类问题

### 8.1 先确认错误层级

看 traceback 最深处：

| traceback 位置 | 判断 |
| --- | --- |
| `requests` / `arxiv` | 下载或元数据问题 |
| `tarfile` / `gzip` | source 包格式问题 |
| `choose_main_tex` | 没找到主 tex 或选错 tex |
| `pylatexenc.latex2text` | LaTeX 转文本问题 |
| `chunk.py` / `tiktoken` | parse 已过，分块阶段问题 |

本轮 `IndexError` 和 `RecursionError` 都在 `pylatexenc.latex2text` 层，因此重点应放在 LaTeX 片段和转换器上。

### 8.2 单篇复现，不要全量盲跑

用失败 ID 单独调用：

```python
from pipeline.schemas import PaperMetadata
from pipeline.parse import parse_source

metadata = PaperMetadata.model_validate(row)
parse_source(metadata)
```

这样可以拿到完整 traceback，并减少 batch 日志噪音。

### 8.3 检查 source 文件头

```python
from pathlib import Path
print(Path("data/raw/2606.18158.tar.gz").read_bytes()[:16])
```

判断：

```text
b"%PDF"  -> PDF-only，不应该走 LaTeX parser
b"\x1f\x8b" -> gzip
tar header -> tar
```

### 8.4 解压后检查主 tex 是否只是壳

看主 tex 是否大量出现：

```tex
\input{sections/intro}
\include{sections/method}
```

如果有，必须展开。否则 parser 只读外壳，正文会严重缺失。

### 8.5 二分定位坏片段

如果某个 `section_body` 导致 `pylatexenc` 报错：

1. 将 section_body 分成前后两半。
2. 分别调用 `LatexNodes2Text().latex_to_text(...)`。
3. 哪半失败，就继续二分。
4. 最后定位到某个 `figure`、`table`、`algorithm`、公式或宏。

定位后再决定是保留、替换、清理还是为某个宏写专门规则。

### 8.6 成功后还要做质量检查

至少检查：

```text
canonical_text 是否为空
开头是否像正文，而不是 PDF 流 / 宏定义 / 模板噪音
正文长度是否异常短
sections 数量是否异常
section.text == canonical_text[start_char:end_char]
chunk.text == canonical_text[start_char:end_char]
```

本轮验证结果：

```text
metadata: 36 篇
parsed docs: 35 篇
parse error: 1 篇 PDF-only
chunks: 1299 个
chunk 字符范围校验: ok
```

### 8.7 自动生成 parse quality report

项目现在增加了 `pipeline/parse_quality.py`，用于把“parse 成功了吗”推进到“parse 得有多完整”。它的输入仍然是 v0 配置、metadata、raw source 和 parsed docs；也支持通过 `--parsed`、`--errors`、`--output`、`--summary` 指定 MyParse / LaTeXML 对比目录：

```bash
python -m pipeline.parse_quality \
  --config configs/v0.yaml \
  --parsed data/parsed/Myparse/docs.v0.jsonl \
  --errors results/tmp/Myparse_results/parse_errors.v0.jsonl \
  --output results/tmp/Myparse_results/parse_quality.v0.jsonl \
  --summary results/tmp/Myparse_results/parse_quality_summary.v0.json
```

输出文件：

```text
results/tmp/Myparse_results/parse_quality.v0.jsonl
results/tmp/Myparse_results/parse_quality_summary.v0.json
```

它会重新从 `data/raw/{arxiv_id}.tar.gz` 解包、展开 `\input{}` / `\include{}`、截取 document body，然后和 `data/parsed/Myparse/docs.v0.jsonl` 或 `data/parsed/LaTeXML_parse/docs.v0.jsonl` 中同一 `doc_id` 的 `canonical_text` 做多维度比较。

核心指标包括：

| 指标 | 含义 |
| --- | --- |
| `text_token_recall` | 展开后 LaTeX 正文中的可读 token，有多少还能在 `canonical_text` 中找到 |
| `char_ratio` | `canonical_text` 长度与清洗后 source 正文长度的比例 |
| `section_title_match_rate` | source 中章节标题在 parsed sections 中的匹配率 |
| `caption_recall` | source caption 文本在 parsed text 中的召回率 |
| `formula_feature_recall` | source 公式特征 token 在 parsed text 中的召回率 |
| `table_text_recall` | source table / tabular 文本 token 在 parsed text 中的召回率 |
| `figure_path_recall` | source `\includegraphics{}` 路径在 parsed text 中的召回率 |
| `citation_key_recall` | source `\cite{}` key 在 parsed text 中的召回率 |
| `structured_coverage` | parsed 是否额外输出 formulas / tables / figures / citations 等结构化对象 |
| `quality_flags` | 风险标签，如 `formula_loss_risk`、`parse_missing`、`pollution_risk` |
| `quality_score` | 纯文本 parse 质量分，便于与旧结果比较 |
| `benchmark_score` | 完整 LaTeX benchmark 分，纳入 table / figure / citation / structured artifacts |

本轮运行结果摘要：

```text
num_docs: 36
num_parsed: 35
num_failed: 1
avg_quality_score: 0.8558
avg_benchmark_score: 0.5522
avg_text_token_recall: 0.9536
avg_section_title_match_rate: 0.9992
avg_caption_recall: 1.0
avg_formula_feature_recall: 0.5398
avg_table_text_recall: 0.9664
avg_figure_path_recall: 0.0
avg_citation_key_recall: 0.1397
avg_structured_coverage: 0.0
formula_loss_risk: 10 篇
```

这个结果说明：当前 parser 对普通正文、章节标题、caption、表格文本覆盖较好；公式特征仍有损失；figure path、citation key 和结构化 artifacts 明显不足。这和前面的人工分析一致，也为后续引入 LaTeXML 提供了量化对照基线。

注意：这个 benchmark 是合理的工程评估器，不是绝对正确的 LaTeX 语义证明。LaTeX 不像 Markdown 公式那样只有少数固定标记，真实论文会出现宏、自定义环境、条件编译、多文件输入和 package 扩展。因此正则和 token recall 适合做 MyParse vs LaTeXML 的相对比较，但最终还需要人工抽样校准。

## 9. 当前方案的优缺点

| 方面 | 当前做法 | 好处 | 代价 |
| --- | --- | --- | --- |
| source 格式 | 检测 `%PDF` 并拒绝 | 避免 PDF 乱码污染 corpus | PDF-only 论文暂时不能进入 v0 |
| 多文件 LaTeX | 递归展开 `\input` / `\include` | 大幅提升正文完整度 | 只处理本地简单路径，不处理复杂条件编译 |
| `IndexError` | 清理宏和高风险环境后重试 | 提升解析覆盖率 | 自定义宏真实语义可能丢失 |
| `RecursionError` | 分段解析，坏段落 rough fallback | 避免整篇失败 | 深层公式结构可能被简化 |
| 输出 schema | 统一回 `ParsedDoc` | 下游 chunk/embed 不受 parser backend 影响 | parse 质量差异需要额外记录 |

## 10. 后续更强方案：LaTeXML

当前方案适合 v0 跑通闭环，但它不是无损 LaTeX parser。后续更强方案是增加 LaTeXML backend。

推荐路径：

```text
parse_with_latexml(source)
  -> 输出 XML / HTML / MathML
  -> 抽取 section / paragraph / caption / formula / table / algorithm placeholder
  -> normalize 回 ParsedDoc
  -> 失败时 fallback 到当前 safe pylatexenc parser
```

为什么是 LaTeXML：

- 更接近真实 LaTeX 处理流程。
- 对 arXiv LaTeX、数学公式、章节结构更友好。
- 可输出 MathML，后续能更好保留公式语义。
- 适合做 parse quality report，与当前 parser 对比覆盖率和语义保真。

但也要注意：

- LaTeXML 是 Perl 生态，安装和部署比 Python 包复杂。
- 仍然不是 100% 无损，复杂宏和特殊 package 也可能失败。
- 如果替换 parser，`canonical_text` 和 `start_char/end_char` 会变化，评测集 ground truth 需要重新对齐。

## 11. 面试讲法

可以这样讲：

> 我们最初用 `pylatexenc` 做 arXiv LaTeX 到 canonical text 的 MVP 解析，遇到了 `IndexError` 和 `RecursionError`。排查后发现错误不在 metadata 或 chunk，而在 LaTeX-to-text 阶段：复杂宏、图环境、公式嵌套、多文件 `\input` 和 PDF-only source 超出了轻量 parser 的能力。  
>  
> 我做了三层修复：第一，识别 PDF-only source，避免假成功；第二，展开本地 `\input` / `\include`，提升多文件论文正文完整度；第三，封装 `safe_latex_to_text`，正常转换失败后清理高风险环境、清理宏定义、按段落降级抽取，保证坏片段不拖垮整篇论文。  
>  
> 这不是无损解析，复杂公式和图表语义仍可能丢失，所以我把 LaTeXML 作为后续 parser backend 规划，用 XML/HTML/MathML 提升语义保真，并通过 parse quality report 验证收益。这个过程体现的是 RAG 项目里一个重要经验：数据解析质量决定后续 retrieval 上限，不能只看 pipeline 是否跑通。

## 12. 关键文件 / 行号索引

| 关注点 | 位置 |
| --- | --- |
| `PaperMetadata` 输入 schema | `pipeline/schemas.py:6` |
| `ParsedDoc` 输出 schema | `pipeline/schemas.py:28` |
| `Section` schema 与字符范围 | `pipeline/schemas.py:20` |
| 失败日志写入 | `pipeline/parse.py:365` |
| PDF-only source 检测 | `pipeline/parse.py:87` |
| 安全 tar 解压 | `pipeline/parse.py:77` |
| 主 tex 选择 | `pipeline/parse.py:114` |
| `\input` / `\include` 路径解析与 root_dir 回退 | `pipeline/parse.py:137` |
| `\input` / `\include` 递归展开 | `pipeline/parse.py:152` |
| 正文截取 | `pipeline/parse.py:181` |
| 章节正则 | `pipeline/parse.py:21` |
| 高风险环境列表 | `pipeline/parse.py:25` |
| 高风险环境清理 | `pipeline/parse.py:208` |
| 宏定义清理 | `pipeline/parse.py:219` |
| rough fallback | `pipeline/parse.py:228` |
| `safe_latex_to_text` 主降级逻辑 | `pipeline/parse.py:245` |
| 无章节时整篇转换 | `pipeline/parse.py:293` |
| 有章节时逐段转换 | `pipeline/parse.py:309` |
| parse_source 总入口 | `pipeline/parse.py:342` |
| parse quality report 脚本 | `pipeline/parse_quality.py` |
| chunk 依赖 `canonical_text` | `pipeline/chunk.py:105` |
| token 到字符范围映射 | `pipeline/chunk.py:64` |
| chunk 文本锚定 | `pipeline/chunk.py:123` |
