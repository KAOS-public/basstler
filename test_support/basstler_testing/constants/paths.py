"""
Paths more than one suite reads: the repository, the dataset, skills and notes.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

from basstler.locations import PackageLocation, PathEnumeration, ProjectLocation


class RepositoryLocation(PathEnumeration):
    """
    This repository's own parts the suites read: the plugin the hooks and skills ship
    in, and the workflows.

    Found from the package's source tree rather than through
    :class:`basstler.locations.PluginLocation`, so a plugin root set in the environment
    running the suite cannot point the tests at another copy.
    """

    ROOT = PackageLocation.SOURCE_TREE.value
    """
    The repository root.
    """

    SCRIPTS = ROOT / "scripts"
    """
    The development scripts, such as the docstring formatter the pre-commit hook runs.
    """

    MARKETPLACE = ROOT / ".claude-plugin" / "marketplace.json"
    """
    The marketplace that lists the plugin and says where it is served from.
    """

    PLUGIN = ROOT / "plugin"
    """
    The Claude Code plugin: its manifest, hooks and skills.
    """

    PLUGIN_MANIFEST = PLUGIN / ".claude-plugin" / "plugin.json"
    """
    The plugin's manifest, the one place the release's version is written.
    """

    HOOKS = PLUGIN / "hooks"
    """
    The shell entry points under test.
    """

    REVIEW_TRIAGE_SCRIPT = ROOT / "scripts" / "review-triage.sh"
    """
    The script that triages a repository's pull requests without a checkout of basstler.
    """

    WORKFLOWS = ROOT / ".github" / "workflows"
    """
    The repository's Actions workflows.
    """

    RELEASE_WORKFLOW = WORKFLOWS / "release.yml"
    """
    The workflow that tags a merge commit as a release.
    """

    PUBLISH_WORKFLOW = WORKFLOWS / "publish.yml"
    """
    The workflow that publishes a release's distributions to PyPI.
    """

    TESTS_WORKFLOW = WORKFLOWS / "tests.yml"
    """
    The workflow that lints and tests every pull request and every push to main.
    """

    LINUX_TESTS_WORKFLOW = WORKFLOWS / "linux-tests.yml"
    """
    The reusable workflow that runs every suite on one Python, split into shards.
    """

    PLAN_SITE_BUILD_WORKFLOW = WORKFLOWS / "plan-site-build.yml"
    """
    The reusable workflow that builds the plan site and deploys a changed one.
    """

    WINDOWS_SETUP_WORKFLOW = WORKFLOWS / "windows-setup.yml"
    """
    The workflow that runs the personal-notes setup on Windows for a pull request
    changing what the setup runs.
    """

    WINDOWS_TESTS_WORKFLOW = WORKFLOWS / "windows-tests.yml"
    """
    The workflow that runs the suite on Windows, all of it for every push to main.
    """

    WINDOWS_PULL_REQUEST_TESTS_WORKFLOW = WORKFLOWS / "windows-pull-request-tests.yml"
    """
    The workflow that runs on Windows the tests a pull request's changes can affect.
    """

    MAIN_FAILURE_WORKFLOW = WORKFLOWS / "main-failure.yml"
    """
    The workflow that records each run of the tests on main in its failure issue.
    """

    RELEASE_LABEL_WORKFLOW = WORKFLOWS / "release-label.yml"
    """
    The workflow that compares a pull request's release label with its description.
    """

    SUITE_READS_WORKFLOW = WORKFLOWS / "suite-reads.yml"
    """
    The workflow that records what each suite reads, on every push to main.
    """


class DatasetLocation(PathEnumeration):
    """
    This suite's own test data, next to the tests that read it.
    """

    DIRECTORY = Path(__file__).parents[1] / "dataset"
    """
    The dataset directory itself.
    """

    NOTES_CITING_RETIRED_NAMES = (
        DIRECTORY / "document-references" / "notes-citing-retired-names.md"
    )
    """
    Personal notes written against an older release: moved modules, a source file
    that moved with one, a retired skill and a module that never existed.
    """

    NOTES_CITING_SHIPPED_NAMES = (
        DIRECTORY / "document-references" / "notes-citing-shipped-names.md"
    )
    """
    Personal notes citing only what this release ships, beside names that merely look
    like the package's: a branch, a file under the git directory, another skill.
    """

    WORKFLOW_NAMING_THE_REPOSITORY = (
        DIRECTORY / "package-contract" / "names-the-repository.yml"
    )
    """
    A workflow that names this repository and the package but runs none of its modules.
    """

    WORKFLOW_RUNNING_THE_PACKAGE = (
        DIRECTORY / "package-contract" / "runs-the-package.yml"
    )
    """
    A workflow that runs the package's own entry point.
    """

    NON_ASCII_TEXT = DIRECTORY / "git-commands" / "non-ascii-text.txt"
    """
    Text whose UTF-8 encoding the Windows locale encoding cannot decode.
    """

    REPOSITORIES_WITH_PLANS_FIRST_PAGE = (
        DIRECTORY / "local-site" / "repositories-first-page.json"
    )
    """
    GitHub's first page of the viewer's repositories: one with plans, one without.
    """

    REPOSITORIES_WITH_PLANS_LAST_PAGE = (
        DIRECTORY / "local-site" / "repositories-last-page.json"
    )
    """
    GitHub's last page of the viewer's repositories: one with plans.
    """

    VIEWER_ORGANIZATIONS = DIRECTORY / "local-site" / "viewer-organizations.json"
    """
    GitHub's one page of the organizations the viewer is a member of.
    """

    ORGANIZATION_REPOSITORIES = (
        DIRECTORY / "local-site" / "organization-repositories.json"
    )
    """
    GitHub's one page of an organization's repositories: one with plans, one without.
    """

    ORGANIZATION_REFUSED = DIRECTORY / "local-site" / "organization-refused.json"
    """
    GitHub's answer listing an organization that restricts the viewer's credential.
    """

    SCHEDULED_TASK_RUNNING = DIRECTORY / "local-site" / "scheduled-task-running.csv"
    """
    The Task Scheduler's answer to a query of every property of a task that runs now.
    """

    SCHEDULED_TASK_READY = DIRECTORY / "local-site" / "scheduled-task-ready.csv"
    """
    The Task Scheduler's answer to a query of every property of a task whose last run
    ended.
    """

    CONSOLE_PROGRAM_EXITING = DIRECTORY / "local-site" / "console_program_exiting.py"
    """
    A console program writing to both its standard streams, then exiting with the code
    its first argument names.
    """

    CONSOLE_PROGRAM_STOPPED = DIRECTORY / "local-site" / "console_program_stopped.py"
    """
    A console program exiting as one its console stopped on as many runs as its second
    argument names, then succeeding, recording each run in the directory its first names.
    """

    BOOTSTRAP_PLAN = DIRECTORY / "bootstrap-plan.yaml"
    """
    The item-bootstrap fixture plan: two items, a folded note, blank lines between
    items.
    """

    FLUSH_SEQUENCES_PLAN = DIRECTORY / "flush-sequences-plan.yaml"
    """
    :attr:`BOOTSTRAP_PLAN` with every sequence written flush with its key instead of
    indented under it.
    """

    SHARED_IDENTIFIER_PLAN = DIRECTORY / "shared-identifier-plan.yaml"
    """
    A plan whose only wave, track and item all carry the id ``experiment``.
    """

    BOOTSTRAP_ROADMAP = DIRECTORY / "bootstrap-roadmap.md"
    """
    The item-bootstrap fixture plan's roadmap.
    """

    MERGE_NEW_ITEM = DIRECTORY / "merge-new-item.yaml"
    """
    One item block, indented like :attr:`BOOTSTRAP_PLAN`'s items, that one writer adds.
    """

    ROADMAP_WITH_SESSION_RULE = DIRECTORY / "bootstrap-roadmap-session-rule.md"
    """
    :attr:`BOOTSTRAP_ROADMAP` with a rule the saving session added.
    """

    ROADMAP_WITH_CONCURRENT_RULE = DIRECTORY / "bootstrap-roadmap-concurrent-rule.md"
    """
    :attr:`BOOTSTRAP_ROADMAP` with a different rule another writer added meanwhile.
    """

    CONCURRENT_WRITER_HOOK = DIRECTORY / "concurrent-writer-pre-push.sh"
    """
    A pre-push hook that pushes another writer's commit to the notes branch ahead of
    the push it runs for.
    """

    SECOND_SAVE_HOOK = DIRECTORY / "second-save-pre-push.sh"
    """
    A pre-push hook that runs the saving script again while the first save pushes, as
    another session of the same clone does.
    """

    SCRIPT_RUNNING_HOOK = DIRECTORY / "script-running-hook.sh"
    """
    A git hook that runs the script a test names.
    """

    ENVIRONMENT_RECORDING_HOOK = DIRECTORY / "environment-recording-hook.sh"
    """
    A git hook that records the variables git starts it with.
    """

    NOTE_SAVING_SCRIPT = DIRECTORY / "save_a_note.py"
    """
    A script that saves a file to the notes branch as the package's commands do.
    """

    MEANWHILE_HOOK = DIRECTORY / "meanwhile-hook.sh"
    """
    A hook that runs a git command in another worktree while git works in this one, as
    somebody working there does.
    """

    RECORDING_PYTHON = DIRECTORY / "recording-python.sh"
    """
    A stand-in for ``python`` that records its arguments, one per line; the names it
    writes to and ends with are filled in by the test.
    """

    REJECTING_PRE_COMMIT_HOOK = DIRECTORY / "rejecting-pre-commit.sh"
    """
    A pre-commit hook that rejects every commit, as a project's checks do on a branch
    that does not carry their configuration.
    """

    RECORDING_GH = DIRECTORY / "recording-gh.sh"
    """
    A ``gh`` that records each call's arguments, ``GH_TOKEN`` and standard input, and
    fails a workflow run when ``GH_WORKFLOW_RUN_STATUS`` is non-zero.
    """

    PROTECTED_MAIN_HOOK = DIRECTORY / "refuse-main-pre-receive.sh"
    """
    A pre-receive hook that refuses every push updating ``main``, as a protected default
    branch does.
    """

    MESSAGE_REFUSING_HOOK = DIRECTORY / "refuse-with-message-pre-receive.sh"
    """
    A pre-receive hook that refuses every push with the message its repository's git
    config names.
    """

    PASSING_REFUSAL_HOOK = DIRECTORY / "refuse-first-pushes-pre-receive.sh"
    """
    A pre-receive hook that refuses as many pushes as its repository's git config
    names, and lets the next through.
    """

    WORKFLOW_SCOPE_REFUSING_HOOK = DIRECTORY / "refuse-workflow-scope-pre-receive.sh"
    """
    A pre-receive hook that refuses every push as GitHub refuses a token without the
    ``workflow`` scope.
    """

    PUSH_REFUSED_WITHOUT_CREDENTIAL = DIRECTORY / "push-refusals" / "no-credential.txt"
    """
    What git prints when it has no credential to push to GitHub over HTTPS.
    """

    PUSH_DECLINED = DIRECTORY / "push-refusals" / "declined.txt"
    """
    What git prints when a push is declined for a reason it does not name.
    """

    PULL_REQUEST_DATA_KEYED_BY_NUMBER = DIRECTORY / "pr-data-keyed-by-number.json"
    """
    A ``pr_data.json`` missing its repository level: one pull request keyed by its
    number alone.
    """

    PLAN_SITE_RUNS_SUCCEEDED = DIRECTORY / "plan-site-runs-succeeded.json"
    """
    A site repository's run listing whose latest plan-site run succeeded.
    """

    WRITE_ACCESS_REFUSING_HOOK = DIRECTORY / "refuse-write-access-pre-receive.sh"
    """
    A pre-receive hook refusing every push as GitHub refuses someone who may only read.
    """

    PUSH_REFUSED_WITHOUT_WRITE_ACCESS_OVER_SSH = (
        DIRECTORY / "push-refusals" / "no-write-access-over-ssh.txt"
    )
    """
    What git prints when GitHub refuses a reader's push over SSH.
    """

    PLAN_SITE_DAILY_RUN_FAILED = DIRECTORY / "plan-site-daily-run-failed.json"
    """
    A site repository's listing of the latest run its daily workflow's schedule started,
    which failed.
    """

    PLAN_SITE_DAILY_RUNS = DIRECTORY / "plan-site-daily-runs.json"
    """
    A site repository's listing of the latest run its daily workflow's schedule started.
    """

    NOTES_HEAD_DISPATCHED = DIRECTORY / "notes-head-dispatched.json"
    """
    A notes branch's latest commit, made when its latest dispatch run started.
    """

    NOTES_HEAD_NOT_DISPATCHED = DIRECTORY / "notes-head-not-dispatched.json"
    """
    A notes branch's latest commit, made days after its latest dispatch run.
    """

    PLAN_SITE_RUNS_FAILED = DIRECTORY / "plan-site-runs-failed.json"
    """
    A site repository's run listing whose latest plan-site run failed after a success.
    """

    PLAN_SITE_DISPATCH_RUNS_SUCCEEDED = (
        DIRECTORY / "plan-site-dispatch-runs-succeeded.json"
    )
    """
    A notes repository's run listing whose latest dispatch run succeeded.
    """

    PLAN_SITE_DISPATCH_RUNS_FAILED = DIRECTORY / "plan-site-dispatch-runs-failed.json"
    """
    A notes repository's run listing whose latest dispatch run failed after an earlier
    one succeeded.
    """

    PLAN_SITE_DISPATCH_RUNS_NEVER_SUCCEEDED = (
        DIRECTORY / "plan-site-dispatch-runs-never-succeeded.json"
    )
    """
    A notes repository's run listing in which no dispatch run succeeded.
    """

    PLAN_SITE_DISPATCH_RUNS_REPLACED = (
        DIRECTORY / "plan-site-dispatch-runs-replaced.json"
    )
    """
    A notes repository's run listing whose latest dispatch run is queued, after one a
    later push cancelled and an earlier one that succeeded.
    """

    PLAN_SITE_DISPATCH_RUNS_FIRST_RUNNING = (
        DIRECTORY / "plan-site-dispatch-runs-first-running.json"
    )
    """
    A notes repository's run listing whose only dispatch run is still running.
    """

    PLAN_SITE_DISPATCH_RUNS_RETRIED = DIRECTORY / "plan-site-dispatch-runs-retried.json"
    """
    A notes repository's run listing whose latest dispatch run is queued, after a failed
    one and an earlier one that succeeded.
    """

    PLAN_SITE_DISPATCH_RUNS_WAITING = DIRECTORY / "plan-site-dispatch-runs-waiting.json"
    """
    A notes repository's run listing whose latest dispatch run is queued, after one that
    succeeded.
    """

    PLAN_SITE_RUNS_WAITING = DIRECTORY / "plan-site-runs-waiting.json"
    """
    A site repository's run listing whose latest plan-site run is running, after one
    that succeeded.
    """

    PLAN_SITE_TOKEN_STORED_BEFORE_FAILURE = (
        DIRECTORY / "plan-site-token-stored-before-failure.json"
    )
    """
    A notes repository's token secret, set before its recorded failed dispatch run.
    """

    PLAN_SITE_TOKEN_STORED_AFTER_FAILURE = (
        DIRECTORY / "plan-site-token-stored-after-failure.json"
    )
    """
    A notes repository's token secret, set after its recorded failed dispatch run.
    """

    PLAN_SITE_READ_TOKEN_STORED = DIRECTORY / "plan-site-read-token-stored.json"
    """
    A site repository's notes token secret, as stored.
    """

    WORKFLOW_RUNS_NONE = DIRECTORY / "workflow-runs-none.json"
    """
    A run listing with no runs at all.
    """

    REPOSITORY_FORK = DIRECTORY / "repository-fork.json"
    """
    A repository's REST response for a fork.
    """

    DAY_LIST_VERSION_1 = DIRECTORY / "day-list" / "version-1.json"
    """
    A made-up day as the first release writing it as JSON wrote it, every field filled.
    Never edit what it holds; a field added later may be added to it.
    """

    REPOSITORY_NOT_FORK = DIRECTORY / "repository-not-fork.json"
    """
    A repository's REST response for a public repository that is not a fork.
    """

    SESSION_PROXY_REFUSAL = DIRECTORY / "session-proxy-refusal.json"
    """
    What a Claude Code cloud session's proxy answers, in GitHub's place, for a
    repository not attached to the session.
    """

    REPOSITORY_PRIVATE = DIRECTORY / "repository-private.json"
    """
    A repository's REST response for a private repository that is not a fork.
    """

    REPOSITORY_TRUNK_DEFAULT_BRANCH = DIRECTORY / "repository-trunk-default-branch.json"
    """
    A repository's REST response for one whose default branch is not ``main``.
    """

    TRANSCRIPT_REVIEW_RUN = DIRECTORY / "session-transcript" / "review-run.jsonl"
    """
    A session transcript, as Claude Code writes it, that pushed its work and ran
    ``/code-review medium --fix 143``.
    """

    TRANSCRIPT_REVIEW_NOT_RUN = (
        DIRECTORY / "session-transcript" / "review-not-run.jsonl"
    )
    """
    A session transcript that pushed its work and ran other skills, a review of another
    pull request among them, but not the review of pull request 143.
    """

    MAIN_FAILURE_OPEN_ISSUE = DIRECTORY / "main-failure" / "open-issue.json"
    """
    The open issue reporting main's failing tests, as the issues API lists it.
    """

    MAIN_FAILURE_OPENED_ISSUE = DIRECTORY / "main-failure" / "opened-issue.json"
    """
    The issue reporting main's failing tests, as GitHub answers its opening.
    """

    PLAN_TRACKING_OPENED_ISSUE = DIRECTORY / "plan-tracking" / "opened-issue.json"
    """
    A plan's tracking issue, as GitHub answers its opening.
    """

    PLAN_TRACKING_OPEN_ISSUES = DIRECTORY / "plan-tracking" / "open-issues.json"
    """
    The open tracking issues of two plans, as the issues API lists them: one of
    ``another-plan`` and one of ``test-plan``.
    """

    MAIN_FAILURE_RUN_JOBS = DIRECTORY / "main-failure" / "failed-run-jobs.json"
    """
    The jobs of a failed run of the tests: one failed, one timed out, two passed.
    """

    SESSION_PULL_REQUEST = DIRECTORY / "session-pull-request.json"
    """
    The REST response for an open pull request opened from the branch a session works on.
    """

    TURN_AWAITING_SUBAGENT = (
        DIRECTORY / "stop-hook-input" / "awaiting-background-review.json"
    )
    """
    The input of a ``Stop`` hook whose turn ends while a code review runs in the
    background.
    """

    TURN_AWAITING_NO_SUBAGENT = DIRECTORY / "stop-hook-input" / "nothing-running.json"
    """
    The input of a ``Stop`` hook whose turn ends with only a shell command running.
    """

    SESSION_START_AFTER_COMPACTION = (
        DIRECTORY / "session-start-hook-input" / "after-compaction.json"
    )
    """
    The input of a ``SessionStart`` hook that runs because the session was compacted.
    """

    NOTES_REPOSITORY_POINTER = DIRECTORY / "notes-repository-pointer.gitconfig"
    """
    A file of a notes branch naming a notes repository.
    """

    MERGE_WORKFLOW_PULL_REQUEST = DIRECTORY / "merge-workflow-pull-request.json"
    """
    The REST response for the pull request proposing to remove the plan site's merge
    workflow.
    """

    MERGE_WORKFLOW_REMOVAL_CLOSED = DIRECTORY / "merge-workflow-removal-closed.json"
    """
    The REST response for the pull request proposing to remove the plan site's merge
    workflow, closed without merging.
    """

    MERGE_WORKFLOW_REMOVAL_MERGED = DIRECTORY / "merge-workflow-removal-merged.json"
    """
    The REST response for the pull request that removed the plan site's merge workflow.
    """

    MERGE_WORKFLOW_INSTALLATION_CLOSED = (
        DIRECTORY / "merge-workflow-installation-closed.json"
    )
    """
    The REST response for the pull request an earlier release installed the plan site's
    merge workflow with, closed without merging.
    """

    FORMER_MERGE_WORKFLOW = DIRECTORY / "plan-site-merge-workflow-former.yml"
    """
    The plan site's merge workflow as an earlier release wrote it, starting the build
    only when a pull request closes.
    """

    FORMER_ADDRESS_SITE_WORKFLOW = DIRECTORY / "plan-site-workflow-former-address.yml"
    """
    The plan site's workflow as an earlier release wrote it, calling basstler's build at
    an address the repository has since moved from.
    """

    PULL_REQUEST_REFUSED = DIRECTORY / "pull-request-refused.json"
    """
    GitHub's answer refusing to open a pull request for a token without the right.
    """

    PROMOTION_SUMMARIES = DIRECTORY / "promotion-summaries.json"
    """
    What a session writes for the upstream pull requests of the two-branch stack: points
    and a title for the parent, nothing for the child.
    """

    DESCRIPTION_WITH_PROMOTION_PROSE = DIRECTORY / "description-with-promotion-prose.md"
    """
    A fork pull request description whose own prose has a heading starting like the
    promotion heading, followed by a sentence and a code fence.
    """

    PLAN_WITH_LANDED_ITEMS = DIRECTORY / "plan-with-landed-items.yaml"
    """
    A plan with a tracking issue and three items: one landed, one in progress that
    depends on it, and one not started that depends on both.
    """

    PLAN_ALL_LANDED = DIRECTORY / "plan-all-landed.yaml"
    """
    A plan every item of which has landed.
    """

    ROADMAP_OF_STANDING_RULES = DIRECTORY / "roadmap-of-standing-rules.md"
    """
    A roadmap in the shape the limits accept, whose last entry wraps onto a second line.
    """

    ROADMAP_WITH_DATED_SECTION = DIRECTORY / "roadmap-with-dated-section.md"
    """
    A roadmap a session appended a dated section to.
    """

    PULL_REQUESTS_BY_BRANCH = DIRECTORY / "pull-requests-by-branch.json"
    """
    A recorded pull request listing, one pull request for each
    :class:`ProgressBranch` that has one.
    """

    HANDOVER = DIRECTORY / "handover"
    """
    A plan handover: two plans, one depending on the other's item, the progress notes
    of their items' branches and the repository's rules, laid out as
    :class:`basstler.plan.locations.PlanHandoverLocation` names them.
    """

    UNRELATED_PROGRESS_NOTE = DIRECTORY / "handover-notes" / "unrelated-branch.md"
    """
    The progress note of a branch no plan of :attr:`HANDOVER` tracks.
    """

    PLANS = DIRECTORY / "plans"
    """
    A plans directory the cross-plan reference tests resolve against: one subdirectory
    per fixture plan.
    """

    DEFERRED_DEPENDENCY_PLANS = DIRECTORY / "deferred-dependency-plans"
    """
    A plans directory whose two plans each defer an item that items of both plans
    depend on.
    """

    BASH_PATH_SCRIPT = DIRECTORY / "bash-path.sh"
    """
    Prints a path as the bash running it writes it.
    """

    ARGUMENT_PRINTING_SCRIPT = DIRECTORY / "printing-its-arguments.sh"
    """
    Prints each argument on a line of its own.
    """

    SELF_NAMING_SCRIPT = DIRECTORY / "naming-itself.sh"
    """
    Prints the path it was started by.
    """

    STUBS = DIRECTORY / "stubs"
    """
    Executables copied onto a scratch ``PATH`` to stand in for a real ``gh``, ``curl`` or
    hook script.
    """

    RECORDING_PYTHON_STUB = STUBS / "recording_python.sh"
    """
    An interpreter that runs nothing and records the arguments it is given.
    """

    BUILD_START_STUB = STUBS / "build_start_prints_its_name.py"
    """
    A module standing in for :mod:`basstler.plan_site.build_start`, printing its name.
    """

    FAILING_BUILD_START_STUB = STUBS / "build_start_fails.py"
    """
    A module standing in for :mod:`basstler.plan_site.build_start`, which fails.
    """

    SIGNER_STUB = STUBS / "gpg.sh"
    """
    Stands in for the ``gpg`` git signs a commit with, without a key to check a
    signature by.
    """

    GIT_IDENTITY_OF_A_COLLEAGUE_STUB = STUBS / "git_identity_of_a_colleague.py"
    """
    A module standing in for :mod:`basstler.personal_notes.git_identity`, printing the
    identity path of a colleague who does not own the notes repository.
    """

    GIT_IDENTITY_AFTER_AN_INSTALL_STUB = (
        STUBS / "git_identity_of_a_colleague_after_an_install.py"
    )
    """
    :attr:`GIT_IDENTITY_OF_A_COLLEAGUE_STUB`, failing until a file is there.
    """

    GIT_IDENTITY_FROM_ITS_SECOND_RUN_STUB = (
        STUBS / "git_identity_of_a_colleague_from_its_second_run.py"
    )
    """
    :attr:`GIT_IDENTITY_OF_A_COLLEAGUE_STUB`, failing the first time it runs.
    """

    DEPENDENCIES_MISSING_WINDOWS_LINES_STUB = (
        STUBS / "dependencies_missing_windows_lines.py"
    )
    """
    A module standing in for :mod:`basstler.setup.dependencies`, printing two missing
    requirements on lines ending in a carriage return and a line feed, as Python writes
    them on Windows.
    """

    FAILING_CHECK_SETUP_STUB = STUBS / "check_setup_fails.sh"
    """
    A script standing in for check-setup.sh, failing before it prints a report.
    """

    WINDOWS_LINES = DIRECTORY / "windows-lines"
    """
    The directory a Python finding it on its path prints Windows' line ends for.
    """

    MODULE_FAILING_TO_IMPORT_STUB = STUBS / "module_failing_to_import.py"
    """
    A module that cannot be imported, as one of a package only half installed.
    """

    MODULE_FAILING_AFTER_ITS_FIRST_ROW_STUB = (
        STUBS / "module_failing_after_its_first_row.py"
    )
    """
    The module that fetches a session's notes, failing before it has printed every row.
    """

    INTERPRETER_LOGGING_ITS_RUNS_STUB = STUBS / "interpreter_logging_its_runs.sh"
    """
    A script standing in for the package environment's interpreter, logging each run
    before handing it on.
    """

    SITE_WORKFLOW_REFRESH_OUTPUT = DIRECTORY / "site-workflow-refresh-output.txt"
    """
    What the real command prints once it wrote the current site workflow.
    """

    PULL_REQUEST_SOURCE_RECORDING = STUBS / "pull_request_source_from_recording.py"
    """
    A module standing in for the empty :mod:`basstler.github` package module, so a pull
    request source built from the environment reads pull requests from a recording.
    """

    IN_PROGRESS_ITEM_MERGED = DIRECTORY / "pull-requests-in-progress-item-merged.json"
    """
    A recording in which the in-progress item of :attr:`PLAN_WITH_LANDED_ITEMS` has merged.
    """

    NOTES_ACCESS_STUB = STUBS / "notes_access_prints_its_name.py"
    """
    A module standing in for :mod:`basstler.personal_notes.access`, printing its name as
    the missing access.
    """

    REVIEW_TRIAGE = DIRECTORY / "review-triage"
    """
    The file versions, descriptions and pull request the review triage is tested on.
    """

    CLASS_HEADERS = DIRECTORY / "review-triage" / "class-headers"
    """
    A base class, two subclasses naming it on and after the line defining them, and a
    class only mentioning it.
    """

    CONFLICTED_MODULE = (
        DIRECTORY / "review-triage" / "conflicted-module" / "triangle.py.txt"
    )
    """
    A subclass of the class header dataset's base class, left with a merge's conflict
    markers.
    """

    REVIEWED_PULL_REQUEST = DIRECTORY / "reviewed-pull-request"
    """
    A pull request reviewed once, then merging an update of its base branch and changing
    one file again: its trees, its REST payload, its reviews and the reviewer's account.
    """

    UPSTREAM_REVIEW_RESPONSES = DIRECTORY / "upstream-review-responses"
    """
    The recorded GraphQL responses the upstream review reader is replayed against.
    """

    ISSUES_UPDATED_SINCE = DIRECTORY / "review-comments" / "issues_updated_since.json"
    """
    The issues and pull requests the recorded upstream lists as updated since its last
    review-comment collection, as ``gh api --slurp`` pages them.
    """

    REVIEW_CRITERIA = DIRECTORY / "review-criteria" / "criteria.yaml"
    """
    A catalogue of two confirmed review criteria, the second refining the first.
    """

    RELEASE_DECLARATIONS = DIRECTORY / "release-declarations"
    """
    Pull request descriptions, each declaring a release.
    """

    MINOR_BESIDE_NO_LABEL_LINES = (
        RELEASE_DECLARATIONS / "minor-beside-no-label-lines.md"
    )
    """
    A minor release, beside lines about pull requests without a label.
    """

    PATCH_BESIDE_FENCED_CODE = RELEASE_DECLARATIONS / "patch-beside-fenced-code.md"
    """
    A patch, beside higher releases declared inside fenced code blocks.
    """

    PATCH_BESIDE_INDENTED_CODE = RELEASE_DECLARATIONS / "patch-beside-indented-code.md"
    """
    A patch, beside higher releases declared inside indented code blocks.
    """

    MINOR_LANDING_PARTS = RELEASE_DECLARATIONS / "minor-landing-parts.md"
    """
    The release of each pull request a landing holds, the highest a minor one.
    """

    PATCH_EDITED_TO_MINOR = RELEASE_DECLARATIONS / "patch-edited-to-minor.md"
    """
    A patch, corrected to a minor release on the same line.
    """

    BRIEF_PLAN = DIRECTORY / "brief-plan.yaml"
    """
    A plan whose one item depends on a merged item, a draft item and an item of
    another plan.
    """

    BRIEF_ROADMAP = DIRECTORY / "brief-roadmap.md"
    """
    The standing rules of :attr:`BRIEF_PLAN`, one of them wrapped across two lines.
    """

    UNREADABLE_ITEM_SOURCES = DIRECTORY / "item-sources" / "unreadable-sources.yaml"
    """
    Entries of an item's ``sources`` that are no CSL item of a web page, each under what
    is wrong with it.
    """

    PLAN_WITHOUT_ITEMS = DIRECTORY / "plan-without-items.yaml"
    """
    A plan no item was added to yet, with a section after its empty list of items.
    """

    PLAN_ITEM_OPENINGS = DIRECTORY / "plan-item-openings.yaml"
    """
    A plan whose items open with a quoted id, a commented id, or another key.
    """

    PLAN_ITEM_COMMENTS = DIRECTORY / "plan-item-comments.yaml"
    """
    A plan with a comment below each kind of value, indented deeper than its field.
    """

    UNINSTALLED_PACKAGE = DIRECTORY / "uninstalled-package"
    """
    A package's sources in ``src``, not installed, and a module importing from it.
    """

    MANIFEST_CHANGES = DIRECTORY / "manifest-changes"
    """
    A commented plan as written by hand, and the same plan after each change a save makes.
    """

    LANDED_ITEMS_COUNTED_ABOVE_THE_ITEMS = MANIFEST_CHANGES / "counted-above-the-items"
    """
    Plans with one landed item and no count of them yet, one directory per way of
    writing the key of the items, each with the plan before and after a save.
    """

    PLANS_WRITTEN_WHOLE = MANIFEST_CHANGES / "written-whole"
    """
    Plans written in ways that leave no single place to change, one per way.
    """

    PLAN_ITEMS_IN_BRACKETS = DIRECTORY / "plan-items-in-brackets.yaml"
    """
    A plan whose one item is written in braces on one line.
    """

    PLAN_WITH_UNKNOWN_KEY = DIRECTORY / "plan-with-unknown-key.yaml"
    """
    A plan whose one item opens with a comment and nests notes in a key the schema does
    not name.
    """

    PLAN_WITH_EXTERNAL_DEPENDENCIES = DIRECTORY / "plan-with-external-dependencies.yaml"
    """
    A plan whose one item has neither notes nor a branch, but depends on work outside
    its plan that has both.
    """

    PLAN_CITING_SOURCES = DIRECTORY / "item-sources" / "plan-citing-sources.yaml"
    """
    A plan whose first item lists CSL items as its sources, each opening with ``- id:``
    as an item does.
    """

    REPOSITORY_RULES = DIRECTORY / "repository-rules.yaml"
    """
    A repository's plan rules file holding two rules.
    """

    REPOSITORY_RULES_IMPORT = DIRECTORY / "repository-rules-import.yaml"
    """
    Rules to import into :attr:`REPOSITORY_RULES`: one rewording a rule it holds, one
    new.
    """

    REPOSITORY_RULES_DUPLICATE_IDENTIFIER = (
        DIRECTORY / "repository-rules-duplicate-identifier.yaml"
    )
    """
    A rules file in which two rules share an id.
    """

    HUB_FILES = DIRECTORY / "hub-files"
    """
    Hub files a person wrote by hand, each with a slip in its list of repositories.
    """

    SITE_PLANS = DIRECTORY / "site-plans"
    """
    A ``plans`` directory as the notes branch carries it: two valid plans, one whose
    manifest fails validation, and the generated directory that holds no plan.
    """

    SITE_PLANS_OLD_EXPERIMENT = DIRECTORY / "site-plans-old-experiment"
    """
    A ``plans`` directory holding a plan whose item writes ``experiment: true``, and a
    valid plan whose item depends on that item.
    """

    SITE_PRIVATE_PLANS = DIRECTORY / "site-private-plans"
    """
    A ``plans`` directory holding one plan that only a private repository keeps.
    """

    ACTIONS_BUDGET = DIRECTORY / "actions-budget"
    """
    A budget manifest and one small workflow per rule it holds a workflow to.
    """

    ACTIONS_BUDGET_WORKFLOWS = ACTIONS_BUDGET / "workflows"
    """
    The workflows the dataset's manifest declares, each breaking the rule its name says.
    """

    INSTALLED_DISTRIBUTIONS = DIRECTORY / "installed-distributions"
    """
    A directory that reads as installed distributions once it is on ``sys.path``, holding one
    whose name is spelled with every separator a distribution name may use.
    """

    STRINGS_WRITTEN_IN_PARTS = DIRECTORY / "strings_written_in_parts.py"
    """
    A module holding strings written plainly, with escapes and in several parts.
    """

    MODULE_MISSING_A_DEPENDENCY = DIRECTORY / "module_missing_a_dependency.py"
    """
    A module that cannot be imported, as after an install that broke halfway.
    """

    ENTRY_POINT_REGISTRATIONS = DIRECTORY / "entry-point-registrations"
    """
    The installed ``basstler`` distribution registering entry points, in
    ``installed``, and workspaces declaring the same or others.
    """

    UNINSTALLED_PROJECT = DIRECTORY / "uninstalled-project" / "pyproject.toml"
    """
    The metadata of a project no environment has installed, declaring no dependencies.
    """

    PARTLY_INSTALLED_PROJECT = DIRECTORY / "partly-installed-project" / "pyproject.toml"
    """
    A project declaring one dependency that is installed, then one that cannot be.
    """

    PLAN = DIRECTORY / "plan.yaml"
    """
    A minimal plan the plan site builds.
    """

    PLAN_WITH_UNDECLARED_FOCUS = DIRECTORY / "plan-with-undeclared-focus.yaml"
    """
    :attr:`PLAN`, serving a focus area no policy of the dataset declares.
    """

    ROADMAP = DIRECTORY / "roadmap.md"
    """
    The roadmap saved beside :attr:`PLAN`.
    """

    PLAN_WITH_UNKNOWN_STATUS = DIRECTORY / "plan-with-unknown-status.yaml"
    """
    The same plan, its item's status one the schema does not define.
    """

    STACK_CONFIGURATION = DIRECTORY / "stack-configuration"
    """
    Shipped defaults and a project's own stack settings, for layering one over the other.
    """

    SIGNING_WITH_UPKEEP_GIT_SETTINGS = (
        DIRECTORY / "git-settings" / "signing-with-upkeep.gitconfig"
    )
    """
    A user's git settings that sign every commit and maintain every repository.
    """

    SCRATCH_FORK_STACK_CONFIGURATION = STACK_CONFIGURATION / "scratch-fork.toml"
    """
    The stack settings a scratch fork checkout commits, naming the upstream its tests
    stand up.
    """

    COMMITTED_DEFAULT_STACK_CONFIGURATION = (
        STACK_CONFIGURATION / "committed-default.toml"
    )
    """
    A project's committed settings naming every default, beneath a personal-notes
    override.
    """

    SET_UP_CHECKOUT = DIRECTORY / "set-up-checkout"
    """
    A committed tree of everything ``check-setup.sh`` requires of the basstler checkout a
    plugin runs from, copied over a scratch checkout rather than written out file by file.

    Its plugin files stand in for the real ones: the ``tooling_files`` check tests only that
    each path exists, so nothing there is ever run.
    """

    SET_UP_PROJECT = DIRECTORY / "set-up-project"
    """
    A committed tree of everything ``check-setup.sh`` requires of a set-up project, copied
    over a scratch project root.
    """


class RecordedCommitChecks(PathEnumeration):
    """
    The check-run listings and combined statuses the API answers for one commit, as
    recorded.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "commit-checks"
    """
    The directory holding them.
    """

    ONE_CHECK_RUN_FAILING = DIRECTORY / "check-runs-one-failing.json"
    """
    Three check runs: ``pytest`` failed, ``lint`` passed, ``docs`` is still running.
    """

    ONE_CHECK_RUN_RUNNING = DIRECTORY / "check-runs-one-running.json"
    """
    Two check runs: ``pytest`` is queued and ``lint`` passed.
    """

    EVERY_CHECK_RUN_FINISHED = DIRECTORY / "check-runs-all-finished.json"
    """
    Three finished check runs, ending in success, skipped and neutral.
    """

    NO_CHECK_RUNS = DIRECTORY / "check-runs-none.json"
    """
    A listing with no check runs in it.
    """

    NO_STATUSES = DIRECTORY / "status-none.json"
    """
    A combined status no integration reported to.
    """

    ONE_STATUS_ERRORING = DIRECTORY / "status-one-erroring.json"
    """
    Two statuses: ``legacy-ci`` errored and ``coverage`` succeeded.
    """


