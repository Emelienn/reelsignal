"""Generate escaped, standalone offline reports and spreadsheet-safe CSV."""
from __future__ import annotations

import csv
import hashlib
import base64
import html
import io
import json
from datetime import datetime
from typing import Any

from .analysis import LABELS, KEY_METRICS, EXPERIMENT_METRICS
from .data import FIELDS, COUNTS, DIMENSIONS

CSS = """
:root{color-scheme:dark;--bg:#101822;--panel:#172434;--muted:#a9bacb;--text:#eef5fd;--accent:#69e0c3;--line:#314255}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:15px/1.55 system-ui,-apple-system,sans-serif}
main{width:min(1400px,96%);margin:auto;padding:2rem 0 4rem}header{padding:1.6rem;border:1px solid var(--line);border-radius:1.2rem;background:linear-gradient(125deg,#183743,#1a293a 55%,#202e45)}
h1{font-size:clamp(2rem,4vw,3rem);margin:.1rem 0;letter-spacing:-.05em}h2{font-size:1.4rem;margin:2.2rem 0 .8rem}h3{margin:1rem 0 .4rem;color:var(--accent)}
p{margin:.5rem 0}a{color:var(--accent)}.eyebrow{text-transform:uppercase;letter-spacing:.13em;color:var(--accent);font-weight:bold;font-size:.75rem}
.muted,small{color:var(--muted)}.chip{display:inline-block;font-size:.8rem;margin:.5rem .3rem 0 0;padding:.3rem .6rem;border:1px solid var(--line);border-radius:99px;color:var(--muted)}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:.8rem;margin:.9rem 0}.card{background:var(--panel);border:1px solid var(--line);border-radius:.9rem;padding:1.1rem;overflow-wrap:anywhere}
.card strong{display:block;color:var(--accent);font-size:1.8rem;letter-spacing:-.05em}.card small{display:block;min-height:1em}.card h4{margin:0}
.scroll{overflow:auto;background:var(--panel);border:1px solid var(--line);border-radius:.8rem}table{width:100%;border-collapse:collapse;min-width:560px;table-layout:auto;font-variant-numeric:tabular-nums}th,td{text-align:right;padding:.7rem;border-bottom:1px solid var(--line);vertical-align:top}th{position:sticky;top:0;background:#203349;color:#d7e5f3;white-space:nowrap;font-size:.78rem}th:first-child,td:first-child{text-align:left}td:first-child{min-width:13rem;overflow-wrap:anywhere}tbody tr:last-child td{border:0}tbody tr:hover{background:#1b2b3d}.num{white-space:nowrap}.accent{color:var(--accent)}
th button{border:0;padding:0;background:none;color:inherit;font:inherit;cursor:pointer;text-align:inherit}button:focus-visible,input:focus-visible,select:focus-visible{outline:2px solid var(--accent)}
.controls{display:flex;flex-wrap:wrap;gap:.8rem;margin:1rem 0}.controls label{color:var(--muted);display:flex;align-items:center;gap:.4rem}input,select{background:var(--panel);color:var(--text);border:1px solid var(--line);border-radius:.5rem;padding:.5rem;max-width:100%}.toolbar-note{font-size:.8rem}
.notice,details{border:1px solid #49566b;background:var(--panel);border-radius:.8rem;padding:.8rem 1rem;margin:1rem 0}summary{cursor:pointer;color:var(--accent)}ul{padding-left:1.2rem}li{margin:.3rem 0}.barrow{display:grid;grid-template-columns:minmax(5rem,12rem) 1fr 5rem;align-items:center;gap:.6rem;margin:.4rem 0}.bartrack{height:.8rem;background:#28384b;border-radius:.5rem;overflow:hidden}.bar{height:100%;background:var(--accent);border-radius:.5rem}.barrow .label{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.gap{height:1rem}.signal{font-size:.85rem;color:var(--muted);text-align:left;min-width:14rem}
[hidden]{display:none!important}.section-panel{border:1px solid var(--line);border-radius:1rem;padding:1rem;margin:1rem 0;background:#142133}
@media(max-width:600px){main{width:96%;padding:1rem 0}header{padding:1rem}.cards{grid-template-columns:repeat(2,minmax(0,1fr))}.card{padding:.8rem}.card strong{font-size:1.35rem}.barrow{grid-template-columns:minmax(4rem,7rem) 1fr 4rem}}
@media print{body{background:white;color:black}.card,header,.scroll,.section-panel,.notice,details{background:white;color:black;border-color:#aaa}th{background:#ddd;color:black}.muted,small,.signal{color:#333}.controls{display:none}.scroll{overflow:visible}table{min-width:0;font-size:8pt}h2{break-after:avoid}.card strong,.accent,summary,h3{color:#056}main{width:100%}}
"""
JS = """
'use strict';
for (const el of document.querySelectorAll('th[data-sort] button')) {
  el.addEventListener('click', () => {
    const h = el.parentElement, table = h.closest('table'), body=table.tBodies[0];
    const idx=h.cellIndex, old=h.getAttribute('aria-sort'), descending=old!=='descending';
    table.querySelectorAll('th[aria-sort]').forEach(x=>x.removeAttribute('aria-sort'));
    h.setAttribute('aria-sort', descending?'descending':'ascending');
    const rows=Array.from(body.rows);
    rows.sort((a,b)=>{
      const x=a.cells[idx].dataset.value, y=b.cells[idx].dataset.value;
      if(x===undefined || x==='') return y===undefined || y===''?0:1;
      if(y===undefined || y==='') return -1;
      const n=h.dataset.sort==='number';
      const order=n?Number(x)-Number(y):x.localeCompare(y);
      return descending?-order:order;
    });
    for(const row of rows) body.appendChild(row);
  });
}
const search=document.querySelector('#post-search'), platform=document.querySelector('#platform-filter');
if(search && platform){
  const filter=()=>{
    const s=search.value.toLocaleLowerCase(), p=platform.value;
    let visible=0;
    for(const r of document.querySelectorAll('#post-table tbody tr')){
      const show=(!p || r.dataset.platform===p) && (!s || r.textContent.toLocaleLowerCase().includes(s));
      r.hidden=!show; if(show) visible++;
    }
    document.querySelector('#visible-count').textContent=String(visible);
  };
  search.addEventListener('input',filter); platform.addEventListener('change',filter);
}
"""


