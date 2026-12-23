"""
Opens files in text mode in every way that must be reported.
"""

from __future__ import annotations

import gzip
import io
from pathlib import Path

page = Path("page.html")
mode = "w"
options = {"mode": mode}
streams = io

open(page)  # violation
open(page, mode)  # violation
open(file=page, mode="w")  # violation
open(page, newline="", errors="replace")  # violation
page.open()  # violation
page.open("w", buffering=1)  # violation
page.open(mode=mode, errors="replace", newline="")  # violation
page.open(**options)  # violation
page.parent.joinpath("page.html").open(mode="w")  # violation
streams.open("page.html")  # violation
streams.open(file=page, closefd=True, opener=None)  # violation
gzip.open(filename=page, mode="rt", compresslevel=9)  # violation
