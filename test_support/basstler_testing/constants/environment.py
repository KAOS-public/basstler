"""
Environment variables and file modes the scratch-environment suites share.
"""

from __future__ import annotations

from enum import IntEnum, StrEnum

from basstler.class_property import classproperty
from basstler.environment import EnvironmentVariable
from basstler.locations import ClaudeCodeVariable


class ScrubbedEnvironmentPrefix(StrEnum):
    """
    Variables a scratch run must not inherit, by the prefix of their name.

    The session running this suite legitimately has all of them set, and every one of them
    changes what a hook resolves - so a test asserting the default resolution has to be run
    without them rather than around them.
    """

    PERSONAL_NOTES = "CLAUDE_PERSONAL_NOTES_"
    """
    The personal-notes remote, branch and path overrides.
    """

    PROJECT_DIRECTORY = "CLAUDE_PROJECT_DIR"
    """
    The project Claude Code names, which the hooks resolve their project from first.
    """

    ENVIRONMENT_FILE = "CLAUDE_ENV_FILE"
    """
    The file a SessionStart hook exports variables to the session through.
    """

    CLOUD_SESSION = ClaudeCodeVariable.REMOTE.value
    """
    Whether the run is in a Claude Code cloud session, which makes the hooks read GitHub.
    """

    BASSTLER = "BASSTLER_"
    """
    The plugin root, the package's home and anything else the configuration exports.
    """

    GIT_AUTHOR = "GIT_AUTHOR_"
    """
    The commit author git would otherwise take from the configuration.
    """

    GIT_COMMITTER = "GIT_COMMITTER_"
    """
    The committer git would otherwise take from the configuration.
    """

    @classproperty
    def claude_code_session(cls) -> tuple[ScrubbedEnvironmentPrefix, ...]:
        """
        Those of the variables naming what the running Claude Code session works on.
        """
        return (
            cls.PERSONAL_NOTES,
            cls.PROJECT_DIRECTORY,
            cls.ENVIRONMENT_FILE,
            cls.CLOUD_SESSION,
        )


class ConfigurationVariable(StrEnum):
    """
    The variables of the shell configuration the tests read back, named once.
    """

    ENVIRONMENT_INTERPRETER = "BASSTLER_ENVIRONMENT_INTERPRETER"
    """
    The interpreter of the package's own environment.
    """

    PYTHON = "BASSTLER_PYTHON"
    """
    The interpreter every caller runs a module of the package with.
    """

    WORKSPACE = "BASSTLER_WORKSPACE"
    """
    The workspace the package is installed from: the checkout, or a release's clone.
    """

    INSTALL_COMMAND = "BASSTLER_INSTALL_COMMAND"
    """
    The array holding the command that installs the package into its environment.
    """

    INSTALLED_SOURCE_FILE = "BASSTLER_INSTALLED_SOURCE_FILE"
    """
    The file recording what the environment's package was installed from.
    """

    INSTALLED_PLUGIN_DIGEST_FILE = "BASSTLER_INSTALLED_PLUGIN_DIGEST_FILE"
    """
    The file recording the digest of the plugin the environment's package was installed
    for.
    """

    INSTALLED_DECLARATIONS_FILE = "BASSTLER_INSTALLED_DECLARATIONS_FILE"
    """
    The file recording the digest of the declarations the environment holds in full.
    """

    FAILED_DECLARATIONS_FILE = "BASSTLER_FAILED_DECLARATIONS_FILE"
    """
    The file recording the digest of the declarations an install failed for, and why.
    """

    INSTALL_LOCK = "BASSTLER_INSTALL_LOCK"
    """
    The directory held while the package's environment is installed into.
    """

    INSTALL_WAIT_SECONDS = "BASSTLER_INSTALL_WAIT_SECONDS"
    """
    How long a caller waits for an install another process holds the lock for.
    """

    PUSH_WAIT_SECONDS = "BASSTLER_PUSH_WAIT_SECONDS"
    """
    How long a save waits before it repeats a push refused by an unmoved notes branch.
    """

    SAVE_ATTEMPTS = "SAVE_ATTEMPTS"
    """
    How many pushes a save makes before it gives up.
    """

    PYTHON_REQUIREMENT = "BASSTLER_PYTHON_REQUIREMENT"
    """
    The interpreters the package supports.
    """

    PYTHON_VERSIONS = "BASSTLER_PYTHON_VERSIONS"
    """
    The supported Python versions, newest first, separated by spaces.
    """

    HOME = "BASSTLER_HOME"
    """
    Where the package's environment and its installed ``uv`` live.
    """

    REPOSITORY_URL = "BASSTLER_REPOSITORY_URL"
    """
    The repository an installed plugin's package is installed from.
    """

    UV_DIRECTORY = "BASSTLER_UV_DIRECTORY"
    """
    Where a session start installs ``uv`` when it finds neither ``uv`` nor a supported
    interpreter.
    """

    PACKAGE_STATE = "BASSTLER_PACKAGE_STATE"
    """
    How the last attempt at an install ended.
    """

    INSTALL_MARKER = "BASSTLER_INSTALL_MARKER"
    """
    The file a session start holds its process id in while it installs the package.
    """

    PERSONAL_NOTES_REFERENCE = "PERSONAL_NOTES_REFERENCE"
    """
    The ref the personal-notes branch is fetched into.
    """

    CONFIGURED_NOTES_SOURCE = "CONFIGURED_NOTES_SOURCE"
    """
    The ref keeping what the configured remote last served of the notes branch.
    """

    UPSTREAM_NOTES_SOURCES = "UPSTREAM_NOTES_SOURCES"
    """
    The directory of the refs keeping what each upstream remote last served of it.
    """

    PULL_REQUEST_PROGRESS_DIRECTORY = "PR_PROGRESS_DIRECTORY"
    """
    The notes branch's directory of progress notes.
    """

    NOTES_REMOTE = "NOTES_REMOTE"
    """
    The remote, or URL, every read and write of the notes branch goes to.
    """

    NOTES_REMOTE_SOURCE = "NOTES_REMOTE_SOURCE"
    """
    Which setting, pointer or default :attr:`NOTES_REMOTE` came from.
    """

    NOTES_REPOSITORY_POINTER_KEY = "NOTES_REPOSITORY_POINTER_KEY"
    """
    The git config key the pointer on origin's notes branch names the notes repository
    under.
    """

    NOTES_REPOSITORY_RECORD = "NOTES_REPOSITORY_RECORD"
    """
    The file session start records the notes repository origin's pointer names in.
    """


