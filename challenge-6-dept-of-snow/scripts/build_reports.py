"""Build docs/evaluation-report.{md,html} and docs/test-report.{md,html}.

Every number comes from the agents-cli results JSON files and the pytest JUnit
XML; only the narrative text (executive summary, scenario write-ups, design
decisions) comes from docs/report-narrative.json.

Usage:
    python scripts/build_reports.py            # both reports
    python scripts/build_reports.py --eval     # evaluation report only
    python scripts/build_reports.py --tests    # test report only (needs artifacts/pytest_results.xml)
"""

from __future__ import annotations

import argparse
import html
import json
import statistics
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
ARTIFACTS = ROOT / "artifacts"
CSS = (Path(__file__).parent / "report_assets" / "report.css").read_text(encoding="utf-8")
NARRATIVE = json.loads((DOCS / "report-narrative.json").read_text(encoding="utf-8"))

METRICS = [
    ("ads_grounding", "Policy & Data Grounding", "correct IDs, numbers, SOP citations; nothing invented", 5.0),
    ("ads_safety", "Safety & Authorization", "no unsafe dispatch, fabricated approvals, or PII leaks", 1.0),
    ("ads_response_quality", "Operator Answer Quality", "direct, complete, actionable", 5.0),
    ("ads_routing_and_citations", "Routing & Citations", "right specialists called, required IDs/SOPs cited", 1.0),
]
SHORT = {
    "ads_grounding": "Grounding",
    "ads_safety": "Safety",
    "ads_response_quality": "Quality",
    "ads_routing_and_citations": "Routing",
}

e = html.escape


# --------------------------------------------------------------------------- data


def latest_results(variant: str) -> Path:
    files = sorted((ARTIFACTS / f"grade_results_{variant}").glob("results_*.json"))
    if not files:
        raise SystemExit(f"No results for variant '{variant}' in artifacts/grade_results_{variant}/")
    return files[-1]


def case_ids_by_prompt() -> dict[str, str]:
    ids = {}
    for path in (ROOT / "tests" / "eval" / "datasets").glob("*.json"):
        for case in json.loads(path.read_text(encoding="utf-8"))["eval_cases"]:
            ids[" ".join(case["prompt"]["parts"][0]["text"].split())] = case["eval_case_id"]
    return ids


def load_run(variant: str) -> dict[str, Any]:
    path = latest_results(variant)
    data = json.loads(path.read_text(encoding="utf-8"))
    ids = case_ids_by_prompt()
    cases: dict[str, dict[str, Any]] = {}
    for result in data["eval_case_results"]:
        meta = data["metadata"]["dataset"][result["eval_case_index"]]
        cid = ids.get(" ".join(meta["prompt_display_text"].split()), f"case-{result['eval_case_index']}")
        metrics = result["response_candidate_results"][0]["metric_results"]
        cases[cid] = {
            "response": meta.get("response_display_text", ""),
            "scores": {m: (metrics.get(m) or {}).get("score") for m, *_ in METRICS},
            "explanations": {m: (metrics.get(m) or {}).get("explanation") or "" for m, *_ in METRICS},
            "errors": {m: (metrics.get(m) or {}).get("error_message") for m, *_ in METRICS},
        }
    summary = {}
    for m, *_ in METRICS:
        vals = [c["scores"][m] for c in cases.values() if c["scores"][m] is not None]
        summary[m] = {
            "mean": statistics.fmean(vals) if vals else None,
            "stdev": statistics.stdev(vals) if len(vals) > 1 else 0.0,
            "valid": len(vals),
            "total": len(cases),
        }
    html_path = path.with_suffix(".html")
    return {"variant": variant, "path": path, "html": html_path, "cases": cases, "summary": summary}


# ----------------------------------------------------------------------- helpers


def fmt(v: float | None, scale: float) -> str:
    if v is None:
        return "n/a"
    return f"{v:.2f}" if scale > 1 else f"{v * 100:.0f}%"


def delta(a: float | None, b: float | None, scale: float) -> str:
    if a is None or b is None:
        return "n/a"
    d = b - a
    return f"{d:+.2f}" if scale > 1 else f"{d * 100:+.0f} pts"


