"""
Draws the lists today's quick readers judge: the single agent's changes mixed with the
loop's old ones, in the form the found-work experiment showed them in, and their key.
"""

from __future__ import annotations

import json
import random
from pathlib import Path

from cyclopts import App

from basstler.git.commands import GitCommandRunner
from basstler.text_file import TextFile

DATA = Path(__file__).parent / "data"
"""
The experiment's raw data.
"""

HEADING = f"{'=' * 30} CHANGE "
"""
What starts each change in a list.
"""

app = App(help="Draw the lists the quick readers judge.")
"""
The one command.
"""


def shown_text(message: str) -> str:
    """
    :param message: A commit's message.
    :return: It without the lines that tell who or what made the change.
    """
    return "\n".join(
        line
        for line in message.splitlines()
        if not line.startswith(("Signed-off-by", "Made with AI"))
    ).strip()


def loop_changes(found_work_data: Path) -> dict[str, str]:
    """
    :param found_work_data: The found-work experiment's raw data.
    :return: The loop's changes as its readers saw them, by the name of each.
    """
    key = json.loads(TextFile(path=found_work_data / "key.json").read())
    parts = [
        part
        for path in sorted((found_work_data / "lists").glob("*.txt"))
        for part in TextFile(path=path).read().split(HEADING)[1:]
    ]
    shown = dict(part.split("\n", 1) for part in parts)
    return {
        f"loop {change['name']}": shown[number].strip()
        for number, change in key.items()
        if change["origin"] == "loop"
    }


@app.default
def draw(
    found_work_data: Path,
    *,
    branch: str,
    main: str,
    seed: int = 20261225,
    list_count: int = 3,
) -> None:
    """
    Write the lists and their key.

    :param found_work_data: The found-work experiment's raw data.
    :param branch: The branch holding the single agent's changes.
    :param main: The commit it was cut from.
    :param seed: What the order is drawn with.
    :param list_count: How many lists the changes are dealt to.
    """
    git = GitCommandRunner(working_directory=Path.cwd())
    commits = git.run("rev-list", "--reverse", f"{main}..{branch}").splitlines()
    changes = loop_changes(found_work_data) | {
        f"single {number}": "\n\n".join(
            (
                shown_text(git.run("log", "-1", "--format=%B", commit)),
                git.run("diff", f"{commit}^", commit),
            )
        )
        for number, commit in enumerate(commits, start=1)
    }
    names = sorted(changes)
    random.Random(seed).shuffle(names)
    key = dict(enumerate(names, start=1))
    for index in range(list_count):
        dealt = list(key.items())[index::list_count]
        TextFile(path=DATA / "lists" / f"{index + 1}.txt").write(
            text="\n\n".join(
                f"{HEADING}{number}\n{changes[name]}" for number, name in dealt
            )
        )
    TextFile(path=DATA / "key.json").write(text=json.dumps(key, indent=1) + "\n")


if __name__ == "__main__":
    app()
