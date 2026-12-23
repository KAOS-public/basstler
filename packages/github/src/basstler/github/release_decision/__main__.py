"""
Print the release label a change asks for, with its reasons, from its base and its head
commit alone.
"""

from __future__ import annotations

from pathlib import Path

from cyclopts import App

from basstler.git.commands import GitCommandRunner
from basstler.git.commit_range import CommitRange
from basstler.github.release_decision.decision import ReleasePolicy
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its command prints through.
"""

app = App(help=__doc__)
"""
The command.
"""


@app.default
def print_release_decision(
    base: str, head: str = "HEAD", *, checkout: Path = Path()
) -> None:
    """
    Print the release label the change from *base* to *head* asks for, and why.

    :param base: The commit the change starts from.
    :param head: The commit the change ends at.
    :param checkout: A checkout of the repository holding both commits.
    """
    git = GitCommandRunner(working_directory=checkout)
    commits = CommitRange(
        git=git,
        base_commit=git.commit_at(reference=base),
        head_commit=git.commit_at(reference=head),
    )
    logger.info(ReleasePolicy().decide_for_commits(commits=commits).text)


if __name__ == "__main__":
    app()
