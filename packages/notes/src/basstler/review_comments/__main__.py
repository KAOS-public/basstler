"""
Keep the clone's review threads, reviews and pull request comments in its personal
notes: by default, as a session-start hook, those of pull requests updated since the
last collection that no resolve read since; or save and print one pull request's.

Usage::

    "${BASSTLER_PYTHON}" -m basstler.review_comments
    "${BASSTLER_PYTHON}" -m basstler.review_comments save --pull-request <number>
"""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path

from cyclopts import App

from basstler.exit_codes import CommandFailure, ExitCode, StackExitCode
from basstler.github.client import GitHubRestClient
from basstler.github.repository import PullRequestReference
from basstler.locations import ClaudeCodeVariable
from basstler.review_comments.collection import ReviewCommentCollection
from basstler.review_comments.notes import ReviewCommentNotes, ReviewCommentWrite
from basstler.standard_streams import StandardStreamHandler
from basstler.upstream_reviews.readers import ReadSource

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its commands print through.
"""

# %% the command line

app = App(help=__doc__)
"""
The commands: collecting by default, and saving one pull request's comments.
"""


def clone_collection(github: GitHubRestClient) -> ReviewCommentCollection:
    """
    :param github: Reads the clone's repository and who can read it.
    :return: What reads the pull requests of the clone the session works in, and saves
        what was said on them in its notes.
    """
    notes = ReviewCommentNotes.from_clone(
        project_root=Path(
            os.environ.get(ClaudeCodeVariable.PROJECT_DIRECTORY, Path.cwd())
        ),
        environment=os.environ,
        github=github,
    )
    return ReviewCommentCollection(
        notes=notes,
        pull_request_source=ReadSource.detect().reader(
            upstream_repository=notes.repository, fork_owner=notes.repository.owner
        ),
        github=github,
    )


@app.default
def collect() -> StackExitCode:
    """
    Collect the review threads, reviews and comments of the pull requests updated in the
    clone's repository since the last collection.

    :return: :attr:`StackExitCode.SUCCESS`, also when nothing could be collected: the
        line printed says why.
    """
    github = GitHubRestClient()
    if github.found_credential is None:
        logger.info(
            "Review threads, reviews and comments were not collected: no GitHub token "
            "is available."
        )
        return StackExitCode.SUCCESS
    collected = clone_collection(github).collect(now=datetime.now(UTC))
    if collected is None:
        logger.info(
            "Review threads, reviews and comments were not collected: there are no "
            "personal notes."
        )
        return StackExitCode.SUCCESS
    if collected:
        numbers = ", ".join(f"#{pull_request.number}" for pull_request in collected)
        logger.info(
            f"Collected the review threads, reviews and comments of {numbers} and "
            "pushed them to the personal-notes branch."
        )
    return StackExitCode.SUCCESS


@app.command
def save(*, pull_request: int) -> StackExitCode:
    """
    Save and print what was said on one of the clone's own pull requests: its review
    threads, its reviews and the comments on it.

    :param pull_request: The pull request's number on the clone's repository.
    :return: :attr:`StackExitCode.SUCCESS`.
    """
    collection = clone_collection(GitHubRestClient())
    notes = collection.notes
    record = collection.read_record(
        pull_request=PullRequestReference(
            repository=notes.repository, number=pull_request
        ),
        read_at=datetime.now(UTC),
    )
    notes.save(write=ReviewCommentWrite(records=(record,)))
    logger.info(json.dumps(record.to_json(), indent=2))
    return StackExitCode.SUCCESS


def main() -> ExitCode:
    """
    Run the command, ending with the status a refusal carries.

    :return: The process exit code.
    """
    try:
        return app(result_action="return_value")
    except CommandFailure as failure:
        logger.error(f"{failure}")
        return failure.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
