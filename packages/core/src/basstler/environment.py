"""
The environment variables this package reads, grouped by who sets them.

Every group is an :class:`EnvironmentVariable`, so reading one is the same call
whichever group it belongs to, and a variable is named once rather than typed out where
it is read.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum, StrEnum
from pathlib import Path

from basstler.class_property import classproperty
from basstler.credential_origin import CredentialOrigin


class EnvironmentFlag(StrEnum):
    """
    The values a variable that switches something on or off is set to.
    """

    TRUE = "true"
    """
    The thing the variable stands for is on.
    """


class EnvironmentVariable(StrEnum):
    """
    An environment variable, named by its value.

    The base every group of them extends.
    """

    @classproperty
    def holding_folder_lists(cls) -> frozenset[EnvironmentVariable]:
        """
        The variables holding a list of folders, whose paths keep the operating system's
        own separators: Git Bash splits such a list at colons, and so ``D:/a/x`` in two.
        """
        return frozenset(
            {
                OperatingSystemVariable.EXECUTABLE_SEARCH_PATH,
                PythonVariable.IMPORT_PATH,
            }
        )

    def read(self) -> str | None:
        """
        :return: The variable's value in this process's environment, or ``None`` when it
            is not set.
        """
        return os.environ.get(self)

    def is_true(self) -> bool:
        """:return: Whether the variable is set to :attr:`EnvironmentFlag.TRUE`."""
        return self.read() == EnvironmentFlag.TRUE


class OperatingSystemVariable(EnvironmentVariable):
    """
    The variables the operating system sets for every process.
    """

    EXECUTABLE_SEARCH_PATH = "PATH"
    """
    The directories a program is searched for in.
    """

    HOME = "HOME"
    """
    The user's home directory on Linux and macOS; on Windows, :meth:`pathlib.Path.home`
    reads ``USERPROFILE`` instead.
    """

    WINDOWS_DIRECTORY = "SYSTEMROOT"
    """
    The Windows installation's own directory, set only on Windows, spelled as Windows
    lists it in a copy of the environment.
    """

    WINDOWS_USER_NAME = "USERNAME"
    """
    The logged-on user's account name, set only on Windows.
    """

    WINDOWS_USER_DOMAIN = "USERDOMAIN"
    """
    The domain of the logged-on user's account, the computer's name for a local one,
    set only on Windows.
    """


class PythonVariable(EnvironmentVariable):
    """
    The variables an interpreter reads when it starts.
    """

    IMPORT_PATH = "PYTHONPATH"
    """
    The directories an interpreter searches for imports ahead of its installed packages.
    """

    NO_BYTECODE = "PYTHONDONTWRITEBYTECODE"
    """
    Set to anything, keeps an interpreter from caching the bytecode of what it imports.
    """

    BYTECODE_DIRECTORY = "PYTHONPYCACHEPREFIX"
    """
    The directory an interpreter keeps and looks for cached bytecode in, instead of a
    ``__pycache__`` beside each source.
    """


class UvVariable(EnvironmentVariable):
    """
    The variables ``uv`` reads.
    """

    PROJECT_ENVIRONMENT = "UV_PROJECT_ENVIRONMENT"
    """
    The directory ``uv sync`` installs a project into, in place of its ``.venv``.
    """


class GitBashVariable(EnvironmentVariable):
    """
    The variables Git for Windows' bash (MSYS2) reads before it starts a program.
    """

    ARGUMENT_CONVERSION_EXCLUSIONS = "MSYS2_ARG_CONV_EXCL"
    """
    The ``;``-separated prefixes of the arguments it passes on as written rather than
    rewriting them as Windows paths.
    """


class GitCheckoutVariable(EnvironmentVariable):
    """
    What git sets for the commands it starts, a hook or an alias, to name the checkout
    it was itself run in.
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

    INDEX_FILE = "GIT_INDEX_FILE"
    """
    The index git reads and writes, in place of the checkout's own.
    """

    @classmethod
    def environment_in(cls, *, working_directory: Path) -> dict[str, str]:
        """
        :param working_directory: The directory a git command is run in.
        :return: This process's variables for the command, these among them only where
            it runs in the directory this process works in, which they are about.
        """
        variables = dict(os.environ)
        if (
            variables.keys().isdisjoint(cls)
            or working_directory.resolve() == Path.cwd().resolve()
        ):
            return variables
        return {name: value for name, value in variables.items() if name not in cls}


