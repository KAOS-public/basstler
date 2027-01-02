"""
Answering the receivers basstler's own inference leaves open with the classes a type
checker finds in the base commit.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import pytest

from basstler.github.pull_request_changes import PullRequestChanges
from basstler.review_triage.commit_tree import CommitModules
from basstler.review_triage.comparison import FileNeedingReview, MechanicalFile
from basstler.review_triage.exceptions import TypeCheckerFailed
from basstler.review_triage.keyword_arguments import KeywordChange
from basstler.review_triage.pyrefly import Pyrefly
from basstler.review_triage.triage import PullRequestTriager
from basstler.review_triage.type_checker import (
    CheckedSources,
    ClassifiedExpression,
    ExpressionSpan,
    TypeChecker,
)
from basstler.text_file import TextFile

from basstler_testing.scratch_repository import ScratchRepository

from .conftest import committed_pull_request
from .samples import ReceiverTypeSample

# %% a checker that must not run


@dataclass(frozen=True, kw_only=True)
class CheckerFailingTheTest(TypeChecker):
    """
    A type checker failing the test that runs it.
    """

    def classified_expressions(
        self, *, sources: CheckedSources
    ) -> tuple[ClassifiedExpression, ...]:
        pytest.fail("the type checker ran")


# %% the samples


@pytest.fixture
def unannotated_factory(scratch_repository: ScratchRepository) -> PullRequestChanges:
    """
    :return: The sample calling the factory whose return is unannotated, committed.
    """
    return committed_pull_request(
        scratch_repository,
        ReceiverTypeSample.UNANNOTATED_BASE,
        ReceiverTypeSample.UNANNOTATED_HEAD,
    )


# %% where an expression is


def test_the_span_of_an_expression_covers_its_source():
    """
    The lines and columns of each expression on one line hold the source Python reads it
    from.
    """
    sample = ReceiverTypeSample.UNANNOTATED_BASE.path / "scripts" / "draw.py"
    text = TextFile(path=sample).read()
    lines = text.encode().splitlines()
    expressions = [
        node
        for node in ast.walk(ast.parse(text))
        if isinstance(node, ast.expr) and node.lineno == node.end_lineno
    ]
    spans = [
        ExpressionSpan.from_expression(expression=expression)
        for expression in expressions
    ]

    covered = [
        lines[span.lines.lower - 1][span.columns.lower : span.columns.upper].decode()
        for span in spans
    ]

    assert covered == [
        ast.get_source_segment(text, expression) for expression in expressions
    ]


# %% the answers


def test_a_receiver_only_the_type_checker_classifies_is_resolved(
    unannotated_factory: PullRequestChanges,
):
    """
    A call on what an unannotated factory returns reaches the method of the class the
    type checker finds, without running any code of the commit.
    """
    [verdict] = PullRequestTriager().triage(changes=unannotated_factory).files

    assert verdict == MechanicalFile(
        change=verdict.change, kinds=frozenset({KeywordChange.KEYWORD_ARGUMENTS})
    )


def test_files_judged_by_several_processes_are_answered_too(
    unannotated_factory: PullRequestChanges,
):
    """
    Every process judging files knows the classes found before it started.
    """
    [change] = unannotated_factory.files
    triager = PullRequestTriager(workers=2, files_per_worker=1, files_per_batch=1)
    file_triager = triager.file_triager(changes=unannotated_factory)

    verdicts = triager.judged_files(triager=file_triager, changes=(change, change))

    assert isinstance(verdicts[change.path], MechanicalFile)


def test_without_a_type_checker_the_receiver_stays_unknown(
    unannotated_factory: PullRequestChanges,
):
    """
    With the type checker turned off, the call is left for review.
    """
    triager = PullRequestTriager(type_checker=None)

    [verdict] = triager.triage(changes=unannotated_factory).files

    assert isinstance(verdict, FileNeedingReview)


def test_the_type_checker_runs_only_for_a_receiver_left_unanswered(
    scratch_repository: ScratchRepository,
):
    """
    A pull request whose receivers basstler's inference answers never runs the checker.
    """
    changes = committed_pull_request(
        scratch_repository,
        ReceiverTypeSample.ANNOTATED_BASE,
        ReceiverTypeSample.ANNOTATED_HEAD,
    )
    triager = PullRequestTriager(type_checker=CheckerFailingTheTest())

    [verdict] = triager.triage(changes=changes).files

    assert isinstance(verdict, MechanicalFile)


@pytest.mark.parametrize(
    ("base", "head"),
    [
        pytest.param(
            ReceiverTypeSample.STANDARD_CLASS_BASE,
            ReceiverTypeSample.STANDARD_CLASS_HEAD,
            id="a class of the standard library named as one of the commit",
        ),
        pytest.param(
            ReceiverTypeSample.AMBIGUOUS_MODULE_BASE,
            ReceiverTypeSample.AMBIGUOUS_MODULE_HEAD,
            id="a class from one of two modules of the same name",
        ),
    ],
)
def test_a_class_not_known_to_be_the_commits_is_no_answer(
    scratch_repository: ScratchRepository,
    base: ReceiverTypeSample,
    head: ReceiverTypeSample,
):
    """
    The call is left for review where the receiver may be of another class than the one
    of the commit whose method has the keyword.
    """
    changes = committed_pull_request(scratch_repository, base, head)

    [verdict] = PullRequestTriager().triage(changes=changes).files

    assert isinstance(verdict, FileNeedingReview)


# %% running the checker


def test_a_checker_that_does_not_check_the_files_fails_the_triage(tmp_path: Path):
    """
    A file that cannot be checked is an error, never an expression without a class.
    """
    sources = CheckedSources(
        root=tmp_path,
        files=(PurePosixPath("missing.py"),),
        import_roots=(PurePosixPath("."),),
    )

    with pytest.raises(TypeCheckerFailed):
        Pyrefly().classified_expressions(sources=sources)


def test_imports_resolve_in_the_directories_holding_top_level_packages(
    unannotated_factory: PullRequestChanges,
):
    """
    The import roots are the commit's root and every directory holding a package that no
    package encloses, not the directory holding a package nested deeper in one.
    """
    modules = CommitModules(tree=unannotated_factory.commits.trees.base)

    assert modules.import_roots == (PurePosixPath("."), PurePosixPath("src"))