class RecordedInstallerOutput(PathEnumeration):
    """
    What uv, git or pip printed when an install failed, each case a directory holding
    that as ``printed.txt`` and the line to show for it as ``line.txt``.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "installer-output"
    """
    The directory holding the cases.
    """

    UNKNOWN_PYTHON = DIRECTORY / "unknown-python"
    """
    No Python fits, with a hint naming no option.
    """

    UNTRUSTED_CERTIFICATE = DIRECTORY / "untrusted-certificate"
    """
    The index's certificate is refused, with a hint naming the option that helps.
    """

    PYTHON_DOWNLOAD_REFUSED = DIRECTORY / "python-download-refused"
    """
    The connection of a Python download is refused, five causes deep.
    """

    INDEX_REFUSED_WITH_QUERY = DIRECTORY / "index-refused-with-query"
    """
    An index whose address has a query refuses the connection.
    """

    NO_SOLUTION = DIRECTORY / "no-solution"
    """
    No set of releases fits, explained over wrapped lines.
    """

    DIRECT_URL_REFUSED = DIRECTORY / "direct-url-refused"
    """
    The connection for a package named by its address is refused.
    """

    GIT_DEPENDENCY_REFUSED = DIRECTORY / "git-dependency-refused"
    """
    git cannot connect while uv fetches a dependency.
    """

    BUILD_FAILURE = DIRECTORY / "build-failure"
    """
    A package fails to build, the reason at the end of a traceback.
    """

    GIT_CLONE_REFUSED = DIRECTORY / "git-clone-refused"
    """
    git cannot connect to clone.
    """

    HINT_BEFORE_ERROR = DIRECTORY / "hint-before-error"
    """
    git gives a hint on the line before its error; put together, not recorded.
    """

    PIP_NO_DISTRIBUTION = DIRECTORY / "pip-no-distribution"
    """
    pip finds no release, marking no line as uv and git do.
    """


class RecordedRankedWorkAnswer(PathEnumeration):
    """
    What GitHub answers the reads the ranking of what to work on next needs, as recorded.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "ranked-work"
    """
    The directory holding them.
    """

    OPEN_PULL_REQUEST_THREADS_FIRST_PAGE = (
        DIRECTORY / "open-pull-request-threads-first-page.json"
    )
    """
    The first page of a repository's open pull requests: #11, two of whose three review
    threads are not resolved.
    """

    OPEN_PULL_REQUEST_THREADS_LAST_PAGE = (
        DIRECTORY / "open-pull-request-threads-last-page.json"
    )
    """
    The last page: #12, whose one review thread is resolved.
    """

    OPEN_PULL_REQUEST_THREADS_BEYOND_ONE_PAGE = (
        DIRECTORY / "open-pull-request-threads-beyond-one-page.json"
    )
    """
    Two pull requests with more review threads than one answer holds: every thread read
    of #13 is resolved, the one read of #14 is not.
    """

    OPEN_PULL_REQUEST_THREADS_WITH_A_DRAFT = (
        DIRECTORY / "open-pull-request-threads-with-a-draft.json"
    )
    """
    One pull request, #15, with two threads not resolved, one of them opened by a
    comment that is not submitted.
    """

    OPEN_PULL_REQUEST_THREADS_REFUSED = (
        DIRECTORY / "open-pull-request-threads-refused.json"
    )
    """
    GraphQL refusing the listing of a repository's open pull requests.
    """

    OPEN_ISSUES = DIRECTORY / "open-issues.json"
    """
    A repository's open issues: #31 and #32 someone else opened, #32 assigned; #33 the
    owner opened; #34 a pull request.
    """

    AUTHENTICATED_ACCOUNT = DIRECTORY / "authenticated-account.json"
    """
    The account the credential belongs to: the owner who opened #33 and is assigned #32.
    """


