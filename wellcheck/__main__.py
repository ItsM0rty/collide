"""python -m wellcheck record | replay | report"""
import argparse
import json
from pathlib import Path

from . import checks, extract, report
from .verify import verify


def review(recording):
    out = []
    for well in extract.load_wells():
        facts, rejected = verify(extract.parse_facts(recording[well["slug"]]["raw"]), well)
        out.append({"well": well, "facts": facts, "rejected": rejected, **checks.run(facts, well)})
    return out


def main():
    p = argparse.ArgumentParser(prog="wellcheck")
    p.add_argument("command", choices=["record", "replay", "report"])
    p.add_argument("--prompt", default="prompts/extract.md")
    p.add_argument("--recording", default="evals/recorded.jsonl")
    p.add_argument("--model", default="haiku")
    p.add_argument("--out")
    a = p.parse_args()

    if a.command == "record":
        extract.record(a.prompt, a.recording, a.model)
        return
    recording = extract.read_recording(a.recording)
    if old := extract.stale(recording, a.prompt):
        raise SystemExit(f"Prompt or fixtures changed since these were recorded: {', '.join(old)}. Run: python -m wellcheck record")
    results = review(recording)

    if a.command == "report":
        out = Path(a.out or "report.html")
        out.write_text(report.render(results), encoding="utf8")
        print(f"wrote {out}")
        return
    out = Path(a.out or "evals/replay.jsonl")
    with open(out, "w", encoding="utf8", newline="\n") as f:
        for r in results:
            summary = {"findings": [x["kind"] for x in r["findings"]], "passed": r["passed"], "not_run": [x["check"] for x in r["not_run"]]}
            f.write(json.dumps({"case": r["well"]["slug"], "output": json.dumps(summary)}) + "\n")
            print(f"{r['well']['slug']:20} findings={summary['findings']} passed={summary['passed']} not_run={summary['not_run']} rejected={len(r['rejected'])}")


if __name__ == "__main__":
    main()
