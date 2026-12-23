"""Compare verified facts. Plain arithmetic, no model.

Findings say that public records disagree. They do not say who is wrong or why.
"""
GAL_PER_BBL = 42

# Kelly bushing against ground level explains a few tens of feet (26 ft on the
# Dark Helmet wells), so anything past 100 ft is not a datum difference.
DEPTH_TOLERANCE_FT = 100
SHOE_TOLERANCE_FT = 10

# Wide on purpose. Horizontal wells sampled for this demo ran about 1,500 to
# 2,650 gal/ft, and the neighbouring Moonshine wells about 1 lb of sand per gal.
GAL_PER_FT = (300, 8000)
LB_PER_GAL = (0.1, 8)


def within(x, bounds):
    return bounds[0] <= x <= bounds[1]


def depth(f):
    records = [f[k] for k in ("w2_tvd", "survey_tvd", "fracfocus_tvd") if k in f]
    gap = max(r["value"] for r in records) - min(r["value"] for r in records)
    if gap <= DEPTH_TOLERANCE_FT:
        return None
    return {"kind": "tvd_disagreement", "headline": f"Public filings disagree on true vertical depth by {gap:,.0f} ft",
            "metrics": {"gap_ft": round(gap)}, "cites": records}


def volume(f):
    water, sand = f["water_volume"], f["sand_mass"]["value"]
    feet = f["interval_bottom"]["value"] - f["interval_top"]["value"]
    gallons = water["value"] * (GAL_PER_BBL if water["unit"] == "bbl" else 1)
    per_ft, loading = gallons / feet, sand / gallons
    if within(per_ft, GAL_PER_FT) and within(loading, LB_PER_GAL):
        return None
    metrics = {"interval_ft": round(feet), "gal_per_ft": round(per_ft), "sand_lb_per_gal": round(loading, 1)}
    kind, headline = "volume_out_of_range", "Reported water volume does not fit the reported sand and interval"
    if water["unit"] == "gal" and within(per_ft * GAL_PER_BBL, GAL_PER_FT) and within(loading / GAL_PER_BBL, LB_PER_GAL):
        kind, headline = "possible_barrels_as_gallons", "Water volume fits barrels better than the gallons it is filed in"
        metrics |= {"if_barrels_gal_per_ft": round(per_ft * GAL_PER_BBL), "if_barrels_sand_lb_per_gal": round(loading / GAL_PER_BBL, 2)}
    return {"kind": kind, "headline": headline, "metrics": metrics,
            "cites": [water, f["sand_mass"], f["interval_top"], f["interval_bottom"]]}


def casing(f):
    a, b = f["w2_casing_shoe"], f["w15_casing_shoe"]
    gap = abs(a["value"] - b["value"])
    if gap <= SHOE_TOLERANCE_FT:
        return None
    return {"kind": "casing_shoe_disagreement", "headline": f"Public filings disagree on production casing depth by {gap:,.0f} ft",
            "metrics": {"gap_ft": round(gap)}, "cites": [a, b]}


def needs(well):
    """Which facts each check needs, given the documents this well has."""
    docs = {d["id"] for d in well["docs"]}
    checks = {
        "depth": (depth, ["w2_tvd", "fracfocus_tvd"] + (["survey_tvd"] if "survey" in docs else [])),
        "volume": (volume, ["water_volume", "sand_mass", "interval_top", "interval_bottom"]),
    }
    if "w15" in docs:
        checks["casing"] = (casing, ["w2_casing_shoe", "w15_casing_shoe"])
    return checks


def run(facts, well):
    """A check that lacks a verified fact is reported as not run, never as clean."""
    findings, passed, not_run = [], [], []
    for name, (check, fields) in needs(well).items():
        missing = [k for k in fields if k not in facts]
        if name == "volume" and not missing:
            if facts["water_volume"]["unit"] not in ("gal", "bbl") or facts["water_volume"]["value"] <= 0:
                missing.append("water_volume unit or value")
            if facts["interval_bottom"]["value"] <= facts["interval_top"]["value"]:
                missing.append("interval length")
        if missing:
            not_run.append({"check": name, "missing": missing})
        elif finding := check(facts):
            findings.append(finding)
        else:
            passed.append(name)
    return {"findings": findings, "passed": passed, "not_run": not_run}
