"""
The keys of git's configuration, and what basstler sets some of them to.
"""

from __future__ import annotations

from enum import StrEnum

# %% settings there is one of


class GitConfigurationKey(StrEnum):
    """
    A key of git's configuration, as ``git config`` takes it.
    """

    AUTOMATIC_LINE_ENDINGS = "core.autocrlf"
    """
    Whether files are checked out with Windows line endings.
    """

    AUTOMATIC_MAINTENANCE = "maintenance.auto"
    """
    Whether git tidies the repository after some commands.
    """

    BARE = "core.bare"
    """
    Whether the repository has no working tree.
    """

    BRANCH_REBASE_ON_PULL = "branch.autoSetupRebase"
    """
    Which new branches are set up to rebase when pulled.
    """

    BRANCH_TRACKING = "branch.autoSetupMerge"
    """
    Which new branches are set up to track the one they start from.
    """

    COLOR = "color.ui"
    """
    Whether output is coloured.
    """

    COLUMNS = "column.ui"
    """
    Whether lists are printed in columns.
    """

    CREDENTIAL_HELPER = "credential.helper"
    """
    The program asked for credentials.
    """

    DIFF_CONTEXT_BETWEEN_HUNKS = "diff.interHunkContext"
    """
    How many lines between two hunks are shown to join them.
    """

    DIFF_COMPARES_TOUCHED_FILES = "diff.autoRefreshIndex"
    """
    Whether a diff leaves out a file that was written anew with the same content.
    """

    DIFF_EXTERNAL = "diff.external"
    """
    The program that shows differences instead of git.
    """

    DIFF_MNEMONIC_PREFIX = "diff.mnemonicPrefix"
    """
    Whether a diff names its sides by what is compared.
    """

    DIFF_NO_PREFIX = "diff.noprefix"
    """
    Whether a diff's paths carry no prefix.
    """

    FETCH_NEGOTIATION = "fetch.negotiationAlgorithm"
    """
    How a fetch finds the commits both sides have.
    """

    FETCH_UNPACK_LIMIT = "fetch.unpackLimit"
    """
    From how many objects on a fetch keeps its pack.
    """

    FILE_SYSTEM_MONITOR = "core.fsmonitor"
    """
    The program that tells git which files changed.
    """

    HOOKS_DIRECTORY = "core.hooksPath"
    """
    The directory git runs hooks from.
    """

    LOG_SHOWS_SIGNATURE = "log.showSignature"
    """
    Whether the log verifies and prints signatures.
    """

    MERGE_CONFLICT_STYLE = "merge.conflictStyle"
    """
    How conflicting parts are written into a file.
    """

    MERGE_FAST_FORWARD = "merge.ff"
    """
    Whether a merge may only move the branch.
    """

    MERGE_LOG = "merge.log"
    """
    Whether a merge's message lists the merged commits.
    """

    MERGE_STASHES = "merge.autostash"
    """
    Whether a merge sets uncommitted changes aside.
    """

    MERGE_VERIFIES_SIGNATURES = "merge.verifySignatures"
    """
    Whether a merge refuses unsigned commits.
    """

    PULL_STRATEGY = "pull.twohead"
    """
    The strategy that merges two commits.
    """

    QUOTED_PATHS = "core.quotePath"
    """
    Whether paths outside ASCII are printed escaped.
    """

    REBASE_MOVES_BRANCHES = "rebase.updateRefs"
    """
    Whether a rebase moves the other branches in it.
    """

    RECEIVE_CHECKED_OUT_BRANCH = "receive.denyCurrentBranch"
    """
    What a push to the checked-out branch does.
    """

    RECORDED_RESOLUTIONS = "rerere.enabled"
    """
    Whether conflict resolutions are recorded and reused.
    """

    RECORDED_RESOLUTIONS_STAGED = "rerere.autoUpdate"
    """
    Whether a reused resolution is staged.
    """

    SAFE_DIRECTORY = "safe.directory"
    """
    A repository of another user git may work in.
    """

    SIGNED_COMMITS = "commit.gpgSign"
    """
    Whether every commit is signed.
    """

    SIGNING_FORMAT = "gpg.format"
    """
    The kind of key commits are signed with.
    """

    SIGNING_PROGRAM = "gpg.program"
    """
    The program that signs commits.
    """

    SSH_COMMAND = "core.sshCommand"
    """
    The program that connects to a remote over SSH.
    """

    SSH_VARIANT = "ssh.variant"
    """
    Which options the SSH program takes.
    """

    UPLOAD_PACK_ANY_COMMIT = "uploadpack.allowAnySHA1InWant"
    """
    Whether a fetch may ask for any object.
    """

    UPLOAD_PACK_FILTER = "uploadpack.allowFilter"
    """
    Whether a fetch may leave objects out.
    """

    UPLOAD_PACK_OBJECTS_HOOK = "uploadpack.packObjectsHook"
    """
    The program that packs the objects of a fetch.
    """

    USER_EMAIL = "user.email"
    """
    The email address commits are authored with.
    """

    USER_EXPLICIT = "user.useConfigOnly"
    """
    Whether git refuses to guess the author.
    """

    USER_NAME = "user.name"
    """
    The name commits are authored with.
    """