class TemporaryDirectoryVariable(EnvironmentVariable):
    """
    The variable that moves where programs make their temporary files.
    """

    TEMPORARY_DIRECTORY = "TMPDIR"
    """
    The directory, read on Linux and macOS.
    """


class ColourVariable(EnvironmentVariable):
    """
    The variables that make a program colour what it prints.
    """

    FORCE_COLOUR = "FORCE_COLOR"
    """
    Colours it even where no terminal reads it.
    """


class SearchPathVariable(EnvironmentVariable):
    """
    The search-path variables a test sets or reads for a subprocess.
    """

    EXECUTABLE_SEARCH_PATH = "PATH"
    """
    The directories a shell searches for a command.
    """


class FileMode(IntEnum):
    """
    The permission bits a test gives a file it writes.
    """

    EXECUTABLE = 0o755
    """
    Readable and runnable by everyone, writable by its owner.
    """

    READ_ONLY_DIRECTORY = 0o555
    """
    A directory everyone can list and enter but no one can add to or delete from.
    """

    READ_ONLY_FILE = 0o444
    """
    A file everyone can read but no one can write to.
    """


class InterpreterName(StrEnum):
    """
    The names the hooks run a Python interpreter by.
    """

    PYTHON3 = "python3"
    """
    The name the shell configuration falls back to before the package environment
    exists, which a Windows virtual environment does not provide.
    """


class InterpreterVariable(StrEnum):
    """
    Variables the Python interpreter reads when it starts.
    """

    STREAM_ENCODING = "PYTHONIOENCODING"
    """
    The encoding an interpreter reads and writes its standard streams in.
    """

    HASH_SEED = "PYTHONHASHSEED"
    """
    The seed the interpreter hashes strings with.
    """


class MeanwhileHookVariable(StrEnum):
    """
    The variables ``dataset/meanwhile-hook.sh`` reads.
    """

    WORKTREE = "MEANWHILE_WORKTREE"
    """
    The worktree the hook runs its command in.
    """

    COMMAND = "MEANWHILE_COMMAND"
    """
    The git command it runs, its words separated by spaces.
    """


class ScriptRunningHookVariable(StrEnum):
    """
    The variables ``dataset/script-running-hook.sh`` reads.
    """

    SCRIPT = "SCRIPT_THE_HOOK_RUNS"
    """
    The script it runs.
    """

    ARGUMENTS = "ARGUMENTS_OF_THE_SCRIPT"
    """
    What it gives the script, one argument on each line.
    """


class AnotherSessionStubVariable(StrEnum):
    """
    The variables ``dataset/stubs/git_with_another_session.sh`` reads.
    """

    NOTES_BRANCH = "NOTES_BRANCH_OF_ANOTHER_SESSION"
    """
    The notes branch the other session fetches from ``origin``.
    """

    FETCHED_NOTES_REFERENCE = "FETCHED_NOTES_REFERENCE"
    """
    The reference every session of the clone fetches it into.
    """


class FailingFetchStubVariable(StrEnum):
    """
    The variables ``dataset/stubs/git_failing_one_fetch.sh`` reads.
    """

    FAILING_FETCH = "FAILING_FETCH"
    """
    Which fetch from ``origin`` fails, counted from one.
    """

    FETCH_COUNT_FILE = "FETCH_COUNT_FILE"
    """
    The file the stub keeps the number of those fetches in.
    """


