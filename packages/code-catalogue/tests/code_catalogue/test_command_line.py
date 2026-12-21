"""
Tests for the ``basstler code-catalogue`` commands.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from basstler.code_catalogue.command_line import code_catalogue_app
from basstler.code_catalogue.command_names import CodeCatalogueCommand
from basstler.code_catalogue.comparison import CatalogueComparison
from basstler.code_catalogue.document import CommitDocument, ComparisonDocument
from basstler.text_file import TextFile

from basstler_testing.code_catalogue_sample import SampleCommits

from .samples import CatalogueLookup


def test_a_commit_is_written_to_the_file_asked_for(
    commits: SampleCommits,
    base: CatalogueLookup,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    The commit is named as git resolves it, here as the parent of another.
    """
    output = tmp_path / "catalogue.json"
    monkeypatch.chdir(commits.git.working_directory)
    code_catalogue_app(
        [CodeCatalogueCommand.COMMIT, f"{commits.head}^", "--output", str(output)],
        result_action="return_value",
    )
    assert TextFile(output).read() == CommitDocument.from_catalogue(base.catalogue).text


def test_a_comparison_is_printed_without_an_output_file(
    commits: SampleCommits,
    base: CatalogueLookup,
    head: CatalogueLookup,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    """
    What is printed is the document itself.
    """
    monkeypatch.chdir(commits.git.working_directory)
    code_catalogue_app(
        [CodeCatalogueCommand.COMPARE, commits.base, commits.head],
        result_action="return_value",
    )
    assert ComparisonDocument.from_json(
        json.loads(capsys.readouterr().out)
    ) == ComparisonDocument.from_comparison(
        CatalogueComparison(base.catalogue, head.catalogue)
    )
