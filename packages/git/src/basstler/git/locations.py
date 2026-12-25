"""
The files and directories the git commands name.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

from basstler.locations import PathEnumeration


class CommonDirectoryFile(PathEnumeration):
    """
    The files git keeps in the directory every worktree of a repository shares, relative
    to it.
    """

    SHALLOW = Path("shallow")
    """
    The commits a shallow clone's history is cut off at, whose parents it lacks, one
    hash per line; missing where nothing is cut off.
    """


class CommitScratchFile(PathEnumeration):
    """
    The files a commit built outside the working tree is staged through, relative to a
    scratch directory of its own.
    """

    INDEX = Path("index")
    """
    The index the commit's tree is staged in, leaving the clone's own untouched.
    """

    BLOB = Path("blob")
    """
    One file's content, written out to be stored as a blob.
    """


class RemoteTrafficDirectory(StrEnum):
    """
    How the scratch directories of :class:`RemoteTrafficFile` are told from others.
    """

    PREFIX = "basstler-git-traffic-"
    """
    What the name of each one starts with.
    """


class RemoteTrafficFile(PathEnumeration):
    """
    The files a running git command's traffic is watched through, relative to a scratch
    directory of its own.
    """

    TRACE = Path("trace")
    """
    What git notes of the traffic.
    """
