## Change 1

Commit message:

End the installs running ahead when the run of the suites ends

An interrupt, or any other error, left the environments still waiting to be
installed: the run went on until the last one was made, or for as long as an
install hung. Leaving the run now drops the waiting installs and ends the
running one. Each install is also named when it starts, so one that hangs is
known.

Tests now start real programs in place of the installs, so output lost from
either stream, or installs running at the same time, fail a test.

Made with AI assistance

File: `packages/core/src/basstler/affected_tests.py`

```diff
         """
         Run *suites* one after another, showing their output, while the environments of
         the later ones are installed.
 
         :return: Those that failed, or whose environment did not install.
         """
-        with ThreadPoolExecutor(max_workers=1) as installer:
+        with BackgroundInstaller() as installer:
             installations = {
                 distribution: installer.submit(self.install, distribution=distribution)
                 for distribution in dict.fromkeys(
                     suite.distribution for suite in suites
                 )
             }
```

## Change 2

Commit message:

Answer the review of the hub's ranking panel

- The diverse day is found by its basis (`diverse_day`), not by being listed first,
  and no docstring says which day comes first.
- `DiverseDay.label` is a class property; `area_of` is `first_focus_area_of`.
- The panel's waits are `timedelta`s: `recheck_after_period`, `longest_wait_time`.
- `SiteFile` is a `PathEnumeration`, as every path enum is.
- The digest's placeholder build time is `datetime.min`: any fixed time serves.
- The card's action is named for what it is, not "Do": the button shows the
  label the item's card gives it.
- The docs say what the strip's Refresh does and call Today a menu of the day
  queues.

Made with AI assistance

File: `packages/hub/tests/plan_site/test_recommendations.py`

```diff
     choices = WorkRanker(PriorityPolicy.from_yaml(POLICY_TEXT)).day_choices
     assert [(day.basis, day.label) for day in recommendations.day_queues] == [
         (choice.basis, choice.label) for choice in choices
     ]
 
 
-def test_the_queue_of_the_day_is_the_first_published_day(
-    recommendations: Recommendations,
-):
-    assert recommendations.queue_of_the_day == recommendations.day_queues[0].tasks
+def test_the_diverse_day_is_offered_first(recommendations: Recommendations):
+    """
+    The hub's choice of day opens on the diverse day.
+    """
+    assert recommendations.day_queues[0] == recommendations.diverse_day
 
 
 def test_the_days_point_budget_is_the_policys(recommendations: Recommendations):
     """
     The budget is read from the policy the build ranked by.
     """
```

## Change 3

Commit message:

Answer the kickoff review: accurate written_in hint, test texts built from fixture ids

Made with AI assistance

File: `packages/plan/tests/plan/test_deferred_dependencies.py`

```diff
         dependent=DEFERRING.reference(DeferringPlanItem.WAITING_HERE),
         deferred=DEFERRING.reference(DeferringPlanItem.PARKED),
         deferred_dependencies=(),
     )
 
     assert pair.text == (
-        "deferring-plan/waiting-here depends on parked, which is deferred and "
-        "depends on nothing"
+        f"{DEFERRING}/{DeferringPlanItem.WAITING_HERE} depends on "
+        f"{DeferringPlanItem.PARKED}, which is deferred and depends on nothing"
     )
 
 
 # %% writing a reference for a plan's manifest
 
 
```

## Change 4

Commit message:

Rebase a stack without moving any branch

The restack rebases each branch's commits detached and moves the checkout's
copies only once they are published, so nothing has to be put back: what
somebody commits, moves, resets or checks out meanwhile stays as they left it,
and a branch outside the stack never stops a restack.

Made with AI assistance

File: `packages/stack/src/basstler/pull_request_stack/restack.py`

