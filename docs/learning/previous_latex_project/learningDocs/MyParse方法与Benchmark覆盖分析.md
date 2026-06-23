# MyParse 方法与 Benchmark 覆盖分析

> 范围：当前自研 LaTeX parser，也就是 `pipeline/parse.py` 从 arXiv source 包到 `ParsedDoc` JSONL 的完整链路。  
> 目标：说明 MyParse 当前能解析什么、不能解析什么、和后续 LaTeXML 对比 benchmark 之间还差哪些指标。  
> 结论基于当前源码，关键位置用 `文件:行号` 标注。

## 0. 名词与角色速查

| 角色 | 位置 | 职责 |
| --- | --- | --- |
| `PaperMetadata` | `pipeline/schemas.py:6` | 记录论文 ID、标题、摘要、source 路径等解析输入 |
| `ParsedDoc` | `pipeline/schemas.py:28` | MyParse 的标准输出，核心字段是 `canonical_text` 和 `sections` |
| `Section` | `pipeline/schemas.py:20` | 记录章节路径、章节文本、在 `canonical_text` 中的字符范围 |
| `parse_source()` | `pipeline/parse.py:354` | 单篇论文解析入口 |
| `parse_latex()` | `pipeline/parse.py:298` | 把展开后的 LaTeX 正文转为 `ParsedDoc` |
| `safe_latex_to_text()` | `pipeline/parse.py:257` | 对 `pylatexenc` 做安全封装和降级容错 |
| `parse_quality.py` | `pipeline/parse_quality.py:1` | 用统一指标评估 parsed 结果相对 source 的完整性 |

## 1. 一句话全景

```text
metadata.source_path
  -> 解包 source
  -> 选择 main tex
  -> 展开 \input / \include
  -> 截取 document body
  -> 按 section/subsection/subsubsection 切正文
  -> pylatexenc 转纯文本，失败时降级清洗
  -> 输出 ParsedDoc(canonical_text, sections)
```

MyParse 目前的定位不是“完整 LaTeX 语义解析器”，而是一个 **面向 RAG MVP 的纯文本 canonical text 抽取器**。它尽量保证论文正文能进入 chunk 和 embedding，但不会完整保留公式、表格、图片、引用关系和宏展开语义。

## 2. 当前 MyParse 链路

### 2.1 解包与 PDF-only 拦截

`parse_source()` 先读取 metadata 中的 `source_path`，然后调用 `extract_source()` 解包 `pipeline/parse.py:354`。`extract_source()` 会先检查文件头是否是 `%PDF`，如果是就直接报错，避免把 PDF 二进制误当 LaTeX 文本解析 `pipeline/parse.py:87`。

```python
header = source_path.read_bytes()[:8]
if header.startswith(b"%PDF"):
    raise ValueError(...)
```

这一步覆盖了 benchmark 里的“噪声/污染过滤”基础要求，但只覆盖 PDF 文件头这种明显污染，不等于能识别所有无关文件。

### 2.2 主 tex 选择

解包后，`find_tex_files()` 扫描所有 `.tex` 文件，`choose_main_tex()` 根据是否包含 `\documentclass`、`\begin{document}` 和文件大小选择主入口 `pipeline/parse.py:114`。

```python
has_documentclass = int("\\documentclass" in text)
has_begin_document = int("\\begin{document}" in text)
score = has_documentclass * 2 + has_begin_document
```

这个策略轻量有效，但不是完整 project graph。对于多入口论文、补充材料、response letter、未引用旧稿，它只能选一个最像主文件的入口。

### 2.3 多文件展开

`expand_tex_inputs()` 解析 `\input{...}` 和 `\include{...}`，并递归读入子文件 `pipeline/parse.py:158`。`resolve_input_path()` 会先尝试当前文件目录，再尝试主 tex 根目录 `pipeline/parse.py:137`。

```python
search_dirs = [base_dir]
if root_dir is not None and root_dir != base_dir:
    search_dirs.append(root_dir)
```

