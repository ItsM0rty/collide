"""Rebuild fixtures/ from the official public sources.

PDFs are downloaded to a temporary folder and never copied into the repo. Only
text matching the ALLOW patterns below is saved, because W-2, W-15 and survey
files carry the names and phone numbers of the people who filed them.

Needs: pip install pymupdf, plus curl and about 60 MB of downloads.
"""
import csv, hashlib, io, json, re, struct, subprocess, sys, tempfile, zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "fixtures"
W2 = "https://webapps.rrc.texas.gov/CMPL/viewPdfReportFormAction.do?method=cmplW2FormPdf&packetSummaryId={}"
IMG = "https://webapps.rrc.state.tx.us/dpimages/r/{}"
FF = "https://www.fracfocusdata.org/digitaldownload/FracFocusCSV.zip"
SAND = "14808-60-7"  # CAS number for crystalline silica (quartz)

WELLS = {
    "dark-helmet-a-1dn": {"name": "Dark Helmet A 1DN", "api": "42115340210000", "w2": 356308, "survey": 8888980},
    "dark-helmet-b-2dn": {"name": "Dark Helmet B 2DN", "api": "42115340220000", "w2": 356309, "survey": 8938198},
    "dark-helmet-c-3dn": {"name": "Dark Helmet C 3DN", "api": "42115340230000", "w2": 356311, "survey": 8938250},
    "moonshine-5wb": {"name": "Moonshine 37 25 E 5WB", "api": "42317442880000", "w2": 300631},
    "silvertip-63h": {"name": "Silvertip 76-9 Unit F 63H", "api": "42301373150000", "w2": 353588, "w15": 9352295},
}

# Whole-match patterns only. Never widen one to "the rest of the line".
ALLOW = {
    "w2": [
        r"API +42-\d{3}-\d{5}",
        r"Well No\.: \w+",
        r"Total depth TVD +\d+ +Total depth MD +\d+",
        r"Elevation +\d+ GL",
        r"Casing +Hole +Setting +Multi - +Multi - +Cement +Cement +Slurry +Top of",
        r"Size +Size +Depth +Stage Tool +Stage Shoe +Class +Amoun +Volume +Cement",
        r"\d Conventional Production [\d /]+ +C +\d+ +[\d.]+ +\d+",
        r"PRODUCING/INJECTION/DISPOSAL INTERVAL(?! :)",
        r"Open hole\? +From \(ft\.\) +To \(ft\.\)",
        r"\d +Fracture +[A-Z ]*FR[A]?C ?FOCUS[A-Z ]* \d+ +\d+",
        r"take points: \d+-\d+",
    ],
    "survey": [
        r"API: 42-\d{3}-\d{5}",
        r"Depth Ref: Rotary Table",
        r"RKB Height: \d+",
        r"Survey +MD +Inc +Azimuth +TVD",
        r"LAST_ROW",
    ],
    "w15": [
        r"API No\.: \d{3}-\d{5}",
        r'Size of casing in O\.D\. \(in\.\): [\d/-]+"',
        r"Casing weight \(lbs/ft\) and grade: \d+# [A-Z]+-\d+",
        r"Setting depth shoe \(ft\.\):",
        r"surface casing, explain in Remarks\. \d+'",
        r"Cementing date: [\d/]+",
    ],
}
SURVEY_ROW = r"^ *\d+ +\d+\.\d\d +\d+\.\d\d +\d+\.\d\d +\d+\.\d\d"


def curl(url, dest, *args):
    subprocess.run(["curl", "-sSLf", "--retry", "2", "-m", "120", "-A", "Mozilla/5.0", *args, "-o", str(dest), url], check=True)
    return dest


def excerpt(pdf, kind):
    pages = {}
    count = len(pymupdf.open(pdf))
    for n in range(1, count + 1):
        text = subprocess.run(["pdftotext", "-layout", "-f", str(n), "-l", str(n), str(pdf), "-"], capture_output=True, check=True).stdout.decode("utf8", "ignore")
        hits = [m.group(0) for p in ALLOW[kind] for m in re.finditer(p, text)]
        if kind == "survey" and n == count:
            hits.append(re.findall(SURVEY_ROW, text, re.M)[-1])
        if hits:
            pages[str(n)] = [re.sub(r"\s+", " ", h).strip() for h in dict.fromkeys(hits)]
    return pages


def crop(pdf, page, needle, name, above=14, below=16):
    """Save a picture of the cited row, limited to the row itself."""
    p = pymupdf.open(pdf)[page - 1]
    hit = p.search_for(needle)[-1]
    clip = pymupdf.Rect(p.rect.x0 + 6, hit.y0 - above, p.rect.x1 - 6, hit.y1 + below)
    p.draw_rect(pymupdf.Rect(clip.x0 + 4, hit.y0 - 3, clip.x1 - 4, hit.y1 + 3), color=(0.85, 0.35, 0), width=1)
    p.get_pixmap(dpi=170, clip=clip).save(OUT / "crops" / f"{name}.png")


