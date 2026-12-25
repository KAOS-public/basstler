"""A tool server with one tool: run a piece of Python, or tests, against the project before or after the change, in the closed box.

usage: example_tool.py PROJECT PLACE OLD NEW ENVIRONMENT OUT (speaks the Model Context Protocol on its standard input and output)
"""

import json
import pathlib
import shutil
import subprocess
import sys

project, place, old, new, environment, out = sys.argv[1:]
out = pathlib.Path(out)
SECONDS, SHOWN = 60, 5000
DESCRIPTION = (
    "Run your own Python against the project as it was before the change (old), after it (new), or both in turn. Give either `code`, a whole Python script, "
    "or `tests`, the arguments for the project's test runner (a path in the project, with ::name if you like). It answers with what was printed and the exit code. "
    f"There is no network, nothing can be written but the temporary folder, and each side stops after {SECONDS} seconds."
)
SCHEMA = {"type": "object", "required": ["side"], "properties": {
    "side": {"enum": ["old", "new", "both"]}, "code": {"type": "string"}, "tests": {"type": "string"}}}


def command(arguments, number):
    """What to run in the box."""
    python = f"{environment}/bin/python"
    if arguments.get("code"):
        script = out / f"example{number}.py"
        script.write_text(arguments["code"], encoding="utf-8")
        return [python, script]
    asked = arguments.get("tests", "").split()
    if project == "django":
        return [python, "tests/runtests.py", "--parallel", "1", *asked]
    return [python, "-m", "pytest", "-q", "-p", "no:cacheprovider", *(["-n0"] if project == "mypy" else []), *asked]


def shortened(text):
    return text if len(text) <= SHOWN else f"{text[: SHOWN // 2]}\n[... {len(text) - SHOWN} characters left out ...]\n{text[-SHOWN // 2 :]}"


def answer(arguments, number):
    """Run on each side asked for, note it, and return the text the reader gets."""
    if not arguments.get("code") and not arguments.get("tests"):
        return "Give code or tests."
    parts = []
    for name in ("old", "new") if arguments["side"] == "both" else (arguments["side"],):
        box = [pathlib.Path(__file__).parent / "closed_box.sh", place, {"old": old, "new": new}[name], environment, out, *command(arguments, number)]
        done = subprocess.run(["timeout", "-k", "5", str(SECONDS), *map(str, box)], capture_output=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
        end = f"stopped after {SECONDS} seconds" if done.returncode in (124, 137) else f"exit code {done.returncode}"
        parts.append(f"## {name}: {end}\n{shortened(done.stdout + done.stderr)}")
        with open(out / "ran.jsonl", "a", encoding="utf-8") as file:
            file.write(json.dumps({"number": number, "side": name, "end": end, **{k: v for k, v in arguments.items() if k != "side"}, "printed": shortened(done.stdout + done.stderr)}) + "\n")
        shutil.rmtree(out / "tmp", ignore_errors=True)
    return "\n\n".join(parts)


if __name__ == "__main__":
    calls = 0
    for line in sys.stdin:
        request = json.loads(line)
        if "id" not in request:
            continue
        method, result = request["method"], {}
        if method == "initialize":
            result = {"protocolVersion": request["params"]["protocolVersion"], "capabilities": {"tools": {}}, "serverInfo": {"name": "examples", "version": "1"}}
        elif method == "tools/list":
            result = {"tools": [{"name": "run", "description": DESCRIPTION, "inputSchema": SCHEMA}]}
        elif method == "tools/call":
            calls += 1
            result = {"content": [{"type": "text", "text": answer(request["params"]["arguments"], calls)}]}
        print(json.dumps({"jsonrpc": "2.0", "id": request["id"], "result": result}), flush=True)
