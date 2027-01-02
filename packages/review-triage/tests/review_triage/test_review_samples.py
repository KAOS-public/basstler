"""
Leaving one mechanical file per rename for review, so a reviewer still sees each new
name.
"""

from __future__ import annotations

from pathlib import PurePosixPath

from basstler.git.base_and_head import BaseAndHead
from basstler.git.commit_range import FileVersions
from basstler.old_and_new import OldAndNew
from basstler.review_triage.comparison import MechanicalFile
from basstler.review_triage.outputs import MarkdownReport, ViewedMarking
from basstler.review_triage.renames import RenameMap
from basstler.review_triage.review_samples import ReviewSample, ReviewSampling
from basstler.review_triage.triage import PullRequestTriager, TriageOutcome

from basstler_testing.scratch_repository import ScratchRepository
from .conftest import committed_pull_request, listing_of
from .samples import (
    BindingRenameSample,
    DefinitionMoveSample,
    RenameMixedSample,
    RenameSampledSample,
    SampleTrees,
)

# %% helpers


def sampled_triage(
    scratch_repository: ScratchRepository, base: SampleTrees, head: SampleTrees
) -> TriageOutcome:
    """
    :param scratch_repository: The repository to commit in.
    :param base: The sample's base tree.
    :param head: The sample's head tree.
    :return: The sample pull request's triage, leaving samples.
    """
    changes = committed_pull_request(scratch_repository, base, head)
    return PullRequestTriager(sampling=ReviewSampling()).triage(changes=changes)


def sampled_renames(outcome: TriageOutcome) -> list[tuple[str, str, PurePosixPath]]:
    """
    :param outcome: A triage.
    :return: Each sample's rename and file.
    """
    return [
        (sample.rename.identifiers.old, sample.rename.identifiers.new, sample.path)
        for sample in outcome.samples
    ]


# %% choosing the samples


def test_each_rename_is_sampled_where_its_new_name_is_defined(
    scratch_repository: ScratchRepository,
):
    """
    The module defining both new names is the one sample of both renames.
    """
    outcome = sampled_triage(
        scratch_repository,
        RenameSampledSample.base_tree,
        RenameSampledSample.head_tree,
    )
    scores = PurePosixPath("pkg/scores.py")
    assert sampled_renames(outcome) == [
        ("rank_of_right", "get_rank_of_confirmed", scores),
        ("ranked_first", "count_ranked_first", scores),
    ]


def test_sampled_files_are_left_out_of_the_files_marked_viewed(
    scratch_repository: ScratchRepository,
):
    """
    Only the mechanical file showing no sampled rename is to be marked viewed.
    """
    outcome = sampled_triage(
        scratch_repository,
        RenameSampledSample.base_tree,
        RenameSampledSample.head_tree,
    )
    assert [file.change.path for file in outcome.files_to_mark_viewed] == [
        PurePosixPath("pkg/report.py")
    ]


def test_a_rename_a_file_needing_review_shows_is_not_sampled(
    scratch_repository: ScratchRepository,
):
    """
    The module defining both new names changes a default value too, so the reviewer
    reads it anyway.
    """
    outcome = sampled_triage(
        scratch_repository, RenameMixedSample.base_tree, RenameMixedSample.head_tree
    )
    assert outcome.samples == ()


def test_a_move_is_not_sampled(scratch_repository: ScratchRepository):
    """
    A moved definition keeps its name, so there is no new name to judge.
    """
    outcome = sampled_triage(
        scratch_repository,
        DefinitionMoveSample.base_tree,
        DefinitionMoveSample.head_tree,
    )
    assert outcome.samples == ()


def test_a_rename_defined_elsewhere_is_sampled_where_it_is_used_most(
    old_name_renamed: RenameMap,
):
    """
    A new name no changed file defines is shown by the file using it more often.
    """
    once = MechanicalFile(
        change=FileVersions(
            paths=OldAndNew.from_unchanged(side=PurePosixPath("a.py")),
            texts=BaseAndHead(base="value = old_name()", head="value = new_name()"),
        )
    )
    twice = MechanicalFile(
        change=FileVersions(
            paths=OldAndNew.from_unchanged(side=PurePosixPath("b.py")),
            texts=BaseAndHead(
                base="value = old_name() + old_name()",
                head="value = new_name() + new_name()",
            ),
        )
    )
    assert ReviewSampling().samples(renames=old_name_renamed, files=(once, twice)) == (
        ReviewSample(rename=old_name_renamed.renames[0], path=twice.change.path),
    )


def test_a_renamed_class_is_sampled_where_it_is_defined(
    scratch_repository: ScratchRepository,
):
    """
    A rename of one module's class, which names the class by its dotted path, is shown
    by the module defining it, where only its unqualified name stands.
    """
    outcome = sampled_triage(
        scratch_repository, BindingRenameSample.base_tree, BindingRenameSample.head_tree
    )
    (rename,) = outcome.renames.identifier_renames
    assert ReviewSampling().samples(
        renames=outcome.renames, files=outcome.mechanical_files
    ) == (ReviewSample(rename=rename, path=PurePosixPath("geometry/spatial.py")),)


# %% the outputs


def test_sampled_files_are_not_marked_viewed(scratch_repository: ScratchRepository):
    """
    The marking names every mechanical file but the samples.
    """
    outcome = sampled_triage(
        scratch_repository,
        RenameSampledSample.base_tree,
        RenameSampledSample.head_tree,
    )
    writer = listing_of(outcome)
    ViewedMarking(github=writer).publish(outcome=outcome)
    assert writer.marked_paths == [
        file.change.path for file in outcome.files_to_mark_viewed
    ]


def test_the_report_names_each_sample_and_its_rename(
    scratch_repository: ScratchRepository,
):
    """
    The report has a line for each sample.
    """
    outcome = sampled_triage(
        scratch_repository,
        RenameSampledSample.base_tree,
        RenameSampledSample.head_tree,
    )
    report = MarkdownReport().render(outcome=outcome)
    lines = [
        f"- `{sample.path}`: `{sample.rename.identifiers.old}` → `{sample.rename.identifiers.new}`"
        for sample in outcome.samples
    ]
    assert [line in report for line in lines] == [True] * len(outcome.samples)
