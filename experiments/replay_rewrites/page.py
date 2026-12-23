"""
Writes the page showing what the default branch's rewrites cost the open pull requests.

Run from the repository's root::

    .venv/bin/python experiments/replay_rewrites/page.py
"""

from __future__ import annotations

from pathlib import Path

import jinja2
from cost import RewriteCost
from cyclopts import run

from basstler.text_file import TextFile

HERE = Path(__file__).parent
"""
The experiment's directory.
"""


def write_page(page: Path = HERE / "rewrites.html") -> None:
    """
    Write the page from the measured tables.

    :param page: Where to.
    """
    environment = jinja2.Environment(
        loader=jinja2.FileSystemLoader(HERE / "templates"),
        autoescape=True,
        undefined=jinja2.StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    template = environment.get_template("rewrites.html.jinja")
    TextFile(path=page).write(text=template.render(cost=RewriteCost()))


if __name__ == "__main__":
    run(write_page)
