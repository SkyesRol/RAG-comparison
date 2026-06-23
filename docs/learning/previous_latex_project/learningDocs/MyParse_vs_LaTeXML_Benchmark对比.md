# MyParse vs LaTeXML Benchmark 对比

本文对比 v0 阶段两套 LaTeX parser 的 parse benchmark 结果：

```text
MyParse: pylatexenc + safe fallback
LaTeXML: LaTeXML XML -> 二次抽取 ParsedDoc + structured artifacts
```

两套结果使用同一批 `metadata.v0.jsonl` 中的 36 篇论文、同一套 `pipeline/parse_quality.py`、同一份 source archive，因此 benchmark 口径一致。

## 1. Benchmark 如何计算

### 1.1 两个总分

`parse_quality.py` 同时输出两个分数：

| Score | 目的 | 更关注什么 |
| --- | --- | --- |
| `quality_score` | 纯文本 parse 质量 | 正文 token、章节标题、公式特征、caption |
| `benchmark_score` | 完整 LaTeX parse 综合质量 | 文本 + 章节 + 公式 + caption + 表格 + figure path + citation key + structured artifacts |

本次 parser 选择主要看 `benchmark_score`，因为科研 RAG 不只需要正文，还需要公式、表格、图、引用等科学文档结构。

### 1.2 `quality_score` 权重

```text
quality_score =
  text_token_recall              * 0.45
+ section_title_match_rate       * 0.25
+ formula_feature_recall         * 0.15
+ caption_recall                 * 0.15
- risk penalties
```

| 维度 | 权重 | 含义 |
| --- | ---: | --- |
| `text_token_recall` | 0.45 | source 可读文本 token 有多少被 parsed text 覆盖 |
| `section_title_match_rate` | 0.25 | source 章节标题有多少在 parsed sections 中匹配 |
| `formula_feature_recall` | 0.15 | 公式中的命令和关键 token 保留情况 |
| `caption_recall` | 0.15 | figure/table caption 是否能在 parsed text 中找回 |

### 1.3 `benchmark_score` 权重

```text
benchmark_score =
  text_token_recall              * 0.35
+ section_title_match_rate       * 0.20
+ formula_feature_recall         * 0.15
+ caption_recall                 * 0.10
+ table_text_recall              * 0.08
+ figure_path_recall             * 0.06
+ citation_key_recall            * 0.06
+ structured_coverage            * 0.08
- risk penalties
```

| 维度 | 权重 | 含义 |
| --- | ---: | --- |
| `text_token_recall` | 0.35 | 正文 token 覆盖，是最基础能力 |
| `section_title_match_rate` | 0.20 | 章节结构保留 |
| `formula_feature_recall` | 0.15 | 公式特征保留 |
| `caption_recall` | 0.10 | caption 文本保留 |
| `table_text_recall` | 0.08 | 表格文本保留 |
| `figure_path_recall` | 0.06 | `\includegraphics{...}` 路径保留 |
| `citation_key_recall` | 0.06 | citation key 保留 |
| `structured_coverage` | 0.08 | parsed row 中 `formulas/tables/figures/citations/bibliography` 等结构化 artifacts 覆盖率 |

> 注意：`parse_quality.py` 是启发式工程 benchmark，不是 LaTeX 语义 oracle。它适合做 parser 相对比较，最终仍需要人工抽样校准。

## 2. 总体结果

