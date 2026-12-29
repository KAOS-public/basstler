"""
Tests for the stack configuration a checkout resolves to: the personal-notes overrides,
the fork remote, and what the shell tooling reads.

Configuration layering genuinely needs a git remote, so these run against a
:class:`ScratchRepository`.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.reference import SymbolicReference
from basstler.git_vocabulary.subcommand import RemoteSubcommand
from basstler.github.repository import Repository
from basstler.locations import PackageLocation, PluginLocation, ProjectLocation
from basstler.github.stack_configuration import StackSetting
from basstler.stack.exceptions import (
    AmbiguousForkRemoteError,
    ForkRemoteNotFoundError,
    OwnRemoteNotFoundError,
)
from basstler.stack.settings import (
    Configuration,
    LayeredStackSettings,
    PrintedConfiguration,
    Remote,
    RemoteResolution,
)

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.constants.stack import RemoteName, StackBranch, StackLabel
from basstler_testing.scratch_repository import ScratchRepository
from .dataset import (
    StackRepository,
    StackSampleText,
    make_configuration,
)

# %% configuration layering (personal-notes overrides)


def a_setting_line(setting: StackSetting, value: object) -> str:
    """
    :param setting: The setting to write.
    :param value: Its value.
    :return: The ``stack.toml`` line giving *setting* that value.
    """
    return f'{setting} = "{value}"\n'


def _committed_configuration_path(scratch_repository: ScratchRepository) -> Path:
    """
    Write and commit the repo-default ``stack.toml`` into a scratch repository, beside
    the shell file the personal-notes override is fetched through.

    :param scratch_repository: The scratch repository to write into.
    :return: The path :meth:`Configuration.load` should be pointed at.
    """
    path = scratch_repository.install_stack_configuration(
        content=DatasetLocation.COMMITTED_DEFAULT_STACK_CONFIGURATION.read_text(
            encoding="utf-8"
        )
    )
    scratch_repository.add_remote(
        name=RemoteName.UNEXPECTED, url=StackRepository.FORK.value.clone_url
    )
    return path


def test_load_configuration_uses_committed_defaults_when_no_personal_notes_branch(
    scratch_repository: ScratchRepository, monkeypatch
):
    """
    Load configuration uses committed defaults when no personal notes branch.
    """
    configuration_path = _committed_configuration_path(scratch_repository)
    scratch_repository.resolve_notes_remote_to()
    monkeypatch.chdir(scratch_repository.project_root)

    configuration = Configuration.load(path=configuration_path)

    assert configuration.upstream_remote == RemoteName.UPSTREAM


def test_load_configuration_layers_personal_notes_override_on_top_of_defaults(
    scratch_repository: ScratchRepository, monkeypatch
):
    """
    Load configuration layers personal notes override on top of defaults.
    """
    configuration_path = _committed_configuration_path(scratch_repository)
    scratch_repository.publish_notes_branch(
        files={
            ProjectLocation.PERSONAL_STACK_CONFIGURATION: a_setting_line(
                StackSetting.UPSTREAM_REMOTE, RemoteName.PERSONAL_UPSTREAM
            )
        }
    )
    scratch_repository.resolve_notes_remote_to()
    monkeypatch.chdir(scratch_repository.project_root)

    configuration = Configuration.load(path=configuration_path)

    assert configuration.upstream_remote == RemoteName.PERSONAL_UPSTREAM
    assert configuration.upstream_base == StackBranch.BASE  # untouched default


def test_load_configuration_ignores_personal_notes_branch_without_a_stack_file(
    scratch_repository: ScratchRepository, monkeypatch
):
    """
    Load configuration ignores personal notes branch without a stack file.
    """
    configuration_path = _committed_configuration_path(scratch_repository)
    scratch_repository.publish_notes_branch(
        files={StackSampleText.UNRELATED_FILE: StackSampleText.UNRELATED_CONTENT}
    )
    scratch_repository.resolve_notes_remote_to()
    monkeypatch.chdir(scratch_repository.project_root)

    configuration = Configuration.load(path=configuration_path)

    assert configuration.upstream_remote == RemoteName.UPSTREAM


def test_load_configuration_resolves_the_fork_whatever_the_remote_is_called(
    scratch_repository: ScratchRepository, monkeypatch
):
    """
    Nothing has to be configured: a checkout already knows its own fork.
    """
    configuration_path = _committed_configuration_path(scratch_repository)
    scratch_repository.resolve_notes_remote_to()
    monkeypatch.chdir(scratch_repository.project_root)

    configuration = Configuration.load(path=configuration_path)

    assert configuration.fork_repository == StackRepository.FORK.value
    assert configuration.fork_remote == RemoteName.UNEXPECTED


def test_load_configuration_never_takes_the_separate_notes_remote_as_the_fork(
    scratch_repository: ScratchRepository, monkeypatch
):
    """
    A remote added for the notes repository sits beside the fork without making it
    ambiguous, and is not the fork either.
    """
    configuration_path = _committed_configuration_path(scratch_repository)
    scratch_repository.add_remote(
        name=RemoteName.NOTES, url=StackRepository.NOTES.value.clone_url
    )
    scratch_repository.resolve_notes_remote_to(remote=Path(RemoteName.NOTES))
    monkeypatch.chdir(scratch_repository.project_root)

    configuration = Configuration.load(path=configuration_path)

    assert configuration.fork_remote == RemoteName.UNEXPECTED


def test_load_configuration_takes_the_fork_from_a_personal_notes_override(
    scratch_repository: ScratchRepository, monkeypatch
):
    """
    An override picks between real remotes; it cannot name a fork the checkout cannot
    push to.
    """
    configuration_path = _committed_configuration_path(scratch_repository)
    scratch_repository.add_remote(
        name=RemoteName.THEIRS, url=StackRepository.SOMEBODY_ELSES_FORK.value.clone_url
    )
    scratch_repository.publish_notes_branch(
        files={
            ProjectLocation.PERSONAL_STACK_CONFIGURATION: a_setting_line(
                StackSetting.FORK_REPOSITORY,
                StackRepository.SOMEBODY_ELSES_FORK.value,
            )
        }
    )
    scratch_repository.resolve_notes_remote_to()
    monkeypatch.chdir(scratch_repository.project_root)

    configuration = Configuration.load(path=configuration_path)

    assert configuration.fork_repository == StackRepository.SOMEBODY_ELSES_FORK.value
    assert configuration.fork_remote == RemoteName.THEIRS


def test_notes_that_cannot_be_reached_leave_the_defaults_with_a_warning(
    scratch_repository: ScratchRepository,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    """
    Personal settings that are not applied are said to be missing, so the defaults are
    not taken for them.
    """
    configuration_path = _committed_configuration_path(scratch_repository)
    unreachable = scratch_repository.project_root / "gone.git"
    scratch_repository.resolve_notes_remote_to(remote=unreachable)
    monkeypatch.chdir(scratch_repository.project_root)

    configuration = Configuration.load(path=configuration_path)

    warning, *_ = capsys.readouterr().err.splitlines()
    assert configuration.upstream_remote == RemoteName.UPSTREAM
    assert str(unreachable) in warning


def test_the_warning_about_unread_settings_names_the_way_to_read_them(
    scratch_repository: ScratchRepository,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    """
    The session start reads the notes or says how to reach them.
    """
    _committed_configuration_path(scratch_repository)
    scratch_repository.resolve_notes_remote_to(
        remote=scratch_repository.project_root / "gone.git"
    )
    monkeypatch.chdir(scratch_repository.project_root)

    LayeredStackSettings().values()

    assert (
        PluginLocation.SESSION_START_SCRIPT.path_under_exported_root
        in capsys.readouterr().err
    )


def test_a_reachable_remote_without_notes_is_no_warning(
    scratch_repository: ScratchRepository,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    """
    A project without personal notes misses no setting.
    """
    configuration_path = _committed_configuration_path(scratch_repository)
    scratch_repository.resolve_notes_remote_to()
    monkeypatch.chdir(scratch_repository.project_root)

    Configuration.load(path=configuration_path)

    assert capsys.readouterr().err == ""


@pytest.fixture
def checkout_tracking_a_notes_pointer(
    scratch_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
) -> ScratchRepository:
    """
    Run in a checkout whose notes are kept in a separate repository, on a branch
    tracking ``origin``, whose own notes branch holds only the pointer to it.
    """
    _committed_configuration_path(scratch_repository)
    scratch_repository.write(
        relative_path=StackSampleText.UNRELATED_FILE,
        content=StackSampleText.UNRELATED_CONTENT,
    )
    scratch_repository.commit_everything(message="Start the project")
    scratch_repository.point_origin_at(
        notes_repository=str(scratch_repository.notes_remote_path)
    )
    scratch_repository.run_git(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        GitOption.SET_UPSTREAM,
        RemoteName.ORIGIN,
        SymbolicReference.HEAD,
    )
    scratch_repository.resolve_notes_remote_to()
    monkeypatch.chdir(scratch_repository.project_root)
    return scratch_repository


def test_separate_notes_that_cannot_be_reached_are_warned_about(
    checkout_tracking_a_notes_pointer: ScratchRepository,
    capsys: pytest.CaptureFixture[str],
):
    """
    The notes branch of the tracked remote does not stand in for them unsaid.
    """
    unreachable = checkout_tracking_a_notes_pointer.project_root / "gone.git"
    checkout_tracking_a_notes_pointer.resolve_notes_remote_to(remote=unreachable)

    LayeredStackSettings().values()

    warning, *_ = capsys.readouterr().err.splitlines()
    assert str(unreachable) in warning


def test_separate_notes_repository_without_the_branch_is_no_warning(
    checkout_tracking_a_notes_pointer: ScratchRepository,
    capsys: pytest.CaptureFixture[str],
):
    """
    It answered, so no setting kept there is missed.
    """
    LayeredStackSettings().values()

    assert capsys.readouterr().err == ""


# %% when the notes are asked for


@pytest.fixture
def checkout_naming_its_remote_in_the_notes(
    scratch_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
) -> Path:
    """
    Run in a checkout whose personal notes name the upstream's remote.

    :return: The path :meth:`Configuration.load` should be pointed at.
    """
    configuration_path = _committed_configuration_path(scratch_repository)
    scratch_repository.publish_notes_branch(
        files={
            ProjectLocation.PERSONAL_STACK_CONFIGURATION: a_setting_line(
                StackSetting.UPSTREAM_REMOTE, RemoteName.PERSONAL_UPSTREAM
            )
        }
    )
    scratch_repository.resolve_notes_remote_to()
    monkeypatch.chdir(scratch_repository.project_root)
    return configuration_path


def fetches_among(git_calls: list[tuple[str, ...]]) -> list[tuple[str, ...]]:
    """
    :return: The git commands that ask a remote for a branch.
    """
    return [call for call in git_calls if call[0] == RemoteSubcommand.FETCH]


def test_one_load_asks_for_the_notes_once(
    checkout_naming_its_remote_in_the_notes: Path, git_calls: list[tuple[str, ...]]
):
    """
    The settings are read once, though both the configuration and the remotes come from
    them.
    """
    Configuration.load(path=checkout_naming_its_remote_in_the_notes)

    assert len(fetches_among(git_calls)) == 1


def test_finding_where_a_branch_is_current_asks_for_the_notes_once(
    checkout_naming_its_remote_in_the_notes: Path, git_calls: list[tuple[str, ...]]
):
    """
    Whether the project names an upstream and which base it has come from one reading of
    the settings.
    """
    configuration = Configuration.load(path=checkout_naming_its_remote_in_the_notes)
    git_calls.clear()

    location = Configuration.location_of(
        branch=configuration.upstream_base,
        fork_location=configuration.fork_remote,
        path=checkout_naming_its_remote_in_the_notes,
    )

    assert location == configuration.upstream_location
    assert len(fetches_among(git_calls)) == 1


def test_notes_fetched_just_before_are_read_without_asking_a_remote(
    checkout_naming_its_remote_in_the_notes: Path, git_calls: list[tuple[str, ...]]
):
    """
    The settings the notes hold still apply.
    """
    Configuration.load(path=checkout_naming_its_remote_in_the_notes)
    git_calls.clear()

    configuration = Configuration.load(
        path=checkout_naming_its_remote_in_the_notes, has_fetched_notes=True
    )

    assert configuration.upstream_remote == RemoteName.PERSONAL_UPSTREAM
    assert fetches_among(git_calls) == []


def test_a_clone_holding_no_notes_after_the_fetch_runs_on_the_defaults(
    checkout_naming_its_remote_in_the_notes: Path, git_calls: list[tuple[str, ...]]
):
    """
    A fetch that brought no notes is not tried again.
    """
    configuration = Configuration.load(
        path=checkout_naming_its_remote_in_the_notes, has_fetched_notes=True
    )

    assert configuration.upstream_remote == RemoteName.UPSTREAM
    assert fetches_among(git_calls) == []


# %% resolving which remote is the fork


def resolve(
    remote_urls: dict[str, str],
    fork_repository: Repository | None = None,
    notes_repository: Repository | None = None,
):
    """
    :return: The remotes resolved from *remote_urls*, given the fork and notes
    repositories.
    """
    return RemoteResolution.resolve(
        remote_urls=remote_urls,
        upstream_repository=StackRepository.UPSTREAM.value,
        preferred_upstream_name=RemoteName.PREFERRED_UPSTREAM,
        fork_repository=fork_repository,
        notes_repository=notes_repository,
    )


def test_the_fork_is_the_remote_that_is_not_the_upstream():
    """
    Names carry no meaning: the fork is identified by the repository its URL points at.
    """
    resolution = resolve(
        {
            RemoteName.ORIGIN: StackRepository.UPSTREAM.value.clone_url,
            RemoteName.MINE: StackRepository.SAME_NAMED_FORK.value.clone_url,
        }
    )

    assert resolution.fork == Remote(
        repository=StackRepository.SAME_NAMED_FORK.value, name=RemoteName.MINE
    )
    assert resolution.upstream == Remote(
        repository=StackRepository.UPSTREAM.value, name=RemoteName.ORIGIN
    )


def test_the_fork_resolves_the_same_when_origin_happens_to_be_the_fork():
    """
    The fork resolves the same when origin happens to be the fork.
    """
    resolution = resolve(
        {
            RemoteName.ORIGIN: StackRepository.SAME_NAMED_FORK.value.clone_url,
            RemoteName.UPSTREAM: StackRepository.UPSTREAM.value.clone_url,
        }
    )

    assert resolution.fork == Remote(
        repository=StackRepository.SAME_NAMED_FORK.value, name=RemoteName.ORIGIN
    )


def test_the_fork_resolves_from_a_checkout_that_has_only_the_fork():
    """
    A fresh cloud clone has one remote and no upstream at all.
    """
    resolution = resolve(
        {RemoteName.ORIGIN: StackRepository.SAME_NAMED_FORK.value.clone_url}
    )

    assert resolution.fork == Remote(
        repository=StackRepository.SAME_NAMED_FORK.value, name=RemoteName.ORIGIN
    )
    assert resolution.upstream is None


def test_a_checkout_without_an_upstream_remote_fetches_the_upstream_by_url():
    """
    A checkout without an upstream remote fetches the upstream by url.
    """
    resolution = resolve(
        {RemoteName.ORIGIN: StackRepository.SAME_NAMED_FORK.value.clone_url}
    )

    assert resolution.upstream_location == StackRepository.UPSTREAM.value.clone_url
    assert resolution.upstream_name == RemoteName.PREFERRED_UPSTREAM


def test_a_checkout_with_an_upstream_remote_fetches_the_upstream_through_it():
    """
    A checkout with an upstream remote fetches the upstream through it.
    """
    resolution = resolve(
        {
            RemoteName.ORIGIN: StackRepository.SAME_NAMED_FORK.value.clone_url,
            RemoteName.UPSTREAM: StackRepository.UPSTREAM.value.clone_url,
        }
    )

    assert resolution.upstream_location == RemoteName.UPSTREAM
    assert resolution.upstream_name == RemoteName.UPSTREAM


def test_a_checkout_with_only_the_upstream_is_rejected_rather_than_guessed():
    """
    Treating the upstream as the fork would target every push at the review repository.
    """
    with pytest.raises(ForkRemoteNotFoundError):
        resolve({RemoteName.ORIGIN: StackRepository.UPSTREAM.value.clone_url})


def test_a_separate_notes_repository_is_never_taken_as_the_fork():
    """
    A notes repository holds only notes branches, so it is no candidate for the fork
    even when it is the only remote besides the upstream.
    """
    with pytest.raises(ForkRemoteNotFoundError):
        resolve(
            {
                RemoteName.ORIGIN: StackRepository.UPSTREAM.value.clone_url,
                RemoteName.NOTES: StackRepository.NOTES.value.clone_url,
            },
            notes_repository=StackRepository.NOTES.value,
        )


def test_a_separate_notes_repository_does_not_make_the_fork_ambiguous():
    """
    A separate notes repository does not make the fork ambiguous.
    """
    resolution = resolve(
        {
            RemoteName.ORIGIN: StackRepository.UPSTREAM.value.clone_url,
            RemoteName.MINE: StackRepository.SAME_NAMED_FORK.value.clone_url,
            RemoteName.NOTES: StackRepository.NOTES.value.clone_url,
        },
        notes_repository=StackRepository.NOTES.value,
    )

    assert resolution.fork == Remote(
        repository=StackRepository.SAME_NAMED_FORK.value, name=RemoteName.MINE
    )


def test_two_possible_forks_are_rejected_rather_than_guessed():
    """
    Two possible forks are rejected rather than guessed.
    """
    with pytest.raises(AmbiguousForkRemoteError):
        resolve(
            {
                RemoteName.MINE: StackRepository.SAME_NAMED_FORK.value.clone_url,
                RemoteName.THEIRS: StackRepository.ANOTHER_OWNERS_FORK.value.clone_url,
            }
        )


def test_configuration_disambiguates_two_possible_forks():
    """
    Configuration disambiguates two possible forks.
    """
    resolution = resolve(
        {
            RemoteName.MINE: StackRepository.SAME_NAMED_FORK.value.clone_url,
            RemoteName.THEIRS: StackRepository.ANOTHER_OWNERS_FORK.value.clone_url,
        },
        fork_repository=StackRepository.SAME_NAMED_FORK.value,
    )

    assert resolution.fork == Remote(
        repository=StackRepository.SAME_NAMED_FORK.value, name=RemoteName.MINE
    )


def test_a_remote_that_names_no_repository_is_ignored():
    """
    A local-path remote is not a candidate, and must not make the fork ambiguous.
    """
    resolution = resolve(
        {
            RemoteName.ORIGIN: StackRepository.SAME_NAMED_FORK.value.clone_url,
            RemoteName.BACKUP: StackSampleText.LOCAL_PATH_REMOTE,
        }
    )

    assert resolution.fork == Remote(
        repository=StackRepository.SAME_NAMED_FORK.value, name=RemoteName.ORIGIN
    )


# %% the configuration the shell tooling reads


def test_every_setting_is_printed_under_its_own_field_name(capsys):
    """
    Callers read one setting by name out of this output, so a key that is not a field name
    is a key nobody can look up - and a field that never prints is a setting nobody can read.
    """
    make_configuration().print_settings()

    printed = PrintedConfiguration.read(output=capsys.readouterr().out)

    assert printed == {
        StackSetting.IN_REVIEW_LABEL: StackLabel.IN_REVIEW,
        StackSetting.REBASE_LABEL: StackLabel.REBASE,
        StackSetting.NEEDS_RESOLUTION_LABEL: StackLabel.NEEDS_RESOLUTION,
        StackSetting.FORK_REPOSITORY: StackRepository.FORK.value.full_name,
        StackSetting.FORK_REMOTE: RemoteName.ORIGIN,
        StackSetting.UPSTREAM_REPOSITORY: StackRepository.UPSTREAM.value.full_name,
        StackSetting.UPSTREAM_REMOTE: RemoteName.UPSTREAM,
        StackSetting.UPSTREAM_BASE: StackBranch.BASE,
        StackSetting.UPSTREAM_LOCATION: RemoteName.UPSTREAM,
    }


# %% configuration named rather than inferred


def test_a_named_fork_is_used_where_inference_would_have_refused_to_guess(
    scratch_repository: ScratchRepository, monkeypatch
):
    """
    Two candidate remotes are ambiguous to inference; naming the fork settles it without
    anything being written to the checkout.
    """
    configuration_path = _committed_configuration_path(scratch_repository)
    scratch_repository.add_remote(
        name=RemoteName.THEIRS, url=StackRepository.SOMEBODY_ELSES_FORK.value.clone_url
    )
    scratch_repository.resolve_notes_remote_to()
    monkeypatch.chdir(scratch_repository.project_root)

    with pytest.raises(AmbiguousForkRemoteError):
        Configuration.load(path=configuration_path)

    configuration = Configuration.load(
        path=configuration_path,
        fork_repository=StackRepository.SOMEBODY_ELSES_FORK.value,
    )

    assert configuration.fork_repository == StackRepository.SOMEBODY_ELSES_FORK.value
    assert configuration.fork_remote == RemoteName.THEIRS


def test_a_project_committing_no_stack_file_takes_its_upstream_from_personal_notes(
    scratch_repository: ScratchRepository, monkeypatch
):
    """
    A project that commits nothing of basstler's still has an upstream: the user's own
    personal-notes layer names it.
    """
    configuration_path = scratch_repository.install_stack_configuration(
        content=PackageLocation.STACK_CONFIGURATION.value.read_text(encoding="utf-8")
    )
    scratch_repository.add_remote(
        name=RemoteName.UNEXPECTED, url=StackRepository.FORK.value.clone_url
    )
    scratch_repository.publish_notes_branch(
        files={
            ProjectLocation.PERSONAL_STACK_CONFIGURATION: a_setting_line(
                StackSetting.UPSTREAM_REPOSITORY,
                StackRepository.DIFFERENT_UPSTREAM.value.full_name,
            )
        }
    )
    scratch_repository.resolve_notes_remote_to()
    monkeypatch.chdir(scratch_repository.project_root)

    configuration = Configuration.load(path=configuration_path)

    assert configuration.upstream_repository == StackRepository.DIFFERENT_UPSTREAM.value


# %% a project naming no upstream


def _shipped_configuration_path(scratch_repository: ScratchRepository) -> Path:
    """
    :param scratch_repository: The scratch repository to write into.
    :return: The shipped defaults, which name no upstream, installed into it.
    """
    return scratch_repository.install_stack_configuration(
        content=PackageLocation.STACK_CONFIGURATION.value.read_text(encoding="utf-8")
    )


def test_a_project_naming_no_upstream_follows_its_own_remote(
    scratch_repository: ScratchRepository, monkeypatch
):
    """
    A repository that is not a fork is its own base: its own remote stands where the
    upstream would, and nothing names an upstream.
    """
    configuration_path = _shipped_configuration_path(scratch_repository)
    scratch_repository.add_remote(
        name=RemoteName.ORIGIN, url=StackRepository.FORK.value.clone_url
    )
    scratch_repository.resolve_notes_remote_to()
    monkeypatch.chdir(scratch_repository.project_root)

    configuration = Configuration.load(path=configuration_path)

    assert configuration.upstream_repository is None
    assert configuration.fork_repository == StackRepository.FORK.value
    assert configuration.fork_remote == RemoteName.ORIGIN
    assert configuration.upstream_remote == RemoteName.ORIGIN
    assert configuration.upstream_location == RemoteName.ORIGIN


def test_a_project_naming_no_upstream_and_lacking_its_own_remote_is_refused(
    scratch_repository: ScratchRepository, monkeypatch
):
    """
    A project naming no upstream and lacking its own remote is refused.
    """
    configuration_path = _shipped_configuration_path(scratch_repository)
    scratch_repository.add_remote(
        name=RemoteName.MINE, url=StackRepository.FORK.value.clone_url
    )
    scratch_repository.resolve_notes_remote_to()
    monkeypatch.chdir(scratch_repository.project_root)

    with pytest.raises(OwnRemoteNotFoundError):
        Configuration.load(path=configuration_path)


def test_a_named_upstream_replaces_the_committed_default(
    scratch_repository: ScratchRepository, monkeypatch
):
    """
    A named upstream replaces the committed default.
    """
    configuration_path = _committed_configuration_path(scratch_repository)
    scratch_repository.resolve_notes_remote_to()
    monkeypatch.chdir(scratch_repository.project_root)

    configuration = Configuration.load(
        path=configuration_path,
        upstream_repository=StackRepository.DIFFERENT_UPSTREAM.value,
    )

    assert configuration.upstream_repository == StackRepository.DIFFERENT_UPSTREAM.value
    assert (
        configuration.upstream_location
        == StackRepository.DIFFERENT_UPSTREAM.value.clone_url
    )
