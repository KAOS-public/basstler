"""
A page as plain text: what a reader sees who opens the code change of every changed step
and leaves the folded steps folded.

Usage: python experiments/flows-from-tests/page_text.py <page> [--open]
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

from basstler.text_file import TextFile

VOID_TAGS = frozenset({"meta", "br"})
"""
The tags the page never closes.
"""

LINE_TAGS = frozenset({"p", "h1", "h2", "li", "summary", "div", "pre", "ul", "section"})
"""
The tags that start a line of their own.
"""


@dataclass(eq=False)
class PageElement:
    """
    One element of the page.
    """

    tag: str
    """
    The name of its tag.
    """

    attributes: dict[str, str | None]
    """
    What its tag says.
    """

    contents: list[PageElement | str] = field(default_factory=list)
    """
    What it holds.
    """


class PageReader(HTMLParser):
    """
    Reads a page into its elements.
    """

    def __init__(self) -> None:
        """
        Start with an empty page.
        """
        super().__init__()
        self.open_elements = [PageElement("page", {})]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """
        Open an element inside the last open one.
        """
        element = PageElement(tag, dict(attrs))
        self.open_elements[-1].contents.append(element)
        if tag not in VOID_TAGS:
            self.open_elements.append(element)

    def handle_endtag(self, tag: str) -> None:
        """
        Close the last open element.
        """
        self.open_elements.pop()

    def handle_data(self, data: str) -> None:
        """
        Add text to the last open element.
        """
        self.open_elements[-1].contents.append(data)


@dataclass
class TextWriter:
    """
    Writes elements as indented lines.
    """

    opens_everything: bool
    """
    Whether folded steps are opened too.
    """

    lines: list[str] = field(default_factory=lambda: [""])
    """
    The lines so far.
    """

    def write(self, element: PageElement, depth: int) -> None:
        """
        Write what *element* holds, *depth* lists deep.
        """
        if element.tag in ("style", "title"):
            return
        if element.tag == "pre":
            for line in element.contents:
                self.lines.append("  " * depth + "    | " + "".join(line.contents))
            self.lines.append("")
            return
        if element.tag in LINE_TAGS:
            self.lines.append("  " * depth)
        if element.tag == "h2":
            self.lines[-1] += "## "
        is_folded = (
            element.tag == "details"
            and "open" not in element.attributes
            and element.attributes.get("class") != "code"
            and not self.opens_everything
        )
        for content in element.contents:
            if isinstance(content, str):
                words = " ".join(content.split())
                if words:
                    self.lines[-1] += words + " "
            elif not is_folded or content.tag == "summary":
                self.write(content, depth + (content.tag == "ul"))
        if is_folded:
            self.lines[-1] += "[folded: more steps inside]"


def page_text(page: Path, opens_everything: bool = False) -> str:
    """
    :return: The page as text.
    """
    reader = PageReader()
    reader.feed(TextFile(path=page).read())
    writer = TextWriter(opens_everything)
    writer.write(reader.open_elements[0], 0)
    return "\n".join(line.rstrip() for line in writer.lines if line.strip()) + "\n"


if __name__ == "__main__":
    print(page_text(Path(sys.argv[1]), "--open" in sys.argv), end="")
