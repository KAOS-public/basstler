"""
Change every place a hand-written fixer finds in a tree of files, on disk.

``python apply_hand_written.py <checker class> <directory of the tree>``
"""

from __future__ import annotations

import sys
from pathlib import Path

from places import HandWrittenPlaces, TreeFiles

from basstler.code_modification.source_file import EditablePythonSourceFile
from basstler.code_rules.fixes import SourceFixer

if __name__ == "__main__":
    name, root = sys.argv[1], Path(sys.argv[2]).resolve()
    paths = TreeFiles(root=root).paths
    fixer = SourceFixer(
        checkers=(HandWrittenPlaces.from_name(name=name, files=paths).checker,)
    )
    for path in paths:
        source_file = EditablePythonSourceFile(path=path)
        fixed = fixer.fix_module(source_file=source_file).result.code
        if fixed != source_file.read():
            source_file.write(text=fixed)
            print(path.relative_to(root).as_posix())
