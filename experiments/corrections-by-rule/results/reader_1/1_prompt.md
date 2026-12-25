## Change 1

Commit message:

Read the owner's words as typed posted words

The owner is a GitHubAccount compared in any letter case, the words carry their
author and a datetime, and whether a session wrote them is asked of the words
themselves. The reader reads reviews and comments of one pull request over REST,
so the pull request is named once. Tests build payloads with RestReview and
PostedIssueComment, and pin that a Claude Code link in the owner's own sentence
drops it.

Made with AI assistance

File: `packages/notes/src/basstler/review_comments/owner_words.py`

```diff
     SESSION = ClaudeCodeSessionLink.URL_PREFIX
 
 
 # %% the words
 
 
-class OwnerWordSource(StrEnum):
+class PullRequestWordsSource(StrEnum):
     """
     Where on a pull request the owner wrote some words.
     """
 
     REVIEW_BODY = "review body"
     PULL_REQUEST_COMMENT = "pull request comment"
```

## Change 2

Commit message:

Give up on the Windows site only after quick stops in a row

A server its console stops after it ran a minute is always restarted; only three stops
in a row, each within a minute of starting, end the task, as systemd gives up only on
a service that keeps failing at once.

Made with AI assistance

File: `packages/hub/tests/plan_site/test_hidden_console.py`

```diff
 
 from basstler_testing.constants.paths import DatasetLocation
 
 # %% a command its console stops
 
 
-def call_stopped_on_runs(run_records: Path, stopped_runs: int) -> HiddenConsoleCall:
+def call_stopped_on_runs(
+    run_records: Path,
+    stopped_runs: int,
+    settled_after: timedelta,
+    quick_stop_limit: int = 2,
+) -> HiddenConsoleCall:
     """
     :param run_records: The directory each run of the command leaves a file in.
     :param stopped_runs: How many runs its console stops before one succeeds.
     :return: A call of that command, restarted without waiting.
     """
     run_records.mkdir()
```

## Change 3

Commit message:

Count the last day of the window too

File: `packages/stack/src/basstler/stack/promotion_window.py`

```diff
     def is_open(self, *, day: date) -> bool:
         """
         :return: Whether a branch may be promoted on the day.
         """
-        return self.first_day <= day < self.last_day
+        return self.first_day <= day <= self.last_day
```

## Change 4

Commit message:

List a commit's paths through GitCommandRunner, and commit a sample whole

GitCommandRunner.paths_at lists the files of a commit, optionally under
given paths, and replaces the three hand-built `git ls-tree -r --name-only`
calls in commit_tree, remote_branch and check_scope_overlap.

committed_payload takes the sample class and reads both trees from it
(SampleTrees.base_tree and head_tree), so trees of two samples cannot be
mixed; SampleTreeSide spells the tree directory names once.

Made with AI assistance

File: `packages/git/src/basstler/git/commit_tree.py`

```diff
     def path_names(self) -> frozenset[str]:
         """
         The name of every directory and the stem of every file in the commit.
 
         :raises GitCommandFailed: If listing the files fails.
         """
-        paths = self.git.run("ls-tree", "-r", "--name-only", self.commit).splitlines()
         return frozenset(
             name
             for path in map(PurePosixPath, paths)
             for name in (*path.parent.parts, path.stem)
         )
 
```

## Change 5

Commit message:

Read the owner's words as typed posted words

The owner is a GitHubAccount compared in any letter case, the words carry their
author and a datetime, and whether a session wrote them is asked of the words
themselves. The reader reads reviews and comments of one pull request over REST,
so the pull request is named once. Tests build payloads with RestReview and
PostedIssueComment, and pin that a Claude Code link in the owner's own sentence
drops it.

Made with AI assistance

File: `packages/notes/src/basstler/review_comments/owner_words.py`

```diff
     """
     Reads what the owner wrote on a pull request in its review bodies and comments.
     """
 
     owner_login: str
     """
-    The login the owner writes under, which the owner's sessions post under as well.
-    """
-
-    pull_request_source: PullRequestSource
-    """
-    Reads the pull request's reviews.
+    The account the owner writes under, which the owner's sessions post under as well.
     """
 
     github: GitHubReader
     """
     Lists the pull request's comments.
     """
```

## Change 6

Commit message:

Set deferred and handed-over work aside the same way