class SkillDirectory(PathEnumeration):
    """
    The skills the suites read, relative to the plugin root.

    Claude Code finds a skill by its path, so the path *is* the interface, and the package
    does not name it.
    """

    DIRECTORY = Path("skills")
    """
    The directory holding every skill.
    """

    STACKED_PULL_REQUEST_MAINTENANCE = DIRECTORY / "stacked-pr-maintenance"
    """
    The maintenance pass's own instructions.
    """

    PLAN_CREATE = DIRECTORY / "plan-create"
    """
    The skill that creates a plan, beside the schema reference and the worked example.
    """

    PLAN_ITEM_KICKOFF = DIRECTORY / "plan-item-kickoff"
    """
    The instructions a kickoff run follows.
    """

    PLAN_ITEM_RESOLVE = DIRECTORY / "plan-item-resolve"
    """
    The instructions a plan item's resolve run adds to :attr:`PULL_REQUEST_RESOLVE`.
    """

    PULL_REQUEST_RESOLVE = DIRECTORY / "pull-request-resolve"
    """
    The instructions a resolve run follows.
    """

    PULL_REQUEST_REVIEW = DIRECTORY / "pull-request-review"
    """
    The instructions a review of a pull request follows.
    """

    UPSTREAM_REVIEWS = DIRECTORY / "upstream-reviews"
    """
    The instructions for reading a branch's upstream review threads.
    """

    SETUP_PERSONAL_NOTES = DIRECTORY / "setup-personal-notes"
    """
    The one-time setup, which works through check-setup.sh's rows.
    """

    RUNNING_COMMANDS_DOCUMENT = DIRECTORY / "running-commands.md"
    """
    How every skill runs its commands, which each skill's instructions link.
    """

    PULL_REQUEST_RULES_DOCUMENT = DIRECTORY / "pull-request-rules.md"
    """
    The rules a skill acting on pull requests links, so they hold only while it runs.
    """

    MANIFEST_STALENESS_DOCUMENT = PLAN_CREATE / "manifest-staleness.md"
    """
    The rule every skill that writes plan data cites: when to write the manifest.
    """

    @classmethod
    def skills(cls) -> tuple[SkillDirectory, ...]:
        """
        :return: Every member that is a skill's own directory.
        """
        return tuple(
            member
            for member in cls
            if member.parent == cls.DIRECTORY.value and not member.suffix
        )