| 指标 | MyParse | LaTeXML | 差值 LaTeXML - MyParse |
| --- | ---: | ---: | ---: |
| `num_docs` | 36 | 36 | 0 |
| `num_parsed` | 35 | 31 | -4 |
| `num_failed` | 1 | 5 | +4 |
| `avg_quality_score` | 0.8558 | 0.7251 | -0.1307 |
| `avg_benchmark_score` | 0.5522 | 0.6969 | +0.1447 |
| `avg_text_token_recall` | 0.9536 | 0.7471 | -0.2065 |
| `avg_section_title_match_rate` | 0.9992 | 0.7536 | -0.2456 |
| `avg_caption_recall` | 1.0000 | 0.8596 | -0.1404 |
| `avg_formula_feature_recall` | 0.5398 | 0.6732 | +0.1334 |
| `avg_table_text_recall` | 0.9664 | 0.7196 | -0.2468 |
| `avg_figure_path_recall` | 0.0000 | 0.7288 | +0.7288 |
| `avg_citation_key_recall` | 0.1397 | 0.8394 | +0.6997 |
| `avg_bibliography_path_recall` | 0.5333 | 0.4333 | -0.1000 |
| `avg_structured_coverage` | 0.0000 | 0.6157 | +0.6157 |

### 2.1 总体解读

MyParse 的优势是稳定、正文召回高、章节和 caption 非常稳。它解析成功 35/36，`avg_quality_score = 0.8558`，说明作为纯文本 baseline 很可靠。

LaTeXML 的优势是结构化信息。虽然成功率下降到 31/36，且正文 token recall 和章节匹配低于 MyParse，但它显著提升了 `figure_path_recall`、`citation_key_recall`、`structured_coverage`，因此综合科学文档 benchmark 更高：`avg_benchmark_score = 0.6969`，比 MyParse 高 `+0.1447`。

## 3. 关键维度图

```mermaid
xychart-beta
    title "Parser Average Metrics"
    x-axis ["Benchmark", "Text", "Formula", "Table", "FigurePath", "CitationKey", "Structured"]
    y-axis "Score" 0 --> 1
    bar "MyParse" [0.5522, 0.9536, 0.5398, 0.9664, 0.0, 0.1397, 0.0]
    bar "LaTeXML" [0.6969, 0.7471, 0.6732, 0.7196, 0.7288, 0.8394, 0.6157]
```

```mermaid
flowchart LR
    A["Same arXiv source archives"] --> B["MyParse"]
    A --> C["LaTeXML -> XML"]
    B --> D["ParsedDoc: canonical_text + sections"]
    C --> E["Second parse: ParsedDoc + formulas/tables/figures/citations"]
    D --> F["parse_quality.py"]
    E --> F
    F --> G["Comparable benchmark rows"]
```

## 4. 每篇论文 benchmark 对比

下表重点列出每篇论文的 benchmark score 和核心结构完整性维度。`ΔBenchmark` 为 `LaTeXML - MyParse`。