# %% where settings come from


class SharedConfigurationScope(StrEnum):
    """
    The settings every clone on a computer shares, as ``git config --show-scope``
    names them.
    """

    SYSTEM = "system"
    """
    Those of the computer.
    """

    USER = "global"
    """
    Those of the computer's user.
    """


# %% settings kept for each name


class NamedConfigurationKey(StrEnum):
    """
    A key git keeps once for every remote, branch, address or the like.
    """

    ALIAS = "alias.{name}"
    """
    The command an alias stands for.
    """

    BRANCH_MERGED_REFERENCE = "branch.{name}.merge"
    """
    The reference on its remote a branch tracks.
    """

    BRANCH_REMOTE = "branch.{name}.remote"
    """
    The remote a branch tracks.
    """

    CREDENTIAL_HELPER = "credential.{name}.helper"
    """
    The program asked for an address's credentials.
    """

    FILTER_REQUIRED = "filter.{name}.required"
    """
    Whether a failing filter fails the command.
    """

    FILTER_SMUDGE = "filter.{name}.smudge"
    """
    The program a file goes through when checked out.
    """

    LOW_SPEED_LIMIT = "http.{name}.lowSpeedLimit"
    """
    The speed below which a transfer from an address is given up.
    """

    REMOTE_PUSH_URL = "remote.{name}.pushurl"
    """
    Where pushes to a remote go.
    """

    REMOTE_UPLOAD_PACK = "remote.{name}.uploadpack"
    """
    The program that serves fetches on a remote's side.
    """

    REMOTE_URL = "remote.{name}.url"
    """
    Where a remote is.
    """

    REPLACED_ADDRESS = "url.{name}.insteadOf"
    """
    The start of the addresses this address replaces.
    """

    def key(self, *, name: str) -> str:
        """
        :param name: What the setting is for: a remote, a branch or an address.
        :return: The setting's key.
        """
        return self.format(name=name)


# %% settings for one command


class GitCommandSetting(StrEnum):
    """
    The settings :attr:`basstler.git_option.GitOption.CONFIGURATION` puts in
    force for one command, each a ``key=value``.
    """

    NO_HOOKS = f"{GitConfigurationKey.HOOKS_DIRECTORY}=/dev/null"
    """
    Names a hooks directory that holds no hooks, so git runs none.
    """

    ONLY_FILES_THAT_DIFFER = f"{GitConfigurationKey.DIFF_COMPARES_TOUCHED_FILES}=true"
    """
    Leaves a file written anew with the same content out of a diff.
    """

    NO_NEGOTIATION = f"{GitConfigurationKey.FETCH_NEGOTIATION}=noop"
    """
    Fetches what is asked for without comparing which commits both sides have.
    """

    REBASE_MOVES_NO_OTHER_BRANCH = f"{GitConfigurationKey.REBASE_MOVES_BRANCHES}=false"
    """
    Leaves every other branch pointing into the rebased commits where it is; unlike the
    option for it, taken without a word by a git that never moves them.
    """

    UNQUOTED_PATHS = f"{GitConfigurationKey.QUOTED_PATHS}=false"
    """
    Prints paths outside ASCII as they are.
    """
