"""Render synthetic benchmark reports as a self-contained local page."""
import json
from html import escape
from pathlib import Path

ROOT = Path(__file__).parent


def render(report):
    s = report["summary"]
    stats = "".join(f"<div><strong>{escape(str(value))}</strong>{label}</div>" for label,value in [
        ("All checks",s["all_checks"]),("Sources in top 3",s["retrieved_top3"]),
        ("Correct sources cited",s["citation_coverage"]),("Expected refusals",s["expected_refusals"]),
        ("Answer or decline",s["refusal_accuracy"]),("LLM only",s["judge_pass"]),
        ("Checks + verdict",s["combined_pass"]),
        ("Median incl. indexing",str(s["median_seconds_including_index"])+" s")])
    details = []
    for r in report["results"]:
        j = r.get("judge")
        method = "Refusal rule" if j and j.get("method") == "rule" else "LLM"
        agrees = j and j["correct"] and j["grounded"]
        status = "Pass" if r["passed"] else "Review"
        verdict = ("Pass" if agrees else "Review") if j else "Pending"
        failed = [k.replace("_"," ") for k,v in r["checks"].items() if v is False]
        answer = "\n".join(line.rstrip() for line in r["answer"].splitlines())
        evidence = "".join(f"<p>[{i}] <b>{escape(src['name'])}</b><br>{escape(src['body'])}</p>"
                           for i,src in enumerate(r["sources"],1))
        details.append(f"""
        <details class="{'ok' if agrees and r['passed'] else 'review'}">
          <summary>{escape(r['question'])}<span>Checks {status} · {method} {verdict}</span></summary>
          <p><b>Expected</b><br>{escape(r['reference'])}</p>
          <p><b>Answer</b><br>{escape(answer)}</p>
          <p><b>{method}</b><br>{escape(j['reason'] if j else 'Pending')}</p>
          <small>{escape(', '.join(failed) if failed else 'All deterministic checks passed')} · {r['seconds']} s</small>
          <p>{escape(' · '.join(r['steps']))}</p>
          <details><summary>Retrieved evidence</summary>{evidence or '<p>No passages retrieved</p>'}</details>
        </details>""")
    return f"""<section><h2>{escape(report['model'])}</h2>
    <p>Judged by {escape(report['judge'])} · {escape(report['embed'])} embeddings</p>
    <div class="stats">{stats}</div>{''.join(details)}</section>"""


def build():
    from .run import rescore, summarize
    cases = json.loads((ROOT/"golden.json").read_text(encoding="utf-8"))
    pages = []
    sweep = ROOT/"retrieval.json"
    if sweep.exists():
        data = json.loads(sweep.read_text(encoding="utf-8"))
        s, rows = data["summary"], data["results"]
        missed = "".join(f'<li>{escape(r["question"])}</li>' for r in rows if not r["covered"])
        pages.append(f"""<section><h2>Retrieval only · {len(rows)} probes</h2>
        <p>Ten fictional projects share one library. Each probe checks specific text in the expected files.
        This measures passage selection with OCR and spreadsheets, without generating answers.</p>
        <div class="stats"><div><strong>{s['top3']}/{len(rows)}</strong>All evidence in top 3</div>
        <div><strong>{s['covered']}/{len(rows)}</strong>All evidence in prompt</div>
        <div><strong>{s['clean']}/{len(rows)}</strong>Injection marker absent</div>
        <div><strong>{s['count']/len(rows):.1f}</strong>Mean passages</div></div>
        <details><summary>Missing evidence</summary><ul>{missed or '<li>None</li>'}</ul></details></section>""")
    for p in sorted(ROOT.glob("qwen*.json")):
        report = json.loads(p.read_text(encoding="utf-8"))
        report["summary"] = summarize(rescore(report["results"], cases))
        pages.append(render(report))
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
    <p>Ten synthetic questions per chat model. Expand a question to inspect the answer, checks and excerpts.
    A rule checks expected and actual refusals. The LLM grades only substantive answers to answerable questions.
    Combined results require all checks and a passing verdict. Pending verdicts are excluded.
    Source metrics cover answerable questions. Timing includes file indexing and model loading.
    These are development examples, not a held-out benchmark.</p>"""+"".join(pages)+"</html>", encoding="utf-8")


if __name__ == "__main__":
    build()
