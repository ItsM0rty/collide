"""One self-contained HTML page: each finding beside the filing lines it cites."""
import base64
import csv
from html import escape

from .extract import FIXTURES

FIELD_NAMES = {
    "w2_tvd": ("Form W-2", "Total depth TVD"),
    "survey_tvd": ("Directional survey", "TVD, last row"),
    "fracfocus_tvd": ("FracFocus", "TVD"),
    "water_volume": ("FracFocus", "TotalBaseWaterVolume"),
    "sand_mass": ("FracFocus", "MassIngredient"),
    "interval_top": ("Form W-2", "Interval top"),
    "interval_bottom": ("Form W-2", "Interval bottom"),
    "w2_casing_shoe": ("Form W-2", "Setting depth"),
    "w15_casing_shoe": ("Form W-15", "Setting depth shoe"),
}

CSS = """
:root{--ink:#1b1f1d;--soft:#5b645f;--line:#d9ddd8;--paper:#fff;--ground:#f3f4f1;--flag:#b4480f;--ok:#2f6b4f}
*{box-sizing:border-box}
body{margin:0;background:var(--ground);color:var(--ink);font:16px/1.5 "Segoe UI",system-ui,sans-serif}
main{max-width:1060px;margin:0 auto;padding:40px 24px 64px}
h1{font-size:30px;line-height:1.2;margin:0 0 8px;letter-spacing:-.01em}
.lead{color:var(--soft);margin:0 0 32px;max-width:66ch}
section{background:var(--paper);border:1px solid var(--line);border-radius:6px;padding:24px;margin:0 0 20px}
.well{color:var(--soft);margin:0 0 2px;font-size:14px}
h2{font-size:21px;line-height:1.3;margin:0 0 16px}
table{border-collapse:collapse;width:100%;font-size:15px}
th{font-weight:600;color:var(--soft);font-size:13px;text-align:left}
th,td{padding:8px 12px 8px 0;border-bottom:1px solid var(--line);vertical-align:top}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
td.n{font-weight:600}
code{font:13px/1.45 Consolas,ui-monospace,monospace;overflow-wrap:anywhere}
a{color:#1d5a86}
.scroll{overflow-x:auto}
figure{margin:18px 0 0}
figure img{display:block;width:100%;height:auto;border:1px solid var(--line)}
figcaption,.note{color:var(--soft);font-size:14px;margin:6px 0 0;max-width:75ch}
.sum{font-size:17px;margin:0 0 16px;max-width:70ch}
.bars{display:grid;grid-template-columns:auto 1fr auto;gap:5px 12px;align-items:center;margin:20px 0 0;font-size:14px}
.bars i{display:block;height:14px;background:#a9b3ad;border-radius:2px;min-width:2px}
.bars .hit i{background:var(--flag)}
.bars .hit{color:var(--flag);font-weight:600}
.bars>div{display:contents}
.bars span:last-child{text-align:right;font-variant-numeric:tabular-nums}
.quiet{color:var(--ok);font-weight:600}
"""


def image(name, alt, caption):
    path = FIXTURES / "crops" / f"{name}.png"
    if not path.exists():
        return ""
    data = base64.b64encode(path.read_bytes()).decode()
    return f'<figure><img alt="{escape(alt)}" src="data:image/png;base64,{data}"><figcaption>{escape(caption)}</figcaption></figure>'


def cite_rows(cites, well):
    docs = {d["id"]: d for d in well["docs"]}
    rows = []
    for c in cites:
        doc, (source, column) = docs[c["doc"]], FIELD_NAMES[c["field"]]
        where = f"page {c['page']}" if str(c["page"]).isdigit() else f"{c['page']} table, record {doc['record'][:8]}"
        rows.append(f'<tr><td>{source}<br><a href="{escape(doc["url"])}">{escape(where)}</a></td><td>{column}</td>'
                    f'<td class="n">{c["value"]:,.10g} {escape(c["unit"] or "")}</td><td><code>{escape(c["quote"])}</code></td></tr>')
    return ('<div class="scroll"><table><thead><tr><th>Source</th><th>Field as filed</th><th class="n">Value</th>'
            f'<th>Quoted line</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>')


