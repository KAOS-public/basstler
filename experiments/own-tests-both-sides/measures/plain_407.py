"""
Runs the lines of #407 with plain pytest on the side before, all missing names taken out at
once: ``python measures/plain_407.py``. Its tests import more new names than
``plain_pytest.py`` takes out, one of them a class others inherit from.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from plain_pytest import (
    REPOSITORY,
    checkout,
    command,
    merge_commit,
    pytest_output,
    without_missing_name,
)

RESULTS = Path(__file__).parents[1] / "results"
STAND_IN = (
    "type('Meta', (type,), {'__getattr__': lambda one, two: two if two.isupper() else "
    "object.__getattribute__(one, two)})"
    "('Missing', (), {'__class_getitem__': classmethod(lambda one, two: one)})"
)
"""
A class with any member an enum could have: what every missing name is bound to.
"""
NEW_MODULE = "import basstler.upstream_reviews.mirror.__main__\n"
"""
An import of a new module that one of the tests names; none of the lines needs it.
"""

if __name__ == "__main__":
    head = merge_commit(407)
    base = command("git", "rev-parse", f"{head}^1", directory=REPOSITORY)
    lines = json.loads((RESULTS / "more-lines.json").read_text(encoding="utf-8"))
    tests = [line["test"] for line in lines if line["pull_request"] == 407]
    with tempfile.TemporaryDirectory(prefix="plain-407-") as temporary:
        directory = Path(temporary) / "before" / "checkout"
        directory.parent.mkdir()
        python = checkout(directory, base, head)
        test_file = directory / "packages/reviews/tests/upstream_reviews/test_action.py"
        test_file.write_text(
            test_file.read_text(encoding="utf-8").replace(NEW_MODULE, ""),
            encoding="utf-8",
        )
        for path in sorted({test.partition("::")[0] for test in tests}):
            text = pytest_output(python, directory, path, "--collect-only")
            while without_missing_name(directory, text, STAND_IN):
                text = pytest_output(python, directory, path, "--collect-only")
        text = "\n".join(pytest_output(python, directory, test) for test in tests)
        changed = command("git", "diff", "HEAD", "--stat", directory=directory)
    (RESULTS / "more-lines-by-hand" / "407.before-names-taken-out.txt").write_text(
        f"{base}\nmissing names are {STAND_IN}\n{text}\n{changed}", encoding="utf-8"
    )