A deferred item and every item of a plan handed over are both work not
done for now: a SetAside, as a Deferral or a HandoverRecord, which
Plan.set_aside_of gives for any item. The ranking, the leverage count,
the plan page's actions, review prompts and dimmed cards, and the
index's hidden plans behind one checkbox all read it, so neither kind
needs code of its own.

Made with AI assistance

File: `packages/hub/src/basstler/plan_site/item_classifier.py`

```diff
 
     def _action_for(self, item: Item) -> PlanItemAction | None:
         """
         One item's action button: none for an item of a plan handed over, for a done
         item, or for a not-started item until its dependencies are ready to build on.
         """
-        if self.plan.is_handed_over:
+        if self.plan.handover_record is not None:
             return None
         match item.status:
             case ItemStatus.DONE:
                 return None
             case ItemStatus.NOT_STARTED:
                 if not self.dependencies.dependencies_are_ready(item):
```

## Change 7

Commit message:

Spell a path in a test the same on Windows

Made with AI assistance

File: `packages/basstler/tests/hooks/test_basstler_entry_point.py`

```diff
     pulled_clone.repository.replace_package_module(
         module=maintenance, stand_in=DatasetLocation.MODULE_MISSING_A_DEPENDENCY
     )
 
     result = pulled_clone.run_hook(
         **{
-            StubVariable.UV_WATCHED_FILE: str(Path(maintenance.__file__)),
+            StubVariable.UV_WATCHED_FILE: Path(maintenance.__file__).as_posix(),
             StubVariable.UV_WATCHED_FILE_COPY: str(
                 pulled_clone.repository.checkout_root
                 / Path(maintenance.__file__).relative_to(RepositoryLocation.ROOT)
             ),
         }
     )
```

## Change 8

Commit message:

Leave a service being moved to the session that is moving it

The release is recorded before the restart again and taken back only where the restart is refused, so a session starting meanwhile makes no second move. A move another session finished first leaves no empty row.

Made with AI assistance

File: `packages/hub/tests/plan_site/test_session_start_steps.py`

```diff
 CONTROLLER_SECONDS = 1.5
 """
 How long each of the three calls of the service's controller takes.
 """
 
 
-def start_session_moving_the_service(
-    project_root: Path, deadline_seconds: float
-) -> subprocess.Popen[str]:
+@dataclass(frozen=True)
+class HeldMove:
     """
     :param project_root: The project, given a playbook that only moves the service.
     :param deadline_seconds: How long the session start waits for the move.
     :return: The started runner of the session-start steps, in a process group of its
         own.
     """
```

## Change 9

Commit message:

Build PlanChangePost's changes from the plan's structure

PlanChange lists each part of a plan (a top-level field, an item, the
roadmap) that differs between two versions, whether it was added, removed or
changed, and for an item which fields changed. PlanChangePost.for_change
renders its Changes section from it; only Why stays prose. The merge and the
change share PlanPart.every_part_of.

Made with AI assistance

File: `packages/plan/tests/plan/test_tracking_issue.py`

```diff
 
 def test_a_change_post_reads_back_from_its_markdown():
     """
     A post announcing a change to the plan renders to Markdown and parses back to the
     same post.
     """
-    post = PlanChangePost(
-        changes="Item **an-item** now depends on **another-item**.",
-        reason="The owner agreed to it in the review of #1.",
-    )
+    assert PlanChangePost.from_markdown(CHANGE_POST.markdown) == CHANGE_POST
+
 
     assert PlanChangePost.from_markdown(post.markdown) == post
 
 
 def test_the_post_links_the_plan_address():
     """
```

## Change 10

Commit message:

Declare where linked plan pages are published once

PublishedPlanPages replaces the two page locators PlanPage,
ItemClassifier and the test renderer each declared: it addresses a plan
of the linking page's notes and of any other repository's. The other
repositories' plans reader builds a Branch for each repository it reads.

Made with AI assistance

File: `packages/hub/tests/plan_site/plan_page_builders.py`

```diff
     return PlanPage(
         stylesheet_url=STYLESHEET_URL,
         plan=plan,
         roadmap_text="",
         live_pull_requests=LivePullRequests(pull_requests_by_repository or {}),
         plan_directory=plan_directory,
-        locate_plan_page=locate_plan_page,
-        locate_plan_page_in_repository=locate_plan_page_in_repository,
+        published_plan_pages=published_plan_pages,
     )
 
 
 def item(
     identifier: str,
     status: ItemStatus,
```