| doc_id | MyParsed | LaTeXMLParsed | My Benchmark | LaTeXML Benchmark | ΔBenchmark | My Formula | LaTeXML Formula | My Table | LaTeXML Table | My FigurePath | LaTeXML FigurePath | My Citation | LaTeXML Citation | My Structured | LaTeXML Structured |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2606.18237 | yes | no | 0.6187 | 0.0000 | -0.6187 | 0.8520 | 0.0000 | 0.9984 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| 2606.18235 | yes | yes | 0.5386 | 0.8514 | +0.3128 | 0.5979 | 0.8454 | 0.8776 | 0.7189 | 0.0000 | 0.9412 | 0.0000 | 1.0000 | 0.0000 | 0.6400 |
| 2606.18223 | yes | yes | 0.5968 | 0.9315 | +0.3347 | 0.5655 | 0.8121 | 0.9839 | 0.9632 | 0.0000 | 1.0000 | 0.0909 | 1.0000 | 0.0000 | 0.7000 |
| 2606.18216 | yes | no | 0.5834 | 0.0000 | -0.5834 | 0.7397 | 0.0000 | 0.9034 | 0.0000 | 0.0000 | 0.0000 | 0.0132 | 0.0000 | 0.0000 | 0.0000 |
| 2606.18206 | yes | yes | 0.4959 | 0.8337 | +0.3378 | 0.3170 | 0.6312 | 0.9669 | 0.9133 | 0.0000 | 0.8261 | 0.0000 | 1.0000 | 0.0000 | 0.8000 |
| 2606.18203 | yes | yes | 0.5397 | 0.7767 | +0.2370 | 0.5646 | 0.7934 | 0.9812 | 0.6838 | 0.0000 | 0.6000 | 0.0000 | 0.9808 | 0.0000 | 0.7529 |
| 2606.18195 | yes | yes | 0.5013 | 0.8251 | +0.3238 | 0.4197 | 0.8522 | 0.9945 | 0.9536 | 0.0000 | 0.6154 | 0.0000 | 1.0000 | 0.0000 | 0.7083 |
| 2606.18193 | yes | yes | 0.7346 | 0.8491 | +0.1145 | 0.8132 | 0.7810 | 0.9921 | 0.9762 | 0.0000 | 0.4545 | 1.0000 | 1.0000 | 0.0000 | 0.8382 |
| 2606.18192 | yes | yes | 0.7017 | 0.9527 | +0.2510 | 0.6000 | 1.0000 | 0.9873 | 0.9831 | 0.0000 | 1.0000 | 1.0000 | 1.0000 | 0.0000 | 0.8315 |
| 2606.18191 | yes | yes | 0.6192 | 0.7892 | +0.1700 | 0.8221 | 0.6287 | 0.9581 | 0.7227 | 0.0000 | 0.7959 | 0.0000 | 0.7949 | 0.0000 | 0.7326 |
| 2606.18181 | yes | yes | 0.6142 | 0.9396 | +0.3254 | 0.6667 | 1.0000 | 1.0000 | 0.9574 | 0.0000 | 1.0000 | 0.0678 | 1.0000 | 0.0000 | 0.7000 |
| 2606.18168 | yes | yes | 0.6040 | 0.9583 | +0.3543 | 0.6316 | 1.0000 | 0.9500 | 0.9333 | 0.0000 | 1.0000 | 0.0000 | 1.0000 | 0.0000 | 0.7000 |
| 2606.18158 | no | no | 0.0000 | 0.0000 | 0.0000 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| 2606.18154 | yes | yes | 0.5021 | 0.9423 | +0.4402 | 0.2826 | 0.9130 | 0.9762 | 0.8929 | 0.0000 | 1.0000 | 0.0000 | 1.0000 | 0.0000 | 0.7500 |
| 2606.18147 | yes | yes | 0.5808 | 0.0000 | -0.5808 | 0.4776 | 0.0448 | 0.9853 | 0.1501 | 0.0000 | 0.1667 | 0.0000 | 0.2941 | 0.0000 | 0.0796 |
| 2606.18144 | yes | yes | 0.5998 | 0.8845 | +0.2847 | 0.7030 | 0.7881 | 0.9617 | 0.9681 | 0.0000 | 1.0000 | 0.0000 | 1.0000 | 0.0000 | 0.7034 |
| 2606.18142 | yes | yes | 0.7359 | 0.9315 | +0.1956 | 0.8523 | 0.9318 | 0.9438 | 0.9775 | 0.0000 | 1.0000 | 1.0000 | 1.0000 | 0.0000 | 0.8750 |
| 2606.18132 | yes | no | 0.6361 | 0.0000 | -0.6361 | 0.4545 | 0.0000 | 1.0000 | 0.0000 | 0.0000 | 0.0000 | 1.0000 | 0.0000 | 0.0000 | 0.0000 |
| 2606.18129 | yes | yes | 0.5779 | 0.8237 | +0.2458 | 0.8377 | 0.8370 | 0.9926 | 0.9640 | 0.0000 | 0.8571 | 0.0156 | 1.0000 | 0.0000 | 0.7431 |
| 2606.18124 | yes | yes | 0.5756 | 0.8937 | +0.3181 | 0.5586 | 0.8514 | 0.9673 | 0.9865 | 0.0000 | 0.6667 | 0.0000 | 1.0000 | 0.0000 | 0.9077 |
| 2606.18120 | yes | yes | 0.5094 | 0.9663 | +0.4569 | 0.2500 | 1.0000 | 0.9928 | 0.9827 | 0.0000 | 1.0000 | 0.1379 | 1.0000 | 0.0000 | 0.7000 |
| 2606.18108 | yes | yes | 0.5770 | 0.6804 | +0.1034 | 0.4259 | 0.5222 | 0.9865 | 0.4896 | 0.0000 | 0.5000 | 0.0938 | 1.0000 | 0.0000 | 0.7240 |
| 2606.18103 | yes | yes | 0.4465 | 0.9768 | +0.5303 | 0.0000 | 1.0000 | n/a | n/a | 0.0000 | 1.0000 | 0.0000 | 1.0000 | 0.0000 | 0.8750 |
| 2606.18098 | yes | yes | 0.5927 | 0.9244 | +0.3317 | 0.5603 | 0.8582 | 0.9426 | 0.9399 | 0.0000 | 1.0000 | 0.0946 | 1.0000 | 0.0000 | 0.7000 |
| 2606.18075 | yes | yes | 0.4610 | 0.7396 | +0.2786 | 0.3764 | 0.7386 | 0.9876 | 0.6062 | 0.0000 | 1.0000 | 0.0000 | 0.9107 | 0.0000 | 0.7000 |
| 2606.18068 | yes | yes | 0.6091 | 0.9209 | +0.3118 | 0.6998 | 0.8341 | 0.9389 | 0.8122 | 0.0000 | 1.0000 | 0.0000 | 1.0000 | 0.0000 | 0.7111 |
| 2606.18063 | yes | yes | 0.5084 | 0.9478 | +0.4394 | 0.3175 | 0.9125 | 0.9894 | 0.9155 | 0.0000 | 1.0000 | 0.0000 | 1.0000 | 0.0000 | 0.7000 |
| 2606.18062 | yes | yes | 0.6428 | 0.8910 | +0.2482 | 0.9524 | 1.0000 | 0.9738 | 0.9702 | 0.0000 | 1.0000 | 0.0000 | 1.0000 | 0.0000 | 0.6875 |
| 2606.18060 | yes | yes | 0.5674 | 0.7669 | +0.1995 | 0.5534 | 0.7864 | 0.8394 | 0.7816 | 0.0000 | 0.3810 | 0.0000 | 1.0000 | 0.0000 | 0.7000 |
| 2606.18057 | yes | yes | 0.5622 | 0.8508 | +0.2886 | 0.3636 | 0.6970 | 0.9839 | 0.9687 | n/a | n/a | 0.0000 | 1.0000 | 0.0000 | 0.8157 |
| 2210.03629 | yes | yes | 0.5760 | 0.9019 | +0.3259 | 0.6739 | 0.7391 | 0.9654 | 0.9574 | 0.0000 | 1.0000 | 0.0000 | 1.0000 | 0.0000 | 0.7695 |
| 2512.04868 | yes | yes | 0.7072 | 0.9246 | +0.2174 | n/a | n/a | 0.9713 | 0.9777 | 0.0000 | 1.0000 | n/a | n/a | 0.0000 | 0.5000 |
| 2512.23457 | yes | yes | 0.4868 | 0.0000 | -0.4868 | 0.2664 | 0.0944 | 0.9231 | 0.1550 | 0.0000 | 0.0526 | 0.0000 | 0.5600 | 0.0000 | 0.1057 |
| 2602.03587 | yes | no | 0.2994 | 0.0000 | -0.2994 | 0.9419 | 0.0000 | 0.9913 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| 2604.27043 | yes | yes | 0.4684 | 0.4711 | +0.0027 | 0.0351 | 0.1228 | 0.9761 | 0.2716 | 0.0000 | 0.9231 | 0.0000 | 1.0000 | 0.0000 | 0.7000 |
| 2606.16774 | yes | yes | 0.5069 | 0.9430 | +0.4361 | 0.1800 | 0.8720 | 0.9767 | 0.8951 | 0.0000 | 1.0000 | 0.2347 | 1.0000 | 0.0000 | 0.7000 |

