## Change 1

Commit message:

Name what a setting's origin is asked for

krrood check wants a method's parameters given by name.

Made with AI assistance

File: `packages/notes/src/basstler/setup/notes_location_checks.py`

```diff
         return CheckResult(
             status=CheckStatus.INFORMATIONAL,
             detail=f"{shown_value} (from {self.origin_of(resolved, clone=clone)})",
         )
 
     def origin_of(
-        self, resolved: ResolvedPersonalNotesSetting, *, clone: InspectedClone
+        self, *, resolved: ResolvedPersonalNotesSetting, clone: InspectedClone
     ) -> str:
         """
         :param resolved: The setting's value, and the kind of source that named it.
         :param clone: The clone it is in force in.
         :return: That source by name.
         """
```

## Change 2

Commit message:

Keep the item requests and card actions frozen

This reverts 4e6daf81. Unfreezing six value classes so the plan's Item could inherit the difficulty treated the symptom: Item is mutable because it holds the live state the site fills in. The difficulty stays declared on Item and in HasDifficulty until a separate pull request splits that state out of Item and freezes it.

Made with AI assistance

File: `packages/hub/src/basstler/plan_site/cards.py`

```diff
     RECONSIDER = "Reconsider"
     """
     The item is set aside.
     """
 
 
-@dataclass
+@dataclass(frozen=True)
 class ResolveAction(PlanItemAction):
     """Routes a blocked, in-progress, or deferred item to
     ``plan-item-resolve`` - :attr:`PlanItemAction.label` is worded to match
     which of those three it actually is."""
 
     @classproperty
```

## Change 3

Commit message:

Name the post marker after GitHub posts

PostMarker becomes GitHubPostMarker, as the review asked.

Made with AI assistance

File: `packages/github/src/basstler/github/post.py`

```diff
 
     @classproperty
     def marker(cls) -> str:
         """
         The hidden line every post of this kind opens with.
         """
-        return f"{PostMarker.OPENING}{cls.kind}{PostMarker.CLOSING}"
+        return f"{GitHubPostMarker.OPENING}{cls.kind}{GitHubPostMarker.CLOSING}"
 
     @classproperty
     def sections(cls) -> dict[str, PostSection]:
         """
         Each section, by the name of the field holding its text, in rendering order.
 
```

## Change 4

Commit message:

Wait for every setup check where somebody runs setup themselves

Only a session start gives up on a check after 20 s, as the session waits for it.
Setup and its check stop a git command only when its remote falls silent.

Made with AI assistance

File: `packages/notes/src/basstler/setup/inspection.py`

```diff
     @classmethod
     def from_answer(
         cls,
         *,
         check: SetupCheck,
         answer: Future[CheckResult],
-        time_limit_seconds: float,
+        time_limit_seconds: float | None,
     ) -> tuple[SetupFinding, ...]:
         """
         :param check: The check that ran.
         :param answer: Its answer, not done where it hung.
         :param time_limit_seconds: How long it was waited for.
         :return: What it found, of the clone and then of other repositories, or why it
```

## Change 5

Commit message:

Test the dependencies check in the notes suite's own environment

The suite installs its own distribution, not basstler, so the set up clone's
package is that distribution.

Made with AI assistance

File: `packages/notes/tests/setup/test_checks.py`

```diff
 from basstler_testing.constants.paths import DatasetLocation
 
 # %% a set up clone
 
 
 @pytest.fixture
-def clone(tmp_path: Path) -> InspectedClone:
+def clone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> InspectedClone:
     """
     :return: A clone every check answered here finds set up, for a test to break one
         thing of.
     """
     plugin_directory = tmp_path / "plugin"
     shutil.copytree(
```

## Change 6

Commit message:

Leave deferred items out of a whole plan's readiness

A plan is ready once every item it has not deferred is, and is deferred
only when every item it holds is deferred and none ever landed. The
deferred-dependency report names a dependent of a whole plan only once
that plan is deferred.

Made with AI assistance

File: `packages/plan/src/basstler/plan/deferred_dependencies.py`

```diff
         return [
             DeferredDependency.from_deferred_item(
                 DependencyReference.from_text(dependent), item, self.plan
             )
             for item in self.plan.items
             if item.is_deferred
-            for reference in (
-                ItemReference(item_identifier=item.identifier, plan_id=self.plan.id),
-                PlanReference(plan_id=self.plan.id),
-            )
+            for reference in self.references_waiting_on(item)
             for dependent in self.plan_directory.items_naming(reference.text)
         ]
 
     @property
     def text(self) -> str:
         """
```