这覆盖了 benchmark 里的“多文件展开”维度。它已经能处理 `2606.18062` 这类 `sections/appendix.tex` 再引用 `prompts/stage1_prompt.tex` 的情况。

当前限制：

- 只识别 `\input` / `\include`。
- 不解析 `\subfile`、`\includeonly`、条件编译、宏生成路径。
- 不输出 source inventory，所以不知道哪些文件存在但未被主 tex 引用。

### 2.4 正文截取与章节识别

`document_body()` 只保留 `\begin{document}` 和 `\end{document}` 之间的内容 `pipeline/parse.py:193`。之后 `SECTION_PATTERN` 只识别：

```text
\section
\subsection
\subsubsection
```

对应源码在 `pipeline/parse.py:18`。解析后，`parse_latex()` 维护层级路径并输出 `Section(section_path, start_char, end_char, text)` `pipeline/parse.py:298`。

这覆盖了 benchmark 里的“正文结构”和“章节结构”基础要求。

当前限制：

- 不识别 `\paragraph` / `\subparagraph` 为章节层级，只作为普通文本包装命令处理。
- 不单独识别 abstract 环境。
- 不区分 appendix、acknowledgement、bibliography 等特殊区域。
- section range 是基于解析后的 `canonical_text`，不是原始 LaTeX 字符位置。

### 2.5 LaTeX 到纯文本

MyParse 使用 `pylatexenc.LatexNodes2Text` 做主转换 `pipeline/parse.py:257`。如果遇到 `IndexError` 或 `RecursionError`，就进入降级逻辑：

```text
原始 latex_to_text
  -> 失败
  -> 去掉高风险环境和宏定义后再试
  -> 仍失败
  -> 按段落逐段转换
  -> 单段仍失败
  -> rough_latex_to_text 粗提取
```

高风险环境包括 `tikzpicture`、`axis`、`lstlisting`、`minted`、`verbatim` 等 `pipeline/parse.py:22`。粗提取会把 `\includegraphics` 替换成 `<graphics>`，把 `cite/ref/label` 替换成 `<cit.>`，并尽量保留文本包装命令里的内容 `pipeline/parse.py:240`。

这覆盖了 benchmark 里的“普通正文召回”和“异常容错”，但语义保真有限。

## 3. 当前输出是什么

MyParse 输出的是 `ParsedDoc`，schema 在 `pipeline/schemas.py:28`：

```python
class ParsedDoc(BaseModel):
    doc_id: str
    paper_title: str
    abstract: str
    canonical_text: str
    sections: list[Section]
    parser_version: str = "v0"
```

也就是说，当前主要产物是：

- `canonical_text`：纯文本正文，用于后续 chunk。
- `sections`：章节级文本和字符范围。
- `paper_title` / `abstract`：来自 metadata，不是从 LaTeX 重新抽取。
- `parser_version`：当前固定为 `v0`。

它不是 Markdown，也不是 XML/HTML/MathML。表格、公式、figure、algorithm、引用关系不会作为独立结构化对象输出。

当前已按用户目录沉淀的 MyParse 产物：

```text
data/parsed/Myparse/docs.v0.jsonl
results/tmp/Myparse_results/parse_errors.v0.jsonl
results/tmp/Myparse_results/parse_quality.v0.jsonl
results/tmp/Myparse_results/parse_quality_summary.v0.json
```

LaTeXML 后续建议对应输出到：

```text
data/parsed/LaTeXML_parse/docs.v0.jsonl
results/tmp/LaTeXML_results/parse_quality.v0.jsonl
results/tmp/LaTeXML_results/parse_quality_summary.v0.json
```

## 4. Benchmark 维度覆盖情况