def lease_bars(api):
    with open(FIXTURES / "moonshine_lease.csv", encoding="utf8") as f:
        rows = [(r["APINumber"], r["WellName"].split("37 25 ")[1].split("MARTIN")[0].strip(),
                 float(r["MassIngredient_14808-60-7"]) / float(r["TotalBaseWaterVolume"])) for r in csv.DictReader(f)]
    top = max(r[2] for r in rows)
    bars = "".join(f'<div class="{"hit" if x > 8 else ""}"><span>{escape(n)}{" (this well)" if a == api else ""}</span>'
                   f'<i style="width:{x / top * 100:.1f}%"></i><span>{x:.1f}</span></div>' for a, n, x in rows)
    high = sum(r[2] > 8 for r in rows)
    return (f'<p class="note" style="margin-top:22px">Pounds of sand per gallon of water, using the numbers as filed for all {len(rows)} Moonshine 37 25 wells. '
            f'{high} are around 40 lb per gallon.</p><div class="bars" style="margin-top:10px">{bars}</div>')


def finding(f, well):
    m, slug = f["metrics"], well["slug"]
    headline = f["headline"]
    if f["kind"] == "tvd_disagreement":
        headline = f"The records differ by {m['gap_ft']:,} ft on how far down the well goes"
        body = ("<p class=\"sum\">The Texas well report and the survey agree to within a foot. "
                "FracFocus gives a different number. All three report the depth straight down (true vertical depth).</p>"
                if any(c["field"] == "survey_tvd" for c in f["cites"]) else "")
        body += cite_rows(f["cites"], well)
        body += image(f"{slug}-w2-tvd", "W-2 row showing total depth TVD and total depth MD", "Form W-2, page 1. TVD and MD are separate boxes.")
        body += image(f"{slug}-survey", "Last rows of the directional survey", "Survey, last page. Columns: survey, MD, inclination, azimuth, TVD. The final row is marked PTB (projected to bit).")
        body += ('<p class="note">FracFocus defines TVD as usually the current or final depth, measured from the kelly bushing. The rig floor is 26 ft '
                 "above ground here, so the reference point does not explain the gap. The filings do not show where the FracFocus figure came from.</p>")
    elif f["kind"] == "possible_barrels_as_gallons":
        headline = "Moonshine’s water volume is worth a second look"
        body = (f'<p class="sum">The numbers on file add up to {m["sand_lb_per_gal"]:g} pounds of sand for every gallon of water. '
                "Most other Moonshine wells are around one pound per gallon. "
                f'If you read the water figure as barrels, it comes out to {m["if_barrels_sand_lb_per_gal"]:g} pounds per gallon.</p>')
        body += lease_bars(well["api"]) + cite_rows(f["cites"], well)
        body += image(f"{slug}-interval", "RRC staff comment listing take points 9517 to 22084", "Form W-2, page 4. RRC staff list the same interval as take points.")
        body += ('<p class="note">FracFocus defines this field in gallons, and the water weight on the same filing also lines up with about 640,000 gallons. '
                 f'If the figure was in barrels, it would be {m["if_barrels_gal_per_ft"]:,} gallons per foot over the {m["interval_ft"]:,} ft that was fractured. '
                 "I’d confirm the unit before using this number.</p>")
    else:
        body = cite_rows(f["cites"], well)
    return f'<section><p class="well">{escape(well["name"])}, API {well["api"][:10]}</p><h2>{escape(headline)}</h2>{body}</section>'


def render(results):
    order = {"possible_barrels_as_gallons": 0}
    found = sorted(((f, r["well"]) for r in results for f in r["findings"]), key=lambda x: order.get(x[0]["kind"], 1))
    clean = [r for r in results if not r["findings"]]
    parts = [finding(f, w) for f, w in found]
    for r in clean:
        if r["not_run"]:
            gaps = "; ".join(f"{escape(n['check'])} (missing {escape(', '.join(n['missing']))})" for n in r["not_run"])
            parts.append(f'<section><p class="well">{escape(r["well"]["name"])}</p><h2>Not fully checked</h2><p>{gaps}</p></section>')
        else:
            facts = r["facts"]
            shown = [facts[k] for k in ("w2_tvd", "fracfocus_tvd", "w2_casing_shoe", "w15_casing_shoe") if k in facts]
            parts.append(f'<section><p class="well">{escape(r["well"]["name"])}, API {r["well"]["api"][:10]}</p><h2 class="quiet">Filings agree</h2>'
                         f'<p class="sum">All checks passed ({escape(", ".join(r["passed"]))}).</p>{cite_rows(shown, r["well"])}</section>')
    return (f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Well filing check</title>'
            f"<style>{CSS}</style><main><h1>{len(found)} places where public well filings disagree</h1>"
            f'<p class="lead">I checked public records for {len(results)} Texas wells to see whether they tell the same story. '
            f"If the numbers differ, you can see them side by side and open the page or record each came from.</p>{''.join(parts)}</main></html>")