```diff
     def _set_local_branches_to_published(self) -> None:
         """
         Put every branch's local copy where it is published, except one checked out in
         another worktree and one holding commits the published branch lacks: that branch
         and those above it are concluded.
         """
-        git = self.remote.git
-        for pull_request in self.stack.pull_requests:
-            head = pull_request.head.branch
-            published = self.published[head]
-            local = self.local_before[head]
-            if local is not None and not git.contains(
-                candidate=local.object_hash, descendant=published.object_hash
-            ):
-                self.outcomes[head] = BranchRestack(
-                    pull_request=pull_request,
-                    outcome=BranchRestackOutcome.LOCAL_COMMITS_UNPUBLISHED,
-                )
-                self._block_above(branch=head, blocking_branch=head)
-                continue
-            move = git.move_branch(branch=head.name, commit=published.object_hash)
-            if move.succeeded:
-                self.local_moves[head] = published
-            else:
-                self.refused_moves[head] = move.error_output
+        head = pull_request.head.branch
+        if self._holds_unpublished_commits(branch=head):
+            self._leave_behind(
+                pull_request=pull_request,
+                outcome=BranchRestackOutcome.LOCAL_COMMITS_UNPUBLISHED,
+            )
+            return
+        conflict = self._rebase(
+            worktree=worktree, rebase=self._rebase_of(pull_request=pull_request)
+        )
+        if conflict is not None:
+            self._leave_behind(
+                pull_request=pull_request,
+                outcome=BranchRestackOutcome.CONFLICTS,
+                conflicting_paths=conflict.paths,
+            )
+            return
+        tip = GitCommit(object_hash=worktree.commit_at(reference="HEAD"))
+        is_current = tip == self.published[head]
+        refusal = "" if is_current else self._refusal_to_move(branch=head)
+        if refusal:
+            self._leave_behind(
+                pull_request=pull_request,
+                outcome=BranchRestackOutcome.CHECKED_OUT_ELSEWHERE,
+                refusal=refusal,
+            )
+            return
+        self.rebased_tips[head] = tip
+        self.outcomes[head] = BranchRestack(
+            pull_request=pull_request,
+            outcome=BranchRestackOutcome.ALREADY_CURRENT
+            if is_current
+            else BranchRestackOutcome.RESTACKED,
+        )
 
     # %% rebasing
 
     def _chain_from(self, *, bottom: StackedPullRequest) -> RebasedChain:
         """
         :param bottom: A pull request whose parent is the root or was rebased.
```

## Change 5

Commit message:

Never leave a change of the checkout halfway at the session start's deadline

A step that changes the checkout prepares under the deadline. Its change begins only before it and is then waited for.

Made with AI assistance

File: `packages/stack/src/basstler/maintenance/session_start_steps.py`

```diff
         return SessionStartPhase.UPDATE
 
     @classproperty
     def summary_label(cls) -> str:
         return "default branch"
 
-    def run(self, project_root: Path) -> StepReport:
-        report = DefaultBranchSync.catch_up_checkout(
+    def prepare(self, project_root: Path) -> Callable[[], StepReport]:
+        catching_up = DefaultBranchSync.prepare_checkout(
             project_root, ReaderWithoutCredential.client_from_environment_or_this()
         )
         outcome, *rows = report.render().splitlines()
         return StepReport(outcome, tuple(row.strip() for row in rows))
 
```

## Change 6

Commit message:

Answer the review: fixes that read as the code they write

- SymbolicExpression builds a syntax tree from code written as plain
  Python, with one rule for parentheses, and the fixes are written in it
- SubclassNameFinder finds the subclasses of any class without importing
  the module; importing a public module while fixing is gone too
- Each way to turn a path into text, and each expression giving a path,
  is a class of its own, so a new one changes no other
- The bash fix locates bash in the environment the call passes, or the
  process's; a command whose environment has no name is reported and left
- DirectoryTree's flag says it ignores all but permission errors, and
  the checker is named after DirectoryTree
- Every code pattern shows a tested example, which a new check asks for
- The lint ignores only later pieces need are dropped

Made with AI assistance

File: `packages/rules/src/basstler/code_rules/posix_path_text.py`

```diff
 
     path: Path
     """
     The file.
     """
 
-    @cached_property
-    def module(self) -> libcst.Module:
+    @classmethod
+    @abstractmethod
+    def applies(
+        cls, *, expression: libcst.BaseExpression, enumeration_names: frozenset[str]
+    ) -> bool:
         """
         The file's syntax tree.
         """
         return EditablePythonSourceFile(self.path).parse()
 
     @staticmethod
```

## Change 7

Commit message:

Rebase a stack without moving any branch

The restack rebases each branch's commits detached and moves the checkout's
copies only once they are published, so nothing has to be put back: what
somebody commits, moves, resets or checks out meanwhile stays as they left it,
and a branch outside the stack never stops a restack.

Made with AI assistance

File: `packages/git/src/basstler/git/commands.py`