def zip_index():
    head = subprocess.run(["curl", "-sSI", "-A", "Mozilla/5.0", FF], capture_output=True, text=True, check=True).stdout
    size = int(re.search(r"(?i)content-length: (\d+)", head).group(1))
    with tempfile.TemporaryDirectory() as t:
        tail = curl(FF, Path(t) / "tail", "-r", f"{size - 65536}-{size - 1}").read_bytes()
    index, i = {}, 0
    while (i := tail.find(b"PK\x01\x02", i)) >= 0:
        n = struct.unpack("<H", tail[i + 28:i + 30])[0]
        index[tail[i + 46:i + 46 + n].decode()] = (struct.unpack("<I", tail[i + 20:i + 24])[0], struct.unpack("<I", tail[i + 42:i + 46])[0])
        i += 46
    return index


def zip_member(entry, tmp):
    """Range-read one member instead of downloading the whole 446 MB archive."""
    size, offset = entry
    raw = curl(FF, Path(tmp) / f"ff-{offset}", "-r", f"{offset}-{offset + size + 400}").read_bytes()
    n, extra = struct.unpack("<HH", raw[26:30])
    return zlib.decompress(raw[30 + n + extra:30 + n + extra + size], -15).decode("utf-8-sig", "replace")


def main():
    OUT.joinpath("crops").mkdir(parents=True, exist_ok=True)
    index = zip_index()
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(4) as pool:
        jobs = {}
        for slug, w in WELLS.items():
            for kind, url in (("w2", W2), ("survey", IMG), ("w15", IMG)):
                if kind in w:
                    jobs[slug, kind] = (url.format(w[kind]), pool.submit(curl, url.format(w[kind]), Path(tmp) / f"{slug}-{kind}.pdf"))
        names = ["DisclosureList_1.csv", "readme csv.txt", "FracFocusRegistry_13.csv", "FracFocusRegistry_15.csv"]
        members = dict(zip(names, pool.map(lambda n: zip_member(index[n], tmp), names)))

        dictionary = {}
        for col in ("TVD", "TotalBaseWaterVolume", "MassIngredient"):
            m = re.search(rf"^{col} - (.+?)\r?\n\r?\n", members["readme csv.txt"], re.M | re.S)
            dictionary[col] = re.sub(r"\s+", " ", f"{col} - {m.group(1)}")

        rows = {r["APINumber"]: r for r in csv.DictReader(io.StringIO(members["DisclosureList_1.csv"]))}
        sand, lease = {}, {}
        for n in names[2:]:
            for r in csv.DictReader(io.StringIO(members[n])):
                if r["CASNumber"].strip() == SAND and r["MassIngredient"]:
                    api = r["APINumber"]
                    sand[api] = max(sand.get(api, 0), float(r["MassIngredient"]))
                    if r["WellName"].startswith("MOONSHINE") and " 37 25 " in r["WellName"].replace("  ", " ") and api.endswith("0000"):
                        lease[api] = (" ".join(r["WellName"].split()), float(r["TotalBaseWaterVolume"]))

        for slug, w in WELLS.items():
            docs = []
            for kind, title in (("w2", "RRC Form W-2"), ("survey", "RRC directional survey (MWD)"), ("w15", "RRC Form W-15")):
                if (slug, kind) in jobs:
                    url, job = jobs[slug, kind]
                    pdf = job.result()
                    docs.append({"id": kind, "title": title, "url": url, "sha256": hashlib.sha256(pdf.read_bytes()).hexdigest(), "pages": excerpt(pdf, kind)})
            r = rows[w["api"]]
            docs.append({
                "id": "fracfocus", "title": "FracFocus CSV download", "url": "https://fracfocus.org/data-download",
                "record": r["DisclosureId"],
                "pages": {
                    "DisclosureList": [f"{c}: {r[c]}" for c in ("APINumber", "TVD", "TotalBaseWaterVolume")],
                    "FracFocusRegistry": [f"CASNumber: {SAND} MassIngredient: {sand[w['api']]:.0f}"],
                    "readme": list(dictionary.values()),
                },
            })
            (OUT / f"{slug}.json").write_text(json.dumps({"slug": slug, "name": w["name"], "api": w["api"], "docs": docs}, indent=2) + "\n", encoding="utf8")
            pdf = jobs[slug, "w2"][1].result()
            crop(pdf, 1, "Total depth TVD", f"{slug}-w2-tvd")
            if "survey" in w:
                last = docs[1]["pages"][max(docs[1]["pages"], key=int)][-1].split()
                crop(jobs[slug, "survey"][1].result(), int(max(docs[1]["pages"], key=int)), last[1], f"{slug}-survey", above=40, below=6)
            if slug == "moonshine-5wb":
                crop(pdf, 4, "take points", f"{slug}-interval", above=4, below=5)

        with open(OUT / "moonshine_lease.csv", "w", newline="", encoding="utf8") as f:
            out = csv.writer(f)
            out.writerow(["APINumber", "WellName", "TotalBaseWaterVolume", "MassIngredient_14808-60-7"])
            for api, (name, gallons) in sorted(lease.items()):
                out.writerow([api, name, gallons, sand[api]])


if __name__ == "__main__":
    sys.exit(main())