def esc(x: Any) -> str:
    return html.escape(str(x), quote=True)


def fmt(x: Any, decimals: int = 2) -> str:
    if x is None:
        return "—"
    if isinstance(x, int):
        return f"{x:,}"
    if isinstance(x, float):
        return f"{x:,.{decimals}f}".rstrip("0").rstrip(".")
    return esc(x)


def cell(x: Any, text: str | None = None) -> str:
    value = "" if x is None else str(x)
    return f'<td data-value="{esc(value)}">{fmt(x) if text is None else text}</td>'


def hcell(label: str, numeric: bool = True, sortable: bool = True) -> str:
    if not sortable:
        return f'<th>{esc(label)}</th>'
    return f'<th data-sort="{"number" if numeric else "text"}"><button title="Sort {esc(label)}">{esc(label)}</button></th>'


def section_table(headers: list[tuple[str,bool]], rows: list[str], table_id: str = "") -> str:
    return '<div class="scroll"><table'+(' id="'+esc(table_id)+'"' if table_id else '')+'><thead><tr>'+''.join(hcell(a,b) for a,b in headers)+'</tr></thead><tbody>'+''.join(rows)+'</tbody></table></div>'


def safe_csv_text(s: Any) -> Any:
    # Preserve IDs in JSON; formula-resistant CSV for spreadsheet readers. Prefix apostrophe
    # rather than changing numerical (including negative derived) values.
    if isinstance(s, str) and s.lstrip(" \t\r\n").startswith(("=", "+", "-", "@")):
        return "'" + s
    if isinstance(s, str) and s.startswith(("\t", "\r", "\n")):
        return "'" + s
    return s


