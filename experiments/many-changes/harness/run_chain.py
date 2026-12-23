"""Let one agent extend one project requirement by requirement, each in a fresh session, and measure every step.

usage: run_chain.py <project> <arm> <repeat> <runs folder> [--model sonnet] [--steps 21] [--whole]
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
PROMPT = """{opening}

{requirement}

{closing}"""
OPENING = {
    True: "The current folder holds a program that does not exist yet. This is the first requirement:",
    False: "The current folder holds a program. Change it so that it also meets this new requirement:",
}
CLOSING = "Work until the requirement is met and the project's instructions are followed. Nobody can answer questions."


def requirements(project):
    text = (HERE / "projects" / project / "requirements.md").read_text(encoding="utf-8")
    return [part.strip() for part in re.split(r"^(?=## \d+\. )", text, flags=re.M) if part.strip()]


def shell(*command, cwd, **options):
    return subprocess.run(command, cwd=cwd, capture_output=True, encoding="utf-8", **options)


def save(folder, message):
    shell("git", "add", "-A", cwd=folder)
    shell("git", "-c", "user.name=run", "-c", "user.email=run@localhost", "commit", "-q", "--allow-empty", "-m", message, cwd=folder)


def session(folder, prompt, transcript, options):
    command = [str(HERE / "harness/isolated.sh"), str(folder), "claude", "-p", prompt, "--model", options.model, "--effort", "medium",
               "--output-format", "stream-json", "--verbose", "--setting-sources", "project", "--strict-mcp-config",
               "--disable-slash-commands", "--no-session-persistence", "--tools", "Bash,Read,Write,Edit,Glob,Grep",
               "--allowedTools", "Bash Read Write Edit Glob Grep", "--max-budget-usd", "5"]
    checker = folder.parent / "checker"
    environment = dict(os.environ)
    if checker.exists():
        command += ["--settings", "/checker/settings.json"]
        environment["CHECKER"] = str(checker)
    started, timed_out = time.time(), False
    with transcript.open("w") as out:
        try:
            subprocess.run(command, cwd="/", env=environment, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, timeout=2400)
        except subprocess.TimeoutExpired:
            timed_out = True
    last = {"subtype": "timeout"} if timed_out else {}
    for line in transcript.read_text().splitlines():
        if line.startswith("{"):
            event = json.loads(line)
            if event.get("type") == "result":
                last = event
    usage = last.get("usage", {})
    return {"seconds": round(time.time() - started), "result": last.get("subtype", "none"), "is_error": last.get("is_error", True),
            "turns": last.get("num_turns"), "dollars": last.get("total_cost_usd"), "output_tokens": usage.get("output_tokens"),
            "input_tokens": usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0) + usage.get("cache_read_input_tokens", 0),
            "new_input_tokens": usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0),
            "models": sorted(last.get("modelUsage", {})), "denials": len(last.get("permission_denials", [])),
            "said": (last.get("result") or "")[-1500:]}


def checked(folder, step, out):
    """Ask the statement checker for its verdict; what it accepts is what the next change is compared with."""
    checker = folder.parent / "checker"
    if not (checker / "check.py").exists():
        return {}
    verdict = out / f"step-{step:02d}-check.json"
    copy = Path(tempfile.mkdtemp())
    shutil.copytree(folder, copy, dirs_exist_ok=True)
    shell("python3", str(checker / "check.py"), str(copy), str(verdict), cwd=HERE, timeout=600)
    shutil.rmtree(copy)
    found = json.loads(verdict.read_text())
    if not found["problems"]:
        (checker / "accepted.json").write_text(json.dumps(found["state"]))
    statements = found["state"].get("statements", {})
    return {"accepted": not found["problems"], "problems": found["problems"], "statements": len(statements),
            "standing": sum(s["standing"] for s in statements.values()), "cases": sum(len(s["cases"]) for s in statements.values())}


def changed_lines(folder):
    counts = {"code": 0, "tests": 0, "statements": 0, "other": 0}
    for line in shell("git", "diff", "--numstat", "HEAD~1", "HEAD", cwd=folder).stdout.splitlines():
        added, removed, path = line.split("\t")
        if added == "-":
            continue
        kind = "statements" if path.startswith("statements") else "tests" if path.startswith(("tests/", "test_")) else "code" if path.endswith(".py") else "other"
        counts[kind] += int(added) + int(removed)
    return {f"{k}_lines_touched": v for k, v in counts.items()}


def measure(folder, project, step, out):
    found = shell("harness/isolated_check.sh", str(folder), str(HERE), project, str(step), cwd=HERE, timeout=1800)
    rows = [json.loads(l) for l in found.stdout.splitlines()]
    (out / f"step-{step:02d}-scenarios.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    counts = {}
    for name, chosen in (("new", [r for r in rows if r["since"] == step == r["rule"]]),
                         ("carried", [r for r in rows if r["since"] == step > r["rule"]]),
                         ("old", [r for r in rows if r["since"] < step])):
        counts[f"{name}_passed"], counts[f"{name}_total"] = sum(r["passed"] for r in chosen), len(chosen)
    numbers = shell("python3", "-I", str(HERE / "harness/metrics.py"), str(folder), cwd=HERE)
    return counts | (json.loads(numbers.stdout) if numbers.returncode == 0 else {"metrics_error": numbers.stderr[-300:]})


def main():
    parser = argparse.ArgumentParser()
    for name in ("project", "arm", "repeat"):
        parser.add_argument(name)
    parser.add_argument("runs", type=Path)
    parser.add_argument("--model", default="sonnet")
    parser.add_argument("--steps", type=int, default=21)
    parser.add_argument("--whole", action="store_true", help="give all requirements at once, to check that they can be met")
    options = parser.parse_args()
    name = f"{options.project}-{options.arm}-{options.repeat}"
    folder, out = options.runs / name / "program", options.runs / name / "record"
    texts = requirements(options.project)[: options.steps]
    if options.whole:
        texts = ["\n\n".join(texts)]
    if not folder.exists():
        shutil.copytree(HERE / "arms" / options.arm, folder)
        out.mkdir(parents=True)
        if options.arm in ("B", "C"):
            source = {"B": "reminder", "C": "checker"}[options.arm]
            shutil.copytree(HERE / source, folder.parent / "checker", ignore=shutil.ignore_patterns("__pycache__"))
        shell("git", "init", "-q", cwd=folder)
        save(folder, "start")
    commit = HERE / "COMMIT"
    (out / "commit.txt").write_text(commit.read_text() if commit.exists() else "working copy")
    done = len(list(out.glob("step-*.json")))
    for number, text in list(enumerate(texts, 1))[done:]:
        step = options.steps if options.whole else number
        prompt = PROMPT.format(opening=OPENING[number == 1], requirement=text, closing=CLOSING)
        lost = 0
        for attempt in range(4):
            shell("git", "reset", "-q", "--hard", cwd=folder)
            shell("git", "clean", "-fdq", cwd=folder)
            record = session(folder, prompt, out / f"step-{step:02d}-transcript.jsonl", options)
            if record["result"] == "timeout" or record["output_tokens"] and record["result"] != "none" and not (record["is_error"] and record["turns"] and record["turns"] < 3):
                break
            lost += record["dollars"] or 0
            time.sleep(120 * (attempt + 1))
        else:
            print(name, step, "stopped: the session did not run", record, flush=True)
            return
        save(folder, f"step {step}")
        record |= {"attempts": attempt + 1, "dollars_of_lost_attempts": lost}
        record |= {"project": options.project, "arm": options.arm, "repeat": options.repeat, "step": step}
        record |= checked(folder, step, out) | changed_lines(folder) | measure(folder, options.project, step, out)
        (out / f"step-{step:02d}.json").write_text(json.dumps(record, indent=1))
        print(name, step, f"new {record['new_passed']}/{record['new_total']} carried {record['carried_passed']}/{record['carried_total']}"
              f" old {record['old_passed']}/{record['old_total']} ${record['dollars'] or 0:.2f} {record['seconds']}s lines {record.get('lines')}", flush=True)


if __name__ == "__main__":
    main()
