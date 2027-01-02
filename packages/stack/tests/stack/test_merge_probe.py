"""
Tests for the stack helper's merge probe, which decides from git alone whether one
branch merges into another.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from basstler.git.base_and_head import BaseAndHead
import basstler.stack.__main__
from basstler.exit_codes import StackExitCode
from basstler.git.commit import GitCommit
from basstler.git.revision import UnresolvedRevision
from basstler.git_option import GitOption
from basstler.git_reference import ReferenceNamespace, SymbolicReference
from basstler.git_subcommand import GitSubcommand, RemoteSubcommand
from basstler.stack.__main__ import Command, CommandOption
from basstler.stack.model import PullRequest
from basstler.stack.report import MergeVerdict, StackReport

from basstler_testing.constants.stack import RemoteName, StackBranch
from basstler_testing.executable_stubs import NEEDS_SCRIPT_AS_EXECUTABLE
from basstler_testing.fork_checkout import ForkCheckout
from basstler_testing.script_runner import PythonModuleRunner
from .dataset import StackRepository, build

# %% running the probe


def probe(
    checkout: ForkCheckout, base: str, head: str
) -> subprocess.CompletedProcess[str]:
    """
    Run the merge probe as a caller does.

    :param checkout: The checkout to run in.
    :param base: The branch merged into.
    :param head: The branch merged.
    :return: The finished subprocess.
    """
    return PythonModuleRunner(
        project_root=checkout.project_root,
        module_name=basstler.stack.__main__.__name__,
    ).run(
        Command.MERGE_PROBE,
        CommandOption.REMOTE,
        RemoteName.ORIGIN,
        CommandOption.BASE,
        base,
        CommandOption.HEAD,
        head,
    )


def conflicting_feature(checkout: ForkCheckout) -> str:
    """
    Publish a feature branch and a base that both rewrite the same file differently.

    :param checkout: The checkout to build them in.
    :return: The file both sides changed.
    """
    shared_file = checkout.own_file(branch=StackBranch.BASE)
    checkout.commit_on(
        branch=StackBranch.BASE, name=shared_file, content="the base's line\n"
    )
    checkout.branch_from(name=StackBranch.FEATURE, start_point=f"{StackBranch.BASE}~1")
    checkout.commit_on(
        branch=StackBranch.FEATURE, name=shared_file, content="the feature's line\n"
    )
    return shared_file


def shallow_clone_of(
    checkout: ForkCheckout, *, parent_directory: Path, depth: int = 1
) -> ForkCheckout:
    """
    Clone only the latest commits of the fork's base, as a cloud session's checkout
    holds only the latest commits of the branch it starts on.

    :param checkout: The checkout whose fork is cloned.
    :param depth: How many commits of the base's history the clone holds.
    :param parent_directory: Where to put the clone.
    :return: The clone.
    """
    project_root = parent_directory / "shallow-clone"
    checkout.run_git(
        RemoteSubcommand.CLONE,
        GitOption.QUIET,
        f"--depth={depth}",
        f"--branch={StackBranch.BASE}",
        checkout.fork_path.as_uri(),
        project_root.as_posix(),
    )
    return replace(checkout, project_root=project_root)


def shared_file_seen_by_both(checkout: ForkCheckout, *, feature_content: str) -> str:
    """
    Publish a feature cut from a base commit that added a file, and a base that has
    since deleted the file and merged a side branch cut before it was added.

    :param checkout: The checkout to build them in.
    :param feature_content: What the feature writes to the file.
    :return: The file.
    """
    side_branch = StackBranch.PARSER
    shared_file = checkout.own_file(branch=StackBranch.BASE)
    checkout.run_git(
        GitSubcommand.BRANCH, GitOption.QUIET, side_branch, StackBranch.BASE
    )
    checkout.commit_on(
        branch=StackBranch.BASE, name=shared_file, content="the shared line\n"
    )
    checkout.branch_from(name=StackBranch.FEATURE, start_point=StackBranch.BASE)
    checkout.commit_on(
        branch=StackBranch.FEATURE, name=shared_file, content=feature_content
    )
    checkout.commit_on(
        branch=side_branch,
        name=checkout.own_file(branch=side_branch),
        content="the side's line\n",
    )
    checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, StackBranch.BASE)
    checkout.run_git(GitSubcommand.REMOVE, GitOption.QUIET, shared_file)
    checkout.run_git(
        GitSubcommand.COMMIT,
        GitOption.QUIET,
        GitOption.MESSAGE,
        "delete the shared file",
    )
    checkout.commit_on(
        branch=StackBranch.BASE, name="later.txt", content="a later line\n"
    )
    checkout.run_git(
        GitSubcommand.MERGE, GitOption.QUIET, GitOption.NO_EDIT, side_branch
    )
    checkout.run_git(
        RemoteSubcommand.PUSH, GitOption.QUIET, RemoteName.ORIGIN, StackBranch.BASE
    )
    return shared_file


def file_restored_by_branches_that_merged_each_other(checkout: ForkCheckout) -> str:
    """
    Publish a base and a feature that merged each other, the base having deleted a file
    before, and have both restore it, the feature with another content.

    :param checkout: The checkout to build them in.
    :return: The file.
    """
    restored = checkout.own_file(branch=StackBranch.PARSER)
    checkout.commit_on(branch=StackBranch.BASE, name=restored, content="as before\n")
    checkout.branch_from(name=StackBranch.FEATURE, start_point=StackBranch.BASE)
    first_of_the_feature = checkout.commit_on(
        branch=StackBranch.FEATURE,
        name=checkout.own_file(branch=StackBranch.FEATURE),
        content="the feature's own\n",
    )
    checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, StackBranch.BASE)
    checkout.run_git(GitSubcommand.REMOVE, GitOption.QUIET, restored)
    checkout.run_git(
        GitSubcommand.COMMIT, GitOption.QUIET, GitOption.MESSAGE, "delete the file"
    )
    deletion = checkout.git.commit_at(revision=UnresolvedRevision.head)
    for branch, merged, content in (
        (StackBranch.BASE, first_of_the_feature, "as before\n"),
        (StackBranch.FEATURE, deletion, "rewritten\n"),
    ):
        checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, branch)
        checkout.run_git(
            GitSubcommand.MERGE, GitOption.QUIET, GitOption.NO_EDIT, str(merged)
        )
        checkout.commit_on(branch=branch, name=restored, content=content)
    return restored


def clone_seeing_only_an_older_common_commit(
    checkout: ForkCheckout, *, parent_directory: Path
) -> ForkCheckout:
    """
    Clone the history :func:`shared_file_seen_by_both` publishes, cut off so that the
    side branch still leads to a commit older than the one the feature was cut from.

    :param checkout: The checkout whose fork is cloned.
    :param parent_directory: Where to put the clone.
    :return: The clone.
    """
    clone = shallow_clone_of(checkout, parent_directory=parent_directory, depth=3)
    clone.run_git(
        RemoteSubcommand.FETCH,
        GitOption.QUIET,
        RemoteName.ORIGIN,
        f"{StackBranch.FEATURE}:{ReferenceNamespace.REMOTE_BRANCHES}/{RemoteName.ORIGIN}/{StackBranch.FEATURE}",
        f"{StackBranch.FEATURE}:{StackBranch.FEATURE}",
    )
    assert clone.git.share_history(
        first=UnresolvedRevision(expression=StackBranch.BASE),
        second=UnresolvedRevision(expression=StackBranch.FEATURE),
    )
    return clone


# %% the verdict


def test_a_branch_that_merges_cleanly_is_clean(fork_checkout: ForkCheckout):
    """
    A branch that merges cleanly is clean.
    """
    checkout = fork_checkout
    checkout.branch_from(name=StackBranch.FEATURE, start_point=StackBranch.BASE)

    result = probe(checkout, StackBranch.BASE, StackBranch.FEATURE)

    report = json.loads(result.stdout)
    assert result.returncode == StackExitCode.SUCCESS
    assert report["verdict"] == MergeVerdict.CLEAN
    assert report["conflicting_paths"] == []


def test_a_conflicting_branch_names_every_conflicting_path(
    fork_checkout: ForkCheckout,
):
    """
    A conflicting branch names every conflicting path.
    """
    shared_file = conflicting_feature(fork_checkout)

    result = probe(fork_checkout, StackBranch.BASE, StackBranch.FEATURE)

    report = json.loads(result.stdout)
    assert result.returncode == StackExitCode.MERGE_CONFLICTS
    assert report["verdict"] == MergeVerdict.CONFLICTS
    assert report["conflicting_paths"] == [shared_file]


def test_the_report_is_one_flat_object_naming_the_commits_merged(
    fork_checkout: ForkCheckout,
):
    """
    A caller reads each commit under a key of its own beside the verdict.
    """
    shared_file = conflicting_feature(fork_checkout)
    base_commit, head_commit = (
        fork_checkout.git.commit_at(revision=UnresolvedRevision(expression=branch))
        for branch in (StackBranch.BASE, StackBranch.FEATURE)
    )
    assert base_commit != head_commit

    result = probe(fork_checkout, StackBranch.BASE, StackBranch.FEATURE)

    assert json.loads(result.stdout) == {
        "base_location": RemoteName.ORIGIN,
        "base_commit": base_commit.object_hash,
        "head_commit": head_commit.object_hash,
        "verdict": MergeVerdict.CONFLICTS,
        "conflicting_paths": [shared_file],
    }


@NEEDS_SCRIPT_AS_EXECUTABLE
@pytest.mark.usefixtures("old_git")
def test_a_conflicting_branch_names_every_conflicting_path_with_an_old_git(
    fork_checkout: ForkCheckout,
):
    """
    Git before 2.38 merges only in a working tree.
    """
    shared_file = conflicting_feature(fork_checkout)

    result = probe(fork_checkout, StackBranch.BASE, StackBranch.FEATURE)

    assert result.returncode == StackExitCode.MERGE_CONFLICTS
    assert json.loads(result.stdout)["conflicting_paths"] == [shared_file]


def test_a_conflicting_path_beyond_ascii_is_named_as_it_is(fork_checkout: ForkCheckout):
    """
    The path is one a caller can open, not git's quoted form of it.
    """
    checkout = fork_checkout
    name = "überblick.txt"
    checkout.commit_on(branch=StackBranch.BASE, name=name, content="the base's\n")
    checkout.branch_from(name=StackBranch.FEATURE, start_point=f"{StackBranch.BASE}~1")
    checkout.commit_on(branch=StackBranch.FEATURE, name=name, content="the feature's\n")

    result = probe(checkout, base=StackBranch.BASE, head=StackBranch.FEATURE)

    assert json.loads(result.stdout)["conflicting_paths"] == [name]


def test_a_shallow_clone_gives_the_verdict_of_a_full_one(
    fork_checkout: ForkCheckout, tmp_path: Path
):
    """
    A branch cut from a commit the clone's history no longer reaches is merged like any
    other.
    """
    checkout = fork_checkout
    checkout.branch_from(name=StackBranch.FEATURE, start_point=StackBranch.BASE)
    checkout.commit_on(
        branch=StackBranch.BASE,
        name=checkout.own_file(branch=StackBranch.BASE),
        content="the base's line\n",
    )
    shallow = shallow_clone_of(checkout, parent_directory=tmp_path)

    in_full = probe(checkout, base=StackBranch.BASE, head=StackBranch.FEATURE)
    in_shallow = probe(shallow, base=StackBranch.BASE, head=StackBranch.FEATURE)

    assert json.loads(in_full.stdout)["verdict"] == MergeVerdict.CLEAN
    assert (in_shallow.returncode, in_shallow.stdout) == (
        StackExitCode.SUCCESS,
        in_full.stdout,
    ), in_shallow.stderr


def test_a_shallow_clone_seeing_an_older_common_commit_gives_the_verdict_of_a_full_one(
    fork_checkout: ForkCheckout, tmp_path: Path
):
    """
    Merged from the older commit, the feature's change to a file the base deleted would
    read as a file only the feature adds.
    """
    shared_file = shared_file_seen_by_both(
        fork_checkout, feature_content="the feature's line\n"
    )
    shallow = clone_seeing_only_an_older_common_commit(
        fork_checkout, parent_directory=tmp_path
    )

    in_full = probe(fork_checkout, base=StackBranch.BASE, head=StackBranch.FEATURE)
    in_shallow = probe(shallow, base=StackBranch.BASE, head=StackBranch.FEATURE)

    assert json.loads(in_full.stdout)["conflicting_paths"] == [shared_file]
    assert (in_shallow.returncode, in_shallow.stdout) == (
        StackExitCode.MERGE_CONFLICTS,
        in_full.stdout,
    ), in_shallow.stderr


def test_a_shallow_clone_gives_the_verdict_of_a_full_one_on_branches_that_merged_each_other(
    fork_checkout: ForkCheckout, tmp_path: Path
):
    """
    Git merges the two last commits they share first; without what those share in turn,
    the file the base deleted would read as one only the feature changed.
    """
    restored = file_restored_by_branches_that_merged_each_other(fork_checkout)
    shallow = shallow_clone_of(fork_checkout, parent_directory=tmp_path, depth=3)

    in_full = probe(fork_checkout, base=StackBranch.BASE, head=StackBranch.FEATURE)
    in_shallow = probe(shallow, base=StackBranch.BASE, head=StackBranch.FEATURE)

    assert json.loads(in_full.stdout)["conflicting_paths"] == [restored]
    assert (in_shallow.returncode, in_shallow.stdout) == (
        StackExitCode.MERGE_CONFLICTS,
        in_full.stdout,
    ), in_shallow.stderr


def test_a_remote_lacking_the_history_too_gives_no_verdict(
    fork_checkout: ForkCheckout, tmp_path: Path
):
    """
    Where the missing commits cannot be fetched, the probe does not say the branches
    merge.
    """
    shared_file_seen_by_both(fork_checkout, feature_content="the feature's line\n")
    remote = clone_seeing_only_an_older_common_commit(
        fork_checkout, parent_directory=tmp_path
    )
    project_root = tmp_path / "clone-of-the-shallow-clone"
    remote.run_git(
        RemoteSubcommand.CLONE,
        GitOption.QUIET,
        remote.project_root.as_uri(),
        project_root.as_posix(),
    )

    result = probe(
        replace(remote, project_root=project_root),
        base=StackBranch.BASE,
        head=StackBranch.FEATURE,
    )

    assert (result.returncode, result.stdout) == (StackExitCode.HISTORY_INCOMPLETE, "")


def test_the_probe_reports_the_commits_it_merged(fork_checkout: ForkCheckout):
    """
    The probe reports the commits it merged.
    """
    conflicting_feature(fork_checkout)

    report = json.loads(
        probe(fork_checkout, StackBranch.BASE, StackBranch.FEATURE).stdout
    )

    assert report["base_commit"] == str(
        fork_checkout.commit_on_the_fork(branch=StackBranch.BASE)
    )
    assert report["head_commit"] == str(
        fork_checkout.commit_on_the_fork(branch=StackBranch.FEATURE)
    )


def test_the_probe_reads_the_remote_rather_than_a_stale_local_copy(
    fork_checkout: ForkCheckout,
):
    """
    The probe reads the remote rather than a stale local copy.
    """
    fork_checkout.branch_from(name=StackBranch.FEATURE, start_point=StackBranch.BASE)
    probe(fork_checkout, StackBranch.BASE, StackBranch.FEATURE)
    shared_file = fork_checkout.own_file(branch=StackBranch.BASE)
    fork_checkout.commit_on(
        branch=StackBranch.FEATURE, name=shared_file, content="the feature's line\n"
    )
    fork_checkout.commit_on(
        branch=StackBranch.BASE, name=shared_file, content="the base's line\n"
    )

    result = probe(fork_checkout, StackBranch.BASE, StackBranch.FEATURE)

    assert result.returncode == StackExitCode.MERGE_CONFLICTS


def test_two_probes_of_the_same_state_report_the_same(fork_checkout: ForkCheckout):
    """
    Two probes of the same state report the same.
    """
    conflicting_feature(fork_checkout)

    first = probe(fork_checkout, StackBranch.BASE, StackBranch.FEATURE)
    second = probe(fork_checkout, StackBranch.BASE, StackBranch.FEATURE)

    assert first.stdout == second.stdout


def test_a_branch_the_remote_does_not_have_is_a_failed_git_command(
    fork_checkout: ForkCheckout,
):
    """
    A branch the remote does not have is a failed git command.
    """
    result = probe(fork_checkout, StackBranch.BASE, StackBranch.LANDED)

    assert result.returncode == StackExitCode.GIT_COMMAND_FAILED
    assert result.stdout == ""


def test_a_conflict_is_described_on_stderr(fork_checkout: ForkCheckout):
    """
    A conflict is described in words on stderr, not only by its exit status.
    """
    conflicting_feature(fork_checkout)

    result = probe(fork_checkout, StackBranch.BASE, StackBranch.FEATURE)

    assert StackExitCode.MERGE_CONFLICTS.name_for_a_caller in result.stderr


# %% the upstream base


def upstream_moved_past_the_fork(checkout: ForkCheckout) -> GitCommit:
    """
    Publish to the upstream's base a commit the fork's copy lacks, and a feature on the
    fork that rewrites the same file differently.

    :param checkout: The checkout to build them in.
    :return: The upstream base's new commit.
    """
    checkout.name_the_upstream()
    shared_file = checkout.own_file(branch=StackBranch.BASE)
    checkout.branch_from(name=StackBranch.FEATURE, start_point=StackBranch.BASE)
    checkout.commit_on(
        branch=StackBranch.FEATURE, name=shared_file, content="the feature's line\n"
    )
    checkout.run_git(
        GitSubcommand.CHECKOUT,
        GitOption.QUIET,
        GitOption.DETACH,
        f"{RemoteName.UPSTREAM}/{StackBranch.BASE}",
    )
    upstream_commit = checkout.commit(name=shared_file, content="the upstream's line\n")
    checkout.run_git(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        RemoteName.UPSTREAM,
        f"{SymbolicReference.HEAD}:{StackBranch.BASE}",
    )
    return upstream_commit


def test_the_upstream_base_is_read_from_the_upstream_not_the_fork(
    fork_checkout: ForkCheckout,
):
    """
    A base equal to the upstream base is read from the upstream, whose copy the fork's
    can lag.
    """
    upstream_commit = upstream_moved_past_the_fork(fork_checkout)

    result = probe(fork_checkout, StackBranch.BASE, StackBranch.FEATURE)

    report = json.loads(result.stdout)
    assert result.returncode == StackExitCode.MERGE_CONFLICTS
    assert report["base_commit"] == upstream_commit.object_hash
    assert report["base_location"] == RemoteName.UPSTREAM


def test_without_a_named_upstream_the_base_is_read_from_the_given_remote(
    fork_checkout: ForkCheckout,
):
    """
    A project naming no upstream reads its base from the remote it was given.
    """
    fork_checkout.branch_from(name=StackBranch.FEATURE, start_point=StackBranch.BASE)

    report = json.loads(
        probe(fork_checkout, StackBranch.BASE, StackBranch.FEATURE).stdout
    )

    assert report["base_location"] == RemoteName.ORIGIN


# %% the probe of a whole stack


@pytest.mark.parametrize("conflicts", [True, False], ids=["conflicting", "clean"])
def test_the_stack_check_names_each_branch_with_its_verdict(
    fork_checkout: ForkCheckout,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    conflicts: bool,
):
    """
    A branch beside the feature that was never pushed is unknown, whatever the feature's
    own verdict is.
    """
    if conflicts:
        conflicting_feature(fork_checkout)
    else:
        fork_checkout.branch_from(
            name=StackBranch.FEATURE, start_point=StackBranch.BASE
        )
    monkeypatch.chdir(fork_checkout.project_root)
    stack = build(
        [
            PullRequest(
                number=number,
                branch_names=BaseAndHead(base=StackBranch.BASE, head=branch),
                draft=True,
                head_repository=StackRepository.FORK.value.full_name,
            )
            for number, branch in enumerate(
                (StackBranch.FEATURE, StackBranch.PARSER), start=1
            )
        ]
    )

    StackReport(stack=stack).print_check()

    verdicts = {
        line.split()[0]: line.split()[1]
        for line in capsys.readouterr().out.splitlines()
        if line.startswith("  ")
    }
    assert verdicts == {
        StackBranch.FEATURE: (
            MergeVerdict.CONFLICTS if conflicts else MergeVerdict.CLEAN
        ),
        StackBranch.PARSER: MergeVerdict.UNKNOWN,
    }


def test_the_stack_check_does_not_judge_from_an_older_common_commit(
    fork_checkout: ForkCheckout,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    """
    A shallow clone that may lack the commit both branches share gives no verdict, and
    says how to get the history.
    """
    shared_file_seen_by_both(fork_checkout, feature_content="the feature's line\n")
    shallow = clone_seeing_only_an_older_common_commit(
        fork_checkout, parent_directory=tmp_path
    )
    monkeypatch.chdir(shallow.project_root)
    stack = build(
        [
            PullRequest(
                number=1,
                branch_names=BaseAndHead(
                    base=StackBranch.BASE, head=StackBranch.FEATURE
                ),
                draft=True,
                head_repository=StackRepository.FORK.value.full_name,
            )
        ]
    )
    advised = (RemoteSubcommand.FETCH, GitOption.UNSHALLOW, RemoteName.ORIGIN)

    StackReport(stack=stack).print_check()
    before = capsys.readouterr().out.splitlines()[-1]
    shallow.run_git(*advised)
    StackReport(stack=stack).print_check()
    after = capsys.readouterr().out.splitlines()[-1]

    assert " ".join(advised) in before
    assert [line.split()[:2] for line in (before, after)] == [
        [StackBranch.FEATURE, MergeVerdict.UNKNOWN],
        [StackBranch.FEATURE, MergeVerdict.CONFLICTS],
    ]


def test_the_stack_check_names_a_parent_that_is_missing(
    fork_checkout: ForkCheckout,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    """
    The verdict is unknown, and says which reference to look for.
    """
    fork_checkout.branch_from(name=StackBranch.CHILD, start_point=StackBranch.BASE)
    monkeypatch.chdir(fork_checkout.project_root)
    stack = build(
        [
            PullRequest(
                number=1,
                branch_names=BaseAndHead(
                    base=StackBranch.PARENT, head=StackBranch.CHILD
                ),
                draft=True,
                head_repository=StackRepository.FORK.value.full_name,
            )
        ]
    )

    StackReport(stack=stack).print_check()

    line = capsys.readouterr().out.splitlines()[-1]
    assert line.split()[:2] == [StackBranch.CHILD, MergeVerdict.UNKNOWN]
    assert str(stack.configuration.reference_on_fork(name=StackBranch.PARENT)) in line
