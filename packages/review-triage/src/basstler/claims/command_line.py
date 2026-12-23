"""
The ``basstler claims`` command: what a change's tests prove.
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Annotated

from cyclopts import App, Parameter

from basstler.claims.breaks import BreakChoice
from basstler.claims.document import BreakVerdict, ClaimsDocument, TestClaimKind
from basstler.claims.investigation import Investigation
from basstler.git.commands import GitCommandRunner
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which prints the command's answer.
"""

claims_app = App(
    name="claims", help="Say what a change's tests prove, by running them."
)
"""
The command.
"""

PAGE_TEMPLATE = Path(__file__).with_name("page.html")
"""
The page, with a place for the document.
"""

DOCUMENT_PLACE = "/*claims document*/null"
"""
Where the page takes the document.
"""

# %% the two commits


@dataclass(frozen=True, kw_only=True)
class ChangeEnds:
    """
    The two commits of a change and what it is called.
    """

    title: str
    """
    What it is called.
    """

    base: str
    """
    The base commit.
    """

    head: str
    """
    The head commit.
    """

    @classmethod
    def of_pull_request(
        cls, *, git: GitCommandRunner, number: int, remote: str
    ) -> ChangeEnds:
        """
        :param remote: The remote the pull request is on.
        :return: Its merge commit and that commit's first parent once merged, otherwise
            its head and where it left the default branch.
        """
        git.run("fetch", "--quiet", remote, "HEAD")
        landed = git.run("rev-parse", "FETCH_HEAD").strip()
        title = f"Pull request #{number}"
        merges = git.run(
            "log",
            "--merges",
            "--format=%H",
            "--fixed-strings",
            f"--grep=Merge pull request #{number} from",
            landed,
        ).split()
        if merges:
            return cls(
                title=title,
                base=git.commit_at(reference=f"{merges[0]}^1"),
                head=merges[0],
            )
        git.run("fetch", "--quiet", remote, f"refs/pull/{number}/head")
        head = git.run("rev-parse", "FETCH_HEAD").strip()
        return cls(
            title=title, base=git.merge_base(first=landed, second=head), head=head
        )


# %% the command


@claims_app.default
def write_claims(
    *change: Annotated[
        str, Parameter(help="A pull request's number, or a base and a head commit.")
    ],
    output: Path = Path("claims"),
    way: BreakChoice = BreakChoice.CHOSEN,
    minutes: float = 9.0,
    remote: str = "origin",
) -> None:
    """
    Run a change's tests on both its commits, break its changed lines, and write what
    that proves as a page and as JSON.

    :param change: A pull request's number, or a base and a head commit.
    :param output: Where to write, without the suffix.
    :param way: How the breaks are chosen.
    :param minutes: How long it may take before the breaks left are not tried.
    :param remote: The remote a pull request is on.
    """
    git = GitCommandRunner(working_directory=Path.cwd())
    ends = (
        ChangeEnds.of_pull_request(git=git, number=int(change[0]), remote=remote)
        if len(change) == 1
        else ChangeEnds(
            title=f"{change[0]}..{change[1]}",
            base=git.commit_at(reference=change[0]),
            head=git.commit_at(reference=change[1]),
        )
    )
    document = Investigation(
        git=git,
        title=ends.title,
        base=ends.base,
        head=ends.head,
        ways=(way,),
        minutes=minutes,
        report=logger.info,
    ).document()
    write_document(document=document, output=output)
    logger.info(summary_of(document=document))


def write_document(*, document: ClaimsDocument, output: Path) -> None:
    """
    Write *document* as ``.json`` and as a page that needs no other file.
    """
    text = json.dumps(asdict(document), indent=1)
    TextFile(path=output.with_suffix(".json")).write(text=text + "\n")
    TextFile(path=output.with_suffix(".html")).write(
        text=TextFile(path=PAGE_TEMPLATE)
        .read()
        .replace(DOCUMENT_PLACE, text.replace("</", "<\\/"))
    )


def summary_of(*, document: ClaimsDocument) -> str:
    """
    :return: How many claims of each kind *document* holds.
    """
    breaks = [one for function in document.functions for one in function.breaks]
    return "\n".join(
        (
            document.title,
            "  tests: "
            + ", ".join(
                f"{sum(one.kind is kind for one in document.tests)} {kind.value}"
                for kind in TestClaimKind
            ),
            "  breaks: "
            + ", ".join(
                f"{sum(one.verdict is verdict for one in breaks)} {verdict.value}"
                for verdict in BreakVerdict
            ),
            f"  seconds: {document.seconds}",
        )
    )


def main() -> None:
    """
    Run the command.
    """
    claims_app(sys.argv[1:])


if __name__ == "__main__":
    main()