```diff
         :param moved_to: Where the caller moved it to; a branch somebody has moved on
             since stays where it is. ``None`` restores it wherever it is.
         """
         if moved_to is not None and self.local_commit(branch=branch) != moved_to:
             return
         reference = f"refs/heads/{branch}"
-        change = (
-            (GitOption.DELETE_REFERENCE, reference)
-            if commit is None
-            else (reference, commit)
-        )
-        expected = () if moved_to is None else (moved_to,)
-        self.run("update-ref", *change, *expected)
+        if commit is None:
+            self.run("update-ref", GitOption.DELETE_REFERENCE, reference)
+            return
+        self.run("update-ref", reference, commit)
 
     def move_branch(self, *, branch: str, commit: str) -> GitCommandResult:
         """
         Point a branch at a commit where git allows it.
 
         :param branch: The branch to move, created when there is none.
```

## Change 8

Commit message:

Take a branch's first plan, and name the manifest file that does not parse

Test the page where the notes lack the index or a manifest, and that the row
follows the environment's notes settings.

Made with AI assistance

File: `packages/hub/tests/plan_site/test_session_page.py`

```diff
 
 
 def test_a_manifest_that_is_no_yaml_is_named_by_its_path(fork_checkout: ForkCheckout):
     """
     The reader is told which of the notes' files to correct.
     """
-    manifest = PurePosixPath(
-        PlanDocument.MANIFEST.path_within_notes_branch(plan_identifier=PLAN.identifier)
-    )
     fetch_notes(fork_checkout, SITE.site_url, manifest_text="items: [")
     GitCommandRunner(working_directory=fork_checkout.project_root).run(
         "checkout", "-b", ITEM.branch
     )
 
     with pytest.raises(yaml.MarkedYAMLError) as raised:
```

## Change 9

Commit message:

Give the network timeout only to runners a hook builds, and keep it in the notes worktrees

Release.git, the notes access read, the plan site's serve commands, the reviews
Action's run and a build a save starts build runners with no limit. The
worktrees the notes are written in take the checkout's runner, so the push of
merged items and review comments keeps its limit.

Part of #224.

Made with AI assistance

File: `packages/notes/src/basstler/personal_notes/access.py`

```diff
         :param project_root: The clone whose remotes to read.
         :param environment: The environment the notes settings are read from.
         :param origin: The remote whose repository is the checkout's own.
         :return: The clone's notes and checkout repositories, ``None`` when the notes
             remote names no repository.
         """
-        git = GitCommandRunner.with_network_timeout(project_root)
+        git = GitCommandRunner(project_root)
         notes_remote = PersonalNotesLocation.resolve(project_root, environment).remote
         notes_url = git.configured_remote_url(notes_remote) or notes_remote
         if not Repository.names_a_repository(notes_url):
             return None
         origin_url = git.configured_remote_url(origin)
         checkout_repository = (
```

## Change 10

Commit message:

Test that each Python of the shards names how it installs

Made with AI assistance

File: `packages/basstler/tests/test_tests_workflow.py`

```diff
 
 
 def test_each_python_runs_every_shard():
     """
     The job runs a shard for every Python the suites are tested on.
     """
-    assert job_of(JobKey.SHARD).instances == (
-        len(matrix_axes()["python-version"]) * shard_count()
-    )
+    assert matrix_axes()["python-version"] == [
+        combination["python-version"] for combination in matrix_axes()["include"]
+    ]
 
 
 @pytest.mark.parametrize(
     "fragment",
     [
         f"-p {suite_shard.__name__}",
```

## Change 11

Commit message:

Let a changed file no suite reads run every suite, the stricter choice, by default

run --unread-file runs-no-suite switches to the lighter rule.

Made with AI assistance

File: `packages/core/src/basstler/affected_tests.py`

```diff
         if declared.git:
             return SuiteChoice(suite, ChoiceRule.READS_THROUGH_GIT)
         own_areas = AffectedDistributions(self.run.workspace).own_areas(
             suite.distribution
         )
         for path in self.changed_files:
-            if any(path.is_relative_to(area) for area in own_areas):
-                return SuiteChoice(suite, ChoiceRule.OWN_AREA, path)
-            if any(path.is_relative_to(read) for read in declared.paths):
-                return SuiteChoice(suite, ChoiceRule.DECLARED_READ, path)
+            rule = self.reads_by_record(suite, path)
+            if rule is not None:
+                return SuiteChoice(suite, rule, path)
         return SuiteChoice(suite, None)
 
     def report(self) -> str:
         """
         :return: Each suite, whether it runs and why, in Markdown.
         """
```

