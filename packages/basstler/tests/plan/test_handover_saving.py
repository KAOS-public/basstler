"""
Tests for exporting a plan handover from a notes branch and importing it onto another,
through the plugin's plan saving.
"""

from __future__ import annotations

from dataclasses import replace
import shlex
from pathlib import Path

import pytest

from basstler.bash import LocatedProgram
from basstler.git.commands import GitCommandRunner
from basstler.git.revision import UnresolvedRevision
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler.locations import ProjectLocation
from basstler.plan.locations import PlanProjectLocation, PlanHandoverLocation
from basstler.personal_notes.exceptions import NotesRepositoryNotSavedToError
from basstler.plan import handover_command
from basstler.plan.dependencies import DependencyReference, ItemReference
from basstler.plan.exceptions import (
    PlanAlreadyTrackedError,
    PlanStillNamedError,
)
from basstler.plan.handover import HandoverGuide, PlanHandover
from basstler.plan.item_bootstrap.documents import ProjectCheckout
from basstler.plan.model import (
    HandoverRecord,
    ManifestKey,
    PlanDocument,
    PlanManifest,
)
from basstler.plan.repository_rules import RepositoryRule, RepositoryRules

from basstler_testing.executable_stubs import (
    NEEDS_STUB_AHEAD_OF_GIT_TOOLS,
    ExecutableStubDirectory,
)
from basstler_testing.scratch_repository import ScratchRepository
from basstler_testing.plan.handover import (
    plan_named,
    UNRELATED_BRANCH,
    HandedOverPlan,
)
from basstler.text_file import TextFile

# %% exporting and importing through the notes branch


def test_an_export_reads_the_plans_without_sessions_and_only_their_progress_notes(
    exporting_repository: ScratchRepository, dataset_handover: PlanHandover
):
    """
    An export carries the named plans, the progress notes of their items' branches
    alone, and the repository's rules.
    """
    identifiers = [HandedOverPlan.UPSTREAM, HandedOverPlan.DOWNSTREAM]

    exported = PlanHandover.from_notes_branch(
        project_root=exporting_repository.project_root,
        plan_identifiers=identifiers,
    )

    assert exported == PlanHandover(
        plans=tuple(
            plan_named(dataset_handover, identifier).without_sessions()
            for identifier in identifiers
        ),
        progress_notes=dataset_handover.progress_notes,
        repository_rules=dataset_handover.repository_rules,
    )


def test_an_export_carries_the_progress_note_of_a_branch_named_beyond_ascii(
    exporting_repository: ScratchRepository, dataset_handover: PlanHandover
):
    """
    A branch name git may hold but quotes when it lists paths keeps its progress note.
    """
    upstream = plan_named(dataset_handover, HandedOverPlan.UPSTREAM)
    (former_branch_name,) = [
        item.branch for item in upstream.manifest.items if item.branch
    ]
    branch_name = f"{former_branch_name}-größe"
    note = dataset_handover.progress_notes[former_branch_name]
    exporting_repository.update_notes_branch_file(
        relative_path=PlanDocument.MANIFEST.path_within_notes_branch(
            plan_identifier=upstream.identifier
        ),
        content=upstream.manifest.text.replace(former_branch_name, branch_name),
    )
    exporting_repository.update_notes_branch_file(
        relative_path=PlanProjectLocation.PULL_REQUEST_PROGRESS
        / PlanHandover.progress_note_path(branch=branch_name),
        content=note,
    )

    exported = PlanHandover.from_notes_branch(
        project_root=exporting_repository.project_root,
        plan_identifiers=[HandedOverPlan.UPSTREAM],
    )

    assert exported.progress_notes == {branch_name: note}


