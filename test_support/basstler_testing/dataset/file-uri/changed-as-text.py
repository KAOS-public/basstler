"""
Builds file URLs from text, from paths changed as text and from relative paths, none of
which has a URL of its own.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from urllib.parse import quote

page = Path("page.html").resolve()
quoted = "file://" + quote(page.as_posix())
interpolated = f"file://{quote(page.as_posix())}"
stripped = "file:///" + page.as_posix().lstrip("/")
replaced = "file:///" + str(page).replace("\\", "/")
optional = "file://" + (str(page) if page else "")
sliced = "file:///" + str(page)[1:]
sliced_posix = "file:///" + page.as_posix()[1:]
sliced_in_place = f"file:///{str(page)[1:]}"
sliced_posix_in_place = f"file:///{page.as_posix()[1:]}"
relative = "file:///" + page.relative_to("/").as_posix()
relative_in_place = f"file:///{page.relative_to('/')}"
relative_page = f"file://{Path('page.html')}"
converted = "file://" + str(quote("page.html"))
name = "file:///" + str(page.name)
added_as_it_is = "file://" + quoted
own_file = f"file://{__file__}"
from_environment = f"file://{os.environ['HOME']}"
from_arguments = f"file://{sys.argv[1]}"
interpreter = f"file://{sys.executable}"
