"""
Another writer that saves the fixture plan while a session's save is being pushed.
"""

from __future__ import annotations

from enum import StrEnum

from basstler.git_vocabulary.configuration import GitConfigurationKey
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler.plan.merge import PlanVersion
from basstler.plan.model import PlanDocument
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.plan.concurrent_edits import PLAN_IDENTIFIER
from basstler_testing.scratch_repository import GitHook, ScratchRepository

# %% the other writer


class ConcurrentWriterVariable(StrEnum):
    """
    The environment :attr:`DatasetLocation.CONCURRENT_WRITER_HOOK` reads.
    """

    CHECKOUT = "CONCURRENT_WRITER_CHECKOUT"
    """
    The other writer's clone of the notes branch.
    """


def prepare_concurrent_writer(
    repository: ScratchRepository, writes: int, version: PlanVersion | None = None
) -> str:
    """
    Install :attr:`DatasetLocation.CONCURRENT_WRITER_HOOK` as the repository's pre-push
    hook, with a clone of the notes branch for it to push from.

    :param repository: A fixture-built scratch repository.
    :param writes: How many pushes the other writer gets ahead of.
    :param version: A manifest the other writer has committed, unpushed, before its
        first write; ``None`` for writes that change nothing.
    :return: The clone's path, for the run's environment.
    """
    writer = repository.clone_notes_branch(
        destination=repository.project_root.parent / "writer"
    )
    for setting, value in (
        (GitConfigurationKey.USER_NAME, "Another Writer"),
        (GitConfigurationKey.USER_EMAIL, "another-writer@example.invalid"),
        (GitConfigurationKey.SIGNED_COMMITS, "false"),
    ):
        repository.run_git(GitSubcommand.CONFIGURATION, setting, value, cwd=writer)
    if version is not None:
        manifest_path = PlanDocument.MANIFEST.path_within_notes_branch(
            plan_identifier=PLAN_IDENTIFIER
        )
        TextFile(path=writer / manifest_path).write(text=version.manifest_text)
        repository.run_git(
            GitSubcommand.COMMIT,
            GitOption.QUIET,
            GitOption.STAGE_TRACKED_CHANGES,
            GitOption.MESSAGE,
            "edit",
            cwd=writer,
        )
    TextFile(path=writer / ".git" / "writes-remaining").write(text=f"{writes}\n")
    repository.install_git_hook(
        hook=GitHook.PRE_PUSH, script=DatasetLocation.CONCURRENT_WRITER_HOOK
    )
    return writer.as_posix()
