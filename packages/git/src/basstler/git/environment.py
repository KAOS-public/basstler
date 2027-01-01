"""
The environment variables the git commands set.
"""

from __future__ import annotations

from basstler.environment import EnvironmentVariable, GitCheckoutVariable
from basstler.locations import BasstlerShellVariable


class GitVariable(EnvironmentVariable):
    """
    The variables git reads that this package, or its tests, set for the commands run.
    """

    INDEX_FILE = GitCheckoutVariable.INDEX_FILE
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

    DIRECTORY = GitCheckoutVariable.DIRECTORY
    """
    The git directory to use, in place of the one found from the current directory.
    """

    COMMON_DIRECTORY = GitCheckoutVariable.COMMON_DIRECTORY
    """
    The git directory a repository's worktrees share, in place of the one
    :attr:`DIRECTORY` names.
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

    TERMINAL_PROMPT = "GIT_TERMINAL_PROMPT"
    """
    Set to ``0`` to have git fail instead of asking in the terminal.
    """

    ASKPASS = "GIT_ASKPASS"
    """
    The program git asks for a user name or a password with, none at all when empty.
    """

    SSH_COMMAND = "GIT_SSH_COMMAND"
    """
    The shell command git connects over ssh with, before ``core.sshCommand`` and
    :attr:`SSH_PROGRAM`.
    """

    SSH_PROGRAM = "GIT_SSH"
    """
    The program git connects over ssh with, given no option of the user's.
    """

    SSH_ASKPASS_USE = "SSH_ASKPASS_REQUIRE"
    """
    Set to ``never`` to have ssh open no window asking for a passphrase.
    """

    CREDENTIAL_MANAGER_QUESTIONS = "GCM_INTERACTIVE"
    """
    Set to ``never`` to have Git Credential Manager open no window to log in with.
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
