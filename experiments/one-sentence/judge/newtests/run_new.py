"""Run the new tests on every final program. usage: run_new.py <copy of the experiment folder>"""
import collections, json, shutil, sys, tempfile, os
from pathlib import Path
os.environ["MESSAGE_ON_EITHER_OUTPUT"] = "1"
B = Path(sys.argv[1]); HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(B / "harness"))
import hidden_tests as h
failed = {}
for project in ("stock", "query", "notes", "spans"):
    tests = [json.loads(l) for l in (HERE / f"{project}.jsonl").read_text().splitlines()]
    kind = h.KINDS[json.loads((B / "projects" / project / "project.json").read_text())["kind"]]
    p = h.Project.__new__(h.Project); p.kind, p.tests = kind, tests
    programs = sorted(B.glob(f"results/round-*/{project}-*/program")) + [B / "reference" / project]
    for program in programs:
        name = program.parent.name if program.name == "program" else f"reference-{project}"
        with tempfile.TemporaryDirectory() as copy:
            shutil.copytree(program, copy, dirs_exist_ok=True)
            failed[name] = [r for r in p.check(Path(copy), 20) if not r["passed"]]
        print(name, len(failed[name]), [r["scenario"] for r in failed[name]])
(HERE / "failed.json").write_text(json.dumps(failed, indent=1, ensure_ascii=False))
