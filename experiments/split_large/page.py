"""
Writes the page that leads a reader through a row.

Run from the repository's root::

    .venv/bin/python experiments/split_large/page.py CUT PARTS_FILE OUTPUT
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

import jinja2
from cut_description import CutDescription, Judgement, Part
from cyclopts import run
from measure import MeasuredPart, MeasuredRow

from basstler.text_file import TextFile

TEMPLATES = Path(__file__).parent / "templates"
"""
Where the page's template is.
"""


class FirstScreen(HTMLParser):
    """
    Collects the words a page shows in its header.
    """

    def __init__(self) -> None:
        """
        Start outside the header, with no words.
        """
        super().__init__()
        self.is_inside = False
        self.words: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """
        Notice the header's start.

        :param tag: The element that starts.
        :param attrs: Its attributes.
        """
        self.is_inside = self.is_inside or tag == "header"

    def handle_endtag(self, tag: str) -> None:
        """
        Notice the header's end.

        :param tag: The element that ends.
        """
        self.is_inside = self.is_inside and tag != "header"

    def handle_data(self, data: str) -> None:
        """
        Keep the words shown in the header.

        :param data: Text of the page.
        """
        if self.is_inside:
            self.words += data.split()


@dataclass(frozen=True, kw_only=True)
class NumberedPart:
    """
    A part as the page shows it.
    """

    number: int
    """
    Its place in the row, from one.
    """

    described: Part
    """
    What the description says of it.
    """

    measured: MeasuredPart
    """
    How large it is.
    """

    is_used: bool
    """
    Whether anything in the pull request uses it.
    """


@dataclass(frozen=True, kw_only=True)
class PartsPage:
    """
    The page of one row.
    """

    description: CutDescription
    """
    The cut.
    """

    row: MeasuredRow
    """
    The row's sizes.
    """

    @property
    def parts(self) -> tuple[NumberedPart, ...]:
        """
        The parts in reading order.
        """
        below = () if self.description.below is None else (self.description.below,)
        described = (*below, *self.description.parts)
        names = [part.name for part in described]
        last_used = names.index(self.description.stop_after or names[-1])
        return tuple(
            NumberedPart(
                number=index + 1,
                described=part,
                measured=measured,
                is_used=index <= last_used,
            )
            for index, (part, measured) in enumerate(
                zip(described, self.row.parts, strict=True)
            )
        )

    def html(self) -> str:
        """
        :return: The page.
        """
        parts = self.parts
        used = [part for part in parts if part.is_used]
        environment = jinja2.Environment(
            loader=jinja2.FileSystemLoader(TEMPLATES.as_posix()),
            autoescape=jinja2.select_autoescape(["html", "jinja"]),
            trim_blocks=True,
            lstrip_blocks=True,
        )
        return environment.get_template("parts.html.jinja").render(
            source=self.description.source,
            row=self.row,
            parts=parts,
            used=used,
            waiting=parts[len(used) :],
            deciding=[
                part for part in parts if part.measured.judgement is Judgement.DECIDE
            ],
            largest=max(part.measured.read_lines for part in parts),
            Judgement=Judgement,
        )

    def first_screen_words(self) -> tuple[str, ...]:
        """
        :return: Every word and number of the page's first screen.
        """
        screen = FirstScreen()
        screen.feed(self.html())
        return tuple(screen.words)


def write(cut: Path, parts: Path, output: Path) -> None:
    """
    Write the page.

    :param cut: The description's file.
    :param parts: The file ``measure.py parts`` wrote for it.
    :param output: The page written.
    """
    page = PartsPage(
        description=CutDescription.from_file(path=cut),
        row=MeasuredRow.from_json(data=json.loads(TextFile(path=parts).read())),
    )
    TextFile(path=output).write(text=page.html())
    print(f"words on the first screen: {len(page.first_screen_words())}")


if __name__ == "__main__":
    run(write)