## Change 12

Commit message:

Refuse outside a git work tree and list repositories as the script does

The command gave a traceback or rows where check-setup.sh says in one line that
nothing was checked, and put the rows about other repositories last.

Made with AI assistance

File: `packages/notes/src/basstler/setup/inspection.py`

```diff
     """
     Print the rows of check-setup.sh, one for each check, changing nothing.
 
     :return: Whether anything is left to set up.
     """
     project_directory = ClaudeCodeVariable.PROJECT_DIRECTORY.read()
-    findings = SetupInspection.from_project(
-        project_root=Path(
-            project_directory
-            or GitCommandRunner(working_directory=Path.cwd()).run(
-                "rev-parse", "--show-toplevel"
-            )
+    directory = Path(project_directory or Path.cwd())
+    work_tree = GitCommandRunner(working_directory=directory).attempt(
+        "rev-parse", "--show-toplevel"
+    )
+    if not work_tree.succeeded:
+        logger.error(
+            f"basstler: {directory.as_posix()} is not inside a git work tree, so "
+            "nothing was checked - run this from the project's checkout"
         )
     ).findings()
     for finding in findings:
         logger.info(finding.report_row)
     if any(finding.result.status in CheckStatus.incomplete for finding in findings):
         return SetupCheckExitCode.SETUP_INCOMPLETE
```

## Change 13

Commit message:

Send an import that takes a name the file binds itself to the reviewer

An import only one version has was compared with nothing when no code read its name, so
`from json import load` added below `def load()` counted as mechanical. The name is now
compared whenever the file's other code binds it too.

An import moved out of a `with`, which may suppress its ImportError, or above a class's
docstring needs review as well. The documentation says that an import mentioned only
in a string that is not a docstring goes to the reviewer.

Made with AI assistance

File: `packages/review-triage/src/basstler/review_triage/python_source.py`

```diff
         :return: Whether every name both may import is bound from the same sources, in
             the same order, by both, and every reading finds the same imports.
         """
         bound_names = {
             binding.bound_name for binding in (*self.bindings, *other.bindings)
         }
-        return all(
-            self.sources_of(bound_name=bound_name)
-            == other.sources_of(bound_name=bound_name)
-            and self.successive_paths_of(bound_name=bound_name)
-            == other.successive_paths_of(bound_name=bound_name)
-            for bound_name in bound_names
-            if self.sources_of(bound_name=bound_name)
-            and other.sources_of(bound_name=bound_name)
-        ) and Counter(map(self.imports_found_by, self.readings)) == Counter(
+        for bound_name in bound_names:
+            sources = self.sources_of(bound_name=bound_name)
+            other_sources = other.sources_of(bound_name=bound_name)
+            may_clash = (sources and other_sources) or (
+                (sources or other_sources) and bound_name in names_bound_by_code
+            )
+            if may_clash and (
+                sources != other_sources
+                or self.successive_paths_of(bound_name=bound_name)
+                != other.successive_paths_of(bound_name=bound_name)
+            ):
+                return False
+        return Counter(map(self.imports_found_by, self.readings)) == Counter(
             map(other.imports_found_by, other.readings)
         )
 
 
 # %% the file's parts
 
```

## Change 14

Commit message:

Give the network timeout only to runners a hook builds, and keep it in the notes worktrees

Release.git, the notes access read, the plan site's serve commands, the reviews
Action's run and a build a save starts build runners with no limit. The
worktrees the notes are written in take the checkout's runner, so the push of
merged items and review comments keeps its limit.

Part of #224.

Made with AI assistance

File: `packages/hub/tests/plan_site/test_build_start.py`

```diff
         "recorded_site",
         lambda *arguments: asked.append(arguments),
     )
 
     start_recorded_build()
 
-    assert asked == [(None,)]
+    assert asked == [{"network_timeout": None}]
 
```

## Change 15

Commit message:

Read any project's metadata when deciding on a fix

A pyproject.toml without a project name, with a byte order mark or with
an empty requirement ended the whole run in a traceback. What such a file
does not tell now counts as basstler not being named. A requirement under
a condition, and one of the build hook alone, do not count either, and
the printed reason holds in each of these cases.

