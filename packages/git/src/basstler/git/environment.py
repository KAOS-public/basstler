"""
The environment variables the git commands set.
"""

from __future__ import annotations

from basstler.environment import EnvironmentVariable
from basstler.locations import BasstlerShellVariable


class GitVariable(EnvironmentVariable):
    """
    The variables git reads that this package, or its tests, set for the commands run.
    """

    INDEX_FILE = "GIT_INDEX_FILE"
    """
    The index git stages into, in place of the clone's own.
    """

    GLOBAL_CONFIGURATION = "GIT_CONFIG_GLOBAL"
    """
    The file git reads in place of the user's own settings.
    """

    CONFIGURATION_COUNT = "GIT_CONFIG_COUNT"
    """
    How many configuration entries the environment passes to git.
    """

    CONFIGURATION_KEY_PREFIX = "GIT_CONFIG_KEY_"
    """
    Followed by an entry's index, names the variable holding that entry's key.
    """

    CONFIGURATION_VALUE_PREFIX = "GIT_CONFIG_VALUE_"
    """
    Followed by an entry's index, names the variable holding that entry's value.
    """

    CONFIGURATION_PARAMETERS = "GIT_CONFIG_PARAMETERS"
    """
    The settings git puts in force on top of every configuration file, each written
    ``'key=value'`` with a space between them.
    """

    DIRECTORY = "GIT_DIR"
    """
    The git directory to use, in place of the one found from the current directory.
    """

    COMMON_DIRECTORY = "GIT_COMMON_DIR"
    """
    The git directory a repository's worktrees share, in place of the one
    :attr:`DIRECTORY` names.
    """

    WORK_TREE = "GIT_WORK_TREE"
    """
    The directory whose files git works on, in place of the one found from the current
    directory.
    """

    HTTP_LOW_SPEED_LIMIT = "GIT_HTTP_LOW_SPEED_LIMIT"
    """
    The bytes per second below which git counts a web server as too slow.
    """

    HTTP_LOW_SPEED_TIME = "GIT_HTTP_LOW_SPEED_TIME"
    """
    How many seconds git waits for a web server that is too slow.
    """

    ASSUME_DIFFERENT_OWNER = "GIT_TEST_ASSUME_DIFFERENT_OWNER"
    """
    Makes git take every repository for another user's, for tests.
    """

    TRACE = "GIT_TRACE"
    """
    The file git logs each of its own runs to.
    """

    TRACE_PROGRAMS = "GIT_TRACE2"
    """
    The file git notes the start and the end of each of its programs in.
    """

    COMMITTER_DATE = "GIT_COMMITTER_DATE"
    """
    The date git records as a new commit's committer date, in place of the clock's.
    """

    TRACE_PACKETS = "GIT_TRACE_PACKET"
    """
    Where git notes each packet it exchanges with a remote in, a pack's own aside.
    """

    TRACE_PACKFILE = "GIT_TRACE_PACKFILE"
    """
    Where git copies the pack it receives from a remote to.
    """


VARIABLES_NAMING_A_CHECKOUT = frozenset(
    {
        GitVariable.DIRECTORY,
        GitVariable.COMMON_DIRECTORY,
        GitVariable.WORK_TREE,
        GitVariable.INDEX_FILE,
    }
)
"""
What git sets for the commands it starts, a hook or an alias, to name the checkout it
was itself run in.
"""


class GitBasstlerVariable(BasstlerShellVariable):
    """
    The shell configuration's variables the git commands read.
    """

    SESSION_WAITS = "BASSTLER_SESSION_WAITS"
    """
    Set to :attr:`basstler.environment.EnvironmentFlag.TRUE` for what a hook runs while
    the session waits for the hook to end.
    """
