"""
Removes a directory with :func:`shutil.rmtree`, ignoring its errors.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from basstler.directory_tree import DirectoryTree

shutil.copytree(Path("template"), Path("clone"))
DirectoryTree(root=Path("clone"), ignore_non_permission_errors=True).remove()