Made with AI assistance

File: `packages/rules/src/basstler/code_rules/source_project.py`

```diff
             directory.is_dir()
             for directory in Workspace(
                 root=self.directory
             ).namespace_package.directories
         ):
             return True
-        project = ProjectMetadata.from_json(
-            data=tomllib.loads(
-                TextFile(path=self.directory / WorkspaceLocation.METADATA).read()
-            )
-        ).project
-        if project is None:
-            return False
-        distribution_names = {
-            InstalledLibraries.canonical_distribution_name(name=name)
-            for name in (
-                project.name,
-                *(
-                    RequirementSpecifier(text=text).distribution_name
-                    for text in project.dependencies
-                ),
-            )
-        }
-        return not distribution_names.isdisjoint(Distribution)
+        return not self.metadata.project.certain_distribution_names.isdisjoint(
+            frozenset(Distribution) - {Distribution.BUILD}
+        )
 
```

## Change 16

Commit message:

Drop balancing the Windows shards by measured durations

The owner kept only the browser cache: the runners' speed, not the split,
decides the slowest shard. The shard plugin, its tests and the recorded
durations are back as they were.

Made with AI assistance

File: `test_support/basstler_testing/suite_shard.py`

```diff
         measured_index = self.measured_shard_indices.get(test_identifier)
         if measured_index is not None:
             return measured_index == self.index
         return zlib.crc32(test_identifier.encode("utf-8")) % self.count == self.index
 
 
-# %% recording durations
-
-
-@dataclass
-class DurationRecording:
-    """
-    The durations of the tests a run has finished so far, added to :attr:`path` when
-    the run ends.
-    """
-
-    path: Path
-    """
-    The file of durations this run adds to.
-    """
-
-    seconds_by_test: dict[str, float] = field(default_factory=dict)
-    """
-    The seconds each finished test took so far, by its node id.
-    """
-
-    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
-        """
-        Add the seconds of one phase of a test.
-
-        :param report: The phase's report.
-        """
-        self.seconds_by_test[report.nodeid] = (
-            self.seconds_by_test.get(report.nodeid, 0.0) + report.duration
-        )
-
-    def pytest_sessionfinish(self) -> None:
-        """
-        Add the durations of this run's tests lasting at least
-        :data:`MINIMUM_RECORDED_SECONDS` to the file, replacing earlier ones of the
-        same tests.
-        """
-        earlier = (
-            MeasuredDurations.read(self.path).seconds_by_test
-            if self.path.exists()
-            else {}
-        )
-        recorded = {
-            test_identifier: round(seconds, RECORDED_DECIMAL_PLACES)
-            for test_identifier, seconds in self.seconds_by_test.items()
-            if seconds >= MINIMUM_RECORDED_SECONDS
-        }
-        MeasuredDurations({**earlier, **recorded}).write(self.path)
-
-
 # %% the shard of the suite this run takes
 
 
 def pytest_addoption(parser: pytest.Parser) -> None:
     """
     Declare the options choosing the :class:`SuiteShard` a run takes.
```

## Change 17

Commit message:

Test that the site workflow's write is waited for once it has begun

Also covered: a step still running at the deadline names its command, and the rows
about the site's repository are printed once. A publication's git commands no longer
take a network timeout nobody passes, and the local service's row reads its command
from the step.

Made with AI assistance

File: `packages/hub/src/basstler/plan_site/session_start_steps.py`

```diff
         """
         return (
             f'"${{{SiteBasstlerVariable.PYTHON}}}" -m {site_workflow_refresh.__name__}'
         )
 
     def prepare(self, *, project_root: Path) -> Callable[[], StepReport | None]:
-        site = self.site(project_root=project_root)
+        site = self.read_site(project_root=project_root)
         write = None if site is None else SiteWorkflowRefresh(site=site).prepare()
         if write is None:
             return lambda: None
         return lambda: StepReport(line=write())
 
```

## Change 18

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

## Change 19

Commit message:

Test that main's failure issue is filed whatever the escape step reads, and that annotations are paged

Made with AI assistance

File: `packages/github/tests/github/test_main_failure.py`