## Change 7

Commit message:

Test that an install ending with an error counts as failed

The stand-in that answers the installs in most tests decides itself whether they
succeeded, so nothing checked the exit status of a real program. A program that
fails now does.

What a run printed is read when it is interrupted, so naming an install only
after it ended fails the test, and waiting for the second install has a limit.

Made with AI assistance

File: `packages/core/tests/test_affected_tests.py`

```diff
     with pytest.raises(KeyboardInterrupt):
         run.failed_suites(suites=run.suites)
     return run
 
 
 def test_an_interrupt_ends_the_running_install_and_starts_no_other(
-    interrupted_run: InterruptedRun,
+    interruption: Interruption,
 ):
     """
     The second install never writes that it ended, and no third one starts.
     """
     first, second = (suite.distribution for suite in interrupted_run.suites[:2])
 
```

## Change 8

Commit message:

Leave drafts out of the overview

File: `packages/reviews/src/basstler/reviews/overview.py`

```diff
     @property
     def waiting(self) -> list[PullRequest]:
         """
         The pull requests that wait for a review.
         """
-        return [it for it in self.pull_requests if not it.is_approved]
+        return [
+            it for it in self.pull_requests if not (it.is_approved or it.is_draft)
+        ]
```

## Change 9

Commit message:

Answer the review of the upstream review mirror

- Rename WebPage to HasWebUrl (page_url to web_url): a comment is reachable
  at an address, not a page of its own
- Add IssueReference as the base of PullRequestReference; StickyComment holds
  the issue or pull request it is on instead of a repository and a number
- The mirror's refresh, run start and target take a PullRequestReference and a
  Branch; the target is a numbered pull request or a branch's open one
- Refresh start allowance and poll interval are timedeltas
- A check run annotation's file is a Path and its level an AnnotationLevel
- Rename FailedJobReader to JobOutputReader: it reads any job's output

Made with AI assistance

File: `packages/github/src/basstler/github/rest_models.py`

```diff
 
     start_line: int
     """
     The first line of the file it flags.
     """
 
-    annotation_level: str
+    annotation_level: AnnotationLevel
     """
     How severe it is: ``notice``, ``warning`` or ``failure``.
     """
 
     message: str
     """
```

## Change 10

Commit message:

Read only the checkout option of the record's command in its workflow test

The run's number is an expression there, which no integer option parses.

Made with AI assistance

File: `packages/github/tests/github/test_main_failure.py`

```diff
     (command,) = (
         step.command
         for step in job.steps
         if step.command and main_failure.__name__ in step.command
     )
     words = shlex.split(command)
-    _, bound, _ = main_failure.app.parse_args(
-        words[words.index(main_failure.__name__) + 1 :]
-    )
 
     assert (
         checkout.inputs["ref"],
         checkout.inputs["fetch-depth"],
         bound.arguments["workspace"],
     ) == (
```

## Change 11

Commit message:

Give Plan and Item a common base, and list an experiment's questions

Plan and Item now share PlannedWork; a Dependency is the role either
plays for the item whose depends_on entry names it, replacing the
DependencyTarget base. Plan.repository_of and ItemDependency.repository
return a Repository. experiment: lists the questions an experiment is
to answer instead of true, and the plan page shows them on its label.

Made with AI assistance

File: `packages/plan/tests/plan/test_validation.py`

```diff
 @pytest.mark.parametrize("key", [ManifestKey.EXPERIMENT, ManifestKey.VERDICT])
 def test_validation_rejects_an_item_mark_that_is_no_boolean(key: ManifestKey):
     with pytest.raises(PlanValidationError) as error:
         PlanValidator(
             minimal_plan(items=[manifest_item("a", **{key.key: "yes"})])
         ).validate()
-    assert error.value.problems == [UnknownManifestValue(key, "yes", "a")]
+    assert error.value.problems == [
+        UnknownManifestValue(ManifestKey.VERDICT, "yes", "a")
+    ]
+
 
 
 def test_validation_rejects_a_plan_experiment_mark_that_is_no_boolean():
     with pytest.raises(PlanValidationError) as error:
         PlanValidator(minimal_plan(**{ManifestKey.EXPERIMENT.key: "yes"})).validate()
     assert error.value.problems == [
```

## Change 12

Commit message:

Leave a service being moved to the session that is moving it

