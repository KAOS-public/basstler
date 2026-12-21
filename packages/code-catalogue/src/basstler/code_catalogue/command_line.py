"""
The ``basstler code-catalogue`` commands: writing a commit's definitions, or what two
commits hold differently, as JSON.
"""

from __future__ import annotations

from pathlib import Path

from cyclopts import App

from basstler.code_catalogue.catalogue import CommitCatalogueReader
from basstler.code_catalogue.command_names import CodeCatalogueCommand
from basstler.code_catalogue.comparison import CatalogueComparison
from basstler.code_catalogue.document import (
    CommitDocument,
    ComparisonDocument,
    DocumentSchema,
)
from basstler.code_catalogue.format_page import FormatPage
from basstler.git.commands import GitCommandRunner
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile

logger = StandardStreamHandler.logger_for(__name__)
"""
This module's logger, which is also what its commands print through.
"""

code_catalogue_app = App(
    name=CodeCatalogueCommand.group,
    help="Write the definitions of a commit as JSON, read without running any of it.",
)
"""
The ``code-catalogue`` command group.
"""


def save_or_print(text: str, output: Path | None) -> None:
    """
    :param text: A document's text, its last line ended.
    :param output: The file to write, or ``None`` to print it.
    """
    if output is None:
        logger.info(text.removesuffix("\n"))
        return
    TextFile(output).write(text)


@code_catalogue_app.command(name=CodeCatalogueCommand.COMMIT)
def write_commit(commit: str = "HEAD", *, output: Path | None = None) -> None:
    """
    Write every definition of a commit of the current checkout.

    :param commit: The commit, by any name git resolves.
    :param output: The file to write; printed when none is given.
    """
    reader = CommitCatalogueReader.at_revision(GitCommandRunner(Path.cwd()), commit)
    save_or_print(CommitDocument.from_catalogue(reader.catalogue()).text, output)


@code_catalogue_app.command(name=CodeCatalogueCommand.COMPARE)
def write_comparison(base: str, head: str, *, output: Path | None = None) -> None:
    """
    Write the definitions two commits of the current checkout hold differently.

    :param base: The commit the change starts from, by any name git resolves.
    :param head: The commit it ends at.
    :param output: The file to write; printed when none is given.
    """
    comparison = CatalogueComparison.between(GitCommandRunner(Path.cwd()), base, head)
    save_or_print(ComparisonDocument.from_comparison(comparison).text, output)


@code_catalogue_app.command(name=CodeCatalogueCommand.SCHEMA)
def write_schema(*, output: Path | None = None) -> None:
    """
    Write the JSON Schema both documents conform to.

    :param output: The file to write; printed when none is given.
    """
    save_or_print(DocumentSchema().text, output)


@code_catalogue_app.command(name=CodeCatalogueCommand.DESCRIBE_FORMAT)
def describe_format() -> None:
    """
    Write the page of basstler's documentation describing every field of the documents.
    """
    page = FormatPage(Path.cwd())
    if not page.is_current():
        page.write()
        logger.info("Wrote %s", page.path)