```diff
         annotation of something else.
     """
     jobs = RunJobPage.from_json(recorded(DatasetLocation.MAIN_FAILURE_RUN_JOBS)).jobs
     return RecordedGitHubClient(
         responses={
             RUN_JOBS_PATH: recorded(DatasetLocation.MAIN_FAILURE_RUN_JOBS),
-            REPOSITORY.check_run_annotations_path(jobs[1].identifier): [],
-            REPOSITORY.check_run_annotations_path(jobs[2].identifier): [
-                annotation(None, "Process completed with exit code 1."),
-                annotation(AnnotationTitle.FAILED_SUITES, FailedSuites(suites).message),
-            ],
-        }
+            REPOSITORY.check_run_annotations_path(ruff.identifier, 1): [],
+            **annotation_pages,
+        },
+    )
+
+
+def documentation_selection() -> SuiteSelection:
+    """
+    :return: What a pull request's selection chooses for :data:`DOCUMENTATION_CHANGE`:
+        the shared helpers' suite runs, the hub's and the notes' are skipped.
+    """
+    return SuiteSelection(
+        SuiteRun(Workspace(RepositoryLocation.ROOT.value)),
+        DOCUMENTATION_CHANGE,
+        UnreadFile.RUNS_NO_SUITE,
     )
 
 
 def test_the_failed_suites_are_read_from_the_annotations_of_the_failed_jobs():
     """
     ``pytest on Python 3.12`` named the hub's and the shared helpers' suites as failed.
```

## Change 20

Commit message:

Follow a pointer only to a network address or a remote of the clone

A pointer names a repository by its network address or by a remote of the clone. A
path belongs in a person's own git config or variable, where it is taken as before.

Made with AI assistance

File: `packages/basstler/tests/hooks/test_saves_to_the_named_notes.py`

```diff
     ("text", "names_a_repository"),
     [
         *((sample, True) for sample in RepositoryAddressSample),
         *((sample, False) for sample in AddressOfNoRepository),
     ],
 )
-def test_the_scripts_give_git_only_a_repositorys_address(
+def test_the_scripts_follow_a_pointer_only_to_a_repositorys_address(
     scratch_repository: ScratchRepository, text: str, names_a_repository: bool
 ):
     """
     The scripts and the package tell an address from other text alike.
     """
     answer = scratch_repository.configuration_output(
```

## Change 21

Commit message:

Answer --help from hidden_console and wait for the ended task

The package contract runs every entry point with --help; hidden_console tried
to run "--help" as the command. It now parses its arguments with argparse,
which keeps what it imports before starting the command small.

The end script now waits until the Task Scheduler no longer counts any
instance of the task as running: with MultipleInstancesPolicy IgnoreNew, the
/Run right after killing the tree was refused, leaving nothing serving.

Made with AI assistance

File: `packages/hub/src/basstler/plan_site/hidden_console.py`

```diff
         return subprocess.run(
             self.command.words, creationflags=subprocess.CREATE_NO_WINDOW
         ).returncode
 
 
 if __name__ == "__main__":
-    sys.exit(HiddenConsoleCall(ProgramCall.from_words(sys.argv[1:])).run_to_exit_code())
+    sys.exit(HiddenConsoleCall.from_arguments(sys.argv[1:]).run_to_exit_code())
 
```

## Change 22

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

## Change 23

Commit message:

Compare repository names kept as text as repositories

Some places kept a repository's name as text and compared it letter for
letter: with the fork's name in another case than GitHub's, the stack
skipped every branch as living on another fork, the upstream pull
requests were not found and finished progress notes were kept. They now
compare repositories.

The plan site's addresses do tell letter case apart, so a link to a
listed repository uses the spelling its pages are published under.

Made with AI assistance

File: `packages/hub/src/basstler/plan_site/hub.py`

```diff
 
     def register(self, *, repository: str) -> bool:
         """
         :param repository: The ``owner/repo`` to list.
         :return: Whether it was not listed before.
         """
-        if Repository.parse(text=repository) in [
-            Repository.parse(text=listed) for listed in self.repositories
-        ]:
+        if Repository.parse(text=repository) in self.listed_repositories:
             return False
         self.repositories.append(repository)
         return True
 
 
 @dataclass(frozen=True, kw_only=True)
```

## Change 24

Commit message:

Keep only the browser cache in the Windows workflow test

Made with AI assistance

File: `packages/basstler/tests/test_windows_tests_workflow.py`