class SkillFile(StrEnum):
    """
    The files every skill directory carries.
    """

    INSTRUCTIONS = "SKILL.md"
    """
    The instructions Claude Code loads the skill from.
    """


class PersonalNotesPath(PathEnumeration):
    """
    The files the shell hooks read from the personal-notes branch or write into a clone,
    relative to the project root, that the package itself does not name.
    """

    LOCAL_INSTRUCTIONS = ProjectLocation.LOCAL_INSTRUCTIONS
    """
    The clone's private instructions, which the session start writes and save-plan.sh
    reads a plan out of.
    """

    PULL_REQUEST_PROGRESS = ProjectLocation.PERSONAL_NOTES / "pr-progress"
    """
    The directory holding each pull request branch's progress notes, by branch name.
    """

    SETTINGS_ON_NOTES_BRANCH = ProjectLocation.PERSONAL_NOTES / "settings.local.json"
    """
    The Claude Code settings the branch carries.
    """

    LOCAL_SETTINGS = ProjectLocation.CLAUDE_CODE_DIRECTORY / "settings.local.json"
    """
    Where those settings are synced to in the clone - the file Claude Code itself reads,
    and writes its own permission grants into.
    """

    BRANCH_INDEX = ProjectLocation.PLAN_BRANCH_INDEX
    """
    The generated reverse index mapping an item's branch to the plan tracking it.
    """


