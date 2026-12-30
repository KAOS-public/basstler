"""
Removing a directory and everything in it, read-only entries included.
"""

from __future__ import annotations

import os
import shutil
import stat
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

# %% the tree


@dataclass(frozen=True, kw_only=True)
class DirectoryTree:
    """
    A directory and everything in it, such as a clone whose object files git left read-
    only, which Windows refuses to delete.
    """

    root: Path
    """
    The directory at the top of the tree.
    """

    ignore_non_permission_errors: bool = False
    """
    Whether an entry that refuses removal for a reason other than being read-only is
    left in place instead of raising.
    """

    leave_refused_entries: bool = False
    """
    Whether every entry that refuses removal is left as it is, for whatever reason, such
    as a file Windows keeps because a program has it open.
    """

    def remove(self) -> None:
        """
        Delete the tree, making each entry that refuses deletion writable first; a tree
        that is not there is left as it is.
        """
        if not self.root.exists():
            return
        shutil.rmtree(
            self.root,
            onexc=lambda removal, path, refusal: self.handle_refusal(
                removal=removal, path=path, refusal=refusal
            ),
        )

    def handle_refusal(
        self, *, removal: Callable[[str], object], path: str, refusal: BaseException
    ) -> None:
        """
        Make *path* and the directory of the tree holding it writable, then remove it
        again.

        :param removal: The function that refused to open or remove *path*.
        :param path: The entry it refused; one that is gone is left at that.
        :param refusal: Why it refused; raised again unless it is a permission error a
            changed mode may cure or :attr:`ignore_non_permission_errors` is set.
        """
        if self.leave_refused_entries or isinstance(refusal, FileNotFoundError):
            return
        if not isinstance(refusal, PermissionError):
            if self.ignore_non_permission_errors:
                return
            raise refusal
        entry = Path(path)
        # The directory holding the root is outside the tree.
        holders = () if entry == self.root else (entry.parent,)
        made_writable = [
            changed
            for changed in (*holders, entry)
            if self.make_writable(entry=changed)
        ]
        if removal not in (os.open, os.scandir, os.lstat):
            removal(path)
            return
        if not made_writable:
            raise refusal
        replace(self, root=entry).remove()

    @staticmethod
    def make_writable(*, entry: Path) -> bool:
        """
        Let the owner read, change and enter an entry, unless its mode is also that of
        something outside the tree.

        :param entry: The entry.
        :return: Whether its mode was changed.
        """
        status = entry.lstat()
        # Only Windows asks for a writable file to delete one, whatever its other names.
        has_other_names = (
            os.name != "nt" and not stat.S_ISDIR(status.st_mode) and status.st_nlink > 1
        )
        writable = stat.S_IMODE(status.st_mode) | stat.S_IRWXU
        if (
            stat.S_ISLNK(status.st_mode)
            or has_other_names
            or writable == stat.S_IMODE(status.st_mode)
        ):
            return False
        entry.chmod(writable)
        return True
