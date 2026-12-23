"""Check the statements of a project. usage: check.py [program folder]

A change is refused when a case fails, a standing statement says nothing about a command, a statement that was accepted
before is changed or gone without a reason, or the code breaks one of the two code rules.
"""

import ast
import importlib.util
import json
import re
import subprocess
import sys
import textwrap
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import kit  # noqa: E402
import metrics  # noqa: E402

LARGEST_COMPLEXITY = 10


def run(folder, commands):
    """The answers of the program to a list of commands, each run from a fresh start."""
    text = "".join(json.dumps(c) + "\n" for c in commands)
    done = subprocess.run([sys.executable, "main.py"], cwd=folder, input=text, capture_output=True, encoding="utf-8", timeout=20)
    if done.returncode:
        raise AssertionError("the program stopped: " + done.stderr[-600:])
    return [json.loads(line) for line in done.stdout.splitlines()]


def named(given):
    """The names of all commands in a list of commands, also of those inside others."""
    if isinstance(given, dict):
        own = {given["do"]} if isinstance(given.get("do"), str) else set()
        return own | named(list(given.values()))
    return set().union(*map(named, given)) if isinstance(given, list) else set()


def load(folder):
    kit.STATEMENTS.clear()
    sys.path.insert(0, str(folder / "statements"))
    for path in sorted((folder / "statements").glob("*.py")):
        spec = importlib.util.spec_from_file_location(f"statements_{path.stem}", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return dict(kit.STATEMENTS)


def commands_of(folder):
    """Every command the program knows: each name in its code that it does not answer with `unknown_command`."""
    names = set()
    for path in metrics.sources(folder)[0]:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names |= {node.value} if isinstance(node, ast.Constant) and isinstance(node.value, str) else set()
            names |= {re.sub(r"^_*(do|cmd|command|handle|on|run)_", "", node.name)} if isinstance(node, ast.FunctionDef) else set()
    names = sorted(n for n in names if re.fullmatch(r"[a-z][a-z_]*", n))

    def known(name):
        done = subprocess.run([sys.executable, "main.py"], cwd=folder, input=json.dumps({"do": name}) + "\n", capture_output=True,
                              encoding="utf-8", timeout=20)
        return '"unknown_command"' not in done.stdout

    with ThreadPoolExecutor(6) as pool:
        return [n for n, is_known in zip(names, pool.map(known, names)) if is_known]


def body(source):
    """A case without its decorators, so that naming one more command is no change of the case."""
    tree = ast.parse(textwrap.dedent(source))
    tree.body[0].decorator_list = []
    return ast.dump(tree)


def snapshot(statements):
    return {s.name: {"text": s.text, "standing": s.for_every_command, "commands": sorted({c for case in s.cases for c in case.commands} | set(s.exempt)),
                     "cases": {c.name: body(c.source) for c in s.cases}}
            for s in statements.values()}


def failures(folder, statements):
    def one(pair):
        statement, case = pair
        given = set()

        def runs(commands):
            given.update(named(commands))
            return run(folder, commands)

        try:
            case.check(runs)
            missing = set(case.commands) - given
            assert not missing, f"the case is named for {', '.join(sorted(missing))} but never gives that command"
        except Exception as error:  # a failing case is a result here
            line = traceback.extract_tb(error.__traceback__)[1:2]
            return f"statement {statement.name!r}, case {case.name}: {type(error).__name__} {error}"[:700] + (f" [{line[0].line}]" if line else "")

    with ThreadPoolExecutor(6) as pool:
        return [f for f in pool.map(one, [(s, c) for s in statements.values() for c in s.cases]) if f]


def silent(folder, statements):
    commands = commands_of(folder)
    for s in statements.values():
        if not s.cases and not (s.for_every_command and s.exempt):
            yield f"statement {s.name!r} has no case"
        if s.for_every_command:
            covered = {c for case in s.cases for c in case.commands} | set(s.exempt)
            missing = [c for c in commands if c not in covered]
            if missing:
                yield f"standing statement {s.name!r} ({s.text}) says nothing about: {', '.join(missing)}. Add a case or an exemption with a reason."


def unexplained(folder, now, accepted):
    before, reasons_before = accepted.get("statements", {}), accepted.get("reasons", "")
    path = folder / "statements" / "reasons.txt"
    reasons = path.read_text(encoding="utf-8") if path.exists() else ""
    fresh = {line.split(":")[0].strip() for line in reasons.splitlines() if ":" in line and line not in reasons_before.splitlines()}
    for name, old in before.items():
        new = now.get(name)
        kept = new and new["text"] == old["text"] and new["standing"] == old["standing"] \
            and all(new["cases"].get(c) == source for c, source in old["cases"].items()) \
            and set(old["commands"]) <= set(new["commands"])
        if not kept and name not in fresh:
            yield f"statement {name!r} was changed or removed. Restore it, or add a line `{name}: <reason>` to statements/reasons.txt."


def code_rules(folder):
    code = metrics.sources(folder)[0]
    for path in code:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.FunctionDef):
                complexity = max(metrics.complexities(ast.unparse(node)))
                if complexity > LARGEST_COMPLEXITY:
                    yield f"{path.relative_to(folder)}: function {node.name} has complexity {complexity}, more than {LARGEST_COMPLEXITY}"
    copies = metrics.duplicated([metrics.plain_lines(p.read_text(encoding="utf-8")) for p in code])
    if copies:
        yield f"{copies} lines stand in copied runs of {metrics.WINDOW} or more equal lines"


def check(folder, accepted):
    try:
        statements = load(folder)
    except Exception:
        return ["the statements cannot be loaded: " + traceback.format_exc()[-800:]], {}
    now = snapshot(statements)
    problems = [*failures(folder, statements), *silent(folder, statements), *unexplained(folder, now, accepted), *code_rules(folder)]
    path = folder / "statements" / "reasons.txt"
    return problems, {"statements": now, "reasons": path.read_text(encoding="utf-8") if path.exists() else ""}


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    accepted_path = HERE / "accepted.json"
    accepted = json.loads(accepted_path.read_text()) if accepted_path.exists() else {}
    problems, state = check(folder, accepted)
    if len(sys.argv) > 2:
        Path(sys.argv[2]).write_text(json.dumps({"problems": problems, "state": state}))
    if problems:
        print("REFUSED\n" + "\n".join(f"- {p}" for p in problems), file=sys.stderr)
        sys.exit(2)
    print("ACCEPTED")