| Benchmark 维度 | MyParse 当前解析覆盖 | 当前 results 是否评估 | 说明 |
| --- | --- | --- | --- |
| 解析成功率 | 覆盖 | 覆盖 | `parsed`、`parse_missing`、`num_failed` |
| 正文文本召回 | 覆盖 | 覆盖 | `text_token_recall`、`char_ratio` |
| 章节结构 | 部分覆盖 | 覆盖 | 只评估 section 标题匹配，不评估层级完整性和范围准确性 |
| 多文件展开 | 部分覆盖 | 覆盖 | 记录 `input_refs`、`resolved_inputs`、`missing_inputs`、`unused_tex_files` |
| 公式 | 弱覆盖 | 部分覆盖 | 评估 `formula_feature_recall`，但没有保留原始 TeX / MathML / 公式位置 |
| 表格 | 弱覆盖 | 部分覆盖 | 评估 table/tabular 环境数量和 `table_text_recall`，但不评估完整行列结构 |
| 图注 caption | 部分覆盖 | 覆盖 | `caption_recall` 评估 caption token 是否进入 parsed text |
| 图片信息 | 弱覆盖 | 覆盖 | 评估 figure 环境、`includegraphics` 数量和路径召回 |
| 引用与交叉引用 | 弱覆盖 | 覆盖 | 评估 label/ref/cite key 是否在 parsed text 中保留，但不建立关系图 |
| 宏定义 / 宏展开 | 弱覆盖 | 部分覆盖 | 统计宏定义数量，但不评估宏展开后的语义正确性 |
| algorithm / theorem / proof | 弱覆盖 | 覆盖 | 统计 algorithm/theorem/code 环境数量，但不评估内部结构 |
| code listing / verbatim | 故意弱化 | 覆盖 | 统计 code 环境数量；MyParse 仍会为了稳定性剥离高风险环境 |
| bibliography / BibTeX | 不覆盖 | 部分覆盖 | 统计 `.bib` 文件和 bibliography 命令，并评估路径召回 |
| source inventory | 不覆盖 | 覆盖 | 记录 source 包文件、引用文件、missing input、未引用 tex 文件 |
| 污染风险 | 部分覆盖 | 覆盖 | 检测 PDF/stream/xref 等明显污染 |

## 5. 第 3 点结论：MyParse 是否覆盖了 benchmark

结论：**没有完全覆盖。**

MyParse 适合作为 baseline，但它只覆盖了 benchmark 的第一层：

- 成功率
- 正文文本召回
- 基础章节结构
- caption token 召回
- 公式 token 弱召回
- 明显污染检测
- `input/include` 多文件展开

它没有覆盖或只弱覆盖这些关键能力：

- 结构化表格
- 公式原文 / MathML / 公式位置
- figure path / label / caption 绑定
- cite/ref/label 关系图
- algorithm/theorem/proof 环境
- BibTeX
- source inventory
- 宏展开质量

所以在和 LaTeXML 对比前，建议不要把 MyParse 伪装成“完整解析器”。它应该作为：

```text
baseline_pylatexenc_text_parser
```

而 LaTeXML 作为：

```text
structured_latex_parser_candidate
```

## 6. 是否需要再改 MyParse

已经对评估框架做了小改，但不建议把 MyParse 大改成完整 LaTeX parser。

已补到 `parse_quality.py` 的内容：

1. 评估路径参数化：同一个 `parse_quality.py` 可以评估 MyParse 和 LaTeXML。
2. source inventory：记录 source 包文件、被引用文件、missing input、未引用 tex 文件。
3. environment count：统计 source 中 table、figure、algorithm、theorem、code、equation 等环境数量。
4. 结构化 artifact 检测：如果未来 LaTeXML 输出 `formulas/tables/figures/citations`，脚本会统计结构化召回。
5. 双分数：`quality_score` 保持文本质量旧口径，`benchmark_score` 纳入完整 benchmark 维度。

不建议继续在 MyParse 里手写完整表格、公式、宏展开解析。原因是这会逐渐重造 LaTeX parser，而且很难超过 LaTeXML 在 XML/HTML/MathML 上的成熟度。

## 7. 第 4 点结论：当前 results 是否覆盖完整 benchmark

结论：**评估框架已经覆盖完整 benchmark 的主要维度，但 MyParse 的解析输出没有覆盖完整 benchmark。**

当前 `parse_quality.py` 已覆盖：