The release is recorded before the restart again and taken back only where the restart is refused, so a session starting meanwhile makes no second move. A move another session finished first leaves no empty row.

Made with AI assistance

File: `packages/hub/src/basstler/plan_site/user_service.py`

```diff
             raise UserServiceInstallError(f"{self.controller} is not on PATH")
         replace(self, release=None).write_definition()
         for step in self.starting_steps():
             answer = step.run()
             if answer.returncode != 0:
                 raise UserServiceInstallError((answer.stderr or answer.stdout).strip())
-        self.write_definition()
 
 
 # %% the unit
 
 
 class SystemctlWord(StrEnum):
```

## Change 13

Commit message:

Drop balancing the shards by recorded durations

It gave no measured speed-up: the runners' speed differs more than the split
did. Its two records would need refreshing by hand.

Made with AI assistance

File: `packages/basstler/tests/test_tests_workflow.py`

```diff
     """
     The release waits for a run of everything, so no filter narrows a push.
     """
     push = TESTS.trigger(TriggerEvent.PUSH)
 
     assert (push.branches, push.paths) == (frozenset({"main"}), frozenset())
-
-
-# %% shares balanced by the seconds each test took
-
-
-@pytest.mark.parametrize(
-    "fragment", balancing_fragments(RepositoryLocation.LINUX_TEST_DURATIONS)
-)
-def test_a_shard_balances_by_this_runners_durations_and_records_its_own(fragment):
-    """
-    Each test goes to the shard that so far takes the least time, by what it took on
-    runners of this operating system.
-    """
-    assert fragment in shard_script()
-
-
-def test_a_shard_keeps_the_durations_it_recorded_whether_its_tests_passed_or_not():
-    upload = durations_upload(LINUX_TESTS.jobs[JobKey.SHARD])
-
-    assert (upload.condition, upload.inputs["path"]) == (ALWAYS, DURATIONS_RECORD)
 
```

## Change 14

Commit message:

Answer the review of the Windows local site: a program call, shared fields, an account

The command a service runs and each call of systemctl or schtasks is a
ProgramCall, a program with its arguments, declared in basstler-core for the other
subprocess calls to follow. A service's starting steps are a tuple of them.

The command and the release that the service and the logon task's record both
held are declared once: HasCommand, HasRelease, and ServedCommand, which both
inherit.

The account a logon task runs as is a WindowsAccount of a domain and a user name.

The README says basstler needs no Docker on a Windows computer.

Made with AI assistance

File: `packages/hub/src/basstler/plan_site/logon_task.py`

```diff
         """
         :return: The task of the account *environment* names, kept in the user's own
             configuration directory.
         """
         return cls(
             command,
-            UserDirectoryVariable.CONFIGURATION_HOME.directory(environment)
-            / LogonTaskLocation.DIRECTORY,
-            f"{environment[OperatingSystemVariable.WINDOWS_USER_DOMAIN]}\\"
-            f"{environment[OperatingSystemVariable.WINDOWS_USER_NAME]}",
+            cls.user_directory(environment),
+            WindowsAccount.from_environment(environment),
             release=release,
         )
 
     @classmethod
     def installed_for_current_user(
         cls, environment: Mapping[str, str] = os.environ
```

## Change 15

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

## Change 16

Commit message:

Drop balancing the shards by recorded durations

It gave no measured speed-up: the runners' speed differs more than the split
did. Its two records would need refreshing by hand.

Made with AI assistance

File: `test_support/basstler_testing/suite_shard.py`

```diff
 
     COUNT = "--shard-count"
     """
     How many shards the suite is split into.
     """
 
-    DURATIONS = "--shard-durations"
-    """
-    A record of the seconds each test took, which the shards split the suite by so each
-    takes about as long.
-    """
-
-    RECORD_DURATIONS = "--record-test-durations"
-    """
-    A record to add the seconds each test this run ran took to.
-    """
-
 
 # %% the shard
 
 
 @dataclass(frozen=True)
 class SuiteShard:
```

## Change 17

Commit message:

Follow the new name of the branch reader, which the git package renamed

File: `packages/stack/src/basstler/stack/restack.py`

```diff
     def restack(self) -> None:
         """
         Move every branch onto its parent.
         """
-        for branch in self.git.list_branches():
+        for branch in self.git.read_local_branches():
             self.move(branch=branch)
```

## Change 18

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

## Change 19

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