class AddressSnippet(PathEnumeration):
    """
    Python sources the address check reads.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "address-building"
    """
    The directory holding them.
    """

    HAND_BUILT = DIRECTORY / "hand-built-addresses.py"
    """
    A REST path and a page each appended to a repository's address by hand.
    """

    FROM_THEIR_CLASS = DIRECTORY / "addresses-from-their-class.py"
    """
    An address the repository builds, and a repository's name in a sentence.
    """


class PatternSnippet(PathEnumeration):
    """
    Python sources the pattern check reads.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "regular-expressions"
    """
    The directory holding them.
    """

    HAND_WRITTEN = DIRECTORY / "hand-written-patterns.py"
    """
    A pattern compiled from text, and one passed as text to a function imported by name.
    """

    FROM_NAMED_PARTS = DIRECTORY / "patterns-from-named-parts.py"
    """
    A pattern built from a named part, annotated with the pattern type of ``re``.
    """

    ALIASED_MODULE = DIRECTORY / "aliased-module.py"
    """
    A pattern text passed to a function of ``re``, through the module's other name.
    """

    ALIASED_FUNCTION = DIRECTORY / "function-imported-under-another-name.py"
    """
    A pattern compiled by a function imported from ``re`` under another name.
    """

    SAME_NAMES = DIRECTORY / "functions-of-the-same-names.py"
    """
    Functions named as the ones of ``re``, and the builtin ``compile``, none of which
    take a pattern.
    """


class ProseSnippet(PathEnumeration):
    """
    Python sources the prose length check measures.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "prose-length"
    """
    The directory holding them.
    """

    OVERLONG_MODULE_DOCSTRING = DIRECTORY / "overlong-module-docstring.py"
    """
    A module docstring of five prose lines.
    """

    FIELDS_AND_LITERAL_BLOCKS = DIRECTORY / "fields-and-literal-blocks.py"
    """
    A function docstring of two prose lines, a literal block and a field list.
    """

    DOCSTRING_EXAMPLES = DIRECTORY / "docstring-examples.py"
    """
    A module whose docstring holds a summary and two examples, one with output.
    """

    OVERLONG_ATTRIBUTE_DOCSTRING = DIRECTORY / "overlong-attribute-docstring.py"
    """
    A class whose attribute docstring holds five prose lines.
    """

    COMMENT_BLOCKS = DIRECTORY / "comment-blocks.py"
    """
    A section header above a three-line comment block, a trailing comment, and a
    four-line comment block.
    """


class DocstringSnippet(PathEnumeration):
    """
    Python sources the missing docstring check reads.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "missing-docstrings"
    """
    The directory holding them.
    """

    UNDOCUMENTED_DEFINITIONS = DIRECTORY / "undocumented-definitions.py"
    """
    A documented module whose class leaves a field, an override of an implemented
    method and a new method undocumented, and implements an abstract method without a
    docstring.
    """

    UNIMPORTABLE_DEFINITIONS = DIRECTORY / "unimportable-definitions.py"
    """
    A documented module that raises on import, leaving a method and a function
    undocumented.
    """

    NO_MODULE_DOCSTRING = DIRECTORY / "no-module-docstring.py"
    """
    A module without a docstring holding one documented function.
    """

    UNDOCUMENTED_CLASSPROPERTIES = DIRECTORY / "undocumented-classproperties.py"
    """
    A documented module whose class implements an abstract classproperty and overrides an
    implemented one, both undocumented.
    """

    DOCUMENTED_MODULE = DIRECTORY / "documented-module.py"
    """
    A module breaking no rule a checker enforces.
    """


class DeclaredClassKindSnippet(PathEnumeration):
    """
    Python sources the check of what kind each class is declared as reads.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "declared-class-kinds"
    """
    The directory holding them.
    """

    CLASSES = DIRECTORY / "classes.py"
    """
    Classes of every declared kind and of none.
    """

    UNIMPORTABLE = DIRECTORY / "unimportable.py"
    """
    Classes of a module importing one that is not installed.
    """


class PositionalParametersSnippet(PathEnumeration):
    """
    Python sources the checks of positional fields and parameters read.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "positional-parameters"
    """
    The directory holding them.
    """

    POSITIONAL_DEFINITIONS = DIRECTORY / "positional-definitions.py"
    """
    Dataclasses and methods taking fields and parameters positionally, next to those
    accepted or exempt.
    """

    UNIMPORTABLE_DEFINITIONS = DIRECTORY / "unimportable-definitions.py"
    """
    A module that raises on import, with a positional dataclass and a positional method
    in a class without bases and in one with a base.
    """

    NESTED_CLASSES = DIRECTORY / "nested-classes.py"
    """
    A class inside a class and one inside a function.
    """

    EXITING_SCRIPT = DIRECTORY / "exiting-script.py"
    """
    A script that exits on import, with a positional dataclass.
    """


class EnumMixinSnippet(PathEnumeration):
    """
    A package whose enum mixes in a dataclass of another module.
    """

    PACKAGE = DatasetLocation.DIRECTORY / "enum-mixin" / "mixed_in_package"
    """
    The package.
    """

    DATACLASSES = PACKAGE / "pipe_size.py"
    """
    The dataclass mixed in, next to one that is not.
    """


class MethodNameSnippet(PathEnumeration):
    """
    Python sources the leading preposition check reads.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "leading-prepositions"
    """
    The directory holding them.
    """

    PREPOSITIONAL_NAMES = DIRECTORY / "prepositional-names.py"
    """
    A function, a classmethod and methods whose names begin with a preposition.
    """

    VERB_PHRASE_NAMES = DIRECTORY / "verb-phrase-names.py"
    """
    Alternative constructors, conversions and verbs beginning like a preposition.
    """


class FieldAccessorSnippet(PathEnumeration):
    """
    Python sources the hand written field accessor check reads.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "field-accessors"
    """
    The directory holding them.
    """

    HAND_WRITTEN_ACCESSORS = DIRECTORY / "hand-written-accessors.py"
    """
    A data descriptor and a dataclass property setter written by hand, next to accessors
    that may stay.
    """


class ModuleLevelConstantSnippet(PathEnumeration):
    """
    Python sources the module-level constant check reads.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "module-level-constants"
    """
    The directory holding them.
    """

    CONSTANTS = DIRECTORY / "constants.py"
    """
    A plain constant, an annotated private one, two at once and one in each branch of a
    condition.
    """

    OTHER_DECLARATIONS = DIRECTORY / "other-declarations.py"
    """
    Type parameters, a new type, type aliases and a logger, next to an enum.
    """


class RuffSnippet(PathEnumeration):
    """
    Python sources the checkers built on ruff read, each named for the rule it breaks.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "ruff-findings"
    """
    The directory holding them.
    """

    ANNOTATION_ONLY_IMPORT = DIRECTORY / "annotation-only-import.py"
    """
    A class imported for type checkers only and used only in annotations.
    """

    BRANCH_FALLING_THROUGH = DIRECTORY / "branch-falling-through.py"
    """
    An ``else`` after a branch that does not leave.
    """

    ASSERTION = DIRECTORY / "assertion.py"
    """
    A precondition checked with ``assert``.
    """

    COMMENTED_OUT_CODE = DIRECTORY / "commented-out-code.py"
    """
    Code left in a comment, next to a comment that explains.
    """

    MUTABLE_DATACLASS_DEFAULT = DIRECTORY / "mutable-dataclass-default.py"
    """
    A dataclass field defaulting to a list, next to one with a factory.
    """

    PROTOCOL_INTERFACE = DIRECTORY / "protocol-interface.py"
    """
    Interfaces declared as protocols, by name and through the module.
    """

    REBOUND_NAMES = DIRECTORY / "rebound-names.py"
    """
    A loop variable assigned to inside its loop, and a parameter reused as one.
    """

    SUPERFLUOUS_NESTING = DIRECTORY / "superfluous-nesting.py"
    """
    An ``else`` after leaving, conditions that could join and blocks nested six deep.
    """

    SUPPRESSED_FINDING = DIRECTORY / "suppressed-finding.py"
    """
    Conditions that could join, marked as a deliberate exception.
    """

    IMPORT_BEHIND_OTHER_LETTERS = DIRECTORY / "import-behind-other-letters.py"
    """
    A class imported for type checkers only, in a line with a letter outside ASCII.
    """

    TYPE_CHECKING_RUNTIME_IMPORT = DIRECTORY / "type-checking-runtime-import.py"
    """
    A class used at runtime but imported for type checkers only.
    """

    VANILLA_EXCEPTIONS = DIRECTORY / "vanilla-exceptions.py"
    """
    ``Exception`` itself raised, and a message worded where it is raised.
    """


class CoreBoundarySnippet(PathEnumeration):
    """
    Distributions the core boundary check reads, and modules of them.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "core-boundary"
    """
    The directory holding them.
    """

    DECLARED_CORE = DIRECTORY / "declared-core"
    """
    A distribution whose core may load jinja2.
    """

    CROSSING_THE_BOUNDARY = (
        DECLARED_CORE / "src" / "mimic_package" / "core" / "crossing_the_boundary.py"
    )
    """
    A core module loading modules outside core and an undeclared library.
    """

    INSIDE_THE_BOUNDARY = (
        DECLARED_CORE / "src" / "mimic_package" / "core" / "inside_the_boundary.py"
    )
    """
    A core module loading only what core may load.
    """

    MODULE_OUTSIDE_CORE = DECLARED_CORE / "src" / "mimic_package" / "drawing.py"
    """
    A module outside core loading matplotlib.
    """

    CORE_WITHOUT_DEPENDENCIES = (
        DIRECTORY
        / "dependency-free-core"
        / "src"
        / "dependency_free_package"
        / "__init__.py"
    )
    """
    A core package loading a library although its distribution declares none.
    """

    CORE_IN_SHARED_NAMESPACE = (
        DIRECTORY
        / "shared-namespace"
        / "src"
        / "basstler"
        / "mimic_part"
        / "__init__.py"
    )
    """
    A core package importing modules of other distributions that share its namespace.
    """

    MODULE_OF_UNDECLARED_CORE = (
        DIRECTORY / "undeclared-core" / "src" / "undeclared_package" / "drawing.py"
    )
    """
    A module loading matplotlib in a distribution that declares no core.
    """


class CodeRulesSettingsSnippet(PathEnumeration):
    """
    ``pyproject.toml`` files stating settings of the code rules check.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "code-rules-settings"
    """
    The directory holding them.
    """

    EXCLUDING = DIRECTORY / "excluding.toml"
    """
    Leaves the files under ``excluded/`` unchecked.
    """

    DISABLING_SHORT_DOCSTRINGS = DIRECTORY / "disabling-short-docstrings.toml"
    """
    Disables the rule on long docstrings.
    """

    DISABLING_AN_UNKNOWN_RULE = DIRECTORY / "disabling-an-unknown-rule.toml"
    """
    Disables a rule that does not exist.
    """

    DISABLING_AN_UNCHECKED_RULE = DIRECTORY / "disabling-an-unchecked-rule.toml"
    """
    Disables a rule no checker enforces.
    """

    TEXT_INSTEAD_OF_LIST = DIRECTORY / "text-instead-of-list.toml"
    """
    States the excluded files as one text.
    """