def csv_rows(rows: list[dict], fields: list[str]) -> str:
    sio = io.StringIO(newline="")
    writer = csv.DictWriter(sio, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: safe_csv_text(row.get(k)) for k in fields})
    return sio.getvalue()


def report_csv(data: dict) -> str:
    fields = list(FIELDS) + ["age_hours", "latest_captured_at", "latest_age_hours", "snapshots"] + [m for m in LABELS if m not in FIELDS]
    rows = []
    for row in data["posts"]:
        record = dict(row)
        for metric, prefix in [("growth_views", "views"), ("growth_follows", "follows")]:
            g = row[metric]
            record.update({f"{prefix}_latest_{key}": g[key] for key in ("current", "rate", "interval_count", "observed_hours", "forecast_hours", "low", "base", "high", "note")})
        record["signals"] = "; ".join(row["signals"])
        rows.append(record)
    for prefix in ("views", "follows"):
        fields.extend(f"{prefix}_latest_{key}" for key in ("current", "rate", "interval_count", "observed_hours", "forecast_hours", "low", "base", "high", "note"))
    fields.append("signals")
    return csv_rows(rows, fields)


def history_csv(data: dict) -> str:
    fields = list(FIELDS) + ["age_hours", "selected_for_post", "interval_from", "interval_hours"]
    fields.extend(m for m in LABELS if m not in FIELDS and m != "views_per_hour")
    fields.extend(f + "_delta" for f in COUNTS)
    fields.extend(("views_interval_rate", "follows_interval_rate", "correction_metrics"))
    return csv_rows(data.get("history", []), fields)


def segment_html(segments: list[dict]) -> str:
    parts = ['<h2>Creator segments</h2><p class="muted">Compare stable manual series, formats, hooks and calls to action within each platform. These are observational associations, not causes.</p>']
    if not segments:
        parts.append('<div class="notice">No labels in the selected sample. Add series, format, hook or cta to your snapshot rows.</div>')
    for item in segments:
        parts.append(f'<section class="section-panel"><h3>{esc(item["platform"])} / {esc(item["dimension"])}</h3><p class="muted">Labeled {item["labeled_posts"]} / {item["total_posts"]} posts. Unlabeled posts remain visible.</p>')
        rows = []
        for label in item["labels"]:
            for name in ("views", "follows_per_1k_reach", "follows_per_1k_views", "shares_per_1k_views", "mean_watch_percent", "skip_percent", "completion_percent"):
                st = label["metrics"][name]
                rows.append('<tr>'+cell(label["label"] or "(unlabeled)")+cell(LABELS[name])+cell(label["posts"])+cell(st["n"])+cell(st["median"])+cell(st["p25"])+cell(st["p75"])+cell(label["age_min"])+cell(label["age_max"])+'</tr>')
        parts.append(section_table([("Label",False),("Metric",False),("Posts",True),("Valid n",True),("Median",True),("P25",True),("P75",True),("Min age",True),("Max age",True)], rows))
        parts.append('</section>')
    return "".join(parts)


