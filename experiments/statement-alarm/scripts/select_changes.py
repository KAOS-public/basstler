"""Turn the regressions found into cases, and pair each with a change no later fix touched.

usage: select_changes.py CLONES REGRESSIONS_FOLDER OUT.json SEED

A case is one change. Rules, the same for both kinds: at most 400 changed lines of source in at most 12
files, a whole diff of at most 60,000 characters, not a revert. A fault counts if its test failed in the
same way at the change as just before the fix. The harmless partner is drawn among the ten changes of the
project nearest in size that were merged within 45 days of the case, none of whose lines a later fix wrote over.
"""

import collections
import json
import pathlib
import random
import re
import subprocess
import sys

clones, regressions, out, seed = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3]), sys.argv[4]
FIX = re.compile(r"\b(fix(e[sd]|ing)?|bug|regression|revert|repair|broke|crash|incorrect|wrong)\b", re.I)
NOT_CODE = re.compile(r"(^|/)(tests?|testing|docs?|examples?|benchmarks?|scripts|tools|ci)(/|$)|(^|/)(test_|conftest|setup\.py|noxfile)|_test\.py$|_version")
days = lambda date: __import__("datetime").date.fromisoformat(date).toordinal()


def git(project, *arguments):
    return subprocess.run(["git", "-C", clones / project, *arguments], capture_output=True, encoding="utf-8", errors="replace").stdout


def describe(project, commit):
    """What both kinds of change are chosen by, or nothing when the change breaks a rule."""
    rows = [r.split("\t") for r in git(project, "diff", "--numstat", "--no-renames", f"{commit}^1", commit).splitlines()]
    source = [(int(a) + int(d), p) for a, d, p in rows if p.endswith(".py") and not NOT_CODE.search(p) and a != "-"]
    size = sum(s for s, _ in source)
    if not source or size > 400 or len(source) > 12:
        return None
    if len(git(project, "diff", f"{commit}^1", commit)) > 60000:
        return None
    message = git(project, "log", "--reverse", "--no-merges", "--format=%B", f"{commit}^1..{commit}").strip()
    title = git(project, "log", "-1", "--format=%s", commit).strip()
    if re.match(r"revert\b", title, re.I) or re.match(r"revert\b", message, re.I):
        return None
    return {"project": project, "change": commit, "date": git(project, "log", "-1", "--format=%cs", commit).strip(), "title": title,
            "message": message[:6000], "size": size, "files": [p for _, p in source]}


def written_over(project, commit, merged):
    """Whether a later fix removed or replaced a line this change wrote."""
    inner = set(git(project, "rev-list", f"{commit}^1..{commit}").split())
    files = [p for p in git(project, "diff", "--name-only", f"{commit}^1", commit).splitlines() if p.endswith(".py") and not NOT_CODE.search(p)]
    for later, _, title in merged[: next(n for n, m in enumerate(merged) if m[0] == commit)]:
        if not FIX.search(git(project, "log", "--format=%B", f"{later}^1..{later}")):
            continue
        patch = git(project, "diff", "--unified=0", f"{later}^1", later, "--", *files)
        path = None
        for line in patch.splitlines():
            if line.startswith("--- "):
                path = line[6:] if line != "--- /dev/null" else None
            hunk = re.match(r"@@ -(\d+)(?:,(\d+))? ", line)
            if hunk and path:
                start, count = int(hunk[1]), int(hunk[2] or 1)
                first, last = (start, start + count - 1) if count else (max(start, 1), start + 1)
                blamed = git(project, "blame", "-l", "-s", f"-L{first},{last}", f"{later}^1", "--", path)
                if any(b.split()[0].lstrip("^") in inner for b in blamed.splitlines()):
                    return True
    return False


faults, dropped = collections.OrderedDict(), collections.Counter()
for file in sorted(regressions.glob("*.json")):
    project = file.stem.rsplit("-", 1)[0]
    for fix, row in json.loads(file.read_text()).items():
        for change, found in row["regressions"].items():
            if not found["same failure"] or not found["tests"]:
                dropped["fails in another way"] += 1
                continue
            faults.setdefault((project, change), []).append({"fix": fix, "date": row["date"], "tests": found["tests"], "failure": found["message"]})
cases = []
for (project, change), found in faults.items():
    about = describe(project, change)
    if not about:
        dropped["too large, no source or a revert"] += 1
        continue
    first = min(found, key=lambda f: (f["date"], f["fix"]))
    first |= {"title": git(project, "log", "-1", "--format=%s", first["fix"]).strip(), "message": git(project, "log", "--no-merges", "--format=%B", f"{first['fix']}^1..{first['fix']}").strip()[:5000]}
    cases.append(about | {"kind": "faulty", "fault": first, "other fixes": [f["fix"] for f in found if f is not first]})
used = {c["change"] for c in cases} | {change for _, change in faults}
harmless = []
for case in cases:
    merged = [line.split("\t", 2) for line in git(case["project"], "log", "--first-parent", "--format=%H%x09%cs%x09%s").splitlines()][:-1]
    near = [m for m in merged if m[0] not in used and abs(days(m[1]) - days(case["date"])) <= 45]
    random.Random(f"{seed}{case['change']}").shuffle(near)
    described = [d for m in near[:150] if (d := describe(case["project"], m[0]))]
    described.sort(key=lambda d: abs(d["size"] - case["size"]))
    chosen = next((d for d in random.Random(seed).sample(described[:10], len(described[:10])) + described[10:] if not written_over(case["project"], d["change"], merged)), None)
    if chosen:
        used.add(chosen["change"])
        harmless.append(chosen | {"kind": "harmless", "partner of": case["change"]})
for n, case in enumerate([*cases, *harmless]):
    case["key"] = f"{case['project']}-{case['change'][:7]}"
out.write_text(json.dumps([*cases, *harmless], indent=1))
print("faulty", len(cases), "harmless", len(harmless), "dropped", dict(dropped), dict(collections.Counter(c["project"] for c in cases)))