## Change 11

Commit message:

Build the plan site with the builder's scale; fall back to the shared file without a login

The site reads the scale of the account it is built as, else the branch default.
'model-scale set' and 'show' use the branch's _model-scale.yaml when GitHub names no
account, as before, so ModelScaleLoginUnknownError is gone.

Made with AI assistance

File: `packages/plan/src/basstler/plan/exceptions.py`

```diff
 from basstler.plan.handover_options import PlanHandoverOption
 from basstler.plan.model import DependencyReferenceSyntax, ManifestKey
 
 if TYPE_CHECKING:
     from basstler.plan.merge import PlanPart
 
-# %% a scale with no person to belong to
-
-
-@dataclass
-class ModelScaleLoginUnknownError(CommandFailure, DataclassException, LookupError):
-    """
-    Raised when a person's own model scale is needed but GitHub does not say who they
-    are.
-    """
-
-    @classproperty
-    def exit_code(cls) -> StackExitCode:
-        """:return: The status this kind of error ends a command with."""
-        return StackExitCode.CREDENTIAL_UNAVAILABLE
-
-    def error_message(self) -> str:
-        return "GitHub does not say whose model scale this is"
-
-    def suggest_correction(self) -> str:
-        return (
-            "sign in to GitHub with a credential that can read your account, and retry"
-        )
-
-
 # %% the plan changed since it was read
 
 
 @dataclass
 class ConcurrentEditError(CommandFailure, DataclassException, RuntimeError):
     """
```

## Change 12

Commit message:

Spell every git option basstler passes as a GitOption member

basstler.git.command_options lists each option of the git commands run
across the distributions, and every call passes its members instead of
literals. The stack's own flag members and merge-tree option and status
enums fold into GitOption and GitMergeTreeExitCode. basstler.core cannot
import basstler.git, so its three options stay literals.

Made with AI assistance

File: `packages/git/src/basstler/git/commands.py`

```diff
 from basstler.text_file import TextFile
 from basstler.locations import RepositoryStateFile
 
 # %% git's options and output
 
 
-class GitOption(StrEnum):
-    """
-    The options of git commands this module and its readers pass.
-    """
-
-    END_OF_OPTIONS = "--"
-    """
-    Ends the options, so every argument after it is a path.
-    """
-
-    FIND_RENAMES = "--find-renames"
-    """
-    Pairs a deleted and an added file as one renamed file.
-    """
-
-    MESSAGE = "-m"
-    """
-    Gives the commit message as the next argument.
-    """
-
-    NAME_ONLY = "--name-only"
-    """
-    Lists only the paths of conflicted files, without their modes and objects.
-    """
-
-    NO_COLOR = "--no-color"
-    """
-    Leaves colour codes out of the output.
-    """
-
-    NO_CONTEXT = "--unified=0"
-    """
-    Shows each hunk without any unchanged line around it.
-    """
-
-    NO_EXTERNAL_DIFF = "--no-ext-diff"
-    """
-    Ignores any external diff program the configuration names.
-    """
-
-    NO_MESSAGES = "--no-messages"
-    """
-    Leaves the merge's informational messages out of the output.
-    """
-
-    NUL_TERMINATED = "-z"
-    """
-    Ends each path with :attr:`GitOutputMarker.PATH_TERMINATOR` instead of quoting it.
-    """
-
-    NUMSTAT = "--numstat"
-    """
-    Lists each changed file with the lines it adds and removes.
-    """
-
-    PARENT = "-p"
-    """
-    Names the next argument as a parent of the commit.
-    """
-
-... 6 more lines
 class GitOutputMarker(StrEnum):
     """
     The texts git's output separates and marks its parts with.
     """
 
     FIELD_SEPARATOR = "\t"
```

## Change 13

Commit message:

Test that one deadline covers the whole session start

A local step that has not answered by the deadline ends the run there,
and it and the steps still to come are reported not checked.

Made with AI assistance

File: `packages/core/tests/playbook/test_session_start.py`