def timeline_html(track: dict) -> str:
    parts = ['<h2>Fixed-cohort trajectories</h2>']
    if not track.get("checkpoints_hours", []):
        parts.append('<div class="notice">No checkpoint trajectory requested. Use --timeline-hours 8,24,48 or set checkpoints in Studio.</div>')
        return "".join(parts)
    parts.append('<p>'+esc(track["note"])+'</p><p class="muted">'+esc(track["scope_note"])+'</p>')
    checkpoints = track["checkpoints_hours"]
    labels = [(fmt(x)+"h", True) for x in checkpoints]
    rows = []
    coverage = []
    for group in track["groups"]:
        name = group["platform"] + (" / "+group["experiment"]+" / "+group["variant"] if group["experiment"] else " / all posts")
        values = group["checkpoint_rows"]
        coverage.append('<tr>'+cell(name)+cell(group["posts_total"])+cell(group["complete_posts"])+cell(group["reused_snapshot_posts"])+
                        ''.join(cell(v["observed_posts"], fmt(v["observed_posts"]) + '<br><small>actual '+fmt(v["actual_age_min"])+'–'+fmt(v["actual_age_max"])+'h*</small>') for v in values)+'</tr>')
        for metric in ("views", "reach", "follows", "follows_per_1k_reach", "follows_per_1k_views", "shares_per_1k_views", "mean_watch_percent", "skip_percent", "completion_percent"):
            st = [v["metrics"][metric] for v in values]
            rows.append('<tr>'+cell(name)+cell(LABELS[metric])+cell(st[0]["n"])+''.join(cell(x["median"], fmt(x["median"])+'<br><small>IQR '+fmt(x["p25"])+'–'+fmt(x["p75"])+'</small>') for x in st)+'</tr>')
    parts.append('<h3>Coverage</h3>'+section_table([("Group",False),("Total posts",True),("Complete posts",True),("Reused observation excluded",True)]+labels, coverage))
    parts.append('<p class="muted">Checkpoint columns show how many posts had an eligible observed snapshot. *Actual age range is for complete posts only.</p>')
    parts.append('<h3>Comparable medians at measured ages</h3>'+section_table([("Group",False),("Metric",False),("Fixed valid n",True)]+labels,rows))
    return "".join(parts)


def history_html(rows: list[dict]) -> str:
    total = len(rows)
    latest = sorted(rows,key=lambda r:(datetime.fromisoformat(r["captured_at"].replace("Z","+00:00")),r["platform"],r["post_id"]),reverse=True)[:100]
    parts = [f'<h2>Snapshot history</h2><p class="muted">Showing the latest {len(latest)} of {total} observations from all valid inputs (including main-report exclusions). Full history and all adjacent deltas are in history.csv and report.json. Negative deltas can indicate platform corrections; no interpolation.</p>']
    table = []
    for r in latest:
        name = r["title"] or r["post_id"]
        table.append('<tr>'+cell(name,esc(name)+'<br><small>'+esc(r["platform"]+"/ "+r["post_id"])+'</small>')+
                     cell(r["captured_at"])+cell(r["age_hours"])+cell(r["interval_hours"])+cell(r["views"])+
                     cell(r["views_delta"])+cell(r["views_interval_rate"])+cell(r["follows"])+cell(r["follows_delta"])+
                     cell(r["follows_interval_rate"])+cell(r["correction_metrics"] or "—")+
                     cell("yes" if r["selected_for_post"] else "no")+'</tr>')
    parts.append(section_table([("Post",False),("Captured UTC",False),("Age (h)",True),("Interval (h)",True),
                                ("Views",True),("Views Δ",True),("Views Δ/h",True),("Follows",True),("Follows Δ",True),
                                ("Follows Δ/h",True),("Decreased counters",False),("Selected",False)],table))
    return "".join(parts)


