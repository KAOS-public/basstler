"""
A file git lists and cannot read, as in a clone that lost an object.
"""

from __future__ import annotations

import stat
from pathlib import PurePath

from basstler.git.commands import GitCommandRunner
from basstler.git.revision import Revision


def lose_file(*, git: GitCommandRunner, revision: Revision, path: PurePath) -> None:
    """
    Delete the object holding a file's text, which the commit goes on naming.

    :param git: The clone, which holds the object loose.
    :param revision: The commit holding the file.
    :param path: The file's path from the commit's root.
    """
    object_hash = git.run("rev-parse", f"{revision}:{path.as_posix()}")
    loose_object = git.working_directory / git.run(
        "rev-parse", "--git-path", f"objects/{object_hash[:2]}/{object_hash[2:]}"
    )
    loose_object.chmod(stat.S_IWRITE)
    loose_object.unlink()
