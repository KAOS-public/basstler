"""List the breaks of old behaviour that the checker of arm C caught. usage: caught.py <runs folder>

A break is caught when a case that was accepted at the step before fails during a session, and at the end of that session
the same case stands unchanged and passes: so the program was repaired and not the statement. Reads talk.jsonl.xz or transcripts.
"""

import json
import lzma
import re
import sys
from pathlib import Path


def lines(run):
    packed = run / "talk.jsonl.xz"
    if packed.exists():
        for line in lzma.decompress(packed.read_bytes()).decode().splitlines():
            yield json.loads(line)["step"], line
    else:
        for path in sorted((run / "record").glob("*-transcript.jsonl")):
            for line in path.read_text().splitlines():
                yield int(path.name.split("-")[1]), line


def cases(run, step):
    path = run / "record" / f"step-{step:02d}-check.json"
    state = json.loads(path.read_text())["state"].get("statements", {}) if path.exists() else {}
    return {(name, case): body for name, s in state.items() for case, body in s["cases"].items()}


def caught(run):
    found = {}
    for step, line in lines(run):
        for name, case, error in re.findall(r"statement '([^']+)', case (\w+): (.{0,300})", line):
            old, new = cases(run, step - 1), cases(run, step)
            if (name, case) in old and old[name, case] == new.get((name, case)):
                found.setdefault((step, name, case), error)
    return found


if __name__ == "__main__":
    for run in sorted(p for p in Path(sys.argv[1]).iterdir() if re.fullmatch(r"\w+-C-\d", p.name)):
        breaks = caught(run)
        print(run.name, len(breaks), "failing old cases in", len({step for step, _, _ in breaks}), "steps")
        for (step, name, case), error in breaks.items():
            print("  ", step, name, case, "|", error)
