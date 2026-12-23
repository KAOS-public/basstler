"""Let one agent extend one project requirement by requirement, with the code of the experiment before this one.

usage: run_chain.py <project> <arm> <repeat> <runs folder> [--model sonnet] [--steps 20] [--whole]
"""

import json
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE.parent / "many-changes" / "harness"))
import run_chain as chain  # noqa: E402  (this file has the same name, but is not on the path as a module)

chain.HERE = HERE


def measure(folder, project, step, out):
    """Run the hidden tests on a copy, so that a program's own files cannot change the run, and measure the code."""
    copy = Path(tempfile.mkdtemp())
    shutil.copytree(folder, copy, dirs_exist_ok=True)
    found = chain.shell("python3", str(HERE / "harness/hidden_tests.py"), str(HERE / "projects" / project), str(copy), str(step), cwd=HERE, timeout=1800)
    shutil.rmtree(copy)
    rows = [json.loads(line) for line in found.stdout.splitlines()]
    assert rows, found.stderr[-500:]
    (out / f"step-{step:02d}-scenarios.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    counts = {}
    for name, chosen in (("new", [r for r in rows if r["since"] == step == r["rule"]]),
                         ("carried", [r for r in rows if r["since"] == step > r["rule"]]),
                         ("old", [r for r in rows if r["since"] < step])):
        counts[f"{name}_passed"], counts[f"{name}_total"] = sum(r["passed"] for r in chosen), len(chosen)
    numbers = chain.shell("python3", "-I", str(HERE / "harness/metrics.py"), str(folder), cwd=HERE)
    return counts | (json.loads(numbers.stdout) if numbers.returncode == 0 else {"metrics_error": numbers.stderr[-300:]})


chain.measure = measure

if __name__ == "__main__":
    if "--steps" not in sys.argv:
        sys.argv += ["--steps", "20"]
    chain.main()
