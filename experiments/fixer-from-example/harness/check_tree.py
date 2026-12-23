"""
Run the static check on a tree a rule was applied to, against the tree before it.

``python check_tree.py <tree before> <tree after> <record.json>`` adds the problems to
the record :mod:`apply_rule` wrote.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from places import TreeFiles

from basstler.code_learning.checks import FileChange, RepositoryRun
from basstler.text_file import TextFile

if __name__ == "__main__":
    before, after, record_path = (Path(argument) for argument in sys.argv[1:])
    record = json.loads(TextFile(path=record_path).read())
    run = RepositoryRun(
        changes=tuple(
            FileChange(
                path=Path(name),
                before=TextFile(path=before / name).read(),
                after=TextFile(path=after / name).read(),
                is_finished=name not in record["unfinished_files"],
                places=(),
                refused=(),
            )
            for name in record["changed_files"]
        ),
        searched=tuple(TreeFiles(root=before.resolve()).paths),
    )
    record["problems"] = [
        *(f"the rule stopped with an error: {crash}" for crash in record["crashes"]),
        *run.problems(),
    ]
    TextFile(path=record_path).write(text=json.dumps(record, indent=1))
