"""Turn ended runs into run folders of the experiment check, then commit and push each. usage: keep.py <runs folder> <experiment folder> <commit file> [--no-push]

A run counts as ended when it has ended.txt. One with anything private in its files is held back and named on the screen.
"""

import hashlib
import json
import lzma
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE.parent / "many-changes/harness"))
from collect import talk  # noqa: E402

WAYS = sorted((p.name for p in (HERE / "arms").iterdir() if p.is_dir()), key=len, reverse=True)
PRIVATE = r"/home/user|session_0|claude\.ai/code|gh[pousr]_[A-Za-z0-9]{20}|sk-ant-|Bearer [A-Za-z0-9]"


def git(*command, cwd):
    return subprocess.run(["git", *command], cwd=cwd, capture_output=True, encoding="utf-8", check=True).stdout


def lines(rows):
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


def bundle(folder, target):
    git("bundle", "create", "-q", str(target), "--all", cwd=folder)


def numbers(record):
    """The numbers of a step, without the exact name of the model."""
    for part in (record, record.get("writer", {})):
        if "models" in part:
            part["models"] = sorted({"as before" if "sonnet" in m else "other" for m in part["models"]})
    return record


def verdicts(record, project):
    """The last verdict of every hidden test, with the sort of the break."""
    changes = json.loads((HERE / "projects" / project / "project.json").read_text())["changes"]
    looked = [[json.loads(line) for line in p.read_text().splitlines()] for p in sorted(record.glob("step-*-scenarios.jsonl"))]
    first = {}
    for rows in looked:
        for row in rows:
            first.setdefault(row["scenario"], row["passed"])
    for row in looked[-1]:
        sort = ("changed or withdrawn rule not followed" if str(row["rule"]) in changes else "old rule not applied to something new" if row["rule"] < row["since"]
                else "old behaviour broken" if first[row["scenario"]] else "new request missed")
        yield row | ({} if row["passed"] else {"sort": sort})


def keep(run, target, commit):
    way, project = next((w, run.name[len(w) + 1:].rsplit("-", 1)[0]) for w in WAYS if run.name.startswith(w + "-"))
    record = run / "record"
    done = [numbers(json.loads(p.read_text())) for p in sorted(record.glob("step-??.json"))]
    target.mkdir(parents=True)
    files = {"prompt": "prompts.jsonl", "raw_answers": "talk.jsonl.xz", "decisions": "decisions.jsonl", "steps": "steps.jsonl",
             "verdicts": "verdicts.jsonl", "verdicts_of_every_step": "verdicts-of-every-step.jsonl.xz", "program_history": "program.bundle"}
    prompts = [{"step": int(p.name[5:7]), "prompt": p.read_text()} for p in sorted(record.glob("step-??-prompt.txt"))]
    (target / "prompts.jsonl").write_text(lines(prompts))
    spoken = lines(e | ({"who": "writer of the checks"} if "writer" in p.name else {}) for p in sorted(record.glob("*-transcript.jsonl")) for e in talk(p))
    (target / "talk.jsonl.xz").write_bytes(lzma.compress(spoken.encode(), preset=9))
    (target / "decisions.jsonl").write_text(lines({"step": s["step"], "decision": s["said"] or "nothing said", "because": f"requirement {s['step']}"} for s in done))
    (target / "steps.jsonl").write_text(lines(done))
    (target / "verdicts.jsonl").write_text(lines(verdicts(record, project)) if done else "")
    every = lines({"step": int(p.name[5:7])} | json.loads(line) for p in sorted(record.glob("step-*-scenarios.jsonl")) for line in p.read_text().splitlines())
    (target / "verdicts-of-every-step.jsonl.xz").write_bytes(lzma.compress(every.encode(), preset=9))
    bundle(run / "program", target.resolve() / "program.bundle")
    if way == "stored-checked":
        files["checks_history"] = "checks.bundle"
        bundle(run / "writer", target.resolve() / "checks.bundle")
    read = [(target / n).read_text() for n in ("prompts.jsonl", "decisions.jsonl", "steps.jsonl", "verdicts.jsonl")] + [spoken, git("log", "-p", "--all", cwd=run / "program")]
    mail = subprocess.run(["git", "config", "user.email"], cwd=HERE, capture_output=True, encoding="utf-8").stdout.strip()
    found = re.search(PRIVATE + (f"|{re.escape(mail)}" if mail else ""), "\n".join(read))
    ended = (run / "ended.txt").read_text()
    prices = [p for s in done for p in (s["dollars"], s["dollars_of_lost_attempts"], (s.get("writer") or {}).get("dollars"), (s.get("writer") or {}).get("dollars_of_lost_attempts"))]
    entry = {"code_commit": commit, "solution": way, "case": project, "seed": 1, "cost": round(sum(p or 0 for p in prices), 6),
             "outcome": {"finished": ended == "finished", "ended": ended, "requests": len(done), "broken_rules": done[-1]["broken_rules"] if done else []},
             "files": {kind: {"path": name, "sha256": hashlib.sha256((target / name).read_bytes()).hexdigest()} for kind, name in files.items()}}
    (target / "run.json").write_text(json.dumps(entry, indent=1))
    return found and found.group()


def main():
    runs, experiment, commit = Path(sys.argv[1]), Path(sys.argv[2]).resolve(), Path(sys.argv[3]).read_text().strip()
    for ended in sorted(p for p in runs.glob("*/ended.txt") if not p.parent.name.endswith("-whole")):
        run, target = ended.parent, experiment / "runs" / ended.parent.name
        if target.exists():
            continue
        private = keep(run, target, commit)
        if private:
            target.rename(runs / f"held-{run.name}")
            print(run.name, "is held back: private text", flush=True)
            continue
        if "--no-push" not in sys.argv:
            git("add", "-f", str(target), cwd=experiment)
            git("commit", "-qs", "-m", f"Keep the run {run.name}", "-m", "Made with AI assistance", "--", str(target), cwd=experiment)
            git("push", "-q", "origin", "experiment/many-changes", cwd=experiment)
        print(run.name, "is kept", flush=True)


if __name__ == "__main__":
    main()
