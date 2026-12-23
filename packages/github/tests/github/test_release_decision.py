"""
Tests for deciding a release from what a change adds to and removes from what users rely
on.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePosixPath

import pytest

from basstler.git.commands import GitCommandRunner
from basstler.git.commit_range import CommitRange
from basstler.github.release_decision.__main__ import app
from basstler.github.release_decision.decision import ReleaseDecision, ReleasePolicy
from basstler.github.release_decision.surface import SurfaceKind
from basstler.github.release_version import VersionPart
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation

# %% the changes


class SampleVersion(StrEnum):
    """
    The directories of the dataset, each the files of one version or change.
    """

    BASE = "base"
    """
    The version every change starts from.
    """

    COMMAND_ADDED = "command-added"
    """
    The command group has a second command.
    """

    FLAG_RENAMED = "flag-renamed"
    """
    A command's flag has another name.
    """

    SCRIPT_FLAG_ADDED = "script-flag-added"
    """
    The plugin's script takes one more flag.
    """

    VARIABLE_REMOVED = "variable-removed"
    """
    An environment variable is no longer read.
    """

    TEMPLATE_ADDED = "template-added"
    """
    A template is shipped.
    """

    BEHAVIOUR_CHANGED = "behaviour-changed"
    """
    A flag's default differs and every name stays.
    """


@dataclass(frozen=True, kw_only=True)
class SampleRepository:
    """
    A repository holding the base version, to commit changes on.
    """

    git: GitCommandRunner
    """
    Its checkout.
    """

    base_commit: str
    """
    The commit of the base version.
    """

    @staticmethod
    def files_of(*, version: SampleVersion) -> dict[str, str]:
        """
        :param version: A directory of the dataset.
        :return: Its files' texts by path.
        """
        directory = DatasetLocation.RELEASE_DECISION / version
        return {
            path.relative_to(directory).as_posix(): TextFile(path=path).read()
            for path in sorted(directory.rglob("*"))
            if path.is_file() and path.suffix != ".pyc"
        }

    def change(
        self, *, files: dict[str, str], removed_paths: tuple[str, ...] = ()
    ) -> CommitRange:
        """
        :param files: The texts the change writes, by path.
        :param removed_paths: The files it removes.
        :return: The change from the base version.
        """
        return CommitRange(
            git=self.git,
            base_commit=self.base_commit,
            head_commit=self.git.commit_files(
                parent=self.base_commit,
                files=files,
                message="Head",
                removed_paths=removed_paths,
            ),
        )


@pytest.fixture
def sample_repository(tmp_path: Path) -> SampleRepository:
    """
    :return: A repository holding the base version alone.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    git.run("init", "--quiet")
    git.run("config", "user.name", "Test Author")
    git.run("config", "user.email", "author@example.com")
    return SampleRepository(
        git=git,
        base_commit=git.commit_files(
            parent=None,
            files=SampleRepository.files_of(version=SampleVersion.BASE),
            message="Base",
        ),
    )


def reasons_with_source(
    *, decision: ReleaseDecision, commits: CommitRange
) -> list[tuple[SurfaceKind, str, str]]:
    """
    :param decision: A decision on *commits*.
    :param commits: The change decided on.
    :return: Each reason's kind and name, and the source line it points at.
    """
    version = (
        commits.base_commit
        if decision.part is VersionPart.MAJOR
        else commits.head_commit
    )
    return [
        (
            reason.entry.kind,
            reason.entry.full_name,
            commits.git.file_at(commit=version, path=reason.entry.path)
            .splitlines()[reason.entry.line_number - 1]
            .strip(),
        )
        for reason in decision.reasons
    ]


# %% each kind of change