def html_report(data: dict, notices: list[str]) -> str:
    settings, counts, posts = data["settings"], data["counts"], data["posts"]
    sha = base64.b64encode(hashlib.sha256(JS.encode()).digest()).decode()
    parts = ['<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">',
             f'<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; script-src \'sha256-{sha}\'; base-uri \'none\'; form-action \'none\'">',
             '<title>ReelSignal — Local video analytics</title><style>'+CSS+'</style></head><body><main>',
             '<header><div class="eyebrow">Offline creator analytics / v0.2.0</div><h1>ReelSignal</h1>',
             '<p>Measured snapshots. Honest comparisons. No external trackers.</p>']
    mode = "Latest available snapshot per post" if settings["age_hours"] is None else f'Age {fmt(settings["age_hours"])}h ± {fmt(settings["tolerance_hours"])}h'
    for title in [mode, f'Growth window {fmt(settings["window_hours"])}h', f'Scenario horizon {fmt(settings["forecast_hours"])}h']:
        parts.append('<span class="chip">'+esc(title)+'</span>')
    parts.append('</header><div class="cards">')
    for k,t in [("snapshots","Valid snapshots"),("posts_total","Unique post keys"),("selected","Selected posts"),("excluded","Excluded posts")]:
        parts.append(f'<div class="card"><small>{esc(t)}</small><strong>{fmt(counts[k])}</strong></div>')
    parts.append('</div>')
    if settings["age_hours"] is None:
        parts.append('<div class="notice"><b>Comparability warning:</b> the selected posts may differ in age. Use age matching before interpreting rankings.</div>')
    if not posts:
        parts.append('<div class="notice">No posts satisfy the selected filters. Check exclusions below.</div>')
    for platform, cohort in data["cohorts"].items():
        sample = [r for r in posts if r["platform"] == platform]
        parts.append(f'<section class="section-panel"><div class="eyebrow">{esc(platform)}</div><h3>{fmt(cohort["posts"])} selected posts</h3><p class="muted">Observed ages: {fmt(cohort["age_min"])}–{fmt(cohort["age_max"])}h. Median, with valid-post coverage.</p><div class="cards">')
        for metric in ("views","follows_per_1k_reach","shares_per_1k_views","mean_watch_percent"):
            st = cohort["metric_stats"][metric]
            parts.append(f'<div class="card"><small>{esc(LABELS[metric])}</small><strong>{fmt(st["median"])}</strong><small>n={st["n"]} / {cohort["posts"]} · IQR {fmt(st["p25"])}–{fmt(st["p75"])}</small></div>')
        parts.append('</div>')
        for metric in ("views", "follows_per_1k_reach"):
            leaders = sorted((r for r in sample if r[metric] is not None), key=lambda r:r[metric], reverse=True)[:5]
            if leaders:
                parts.append(f'<h3>Top by {esc(LABELS[metric])}</h3>')
                maxv = max(r[metric] for r in leaders)
                for r in leaders:
                    name = r["title"] or r["post_id"]
                    width = 0 if maxv <= 0 else r[metric]/maxv*100
                    parts.append(f'<div class="barrow"><span class="label" title="{esc(name)}">{esc(name)}</span><div class="bartrack" aria-hidden="true"><div class="bar" style="width:{width:.2f}%"></div></div><span class="num">{fmt(r[metric])}</span></div>')
        parts.append('</section>')
    parts.append('<h2>Post comparison</h2><p class="muted">Click a column to sort. Blank cells are unavailable, not zero.</p><div class="controls"><label>Search <input id="post-search" type="search" placeholder="Post title or ID"></label><label>Platform <select id="platform-filter"><option value="">All platforms</option>')
    for p in data["cohorts"]:
        parts.append(f'<option value="{esc(p)}">{esc(p)}</option>')
    parts.append(f'</select></label><span class="toolbar-note"><span id="visible-count">{len(posts)}</span> visible</span></div>')
    labels_shown = [d for d in DIMENSIONS if any(r.get(d) for r in posts)]
    headers = [("Post",False), ("Platform",False), ("Age (h)",True)] + [(d.title(),False) for d in labels_shown] + [(LABELS[m],True) for m in KEY_METRICS] + [("Observed cohort signals",False)]
    rows = []
    for r in posts:
        name = r["title"] or r["post_id"]
        signals = "<br>".join(esc(s) for s in r["signals"]) or "—"
        rows.append(f'<tr data-platform="{esc(r["platform"])}">'+cell(name,esc(name)+'<br><small>'+esc(r["post_id"])+'</small>')+cell(r["platform"])+cell(r["age_hours"])+
                    ''.join(cell(r.get(d) or None) for d in labels_shown)+''.join(cell(r[m]) for m in KEY_METRICS)+cell("; ".join(r["signals"]),f'<span class="signal">{signals}</span>')+'</tr>')
    parts.append(section_table(headers,rows,"post-table"))
    parts.append(segment_html(data.get("segments", [])))
    parts.append('<h2>Recent growth and pace scenarios</h2><p class="muted">Uses the latest observed counter history, not age-selected values. Low/base/high are observed recent rates extended linearly, not statistical bounds. No promise of a second distribution wave.</p>')
    rows=[]
    for r in posts:
        name = r["title"] or r["post_id"]
        for metric, key in [("Views","growth_views"),("Follows","growth_follows")]:
            g=r[key]
            if g["current"] is None and g["rate"] is None:
                continue
            rows.append('<tr>'+cell(name,esc(name)+'<br><small>'+esc(r["platform"])+' / '+esc(r["post_id"])+'</small>')+cell(metric)+cell(r["latest_age_hours"])+cell(g["current"])+cell(g["rate"])+
                        cell(g["interval_count"])+cell(g["observed_hours"])+cell(g["low"])+cell(g["base"])+cell(g["high"])+cell(g["note"])+'</tr>')
    parts.append(section_table([("Post",False),("Counter",False),("Latest age (h)",True),("Latest count",True),("Pace / h",True),("Intervals",True),("Observed h",True),("Low",True),("Base",True),("High",True),("Interpretation",False)],rows))
    parts.append('<h2>Experiments</h2><p class="muted">Compare separate posts in manually assigned variants. These are descriptive differences, not causal estimates.</p>')
    if not data["experiments"]:
        parts.append('<div class="notice">No experiment assignments provided. Add experiment and variant to each snapshot.</div>')
    for g in data["experiments"]:
        parts.append(f'<section class="section-panel"><h3>{esc(g["platform"])} / {esc(g["experiment"])}</h3><p>{esc(g["note"])}</p>')
        rows=[]
        for variant,v in g["groups"].items():
            for m,s in v["metrics"].items():
                rows.append('<tr>'+cell(variant)+cell(LABELS[m])+cell(v["posts"])+cell(s["n"])+cell(s["median"])+cell(s["p25"])+cell(s["p75"])+cell(v["age_min"])+cell(v["age_max"])+'</tr>')
        parts.append(section_table([("Variant",False),("Metric",False),("Posts",True),("Valid n",True),("Median",True),("P25",True),("P75",True),("Min age",True),("Max age",True)],rows))
        if g["differences"]:
            rows=[]
            for d in g["differences"]:
                rows.append('<tr>'+cell(LABELS[d["metric"]])+cell(d["baseline"])+cell(d["comparison"])+cell(d["difference"])+cell(d["relative_percent"])+cell(d["n_baseline"])+cell(d["n_comparison"])+'</tr>')
            parts.append('<p>Treatment minus baseline medians:</p>'+section_table([("Metric",False),("Baseline",False),("Comparison",False),("Delta",True),("Relative Δ %",True),("Baseline n",True),("Comparison n",True)],rows))
        parts.append('</section>')
    parts.append(timeline_html(data.get("timeline", {})))
    parts.append(history_html(data.get("history", [])))
    parts.append(f'<h2>Exclusions & data quality</h2><details open><summary>{len(data["excluded"])} excluded posts / {len(data["quality"])+len(notices)} notices</summary><ul>')
    for x in data["excluded"]:
        parts.append(f'<li>{esc(x["platform"])} / {esc(x["post_id"])}: {esc(x["reason"])}</li>')
    for notice in data["quality"]+notices:
        parts.append('<li>'+esc(notice)+'</li>')
    if not data["excluded"] and not data["quality"] and not notices:
        parts.append('<li>No exclusion or validation notices.</li>')
    parts.append('</ul></details><h2>How to read this</h2><ul>')
    parts.extend('<li>'+esc(n)+'</li>' for n in data["notes"])
    parts.append('<li>Imported data can be incomplete or revised by a platform. Verify surprising metrics against the source before acting.</li></ul>')
    parts.append('<footer class="muted">ReelSignal 0.2.0 · local file report · not affiliated with any platform.</footer></main><script>'+JS+'</script></body></html>')
    return ''.join(parts)
