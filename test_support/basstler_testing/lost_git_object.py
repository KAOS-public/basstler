"""
A file git lists and cannot read, as in a clone that lost an object.
"""

from __future__ import annotations

import stat
from pathlib import PurePath

from basstler.git.commands import GitCommandRunner
from basstler.git.revision import Revision
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import GitSubcommand


def lose_file(*, git: GitCommandRunner, revision: Revision, path: PurePath) -> None:
    """
    Delete the object holding a file's text, which the commit goes on naming.

    :param git: The clone, which holds the object loose.
    :param revision: The commit holding the file.
    :param path: The file's path from the commit's root.
    """
    object_hash = git.run(GitSubcommand.REVISION_PARSE, f"{revision}:{path.as_posix()}")
    loose_object = git.working_directory / git.run(
        GitSubcommand.REVISION_PARSE,
        GitOption.GIT_PATH,
        f"objects/{object_hash[:2]}/{object_hash[2:]}",
    )
    loose_object.chmod(stat.S_IWRITE)
    loose_object.unlink()
