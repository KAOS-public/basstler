"""Copy finished runs into the results folder, without anything about the machine or the session.

usage: collect.py <runs folder> <results folder> <run name...>
For each run: record/step-NN.json (numbers), record/step-NN-scenarios.jsonl (verdicts), record/step-NN-check.json (arm C),
talk.jsonl.xz (what the agent wrote, the tools it called and what they answered), program.bundle (git history, one commit per
step) and program/ (the state after the last step).
"""

import json
import lzma
import shutil
import subprocess
import sys
from pathlib import Path


def talk(path):
    step = int(path.name.split("-")[1])
    for line in path.read_text().splitlines():
        event = json.loads(line) if line.startswith("{") else {}
        if event.get("type") not in ("assistant", "user"):
            continue
        content = event["message"]["content"]
        for part in [{"type": "text", "text": content}] if isinstance(content, str) else content:
            kept = {k: part[k] for k in ("text", "name", "input", "content", "is_error") if k in part}
            if kept and part["type"] != "thinking":
                yield {"step": step, "from": event["type"], "kind": part["type"], **kept}


def collect(run, target):
    shutil.rmtree(target, ignore_errors=True)
    (target / "record").mkdir(parents=True)
    for path in sorted((run / "record").iterdir()):
        if path.name.endswith("-transcript.jsonl"):
            continue
        if path.name == path.name[:7] + ".json":
            record = json.loads(path.read_text())
            record["models"] = sorted({"sonnet" if "sonnet" in m else "other" for m in record["models"]})
            (target / "record" / path.name).write_text(json.dumps(record, indent=1))
        else:
            shutil.copy(path, target / "record" / path.name)
    lines = [json.dumps(e) for p in sorted((run / "record").glob("*-transcript.jsonl")) for e in talk(p)]
    (target / "talk.jsonl.xz").write_bytes(lzma.compress("\n".join(lines).encode(), preset=9))
    subprocess.run(["git", "bundle", "create", "-q", str(target.resolve() / "program.bundle"), "--all"], cwd=run / "program", check=True)
    (target / "program").mkdir()
    subprocess.run(f"git archive HEAD | tar -x -C '{target.resolve() / 'program'}'", shell=True, cwd=run / "program", check=True)


if __name__ == "__main__":
    for name in sys.argv[3:]:
        collect(Path(sys.argv[1]) / name, Path(sys.argv[2]) / name)
