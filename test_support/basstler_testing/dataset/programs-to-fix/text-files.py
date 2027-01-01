"""
Reads and writes text and bytes through functions and methods named alike, and prints
what each gives.
"""

from __future__ import annotations

import bz2
import codecs
import dbm.dumb
import gzip
import os
import shelve
import subprocess
import zipfile
from codecs import open as open_with_codec
from pathlib import Path


class Box:
    """
    An object whose methods are named as those of a path and take no encoding.
    """

    def open(self, mode: str = "r") -> str:
        """:return: The mode it is given."""
        return mode

    def read_text(self) -> str:
        """:return: What the box holds."""
        return "box"

    def write_text(self, text: str) -> str:
        """:return: The text it is given."""
        return text


def read_annotated(folder: Path, name: str) -> str:
    """
    :return: The text of a file of the folder.
    """
    return (folder / name).read_text()


page = Path("page.txt")
page.write_text("→")
same_page = page.resolve()
archive = zipfile.ZipFile("pages.zip", "w")
binary = "rb"
box = Box()
output = ["printf", "text"]
Path("page.gz").write_bytes(gzip.compress(page.read_bytes()))
Path("page.bz2").write_bytes(bz2.compress(page.read_bytes()))

print(page.read_text(), same_page.read_text(), read_annotated(Path.cwd(), "page.txt"))
print(open(page).read(), page.open().read(), page.open("r").read())
print(open(page, "rb").read(), page.open("rb").read())
print(open(page, binary).read(), open(page, mode=binary).read())
print(open(page, "rb" if page.exists() else "r").read(), page.open(mode=binary).read())
print(gzip.open("page.gz").read(), gzip.open("page.gz", "rt").read())
print(bz2.open("page.bz2", binary).read(), bz2.open("page.bz2", mode="rt").read())
print(codecs.open("page.txt", "rb").read(), open_with_codec("page.txt").read())
print(os.read(os.open("page.txt", os.O_RDONLY), 9), os.close(os.open("page.txt", 0)))
print(archive.open("page.txt", "w").write(b"page"))
print(dict(shelve.open("shelf")), list(dbm.dumb.open("database", "c").keys()))
print(box.open("r"), box.open(), box.read_text(), box.write_text("text"))
print(subprocess.run(output, capture_output=True, text=True).stdout)
print(subprocess.check_output(output), subprocess.check_output(output, errors=None))
print(subprocess.check_output(output).decode("ascii", errors="replace"))
