"""
The ``basstler plan`` commands.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from cyclopts import App

from basstler.exit_codes import ExitCode
from basstler.git.commands import GitCommandRunner
from basstler.github.pull_request_source import GitHubPullRequestSource
from basstler.github.repository import Repository
from basstler.personal_notes.access import NotesRepositoryAccess
from basstler.plan.waits.reading import WaitReader
from basstler.plan.waits.report import WaitReport
from basstler.shell_configuration import PersonalNotesSetting
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its command prints through.
"""


class PlanExitCode(ExitCode):
    """
    What a ``basstler plan`` command's exit status tells its caller.
    """

    SUCCESS = 0
    """
    The command did what it was asked; a failure raises instead.
    """


plan_app = App(name="plan", help="Read every plan of this repository together.")
"""
The ``plan`` command group.
"""


@plan_app.command(name="waits")
def show_waits(
    repository: str | None = None,
    limit: int = 15,
    page: Path | None = None,
    data: Path | None = None,
) -> PlanExitCode:
    """
    Follow what every open plan item waits on to the end, and print the ends, the one
    holding the most items first, each with a way out.

    :param repository: Whose plans to read, as ``owner/name``; this clone's by default.
    :param limit: How many ends to print.
    :param page: Where to write the ends as an HTML page.
    :param data: Where to write the ends as JSON.
    """
    project_root = Path.cwd()
    followed = Repository.from_name_or_remote(
        name=repository, git=GitCommandRunner(working_directory=project_root)
    )
    access = (
        NotesRepositoryAccess.from_clone(
            project_root=project_root, environment=os.environ
        )
        if repository is None
        else None
    )
    with tempfile.TemporaryDirectory() as scratch:
        graph = WaitReader(
            repository=followed,
            notes_repository=followed if access is None else access.notes_repository,
            notes_branch_name=PersonalNotesSetting.BRANCH.resolve(
                project_root=project_root, environment=os.environ
            ),
            pull_requests=GitHubPullRequestSource.from_environment(
                reads_upstream_pull_requests=False
            ),
            scratch=Path(scratch),
        ).read()
        report = WaitReport(graph=graph, repository=followed)
        logger.info(report.text(limit=limit))
        if page is not None:
            TextFile(path=page).write(text=report.html())
        if data is not None:
            TextFile(path=data).write(text=json.dumps(report.to_json(), indent=1))
    return PlanExitCode.SUCCESS