class GitHubCredentialVariable(CredentialOrigin, EnvironmentVariable):
    """
    The variables a GitHub token is read from, in the order they are tried.
    """

    GH_TOKEN = "GH_TOKEN"
    """
    The token the ``gh`` CLI reads, preferred where both are set.
    """

    GITHUB_TOKEN = "GITHUB_TOKEN"
    """
    The token GitHub Actions hands a workflow.
    """

    def describe_credential(self) -> str:
        """
        :return: :meth:`CredentialOrigin.describe_credential`: the token in this
            variable.
        """
        return f"the token in {self}"

    def suggest_renewal(self) -> str:
        """
        :return: :meth:`CredentialOrigin.suggest_renewal`: set a valid token in this
            variable.
        """
        return f"Set a valid token in {self}."

    @classmethod
    def first_set(cls) -> GitHubCredentialVariable | None:
        """
        :return: The first variable holding a non-empty token, in the order they are
            tried, or ``None`` when none does.
        """
        return next((variable for variable in cls if variable.read()), None)

    @classmethod
    def first_token(cls) -> str | None:
        """
        :return: The first non-empty token, in the order the variables are tried, or
            ``None`` when none is set.
        """
        variable = cls.first_set()
        return None if variable is None else variable.read()


class GitHubActionsRunnerVariable(EnvironmentVariable):
    """
    An environment variable a GitHub Actions runner sets for the steps it runs.
    """


class GitHubActionsVariable(GitHubActionsRunnerVariable):
    """
    The runner's variables several distributions read.
    """

    ACTIONS = "GITHUB_ACTIONS"
    """
    :attr:`EnvironmentFlag.TRUE` in every step GitHub Actions runs.
    """

    REPOSITORY_OWNER = "GITHUB_REPOSITORY_OWNER"
    """
    The owner of the repository the workflow runs in.
    """

    STEP_SUMMARY = "GITHUB_STEP_SUMMARY"
    """
    The file a step appends its Markdown job summary to.
    """

    RUNNER_TEMPORARY_DIRECTORY = "RUNNER_TEMP"
    """
    A directory the runner empties for each job, which steps hand files through.
    """


# %% the user's own directories


@dataclass(frozen=True)
class UserDirectorySpecification:
    """
    A variable naming one of the user's own directories, and where that directory is
    when it is unset.
    """

    variable: str
    """
    The environment variable's name.
    """

    default_under_home: Path
    """
    The directory when the variable is unset or empty, relative to the home directory.
    """

    def directory(self, *, environment: Mapping[str, str]) -> Path:
        """
        :param environment: The environment that may set :attr:`variable`.
        :return: The directory it names, or its default.
        """
        named = environment.get(self.variable)
        if named:
            return Path(named)
        return Path.home() / self.default_under_home


class UserDirectoryVariable(UserDirectorySpecification, Enum):
    """
    The variables naming a user's own directories: those the XDG Base Directory
    specification defines, and the one Windows sets.
    """

    CONFIGURATION_HOME = "XDG_CONFIG_HOME", Path(".config")
    """
    Where programs read the user's configuration from.
    """

    DATA_HOME = "XDG_DATA_HOME", Path(".local") / "share"
    """
    Where programs keep the user's data, desktop entries included.
    """

    CACHE_HOME = "XDG_CACHE_HOME", Path(".cache")
    """
    Where programs keep what they can build again.
    """

    ROAMING_APPLICATION_DATA = "APPDATA", Path("AppData") / "Roaming"
    """
    Where Windows keeps what follows the user between computers, the Start Menu's
    shortcuts included.
    """