class OneViolationSnippet(PathEnumeration):
    """
    Source files that each break one rule in one place, holding of the texts its checker
    requires only the one that place is about.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "one-violation"
    """
    The directory holding them.
    """

    HOME_VARIABLE = DIRECTORY / "home-variable.py"
    """
    ``HOME`` set by the enumeration naming it.
    """

    ISSUE_COMMENT = DIRECTORY / "issue-comment.py"
    """
    A comment posted through GitHub's command line.
    """

    ISSUE_CREATION = DIRECTORY / "issue-creation.py"
    """
    An issue posted through GitHub's command line.
    """

    PULL_REQUEST_REVIEW = DIRECTORY / "pull-request-review.py"
    """
    A review posted through GitHub's command line.
    """

    FILE_URI = DIRECTORY / "file-uri.py"
    """
    A file URL built from a path.
    """

    BASH_BY_NAME = DIRECTORY / "bash-by-name.py"
    """
    A script started with bash by its name.
    """

    TREE_REMOVAL = DIRECTORY / "tree-removal.py"
    """
    A directory removed with :func:`shutil.rmtree`.
    """

    PATTERN_WITHOUT_EXAMPLE = DIRECTORY / "pattern-without-example.py"
    """
    A pattern whose docstring shows no code.
    """

    TEXT_READ = DIRECTORY / "text-read.py"
    """
    A file read in the locale encoding.
    """

    TEXT_WRITTEN = DIRECTORY / "text-written.py"
    """
    A file written in the locale encoding.
    """

    TEXT_OPENED = DIRECTORY / "text-opened.py"
    """
    A file whose text is read in the locale encoding once opened.
    """

    TEXT_OUTPUT = DIRECTORY / "text-output.py"
    """
    A command's output decoded in the locale encoding.
    """


class HiddenViolationSnippet(PathEnumeration):
    """
    Source files that each break one rule in one place, whose text is in none of their
    lines, but in what a string evaluates to.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "hidden-violation"
    """
    The directory holding them.
    """

    BASH_BY_NAME = DIRECTORY / "bash-by-name.py"
    """
    A script started with bash by its name, split over two strings.
    """

    FILE_URI = DIRECTORY / "file-uri.py"
    """
    A file URL built from a path after a scheme split over two strings.
    """

    PULL_REQUEST_REVIEW = DIRECTORY / "pull-request-review.py"
    """
    A review posted by a command line split over two f-strings.
    """

    HOME_VARIABLE = DIRECTORY / "home-variable.py"
    """
    ``HOME`` set by its name, one letter of it written as an escape.
    """


class RuleSectionsFile(PathEnumeration):
    """
    The sections the ``AGENTS.md`` generation tests render, and what they render to.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "code_rules"
    """
    The directory holding them.
    """

    EXPECTED_TEXT = DIRECTORY / "rule-sections.md"
    """
    The text of the sections in ``rule_sections.py``, with placeholders for the module's
    path and the commands' invocations.
    """

    EXPECTED_NESTED_TEXT = DIRECTORY / "nested-rule-sections.md"
    """
    The text the playbook of :attr:`PlaybookSnippet.NESTED_RULE_SECTIONS` renders, with
    placeholders for the shared module's path and the commands' invocations.
    """


class GitHubCommandLinePostSnippet(PathEnumeration):
    """
    Source files the check for posts through GitHub's command line reads.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "github-command-line-post"
    """
    The directory holding them.
    """

    POSTING_COMMANDS = DIRECTORY / "posting-commands.py"
    """
    Command lines commenting, opening an issue and reviewing, marked as violations.
    """

    POSTING_COMMANDS_IN_OTHER_FORMS = DIRECTORY / "posting-commands-in-other-forms.py"
    """
    Such command lines written as one string or with options between the words, marked
    as violations, beside others that post nothing.
    """

    SPLIT_COMMAND = DIRECTORY / "split-command.py"
    """
    A command line written as a string of two parts, the first of which alone posts too,
    marked as one violation.
    """

    READING_COMMANDS = DIRECTORY / "reading-commands.py"
    """
    Command lines that read issues and pull requests, and the words of a subcommand out
    of order.
    """


class BashByNameSnippet(PathEnumeration):
    """
    Source files the check for bash started by its name reads.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "bash-by-name"
    """
    The directory holding them.
    """

    SUBPROCESS_CALL = DIRECTORY / "subprocess-call.py"
    """
    A :mod:`subprocess` call running bash by its name, marked as a violation.
    """

    RETURNED_COMMAND = DIRECTORY / "returned-command.py"
    """
    A function returning a command line that runs bash by its name, marked as a
    violation.
    """

    LOCATED_BASH = DIRECTORY / "located-bash.py"
    """
    A run of the located bash, and a tuple of names starting with bash that is no
    command.
    """

    IMPORTED_SUBPROCESS = DIRECTORY / "imported-subprocess.py"
    """
    Two calls running bash by its name through :mod:`subprocess` imported under other
    names, marked as violations.
    """

    UNNAMED_ENVIRONMENT = DIRECTORY / "unnamed-environment.py"
    """
    A call building its environment in place and one unpacking its options, marked as
    violations the fix leaves.
    """

    FINISHED_RUN = DIRECTORY / "finished-run.py"
    """
    Two records of finished runs of bash and the error of one, none of which starts it.
    """


class NestedMainWorkSnippet(PathEnumeration):
    """
    Source files the check for nested main work reads.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "nested-main-work"
    """
    The directory holding them.
    """

    NESTED = DIRECTORY / "nested.py"
    """
    Main work nested in conditions whose other case only leaves.
    """

    LEFT_ALONE = DIRECTORY / "left-alone.py"
    """
    Conditions that hold code and are not reported.
    """


class CodeModificationSnippet(PathEnumeration):
    """
    Source files the code modification tests change.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "code-modification"
    """
    The directory holding them.
    """

    TWO_CALLS = DIRECTORY / "two-calls.py"
    """
    A call of :func:`abs` and a call of :func:`round`.
    """

    TWO_CALLS_FIRST_RENAMED = DIRECTORY / "two-calls-first-renamed.py"
    """
    :attr:`TWO_CALLS` with :func:`float` called in place of :func:`abs`.
    """

    TWO_CALLS_BOTH_RENAMED = DIRECTORY / "two-calls-both-renamed.py"
    """
    :attr:`TWO_CALLS` with :func:`float` and :func:`int` called in place of
    :func:`abs` and :func:`round`.
    """

    BODY = DIRECTORY / "body.py.txt"
    """
    A module of a docstring, an assignment with a string below it, two statements on one
    line and a compound statement.
    """

    IMPORTS = DIRECTORY / "imports.py.txt"
    """
    A module that imports :mod:`os` and calls nothing from it but :data:`os.name`.
    """

    IMPORTS_WITH_TEXT_FILE = DIRECTORY / "imports-with-text-file.py.txt"
    """
    :attr:`IMPORTS` with :class:`~basstler.text_file.TextFile` imported after
    :mod:`os`.
    """

    IMPORTS_WITH_FUTURE = DIRECTORY / "imports-with-future.py.txt"
    """
    :attr:`IMPORTS` with :class:`concurrent.futures.Future` imported from the public
    module that exports it.
    """

    IMPORTS_OF_TEXT_FILE_MODULE = DIRECTORY / "imports-of-text-file-module.py.txt"
    """
    A module that imports :data:`~basstler.text_file.UTF_8` and nothing else from
    :mod:`basstler.text_file`.
    """

    IMPORTS_OF_TEXT_FILE_MODULE_MERGED = (
        DIRECTORY / "imports-of-text-file-module-merged.py.txt"
    )
    """
    :attr:`IMPORTS_OF_TEXT_FILE_MODULE` with :class:`~basstler.text_file.TextFile`
    imported in the same statement.
    """

    RENAMED_SYMBOL_BEFORE = DIRECTORY / "renamed-symbol-before.py"
    """
    A class and every kind of place that names it, some of which are only text.
    """

    RENAMED_SYMBOL_AFTER = DIRECTORY / "renamed-symbol-after.py"
    """
    :attr:`RENAMED_SYMBOL_BEFORE` once the class is renamed.
    """

    RENAMED_SYMBOL_AND_MENTIONS_AFTER = (
        DIRECTORY / "renamed-symbol-and-mentions-after.py"
    )
    """
    :attr:`RENAMED_SYMBOL_BEFORE` once the class and the text mentioning it are renamed.
    """

    LONGER_NAME = DIRECTORY / "longer-name.py"
    """
    Code and text naming only a class whose name starts with that of the class renamed.
    """

    RELOCATED_IMPORT_BEFORE = DIRECTORY / "relocated-import-before.py"
    """
    Imports of a name from the module it moves out of, beside imports of other names.
    """

    RELOCATED_IMPORT_AFTER = DIRECTORY / "relocated-import-after.py"
    """
    :attr:`RELOCATED_IMPORT_BEFORE` once the name is imported from where it moved to.
    """

    SHARED_IMPORT = DIRECTORY / "shared-import.py"
    """
    One statement importing the name that moves beside another one.
    """

    NESTED_AND_ADJACENT_CALLS = DIRECTORY / "nested-and-adjacent-calls.py"
    """
    A call of :func:`round` inside a call of :func:`abs`, and a call of :func:`len`
    next to them.
    """

    PRINT_CALL = DIRECTORY / "print-call.py"
    """
    One call of :func:`print`.
    """

    CALLED_NAMES = DIRECTORY / "called-names.py"
    """
    Calls of a name, an attribute, a subscript and the result of another call.
    """

    EXPRESSIONS = DIRECTORY / "expressions.py"
    """
    A tuple of constants followed by a variable and a formatted string.
    """

    CALL_ARGUMENTS = DIRECTORY / "call-arguments.py"
    """
    Calls without arguments, with one argument, and with a trailing comma.
    """

    CALL_ARGUMENTS_WITH_CHECK = DIRECTORY / "call-arguments-with-check.py"
    """
    :attr:`CALL_ARGUMENTS` with ``check=True`` passed to every call.
    """


class TextFileSnippet(PathEnumeration):
    """
    Text files the UTF-8 text file tests read.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "text-file"
    """
    The directory holding them.
    """

    NON_ASCII = DIRECTORY / "non-ascii.txt"
    """
    One line of text no single-byte code page encodes.
    """


class ProgramToFix(PathEnumeration):
    """
    Programs that break rules and print what each place that may be fixed gives, which
    is to stay the same once they are fixed.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "programs-to-fix"
    """
    The directory holding them.
    """

    TEXT_FILES = DIRECTORY / "text-files.py"
    """
    Text and bytes read and written through functions and methods named alike.
    """

    FILE_URLS = DIRECTORY / "file-urls.py"
    """
    Paths, hosts and texts put after ``file://``.
    """

    UNPROVED_NAMES = DIRECTORY / "unproved-names.py"
    """
    Functions and methods named as those of files and paths, of what the program does
    not prove to be one.
    """

    OWN_MODULES = DIRECTORY / "own-modules.py"
    """
    Functions of objects that have the name of a module.
    """


class RelocationTree(PathEnumeration):
    """
    Source trees the module relocation tests move modules in.
    """

    DIRECTORY = CodeModificationSnippet.DIRECTORY / "relocation"
    """
    The directory holding them.
    """

    BEFORE = DIRECTORY / "before"
    """
    A package whose tests import a helper of the package and a sibling of their own.
    """

    HELPER_MOVED = DIRECTORY / "after-helper-moved"
    """
    :attr:`BEFORE` with the helper moved to ``support/shared``.
    """

    TESTS_MOVED = DIRECTORY / "after-tests-moved"
    """
    :attr:`BEFORE` with the tests moved to ``elsewhere/tests``.
    """

    DOTTED_IMPORT = DIRECTORY / "before-dotted-import"
    """
    A module importing a helper by its dotted name, without an alias.
    """


class RuleFixExample(PathEnumeration):
    """
    The examples every fix is tested on.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "rule-fixes"
    """
    A directory for each fixable checker, named after its class, holding one directory
    per example with a :class:`RuleFixExampleFile` of each kind.
    """