## Change 20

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
 The user name before a password, empty when there is none.
 """
 
 PASSWORD_AFTER_USER_NAME = RegularExpression.sequence(
     ":",
     RegularExpression.negative_lookahead(piece="//"),
-    CharacterClass.NON_WHITESPACE.one_or_more(),
 )
 """
 A password of any characters, up to the last place in the word the rest lets it end.
 """
 
 USER_BEFORE_HOST_AND_PATH = RegularExpression.sequence(
```

## Change 21

Commit message:

Declare an item's difficulty once, for the plan's Item too

HasDifficulty and HasSourcesToAdd become krrood parameter mixins, which are not frozen, so the plan's Item inherits the difficulty instead of declaring it again. The record and update requests and the card's actions are no longer frozen dataclasses: nothing hashes them or assigns to them.

Made with AI assistance

File: `packages/plan/src/basstler/plan/structure.py`

```diff
 
     session: str | None = None
     """
     A link to the session that produced this item, if any.
     """
 
-    difficulty: ItemDifficulty | None = None
-    """
-    How hard the item is to carry out, or ``None`` when it was never judged.
-    """
-
     kind: WorkKind | None = None
     """
     What the item does to the code, or ``None`` when the manifest does not say.
     """
 
     focus: list[str] = field(default_factory=list)
```

## Change 22

Commit message:

Follow a pointer only to a network address or a remote of the clone

A pointer names a repository by its network address or by a remote of the clone. A
path belongs in a person's own git config or variable, where it is taken as before.

Made with AI assistance

File: `packages/basstler/tests/hooks/test_saves_to_the_named_notes.py`

```diff
 
     result = project.run(script_name=PluginLocation.SESSION_START_SCRIPT.name)
 
     assert summary_value(result.stdout, SummaryLine.PERSONAL_NOTES) == summary_message(
         SummaryMessage.NOTES_NOT_REACHED
     )
-    assert str(project.repository.notes_remote_path) in result.stdout
+    assert notes_address in result.stdout
     assert (
         summary_message(
             SummaryMessage.NOTES_REPOSITORY_SECOND_POINTER,
             str(project.repository.notes_remote_path),
         )
         not in result.stdout
```

## Change 23

Commit message:

Set deferred and handed-over work aside the same way

A deferred item and every item of a plan handed over are both work not
done for now: a SetAside, as a Deferral or a HandoverRecord, which
Plan.set_aside_of gives for any item. The ranking, the leverage count,
the plan page's actions, review prompts and dimmed cards, and the
index's hidden plans behind one checkbox all read it, so neither kind
needs code of its own.

Made with AI assistance

File: `packages/hub/tests/plan_site/test_hub_page.py`

```diff
     """
     kept = summary(done=1, total=4)
     handed_over = dataclasses.replace(
         summary(done=0, total=3),
         id="plan-b",
         title="Plan B",
-        handover_record=HandoverRecord(receiver_login="receiver"),
+        set_aside=HandoverRecord(receiver_login="receiver"),
     )
     repository = RepositorySummary.over_plans(
         "owner/repo", "https://example.org/owner/repo/", [kept, handed_over], []
     )
     return repository, kept, handed_over
 
```

## Change 24

Commit message:

Hold the whole session start to one deadline

The deadline now covers the local steps as well as the checks: a local
step still running at it ends the run, and it and the steps not yet
started are reported not checked, so a hanging step can no longer hold
the hook.

Made with AI assistance

File: `packages/core/src/basstler/playbook/session_start.py`

```diff
     def row(self, checks_deadline_seconds: float) -> SummaryRow:
         """
         :param checks_deadline_seconds: How long the checks were waited for.
         :return: The step's row: its report, or why its subject was not checked.
         """
         if not self.answer.done():
-            return SummaryRow.from_lateness(
-                self.step.summary_label, checks_deadline_seconds
-            )
+            return SummaryRow.from_lateness(self.step.summary_label, deadline_seconds)
         error = self.answer.exception()
         if error is not None:
             return SummaryRow.from_failure(self.step.summary_label, error)
         return SummaryRow(self.step.summary_label, self.answer.result().line)
 
 
```

## Change 25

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

## Change 26

Commit message:

Check only the staged lines again, and name the suite of checkers

Following review: a commit is no longer blocked on a hand-written pattern
it does not touch, so the whole-file option is removed and every checker
checks only the lines the staged change adds or changes. Run without
paths, the check still reads the staged files.

CodeRulesCheck is renamed CheckerSuite, so it no longer reads like
CodeRuleChecker. The check's help says that paths pick the files and
--all-lines the lines. The test helper runs git through GitCommandRunner.

Made with AI assistance

File: `packages/rules/tests/code_rules/test_checker.py`

```diff
 
     violations = check.violations([repository / "moved.py"])
 
     assert violations == []
 
 
