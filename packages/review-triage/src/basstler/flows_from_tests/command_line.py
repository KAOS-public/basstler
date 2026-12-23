"""
The ``basstler flows`` command: drawing what a change does to the flows existing tests run.
"""

from __future__ import annotations

from pathlib import Path

from cyclopts import App

from basstler.exit_codes import ExitCode
from basstler.flows_from_tests.flows_document import DocumentWriter, FlowsPage
from basstler.flows_from_tests.locations import FlowsOutput
from basstler.flows_from_tests.pull_request_flows import PullRequestFlows
from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its command prints through.
"""


class FlowsExitCode(ExitCode):
    """
    What the ``basstler flows`` command's exit status means.
    """

    SUCCESS = 0
    """
    The page and the document were written.
    """


flows_app = App(
    name="flows",
    help="Draw what a change does to the flows the repository's own tests run.",
)
"""
The ``flows`` command.
"""


@flows_app.default
def draw_flows(
    base: str, head: str, *, output: Path | None = None, title: str | None = None
) -> FlowsExitCode:
    """
    Write one page and one JSON document showing which steps a change adds, removes,
    edits or reorders, in a few flows that existing tests run.

    :param base: The commit the change starts from.
    :param head: The commit the change ends at.
    :param output: The directory they are written into, the current one by default.
    :param title: The page's heading, naming both commits by default.
    :return: :attr:`FlowsExitCode.SUCCESS`; a failure raises instead.
    """
    git = GitCommandRunner(working_directory=Path.cwd())
    base_commit, head_commit = (
        GitCommit(object_hash=git.commit_at(reference=reference))
        for reference in (base, head)
    )
    observation, flows = PullRequestFlows(
        git=git, base=base_commit, head=head_commit
    ).compared()
    document = DocumentWriter(observation=observation).document(
        base=base_commit.object_hash, head=head_commit.object_hash, flows=flows
    )
    directory = output or Path.cwd()
    directory.mkdir(parents=True, exist_ok=True)
    page = FlowsPage(
        document=document,
        title=title or f"What changed from {document.base[:8]} to {document.head[:8]}",
    )
    for name, text in (
        (FlowsOutput.PAGE, page.html()),
        (FlowsOutput.DOCUMENT, document.json_text()),
    ):
        path = directory / name
        TextFile(path=path).write(text=text)
        logger.info(path.as_posix())
    return FlowsExitCode.SUCCESS