def test_the_export_command_writes_the_handover_with_its_guide(
    exporting_repository: ScratchRepository,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    The command writes the handover and the guide rendered from it.
    """
    monkeypatch.chdir(exporting_repository.project_root)
    output = tmp_path / "handover"

    handover_command.export_plans(list(HandedOverPlan), output=output)

    assert (
        TextFile(path=output / PlanHandoverLocation.GUIDE).read()
        == HandoverGuide(
            handover=PlanHandover.from_directory(directory=output)
        ).render()
    )


def saved_handover_records(
    repository: ScratchRepository, checkout_directory: Path
) -> dict[str, object]:
    """
    :param repository: A clone whose notes branch holds the dataset's plans.
    :param checkout_directory: Where to check its notes branch out.
    :return: What each of the dataset's plans holds as ``handed_over`` on the branch.
    """
    checkout = repository.clone_notes_branch(destination=checkout_directory)
    return {
        identifier: PlanManifest.from_file(
            path=checkout
            / PlanDocument.MANIFEST.path_within_notes_branch(plan_identifier=identifier)
        ).content.get(ManifestKey.HANDED_OVER.key)
        for identifier in HandedOverPlan
    }


def test_a_handover_recorded_marks_every_plan_and_keeps_the_rest_of_it(
    exporting_repository: ScratchRepository, tmp_path: Path
):
    """
    Each plan handed over records the receiver and the pull request on the sender's
    notes branch, and reads back as it was handed over.
    """
    handover = PlanHandover.from_notes_branch(
        project_root=exporting_repository.project_root,
        plan_identifiers=list(HandedOverPlan),
    )
    record = HandoverRecord(
        receiver_login="receiver",
        pull_request_url="https://github.com/receiver/repo/pull/31",
    )

    handover.record_on_notes_branch(
        project_root=exporting_repository.project_root, record=record
    )

    assert saved_handover_records(exporting_repository, tmp_path / "notes") == {
        identifier: record.manifest_entry for identifier in HandedOverPlan
    }
    assert (
        PlanHandover.from_notes_branch(
            project_root=exporting_repository.project_root,
            plan_identifiers=list(HandedOverPlan),
        )
        == handover
    )


def test_the_export_command_records_the_receiver_it_is_given(
    exporting_repository: ScratchRepository,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    An export is handed over without a pull request.
    """
    monkeypatch.chdir(exporting_repository.project_root)
    receiver_login = "receiver"

    handover_command.export_plans(
        list(HandedOverPlan),
        output=tmp_path / "handover",
        receiver_login=receiver_login,
    )

    assert saved_handover_records(exporting_repository, tmp_path / "notes") == {
        identifier: HandoverRecord(receiver_login=receiver_login).manifest_entry
        for identifier in HandedOverPlan
    }


def test_the_export_command_records_nothing_without_a_receiver(
    exporting_repository: ScratchRepository,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    An export may be no handover, so it leaves the plans in the ranking unless told whom
    it is for.
    """
    monkeypatch.chdir(exporting_repository.project_root)

    handover_command.export_plans(list(HandedOverPlan), output=tmp_path / "handover")

    assert saved_handover_records(exporting_repository, tmp_path / "notes") == {
        identifier: None for identifier in HandedOverPlan
    }


def test_an_import_saves_every_plan_progress_note_and_rule_onto_the_notes_branch(
    receiving_repository: ScratchRepository,
    dataset_handover: PlanHandover,
    tmp_path: Path,
):
    """
    An import leaves the notes branch holding every plan, progress note and rule as
    handed over.
    """
    dataset_handover.save_to_notes_branch(
        project_root=receiving_repository.project_root
    )

    checkout = receiving_repository.clone_notes_branch(destination=tmp_path / "notes")
    assert {
        plan.identifier: (
            PlanManifest.from_file(
                path=checkout
                / PlanDocument.MANIFEST.path_within_notes_branch(
                    plan_identifier=plan.identifier
                )
            ).content,
            TextFile(
                path=checkout
                / PlanDocument.ROADMAP.path_within_notes_branch(
                    plan_identifier=plan.identifier
                )
            ).read(),
        )
        for plan in dataset_handover.plans
    } == {
        plan.identifier: (plan.manifest.content, plan.roadmap_text)
        for plan in dataset_handover.plans
    }
    assert {
        branch: TextFile(
            path=checkout
            / PlanProjectLocation.PULL_REQUEST_PROGRESS
            / PlanHandover.progress_note_path(branch=branch)
        ).read()
        for branch in dataset_handover.progress_notes
    } == dataset_handover.progress_notes
    assert (
        RepositoryRules.from_file(path=checkout / ProjectLocation.PLAN_RULES)
        == dataset_handover.repository_rules
    )


@NEEDS_STUB_AHEAD_OF_GIT_TOOLS
def test_an_import_replaces_no_rules_it_could_not_read(
    receiving_repository: ScratchRepository,
    dataset_handover: PlanHandover,
    stub_bin: ExecutableStubDirectory,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    Where the notes repository misses the request for the rules, they stay as they are
    there, whatever the branch's own upstream holds.
    """
    receiving_repository.track_notes_on_fork()
    held = RepositoryRules(
        rules=[RepositoryRule(identifier="own", text="The receiver's own rule.")]
    )
    receiving_repository.publish_origin_notes_branch(
        files={ProjectLocation.PLAN_RULES: held.render()}
    )
    receiving_repository.resolve_notes_remote_to(remote=Path("origin"))
    # The import looks at the plans first, and the save of each fetches once.
    stub_bin.fail_one_fetch_from_origin(
        monkeypatch=monkeypatch, failing_fetch=len(dataset_handover.plans) + 2
    )

    with pytest.raises(NotesRepositoryNotSavedToError):
        dataset_handover.save_to_notes_branch(
            project_root=receiving_repository.project_root
        )

    assert (
        RepositoryRules.from_yaml(
            text=receiving_repository.origin_notes_file(path=ProjectLocation.PLAN_RULES)
        )
        == held
    )


def test_an_import_without_rules_does_not_read_the_receivers(
    receiving_repository: ScratchRepository,
    dataset_handover: PlanHandover,
    tmp_path: Path,
):
    """
    Rules the receiver has written wrongly keep no progress note from being saved.
    """
    unreadable_rules = "no: rules\n"
    receiving_repository.update_notes_branch_file(
        relative_path=ProjectLocation.PLAN_RULES, content=unreadable_rules
    )

    replace(
        dataset_handover, repository_rules=RepositoryRules(rules=[])
    ).save_to_notes_branch(project_root=receiving_repository.project_root)

    checkout = receiving_repository.clone_notes_branch(destination=tmp_path / "notes")
    assert {
        branch: TextFile(
            path=checkout
            / PlanProjectLocation.PULL_REQUEST_PROGRESS
            / PlanHandover.progress_note_path(branch=branch)
        ).read()
        for branch in dataset_handover.progress_notes
    } == dataset_handover.progress_notes
    assert (
        TextFile(path=checkout / ProjectLocation.PLAN_RULES).read() == unreadable_rules
    )


def test_an_import_refuses_a_plan_the_notes_branch_already_holds_and_saves_nothing(
    exporting_repository: ScratchRepository,
    dataset_handover: PlanHandover,
    tmp_path: Path,
):
    """
    An import never overwrites a plan the receiver already tracks, and saves none of the
    others.
    """
    upstream = plan_named(dataset_handover, HandedOverPlan.UPSTREAM)
    exporting_repository.remove_from_notes_branch(
        relative_path=PlanDocument.MANIFEST.path_within_notes_branch(
            plan_identifier=HandedOverPlan.DOWNSTREAM
        )
    )

    with pytest.raises(PlanAlreadyTrackedError):
        dataset_handover.save_to_notes_branch(
            project_root=exporting_repository.project_root
        )

    checkout = exporting_repository.clone_notes_branch(destination=tmp_path / "notes")
    assert [
        path.parent.name
        for path in (checkout / ProjectLocation.PLANS).glob(
            f"*/{PlanDocument.MANIFEST.value}"
        )
    ] == [upstream.identifier]


def test_removing_handed_over_plans_leaves_only_what_they_do_not_carry(
    exporting_repository: ScratchRepository, tmp_path: Path
):
    """
    Removing the plans deletes them and their items' progress notes from the notes
    branch, and keeps the progress note of a branch no plan names.
    """
    handover = PlanHandover.from_notes_branch(
        project_root=exporting_repository.project_root,
        plan_identifiers=list(HandedOverPlan),
    )

    handover.remove_from_notes_branch(project_root=exporting_repository.project_root)

    checkout = exporting_repository.clone_notes_branch(destination=tmp_path / "notes")
    assert (
        list(
            (checkout / ProjectLocation.PLANS).glob(f"*/{PlanDocument.MANIFEST.value}")
        )
        == []
    )
    assert [
        path.relative_to(
            checkout / PlanProjectLocation.PULL_REQUEST_PROGRESS
        ).as_posix()
        for path in (checkout / PlanProjectLocation.PULL_REQUEST_PROGRESS).rglob("*")
        if path.is_file()
    ] == [PlanHandover.progress_note_path(branch=UNRELATED_BRANCH).as_posix()]


def test_a_plan_handed_over_without_the_plan_it_depends_on_is_removed_alone(
    exporting_repository: ScratchRepository,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    The plan it depends on was not handed over, so it stays on the notes branch.
    """
    monkeypatch.chdir(exporting_repository.project_root)

    handover_command.remove_plans([HandedOverPlan.DOWNSTREAM])

    checkout = exporting_repository.clone_notes_branch(destination=tmp_path / "notes")
    assert [
        path.parent.name
        for path in (checkout / ProjectLocation.PLANS).glob(
            f"*/{PlanDocument.MANIFEST.value}"
        )
    ] == [HandedOverPlan.UPSTREAM]


def test_the_command_a_removal_prints_brings_the_plan_and_its_progress_note_back(
    exporting_repository: ScratchRepository,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    """
    Run in a checkout of the notes branch, it leaves every file as before the removal.
    """
    monkeypatch.chdir(exporting_repository.project_root)
    before = GitCommandRunner(
        working_directory=exporting_repository.clone_notes_branch(
            destination=tmp_path / "before"
        )
    )

    handover_command.remove_plans([HandedOverPlan.DOWNSTREAM])

    checkout = GitCommandRunner(
        working_directory=exporting_repository.clone_notes_branch(
            destination=tmp_path / "notes"
        )
    )
    assert checkout.tree_of(revision=UnresolvedRevision.head) != before.tree_of(
        revision=UnresolvedRevision.head
    )
    program, *arguments = shlex.split(capsys.readouterr().out.splitlines()[-1])
    assert program == LocatedProgram.GIT
    checkout.run(*arguments)
    assert checkout.run(GitSubcommand.WRITE_TREE) == before.tree_of(
        revision=UnresolvedRevision.head
    )


def test_a_removal_names_the_repository_and_branch_its_command_is_for(
    exporting_repository: ScratchRepository,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    """
    Run in the project's own checkout, the command would stage the plans on its branch.
    """
    monkeypatch.chdir(exporting_repository.project_root)
    notes = ProjectCheckout(project_root=exporting_repository.project_root).notes_branch

    handover_command.remove_plans([HandedOverPlan.DOWNSTREAM])

    *_, instruction, _ = capsys.readouterr().out.splitlines()
    address = notes.git.remote_address(remote=notes.location.remote)
    assert f"{address}, on branch {notes.location.branch}," in instruction


def test_the_repository_a_removal_names_is_one_git_can_clone(
    exporting_repository: ScratchRepository,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    """
    The address is one git can clone.
    """
    monkeypatch.chdir(exporting_repository.project_root)
    exporting_repository.serve_notes_remote_as(
        clone_url="https://owner@notes.example/owner/notes"
    )

    handover_command.remove_plans([HandedOverPlan.DOWNSTREAM])

    *_, instruction, _ = capsys.readouterr().out.splitlines()
    assert "clone of https://notes.example/owner/notes, on branch" in instruction


def test_removing_a_plan_names_it_when_no_handover_of_it_is_recorded(
    exporting_repository: ScratchRepository,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    """
    A plan named by mistake is removed all the same, and the reader is told.
    """
    monkeypatch.chdir(exporting_repository.project_root)

    handover_command.remove_plans([HandedOverPlan.DOWNSTREAM])

    assert HandedOverPlan.DOWNSTREAM in capsys.readouterr().err


def test_removing_a_plan_recorded_as_handed_over_warns_of_nothing(
    exporting_repository: ScratchRepository,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    """
    The plan was handed over, so nothing suggests it was named by mistake.
    """
    monkeypatch.chdir(exporting_repository.project_root)
    PlanHandover.from_notes_branch(
        project_root=exporting_repository.project_root,
        plan_identifiers=list(HandedOverPlan),
    ).record_on_notes_branch(
        project_root=exporting_repository.project_root,
        record=HandoverRecord(receiver_login="receiver"),
    )
    capsys.readouterr()

    handover_command.remove_plans([HandedOverPlan.DOWNSTREAM])

    assert capsys.readouterr().err == ""


def test_a_plan_another_plan_still_depends_on_is_not_removed(
    exporting_repository: ScratchRepository,
    dataset_handover: PlanHandover,
    tmp_path: Path,
):
    """
    The plan staying on the notes branch would name an item that no longer exists, so
    the removal is refused, naming its item, and nothing is removed.
    """
    downstream = plan_named(dataset_handover, HandedOverPlan.DOWNSTREAM)
    upstream_only = PlanHandover.from_notes_branch(
        project_root=exporting_repository.project_root,
        plan_identifiers=[HandedOverPlan.UPSTREAM],
    )

    with pytest.raises(PlanStillNamedError) as refusal:
        upstream_only.remove_from_notes_branch(
            project_root=exporting_repository.project_root
        )

    assert refusal.value.named_by == tuple(
        ItemReference(item_identifier=item.identifier, plan_id=plan.identifier).text
        for plan in [downstream]
        for item in plan.manifest.items
        if any(
            DependencyReference.from_text(text=entry).plan_id == HandedOverPlan.UPSTREAM
            for entry in item.dependencies
        )
    )
    checkout = exporting_repository.clone_notes_branch(destination=tmp_path / "notes")
    assert sorted(
        path.parent.name
        for path in (checkout / ProjectLocation.PLANS).glob(
            f"*/{PlanDocument.MANIFEST.value}"
        )
    ) == sorted(HandedOverPlan)


def test_a_notes_branch_plan_is_read_detached_when_asked(
    exporting_repository: ScratchRepository,
):
    """
    Reading the downstream plan alone from the notes branch, asked to leave out its
    dependencies, gives the plan detached from the upstream plan.
    """
    handover = PlanHandover.from_notes_branch(
        project_root=exporting_repository.project_root,
        plan_identifiers=[HandedOverPlan.DOWNSTREAM],
        leaves_out_dependencies=True,
    )

    (plan,) = handover.plans
    assert plan.depended_on_plans == set()
    assert any(item.external_dependencies for item in plan.manifest.items)
