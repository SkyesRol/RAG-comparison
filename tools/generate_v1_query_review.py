from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
QUERIES_PATH = ROOT / "eval" / "queries.v1.smoke.jsonl"
RETRIEVAL_PATH = ROOT / "results" / "retrieval.v1.dense.jsonl"
CHUNKS_PATH = ROOT / "data" / "chunks" / "chunks.fixed_512_overlap_80.v1.jsonl"
METRICS_PATH = ROOT / "results" / "metrics.v1.dense.json"
OUTPUT_PATH = ROOT / "results" / "v1_query_review.html"


def main() -> None:
    queries = _load_jsonl(QUERIES_PATH)
    retrieval_rows = _load_jsonl(RETRIEVAL_PATH)
    chunks = {row["chunk_id"]: row for row in _load_jsonl(CHUNKS_PATH)}
    metrics = json.loads(METRICS_PATH.read_text(encoding="utf-8"))
    retrieval_by_query = {row["query_id"]: row for row in retrieval_rows}

    html_text = _render_html(queries, retrieval_by_query, chunks, metrics)
    OUTPUT_PATH.write_text(html_text, encoding="utf-8")
    print(str(OUTPUT_PATH))


def _render_html(
    queries: list[dict[str, Any]],
    retrieval_by_query: dict[str, dict[str, Any]],
    chunks: dict[str, dict[str, Any]],
    metrics: dict[str, Any],
) -> str:
    cards = "\n".join(
        _render_query_card(query, retrieval_by_query.get(query["query_id"], {}), chunks)
        for query in queries
    )
    metrics_html = "".join(
        f'<div class="stat"><div class="label">{html.escape(label)}</div><div class="value">{value}</div></div>'
        for label, value in [
            ("Recall@5", f'{metrics["metrics"]["recall@5"]:.2f}'),
            ("Recall@10", f'{metrics["metrics"]["recall@10"]:.2f}'),
            ("MRR@10", f'{metrics["metrics"]["mrr@10"]:.2f}'),
            ("NDCG@10", f'{metrics["metrics"]["ndcg@10"]:.2f}'),
            ("Precision@5", f'{metrics["metrics"]["precision@5"]:.2f}'),
            ("Precision@10", f'{metrics["metrics"]["precision@10"]:.2f}'),
        ]
    )
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>v1 Query Review</title>
  <style>
    :root {{
      color-scheme: light;
      --bg: #f6f7fb;
      --panel: #ffffff;
      --text: #1f2430;
      --muted: #5f677a;
      --line: #d9deea;
      --accent: #2457ff;
      --good: #13795b;
      --warn: #a15c00;
    }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; background: var(--bg); color: var(--text); line-height: 1.45; }}
    .wrap {{ max-width: 1500px; margin: 0 auto; padding: 24px; }}
    h1 {{ font-size: 22px; margin: 0 0 8px; }}
    .subtle {{ color: var(--muted); font-size: 13px; margin-bottom: 14px; }}
    .hero {{ display: grid; gap: 12px; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); margin-bottom: 18px; }}
    .stat {{ background: var(--panel); border: 1px solid var(--line); border-radius: 10px; padding: 14px 16px; }}
    .label {{ color: var(--muted); font-size: 12px; text-transform: uppercase; letter-spacing: .04em; }}
    .value {{ font-size: 22px; font-weight: 700; margin-top: 6px; }}
    .query {{ background: var(--panel); border: 1px solid var(--line); border-radius: 10px; padding: 16px; margin: 14px 0; }}
    .query-head {{ display: flex; justify-content: space-between; gap: 12px; align-items: baseline; flex-wrap: wrap; }}
    .query-text {{ font-size: 16px; font-weight: 700; margin: 8px 0 8px; }}
    .qmeta {{ color: var(--muted); font-size: 13px; }}
    .pill {{ display: inline-flex; align-items: center; border: 1px solid var(--line); border-radius: 999px; padding: 4px 10px; font-size: 12px; background: #f8faff; color: #31406a; }}
    .legend {{ display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 12px; color: var(--muted); font-size: 13px; }}
    .legend span {{ display: inline-flex; align-items: center; gap: 6px; }}
    .dot {{ width: 10px; height: 10px; border-radius: 50%; display: inline-block; }}
    .dot.good {{ background: var(--good); }}
    .dot.partial {{ background: var(--warn); }}
    .dot.none {{ background: #9ba7c4; }}
    .result {{ border: 1px solid var(--line); border-radius: 10px; margin-top: 10px; overflow: hidden; }}
    .result-head {{ padding: 10px 12px; background: #fbfcff; display: grid; gap: 4px; }}
    .result-title {{ display: flex; justify-content: space-between; gap: 10px; flex-wrap: wrap; }}
    .chunk-id {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 12px; }}
    .score {{ font-variant-numeric: tabular-nums; color: var(--muted); font-size: 12px; }}
    .meta-line {{ color: var(--muted); font-size: 12px; }}
    .content {{ padding: 12px; border-top: 1px solid var(--line); background: #fff; }}
    .gold-tag {{ color: var(--good); font-weight: 700; }}
    .partial-tag {{ color: var(--warn); font-weight: 700; }}
    .none-tag {{ color: #7f8798; }}
    .chunk-text {{ margin: 0; white-space: pre-wrap; font-size: 13px; line-height: 1.55; background: #fafbfe; border: 1px solid #eef1f6; border-radius: 8px; padding: 10px; max-height: 260px; overflow: auto; }}
    .gold-list {{ margin: 8px 0 0; padding-left: 18px; color: var(--text); }}
    .gold-list li {{ margin: 4px 0; }}
    details {{ margin-top: 10px; }}
    summary {{ cursor: pointer; color: var(--accent); font-weight: 600; }}
  </style>
</head>
<body>
  <div class="wrap">
    <h1>v1 Query Review</h1>
    <div class="subtle">真实 embedding: <code>BAAI/bge-m3</code> · 分块: <code>fixed_512_overlap_80</code> · 点击每个 chunk 可直接看全文</div>

    <div class="hero">{metrics_html}</div>
    <div class="legend">
      <span><i class="dot good"></i> relevance = 2</span>
      <span><i class="dot partial"></i> relevance = 1</span>
      <span><i class="dot none"></i> 未标注 / 未命中</span>
    </div>

    {cards}
  </div>
</body>
</html>"""


def _render_query_card(query: dict[str, Any], retrieval: dict[str, Any], chunks: dict[str, dict[str, Any]]) -> str:
    relevant = {item["chunk_id"]: item for item in query.get("relevant_chunks", [])}
    result_cards = []
    for result in retrieval.get("results", []):
        chunk = chunks.get(result["chunk_id"], {})
        relevance = relevant.get(result["chunk_id"], {}).get("relevance", 0)
        tag_class, tag_text = _relevance_tag(relevance)
        section = " > ".join(result.get("section_path", [])) or "Tika 全文 / 无 section"
        result_cards.append(
            f"""
            <div class="result">
              <div class="result-head">
                <div class="result-title">
                  <div><strong>Rank {result["rank"]}</strong> · <span class="chunk-id">{html.escape(result["chunk_id"])}</span></div>
                  <div class="score">score {result["score"]:.4f} · <span class="{tag_class}">{tag_text}</span></div>
                </div>
                <div class="meta-line">doc_id: {html.escape(result["doc_id"])} · section: {html.escape(section)}</div>
              </div>
              <div class="content">
                <details open>
                  <summary>查看命中的具体内容</summary>
                  <p class="chunk-text">{html.escape(chunk.get("text", result.get("text_preview", "")))}</p>
                </details>
              </div>
            </div>
            """
        )

    gold_list = []
    for item in query.get("relevant_chunks", []):
        gold_list.append(
            f'<li><span class="chunk-id">{html.escape(item["chunk_id"])}</span> · relevance {item["relevance"]} · {html.escape(item.get("notes") or "")}</li>'
        )

    return f"""
    <div class="query">
      <div class="query-head">
        <h2>{html.escape(query["query_id"])}</h2>
        <div class="qmeta"><span class="pill">{html.escape(query["query_type"])}</span> · {html.escape(", ".join(query.get("source_doc_ids", [])) or "-")}</div>
      </div>
      <div class="query-text">{html.escape(query["query"])}</div>
      <div class="qmeta">Gold chunks</div>
      <ul class="gold-list">{''.join(gold_list)}</ul>
      {''.join(result_cards)}
    </div>
    """


def _relevance_tag(relevance: int) -> tuple[str, str]:
    if relevance >= 2:
        return "gold-tag", "命中 gold"
    if relevance >= 1:
        return "partial-tag", "部分相关"
    return "none-tag", "未标注"


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


if __name__ == "__main__":
    main()
