"""
Writes the measured files so that they may be read by anyone.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from markupsafe import escape

from basstler.text_file import TextFile

DIRECTORY = Path(__file__).parent
"""
Where the page is written, and the data beside it.
"""

DATA = DIRECTORY / "data"
"""
Where the measured numbers are written.
"""


@dataclass(frozen=True, kw_only=True)
class PublicFiles:
    """
    The files of the experiment, written without what the runner says to withhold.
    """

    withheld_words: tuple[str, ...]
    """
    Words that name something private; a text holding one is replaced as a whole.
    """

    def without(self, *, content: str, texts: Iterable[str]) -> str:
        """
        :param content: A page or a JSON document.
        :param texts: The item titles and keys it may hold.
        :return: The content, each text that holds a withheld word replaced.
        """
        for text in sorted(set(texts), key=len, reverse=True):
            if any(word in text for word in self.withheld_words):
                for written in (text, str(escape(text))):
                    content = content.replace(written, "(withheld)")
        return content

    def write_page(self, *, content: str, texts: Iterable[str]) -> None:
        """
        :param content: The page.
        :param texts: The item titles and keys it may hold.
        """
        TextFile(path=DIRECTORY / "waits.html").write(
            text=self.without(content=content, texts=texts)
        )

    def write_data(
        self, *, name: str, content: object, texts: Iterable[str] = ()
    ) -> None:
        """
        :param name: A file of :data:`DATA`.
        :param content: What to write into it as JSON.
        :param texts: The item titles and keys it may hold.
        """
        TextFile(path=DATA / name).write(
            text=self.without(content=json.dumps(content, indent=1), texts=texts) + "\n"
        )