- `num_docs`
- `num_parsed`
- `num_failed`
- `text_token_recall`
- `char_ratio`
- `section_title_match_rate`
- `caption_recall`
- `source_math_envs`
- `source_math_spans`
- `formula_feature_recall`
- `quality_flags`
- `quality_score`
- `table_text_recall`
- `figure_path_recall`
- `label_key_recall`
- `ref_key_recall`
- `citation_key_recall`
- `bibliography_path_recall`
- `structured_coverage`
- `source_inventory`
- `source_totals`
- `benchmark_score`

还没有完全解决的是“解析结果本身”的能力：MyParse 仍然只输出 `canonical_text + sections`，所以 `structured_coverage` 为 0；这不是评估脚本没看见，而是当前 parser 没有输出结构化公式、表格、图片和引用对象。

当前 MyParse 完整 benchmark 摘要：

```text
num_docs: 36
num_parsed: 35
num_failed: 1
avg_quality_score: 0.8558
avg_benchmark_score: 0.5522
avg_text_token_recall: 0.9536
avg_caption_recall: 1.0
avg_formula_feature_recall: 0.5398
avg_table_text_recall: 0.9664
avg_figure_path_recall: 0.0
avg_citation_key_recall: 0.1397
avg_structured_coverage: 0.0
missing_inputs: 16
unused_tex_files: 65
```

这里 `quality_score` 和 `benchmark_score` 要分开看：前者回答“纯文本 parse 质量怎么样”，后者回答“作为完整 LaTeX parse benchmark 还差多少”。

## 8. Benchmark 可信度边界：为什么 LaTeX 不能只靠暴力正则

当前 `parse_quality.py` 的评估方法是合理的工程 benchmark，但不能理解为“绝对正确的 LaTeX 语义证明”。原因是 LaTeX 与 Markdown 的语法性质不同。

Markdown 中的公式通常比较集中：

```md
Inline: $E = mc^2$

Block:
$$
E = mc^2
$$
```

这类场景用正则匹配 `$...$` / `$$...$$` 通常足够稳定。虽然 Markdown 也有代码块、转义等边界问题，但公式标记形式相对少。

LaTeX 的公式形态更多：

```tex
$E = mc^2$
\( E = mc^2 \)
\[
E = mc^2
\]
\begin{equation}
E = mc^2
\end{equation}
\begin{align}
a &= b + c \\
d &= e + f
\end{align}
```

还可能经过宏定义和自定义环境：

```tex
\newcommand{\Loss}{\mathcal{L}}

\[
\Loss = -\sum_i y_i \log p_i
\]

\begin{myEquation}
...
\end{myEquation}
```

如果作者自定义了 `myEquation`，单靠正则并不知道它是不是公式环境。LaTeX 还有宏展开、条件编译、多文件 `\input`、package 自定义命令、嵌套大括号等问题，所以无法像简单 Markdown 那样“暴力正则即可绝对匹配”。

因此当前 benchmark 的定位是：

```text
合理的启发式工程评估器
不是 LaTeX 编译器
不是数学语义 oracle
```

它可以较可靠地发现：

- parsed 文本是否大面积少了正文。
- section 是否保留。
- caption 是否进入文本。
- 常见公式环境 / inline math 是否有特征残留。
- table 文本是否残留。
- figure path 是否残留。
- cite/ref/label key 是否残留。
- source 包里 input 是否缺失。
- parsed 是否输出结构化 formulas / tables / figures / citations。

它不能保证：

- 所有 LaTeX 公式都被识别。
- 自定义公式环境都被识别。
- 宏展开后的数学语义被正确理解。
- 公式被自然语言等价改写后仍被判定为“完整保留”。
- 表格行列结构完全正确。
- 图片内容语义被理解。

一个典型边界：

```tex
\newcommand{\Loss}{\mathcal{L}}
\[
\Loss = -\sum_i y_i \log p_i
\]
```

如果 parsed text 变成：

```text
The training objective is cross entropy.
```

人类可能认为语义部分保留了，但 benchmark 会认为 `sum/log/y_i/p_i` 等公式特征丢失。反过来，如果 parsed text 只是：

```text
sum log y p
```

