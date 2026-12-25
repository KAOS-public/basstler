"""Let one agent extend one program request by request, each in a fresh session, and judge every step.

usage: run_chain.py <project> <way> <repeat> <runs folder> [--steps 24] [--whole] [--limit 30] [--wrapper isolated.sh]
Ways: the folders in ../arms. --whole gives all requirements at once, to see that they can be met.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE / "harness"), str(HERE / "harness/checker"), str(HERE.parent / "many-changes/harness")]
import form  # noqa: E402
from money import Purse, PurseEmpty  # noqa: E402

CALL = 1.0
PUT_ASIDE = 1.2
"""What a session is told it may cost, in dollars, and what the purse puts aside for it, since its last turn can pass the first."""
PROMPT = "{opening}\n\n{requirement}\n\n{closing}"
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


def call(folder, prompt, transcript, options, checker=None):
    """One session. Its price comes from its last event; without one the purse counts the full amount."""
    command = [options.wrapper, str(folder), "claude", "-p", prompt, "--model", "sonnet", "--effort", "medium",
               "--output-format", "stream-json", "--verbose", "--setting-sources", "project", "--strict-mcp-config",
               "--disable-slash-commands", "--no-session-persistence", "--tools", "Bash,Read,Write,Edit,Glob,Grep",
               "--allowedTools", "Bash Read Write Edit Glob Grep", "--max-budget-usd", str(CALL)]
    environment = dict(os.environ)
    if checker:
        command += ["--settings", "/checker/settings.json"]
        environment["CHECKER"] = str(checker)
    key = options.purse.put_aside(f"{folder.parent.name} {transcript.stem}")
    started, last = time.time(), {}
    try:
        with transcript.open("w") as out:
            subprocess.run(command, cwd="/", env=environment, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, timeout=2400)
    except subprocess.TimeoutExpired:
        last = {"subtype": "timeout"}
    for line in transcript.read_text().splitlines():
        if line.startswith("{"):
            event = json.loads(line)
            if event.get("type") == "result":
                last = event
    options.purse.pay(key, last.get("total_cost_usd"))
    usage = last.get("usage", {})
    return {"seconds": round(time.time() - started), "result": last.get("subtype", "none"), "is_error": last.get("is_error", True),
            "turns": last.get("num_turns"), "dollars": last.get("total_cost_usd"), "output_tokens": usage.get("output_tokens"),
            "input_tokens": usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0) + usage.get("cache_read_input_tokens", 0),
            "models": sorted(last.get("modelUsage", {})), "denials": len(last.get("permission_denials", [])), "said": (last.get("result") or "")[-1500:]}


def session(folder, prepare, *arguments, **named):
    """A session that is tried again when it did not run at all, for example because the service was away."""
    lost = 0
    for attempt in range(4):
        prepare()
        record = call(folder, *arguments, **named)
        started = record["output_tokens"] and record["result"] != "none" and not (record["is_error"] and (record["turns"] or 0) < 3)
        if record["result"] == "timeout" or started:
            return record | {"attempts": attempt + 1, "dollars_of_lost_attempts": lost}
        lost += record["dollars"] or 0
        time.sleep(arguments[-1].pause * (attempt + 1))
    raise RuntimeError(f"the session did not run: {record}")


class Chain:
    def __init__(self, options):
        self.options, self.checked = options, options.way == "stored-checked"
        self.stored = options.way.startswith("stored")
        self.top = options.runs / f"{options.way}-{options.project}-{options.repeat}"
        self.folder, self.out, self.writer, self.checker = (self.top / n for n in ("program", "record", "writer", "checker"))
        self.texts = requirements(options.project)

    def start(self):
        if self.folder.exists():
            return
        shutil.copytree(HERE / "arms" / self.options.way, self.folder)
        self.out.mkdir()
        shell("git", "init", "-q", cwd=self.folder)
        save(self.folder, "start")
        if self.checked:
            shutil.copytree(HERE / "harness/checker", self.checker, ignore=shutil.ignore_patterns("__pycache__"))
            shutil.copy(HERE.parent / "one-sentence/harness/hidden_tests.py", self.checker / "answers.py")
            kind = json.loads((HERE / "projects" / self.options.project / "project.json").read_text())["kind"]
            (self.checker / "project.json").write_text(json.dumps({"kind": kind}))
            (self.checker / "checks.jsonl").touch()
            self.writer.mkdir()
            shutil.copy(HERE / "harness/checker/form.py", self.writer)
            for name in ("checks.jsonl", "objections.md"):
                (self.writer / name).touch()
            shell("git", "init", "-q", cwd=self.writer)
            save(self.writer, "start")

    def requests(self, step):
        return "# Every requirement so far, word for word\n\n" + "\n\n".join(self.texts[:step]) + "\n"

    def write_checks(self, step):
        """The writer of the checks sees the requests, its own checks and the objections; what it leaves in good form is used."""
        uses = json.loads((HERE.parent / "one-sentence/writers/use.json").read_text())
        kind = json.loads((self.checker / "project.json").read_text())["kind"]
        prompt = (HERE / "harness/checks-prompt.md").read_text().replace("{{NEW}}", f"Requirement {step}").replace("{{USE}}", uses[kind])

        def prepare():
            shell("git", "reset", "-q", "--hard", cwd=self.writer)
            shell("git", "clean", "-fdq", cwd=self.writer)
            (self.writer / "REQUESTS.md").write_text(self.requests(step))
            objections = self.folder / "checks/objections.md"
            (self.writer / "objections.md").write_text(objections.read_text() if objections.exists() else "")

        record = session(self.writer, prepare, prompt, self.out / f"step-{step:02d}-writer-transcript.jsonl", self.options)
        good, bad = form.read((self.writer / "checks.jsonl").read_text(encoding="utf-8") if (self.writer / "checks.jsonl").exists() else "")
        (self.checker / "checks.jsonl").write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in good))
        save(self.writer, f"step {step}")
        return record | {"checks": len(good), "unreadable": bad}

    def put_files(self, step):
        """What a program keeps in the folder, put in before the session and put back after it."""
        if self.stored:
            (self.folder / "REQUESTS.md").write_text(self.requests(step))
        if self.checked:
            (self.folder / "checks").mkdir(exist_ok=True)
            shutil.copy(self.checker / "checks.jsonl", self.folder / "checks")
            (self.folder / "checks/objections.md").touch()

    def measure(self, step):
        with tempfile.TemporaryDirectory() as copy:
            shutil.copytree(self.folder, copy, dirs_exist_ok=True)
            found = shell("python3", str(HERE / "harness/hidden_tests.py"), str(HERE / "projects" / self.options.project), copy, str(step), cwd=HERE, timeout=1800)
        rows = [json.loads(line) for line in found.stdout.splitlines()]
        assert rows, found.stderr[-500:]
        (self.out / f"step-{step:02d}-scenarios.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        numbers = shell("python3", "-I", str(HERE.parent / "many-changes/harness/metrics.py"), str(self.folder), cwd=HERE)
        return {"tests": len(rows), "failed": sum(not r["passed"] for r in rows), "broken_rules": sorted({r["rule"] for r in rows if not r["passed"]})} \
            | (json.loads(numbers.stdout) if numbers.returncode == 0 else {"metrics_error": numbers.stderr[-300:]})

    def reports(self):
        """The looks of the check program in this session, taken out of the folder."""
        found = []
        for path in sorted((self.folder / "checks").glob("report-*.json")):
            rows = json.loads(path.read_text())
            found.append({"checks": len(rows), "broken": [r for r in rows if not r["passed"]]})
            path.unlink()
        return found

    def step(self, number, text):
        record = {}
        if self.checked:
            record["writer"] = self.write_checks(number)
        prompt = PROMPT.format(opening=OPENING[number == 1 or self.options.whole], requirement=text, closing=CLOSING)
        (self.out / f"step-{number:02d}-prompt.txt").write_text(prompt)

        def prepare():
            shell("git", "reset", "-q", "--hard", cwd=self.folder)
            shell("git", "clean", "-fdq", cwd=self.folder)
            self.put_files(number)

        record |= session(self.folder, prepare, prompt, self.out / f"step-{number:02d}-transcript.jsonl", self.options,
                          checker=self.checker if self.checked else None)
        if self.checked:
            record["looks"] = self.reports()
        self.put_files(number)
        save(self.folder, f"step {number}")
        record |= {"step": number} | self.measure(number)
        (self.out / f"step-{number:02d}.json").write_text(json.dumps(record, indent=1))
        looks = f" looks {[len(r['broken']) for r in record['looks']]} of {record['writer']['checks']}" if self.checked else ""
        print(self.top.name, number, f"failed {record['failed']}/{record['tests']} rules {record['broken_rules']} ${record['dollars'] or 0:.2f}"
              f" writer ${(record.get('writer') or {}).get('dollars') or 0:.2f} {record['seconds']}s lines {record.get('lines')}{looks}", flush=True)

    def run(self):
        self.start()
        steps = self.options.steps
        if self.options.whole:
            self.step(steps, "\n\n".join(self.texts))
        else:
            for number in range(len(list(self.out.glob("step-??.json"))) + 1, steps + 1):
                self.step(number, self.texts[number - 1])
        (self.top / "ended.txt").write_text("finished")


def main():
    parser = argparse.ArgumentParser()
    for name in ("project", "way", "repeat"):
        parser.add_argument(name)
    parser.add_argument("runs", type=Path)
    parser.add_argument("--steps", type=int, default=24)
    parser.add_argument("--whole", action="store_true")
    parser.add_argument("--limit", type=float, default=30.0)
    parser.add_argument("--wrapper", default=str(HERE.parent / "one-sentence/harness/isolated.sh"))
    parser.add_argument("--pause", type=int, default=120)
    options = parser.parse_args()
    options.runs = options.runs.resolve()
    options.runs.mkdir(parents=True, exist_ok=True)
    options.purse = Purse(options.runs / "money.jsonl", options.limit, PUT_ASIDE)
    chain = Chain(options)
    try:
        chain.run()
    except (PurseEmpty, RuntimeError) as reason:
        chain.top.mkdir(parents=True, exist_ok=True)
        (chain.top / "ended.txt").write_text(f"stopped: {reason}")
        print(chain.top.name, "stopped:", reason, flush=True)
        sys.exit(3)


if __name__ == "__main__":
    main()
