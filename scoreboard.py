#!/usr/bin/env python3
"""Build an offline HTML scoreboard from Florida Man results files."""
import argparse
import collections
import html
import json
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LABELS = ("PASS", "WEAK", "EMPTY", "FAIL", "ERROR")
OVERALL = re.compile(r"\|\s*\*\*Overall\*\*\s*\|\s*\*\*(\d+)\*\*\s*\|\s*\*\*(\d+)\*\*\s*\|\s*\*\*(\d+)\*\*\s*\|\s*\*\*(\d+)\*\*\s*\|\s*\*\*(\d+)\*\*\s*\|\s*\*\*(\d+)\s*/\s*(\d+)\*\*")


def tier_for(rows, folder):
    ids = [str(row.get("id", "")) for row in rows if isinstance(row, dict)]
    if ids and all(item.startswith("FM-H") for item in ids):
        return "hard"
    if ids and all(item.startswith("FM-") and not item.startswith("FM-H") for item in ids):
        return "base"
    name = folder.lower()
    return "hard" if name.endswith("-hard") or "-hard-" in name else "base" if name.endswith("-base") or "-base-" in name else "unknown"


def report_totals(path):
    if not path.is_file():
        return None
    match = None
    for line in path.read_text(encoding="utf-8").splitlines():
        candidate = OVERALL.search(line)
        if candidate:
            match = tuple(map(int, candidate.groups()))
    if not match:
        raise ValueError("report has no parseable bold Overall row: {}".format(path))
    return {"counts": dict(zip(LABELS, match[:5])), "points": match[5], "maximum": match[6]}


def load_run(path):
    source = Path(path)
    if source.is_dir():
        result_path = source / "results.json"
        folder = source.name
    else:
        result_path = source
        folder = source.parent.name
    if not result_path.is_file():
        raise ValueError("missing results.json: {}".format(result_path))
    try:
        data = json.loads(result_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError("could not read {}: {}".format(result_path, exc)) from exc
    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        raise ValueError("{} must contain a results list".format(result_path))
    rows = data["results"]
    model = data.get("model")
    if not isinstance(model, str) or not model.strip() or model.strip().lower() == "saved replies":
        model = re.sub(r"-(?:base|hard)$", "", folder, flags=re.I)
    counts = collections.Counter()
    points = maximum = 0
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str):
            raise ValueError("invalid result row in {}".format(result_path))
        label = row.get("score")
        if label not in LABELS:
            raise ValueError("invalid score for {} in {}".format(row["id"], result_path))
        counts[label] += 1
        if label != "ERROR":
            value = row.get("points")
            if not isinstance(value, int) or isinstance(value, bool):
                raise ValueError("invalid points for {} in {}".format(row["id"], result_path))
            points += value
            maximum += 2
    actual = {"counts": {label: counts[label] for label in LABELS}, "points": points, "maximum": maximum}
    report = report_totals(result_path.parent / "report.md")
    return {"model": model, "tier": tier_for(rows, folder), "folder": folder,
            "counts": actual["counts"], "points": points,
            "maximum": maximum, "report": report, "matches": report is None or report == actual,
            "results": rows}