class ProjectToFix(PathEnumeration):
    """
    Projects whose code breaks the same rules, each holding its metadata and a
    :class:`RuleFixExampleFile` of each kind.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "fixes-by-project"
    """
    The directory holding them.
    """

    WITHOUT_BASSTLER = DIRECTORY / "without-basstler"
    """
    A project that does not name basstler.
    """

    DEVELOPING_WITH_BASSTLER = DIRECTORY / "developing-with-basstler"
    """
    A project whose development alone needs basstler.
    """

    REQUIRING_BASSTLER = DIRECTORY / "requiring-basstler"
    """
    A project whose code needs basstler.
    """


class ProjectMetadataSnippets(PathEnumeration):
    """
    Directories of ``pyproject.toml`` texts, by what they tell of basstler.
    """

    DIRECTORY = ProjectToFix.DIRECTORY / "metadata"
    """
    The directory holding them.
    """

    NAMING_BASSTLER = DIRECTORY / "names-basstler"
    """
    Projects that basstler is certainly installed with.
    """

    NOT_NAMING_BASSTLER = DIRECTORY / "does-not-name-basstler"
    """
    Projects that basstler may be missing from, some of them written wrongly.
    """


class RuleFixExampleFile(StrEnum):
    """
    The files of one example of a fix.
    """

    BEFORE = "before.py"
    """
    The code breaking the rule.
    """

    AFTER = "after.py"
    """
    The same code once fixed, exactly as the fix writes it.
    """


class PlaybookSnippet(PathEnumeration):
    """
    Projects' playbook modules and a plugin built from a playbook.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "playbook"
    """
    The snippets' directory.
    """

    DECLARED = DIRECTORY / "declared"
    """
    A project whose playbook module declares a playbook of basstler-core alone.
    """

    EMPTY = DIRECTORY / "empty"
    """
    A project whose playbook module declares a playbook with no components.
    """

    FEATURE_HINTS = DIRECTORY / "feature-hints"
    """
    A project whose playbook module declares two feature hints and nothing else.
    """

    UNDECLARED = DIRECTORY / "undeclared"
    """
    A project whose playbook module assigns something other than a playbook.
    """

    MAXIMUM_REVIEW = DIRECTORY / "maximum-review"
    """
    A project whose playbook module declares only a kickoff review that may run at
    maximum effort.
    """

    NESTED_RULE_SECTIONS = DIRECTORY / "nested-rule-sections"
    """
    A project whose own rules module nests two levels of sections below a shared one.
    """

    PLUGIN = DIRECTORY / "plugin"
    """
    A plugin shipping a declared skill's instructions, a skill nothing
    declares, a directory that is no skill, and the hook registrations of a
    session-start hook and a shell-tool hook.
    """

    STALE_PLUGIN = DIRECTORY / "stale-plugin"
    """
    A plugin whose declared skill's instructions carry an outdated frontmatter and
    title above the body of :attr:`PLUGIN`'s.
    """

    BODY_ONLY_PLUGIN = DIRECTORY / "body-only-plugin"
    """
    A plugin whose declared skill's instructions hold only the body of :attr:`PLUGIN`'s,
    as a new skill's do before its first build.
    """

    EXTENDING_PLUGIN = DIRECTORY / "extending-plugin"
    """
    A plugin shipping a skill divided into two steps, the skills extending it and the
    documents of the parts they mix in.
    """

    DEFAULT_PLAYBOOK_AND_CHECK = DIRECTORY / "default-playbook-and-check"
    """
    A project whose playbook module adds a session-start check, which answers, to the
    default playbook.
    """

    GITHUB_CHECKS = DIRECTORY / "github-checks"
    """
    A playbook holding only the session start's checks of GitHub.
    """

    SESSION_START_CHECK = DIRECTORY / "session-start-check"
    """
    A project whose playbook module declares one session-start check, which answers.
    """

    PACKAGE_STEPS = DIRECTORY / "package-steps"
    """
    A project whose playbook module declares only the session start's steps about the
    installed package.
    """

    SESSION_START_SLOW_CHANGE = DIRECTORY / "session-start-slow-change"
    """
    A project whose playbook module declares one step, whose change of the checkout takes
    a while.
    """

    PACKAGE_INSTALL_SEEN = DIRECTORY / "package-install-seen"
    """
    A project whose playbook module declares the removal of abandoned environments and a
    check of whether the package was installed, but no look for what is missing.
    """

    PACKAGE_COMPLETED_MEANWHILE = DIRECTORY / "package-completed-meanwhile"
    """
    A project whose playbook module declares the steps about the installed package, and
    lacks a module the first time it is read.
    """

    SESSION_START_SLOW_UPDATE = DIRECTORY / "session-start-slow-update"
    """
    A project whose playbook module declares a step that takes a while to write what its
    only setup check reads, and the setup verdict.
    """

    SETUP_CHECK_HANGING = DIRECTORY / "setup-check-hanging"
    """
    A project whose playbook module declares the default components, one setup check
    replaced by a check that hangs.
    """

    SETUP_CHECK_OTHER_REPOSITORIES = DIRECTORY / "setup-check-other-repositories"
    """
    A project whose playbook module declares one setup check alone, which also reports on
    other repositories.
    """

    SETUP_CHECK_WITHOUT_NOTES = DIRECTORY / "setup-check-without-notes"
    """
    A project whose playbook module declares the default components without the setup
    checks of the notes branch and the notes file.
    """

    GIT_NETWORK_LIMIT = DIRECTORY / "git-network-limit"
    """
    A project whose playbook module declares one session-start check, which reports how
    long a git network command may take in all.
    """

    SETUP_VERDICT = DIRECTORY / "setup-verdict"
    """
    A project whose playbook module declares only the setup verdict and its checks.
    """

    LOCAL_SERVICE_UPDATE = DIRECTORY / "local-service-update"
    """
    A project whose playbook module declares only the local site's service's move.
    """

    SITE_REPOSITORY_STEPS = DIRECTORY / "site-repository-steps"
    """
    A project whose playbook module declares only the session start's steps about the
    plan site: its page and the repository it is built in.
    """

    SITE_ACCESS_ALONE = DIRECTORY / "site-access-alone"
    """
    A project whose playbook module declares only the check of the plan site's access.
    """

    SESSION_START_UPDATES = DIRECTORY / "session-start-updates"
    """
    A project whose playbook module declares the session start's steps that bring
    something up to date, and a check, which answers.
    """

    SESSION_START_MISBEHAVING = DIRECTORY / "session-start-misbehaving"
    """
    A project whose playbook module declares a session-start step that prints, one that
    writes to standard output's descriptor, a check that never answers and one that
    answers.
    """


class TextFileUsageSnippet(PathEnumeration):
    """
    Source files the check for text read or written without a text file reads.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "text-file-usage"
    """
    The directory holding them.
    """

    PATH_TEXT_CALLS = DIRECTORY / "path-text-calls.py"
    """
    Four reads and writes of a path's text, one per line from line 10: each as UTF-8
    and in the locale encoding.
    """

    OTHER_OBJECTS = DIRECTORY / "other-objects.py"
    """
    Calls of an object that the file does not show to be a path.
    """

    KEPT_CALLS = DIRECTORY / "kept-calls.py"
    """
    Reads and writes a text file cannot do: another encoding, error handling and
    newline translation, and a read of bytes.
    """


class LocaleEncodingSnippet(PathEnumeration):
    """
    Source files the check for text read or written in the locale encoding reads.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "locale-encoding"
    """
    The directory holding them.
    """

    LOCALE_TEXT = DIRECTORY / "locale-text.py"
    """
    Every kind of text read or written in the locale encoding, one per marked line.
    """

    UTF_8_TEXT = DIRECTORY / "utf-8-text.py"
    """
    Text read and written as UTF-8, bytes read and written without an encoding, and a
    request opened, which is no file.
    """

    POSITIONAL_ENCODING = DIRECTORY / "positional-encoding.py"
    """
    Text read and written with the encoding passed by position.
    """

    OTHER_ENCODINGS = DIRECTORY / "other-encodings.py"
    """
    Text read and written in another encoding than UTF-8, marked as violations, and in
    UTF-8 under its other names.
    """

    UNKNOWN_ENCODING = DIRECTORY / "unknown-encoding.py"
    """
    Text read and written in an encoding the call names or may be given by the
    arguments it unpacks, marked as violations.
    """

    UNCERTAIN_FUNCTIONS = DIRECTORY / "uncertain-functions.py"
    """
    Calls of functions and methods named as those reading and writing text that may be
    others, marked as violations, and one that opens no file.
    """

    OTHER_CALLS = DIRECTORY / "other-calls.py"
    """
    A function and a method that are not :func:`open`, given a file name and a binary
    mode, and a method of that name given what no file is opened with.
    """

    IMPORTED_SUBPROCESS = DIRECTORY / "imported-subprocess.py"
    """
    Two calls decoding output in the locale encoding through :mod:`subprocess` imported
    under other names, marked as violations.
    """

    COMPRESSED_FILES = DIRECTORY / "compressed-files.py"
    """
    Compressed files opened for text and for bytes, those in the locale encoding marked
    as violations.
    """

    LZMA_FILES = DIRECTORY / "lzma-files.py"
    """
    The same with :mod:`lzma`.
    """

    REBOUND_FUNCTIONS = DIRECTORY / "rebound-functions.py"
    """
    Calls of functions of :mod:`subprocess` whose names the class around them binds
    again, marked as violations.
    """


class PosixPathTextSnippet(PathEnumeration):
    """
    Source files the check for paths turned into text other than as POSIX reads.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "posix-path-text"
    """
    The directory holding them.
    """

    OTHER_TEXT = DIRECTORY / "other-text.py"
    """
    Text that is no path, or a path of a type the module does not show, and paths
    already written as POSIX text.
    """

    IMPORTED_PATH = DIRECTORY / "imported-path.py"
    """
    One imported path turned into text, and an import no path's text depends on.
    """


class FileUriSnippet(PathEnumeration):
    """
    Source files the check for file URLs built by putting a path after ``file://``
    reads.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "file-uri"
    """
    The directory holding them.
    """

    PATH_AFTER_SCHEME = DIRECTORY / "path-after-scheme.py"
    """
    Two file URLs built by putting a path after ``file://``.
    """

    BUILT_IN_OTHER_WAYS = DIRECTORY / "built-in-other-ways.py"
    """
    File URLs built by adding a path after ``file://``, and by putting one after a
    slash of its own.
    """

    NO_CERTAIN_PATH = DIRECTORY / "no-certain-path.py"
    """
    File URLs built from text, from paths changed as text and from paths that may be
    relative, marked as violations.
    """

    UNPROVED_PATHS = DIRECTORY / "unproved-paths.py"
    """
    File URLs built from paths that nothing in the file shows to be absolute: an
    argument, a joined path and an attribute.
    """

    OTHER_URLS = DIRECTORY / "other-urls.py"
    """
    A URL from :meth:`pathlib.PurePath.as_uri`, a web URL, a file URL with more text
    after the path, a converted path after ``file://``, a host added to it, the bare
    scheme, and a file URL concatenated with another string literal.
    """


class TreeRemovalSnippet(PathEnumeration):
    """
    Source files the check for directories removed with :func:`shutil.rmtree` reads.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "tree-removal"
    """
    The directory holding them.
    """

    SHUTIL_RMTREE = DIRECTORY / "shutil-rmtree.py"
    """
    Two calls to :func:`shutil.rmtree`, marked as violations.
    """

    IMPORTED_RMTREE = DIRECTORY / "imported-rmtree.py"
    """
    Three calls to :func:`shutil.rmtree` through an aliased module and through names
    imported from it, marked as violations.
    """

    OTHER_RMTREE = DIRECTORY / "other-rmtree.py"
    """
    A function and a method named ``rmtree`` that are not :func:`shutil.rmtree`.
    """

    HANDLED_RMTREE = DIRECTORY / "handled-rmtree.py"
    """
    A call to :func:`shutil.rmtree` with an error handler.
    """


class PatternExampleSnippet(PathEnumeration):
    """
    Source files the check for code patterns showing no example reads.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "pattern-examples"
    """
    The directory holding them.
    """

    PATTERNS = DIRECTORY / "patterns.py"
    """
    A pattern with an example, one without, marked as a violation, and a class that is
    no pattern.
    """


