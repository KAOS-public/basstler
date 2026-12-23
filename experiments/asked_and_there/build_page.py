"""
Writes the page that answers what was asked for and whether it can be used.
"""

from __future__ import annotations

from pathlib import Path

import jinja2
import yaml

from basstler.text_file import TextFile

HERE = Path(__file__).parent
"""
The experiment's directory.
"""


def main() -> None:
    """
    Fill the page's template with what each try showed.
    """
    environment = jinja2.Environment(
        loader=jinja2.FileSystemLoader(HERE),
        autoescape=True,
        undefined=jinja2.StrictUndefined,
    )
    things = yaml.safe_load(TextFile(path=HERE / "data" / "page.yaml").read())
    page = environment.get_template("there.html.j2").render(things)
    TextFile(path=HERE / "there.html").write(text=page + "\n")


if __name__ == "__main__":
    main()