@pytest.mark.parametrize(
    ("version", "part", "reasons"),
    [
        (
            SampleVersion.COMMAND_ADDED,
            VersionPart.MINOR,
            [
                (
                    SurfaceKind.COMMAND,
                    "basstler greeting say-goodbye",
                    "def say_goodbye(*, person: str) -> None:",
                )
            ],
        ),
        (
            SampleVersion.FLAG_RENAMED,
            VersionPart.MAJOR,
            [
                (
                    SurfaceKind.FLAG,
                    "basstler greeting say-hello --times",
                    "def say(*, person: str, times: int = 1) -> None:",
                )
            ],
        ),
        (
            SampleVersion.SCRIPT_FLAG_ADDED,
            VersionPart.MINOR,
            [
                (
                    SurfaceKind.SCRIPT_FLAG,
                    "greet.sh --loudly",
                    "--loudly) LOUDLY=true; shift ;;",
                )
            ],
        ),
        (
            SampleVersion.VARIABLE_REMOVED,
            VersionPart.MAJOR,
            [
                (
                    SurfaceKind.ENVIRONMENT_VARIABLE,
                    "BASSTLER_LANGUAGE",
                    'LANGUAGE = "BASSTLER_LANGUAGE"',
                )
            ],
        ),
        (
            SampleVersion.TEMPLATE_ADDED,
            VersionPart.MINOR,
            [(SurfaceKind.TEMPLATE, "greeting.html", "<p>Hello</p>")],
        ),
        (SampleVersion.BEHAVIOUR_CHANGED, VersionPart.PATCH, []),
    ],
)
def test_a_change_is_decided_by_the_named_things_it_adds_or_removes(
    sample_repository: SampleRepository,
    version: SampleVersion,
    part: VersionPart,
    reasons: list[tuple[SurfaceKind, str, str]],
):
    """
    Each reason names the thing and points at the line declaring it; the sample's
    modules raise when imported, so no decision runs them.
    """
    commits = sample_repository.change(files=SampleRepository.files_of(version=version))
    decision = ReleasePolicy().decide_for_commits(commits=commits)
    assert decision.part is part
    assert reasons_with_source(decision=decision, commits=commits) == reasons


def test_removing_a_skill_is_major(sample_repository: SampleRepository):
    """
    A skill whose instructions are gone can no longer be invoked.
    """
    commits = sample_repository.change(
        files={}, removed_paths=("plugin/skills/greet/SKILL.md",)
    )
    decision = ReleasePolicy().decide_for_commits(commits=commits)
    assert reasons_with_source(decision=decision, commits=commits) == [
        (SurfaceKind.SKILL, "greet", "# Greet")
    ]


def test_moving_a_module_changes_nothing_users_rely_on(
    sample_repository: SampleRepository,
):
    """
    A command keeps its words, and a variable and a component keep their names, in
    whichever module they are declared.
    """
    moved = {
        PurePosixPath("src/basstler/greeting.py"): "src/basstler/polite/greeting.py",
        PurePosixPath("src/basstler/settings.py"): "src/basstler/polite/settings.py",
    }
    texts = SampleRepository.files_of(version=SampleVersion.BASE)
    commits = sample_repository.change(
        files={target: texts[source.as_posix()] for source, target in moved.items()},
        removed_paths=tuple(source.as_posix() for source in moved),
    )
    assert ReleasePolicy().decide_for_commits(commits=commits) == ReleaseDecision(
        part=VersionPart.PATCH, reasons=()
    )


# %% the command


def test_the_command_prints_the_decision(
    sample_repository: SampleRepository, capsys: pytest.CaptureFixture[str]
):
    """
    The command prints the decision on the two commits it is given.
    """
    commits = sample_repository.change(
        files=SampleRepository.files_of(version=SampleVersion.FLAG_RENAMED)
    )
    app(
        [
            commits.base_commit,
            commits.head_commit,
            "--checkout",
            sample_repository.git.working_directory.as_posix(),
        ],
        result_action="return_value",
    )
    decision = ReleasePolicy().decide_for_commits(commits=commits)
    assert capsys.readouterr().out == f"{decision.text}\n"
