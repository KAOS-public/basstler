"""
Puts paths, hosts and texts after ``file://`` and prints each URL.
"""

from __future__ import annotations

import os
from pathlib import Path, PurePosixPath
from urllib.parse import quote

root = Path("root").resolve()
page = Path("page.html")
name = "root"

print("file://" + str(root), "file://" + root.as_posix(), f"file://{root.as_posix()}")
print(f"file://{root}", f"file://{root / name}", f"file://{root.parent}")
print("file://" + root.as_posix() + "/page.html", f"file://{root}/page.html")
print(f"file://{page.resolve()}", "file://" + str(page.absolute()))
print("file://" + str(page), f"file://{page.as_posix()}", f"file://{str(page)}")
print("file://" + page.name, f"file://{page.name}", f"file://{page.stem}")
print("file://" + quote("/pages/a b.html"), f"file:///{quote('pages/a b.html')}")
print("file:///" + root.relative_to("/").as_posix(), "file:///" + str(root)[1:])
print("file://" + PurePosixPath("page.html").as_posix(), "file://" + name + "/page")
print("file://" + str(Path(os.path.relpath(root))), f"file://{os.path.relpath(root)}")
