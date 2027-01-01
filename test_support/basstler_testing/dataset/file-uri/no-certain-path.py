"""
Puts after ``file://`` what may be no absolute path: text, a path changed as text and a
path that is or may be relative.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path, PurePosixPath
from urllib.parse import quote

import basstler

page = Path("page.html").resolve()
listed = Path("pages")
text = "/pages/page.html"
moved = Path("moved.html").resolve()
moved = "/pages/moved.html"

# %% text

quoted = "file://" + quote(page.as_posix())  # violation
quoted_in_place = f"file://{quote(page.as_posix())}"  # violation
stripped = "file:///" + page.as_posix().lstrip("/")  # violation
replaced = "file:///" + str(page).replace("\\", "/")  # violation
optional = "file://" + (str(page) if page else "")  # violation
sliced = "file:///" + str(page)[1:]  # violation
sliced_in_place = f"file:///{page.as_posix()[1:]}"  # violation
converted = "file://" + str(text)  # violation
with_root = f"file:///{text}"  # violation
added_after_root = "file:///" + text  # violation
converted_later = "file://" + str(moved)  # violation
converted_number = "file://" + str(5)  # violation
name = "file:///" + str(page.name)  # violation
name_in_place = f"file://{page.name}"  # violation
stem = f"file://{page.stem}"  # violation
suffix = f"file://{page.suffix}"  # violation
own_file = f"file://{__file__}"  # violation
file_of_a_module = f"file://{basstler.__file__}"  # violation
from_environment = f"file://{os.environ['HOME']}"  # violation
from_arguments = f"file://{sys.argv[1]}"  # violation
interpreter = f"file://{sys.executable}"  # violation

# %% paths that are or may be relative

relative = "file:///" + page.relative_to("/").as_posix()  # violation
relative_in_place = f"file:///{page.relative_to('/')}"  # violation
relative_page = f"file://{Path('page.html')}"  # violation
relative_join = f"file://{Path('pages') / text}"  # violation
relative_text = f"file://{Path(os.path.relpath(text))}"  # violation
relative_name = "file://" + str(listed)  # violation
relative_name_as_posix = "file://" + listed.as_posix()  # violation
built_from_text = "file://" + str(Path(text))  # violation
of_a_pure_path = "file://" + PurePosixPath("page.html").as_posix()  # violation
beside = "file://" + str(listed.parent)  # violation
renamed = f"file://{listed.with_name('page.html')}"  # violation


def url_of(page: Path) -> str:
    """
    :param page: A path that shares its name with an absolute one.
    :return: Its location.
    """
    return "file://" + str(page)  # violation
