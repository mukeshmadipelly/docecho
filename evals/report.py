"""Render synthetic benchmark reports as a self-contained local page."""
import json
from html import escape
from pathlib import Path

ROOT = Path(__file__).parent


def render(report):
    s = report["summary"]
    stats = "".join(f"<div><strong>{escape(str(value))}</strong>{label}</div>" for label,value in [
        ("All checks",s["all_checks"]),("Sources in top 3",s["retrieved_top3"]),
        ("Correct sources cited",s["citation_coverage"]),("Judge passed",s["judge_pass"]),
        ("Median incl. indexing",str(s["median_seconds_including_index"])+" s")])
    details = []
    for r in report["results"]:
        j = r.get("judge")
        agrees = j and j["correct"] and j["grounded"]
        status = "Pass" if r["passed"] else "Review"
        verdict = ("Pass" if agrees else "Review") if j else "Pending"
        failed = [k.replace("_"," ") for k,v in r["checks"].items() if v is False]
        evidence = "".join(f"<p>[{i}] <b>{escape(src['name'])}</b><br>{escape(src['body'])}</p>"
                           for i,src in enumerate(r["sources"],1))
        details.append(f"""
        <details class="{'ok' if agrees and r['passed'] else 'review'}">
          <summary>{escape(r['question'])}<span>Checks {status} · Judge {verdict}</span></summary>
          <p><b>Expected</b><br>{escape(r['reference'])}</p>
          <p><b>Answer</b><br>{escape(r['answer'])}</p>
          <p><b>Judge</b><br>{escape(j['reason'] if j else 'Pending')}</p>
          <small>{escape(', '.join(failed) if failed else 'All deterministic checks passed')} · {r['seconds']} s</small>
          <p>{escape(' · '.join(r['steps']))}</p>
          <details><summary>Retrieved evidence</summary>{evidence or '<p>No passages retrieved</p>'}</details>
        </details>""")
    return f"""<section><h2>{escape(report['model'])}</h2>
    <p>Judged by {escape(report['judge'])} · {escape(report['embed'])} embeddings</p>
    <div class="stats">{stats}</div>{''.join(details)}</section>"""


def build():
    pages = [render(json.loads(p.read_text(encoding="utf-8"))) for p in sorted(ROOT.glob("qwen*.json"))]
    (ROOT/"report.html").write_text("""<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>DocEcho · Local evaluation</title>
    <style>
    body{max-width:980px;margin:50px auto;padding:0 20px;color:#173d33;background:#f7f8f4;font:16px/1.55 system-ui}
    h1{font:normal 42px Georgia;margin:8px 0}h2{margin:0}p{color:#465e54;white-space:pre-line}
    section{padding:26px;margin:28px 0;border:1px solid #d4e2da;border-radius:18px;background:white}
    .stats{display:flex;flex-wrap:wrap;gap:24px;background:#edf5ed;border-radius:12px;margin:20px 0;padding:14px;font-size:13px}
    strong{display:block;font-size:23px}details{border-top:1px solid #e2e9e5;padding:13px 0}
    summary{cursor:pointer;font-weight:500}span{font-size:13px;float:right;color:#297255}
    .review span{color:#9d4818}small{font-weight:600}b{color:#143c31}
    @media(max-width:800px){span{display:block;float:none}section{padding:15px}}
    </style><small>DOCECHO / LOCAL EVALUATION</small><h1>Answer quality</h1>
    <p>Ten synthetic questions per run. Expand a question to inspect the answer, checks and excerpts.
    A different local model grades each run. Judges can disagree with the reference checks, especially on refusals.
    Source metrics cover the eight answerable questions. Timing includes file indexing and model loading.
    These are development examples, not a held-out benchmark.</p>"""+"".join(pages)+"</html>", encoding="utf-8")


if __name__ == "__main__":
    build()