## 5. 每篇胜负

| 分类 | 数量 | 说明 |
| --- | ---: | --- |
| 两者都成功解析 | 31 | 可直接比较 parse 质量 |
| MyParse 成功、LaTeXML 失败 | 4 | LaTeXML 因 `too_many_errors` 未产 XML |
| LaTeXML 成功、MyParse 失败 | 0 | 本批次没有 |
| 两者都失败 | 1 | PDF-only source，不是 LaTeX source |
| LaTeXML benchmark 高于 MyParse | 29 | LaTeXML 在结构化维度显著占优 |
| MyParse benchmark 高于 LaTeXML | 6 | 主要来自 LaTeXML 失败或个别 XML 结构污染 |
| 持平 | 1 | PDF-only 双方都无法解析 |

```mermaid
pie title Benchmark Score Winner by Document
    "LaTeXML higher" : 29
    "MyParse higher" : 6
    "Tie" : 1
```

## 6. 主要结论

### 6.1 MyParse 的优点

- 成功率高：35/36。
- 正文 token recall 高：0.9536。
- 章节标题匹配几乎满分：0.9992。
- caption recall 满分：1.0。
- 对 downstream chunking 来说，它是更稳的文本 baseline。

### 6.2 MyParse 的缺点

- 不输出结构化 artifacts，`structured_coverage = 0.0`。
- 几乎不保留 figure path，`figure_path_recall = 0.0`。
- citation key 保留很弱，`citation_key_recall = 0.1397`。
- 对公式、图、引用密集型科研 QA，会丢失重要定位信号。

