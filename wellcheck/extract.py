"""Ask a model for facts and save its raw answers, so CI can replay them without a key.

Uses the Claude Code CLI because that needs no separate API key. Swap `ask` to
use any other provider; nothing else depends on it.
"""
import hashlib
import json
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "fixtures"


def load_wells():
    return [json.loads(p.read_text(encoding="utf8")) for p in sorted(FIXTURES.glob("*.json"))]


def render(well):
    lines = [f"Well: {well['name']}"]
    for doc in well["docs"]:
        for page, texts in doc["pages"].items():
            lines += [f"[doc={doc['id']} page={page}] {t}" for t in texts]
    return "\n".join(lines)


def digest(text):
    return hashlib.sha256(text.replace("\r\n", "\n").encode()).hexdigest()[:16]


def ask(prompt, text, model):
    exe = shutil.which("claude")
    if not exe:
        raise SystemExit("claude CLI not found; replay the saved recording instead")
    # Run from an empty folder so no project files or settings reach the model.
    with tempfile.TemporaryDirectory() as cwd:
        system = Path(cwd) / "system.md"
        system.write_text(prompt, encoding="utf8")
        run = subprocess.run(
            [exe, "-p", "--safe-mode", "--model", model, "--tools", "", "--strict-mcp-config",
             "--no-session-persistence", "--system-prompt-file", str(system), "--output-format", "json"],
            input=text, capture_output=True, text=True, encoding="utf8", cwd=cwd, timeout=180)
    if run.returncode:
        raise SystemExit(f"model call failed: {run.stdout[-400:]} {run.stderr[-400:]}")
    return json.loads(run.stdout)["result"]


def record(prompt_path, out_path, model):
    prompt = Path(prompt_path).read_text(encoding="utf8")
    wells = load_wells()
    with ThreadPoolExecutor(5) as pool:
        answers = list(pool.map(lambda w: ask(prompt, render(w), model), wells))
    with open(out_path, "w", encoding="utf8", newline="\n") as f:
        for well, raw in zip(wells, answers):
            f.write(json.dumps({"case": well["slug"], "model": model, "prompt_sha": digest(prompt),
                                "input_sha": digest(render(well)), "raw": raw}) + "\n")


def read_recording(path):
    return {r["case"]: r for r in map(json.loads, Path(path).read_text(encoding="utf8").splitlines())}


def stale(recording, prompt_path):
    """Name the wells whose saved answer no longer matches the prompt or the input."""
    want = digest(Path(prompt_path).read_text(encoding="utf8"))
    bad = []
    for well in load_wells():
        r = recording.get(well["slug"])
        if not r or r["prompt_sha"] != want or r["input_sha"] != digest(render(well)):
            bad.append(well["slug"])
    return bad


def parse_facts(raw):
    start, end = raw.find("{"), raw.rfind("}")
    try:
        return json.loads(raw[start:end + 1])["facts"]
    except (ValueError, KeyError, TypeError):
        return []
