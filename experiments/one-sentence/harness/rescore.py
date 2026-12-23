"""Judge final programs once more, where a message may stand on either output. usage: rescore.py <results folder>

Writes <run>/record/step-20-either-output.jsonl for each run in the results folder.
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent

for run in sorted(p for p in Path(sys.argv[1]).iterdir() if (p / "program").is_dir()):
    project = HERE.parent / "projects" / run.name.split("-")[0]
    with tempfile.TemporaryDirectory() as copy:
        subprocess.run(["cp", "-r", f"{run.resolve()}/program/.", copy], check=True)
        done = subprocess.run([sys.executable, str(HERE / "hidden_tests.py"), str(project), copy, "20"], capture_output=True, encoding="utf-8",
                              check=True, env=os.environ | {"MESSAGE_ON_EITHER_OUTPUT": "1"})
    (run / "record" / "step-20-either-output.jsonl").write_text(done.stdout, encoding="utf-8")
    print(run.name, done.stdout.count('"passed": true'), "of", len(done.stdout.splitlines()), flush=True)
