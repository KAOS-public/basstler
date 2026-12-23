"""
Draws the page on which a person judges every kept change.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from html import escape
from pathlib import Path

from basstler.git.commands import GitCommandRunner
from basstler.text_file import TextFile
from draw_list import DATA, Origin
from measure import RawData

HERE = Path(__file__).parent
"""
The experiment's directory.
"""


class Answer(StrEnum):
    """
    What a person can say about a change.
    """

    MERGE = "would merge"
    NOT_WORTH_IT = "not worth it"
    WRONG = "wrong"


class LineClass(StrEnum):
    """
    How one line of a change is coloured.
    """

    ADDED = "added"
    REMOVED = "removed"
    PLACE = "place"
    FILE = "file"
    PLAIN = "plain"

    @classmethod
    def from_line(cls, line: str) -> LineClass:
        """
        :param line: A line of git's output.
        :return: How to colour it.
        """
        starts = {
            "diff ": cls.FILE,
            "+++": cls.PLACE,
            "---": cls.PLACE,
            "@@": cls.PLACE,
            "+": cls.ADDED,
            "-": cls.REMOVED,
        }
        return next(
            (kind for start, kind in starts.items() if line.startswith(start)),
            cls.PLAIN,
        )


@dataclass(frozen=True, kw_only=True)
class Card:
    """
    One kept change on the page.
    """

    commit: str
    """
    The commit's short name.
    """

    worth: float
    """
    The mean worth its readers gave it.
    """

    goes_wrong: str
    """
    What goes wrong today, in one sentence.
    """

    see_it: str
    """
    How to see it.
    """

    how_often: str
    """
    How often it occurs in this repository's own data.
    """

    remark: str
    """
    What the owner has to know before merging, or nothing.
    """

    is_landed: bool
    """
    Whether it is on main already.
    """

    repair: str | None = None
    """
    The later commit that belongs to it, if a fault was found in it after it was kept.
    """

    @property
    def commits(self) -> tuple[str, ...]:
        """
        Every commit it consists of.
        """
        return (self.commit, self.repair) if self.repair else (self.commit,)

    def render(self, *, git: GitCommandRunner) -> str:
        """
        :return: The card's HTML.
        """
        title, _, text = git.run("log", "-1", "--format=%B", self.commit).partition(
            "\n"
        )
        added, removed = self.count_lines(git=git)
        lines = "".join(
            f'<span class="{LineClass.from_line(line)}">{escape(line) or " "}</span>'
            for line in git.run("show", "--format=", *self.commits).strip().splitlines()
        )
        buttons = "".join(
            f'<button data-answer="{answer}" aria-pressed="false">{answer}</button>'
            for answer in Answer
        )
        remark = f'<p class="flag">{escape(self.remark)}</p>' if self.remark else ""
        description = text.split("Made with AI")[0].strip()
        return f"""<article data-commit="{self.commit}">
<h2>{escape(title)}</h2>
<p><span class="label">Today:</span> {escape(self.goes_wrong)}</p>
<p><span class="label">See it:</span> {escape(self.see_it)}</p>
<p><span class="label">How often:</span> {escape(self.how_often)}</p>
{remark}<p class="facts">+{added} -{removed} lines, tests included; commit {" and ".join(self.commits)}</p>
<details><summary>The pull request's text</summary><p class="text">{escape(description)}</p></details>
<details><summary>The change</summary><pre class="change">{lines}</pre></details>
<div class="choices">{buttons}</div>
</article>"""

    def count_lines(self, *, git: GitCommandRunner) -> tuple[int, int]:
        """
        :return: How many lines it adds and how many it removes.
        """
        counts = [
            line.split("\t")[:2]
            for line in git.run(
                "show", "--format=", "--numstat", *self.commits
            ).splitlines()
            if line
        ]
        return sum(int(row[0]) for row in counts), sum(int(row[1]) for row in counts)


def draw() -> None:
    """
    Write the page: the changes still open first, and among them the highest worth.
    """
    git = GitCommandRunner(working_directory=Path.cwd())
    data = RawData(directory=DATA)
    worths = {
        change.name: change.worth
        for origin in (Origin.KNOWN, Origin.LOOP)
        for change in data.changes_from(origin)
    }
    page = data.parse("page.json")
    commits = data.parse("known_commits.json") | data.parse("loop_commits.json")
    cards = [
        Card(
            commit=commits[number],
            worth=worths.get(number, 0),
            is_landed=number in page["landed"],
            **words,
        )
        for number, words in page["cards"].items()
    ]
    cards.sort(key=lambda card: (card.is_landed, -card.worth))
    html = TextFile(path=HERE / "found_template.html").read()
    parts = {
        "COUNT": str(len(cards)),
        "INTRODUCTION": page["introduction"],
        "OPEN": str(sum(not card.is_landed for card in cards)),
        "CARDS": "\n".join(card.render(git=git) for card in cards),
    }
    for name, part in parts.items():
        html = html.replace(f"<!--{name}-->", part)
    TextFile(path=HERE / "found.html").write(text=html)


if __name__ == "__main__":
    draw()