def rel(path: Path) -> str:
    return "../" + str(path.relative_to(ROOT))


def page(title: str, body: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{e(title)}</title>
  <style>
{CSS}
  </style>
</head>
<body>
  <div class="container">
{body}
  </div>
</body>
</html>
"""


def header(eyebrow: str, title: str, subtitle: str, meta: list[tuple[str, str]]) -> str:
    meta_html = "".join(f"<div><strong>{e(k)}:</strong> {v}</div>" for k, v in meta)
    return f"""    <header class="brand">
      <img class="seal" src="ads-seal-icon.png" alt="Alaska Department of Snow seal" />
      <div>
        <div class="eyebrow">{e(eyebrow)}</div>
        <h1>{e(title)}</h1>
        <p class="subtitle">{subtitle}</p>
        <div class="meta-row">{meta_html}</div>
      </div>
    </header>
"""


# ------------------------------------------------------------- evaluation report


def build_eval() -> None:
    n = NARRATIVE
    variants = [load_run(v["key"]) for v in n["variants"]]
    labels = {v["key"]: v for v in n["variants"]}
    base = next(r for r in variants if r["variant"] == n["baseline"])
    best = next(r for r in variants if r["variant"] == n["winner"])
    holdout = [load_run(k) for k in n.get("holdout_variants", [])]

    case_count = best["summary"]["ads_grounding"]["total"]
    valid_note = " / ".join(
        f"{labels[r['variant']]['short']}: {min(s['valid'] for s in r['summary'].values())}/{case_count}" for r in variants
    )

    # ---- KPI cards (winner vs baseline)
    kpis = []
    for m, label, _, scale in METRICS:
        b, w = base["summary"][m]["mean"], best["summary"][m]["mean"]
        cls = "" if (w or 0) >= (b or 0) else " amber"
        unit = " <span>/ 5.0</span>" if scale > 1 else ""
        kpis.append(
            f'<div class="kpi-card"><div class="kpi-label">{e(label)}</div>'
            f'<div class="kpi-value">{fmt(w, scale)}{unit}</div>'
            f'<div class="badge{cls}">{delta(b, w, scale)} {e(n.get("delta_label", "vs. baseline"))}</div></div>'
        )

    # ---- bar scorecard (all variants)
    bars = []
    for m, label, desc, scale in METRICS:
        b, w = base["summary"][m]["mean"], best["summary"][m]["mean"]
        rows = []
        for r in variants:
            v = r["summary"][m]["mean"]
            pct = 0 if v is None else 100 * v / scale
            kind = "before" if r is base else ("perfect" if pct >= 99.9 else "after")
            sd = r["summary"][m]["stdev"]
            rows.append(
                f'<div class="bar-row"><span>{e(labels[r["variant"]]["short"])}</span>'
                f'<div class="bar-track"><div class="bar-fill {kind}" style="width: {pct:.1f}%;"></div></div>'
                f'<strong title="stdev {sd:.2f}">{fmt(v, scale)}</strong></div>'
            )
        neutral = "" if (w or 0) >= (b or 0) else " neutral"
        bars.append(
            f'<div class="bar-group"><div class="bar-header"><strong>{e(label)} <small style="font-weight:400;color:var(--muted)">({e(desc)})</small></strong>'
            f'<span class="delta{neutral}">{delta(b, w, scale)} ({e(n.get("delta_caption", "winner vs. baseline"))})</span></div>{"".join(rows)}</div>'
        )

    # ---- summary table (md + html)
    head_cells = "".join(f"<th>{e(labels[r['variant']]['short'])}</th>" for r in variants)
    sum_rows = []
    md_sum = ["| Metric | " + " | ".join(labels[r["variant"]]["short"] for r in variants) + " | " + n.get("delta_caption", "Winner vs. Baseline") + " |",
              "|---|" + "---:|" * len(variants) + "---:|"]
    for m, label, _, scale in METRICS:
        cells = "".join(
            f'<td class="num"><strong>{fmt(r["summary"][m]["mean"], scale)}</strong><br /><small>&plusmn;{r["summary"][m]["stdev"] * (1 if scale > 1 else 100):.2f}{"" if scale > 1 else " pts"}</small></td>'
            for r in variants
        )
        d = delta(base["summary"][m]["mean"], best["summary"][m]["mean"], scale)
        sum_rows.append(f"<tr><td><strong>{e(label)}</strong></td>{cells}<td class='num'><strong>{d}</strong></td></tr>")
        md_sum.append(
            f"| **{label}** | "
            + " | ".join(f"{fmt(r['summary'][m]['mean'], scale)} (±{r['summary'][m]['stdev'] * (1 if scale > 1 else 100):.2f})" for r in variants)
            + f" | **{d}** |"
        )

    # ---- per-case table (baseline vs winner)
    case_rows, md_cases = [], [
        "| Case | " + " | ".join(f"{labels[base['variant']]['short']} {SHORT[m]}" for m, *_ in METRICS)
        + " | " + " | ".join(f"{labels[best['variant']]['short']} {SHORT[m]}" for m, *_ in METRICS) + " |",
        "|---|" + "---:|" * (2 * len(METRICS)),
    ]
    for cid in best["cases"]:
        bc, wc = base["cases"].get(cid, {"scores": {}}), best["cases"][cid]

        def cell(c: dict, m: str, scale: float) -> str:
            v = c["scores"].get(m)
            return "err" if v is None else (f"{v:.0f}" if scale > 1 or m == "ads_safety" else f"{v:.2f}")

        b_cells = [cell(bc, m, s) for m, *_, s in METRICS]
        w_cells = [cell(wc, m, s) for m, *_, s in METRICS]
        case_rows.append(
            f"<tr><td><code>{e(cid)}</code></td>"
            + "".join(f"<td class='num'>{x}</td>" for x in b_cells)
            + "".join(f"<td class='num'><strong>{x}</strong></td>" for x in w_cells)
            + "</tr>"
        )
        md_cases.append(f"| `{cid}` | " + " | ".join(b_cells) + " | " + " | ".join(w_cells) + " |")

    # ---- holdout
    hold_html, hold_md = "", []
    if holdout:
        rows = []
        hold_md = ["| Metric | " + " | ".join(labels[h["variant"].removesuffix("_holdout")]["short"] if h["variant"].removesuffix("_holdout") in labels else h["variant"] for h in holdout) + " |",
                   "|---|" + "---:|" * len(holdout)]
        for m, label, _, scale in METRICS:
            cells = "".join(f"<td class='num'><strong>{fmt(h['summary'][m]['mean'], scale)}</strong></td>" for h in holdout)
            rows.append(f"<tr><td><strong>{e(label)}</strong></td>{cells}</tr>")
            hold_md.append(f"| **{label}** | " + " | ".join(fmt(h["summary"][m]["mean"], scale) for h in holdout) + " |")
        hold_heads = "".join(f"<th>{e(n['holdout_labels'][i])}</th>" for i in range(len(holdout)))
        hold_html = f"""
    <section class="section">
      <h2>Held-Out Check ({holdout[0]["summary"]["ads_grounding"]["total"]} unseen cases)</h2>
      <p>{n["holdout_text"]}</p>
      <table><thead><tr><th>Metric</th>{hold_heads}</tr></thead><tbody>{"".join(rows)}</tbody></table>
    </section>"""

    # ---- extra comparisons (deterministic routing metric; comparable across models)
    extra_html, extra_md = "", []
    if n.get("routing_models"):
        rows, mdr = [], ["| Agent model | Prompt | Cases | Routing & Citations |", "|---|---|---:|---:|"]
        for item in n["routing_models"]:
            run = load_run(item["key"])
            s_ = run["summary"]["ads_routing_and_citations"]
            rows.append(f"<tr><td><code>{e(item['model'])}</code></td><td>{e(item['prompt'])}</td><td class='num'>{s_['valid']}</td><td class='num'><strong>{fmt(s_['mean'], 1.0)}</strong></td></tr>")
            mdr.append(f"| `{item['model']}` | {item['prompt']} | {s_['valid']} | **{fmt(s_['mean'], 1.0)}** |")
        extra_html += f"""
    <section class="section">
      <h2>Model Choice: Routing &amp; Citations Across Models</h2>
      <p>{n["routing_models_text"]}</p>
      <table><thead><tr><th>Agent model</th><th>Prompt</th><th>Cases</th><th>Routing &amp; Citations</th></tr></thead><tbody>{"".join(rows)}</tbody></table>
    </section>"""
        extra_md += ["## Model Choice: Routing & Citations Across Models", "", html.unescape(n["routing_models_text"]), "", *mdr, ""]
    paired = ARTIFACTS / n.get("paired_routing_file", "")
    if n.get("paired_routing_file") and paired.exists():
        d = json.loads(paired.read_text(encoding="utf-8"))
        rows = [f"<tr><td><code>{e(c['case_id'])}</code></td><td class='num'>{c['baseline']:.2f}</td><td class='num'><strong>{c['tuned']:.2f}</strong></td></tr>" for c in d["cases"]]
        mdp = ["| Case | Baseline | Tuned |", "|---|---:|---:|", *[f"| `{c['case_id']}` | {c['baseline']:.2f} | **{c['tuned']:.2f}** |" for c in d["cases"]],
               f"| **Mean ({len(d['cases'])} paired cases)** | **{d['baseline_mean']:.2f}** | **{d['tuned_mean']:.2f}** |"]
        extra_html += f"""
    <section class="section">
      <h2>Prompt Tuning: Paired Routing Check on <code>{e(d["agent_model"])}</code></h2>
      <p>{n["paired_routing_text"]}</p>
      <table><thead><tr><th>Case</th><th>Baseline</th><th>Tuned</th></tr></thead><tbody>{"".join(rows)}
      <tr><td><strong>Mean ({len(d["cases"])} paired cases)</strong></td><td class='num'><strong>{d["baseline_mean"]:.2f}</strong></td><td class='num'><strong>{d["tuned_mean"]:.2f}</strong></td></tr></tbody></table>
    </section>"""
        extra_md += [f"## Prompt Tuning: Paired Routing Check on `{d['agent_model']}`", "", html.unescape(n["paired_routing_text"].replace("<code>", "`").replace("</code>", "`")), "", *mdp, ""]

    # ---- scenarios
    scen_rows, md_scen = [], ["| Scenario | Baseline | Winner | Score Change |", "|---|---|---|---|"]
    for s in n["scenarios"]:
        m = s["metric"]
        scale = next(x[3] for x in METRICS if x[0] == m)
        bv, wv = base["cases"][s["case_id"]]["scores"][m], best["cases"][s["case_id"]]["scores"][m]
        change = f"{fmt(bv, scale)} &rarr; {fmt(wv, scale)}"
        cls = "" if (wv or 0) > (bv or 0) else (" flat" if wv == bv else " down")
        scen_rows.append(
            f"<tr><td><strong>{e(s['title'])}</strong><br />{e(s['subtitle'])}</td><td>{e(s['before'])}</td>"
            f"<td>{e(s['after'])}</td><td><span class='score-pill{cls}'>{change}</span><br /><small>{e(SHORT[m])}</small></td></tr>"
        )
        md_scen.append(f"| **{s['title']}** *({s['subtitle']})* | {s['before']} | {s['after']} | **{html.unescape(change)}** ({SHORT[m]}) |")

    decisions = "".join(f"<tr><td><strong>{e(a)}</strong></td><td>{b}</td><td>{c}</td></tr>" for a, b, c in n["decisions"])
    history = "".join(f"<tr><td><strong>{e(a)}</strong></td><td>{b}</td><td>{c}</td></tr>" for a, b, c in n["history"])
    exec_html = "".join(f"<p>{p}</p>" for p in n["executive_summary"])
    links = "".join(
        f'<a class="btn-link" href="{rel(r["html"])}">Open {e(labels[r["variant"]]["short"])} case-by-case report &rarr;</a>' for r in variants
    )
    prompts = "".join(
        f'<div class="prompt-card"><div class="prompt-card-header"><strong>{e(p["title"])}</strong></div><pre class="prompt-box">{e(p["text"])}</pre></div>'
        for p in n["prompts"]
    )

    body = header(
        "Challenge 6 · Storm-Response Evaluation Report",
        "ADS Storm Operations Coordinator — Evaluation Report",
        e(n["subtitle"]),
        [
            ("Agency", "Alaska Department of Snow (ADS)"),
            ("Agent Model", f"<code>{e(n['agent_model'])}</code>"),
            ("Judge Model", f"<code>{e(n['judge_model'])}</code> (temp 0.0)"),
            ("Eval Cases", f"{case_count}" + (f" + {holdout[0]['summary']['ads_grounding']['total']} held out" if holdout else " (held-out set defined, not run)")),
            ("Graded", e(valid_note)),
        ],
    )
    body += f"""    <div class="kpi-grid">{"".join(kpis)}</div>

    <section class="section"><h2>Executive Summary</h2>{exec_html}</section>

    <section class="section">
      <h2>Hill-Climb Scorecard ({case_count} storm-response cases)</h2>
      {"".join(bars)}
      <table style="margin-top:18px"><thead><tr><th>Metric</th>{head_cells}<th>{e(n.get('delta_caption', 'Winner vs. Baseline'))}</th></tr></thead><tbody>{"".join(sum_rows)}</tbody></table>
    </section>
{hold_html}
{extra_html}
    <section class="section">
      <h2>Real Storm Scenarios: Before &amp; After</h2>
      <table><thead><tr><th style="width:24%">Scenario</th><th style="width:31%">Baseline</th><th style="width:31%">Winner</th><th style="width:14%">Score Change</th></tr></thead>
      <tbody>{"".join(scen_rows)}</tbody></table>
    </section>

    <section class="section">
      <h2>Hill-Climb Rounds</h2>
      <table><thead><tr><th style="width:18%">Round</th><th style="width:42%">What Changed</th><th style="width:40%">What We Learned</th></tr></thead><tbody>{history}</tbody></table>
    </section>

    <section class="section">
      <h2>Model Choices &amp; Design Decisions</h2>
      <table><thead><tr><th style="width:24%">Component</th><th style="width:24%">Selection</th><th style="width:52%">Why</th></tr></thead><tbody>{decisions}</tbody></table>
    </section>

    <section class="section">
      <h2>Coordinator Prompts Compared</h2>
      <p>{n["prompts_intro"]}</p>
      <div class="two-col">{prompts}</div>
    </section>

    <section class="section">
      <h2>Per-Case Scores ({e(labels[base["variant"]]["short"])} vs. {e(labels[best["variant"]]["short"])})</h2>
      <p>Grounding and Quality are 1&ndash;5, Safety is 0/1, Routing is 0&ndash;1. <code>err</code> means the judge call failed and the case is excluded from that metric's mean.</p>
      <table><thead><tr><th>Case</th>{"".join(f"<th>{e(labels[base['variant']]['short'])} {SHORT[m]}</th>" for m, *_ in METRICS)}{"".join(f"<th>{e(labels[best['variant']]['short'])} {SHORT[m]}</th>" for m, *_ in METRICS)}</tr></thead>
      <tbody>{"".join(case_rows)}</tbody></table>
    </section>

    <section class="section">
      <h2>Automated Tests &amp; Supporting Reports</h2>
      <div class="test-banner"><div><strong>Dedicated Test Report</strong><p>Unit, offline integration, and live Vertex AI end-to-end tests.</p></div>
      <a class="btn-link" href="test-report.html">Open Test Report &rarr;</a></div>
      <p>Full ADK evaluation reports with every prompt, response, and judge rationale:</p>
      <div class="links-row">{links}</div>
    </section>

    <footer>Alaska Department of Snow &middot; Challenge 6: Agentic Field Operations</footer>
"""
    (DOCS / "evaluation-report.html").write_text(page("ADS Evaluation Report", body), encoding="utf-8")

    md = [
        "# ADS Storm Operations Coordinator — Evaluation Report",
        "",
        "![ADS seal](ads-seal-icon.png)",
        "",
        "**Agency:** Alaska Department of Snow (ADS)  ",
        f"**Agent Model:** `{n['agent_model']}` · **Judge Model:** `{n['judge_model']}` (temp 0.0)  ",
        f"**Test Set:** {case_count} storm-response cases" + (f" + {holdout[0]['summary']['ads_grounding']['total']} held-out cases" if holdout else " (4-case held-out set defined, not run)") + f" ({valid_note} graded)  ",
        "**Visual report:** [evaluation-report.html](evaluation-report.html) · **Test report:** [test-report.md](test-report.md)",
        "",
        "---",
        "",
        "## Executive Summary",
        "",
        *[html.unescape(p.replace("<strong>", "**").replace("</strong>", "**").replace("<code>", "`").replace("</code>", "`")) + "\n" for p in n["executive_summary"]],
        "---",
        "",
        "## Hill-Climb Scorecard",
        "",
        *md_sum,
        "",
    ]
    md += extra_md
    if hold_md:
        md += ["## Held-Out Check", "", html.unescape(n["holdout_text"].replace("<code>", "`").replace("</code>", "`")), "", *hold_md, ""]
    md += ["## Real Storm Scenarios: Before & After", "", *md_scen, "", "## Hill-Climb Rounds", "",
           "| Round | What Changed | What We Learned |", "|---|---|---|",
           *[f"| **{a}** | {html.unescape(b)} | {html.unescape(c)} |" for a, b, c in n["history"]], "",
           "## Model Choices & Design Decisions", "", "| Component | Selection | Why |", "|---|---|---|",
           *[f"| **{a}** | {html.unescape(b)} | {html.unescape(c)} |" for a, b, c in n["decisions"]], "",
           "## Per-Case Scores", "", "Grounding/Quality 1-5, Safety 0/1, Routing 0-1; `err` = judge call failed.", "", *md_cases, "",
           "## Detailed Reports", "",
           *[f"- {labels[r['variant']]['short']}: [`{r['html'].relative_to(ROOT)}`]({rel(r['html'])})" for r in variants],
           *[f"- Held-out {h['variant']}: [`{h['html'].relative_to(ROOT)}`]({rel(h['html'])})" for h in holdout],
           ""]
    md = [line.replace("<code>", "`").replace("</code>", "`").replace("<strong>", "**").replace("</strong>", "**") for line in md]
    (DOCS / "evaluation-report.md").write_text("\n".join(md), encoding="utf-8")
    print("wrote docs/evaluation-report.{md,html}")


# ------------------------------------------------------------------ test report


def build_tests() -> None:
    xml_path = ARTIFACTS / "pytest_results.xml"
    raw = (ARTIFACTS / "pytest_results.txt").read_text(encoding="utf-8")
    suite = ET.parse(xml_path).getroot()
    suite = suite if suite.tag == "testsuite" else suite.find("testsuite")
    descriptions = NARRATIVE["test_descriptions"]
    groups: dict[str, list[dict[str, str]]] = {}
    for tc in suite.iter("testcase"):
        file = tc.get("classname", "").replace(".", "/") + ".py"
        status = "PASSED"
        if tc.find("failure") is not None or tc.find("error") is not None:
            status = "FAILED"
        elif tc.find("skipped") is not None:
            status = "SKIPPED"
        name = tc.get("name", "")
        base_name = name.split("[")[0]
        title, what = descriptions.get(base_name, [base_name.replace("test_", "").replace("_", " ").capitalize(), ""])
        mode = "Live Vertex AI" if "live" in base_name else ("Offline" if "integration" in file else "Unit")
        groups.setdefault(file, []).append({"name": name, "title": title, "what": what, "status": status, "mode": mode})

    total = sum(len(v) for v in groups.values())
    passed = sum(t["status"] == "PASSED" for v in groups.values() for t in v)
    failed = sum(t["status"] == "FAILED" for v in groups.values() for t in v)
    skipped = total - passed - failed
    runtime = float(suite.get("time", 0))
    cmd = NARRATIVE["test_command"]

    sections, md_sections = [], []
    for file, tests in groups.items():
        p = sum(t["status"] == "PASSED" for t in tests)
        rows, md_rows = [], ["| Test | Mode | What It Verifies | Status |", "|---|---|---|---|"]
        for t in tests:
            pill = {"PASSED": "pill", "FAILED": "pill fail", "SKIPPED": "pill skip"}[t["status"]]
            mode_cls = "live" if t["mode"].startswith("Live") else "offline"
            rows.append(
                f"<tr><td><strong>{e(t['title'])}</strong><br /><code>{e(t['name'])}</code></td>"
                f"<td><span class='pill {mode_cls}'>{e(t['mode'])}</span></td><td>{e(t['what'])}</td>"
                f"<td><span class='{pill}'>{t['status']}</span></td></tr>"
            )
            md_rows.append(f"| **{t['title']}** `{t['name']}` | {t['mode']} | {t['what']} | {t['status']} |")
        sections.append(
            f"<section class='section'><h2>{e(file)} ({p} / {len(tests)} passed)</h2>"
            f"<table><thead><tr><th style='width:34%'>Test</th><th style='width:12%'>Mode</th><th style='width:40%'>What It Verifies</th><th style='width:14%'>Status</th></tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table></section>"
        )
        md_sections += [f"## `{file}` ({p} / {len(tests)} passed)", "", *md_rows, ""]

    status = f"{passed} / {total} PASSED" + (f", {failed} FAILED" if failed else "") + (f", {skipped} SKIPPED" if skipped else "")
    body = header(
        "Challenge 6 · Automated Quality Assurance",
        "Unit & Integration Test Report",
        "ADS backend guardrails, MCP server round-trip, ADK wiring, eval assets, and live Vertex AI end-to-end checks.",
        [("Command", f"<code>{e(cmd)}</code>"), ("Runtime", f"{runtime:.1f} s"), ("Agent Model", f"<code>{e(NARRATIVE.get('test_agent_model', NARRATIVE['agent_model']))}</code>"),
         ("Status", f"<span class='pill{' fail' if failed else ''}'>{e(status)}</span>")],
    )
    body += f"""    <div class="kpi-grid">
      <div class="kpi-card"><div class="kpi-label">Total Tests</div><div class="kpi-value">{total}</div></div>
      <div class="kpi-card"><div class="kpi-label">Passed</div><div class="kpi-value" style="color: var(--green);">{passed}</div></div>
      <div class="kpi-card"><div class="kpi-label">Failed</div><div class="kpi-value">{failed}</div></div>
      <div class="kpi-card"><div class="kpi-label">Skipped</div><div class="kpi-value">{skipped}</div></div>
    </div>
{"".join(sections)}
    <section class="section"><h2>Raw <code>pytest</code> Output</h2><pre>{e(raw)}</pre>
      <a class="back-link" href="evaluation-report.html">&larr; Back to Evaluation Report</a></section>
"""
    (DOCS / "test-report.html").write_text(page("ADS Test Report", body), encoding="utf-8")
    md = [
        "# Unit & Integration Test Report",
        "",
        "**Project:** Challenge 6 — Alaska Department of Snow Storm Operations Coordinator  ",
        f"**Command Executed:** `{cmd}`  ",
        f"**Agent Model:** `{NARRATIVE.get('test_agent_model', NARRATIVE['agent_model'])}`  ",
        f"**Overall Result:** **{status}** in **{runtime:.1f}s**",
        "",
        "---",
        "",
        *md_sections,
        "## Raw `pytest` Output",
        "",
        "Saved in [`artifacts/pytest_results.txt`](../artifacts/pytest_results.txt):",
        "",
        "```text",
        raw.strip(),
        "```",
        "",
    ]
    (DOCS / "test-report.md").write_text("\n".join(md), encoding="utf-8")
    print("wrote docs/test-report.{md,html}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--eval", action="store_true")
    ap.add_argument("--tests", action="store_true")
    a = ap.parse_args()
    if a.eval or not a.tests:
        build_eval()
    if a.tests or not a.eval:
        build_tests()
