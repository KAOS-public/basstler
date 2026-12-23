"""
What the document and the page say of a change, and in which order.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path, PurePosixPath

import pytest

from basstler.git.commit_range import CommitRange
from basstler.locations import PackageLocation
from basstler.semantic_diff.code_part import CodePart
from basstler.semantic_diff.command_line import WrittenFile, semantic_diff_app
from basstler.semantic_diff.document import (
    CardReading,
    CodeRow,
    OtherFile,
    RowKind,
    SemanticDiffDocument,
)
from basstler.semantic_diff.page import SemanticDiffPage
from basstler.semantic_diff.reading_order import ReadingSection
from basstler.semantic_diff.verdicts import Proof
from basstler.text_file import TextFile
from basstler_testing.semantic_diff.planted_cases import CaseRun, CaseSide

# %% the order


def cards_of(
    document: SemanticDiffDocument, section: ReadingSection
) -> list[tuple[str, int]]:
    """
    :param document: A document.
    :param section: One of its sections.
    :return: The name and depth of each card in it.
    """
    return [
        (card.name, card.depth)
        for found in document.sections
        if found.title == section.value.title
        for card in found.cards
    ]


def test_a_helper_and_the_tests_stand_under_what_uses_them(
    chain_document: SemanticDiffDocument,
) -> None:
    assert cards_of(chain_document, ReadingSection.CALLERS) == [
        ("total", 0),
        ("test_total_with_tax", 1),
        ("rounded", 1),
        ("count", 0),
    ]


def test_a_change_no_caller_sees_comes_after(
    chain_document: SemanticDiffDocument,
) -> None:
    assert cards_of(chain_document, ReadingSection.INSIDE) == [("greeting", 0)]


def test_a_test_naming_nothing_changed_comes_last(
    chain_document: SemanticDiffDocument,
) -> None:
    assert cards_of(chain_document, ReadingSection.TESTS) == [("test_nothing", 0)]


# %% what is said of each


@pytest.fixture
def greeting(chain_document: SemanticDiffDocument) -> CardReading:
    """
    :return: The card of the function that changed in one line.
    """
    return next(
        card
        for section in chain_document.sections
        for card in section.cards
        if card.name == "greeting"
    )


def test_only_the_changed_line_is_left_with_its_numbers(greeting: CardReading) -> None:
    assert [row for row in greeting.units[0].rows if row.kind is not RowKind.SAME] == [
        CodeRow(RowKind.FOLDED, folded_lines=2),
        CodeRow(RowKind.REMOVED, "    second = 2", base_line=6),
        CodeRow(RowKind.ADDED, "    second = 3", head_line=6),
        CodeRow(RowKind.FOLDED, folded_lines=1),
    ]


def test_what_is_proven_says_how(chain_document: SemanticDiffDocument) -> None:
    assert {(unit.name, unit.verdict) for unit in chain_document.proven} == {
        ("", Proof.IMPORT_REMOVED),
        ("is_free", Proof.LOCAL_NAMES),
    }


def test_a_file_that_is_not_python_is_listed(
    chain_document: SemanticDiffDocument,
) -> None:
    assert chain_document.other_files == (
        OtherFile(PurePosixPath("notes.md"), added=2, removed=1),
    )


def test_git_lines_are_counted_apart_for_source_and_tests(
    chain_document: SemanticDiffDocument, chain_of_changes: CaseRun
) -> None:
    changes = CommitRange(
        chain_of_changes.git,
        chain_of_changes.commits[CaseSide.BASE],
        chain_of_changes.commits[CaseSide.HEAD],
    )
    listed = {
        part: sum(
            change.changed_lines
            for change in changes.file_changes()
            if change.path.suffix == ".py" and CodePart.of_file(change.path) is part
        )
        for part in CodePart
    }
    assert {
        count.part: count.git_lines + count.git_blank_lines
        for count in chain_document.counts
    } == listed


# %% the page and the files


def test_the_document_reads_back_as_written(
    chain_document: SemanticDiffDocument,
) -> None:
    written = json.loads(json.dumps(chain_document.to_json()))
    assert SemanticDiffDocument.from_json(written) == chain_document


def test_the_page_shows_every_line_left_to_read(
    chain_document: SemanticDiffDocument,
) -> None:
    html = SemanticDiffPage(chain_document).html()
    left = sum(section.lines_left for section in chain_document.sections)
    marked = sum(
        html.count(f'<div class="row {kind}">')
        for kind in (RowKind.ADDED, RowKind.REMOVED)
    )
    assert marked == left


def test_the_command_writes_the_page_and_the_document(
    chain_of_changes: CaseRun, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    commits = chain_of_changes.commits
    monkeypatch.chdir(chain_of_changes.directory)
    semantic_diff_app(
        [commits[CaseSide.BASE], commits[CaseSide.HEAD], "--output", str(tmp_path)],
        result_action="return_value",
    )
    written = json.loads(TextFile(tmp_path / WrittenFile.DOCUMENT).read())
    document = SemanticDiffDocument.from_json(written)
    assert TextFile(tmp_path / WrittenFile.PAGE).read() == (
        SemanticDiffPage(document).html()
    )


def test_two_runs_write_the_same_bytes(
    chain_of_changes: CaseRun, tmp_path: Path
) -> None:
    commits = chain_of_changes.commits
    written = []
    for seed in ("1", "2"):
        output = tmp_path / seed
        subprocess.run(
            [
                *(sys.executable, "-m", PackageLocation.DIRECTORY.name),
                *("semantic-diff", commits[CaseSide.BASE], commits[CaseSide.HEAD]),
                *("--output", output.as_posix()),
            ],
            cwd=chain_of_changes.directory,
            env={**os.environ, "PYTHONHASHSEED": seed},
            check=True,
        )
        written.append([(output / file).read_bytes() for file in WrittenFile])
    assert written[0] == written[1]
