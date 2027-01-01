"""
The options of git's commands.
"""

from __future__ import annotations

from enum import StrEnum

# %% the options


class GitOption(StrEnum):
    """
    An option of a git command, as git spells it.

    An option that takes a value in the same argument holds it after ``=``.
    """

    END_OF_OPTIONS = "--"
    """
    Ends the options, so every argument after it is a path.
    """

    ABBREVIATED_REFERENCE = "--abbrev-ref"
    """
    Prints a reference by its shortest unambiguous name.
    """

    ABORT = "--abort"
    """
    Stops the operation under way and restores the state before it.
    """

    ADD_TO_INDEX = "--add"
    """
    Adds a path the index does not hold yet.
    """

    ALL_CHANGES = "--all"
    """
    Stages every change in the working tree, deletions included.
    """

    ALLOW_EMPTY = "--allow-empty"
    """
    Records a commit that changes no file.
    """

    ATOMIC = "--atomic"
    """
    Updates every reference of the push, or none of them.
    """

    BLOB = "--blob"
    """
    Reads the configuration from the file object named.
    """

    CACHE_INFO = "--cacheinfo"
    """
    Sets an index entry from a mode, an object and a path.
    """

    COMMIT_TIME_AND_REFERENCE_FORMAT = "--format=%(committerdate:unix) %(refname)"
    """
    Prints each reference's commit time, in Unix seconds, and its full name.
    """

    COMMITTER_DATE_FORMAT = "--format=%cI"
    """
    Prints each commit's committer date in strict ISO 8601.
    """

    COMMON_GIT_DIRECTORY = "--git-common-dir"
    """
    Prints the directory every worktree of the repository shares.
    """

    RECURSIVE_STRATEGY = "--strategy=recursive"
    """
    Merges by the content of both sides, in the one way every git has a name for.
    """

    CONFIGURATION = "-c"
    """
    Sets the next argument's ``key=value`` for this one command; goes before the
    subcommand.
    """

    CONTAINS = "--contains"
    """
    Lists only the tags whose history holds the named commit.
    """

    COUNT = "--count"
    """
    Prints how many commits there are instead of listing them.
    """

    DELETE = "--delete"
    """
    Deletes the remote references named.
    """

    DELETE_REFERENCE = "-d"
    """
    Deletes the named reference.
    """

    DESTINATION_PREFIX = "--dst-prefix"
    """
    Puts its value before every path a diff names on the new side.
    """

    DETACH = "--detach"
    """
    Checks out a commit without a branch.
    """

    DROP_EMPTY_COMMITS = "--empty=drop"
    """
    Drops a commit a rebase leaves without changes.
    """

    EMPTY_INDEX = "--empty"
    """
    Empties the index instead of reading a tree into it.
    """

    EXIT_CODE = "--exit-code"
    """
    Exits with status 2 when no reference matches.
    """

    EXTENDED_REGULAR_EXPRESSION = "--extended-regexp"
    """
    Reads the pattern as a POSIX extended regular expression.
    """

    FAST_FORWARD = "--ff"
    """
    Merges by fast-forward where that is possible and with a merge commit elsewhere,
    whatever the configuration says about either.
    """

    FAST_FORWARD_ONLY = "--ff-only"
    """
    Refuses a merge that is not a fast-forward.
    """

    FIND_RENAMES = "--find-renames"
    """
    Pairs a deleted and an added file as one renamed file.
    """

    FILE = "--file"
    """
    Reads the configuration from the file named, not from the clone's own.
    """

    NO_RENAMES = "--no-renames"
    """
    Lists a renamed file as one deleted and one added.
    """

    FILE_NAMES_ONLY = "--files-with-matches"
    """
    Lists the files holding a match, not the matching lines.
    """

    INCLUDE_UNTRACKED = "--untracked"
    """
    Searches the files that are neither added nor ignored as well.
    """

    FIXED_TEXT = "--fixed-strings"
    """
    Reads each pattern as the text itself, not as a regular expression.
    """

    EVERY_PATTERN_IN_FILE = "--all-match"
    """
    Takes only the files that hold a match of every pattern.
    """

    FAIL_IF_UNTRACKED = "--error-unmatch"
    """
    Fails if the index holds no file at one of the paths.
    """

    FIRST_PARENT = "--first-parent"
    """
    Follows only the first parent of each merge.
    """

    FIXED_STRINGS = "--fixed-strings"
    """
    Matches the pattern as text, not as a regular expression.
    """

    FORK_POINT = "--fork-point"
    """
    Finds the commit something was started from among those a reference has been at.
    """

    FORCE = "--force"
    """
    Overrides the safety check the command makes by default.
    """

    FORCE_REMOVE = "--force-remove"
    """
    Removes the path from the index even when the working tree still holds it.
    """

    FORCE_WITH_LEASE = "--force-with-lease"
    """
    Overwrites a remote reference only while it is where this checkout last saw it.
    """

    FORMAT = "--format"
    """
    Prints each entry in the format given as its value.
    """

    FULL_REFERENCE_NAME = "--symbolic-full-name"
    """
    Prints a reference's full name instead of its object.
    """

    FULL_TREE = "--full-tree"
    """
    Lists a commit from its root, wherever git runs.
    """

    GET = "--get"
    """
    Prints the value of the configuration key named.
    """

    GIT_DIRECTORY = "--git-dir"
    """
    Prints the repository's git directory.
    """

    HEADS = "--heads"
    """
    Lists only branches.
    """

    IS_ANCESTOR = "--is-ancestor"
    """
    Answers in the exit status whether the first commit is contained in the second.
    """

    LATEST_COMMIT_ONLY = "--depth=1"
    """
    Fetches only the latest commit of each reference, without its history.
    """

    LIST = "--list"
    """
    Lists the tags, or the settings, instead of changing one.
    """

    LITERAL_PATHS = "--literal-pathspecs"
    """
    Takes every path as written, not as a pattern; given before the subcommand.
    """

    MERGED = "--merged"
    """
    Lists only what the named commit's history holds.
    """

    MESSAGE = "-m"
    """
    Gives the commit message as the next argument.
    """

    NAME_ONLY = "--name-only"
    """
    Lists only paths, without their modes, objects or stages.
    """

    NO_IGNORED_SUBMODULES = "--ignore-submodules=none"
    """
    Compares every submodule, whatever the settings and ``.gitmodules`` say to ignore.
    """

    NAME_STATUS = "--name-status"
    """
    Lists each changed path with the letter of its kind of change.
    """

    NEW_BRANCH = "-b"
    """
    Creates the branch named next and checks it out.
    """

    NO_COLOR = "--no-color"
    """
    Leaves colour codes out of the output.
    """

    NO_COMMIT = "--no-commit"
    """
    Merges without recording the merge.
    """

    NO_COLUMNS = "--no-column"
    """
    Lists one name per line.
    """

    NO_CONTEXT = "--unified=0"
    """
    Shows each hunk without any unchanged line around it.
    """

    NO_JOINED_HUNKS = "--inter-hunk-context=0"
    """
    Shows no lines between two hunks to join them.
    """

    NO_EDIT = "--no-edit"
    """
    Takes the generated commit message without opening an editor.
    """

    NO_FAST_FORWARD = "--no-ff"
    """
    Merges even where moving to the merged commit would do.
    """

    NO_EXTERNAL_DIFF = "--no-ext-diff"
    """
    Ignores any external diff program the configuration names.
    """

    NO_LOG = "--no-log"
    """
    Leaves the subjects of the commits merged out of the merge commit's message.
    """

    NO_MERGES = "--no-merges"
    """
    Leaves merge commits out.
    """

    NO_MESSAGES = "--no-messages"
    """
    Leaves the merge's informational messages out of the output.
    """

    NO_PEELED_TAGS = "--refs"
    """
    Leaves out peeled tags and pseudo-references.
    """

    NO_SHOW_SIGNATURE = "--no-show-signature"
    """
    Leaves out what checking a commit's signature said, whatever the configuration says
    about showing it.
    """

    NO_SUBMODULES = "--recurse-submodules=no"
    """
    Leaves submodules unfetched.
    """

    NO_TEXT_CONVERSION = "--no-textconv"
    """
    Shows a file as it is, not the text a person has git show for it.
    """

    NO_TAGS = "--no-tags"
    """
    Fetches no tags beside the references named.
    """

    RECEIVE_PACK_REFUSING_A_CHECKED_OUT_BRANCH = (
        "--receive-pack=git -c receive.denyCurrentBranch=refuse receive-pack"
    )
    """
    Refuses a push within the clone to a branch a worktree has checked out, whatever the
    configuration says about moving it.
    """

    NO_VERIFY = "--no-verify"
    """
    Runs no hook that could refuse the push.
    """

    NO_WRITE_FETCH_HEAD = "--no-write-fetch-head"
    """
    Leaves ``FETCH_HEAD`` to whoever else fetches.
    """

    NUL_AFTER_FILE_NAME = "--null"
    """
    Ends each file name in the output with a NUL byte instead of a colon.
    """

    NUL_TERMINATED = "-z"
    """
    Ends each path with :attr:`basstler.git.commands.GitOutputMarker.PATH_TERMINATOR`
    instead of quoting it.
    """

    NUMSTAT = "--numstat"
    """
    Lists each changed file with the lines it adds and removes.
    """

    OBJECT_NAME_FORMAT = "--format=%(objectname)"
    """
    Prints each entry's object hash and nothing else.
    """

    ONE_COMMIT = "--max-count=1"
    """
    Lists at most one commit.
    """

    ONTO = "--onto"
    """
    Replays the commits onto the commit named next.
    """

    ONLY_MATCHING = "--only-matching"
    """
    Prints only the matched part of each matching line.
    """

    PARENT = "-p"
    """
    Names the next argument as a parent of the commit.
    """

    PARENTS = "--parents"
    """
    Prints each commit's parents after it.
    """

    NO_FILE_NAMES = "-h"
    """
    Prints each match without the file it is in.
    """

    PATTERN_FILE = "-f"
    """
    The file holding the patterns to search for, one a line.
    """

    STANDARD_INPUT = "-"
    """
    Stands for the command's stdin where a file is named.
    """

    PATTERN = "-e"
    """
    Takes the next argument as the pattern, even when it starts with ``-``.
    """

    OBJECT_EXISTS = "-e"
    """
    Answers in the exit status only whether the object exists; ``cat-file`` spells it as
    :attr:`PATTERN` does.
    """

    POINTS_AT = "--points-at"
    """
    Lists only the references at the commit given as its value.
    """

    NO_AUTOSTASH = "--no-autostash"
    """
    Refuses a merge or rebase uncommitted changes are in the way of, whatever the
    configuration says about stashing them.
    """

    NO_OVERWRITE_IGNORED = "--no-overwrite-ignore"
    """
    Refuses a merge or checkout that would write over a file git ignores.
    """

    NO_TRACK = "--no-track"
    """
    Leaves the upstream configured for a branch as it is, whatever the configuration
    says about setting one.
    """

    MOVE_AND_CHECK_OUT = "-B"
    """
    Checks out the branch given as its value at another commit, moving it there only
    when the files can follow.
    """

    PORCELAIN = "--porcelain"
    """
    Prints the status or the worktrees in the stable format meant for scripts.
    """

    PREFIX = "--prefix"
    """
    Names, as its value, the directory a subtree command works on.
    """

    PRUNE = "--prune"
    """
    Deletes the tracking references whose remote reference is gone.
    """

    QUIET = "--quiet"
    """
    Prints nothing but errors; for a diff, answers only in the exit status.
    """

    RECURSIVE = "-r"
    """
    Lists the files of every subdirectory too.
    """

    REFERENCE_NAME_FORMAT = "--format=%(refname)"
    """
    Prints each reference's full name and nothing else.
    """

    RELATIVE = "--relative"
    """
    Shows paths relative to the current directory, leaving out those outside it.
    """

    RENAMES_ONLY = "--diff-filter=R"
    """
    Lists only renamed files.
    """

    REVERSE = "--reverse"
    """
    Lists the oldest commit first.
    """

    SET_UPSTREAM = "-u"
    """
    Makes the pushed branch track the remote branch.
    """

    SHOW_CURRENT = "--show-current"
    """
    Prints the checked-out branch's name.
    """

    SOURCE_PREFIX = "--src-prefix"
    """
    Puts its value before every path a diff names on the old side.
    """

    STAGED = "--cached"
    """
    Compares the index instead of the working tree.
    """

    EVERY_BEST_COMMON_COMMIT = "--all"
    """
    Lists every best common ancestor instead of one of them.
    """

    WITHOUT_PARENTS_ONLY = "--max-parents=0"
    """
    Lists only commits whose parents the clone does not know, as where a shallow clone's
    history is cut off.
    """

    SHOW_TOP_LEVEL = "--show-toplevel"
    """
    Prints the root of the working tree.
    """

    SUBJECT_FORMAT = "--format=%s"
    """
    Prints each commit's subject line and nothing else.
    """

    SYMBOLIC_REFERENCES = "--symref"
    """
    Also shows the reference each symbolic reference points to.
    """

    TAGS = "--tags"
    """
    Lists only tags.
    """

    TOP_LEVEL = "--show-toplevel"
    """
    Prints the root directory of the worktree the command runs in.
    """

    TRACKED_FILES_ONLY = "--untracked-files=no"
    """
    Leaves untracked files out of the status.
    """

    UNMERGED_ONLY = "--diff-filter=U"
    """
    Lists only the files a merge left unmerged.
    """

    VERIFY = "--verify"
    """
    Fails unless the name resolves to exactly one object.
    """

    WHOLE_HISTORY = "--depth=2147483647"
    """
    Fetches every commit a shallow clone lacks; git reads this depth as unlimited and,
    unlike ``--unshallow``, takes it in a complete clone too.
    """

    WHOLE_WORDS = "--word-regexp"
    """
    Matches the pattern only as a whole word.
    """

    WITHOUT_FILE_CONTENTS = "--filter=blob:none"
    """
    Fetches commits and trees, leaving file contents to be fetched when read.
    """

    WRITE_OBJECT = "-w"
    """
    Writes the object into the repository instead of only hashing it.
    """

    WRITE_TREE = "--write-tree"
    """
    Writes the merged tree, prints its object hash and reports conflicts in the exit
    status.
    """

    ABSOLUTE_GIT_DIRECTORY = "--absolute-git-dir"
    """
    Prints the absolute path of the git directory.
    """

    ABSOLUTE_PATHS = "--path-format=absolute"
    """
    Prints every path the later options ask for as an absolute one.
    """

    ALLOW_UNRELATED_HISTORIES = "--allow-unrelated-histories"
    """
    Merges a commit that shares no history with the checked-out one.
    """

    AMEND = "--amend"
    """
    Replaces the checked-out commit instead of adding one.
    """

    ANNOTATE = "--annotate"
    """
    Records the tag as an object with a message of its own.
    """

    APPLY_AS_PATCHES = "--apply"
    """
    Replays the commits of a rebase as patches.
    """

    BARE = "--bare"
    """
    Creates the repository without a working tree.
    """

    BATCH = "--batch"
    """
    Prints each object named on stdin with its header.
    """

    BRANCH = "--branch"
    """
    Checks out the named branch once the repository is cloned.
    """

    CREATE = "--create"
    """
    Creates the branch before checking it out.
    """

    DIRECTORY = "-C"
    """
    Runs git in the directory given next; goes before the subcommand.
    """

    EVERY_REMOTE_BRANCH = "--no-single-branch"
    """
    Fetches every branch of the remote, whatever the depth.
    """

    EXECUTE = "--exec"
    """
    Runs the command given next after every replayed commit.
    """

    FORCE_CREATE = "-C"
    """
    Creates the branch, or moves the one of that name, before checking it out.
    """

    FORCE_DELETE = "-D"
    """
    Deletes a branch even when its commits are merged nowhere.
    """

    GET_FOR_ADDRESS = "--get-urlmatch"
    """
    Prints the setting that applies to the address given.
    """

    GET_MATCHING = "--get-regexp"
    """
    Prints every setting whose key matches the pattern.
    """

    GIT_PATH = "--git-path"
    """
    Prints where a file of the git directory is.
    """

    HARD = "--hard"
    """
    Resets the index and the working tree too.
    """

    IGNORE_OTHER_WORKTREES = "--ignore-other-worktrees"
    """
    Checks out a branch another worktree has checked out.
    """

    IGNORE_UNMATCHED = "--ignore-unmatch"
    """
    Succeeds when no file matches.
    """

    INITIAL_BRANCH = "--initial-branch"
    """
    Names the first branch of the created repository.
    """

    IS_SHALLOW_REPOSITORY = "--is-shallow-repository"
    """
    Prints whether the history was cut off by a fetch.
    """

    LOCAL = "--local"
    """
    Uses only the configuration of the repository itself.
    """

    MAKE_EXECUTABLE = "--chmod=+x"
    """
    Records the file as one that can be run.
    """

    MERGE_COMMITS_ONLY = "--merges"
    """
    Leaves out every commit with fewer than two parents.
    """

    MOVE = "--move"
    """
    Renames a branch.
    """

    MOVE_BRANCHES = "--update-refs"
    """
    Moves the other branches pointing into the rebased commits too.
    """

    ORPHAN = "--orphan"
    """
    Checks out a new branch without any history.
    """

    READ_STANDARD_INPUT = "--stdin"
    """
    Reads what to work on from stdin.
    """

    REFRESH = "--refresh"
    """
    Compares the index with the working tree anew.
    """

    REPLAY_AS_MERGES = "--merge"
    """
    Replays the commits of a rebase by merging.
    """

    SHORT = "--short"
    """
    Prints one short line for each file.
    """

    SHOW_SCOPE = "--show-scope"
    """
    Prints before each configuration value which settings it comes from, and a tab.
    """

    SHOW_STAGED = "--stage"
    """
    Prints each file's mode and hash in the index.
    """

    STAGE_TRACKED_CHANGES = "--all"
    """
    Stages the changes of every tracked file before committing.
    """

    STRATEGY_OPTION = "--strategy-option"
    """
    Passes an option to the merge strategy.
    """

    TRACK = "--track"
    """
    Sets the new branch up to track the one it starts from.
    """

    TRACKED_BRANCH = "--set-upstream-to"
    """
    Sets the branch the checked-out one tracks.
    """

    UNSET = "--unset"
    """
    Removes the setting.
    """

    UNSHALLOW = "--unshallow"
    """
    Fetches the history an earlier fetch left out.
    """

    USAGE = "-h"
    """
    Prints what the subcommand takes.
    """

    def join_value(self, *, value: str) -> str:
        """
        :param value: The option's value.
        :return: The option and its value as one argument.
        """
        return f"{self}={value}"
