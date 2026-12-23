"""Lists what each run could read of the project's own rules, and how many runs asked for it.

Usage: guides.py CASES_FILE FOLDERS RUNS_FOLDER GUIDES_FILE
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path, PurePosixPath

NAMES = ("agents", "claude", "gemini", "contributing", "copilot-instructions")
"""The names, in small letters and without ending, of files that hold a project's rules."""


def main() -> None:
    """Writes the files with rules of every project, as the runs found them."""
    cases = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    folders, runs = Path(sys.argv[2]), Path(sys.argv[3])
    found = {}
    for case in cases:
        listed = subprocess.run(["git", "-C", str(folders / case["key"]), "ls-files"], check=True, capture_output=True, encoding="utf-8").stdout.splitlines()  # fmt: skip
        guides = [one for one in listed if PurePosixPath(one).stem.lower() in NAMES]
        steps = [json.dumps(json.loads(run.read_text(encoding="utf-8"))["steps"]).lower() for run in sorted(runs.glob(f"{case['key']}-[SRB].json"))]  # fmt: skip
        found[case["key"]] = {
            "files of the project": len(listed),
            "files with rules": len(guides),
            "of them at the top": [one for one in guides if one.count("/") == 0 or one.startswith(".github/")],
            "runs": len(steps),
            "runs that asked for one": sum(any(f"{name}." in text for name in NAMES) for text in steps),
        }  # fmt: skip
    Path(sys.argv[4]).write_text(json.dumps(found, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