class HomeVariableSnippet(PathEnumeration):
    """
    Source files the check for tests that set ``HOME`` reads.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "home-variable"
    """
    The directory holding them.
    """

    SETS_HOME = DIRECTORY / "sets-home.py"
    """
    Two calls setting ``HOME`` through ``setenv``, marked as violations.
    """

    SETS_HOME_IN_ENVIRONMENT = DIRECTORY / "sets-home-in-environment.py"
    """
    ``HOME`` set in the environment and by the enumeration naming it, marked as
    violations, and settings of that name which are no variables.
    """

    OTHER_VARIABLES = DIRECTORY / "other-variables.py"
    """
    Calls setting other variables, and one naming its variable only at runtime.
    """


class PackageBoundarySnippet(PathEnumeration):
    """
    A workspace of two distributions the package boundary check reads.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "package-boundaries"
    """
    The workspace's root.
    """

    LOWER_DISTRIBUTION = DIRECTORY / "packages" / "low"
    """
    The lower distribution's directory.
    """

    LISTED_IMPORT = (
        DIRECTORY / "packages" / "high" / "src" / "basstler" / "high" / "caller.py"
    )
    """
    The higher distribution importing the lower one it lists, in both import forms.
    """

    UNLISTED_IMPORT = LOWER_DISTRIBUTION / "src" / "basstler" / "low" / "upward.py"
    """
    The lower distribution importing the higher one.
    """

    IMPORT_FORMS = DIRECTORY / "import-forms" / "import_forms.py"
    """
    A file outside both distributions holding every form of import statement.
    """


class SuiteReadsDeclarationSnippet(PathEnumeration):
    """
    A workspace whose root and one distribution declare what their suites read.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "suite-reads-declarations"
    """
    The workspace's root.
    """


class ThirdPartyImportSnippet(PathEnumeration):
    """
    A workspace of two distributions, the lower one requiring ``pydantic``, whose
    modules import libraries.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "third-party-imports"
    """
    The workspace's root.
    """

    LOWER_MODULES = DIRECTORY / "packages" / "low" / "src" / "basstler" / "low"
    """
    The lower distribution's part of ``basstler``.
    """

    LISTED = LOWER_MODULES / "listed_library.py"
    """
    Imports ``pydantic``, which the distribution lists.
    """

    REQUIRED = LOWER_MODULES / "required_library.py"
    """
    Imports ``annotated_types``, which ``pydantic`` requires.
    """

    UNREQUIRED = LOWER_MODULES / "unrequired_library.py"
    """
    Imports ``libcst``, which nothing the distribution lists leads to.
    """

    UNINSTALLED = LOWER_MODULES / "uninstalled_library.py"
    """
    Imports a library installed nowhere.
    """

    STANDARD = LOWER_MODULES / "standard_library.py"
    """
    Imports only the standard library.
    """

    INHERITED = (
        DIRECTORY / "packages" / "high" / "src" / "basstler" / "high"
    ) / "inherited_library.py"
    """
    The higher distribution importing ``pydantic``, which the lower one it lists
    requires.
    """


class DownstreamRequirementSnippet(PathEnumeration):
    """
    A workspace whose distributions' metadata require distributions that require
    basstler.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "downstream-requirements"
    """
    The workspace's root.
    """

    WORKSPACE_METADATA = DIRECTORY / "pyproject.toml"
    """
    The workspace's own metadata, declaring no distribution, requiring one in a
    dependency group.
    """

    SIBLING_PINS = DIRECTORY / "packages" / "pinned" / "pyproject.toml"
    """
    A distribution requiring one through the sibling-pins hook, beside
    ``krrood-core``.
    """

    PROJECT_DEPENDENCIES = DIRECTORY / "packages" / "stated" / "pyproject.toml"
    """
    A distribution requiring one in ``[project]``, spelled in another case and with
    other separators.
    """


class PriorityPolicyFile(PathEnumeration):
    """
    Priority policy files: valid ones, and one breaking each rule the policy holds to.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "priority-policy"
    """
    The policy files' directory.
    """

    EVERY_SECTION = DIRECTORY / "priorities.yaml"
    """
    A policy setting every section.
    """

    REQUIRED_SECTIONS = DIRECTORY / "required-sections.yaml"
    """
    A policy setting only the sections every policy needs.
    """

    RANKING = DIRECTORY / "ranking.yaml"
    """
    A policy giving daily slots to every task source the ranking has and to one it
    lacks, with three size buckets and one focus area.
    """

    FOCUS_BALANCE = DIRECTORY / "focus-balance.yaml"
    """
    A policy whose day holds four new items, from three focus areas of which one takes
    at least half of each week.
    """

    REPEATED_KIND = DIRECTORY / "repeated-kind.yaml"
    """
    A kind order naming one kind twice and leaving another out.
    """

    REPEATED_SLOT_SOURCE = DIRECTORY / "repeated-slot-source.yaml"
    """
    A daily queue giving one source slots in two entries.
    """

    SHARES_OVER_WHOLE = DIRECTORY / "shares-over-whole.yaml"
    """
    Weekly targets asking for more than all of a week's points.
    """

    SIZE_BUCKETS_OUT_OF_ORDER = DIRECTORY / "size-buckets-out-of-order.yaml"
    """
    A size bucket ending below the one before it, its points rising.
    """

    SIZE_WITHOUT_BUCKET = DIRECTORY / "size-without-bucket.yaml"
    """
    Size buckets that all end, leaving the largest changes without one.
    """

    SIZE_POINTS_NOT_RISING = DIRECTORY / "size-points-not-rising.yaml"
    """
    A size bucket counting no more points than the one before it.
    """

    TOPIC_WITHOUT_MATCH = DIRECTORY / "topic-without-match.yaml"
    """
    A topic whose work matcher names nothing it matches.
    """

    UNDECLARED_FOCUS_AREA = DIRECTORY / "undeclared-focus-area.yaml"
    """
    A weekly target on a focus area the policy does not declare.
    """

    TOPIC_IN_UNDECLARED_FOCUS_AREA = DIRECTORY / "topic-in-undeclared-focus-area.yaml"
    """
    A topic in a focus area the policy does not declare.
    """

    UNKNOWN_KEY = DIRECTORY / "unknown-key.yaml"
    """
    A policy with a key no section reads.
    """

    MALFORMED_REPOSITORY = DIRECTORY / "malformed-repository.yaml"
    """
    A writing project naming its repository without its owner.
    """


class ShardSuite(PathEnumeration):
    """
    Suites of a few tests, which a pytest run is pointed at to see how its shards exit.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "shard-suites"
    """
    The directory holding them.
    """

    ONE_TEST = DIRECTORY / "one_test" / "one_test.py"
    """
    A suite of one test, which only one of two shards holds.
    """

    ONE_GROUP = DIRECTORY / "one_group" / "one_group.py"
    """
    A suite of several tests in one group, all of which one shard holds.
    """

    ONE_GROUP_BY_KEYWORD = (
        DIRECTORY / "one_group_by_keyword" / "one_group_by_keyword.py"
    )
    """
    The same suite, whose mark names the group by keyword.
    """

    NO_TESTS = DIRECTORY / "no_tests" / "no_tests.py"
    """
    A suite holding no test at all.
    """


class RuleTextChangeFile(PathEnumeration):
    """
    Versions of one module of rules, each a change to :attr:`BASE`.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "rule-text-changes"
    """
    The directory holding every one of them.
    """

    BASE = DIRECTORY / "base.py"
    """
    The rules before the change.
    """

    REWORDED = DIRECTORY / "reworded.py"
    """
    Every rule's text changed, one of them around a class it names.
    """

    ADDED_RULES = DIRECTORY / "added-rules.py"
    """
    A rule and a nested section added, neither with a checker.
    """

    REMOVED_RULE = DIRECTORY / "removed-rule.py"
    """
    A rule replaced by one of another name.
    """

    NEW_CHECKER = DIRECTORY / "new-checker.py"
    """
    A checker given to a rule that had none.
    """

    ADDED_CHECKED_RULE = DIRECTORY / "added-checked-rule.py"
    """
    A rule with a checker added.
    """

    CHANGED_CHECKER = DIRECTORY / "changed-checker.py"
    """
    A checker built with another limit.
    """

    NEW_IMPORT = DIRECTORY / "new-import.py"
    """
    A name imported from another module.
    """

    CHANGED_PARENT = DIRECTORY / "changed-parent.py"
    """
    A section nested under another one than before.
    """

    CHANGED_REFERENCE = DIRECTORY / "changed-reference.py"
    """
    A rule naming another class.
    """

    ADDED_COMPUTED_SECTION = DIRECTORY / "added-computed-section.py"
    """
    A section added whose rule is computed.
    """

    ADDED_METHOD = DIRECTORY / "added-method.py"
    """
    A section added with a method no section had.
    """

    UNPARSABLE = DIRECTORY / "unparsable.txt"
    """
    A version that is not valid Python.
    """


class SuiteInstallProgram(PathEnumeration):
    """
    Programs standing in for those that install a suite's environment.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "suite-installs"
    """
    The directory holding every one of them.
    """

    JOURNALING = DIRECTORY / "journaling_install.py"
    """
    Names itself on both standard streams and writes when it starts and ends into a
    journal; called with the journal's path, its name and how many seconds it takes.
    """

    DRAWING_PROGRESS_BAR = DIRECTORY / "progress_bar_install.py"
    """
    Prints a character outside ASCII.
    """

    FAILING = DIRECTORY / "failing_install.py"
    """
    Prints why it failed and exits with an error.
    """

    PRINTING_DIRECTORY = DIRECTORY / "printing_directory_install.py"
    """
    Prints the directory it runs in.
    """


class StraceTrace(PathEnumeration):
    """
    What ``strace`` writes for the file calls of a traced program, under the root
    ``/workspace``.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "strace-traces"
    """
    The directory holding them.
    """

    PATHS_BESIDE_DESCRIPTORS = DIRECTORY / "paths-beside-descriptors.trace"
    """
    Paths relative to the directory a call names, one outside the root, one through
    ``..``, and lines that are no call.
    """

    WORKING_DIRECTORIES = DIRECTORY / "working-directories.trace"
    """
    Relative paths of a process changing its directory, of a child it starts, and of a
    process whose directory never shows.
    """

    ESCAPED_PATH = DIRECTORY / "escaped-path.trace"
    """
    A path holding quotes and a backslash, which ``strace`` escapes.
    """

    GIT_RECORDS = DIRECTORY / "git-records.trace"
    """
    Reads of git's own records of the repository, as ``git show <commit>:<path>``
    makes, beside a read of a tracked file.
    """

    SPLIT_CALL = DIRECTORY / "split-call.trace"
    """
    A call another process's call interrupts, written as its start and its end.
    """

    PADDED_RESULTS = DIRECTORY / "padded-results.trace"
    """
    Calls whose result ``strace`` writes in a column of its own, after spaces: a failed
    open resumed after another call, a change of directory, and a lookup in it.
    """

    WAITING_PATHS = DIRECTORY / "waiting-paths.trace"
    """
    A child that opens one file and looks up another before the call starting it shows
    its working directory.
    """

    TOOL_PROBES = DIRECTORY / "tool-probes.trace"
    """
    The lookups tools make whatever a suite reads - an environment scan, pytest's
    configuration search and its arguments, a revision range, pytest's cache - beside
    an opened file the scan also looked up, and one real lookup.
    """


class SystemFile(PathEnumeration):
    """
    Files the operating system provides.
    """

    PROCESS_STATUS = Path("/proc/self/status")
    """
    The status of the process reading it, one field per line.
    """