benchmark 会认为公式特征有召回，但数学结构其实已经严重丢失。

所以最终使用方式应该是：

```text
用 benchmark 做 MyParse vs LaTeXML 的相对比较
用人工抽样校准阈值和典型 case
不要把 benchmark 当作绝对完整性证明
```

## 9. 建议的下一步

### 9.1 先冻结统一目录

```text
data/parsed/Myparse/docs.v0.jsonl
data/parsed/LaTeXML_parse/docs.v0.jsonl
results/tmp/Myparse_results/parse_quality.v0.jsonl
results/tmp/Myparse_results/parse_quality_summary.v0.json
results/tmp/LaTeXML_results/parse_quality.v0.jsonl
results/tmp/LaTeXML_results/parse_quality_summary.v0.json
```

### 9.2 先接入 LaTeXML，不急着做 embedding

评估框架已具备 MyParse / LaTeXML 共用的基础。接下来应优先接入 LaTeXML，再进入 chunk / embedding / reranker：

| 阶段 | 目标 |
| --- | --- |
| v1 | 当前 MyParse 文本召回 + section + caption + formula feature |
| v1.1 | 完整 benchmark 框架：source inventory、table/figure/algorithm 环境计数、结构化输出检测 |
| v2 | 接入 LaTeXML，输出统一 `ParsedDoc` + 额外 `parse_artifacts` |
| v2.1 | 用同一套 benchmark 比较 MyParse vs LaTeXML |

### 9.3 LaTeXML 的目标输出不应只有纯文本

LaTeXML 最值得利用的是 XML/HTML/MathML 结构。建议后续 LaTeXML 输出至少拆成：

```text
canonical_text        给 embedding/chunk 用
semantic_markdown     给人工检查和结构感知 chunk 用
formulas[]            TeX/MathML/所在 section
tables[]              caption/header/cells/所在 section
figures[]             path/caption/label/所在 section
citations[]           cite key/context
source_inventory      source 文件清单和引用关系
```

然后再把 `canonical_text` 和 `sections` 映射回现有 `ParsedDoc`，保证后续 chunk 代码可以复用。

## 10. 全景流程图

```mermaid
flowchart TD
    A["metadata.v0.jsonl"] --> B["parse_source"]
    B --> C["extract_source"]
    C --> D["choose_main_tex"]
    D --> E["expand_tex_inputs"]
    E --> F["document_body"]
    F --> G["SECTION_PATTERN"]
    G --> H["safe_latex_to_text"]
    H --> I["ParsedDoc canonical_text + sections"]
    I --> J["parse_quality"]
    J --> K["MyParse results"]
    J --> L["LaTeXML results"]
```

## 11. 关键文件 / 行号索引

| 关注点 | 位置 |
| --- | --- |
| 输入 metadata schema | `pipeline/schemas.py:6` |
| 输出 ParsedDoc schema | `pipeline/schemas.py:28` |
| Section schema | `pipeline/schemas.py:20` |
| PDF-only source 拦截 | `pipeline/parse.py:87` |
| 主 tex 选择 | `pipeline/parse.py:114` |
| `input/include` 路径解析 | `pipeline/parse.py:137` |
| `input/include` 递归展开 | `pipeline/parse.py:158` |
| 正文截取 | `pipeline/parse.py:193` |
| 高风险环境列表 | `pipeline/parse.py:22` |
| rough fallback | `pipeline/parse.py:240` |
| safe fallback | `pipeline/parse.py:257` |
| ParsedDoc 构造 | `pipeline/parse.py:298` |
| 单篇解析入口 | `pipeline/parse.py:354` |
| 批量解析入口 | `pipeline/parse.py:372` |
| caption 评估 | `pipeline/parse_quality.py:107` |
| 公式特征评估 | `pipeline/parse_quality.py:128` |
| source body 构造 | `pipeline/parse_quality.py:150` |
| quality flags | `pipeline/parse_quality.py:188` |
| 单篇评估 | `pipeline/parse_quality.py:259` |
| 汇总评估 | `pipeline/parse_quality.py:325` |
