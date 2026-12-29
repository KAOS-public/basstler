"""
A directory standing in for GitHub, holding repositories whose notes branch carries
given plans files.
"""

from __future__ import annotations

from pathlib import Path

from basstler.git.commands import GitCommandRunner
from basstler.git_vocabulary.configuration import GitConfigurationKey
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.reference import SymbolicReference
from basstler.git_vocabulary.subcommand import GitSubcommand, RemoteSubcommand
from basstler.github.repository import Repository
from basstler.locations import ProjectLocation
from basstler.shell_configuration import PersonalNotesSetting
from basstler.text_file import TextFile

# %% publishing a notes branch


def publish_notes(
    remote_root: Path, repository: Repository, files: dict[Path, str]
) -> None:
    """
    Create a bare repository standing in for one on GitHub, whose notes branch holds
    ``files``.

    :param remote_root: The directory standing in for GitHub, as
        :meth:`Repository.clone_url_under` takes it.
    :param repository: The repository to create under it.
    :param files: File contents, keyed by their path inside the plans directory.
    """
    remote = Path(repository.clone_url_under(root=str(remote_root)))
    work = remote.with_suffix(".work")
    for directory in (remote, work):
        directory.mkdir(parents=True)
        GitCommandRunner(working_directory=directory).run(
            GitSubcommand.INITIALIZE, GitOption.QUIET
        )
    GitCommandRunner(working_directory=remote).run(
        GitSubcommand.CONFIGURATION, GitConfigurationKey.BARE, "true"
    )
    for relative_path, content in files.items():
        path = work / ProjectLocation.PLANS / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        TextFile(path=path).write(text=content)
    git = GitCommandRunner(working_directory=work)
    git.run(GitSubcommand.ADD, GitOption.ALL_CHANGES)
    git.run(
        GitOption.CONFIGURATION,
        f"{GitConfigurationKey.USER_NAME}=t",
        GitOption.CONFIGURATION,
        f"{GitConfigurationKey.USER_EMAIL}=t@t",
        GitSubcommand.COMMIT,
        GitOption.QUIET,
        GitOption.ALLOW_EMPTY,
        GitOption.MESSAGE,
        "n",
    )
    git.run(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        str(remote),
        f"{SymbolicReference.HEAD}:{PersonalNotesSetting.BRANCH.default}",
    )