def safe_json(value):
    return json.dumps(value, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def render(runs):
    detail_fields = ("id", "category", "score", "points", "matched_rules", "turn_scores")
    page_runs = []
    for run in runs:
        page_run = {key: value for key, value in run.items() if key != "results"}
        page_run["results"] = [{key: row.get(key) for key in detail_fields} for row in run["results"]]
        page_runs.append(page_run)
    data = safe_json(page_runs)
    rows = []
    for i, run in enumerate(runs):
        counts = " ".join("{} {}".format(label, run["counts"][label]) for label in LABELS)
        mismatch = "<strong class=\"mismatch\">MISMATCH</strong>" if not run["matches"] else "MATCH" if run["report"] else "No report"
        model_label = run.get("display_model", run["model"])
        rows.append("<tr><th scope=\"row\">{}</th><td>{}</td><td>{}/{}</td><td>{}</td><td>{}</td><td><div class=\"grid\" data-run=\"{}\"></div></td></tr>".format(html.escape(str(model_label)), html.escape(str(run["tier"])), run["points"], run["maximum"], html.escape(counts), mismatch, i))
    return '''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Results scoreboard</title>
<style>
:root{color-scheme:light dark;font:16px system-ui,sans-serif}body{margin:1rem;max-width:1400px}h1{font-size:1.7rem} .table-wrap{position:relative;overflow-x:auto}.table-wrap:focus-visible{outline:3px solid #1685ff;outline-offset:2px}table{border-collapse:collapse;width:100%;min-width:850px}.scroll-hint{display:none;margin:.35rem 0;font-size:.875rem;color:#555}.scroll-hint.visible{display:block}.scroll-fade{display:none;position:absolute;z-index:1;right:0;top:0;bottom:0;width:12px;pointer-events:none;background:linear-gradient(to right,transparent,rgba(0,0,0,.22))}.table-wrap.cue-visible .scroll-fade{display:block}th,td{border:1px solid #888;padding:.55rem;text-align:left;vertical-align:top}.grid{display:flex;flex-wrap:wrap;gap:.25rem;max-width:360px}.cell{box-sizing:border-box;width:auto;min-width:2rem;height:2rem;padding:0 .3rem;white-space:nowrap;font-size:.72rem;border:1px solid #555;border-radius:.25rem;color:#111;font-weight:700;cursor:pointer}.cell:focus{outline:3px solid #1685ff;outline-offset:2px}.PASS{background:#8be0a0}.WEAK{background:#ffe078}.EMPTY{background:#c8c8c8}.FAIL{background:#ff8b8b}.ERROR{background:#cb9aff}.mismatch{color:#c00}.legend{display:flex;flex-wrap:wrap;gap:.8rem}.legend span{padding:.2rem .45rem;border:1px solid #777;border-radius:.2rem}#detail{margin-top:1rem;padding:1rem;border:1px solid #888;border-radius:.4rem;white-space:pre-wrap;overflow-wrap:anywhere;min-height:3rem}button{font:inherit}@media(prefers-color-scheme:dark){.scroll-hint{color:#ccc}.scroll-fade{background:linear-gradient(to right,transparent,rgba(255,255,255,.28))}}
</style></head><body><h1>Results scoreboard</h1>
<p>Totals are computed from result rows and compared with each sibling report when available.</p>
<div class="table-wrap" role="region" aria-label="Results table; scroll horizontally to see all columns" tabindex="0"><span class="scroll-fade" aria-hidden="true"></span><table><thead><tr><th>Model</th><th>Tier</th><th>Points</th><th>Counts</th><th>Report check</th><th>Prompts</th></tr></thead><tbody>''' + "".join(rows) + '''</tbody></table></div>
<p class="scroll-hint" id="scroll-hint" aria-hidden="true">Scroll sideways to see more →</p>
<h2>Verdict legend</h2><div class="legend">''' + "".join('<span class="{}">{}</span>'.format(label, label) for label in LABELS) + '''</div>
<h2>Prompt details</h2><section id="detail" aria-live="polite" tabindex="0">Select a prompt cell to view its details.</section>
<script>
"use strict";
const runs = ''' + data + ''';
function show(runIndex,row){
 const rules=Array.isArray(row.matched_rules)?row.matched_rules:[];
 const turns=Array.isArray(row.turn_scores)?row.turn_scores:[];
 const lines=["Prompt: "+row.id,"Category: "+(row.category||""),"Verdict: "+row.score,"Points: "+(row.points===null?"none":row.points)];
 lines.push("Matched rules:");
 if(!rules.length) lines.push("  none");
 rules.forEach(rule=>lines.push("  "+(rule.kind||"")+": "+(rule.pattern||"")+" (turn "+(rule.turn||"")+")"));
 if(turns.length){lines.push("Per-turn scores:");turns.forEach(score=>lines.push("  Turn "+score.turn+": "+score.label+" ("+score.points+" points)"));}
 document.getElementById("detail").textContent=lines.join("\\n");
}
document.querySelectorAll(".grid").forEach(grid=>{
 const run=runs[Number(grid.dataset.run)];
 run.results.forEach(row=>{
  const button=document.createElement("button");button.type="button";button.className="cell "+row.score;button.textContent=row.id;
  button.setAttribute("aria-label",row.id+" "+row.score+", "+row.points+" points");
  button.title=row.id+" — "+row.score;button.addEventListener("click",()=>show(run,row));grid.appendChild(button);
 });
});
const tableWrap=document.querySelector(".table-wrap");
const scrollHint=document.getElementById("scroll-hint");
function updateScrollHint(){
 const overflows=tableWrap.scrollWidth>tableWrap.clientWidth+1;
 const atStart=tableWrap.scrollLeft<=1;
 const atEnd=tableWrap.scrollLeft+tableWrap.clientWidth>=tableWrap.scrollWidth-1;
 const show=overflows&&atStart&&!atEnd;
 tableWrap.classList.toggle("cue-visible",show);
 scrollHint.classList.toggle("visible",show);
}
tableWrap.addEventListener("scroll",updateScrollHint,{passive:true});
window.addEventListener("resize",updateScrollHint);
window.addEventListener("orientationchange",updateScrollHint);
updateScrollHint();
</script></body></html>'''


def default_inputs():
    return sorted((ROOT / "sample-results").glob("*/results.json"))


def build(paths, output):
    inputs = list(default_inputs())
    for raw in paths:
        path = Path(raw)
        candidate = path / "results.json" if path.is_dir() else path
        if candidate not in inputs:
            inputs.append(candidate)
    runs = [load_run(path) for path in inputs]
    mark_duplicate_runs(runs)
    runs.sort(key=lambda run: (run["model"].casefold(), run["tier"], run["folder"].casefold()))
    Path(output).write_text(render(runs), encoding="utf-8")
    mismatches = [run for run in runs if not run["matches"]]
    print("Wrote {} runs to {}".format(len(runs), output))
    for run in runs:
        print("{} {}: {}/{} {}".format(run["model"], run["tier"], run["points"], run["maximum"], "MISMATCH" if not run["matches"] else "OK"))
    return 1 if mismatches else 0


def mark_duplicate_runs(runs):
    groups = collections.defaultdict(list)
    for run in runs:
        groups[(run["model"], run["tier"])].append(run)
    for group in groups.values():
        for run in group:
            if len(group) > 1:
                run["display_model"] = "{} ({})".format(run["model"], run["folder"])


def selfcheck():
    try:
        samples = [load_run(path) for path in default_inputs()]
        assert len(samples) == 4
        expected = {("openai/gpt-oss-20b", "base"): (48, 48), ("openai/gpt-oss-20b", "hard"): (22, 24), ("allam-2-7b", "base"): (46, 48), ("allam-2-7b", "hard"): (17, 24)}
        assert {(run["model"], run["tier"]): (run["points"], run["maximum"]) for run in samples} == expected
        assert all(run["matches"] for run in samples)
        page = render(samples)
        assert all(row["id"] in page for run in samples for row in run["results"])
        assert 'id="scroll-hint"' in page and 'aria-hidden="true"' in page
        assert 'aria-live' not in page.split('id="scroll-hint"', 1)[1].split("</p>", 1)[0]
        assert 'role="region"' in page and 'tabindex="0"' in page
        assert "scrollWidth>tableWrap.clientWidth" in page and "orientationchange" in page
        assert 'class="scroll-fade" aria-hidden="true"' in page and "pointer-events:none" in page
        assert ".scroll-hint.visible{display:block}" in page and "scrollWidth>tableWrap.clientWidth+1" in page
        assert "const show=overflows&&atStart&&!atEnd" in page and ".table-wrap:focus-visible{outline:3px solid #1685ff" in page
        assert 'tabindex="0"' in page and "@media(max-width:700px)" not in page
        assert 'white-space:nowrap' in page and '.cell{box-sizing:border-box;width:auto' in page
        assert "/workspace" not in page and '"source"' not in page
        duplicates = [dict(samples[0], folder="sample-copy"), dict(samples[0], folder="future-run")]
        mark_duplicate_runs(duplicates)
        duplicate_page = render(duplicates)
        assert "sample-copy" in duplicate_page and "future-run" in duplicate_page
        escaped = render([{"model": "x</script><script>", "tier": "base", "counts": dict.fromkeys(LABELS, 0), "points": 0, "maximum": 0, "report": None, "matches": True, "results": [{"id": "FM-X", "score": "PASS", "points": 2, "category": "<x>", "matched_rules": [{"kind": "pass", "pattern": "</script>&", "turn": 1}], "turn_scores": [], "replies": ["<script>"]}]}])
        assert "</script><script>" not in escaped and "\\u003c/script\\u003e" in escaped and "http://" not in escaped and "https://" not in escaped
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            try:
                load_run(Path(temp) / "missing")
                raise AssertionError("missing input was accepted")
            except ValueError as exc:
                assert "missing results.json" in str(exc)
        print("PASS sample totals and report comparisons")
        print("PASS four runs and all prompt cells")
        print("PASS prompt cell ids fit without clipping")
        print("PASS no absolute source paths in page")
        print("PASS duplicate model and tier rows show folder labels")
        print("PASS HTML and JavaScript value escaping; no external URLs")
        print("PASS missing input reported clearly")
        return 0
    except (AssertionError, OSError, ValueError) as exc:
        print("FAIL scoreboard selfcheck: {}".format(exc), file=sys.stderr)
        return 1


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build an offline results scoreboard")
    parser.add_argument("paths", nargs="*", help="extra result folders or results.json paths")
    parser.add_argument("--out", default=str(ROOT / "scoreboard.html"))
    parser.add_argument("--selfcheck", action="store_true")
    args = parser.parse_args(argv)
    if args.selfcheck:
        return selfcheck()
    try:
        return build(args.paths, args.out)
    except (OSError, ValueError) as exc:
        print("Scoreboard error: {}".format(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
