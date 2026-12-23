"""
Change every place a learned rule finds in a tree of files, on disk.

``python apply_rule.py <rule.py> <directory of the tree> <record.json>``
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from places import Crashes, TreeFiles

from basstler.code_learning.rule_file import RuleFile
from basstler.code_learning.rules import RuleTarget
from basstler.code_modification.source_file import EditablePythonSourceFile
from basstler.text_file import TextFile

if __name__ == "__main__":
    rule_path, root, record_path = (Path(argument) for argument in sys.argv[1:])
    rule = RuleFile(path=rule_path).load()
    crashes = Crashes()
    changed: list[str] = []
    unfinished: list[str] = []
    refused = 0
    for path in TreeFiles(root=root.resolve()).paths:
        source = EditablePythonSourceFile(path=path).read()
        if not rule.may_apply(source=source):
            continue
        relative = path.relative_to(root.resolve()).as_posix()
        with crashes:
            applied = rule.applied(target=RuleTarget.from_path(path=path))
            refused += len(applied.undecided)
            if not applied.is_finished:
                unfinished.append(relative)
            if applied.module.code != source:
                TextFile(path=path).write(text=applied.module.code)
                changed.append(relative)
    TextFile(path=record_path).write(
        text=json.dumps(
            {
                "changed_files": changed,
                "unfinished_files": unfinished,
                "refused_places": refused,
                "crashes": crashes.noted,
            },
            indent=1,
        )
    )