### 6.3 LaTeXML 的优点

- 综合 benchmark 更高：0.6969 vs 0.5522。
- 公式特征更好：0.6732 vs 0.5398。
- figure path 显著更好：0.7288 vs 0.0。
- citation key 显著更好：0.8394 vs 0.1397。
- structured artifacts 明显补齐：0.6157 vs 0.0。
- 对后续“科学文档 RAG”更有潜力，尤其是 figure/table/citation/formula 相关查询。

### 6.4 LaTeXML 的缺点

- 成功率低于 MyParse：31/36。
- 对复杂宏包、appendix、表格、代码环境更脆。
- 本次 4 篇因 `too_many_errors` 未产 XML，1 篇 PDF-only 不可解析。
- 当前二次抽取层仍可能引入重复文本、section 过细或 table/tabular 双计数，需要人工抽样校准。

## 7. Parser 选择建议

当前不建议简单地二选一。更合理的 v0 parser 策略是：

```text
LaTeXML 成功产 XML
  -> 使用 LaTeXML ParsedDoc + structured artifacts
LaTeXML 未产 XML 或 benchmark 极低
  -> fallback 到 MyParse
PDF-only source
  -> 记录为 PDF-only，后续单独引入 PDF parser
```

原因：

1. LaTeXML 对科学结构更友好，适合作为主 parser 候选。
2. MyParse 对纯文本更稳，适合作为 fallback。
3. 单独使用 LaTeXML 会损失 4 篇可由 MyParse 成功解析的论文。
4. 单独使用 MyParse 会丢掉 figure path、citation key、structured artifacts 这些后续科学 RAG 的关键证据锚点。

## 8. 下一步

1. 对 LaTeXML 低分但有 XML 的论文做人工抽样，例如 `2606.18147`、`2512.23457`。
2. 校准 XML 二次抽取层，重点检查：
   - canonical text 是否重复过多；
   - section 层级是否过细；
   - table 与 tabular 是否双计数；
   - bibliography 是否需要从 `.bib/.bbl` 额外补抽。
3. 实现 parser selection/fallback 策略：

```mermaid
flowchart TD
    A["arXiv source"] --> B["Run LaTeXML"]
    B --> C{"XML produced?"}
    C -->|yes| D["Second parse XML"]
    D --> E{"benchmark_score acceptable?"}
    E -->|yes| F["Use LaTeXML parsed corpus"]
    E -->|no| G["Fallback to MyParse"]
    C -->|no| H{"PDF-only?"}
    H -->|yes| I["Record PDF-only gap"]
    H -->|no| G
```