```diff
 
 def test_a_step_reporting_more_than_one_line_is_reported_not_checked(tmp_path: Path):
     """
     A line that would break the summary's layout is refused as the step's error.
     """
     step = LocalStep("two\nlines")
-    rows = SessionStart(Playbook((step,))).run(tmp_path, CHECKS_DEADLINE_SECONDS)
+    rows = SessionStart(Playbook((step,))).run(tmp_path, DEADLINE_SECONDS)
     assert rows == (
         SummaryRow.from_failure(step.summary_label, ReportLineNotPrintable(step.line)),
     )
 
 
 @pytest.fixture
```

## Change 14

Commit message:

Keep the rest of an address as it is

A port, a revision, an image's digest, a reference or an ordinary parameter
no longer changes how an address is shown, and two addresses joined by a
comma stay two. A suggested command never names another host: where the host
is not certain, the address is left out. Long text without spaces is read in
time that grows with its length.

Made with AI assistance

File: `packages/core/src/basstler/credential_redaction.py`

```diff
     CharacterClass.NON_WHITESPACE.one_or_more(),
 )
 """
 A password of any characters, up to the last place in the word the rest lets it end.
 """
 
-USER_BEFORE_HOST_AND_PATH = RegularExpression.sequence(
-    RegularExpression.negative_lookbehind(
-        piece=CharacterSet.any_except("\"'`=(<,", Separator.WHITESPACE)
+HOST_WITH_DOT = RegularExpression.sequence(
+    CharacterSet.any_except("/:@.\"'`", Separator.WHITESPACE).one_or_more(),
+    ".",
+    CharacterSet.any_except("/:@\"'`", Separator.WHITESPACE).one_or_more(),
+)
+"""
+A host name no other part of an address is easily taken for.
+"""
+
+UP_TO_AT_SIGN = RegularExpression.sequence(
+    RegularExpression.negative_lookahead(
+        piece=RegularExpression.sequence(
+            BEFORE_AT_SIGN_CHARACTER.zero_or_more(shortest=True), "://"
+        )
+    ),
+    BEFORE_AT_SIGN_CHARACTER.zero_or_more(),
+    RegularExpression.lookahead(piece="@"),
+)
+"""
+The text before the next ``@``, holding no start of another address.
+"""
+
+UP_TO_LATER_AT_SIGN = RegularExpression.sequence("@", UP_TO_AT_SIGN)
+"""
+An ``@`` and the text before the one after it.
+"""
+
+PASSWORD_WITH_SLASH = RegularExpression.sequence(
+    RegularExpression.lookbehind(piece="://"),
+    USER_AND_COLON,
+    RegularExpression.negative_lookahead(
+        piece=RegularExpression.sequence(
+            CharacterClass.DIGIT.zero_or_more(), CharacterSet.any_of("/?#")
+        )
+    ),
+    SEGMENT_CHARACTER.zero_or_more(),
+    RegularExpression.lookahead(piece="/"),
+    UP_TO_AT_SIGN,
+)
+"""
+A user and a password that reaches past a slash; a number before the slash is a port.
+"""
+
+PASSWORD_WITH_AT_SIGN_AND_SLASH = RegularExpression.sequence(
+    RegularExpression.lookbehind(piece="://"),
+    USER_AND_COLON,
+    CharacterSet.any_except("/\"'`", Separator.WHITESPACE).zero_or_more(),
+    "@",
+    SEGMENT_CHARACTER.zero_or_more(),
+    RegularExpression.lookahead(piece="/"),
+    UP_TO_AT_SIGN,
+    UP_TO_LATER_AT_SIGN.zero_or_more(),
+    RegularExpression.lookahead(
+        piece=RegularExpression.sequence("@", HOST_WITH_DOT, CharacterSet.any_of("/:"))
+    ),
+)
+"""
+A user and all up to a later ``@``, past a slash, that what looks like a host follows.
+"""
+
+... 22 more lines
     ),
     USER_NAME,
     PASSWORD_AFTER_USER_NAME,
     RegularExpression.lookahead(
         piece=RegularExpression.sequence(
             "@",
```

## Change 15

Commit message:

Answer the second review of the stack engine

The stack and restack reports are written out from their own fields by
JSONSerializableDataclass instead of hand-written to_json methods; a role
is written as its own fields and its taker's. A stacked pull request's
taker is read through the role, the restack keys its bookkeeping by branch,
DetachedCheckout.of is DetachedCheckout.detaching, and the pull request
listing's state value is state_parameter_value.

Made with AI assistance

File: `packages/stack/src/basstler/pull_request_stack/restack.py`

```diff
     ) -> None:
         """
         Conclude every branch stacked on *branch* not yet concluded as blocked by
         *blocking_branch*.
         """
         for child in self.stack.children_of(branch):
-            head = child.role_taker.head
-            if head.name in self.outcomes:
+            head = child.head.branch
+            if head in self.outcomes:
                 continue
             self.outcomes[head.name] = BranchRestack(
                 child,
                 BranchRestackOutcome.BLOCKED_BY_BRANCH_BELOW,
                 blocking_branch=blocking_branch,
             )
```

## Change 16

Commit message:

Write the item records through the JSON contract, keyed by card

Both record classes are JSONSerializable, as the local build state is, and a
plan's records are one object keyed by each card's id, so the page needs no
lookup of its own.

Made with AI assistance

File: `packages/hub/src/basstler/plan_site/item_records.py`

```diff
 
 
 # %% a plan's records
 
 
 @dataclass(frozen=True)
-class PlanItemRecords:
+class PlanItemRecords(JSONSerializable):
     """
     The records of every item of one plan, in manifest order.
     """
 
     records: tuple[ItemRecord, ...]
     """
```

## Change 17

Commit message:

Make each malformed experiment a subclass, picked by specificity

MalformedExperiment is a krrood SpecificityRule: ExperimentNotAList,
ExperimentWithoutQuestions, ExperimentQuestionNotText and
EmptyExperimentQuestion each recognise their value and suggest their
own fix, and MalformedExperiment.from_experiment picks the one that
applies. The ExperimentFault enum is gone.

Made with AI assistance

File: `packages/plan/tests/plan/test_validation.py`

```diff
     experiment: Any, fault: ExperimentFault
 ):
     with pytest.raises(PlanValidationError) as error:
         PlanValidator(
             minimal_plan(**{ManifestKey.EXPERIMENT.key: experiment})
         ).validate()
-    assert error.value.problems == [MalformedExperiment(fault, experiment, None)]
+    assert error.value.problems == [problem(experiment, None)]
+
+
+def test_an_experiment_listing_its_questions_has_no_problem():
+    assert MalformedExperiment.from_experiment(experiment_plan_questions(), "a") is None
 
 
 def test_a_validation_error_suggests_how_to_fix_each_of_its_problems():
     with pytest.raises(PlanValidationError) as error:
         PlanValidator(
             minimal_plan(
```

## Change 18

Commit message:

Remove an environment only while holding its install lock

An environment is looked at again right before it is removed, and no install can begin
meanwhile. Each is handled on its own: one that cannot be looked at or removed is
named beside those that were, and one that is already gone is no fault.

Made with AI assistance

File: `packages/notes/src/basstler/setup/package_environment.py`

```diff
         if not self.holder_record.is_file():
             return False
         holder = TextFile(path=self.holder_record).read().strip()
         # Asked of bash, which wrote the id: on Windows its process ids are its own.
         asked = subprocess.run(
             Bash.locate(environment=os.environ).command(
-                "-c", 'kill -0 "$1"', "bash", holder
+                SetupScript.HOLD_INSTALL_LOCK.as_posix(),
+                self.directory.as_posix(),
+                self.holder_record.as_posix(),
             ),
             stdin=subprocess.DEVNULL,
             stdout=subprocess.DEVNULL,
             stderr=subprocess.DEVNULL,
         )
         return asked.returncode != 1
```

## Change 19

Commit message:

Let the error of an unusable stack.toml through

The row that could not be checked says what is wrong as the reader of the
file words it, without naming the file.

Made with AI assistance

File: `packages/notes/tests/setup/test_notes_checks.py`

```diff
     with pytest.raises(UnusableStackConfigurationError) as raised:
         StackUpstreamCheck().result(clone=clone_of(notes_repository))
 
     assert raised.value.path == path.value
 
 
-def test_a_notes_configuration_nothing_can_use_is_named(
+def test_a_notes_configuration_nothing_can_use_gives_no_answer(
     notes_repository: ScratchRepository,
 ):
     """
     By its path on the notes branch.
     """
     path = ProjectLocation.PERSONAL_STACK_CONFIGURATION
```

## Change 20

Commit message:

Tell the local site's viewer when the sessions' plugin is behind the site

Each session start records the release and source of the plugin it runs
(marketplace, account copy, cloud, checkout or another directory) in
basstler's home, as SessionPluginRecord. When the site runs a newer release
than that plugin, its page names both and the step that updates that kind of
plugin, and the Update button asks before moving the site past it. basstler's
home directory is now resolved once, by BasstlerHome in the notes package.

Made with AI assistance

File: `packages/hub/tests/plan_site/test_local_server.py`

```diff
     """
     The updates the server started, held instead of run.
     """
 
 
 def serve_with_newer_release(
-    numbered_build: NumberedBuild, tmp_path: Path, update: ReleaseUpdate | None
+    numbered_build: NumberedBuild,
+    tmp_path: Path,
+    update: ReleaseUpdate | None,
+    session_plugin: SessionPluginRecord | None = None,
 ) -> LocalSiteServer:
     """
     :return: A server on a free port that knows of a newer release than its own.
     """
     notice = ReleaseNotice(
         ReleaseVersion(4, 7, 0), FixedReleases(None, "", ReleaseVersion(4, 8, 0))
```

## Change 21

Commit message:

Name the missing hub file key's error a key error, as it was

Made with AI assistance

File: `packages/hub/tests/plan_site/test_hub.py`

```diff
     """
     The reader is told which file to correct, and what it lacks.
     """
     with pytest.raises(HubFileKeyMissingError) as raised:
         PlanHub.from_yaml(text=f"{HubFileKey.SITE_URL}: https://an-owner.github.io/\n")
 
-    assert raised.value == HubFileKeyMissingError(
+    assert raised.value == MissingHubFileKeyError(
         hub_path=SiteProjectLocation.PLAN_HUB, key=HubFileKey.REGISTRY
     )
     assert SiteProjectLocation.PLAN_HUB.as_posix() in str(raised.value)
 
 
 def test_a_hub_file_that_is_no_yaml_is_named_by_its_path():
```

## Change 22

Commit message:

Never leave a change of the checkout halfway at the session start's deadline

A step that changes the checkout prepares under the deadline. Its change begins only before it and is then waited for.

Made with AI assistance

File: `packages/stack/tests/maintenance/test_session_start_steps.py`

```diff
 
     row = DefaultBranchCatchUp().run(project_root)
 
     report = DefaultBranchSync.catch_up_checkout(
         project_root, visibility_client(public=[UPSTREAM_REPOSITORY])
     )
-    assert "\n".join(
-        (row.line, *(f"{FOLLOW_UP_ROW_INDENT}{detail}" for detail in row.details))
-    ) == (report.render())
+    assert (
+        "\n".join(
+            (row.line, *(f"{FOLLOW_UP_ROW_INDENT}{detail}" for detail in row.details))
+        )
+        == report.render()
+    )
+
+
+# %% a deadline that passes on the way
+
+FILTER_SECONDS = 4
+"""
+How long git takes to write the file the upstream changed.
+"""
+
+
+def make_every_write_slow(forked: ForkedScratchRepository) -> None:
+    """
+    Make git write each file of the checkout through a filter that takes
+    :data:`FILTER_SECONDS`, as a large download does.
+
+    :param forked: The clone to slow down, its default branch checked out.
+    """
+    repository = forked.repository
+    repository.run_git("config", "filter.slow.smudge", f"sleep {FILTER_SECONDS}; cat")
+    repository.write(".git/info/attributes", "* filter=slow\n")
+
+
+def test_a_merge_that_outlasts_the_deadline_is_waited_for(
+    forked: ForkedScratchRepository,
+):
+    """
+    Left halfway, it would write over what the user edits once the session starts.
+    """
+    upstream_tip = forked.advance_upstream(1)
+    forked.check_out_default_branch()
+    make_every_write_slow(forked)
+    started = monotonic()
+
+    (row,) = SessionStart(Playbook((DefaultBranchCatchUp(),))).run(
+        forked.repository.project_root, deadline_seconds=FILTER_SECONDS - 1
+    )
+
+    assert monotonic() - started > FILTER_SECONDS
+    assert forked.local_default_branch_tip() == upstream_tip
+    assert forked.repository.run_git("status", "--porcelain").stdout == ""
+    assert "fast-forwarded 1 commit(s)" in row.line
+
+
+def test_a_merge_not_begun_by_the_deadline_never_begins(
+    forked: ForkedScratchRepository,
+):
+    """
+    The fetch still running then may end, and changes no branch and no file.
+    """
+    forked.advance_upstream(1)
+    forked.check_out_default_branch()
+    starting_point = forked.local_default_branch_tip()
+    threads_before = set(threading.enumerate())
+
+... 9 more lines
 
 
 # %% the default playbook
 
 
 def test_the_catching_up_is_in_the_default_playbook():
```

## Change 23

Commit message:

Test that a report folds its paths and a traced run skips tracing

A suite reading thousands of paths would bury every report after it, so
each report folds its table. The test that starts strace cannot run
when its own run is traced, as the recording workflow traces it.

Made with AI assistance

File: `packages/core/tests/test_suite_reads.py`

```diff
     assert report.splitlines()[7] == "| `plugin/skills/a` | 2 |"
 
 
 # %% a traced run
 
 
-@pytest.mark.skipif(shutil.which("strace") is None, reason="strace is not installed")
+def traced() -> bool:
+    """
+    :return: Whether a tracer follows this process, which keeps it from starting one.
+    """
+    status = TextFile(SystemFile.PROCESS_STATUS.value).read().splitlines()
+    (tracer,) = (line for line in status if line.startswith(TRACER_FIELD))
+    return tracer.removeprefix(TRACER_FIELD).strip() != NO_TRACER
+
+
+@pytest.mark.skipif(
+    shutil.which("strace") is None or traced(),
+    reason="strace is not installed, or this run is traced already",
+)
 def test_a_traced_program_reports_its_status_and_the_files_it_read(repository: Path):
     """
     ``cat README.md`` run in the repository reads ``README.md`` and passes.
     """
     TextFile(repository / "README.md").write("read me\n")
     call = ProgramCall("cat", ("README.md",))
```

## Change 24

Commit message:

Answer the second review of the stack engine

The stack and restack reports are written out from their own fields by
JSONSerializableDataclass instead of hand-written to_json methods; a role
is written as its own fields and its taker's. A stacked pull request's
taker is read through the role, the restack keys its bookkeeping by branch,
DetachedCheckout.of is DetachedCheckout.detaching, and the pull request
listing's state value is state_parameter_value.

Made with AI assistance

File: `packages/git/tests/git/test_worktree.py`

```diff
 
 def test_a_detached_checkout_has_no_branch_to_return_to(fork_checkout: ForkCheckout):
     """
     A checkout already detached has no branch to put it back on.
     """
     fork_checkout.run_git("checkout", "--quiet", "--detach")
-    assert DetachedCheckout.of(fork_checkout.git).branch is None
+    assert DetachedCheckout.detaching(fork_checkout.git).branch is None
 
 
 def test_a_detachment_puts_the_checkout_back_on_its_branch(fork_checkout: ForkCheckout):
     """
     The checkout is off its branch inside the detachment and on it again afterwards.
     """
```

## Change 25

Commit message:

Answer the kickoff review: accurate written_in hint, test texts built from fixture ids

Made with AI assistance

File: `packages/plan/tests/plan/test_deferred_dependencies.py`

```diff
         dependent=WAITING.reference(WaitingPlanItem.WAITING_THERE),
         deferred=DEFERRING.reference(DeferringPlanItem.PARKED),
         deferred_dependencies=PARKED_DEPENDENCIES,
     )
 
     assert pair.text == (
-        "waiting-plan/waiting-there depends on deferring-plan/parked, which is "
-        "deferred and depends on deferring-plan/groundwork, shared-base"
+        f"{WAITING}/{WaitingPlanItem.WAITING_THERE} depends on "
+        f"{DEFERRING}/{DeferringPlanItem.PARKED}, which is deferred and depends on "
+        f"{DEFERRING}/{DeferringPlanItem.GROUNDWORK}, {WaitingPlanItem.SHARED_BASE}"
     )
 
 
 def test_a_pair_whose_deferred_item_depends_on_nothing_says_so():
     """
     A deferred item with no dependencies of its own leaves nothing to depend on instead.
```

## Change 26

Commit message:

Choose a refinement's contradiction with specificity rules

Each way what an entry refines can contradict its catalogue is a
SpecificityRule that declares the entries it applies to, and the
catalogue raises the most applicable one. A refinement cycle outranks
the other contradictions an entry can have with it. Duplicate names
stay a check of their own, run first, since the rules read each entry's
parent by its name.

Made with AI assistance

File: `packages/notes/src/basstler/review_criteria/exceptions.py`

```diff
 
     def suggest_correction(self) -> str:
         return "Name in its refines key an entry the catalogue holds."
 
 
 @dataclass
-class RetirementWithoutParentError(InconsistentCatalogueError):
+class RetirementWithoutParentError(InconsistentRefinementError):
     """
     Raised when an entry retires its parent but refines none.
     """
 
     def error_message(self) -> str:
         return f"The entry {self.entry_name!r} retires an entry without refining one."
```

## Change 27

Commit message:

Make what a push may overwrite one choice, and say what closing the removal means

A push carries one lease, or none: over what the checkout last saw, or over one
named commit of one reference. The session rules and the setup skill say that
closing the pull request removing the merge workflow means no.

Made with AI assistance

File: `packages/git/src/basstler/git/commands.py`

```diff
     The remote to publish to.
     """
     refspec: str
     """
     What to publish, as ``<source>:<destination>``.
     """
-    with_lease: bool = False
-    """
-    Whether published history may be overwritten, and then only if the remote is where
-    this checkout last saw it.
-    """
-    replaced_commit: GitCommit | None = None
+    lease: PushLease | None = None
     """
     The only commit the push may replace or delete at its destination, ``None`` to leave
     that to :attr:`with_lease`.
     """
 
     @property
```

## Change 28

Commit message:

Set deferred and handed-over work aside the same way

A deferred item and every item of a plan handed over are both work not
done for now: a SetAside, as a Deferral or a HandoverRecord, which
Plan.set_aside_of gives for any item. The ranking, the leverage count,
the plan page's actions, review prompts and dimmed cards, and the
index's hidden plans behind one checkbox all read it, so neither kind
needs code of its own.

Made with AI assistance

File: `packages/hub/src/basstler/plan_site/__main__.py`

```diff
         summary = PlanSummary(
             id=plan.id,
             title=plan.title,
             description=plan.description,
             page_url=self.plan_url(source.directory_name),
             counted_items=CountedItem.from_plan(plan),
-            handover_record=plan.handover_record,
+            set_aside=plan.set_aside,
         )
         return PublishedPlan(
             page=page,
             summary=summary,
             dependencies=renderer.dependencies,
             directory_name=source.directory_name,
```

## Change 29

Commit message:

Keep the rest of an address as it is

A port, a revision, an image's digest, a reference or an ordinary parameter
no longer changes how an address is shown, and two addresses joined by a
comma stay two. A suggested command never names another host: where the host
is not certain, the address is left out. Long text without spaces is read in
time that grows with its length.

Made with AI assistance

File: `packages/core/src/basstler/credential_redaction.py`

```diff
 """
 
 USER_BEFORE_HOST_AND_PATH = RegularExpression.sequence(
     RegularExpression.negative_lookbehind(
         piece=CharacterSet.any_except("\"'`=(<,", Separator.WHITESPACE)
     ),
-    USER_NAME,
-    PASSWORD_AFTER_USER_NAME,
     RegularExpression.lookahead(
         piece=RegularExpression.sequence(
             "@",
             CharacterSet.any_except("/:@", Separator.WHITESPACE).one_or_more(),
             ":",
             CharacterClass.NON_WHITESPACE,
```

## Change 30

Commit message:

List a commit's paths through GitCommandRunner, and commit a sample whole

GitCommandRunner.paths_at lists the files of a commit, optionally under
given paths, and replaces the three hand-built `git ls-tree -r --name-only`
calls in commit_tree, remote_branch and check_scope_overlap.

committed_payload takes the sample class and reads both trees from it
(SampleTrees.base_tree and head_tree), so trees of two samples cannot be
mixed; SampleTreeSide spells the tree directory names once.

Made with AI assistance

File: `packages/review-triage/tests/review_triage/conftest.py`

```diff
     """
     for path, text in base.files().items():
         scratch_repository.write(path, text)
     scratch_repository.commit_everything("base")
     base_commit = scratch_repository.git.commit_at("HEAD")
     scratch_repository.run_git("rm", "-r", "--quiet", ".")
-    for path, text in head.files().items():
+    for path, text in sample.head_tree.files().items():
         scratch_repository.write(path, text)
     scratch_repository.commit_everything("head")
     payload = PullRequestSample.PAYLOAD.payload()
     payload["base"]["sha"] = base_commit
     payload["head"]["sha"] = scratch_repository.git.commit_at("HEAD")
     return payload
```