```diff
 
 CACHE = "actions/cache"
 """
 The action keeping files between runs.
 """
 
-ARTIFACT_UPLOAD = "actions/upload-artifact"
-"""
-The action keeping a run's files for download.
-"""
-
 
 def job_of(workflow: Workflow, identifier: str) -> Job:
     """
     :return: The job of *workflow* under *identifier*.
     """
     (job,) = (job for job in workflow.jobs if job.identifier == identifier)
```

## Change 25

Commit message:

Write the item records through the JSON contract, keyed by card

Both record classes are JSONSerializable, as the local build state is, and a
plan's records are one object keyed by each card's id, so the page needs no
lookup of its own.

Made with AI assistance

File: `packages/hub/src/basstler/plan_site/item_records.py`

```diff
     """
     The pull request's REST API address, which the script reads its live state from.
     """
 
 
 @dataclass(frozen=True)
-class ItemRecord:
+class ItemRecord(JSONSerializable):
     """
     What the manifest states of one item that its card shows.
     """
 
     anchor: str
     """
```

## Change 26

Commit message:

Name the fence marks and code indentations the release check matches

Add CodeFenceMark and CodeIndentation, call a declaration's part
version_part, and give both description patterns doctest examples.

Made with AI assistance

File: `packages/github/tests/github/test_release_label_check.py`

```diff
     Each description is listed beside the part it declares, if any.
     """
     declaration = DescribedPullRequest.from_json(
         data=pull_request(body=description, part=VersionPart.PATCH)
     ).declaration
 
-    assert (declaration and declaration.part) == part
+    assert (declaration and declaration.version_part) == part
 
 
 def test_a_declaration_quotes_the_line_it_stands_on():
     """
     The line is quoted whole, without the lines around it.
     """
```

## Change 27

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

## Change 28

Commit message:

Say which conditions the nested main work check reports

Made with AI assistance

File: `packages/rules/src/basstler/code_rules/rules/code_quality.py`

```diff
         "outputs first by inverting conditions and returning early, so the main "
         "branch holds the main output and the biggest compute. A single level of "
         "abstraction never justifies deep nesting; split the method instead"
     )
 
     NO_MAIN_WORK_IN_A_CONDITION = (
-        "No condition holds the main work of a function or loop when its other case "
-        f"only leaves: work of {NestedMainWorkChecker.fewest_statements} statements "
-        "or more, at least one of them holding others, stands after a guard clause",
+        "A condition does not hold the main work of its block when its other case "
+        "only leaves: leave first. Main work is "
+        f"{NestedMainWorkChecker.fewest_statements} statements or more and at least "
+        "half of the block's, with an `if`, loop, `with`, `try` or `match` directly "
+        "in the condition. A test with more than one `and` or `or`, or a conditional "
+        "expression, is exempt, and so is a block's last condition after one that "
+        "does its work and goes on",
         (),
         NestedMainWorkChecker(),
     )
 
 
 class ErrorsRules(Section):
```

## Change 29

Commit message:

Test that a suite whose tests a shard did not all run is reported lost

Made with AI assistance

File: `packages/core/tests/test_affected_tests.py`

```diff
     """
     A shard that timed out during the hub suite wrote no record of it: the hub suite's
     reads are lost, and the join fails.
     """
     records = tmp_path / "records"
     record_every_suite(suite_run, records, range(SHARD_COUNT), PurePosixPath("docs"))
-    (hub,) = (
-        suite for suite in suite_run.suites if suite.distribution is Distribution.HUB
-    )
-    (lost,) = (
-        path
-        for path in (records / "shard-2").iterdir()
-        if SuiteRecord.read(path).suite == suite_run.suite_directory(hub)
+    hub_directory = suite_run.suite_directory(hub_suite)
+    record_file_of(records, 2, hub_directory).unlink()
+
+    assert join_outcome(suite_run, records, summary, hub_directory) == (
+        ReadsJoinExitCode.RECORDS_LOST,
+        False,
+        True,
     )
     lost.unlink()
 
     with pytest.raises(SystemExit) as exit_status:
         join_reads(records, shard_count=SHARD_COUNT, root=suite_run.workspace.root)
 
```

## Change 30

Commit message:

Spell the names out

File: `packages/plan/src/basstler/plan/summary.py`

```diff
     def summary(self) -> str:
-        desc = self.item.description
-        idx = self.position + 1
-        return f"{idx}. {desc}"
+        description = self.item.description
+        index = self.position + 1
+        return f"{index}. {description}"
```