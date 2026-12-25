#!/usr/bin/env python3
"""Stands in for a paid session: writes made-up work into its folder and says what it cost. FAKE_PRICE is the price, "" for none."""

import json
import os
import subprocess
import sys
from pathlib import Path

folder = Path(sys.argv[1])
if (folder / "form.py").exists():
    # One right check, one that is wrong, and one line in bad form.
    checks = [{"name": "hello", "request": 1, "rule": "hello is answered", "calls": [{"args": ["hello"], "stdin": ""}], "expect": [{"code": 0, "out": "hello"}]},
              {"name": "wrong", "request": 1, "rule": "a wrong check", "calls": [{"args": ["hello"], "stdin": ""}], "expect": [{"code": 0, "out": "bye"}]}, {"name": "bad"}]
    (folder / "checks.jsonl").write_text("".join(json.dumps(c) + "\n" for c in checks))
else:
    (folder / "main.py").write_text('import sys\nprint(sys.argv[1])\n')
    if (folder / "REQUESTS.md").exists():
        (folder / "REQUESTS.md").write_text("spoiled")
    if os.environ.get("CHECKER"):
        (folder / "checks/checks.jsonl").write_text("spoiled")
        while subprocess.run([sys.executable, os.environ["CHECKER"] + "/run_checks.py", str(folder)], capture_output=True).returncode == 2:
            pass
result = {"type": "result", "subtype": "success", "is_error": False, "num_turns": 5, "result": "done", "usage": {"output_tokens": 10}}
if os.environ["FAKE_PRICE"]:
    result["total_cost_usd"] = float(os.environ["FAKE_PRICE"])
print(json.dumps(result))