-def test_a_whole_file_checker_reports_code_the_staged_change_leaves_alone(tmp_path):
-    """
-    Moving a module with a pattern written as text still reports the pattern, as the
-    pattern check reads every line of each file it is given.
-    """
-    CommittedFile(PatternSnippet.HAND_WRITTEN).commit_into(tmp_path)
-    subprocess.run(["git", "mv", "module.py", "moved.py"], cwd=tmp_path, check=True)
-    path = tmp_path / "moved.py"
-    checker = HandWrittenPatternChecker()
-    check = CodeRulesCheck((checker,), StagedLines(GitCommandRunner(tmp_path)))
-
-    violations = check.violations([path])
-
-    assert violations == list(checker.violations(path))
-
-
 # %% the kind of file each checker reads
 
 
 @dataclass(frozen=True)
 class EveryFileReportingChecker(CodeRuleChecker):
     """
```

## Change 27

Commit message:

Read the owner's words as typed posted words

The owner is a GitHubAccount compared in any letter case, the words carry their
author and a datetime, and whether a session wrote them is asked of the words
themselves. The reader reads reviews and comments of one pull request over REST,
so the pull request is named once. Tests build payloads with RestReview and
PostedIssueComment, and pin that a Claude Code link in the owner's own sentence
drops it.

Made with AI assistance

File: `packages/notes/tests/review_comments/test_owner_words.py`

```diff
 def test_a_comment_the_owner_wrote_is_an_owner_word():
     words = reader([], [comment(OWNER, "opus medium")], PULL_REQUEST).read(PULL_REQUEST)
 
     assert words == [
         OwnerWord(
             PULL_REQUEST,
-            OwnerWordSource.PULL_REQUEST_COMMENT,
+            PullRequestWordsSource.PULL_REQUEST_COMMENT,
+            OWNER,
             "opus medium",
             WRITTEN_AT,
         )
     ]
 
 
```

## Change 28

Commit message:

Answer the review of the upstream review mirror

- Rename WebPage to HasWebUrl (page_url to web_url): a comment is reachable
  at an address, not a page of its own
- Add IssueReference as the base of PullRequestReference; StickyComment holds
  the issue or pull request it is on instead of a repository and a number
- The mirror's refresh, run start and target take a PullRequestReference and a
  Branch; the target is a numbered pull request or a branch's open one
- Refresh start allowance and poll interval are timedeltas
- A check run annotation's file is a Path and its level an AnnotationLevel
- Rename FailedJobReader to JobOutputReader: it reads any job's output

Made with AI assistance

File: `packages/reviews/tests/upstream_reviews/test_mirror.py`

```diff
         ]
     )
 
 
 def failed_jobs() -> ReplayingFailedJobReader:
     """:return: Jobs whose logs this credential may read."""
-    return ReplayingFailedJobReader(
+    return ReplayingJobOutputReader(
         logs={failing_job_identifier(): RecordedJobLog.FAILED_JOB.load()}
     )
 
 
 def publication(
     github: RecordedGitHubClient, upstream: ReplayingClient
```

## Change 29

Commit message:

Say in the summary that nothing was pushed

File: `packages/notes/src/basstler/personal_notes/save_report.py`

```diff
     def render(self) -> str:
         if self.is_unchanged:
-            return "The notes are saved."
+            return "The notes had no changes, so nothing was pushed."
         return f"The notes are saved as {self.commit.abbreviated}."
```

## Change 30

Commit message:

Test that a suite whose tests a shard did not all run is reported lost

Made with AI assistance

File: `packages/core/tests/test_suite_reads.py`

```diff
         "packages/hub/tests/test_a.py",
         "plugin/skills/a/SKILL.md",
         "plugin/skills/a/reference.md",
         "AGENTS.md",
     )
 
-    report = reads.record_of(PurePosixPath("packages/hub/tests")).report(
-        (PurePosixPath("packages/hub"),)
-    )
+    report = reads.record_of(
+        PurePosixPath("packages/hub/tests"), ran_every_test=True
+    ).report((PurePosixPath("packages/hub"),))
 
     assert (
         report.splitlines()[2],
         [line for line in report.splitlines() if line.startswith("| `")],
     ) == (
         "4 repository paths, 3 of them outside the suite's own areas.",
```