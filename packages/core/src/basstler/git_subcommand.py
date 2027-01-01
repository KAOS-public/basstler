"""
The subcommands of git, and the actions some of them take.
"""

from __future__ import annotations

from enum import StrEnum

# %% subcommands


class GitSubcommand(StrEnum):
    """
    The git subcommands that work on a repository without talking to a remote.
    """

    ADD = "add"
    """
    Stages files.
    """

    BISECT = "bisect"
    """
    Searches for the commit that introduced a change.
    """

    BRANCH = "branch"
    """
    Lists, creates, moves or deletes branches.
    """

    CAT_FILE = "cat-file"
    """
    Prints or checks objects by their hashes.
    """

    CHECK_IGNORE = "check-ignore"
    """
    Tells which paths git ignores.
    """

    CHECKOUT = "checkout"
    """
    Checks out a branch, a commit or single files.
    """

    COMMIT = "commit"
    """
    Records what is staged as a commit.
    """

    COMMIT_TREE = "commit-tree"
    """
    Creates a commit of a tree without checking it out.
    """

    CONFIGURATION = "config"
    """
    Reads or writes the configuration.
    """

    DIFF = "diff"
    """
    Shows what differs between commits, the index and the working tree.
    """

    DIFF_TREE = "diff-tree"
    """
    Lists the files that differ between two trees.
    """

    FOR_EACH_REFERENCE = "for-each-ref"
    """
    Lists references.
    """

    GREP = "grep"
    """
    Searches the files of a commit for a pattern.
    """

    HASH_OBJECT = "hash-object"
    """
    Computes the hash a file is stored under, and can store it.
    """

    INITIALIZE = "init"
    """
    Creates a repository.
    """

    LIST_FILES = "ls-files"
    """
    Lists the files the index holds.
    """

    LIST_TREE = "ls-tree"
    """
    Lists the files of a commit.
    """

    LOG = "log"
    """
    Lists commits.
    """

    MERGE = "merge"
    """
    Merges another commit into the checked-out one.
    """

    MERGE_BASE = "merge-base"
    """
    Finds the commits two histories share.
    """

    MERGE_TREE = "merge-tree"
    """
    Merges two commits without touching the working tree.
    """

    MOVE = "mv"
    """
    Renames a file and stages it.
    """

    READ_TREE = "read-tree"
    """
    Fills the index with a tree.
    """

    REBASE = "rebase"
    """
    Replays commits onto another one.
    """

    REMOTE = "remote"
    """
    Lists or changes the remotes, by its :class:`RemoteAction`.
    """

    REMOVE = "rm"
    """
    Deletes files and stages their removal.
    """

    RESET = "reset"
    """
    Moves the checked-out branch to another commit.
    """

    REVISION_LIST = "rev-list"
    """
    Lists the hashes of commits.
    """

    REVISION_PARSE = "rev-parse"
    """
    Resolves a revision, or reports where the repository is.
    """

    SHOW = "show"
    """
    Prints an object, such as a file at a commit.
    """

    SHOW_REFERENCE = "show-ref"
    """
    Lists or checks local references.
    """

    STATUS = "status"
    """
    Lists what differs from the checked-out commit.
    """

    SUBTREE = "subtree"
    """
    Works on one directory's history, by its :class:`SubtreeAction`.
    """

    SWITCH = "switch"
    """
    Checks out a branch.
    """

    SYMBOLIC_REFERENCE = "symbolic-ref"
    """
    Reads or sets a reference that names another one.
    """

    TAG = "tag"
    """
    Lists or creates tags.
    """

    UPDATE_INDEX = "update-index"
    """
    Changes single entries of the index.
    """

    UPDATE_REFERENCE = "update-ref"
    """
    Moves, creates or deletes a reference.
    """

    UPLOAD_PACK = "upload-pack"
    """
    Serves a fetch, started on the remote's side.
    """

    VARIABLE = "var"
    """
    Prints one of git's :class:`GitLogicalVariable`.
    """

    WORKTREE = "worktree"
    """
    Lists or changes the worktrees, by its :class:`WorktreeAction`.
    """

    WRITE_TREE = "write-tree"
    """
    Records the index as a tree.
    """


class RemoteSubcommand(StrEnum):
    """
    The git subcommands that talk to a remote, whose failure may be the remote's.
    """

    CLONE = "clone"
    """
    Creates a repository from a remote one.
    """

    FETCH = "fetch"
    """
    Updates references from a remote.
    """

    LIST_REMOTE = "ls-remote"
    """
    Lists the references a remote has.
    """

    PUSH = "push"
    """
    Publishes references to a remote.
    """


# %% the actions of a subcommand


class BisectAction(StrEnum):
    """
    What ``git bisect`` does.
    """

    START = "start"
    """
    Begins a search.
    """


class RemoteAction(StrEnum):
    """
    What ``git remote`` does to a remote.
    """

    ADD = "add"
    """
    Adds a remote.
    """

    GET_URL = "get-url"
    """
    Prints a remote's fetch URL.
    """

    REMOVE = "remove"
    """
    Removes a remote and its tracking references.
    """

    RENAME = "rename"
    """
    Renames a remote and its tracking references.
    """

    SET_BRANCHES = "set-branches"
    """
    Sets which branches a remote's fetches bring.
    """

    SET_URL = "set-url"
    """
    Changes a remote's URL.
    """


class SubtreeAction(StrEnum):
    """
    What ``git subtree`` does.
    """

    SPLIT = "split"
    """
    Extracts the directory's history as commits of its own.
    """


class WorktreeAction(StrEnum):
    """
    What ``git worktree`` does to a worktree.
    """

    ADD = "add"
    """
    Adds a worktree.
    """

    LIST = "list"
    """
    Lists every worktree.
    """

    LOCK = "lock"
    """
    Keeps a worktree from being pruned.
    """

    REMOVE = "remove"
    """
    Removes a worktree.
    """


# %% what git computes


class GitLogicalVariable(StrEnum):
    """
    The values :attr:`GitSubcommand.VARIABLE` prints.
    """

    AUTHOR_IDENTITY = "GIT_AUTHOR_IDENT"
    """
    Who a commit made now would be authored by, and when.
    """

    COMMITTER_IDENTITY = "GIT_COMMITTER_IDENT"
    """
    Who would commit it, and when.
    """
