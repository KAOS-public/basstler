"""
The files and directories the review triage names.
"""

from __future__ import annotations

from pathlib import Path

from basstler.locations import (
    INSTALLED_PACKAGE,
    BasstlerRepositoryFile,
    BasstlerRepositoryLocation,
    PathEnumeration,
    ProjectFile,
    ProjectLocation,
    RepositoryStateFile,
    RepositoryStateLocation,
    ShippedPath,
    ActionsWorkflowFile,
    WorkflowLocation,
)


class ReviewTriageLocation(PathEnumeration):
    """
    The files the review triage reads beside its modules.
    """

    MARK_FILES_AS_VIEWED_TEMPLATE = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "review_triage_mark_files_viewed.graphql.jinja"
    )
    """
    The GraphQL mutation marking several files of a pull request viewed in one request.
    """

    REPORT_TEMPLATE = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "review_triage_report.md.jinja"
    )
    """
    The Markdown report of which files of a pull request need review.
    """

    PULL_REQUEST_FILES = INSTALLED_PACKAGE.shipped(
        path=Path("review_triage") / "pull_request_files.graphql"
    )
    """
    The GraphQL query reading one page of the files GitHub lists in a pull request,
    with its head commit.
    """

    MECHANICAL_SUMMARY_TEMPLATE = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "review_triage_mechanical_summary.md.jinja"
    )
    """
    The Markdown summary of the changes a pull request's mechanical commit makes.
    """

    SUMMARY_TEMPLATE = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "review_triage_summary.md.jinja"
    )
    """
    The sentence of the report counting the files that need review.
    """

    MARK_VIEWED_SETUP_TEMPLATE = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "review_triage_mark_viewed_setup.md.jinja"
    )
    """
    The report of setting a repository's Actions up to mark files viewed.
    """

    MARK_VIEWED_CALLER_TEMPLATE = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "review_triage_mark_viewed_caller.yml"
    )
    """
    The workflow installed on a user's repository that calls basstler's reusable
    workflow marking files viewed.
    """


class ReviewTriageStateLocation(RepositoryStateFile):
    """
    The review triage's scratch state.
    """

    VIEWED_MARKING_STAMP = RepositoryStateLocation.DIRECTORY / "viewed-marked-head"
    """
    The pull request the files were last marked viewed on, and the head commit they
    were marked at.
    """

    VIEWED_CHECKPOINTS = RepositoryStateLocation.DIRECTORY / "viewed-checkpoints"
    """
    The head commit each pull request's files were last seen viewed at, in a file per
    pull request under its repository's owner and name.
    """


class ReviewTriageNotesLocation(ProjectFile):
    """
    What the review triage keeps on the personal-notes branch.
    """

    VIEWED_CHECKPOINTS = ProjectLocation.PERSONAL_NOTES / "viewed-checkpoints"
    """
    The same files as :attr:`ReviewTriageStateLocation.VIEWED_CHECKPOINTS`, for every
    clone and session of the viewer.
    """


class ReviewTriageWorkflowLocation(ActionsWorkflowFile):
    """
    The workflows that mark a pull request's files viewed.
    """

    REUSABLE_MARK_VIEWED = WorkflowLocation.DIRECTORY / "review-triage-mark-viewed.yml"
    """
    basstler's reusable workflow that marks a pull request's mechanical files viewed.
    """


class ReviewTriageRepositoryLocation(BasstlerRepositoryFile):
    """
    The files of basstler's own repository the review triage names.
    """

    README = BasstlerRepositoryLocation.DOCUMENTATION / "review-triage" / "README.md"
    """
    How to use the review triage and set up marking files viewed.
    """


class SinglePackageLocation(PathEnumeration):
    """
    Where the package kept its modules and tests before the workspace split it into a
    directory per distribution, relative to the checkout's root.
    """

    SOURCE = Path("src") / "basstler"
    """
    The package itself.
    """

    PACKAGE_INITIALIZER = SOURCE / "__init__.py"
    """
    The initializer of the package, which a namespace package does without.
    """

    PACKAGE_MAP = SOURCE / "package_map.py"
    """
    The module declaring which distribution ships each module.
    """

    LOCATIONS = SOURCE / "locations.py"
    """
    The module naming every file the package reads, its templates among them.
    """

    TEMPLATES = SOURCE / "templates"
    """
    The templates of every distribution.
    """

    TESTS = Path("tests")
    """
    The tests of every distribution, as one package.
    """

    TESTS_INITIALIZER = TESTS / "__init__.py"
    """
    The initializer of the tests' package.
    """

    SHARED_FIXTURES = TESTS / "conftest.py"
    """
    The fixtures every test can use.
    """

    DATASET = TESTS / "dataset"
    """
    The files the tests read.
    """

    TEST_CONSTANTS = TESTS / "constants"
    """
    The names and paths the tests share.
    """