class SilentRemoteStubVariable(StrEnum):
    """
    The variables ``dataset/stubs/git-remote-silent.sh`` reads.
    """

    CALL_LOG = "SILENT_REMOTE_CALL_LOG"
    """
    The file the stub adds a line to each time git asks the remote: how many seconds git
    lets a web server send nothing, or ``without a limit``.
    """

    REASON = "SILENT_REMOTE_REASON"
    """
    Why git gave up on the remote, in git's words.
    """


class LingeringRemoteStubVariable(StrEnum):
    """
    The variables ``dataset/stubs/git-remote-lingering.sh`` reads.
    """

    PROCESS_ENDED = "LINGERING_PROCESS_ENDED"
    """
    The file the process the stub leaves behind creates when it ends.
    """


class BashStubVariable(StrEnum):
    """
    The variables ``dataset/stubs/bash.sh`` reads.
    """

    CALL_LOG = "STUB_BASH_CALL_LOG"
    """
    The file every script the stub is asked to run is recorded in, one per line.
    """


class RecordingPythonStubVariable(StrEnum):
    """
    The variables ``dataset/stubs/recording_python.sh`` reads.
    """

    CALL_LOG = "STUB_PYTHON_CALL_LOG"
    """
    The file every argument the stub is given is recorded in, one per line.
    """


class RecordingUvStubVariable(StrEnum):
    """
    The variables ``dataset/stubs/recording_uv.sh`` reads.
    """

    CALL_LOG = "STUB_UV_CALL_LOG"
    """
    The file every argument the stub is given is recorded in, one per line.
    """

    PYTHON = "STUB_UV_PYTHON"
    """
    The interpreter a sync puts into the project environment.
    """


class ReviewTriageScriptVariable(StrEnum):
    """
    The variables ``scripts/review-triage.sh`` reads.
    """

    HOME = "BASSTLER_HOME"
    """
    Where the script keeps basstler's environment and the repositories' clones.
    """

    REFERENCE = "BASSTLER_REF"
    """
    The basstler branch, tag or commit the script runs.
    """

    SOURCE_REPOSITORY = "BASSTLER_REPOSITORY"
    """
    The repository the script installs basstler from.
    """

    GIT_PROTOCOL = "BASSTLER_GIT_PROTOCOL"
    """
    How git reaches the repository, ``ssh`` or ``https``.
    """


class ShellExitStatus(IntEnum):
    """
    Statuses bash itself exits with, rather than a script it runs.
    """

    COMMAND_NOT_FOUND = 127
    """
    A command bash was asked to run does not exist.
    """


class SessionStartStepVariable(StrEnum):
    """
    The environment variables the session-start steps of the tests read.
    """

    CHECKED_FILE = "BASSTLER_TESTING_CHECKED_FILE"
    """
    The file a check says whether it is there.
    """


class CheckSetupStubVariable(StrEnum):
    """
    The variables ``dataset/stubs/check_setup_fails.sh`` reads.
    """

    ERROR = "STUB_CHECK_SETUP_ERROR"
    """
    What the stub prints to standard error.
    """

    STATUS = "STUB_CHECK_SETUP_STATUS"
    """
    The status the stub exits with.
    """


class GitStubVariable(StrEnum):
    """
    The variables ``dataset/stubs/old_git.sh`` reads.
    """

    GIT = "STUB_GIT"
    """
    The git each run is handed to.
    """


class InterpreterStubVariable(StrEnum):
    """
    The variables ``dataset/stubs/interpreter_logging_its_runs.sh`` reads.
    """

    RUN_LOG = "STUB_INTERPRETER_RUN_LOG"
    """
    The file each run's arguments are appended to, one line a run.
    """

    INTERPRETER = "STUB_INTERPRETER"
    """
    The interpreter each run is handed to.
    """


class PullRequestStubVariable(StrEnum):
    """
    The variables ``dataset/stubs/pull_request_source_from_recording.py`` reads.
    """

    RECORDING = "STUB_PULL_REQUESTS"
    """
    The ``pr_data.json``-shaped file the pull requests are read from; unset, none exists,
    and naming a missing file, every read gets no answer.
    """


class ServiceControllerStubVariable(StrEnum):
    """
    The variables ``dataset/stubs/systemctl.sh`` reads.
    """

    CALL_LOG = "STUB_SYSTEMCTL_LOG"
    """
    The file each call's arguments are appended to, one line a call.
    """

    EXIT_CODE = "STUB_SYSTEMCTL_EXIT_CODE"
    """
    The status each call exits with; unset, 0.
    """

    HELD_CALL = "STUB_SYSTEMCTL_HELD_CALL"
    """
    The word of the calls that wait, once logged, for :attr:`LET_GO`; unset, none does.
    """

    LET_GO = "STUB_SYSTEMCTL_LET_GO"
    """
    The file whose existence lets the held calls go on.
    """
