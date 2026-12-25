## Change 1

Commit message:

Reduce a trace on its own text, converting only repository paths

A suite writes hundreds of thousands of file calls, most outside the
repository; building a path object for each made the reduction, not
the tests, the slowest part of a traced run. A path is now built once,
for each distinct repository path, and the closing quote is found
without reading the argument character by character.

Made with AI assistance

File: `packages/core/src/basstler/suite_reads.py`

```diff
         Set the working directory of *process*, placing the paths it waited for.
         """
         for path in self.unplaced_paths.pop(process, []):
             self.keep(directory / path)
         self.working_directories[process] = directory
 
-    def keep(self, path: PurePosixPath) -> PurePosixPath:
+    def keep(self, path: str) -> str:
         """
         Add *path* to :attr:`paths` when it is within :attr:`root`.
 
         :return: *path* without its ``..`` and ``.`` parts.
         """
         normal = PurePosixPath(posixpath.normpath(path))
```

## Change 2

Commit message:

Leave a service being moved to the session that is moving it

The release is recorded before the restart again and taken back only where the restart is refused, so a session starting meanwhile makes no second move. A move another session finished first leaves no empty row.

Made with AI assistance

File: `packages/hub/src/basstler/plan_site/recorded_call.py`

```diff
                 __spec__.name,
                 str(self.record_path),
                 *self.command.words,
             ),
         ).run().check_returncode()
         while not self.record_path.exists():
-            time.sleep(poll_seconds)
+            time.sleep(POLL_SECONDS)
         return CallRecord.from_json(json.loads(TextFile(self.record_path).read()))
 
 
 if __name__ == "__main__":
     record_file, *command = ProgramCall.from_command_line(sys.argv[1:], __doc__).words
     RecordedCall(ProgramCall.from_words(command), Path(record_file)).run()
```

## Change 3

Commit message:

Refuse to add an item where a plan's items are no list

Text or a mapping under items was taken for no items, and the new item would
have replaced it. The test of a note nested in a key of the author's own now
fails without its fix, and the one of adding an item checks the comment after
the items.

Made with AI assistance

File: `packages/plan/src/basstler/plan/item_bootstrap/manifest_text.py`

```diff
 
     @property
     def items_node(self) -> yaml.Node | None:
         """
         What YAML reads the manifest's items from, ``None`` when it does not set them.
         """
-        return self.value_node(
+        items = self.value_node(
             mapping=yaml.compose(self.text, Loader=yaml.SafeLoader),
             manifest_key=ManifestKey.ITEMS,
         )
 
     @staticmethod
     def value_node(
```

## Change 4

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

File: `packages/rules/tests/code_rules/test_tree_removal.py`

```diff
 
 def test_the_fix_leaves_a_call_with_an_error_handler_as_it_is():
     """
     Fixing changes nothing in a module whose only removal has a handler.
     """
     source_file = EditablePythonSourceFile(TreeRemovalSnippet.HANDLED_RMTREE)
-    fixed = SourceFixer((TreeRemovalChecker(),)).fix_module(source_file)
+    fixed = SourceFixer((DirectoryTreeRemovalChecker(),)).fix_module(source_file)
     assert fixed.result.code == source_file.read()
 
 
 def test_the_keyword_the_fix_keeps_is_a_field_of_the_tree():
     """
     The keyword :func:`shutil.rmtree` has that the tree takes over is a field of it.
```

## Change 5

Commit message:

List a commit's paths through GitCommandRunner, and commit a sample whole

GitCommandRunner.paths_at lists the files of a commit, optionally under
given paths, and replaces the three hand-built `git ls-tree -r --name-only`
calls in commit_tree, remote_branch and check_scope_overlap.

committed_payload takes the sample class and reads both trees from it
(SampleTrees.base_tree and head_tree), so trees of two samples cannot be
mixed; SampleTreeSide spells the tree directory names once.

Made with AI assistance

File: `packages/review-triage/tests/review_triage/test_pull_request_triage.py`

```diff
     """
     :return: The pull request respelling an import to another module, while the module
         it imported from stays.
     """
     return read_sample(
         scratch_repository,
-        committed_payload(
-            scratch_repository,
-            ModuleNameKeptSample.BASE_TREE,
-            ModuleNameKeptSample.HEAD_TREE,
-        ),
+        committed_payload(scratch_repository, ModuleNameKeptSample),
         DescriptionSample.WITHOUT_DECLARATION,
     )
 
 
 def test_a_module_name_kept_as_a_file_of_the_head_is_no_rename(
     module_name_kept: PullRequestChanges,
```

## Change 6

Commit message:

Look for a traced suite's bytecode in an empty directory of its own

PYTHONDONTWRITEBYTECODE only stops writes: bytecode cached beside a source by an
earlier run was still read instead of the source. The unread-file choices now carry
the words the command takes.

Made with AI assistance

File: `packages/core/src/basstler/affected_tests.py`

```diff
     """
     The directory each suite's record is written into.
     """
 
     def pytest_status(self, suite: PytestSuite, variables: Mapping[str, str]) -> int:
         """
-        :param variables: The suite's environment, to which the run adds that no
-            bytecode is cached, so every import of a source opens it.
-        """
-        traced = ReadTracer(self.workspace.root).run(
-            self.pytest_call(suite),
-            {**variables, PythonVariable.NO_BYTECODE: EnvironmentFlag.TRUE},
-            Path.cwd(),
-        )
+        :param variables: The suite's environment, to which the run adds that bytecode
+            is looked for in an empty directory and never written, so every import of a
+            source opens it.
+        """
+        with tempfile.TemporaryDirectory() as bytecode_directory:
+            traced = ReadTracer(self.workspace.root).run(
+                self.pytest_call(suite),
+                {
+                    **variables,
+                    PythonVariable.NO_BYTECODE: EnvironmentFlag.TRUE,
+                    PythonVariable.BYTECODE_DIRECTORY: bytecode_directory,
+                },
+                Path.cwd(),
+            )
         traced.reads.record_of(
             self.suite_directory(suite),
             PytestExitStatus.ran_every_test(traced.exit_status),
         ).write(self.record_directory)
         return traced.exit_status
 
```

## Change 7

Commit message:

Show an unread repository's dependency as an unresolved chip

The plan site reads no other repository's notes, so such an entry is an
UnverifiedDependency; its chip now shows the entry instead of failing the
page. A reference names this repository whatever the case of its name.

Made with AI assistance

File: `packages/plan/src/basstler/plan/dependencies.py`

```diff
     def relative_to(self, notes_repository: Repository | None) -> DependencyReference:
         """
         :param notes_repository: The repository whose notes are to write this reference.
         :return: This reference as those notes write it: naming no repository when it
             names theirs.
         """
-        if notes_repository is None or self.notes_repository != notes_repository:
+        if self.notes_repository is None or notes_repository is None:
+            return self
+        if self.notes_repository.full_name.casefold() != (
+            notes_repository.full_name.casefold()
+        ):
             return self
         return replace(self, notes_repository=None)
 
     @property
     def is_well_formed(self) -> bool:
         """
```

## Change 8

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

## Change 9

Commit message:

Tell the local site's viewer when the sessions' plugin is behind the site

Each session start records the release and source of the plugin it runs
(marketplace, account copy, cloud, checkout or another directory) in
basstler's home, as SessionPluginRecord. When the site runs a newer release
than that plugin, its page names both and the step that updates that kind of
plugin, and the Update button asks before moving the site past it. basstler's
home directory is now resolved once, by BasstlerHome in the notes package.

Made with AI assistance

File: `packages/hub/src/basstler/plan_site/locations.py`

```diff
 
 class BasstlerHomeLocation(PathEnumeration):
     """
     What basstler installs for the user, relative to its home directory.
     """
 
-    HOME_UNDER_DATA = Path("basstler")
-    """
-    The home directory, relative to the user's data directory, where no variable names
-    it.
-    """
-
     SERVICE_ENVIRONMENT = Path("environments") / "plan-site"
     """
     The environment the local site's service runs, kept apart from every project's.
     """
 
     INSTALLED_UV = Path("uv") / "bin"
```

## Change 10

Commit message:

Leave merging to the orchestrator in an experiment

An orchestration now has a mode, production by default. Each built-in
reserved decision names the modes it is reserved in: merging a pull
request or marking it ready is the user's in production and the
orchestrator's own in an experiment. In an experiment the child's
system prompt lists that decision as the orchestrator's, which the child
takes on no message. The forbidden requests hold in every mode, and both
commands take --mode.

Part of #449

Made with AI assistance

File: `packages/orchestration/src/basstler/orchestration/delegation.py`

```diff
 
     @property
     def reserved_decisions(self) -> tuple[str, ...]:
         """
         Every decision reserved to the user: the built-in ones, then the project's.
         """
-        return (*ReservedDecision, *self.project_reserved_decisions)
+        return (
+            *(
+                decision
+                for decision in ReservedDecision
+                if self.mode in decision.reserved_in_modes
+            ),
+            *self.project_reserved_decisions,
+        )
+
+    @property
+    def orchestrator_decisions(self) -> tuple[ReservedDecision, ...]:
+        """
+        The built-in decisions :attr:`mode` leaves to the orchestrator itself.
+        """
+        return tuple(
+            decision
+            for decision in ReservedDecision
+            if self.mode not in decision.reserved_in_modes
+        )
 
     @property
     def system_prompt_text(self) -> str:
         """
         The delegation as the text appended to a child session's system prompt.
         """
```

## Change 11

Commit message:

Test that the site workflow's write is waited for once it has begun

Also covered: a step still running at the deadline names its command, and the rows
about the site's repository are printed once. A publication's git commands no longer
take a network timeout nobody passes, and the local service's row reads its command
from the step.

Made with AI assistance

File: `packages/hub/tests/plan_site/test_publication.py`

```diff
     assert publishing.git("for-each-ref", directory=site_repository).stdout != before
 
 
 # %% a session start refreshing the site workflow
 
 
-ANSWER_SECONDS = 120.0
-"""
-How long a session start waits for what is certain to answer, so a slow computer fails
-no test.
-"""
-
-
 @pytest.fixture
 def session_start_rows(
     published: Publishing, monkeypatch: pytest.MonkeyPatch
 ) -> Callable[[], tuple[SummaryRow, ...]]:
     """
     :return: What runs, in the published clone, a session start of the latest release
```

## Change 12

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

## Change 13

Commit message:

Run a hook as installed, and install what a pull registers after it

Made with AI assistance

File: `packages/basstler/tests/hooks/test_basstler_entry_point.py`

```diff
 def test_a_session_start_tries_an_install_that_failed_at_a_hook_again(
     pulled_clone: PulledClone,
 ):
     """
     A failure is left to the next session start, not kept for good.
     """
-    pulled_clone.run_hook(**{StubVariable.UV_STATUS: "1"})
+    pulled_clone.run_hook(**pulled_clone.failing_install)
+    pulled_clone.wait_for_install()
+
+    pulled_clone.start_session()
+
+    assert pulled_clone.install_count == 2
+    assert pulled_clone.run_hook().stderr == ""
+
+
+@pytest.mark.parametrize(
+    ("lock_age_in_seconds", "exit_status", "install_count"), [(0, 1, 0), (300, 0, 1)]
+)
+def test_a_lock_naming_no_holder_is_taken_over_once_it_is_old(
+    entry_point_repository: ScratchRepository,
+    stub_bin: ExecutableStubDirectory,
+    tmp_path: Path,
+    lock_age_in_seconds: int,
+    exit_status: int,
+    install_count: int,
+):
+    """
+    A new one is being taken just now; an old one is what a full disk leaves.
+    """
+    installed_source_file(entry_point_repository).unlink()
+    lock = install_lock(entry_point_repository)
+    lock.mkdir(parents=True)
+    taken = time.time() - lock_age_in_seconds
+    os.utime(lock, (taken, taken))
+    call_log = tmp_path / "uv-calls"
+    call_log.touch()
 
     pulled_clone.repository.configuration_output(
         command=ShellConfigurationFunction.ENSURE_BASSTLER_PACKAGE,
         **{
             SearchPathVariable.EXECUTABLE_SEARCH_PATH: (
                 pulled_clone.executable_search_path
```

## Change 14

Commit message:

Name the missing path without a separator in its test

Windows prints origin/main with a backslash, so the test did not find the name in the message.

Made with AI assistance

File: `packages/rules/tests/code_rules/test_command_line.py`

```diff
     monkeypatch.chdir(tmp_path)
 
     with pytest.raises(SystemExit) as refusal:
         code_rules_app([CodeRulesCommand.CHECK, "origin/main"])
 
     assert refusal.value.code != CodeRulesExitCode.SUCCESS
-    assert "origin/main" in capsys.readouterr().err
+    assert "main" in capsys.readouterr().err
 
 
 @pytest.mark.parametrize(
     ("name", "files_given"),
     [("module.py", True), ("module.py", False), ("notes.txt", True)],
     ids=["file with nothing staged", "nothing staged", "file no checker reads"],
```

## Change 15

Commit message:

Declare where linked plan pages are published once

PublishedPlanPages replaces the two page locators PlanPage,
ItemClassifier and the test renderer each declared: it addresses a plan
of the linking page's notes and of any other repository's. The other
repositories' plans reader builds a Branch for each repository it reads.

Made with AI assistance

File: `packages/hub/tests/plan_site/test_plan_page_cross_plan.py`

```diff
 
     chip = renderer.render().cards_by_identifier["a"].dependency_chips[0]
 
     assert chip.card_url == site_plan_url_in_repository(
         reference.notes_repository, reference.plan_id
     )
-
-
-def test_chip_for_an_item_in_another_repository_has_no_link_without_its_address():
-    """
-    Without the other repository's page address, the chip is not linked to this
-    repository's page of the same plan id.
-    """
-    reference = item_in_other_repository(ForeignItemId.READY)
-    renderer = make_renderer(
-        [item("a", ItemStatus.NOT_STARTED, depends_on=[reference.text])],
-        plan_directory=plans_with_other_repository_published(),
-        locate_plan_page=site_plan_url,
-    )
-
-    chip = renderer.render().cards_by_identifier["a"].dependency_chips[0]
-
-    assert chip.card_url is None
 
```

## Change 16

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

## Change 17

Commit message:

Drop balancing the Windows shards by measured durations

The owner kept only the browser cache: the runners' speed, not the split,
decides the slowest shard. The shard plugin, its tests and the recorded
durations are back as they were.

Made with AI assistance

File: `test_support/basstler_testing/test_suite_shard.py`

```diff
         SuiteShard(index=index, count=4)
 
 
 def test_no_shards_are_refused():
     with pytest.raises(pytest.UsageError):
         SuiteShard(index=0, count=0)
-
-
-# %% balancing by measured durations
-
-MEASURED_SECONDS = {
-    f"tests/test_measured.py::test_lasting_{seconds}": float(seconds)
-    for seconds in range(1, 9)
-}
-"""
-Tests whose durations were measured, lasting one to eight seconds.
-"""
-
-
-def measured_shards(count: int) -> list[SuiteShard]:
-    """
-    :param count: How many shards to split the suite into.
-    :return: Every shard, sharing out :data:`MEASURED_SECONDS` by duration.
-    """
-    durations = MeasuredDurations(seconds_by_test=MEASURED_SECONDS)
-    return [
-        SuiteShard(index=index, count=count, measured_durations=durations)
-        for index in range(count)
-    ]
-
-
-def test_measured_tests_split_into_shards_of_equal_seconds():
-    """
-    Shards holding equal measured seconds finish together.
-    """
-    shards = measured_shards(2)
-
-    seconds_held = [
-        sum(
-            seconds
-            for identifier, seconds in MEASURED_SECONDS.items()
-            if shard.holds(identifier)
-        )
-        for shard in shards
-    ]
-
-    assert seconds_held == [sum(MEASURED_SECONDS.values()) / 2] * 2
-
-
-def test_every_test_runs_in_exactly_one_shard_whether_measured_or_not():
-    """
-    A shard leaving out a test it does not hold never leaves it out of the suite.
-    """
-    shards = measured_shards(4)
-
-    holders = [
-        sum(shard.holds(identifier) for shard in shards)
-        for identifier in [*MEASURED_SECONDS, *TEST_IDENTIFIERS]
-    ]
-
-    assert set(holders) == {1}
-
-
-def test_a_test_without_a_measured_duration_falls_in_its_hashed_shard():
-    """
-    A test added since the durations were measured still runs, in the shard its hash
-... 121 more lines
 
```

## Change 18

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
         :return: Its nodes that exception handlers guard, or that stand right above a
             documentation string or ``__future__`` import.
         """
         found: set[ast.AST] = set()
         for node in ast.walk(tree):
             match node:
-                case ast.Try(handlers=[_, *_]) | ast.TryStar():
+                case (
+                    ast.Try(handlers=[_, *_])
+                    | ast.TryStar()
+                    | ast.With()
+                    | ast.AsyncWith()
+                ):
                     for statement in node.body:
                         found.update(ast.walk(statement))
                 case ast.Module() | ast.FunctionDef() | ast.AsyncFunctionDef():
                     found.update(
                         above
                         for above, below in itertools.pairwise(node.body)
```

## Change 19

Commit message:

Split quick tests by count and leave them out of the joined record

Made with AI assistance

File: `test_support/basstler_testing/recorded_durations.py`

```diff
     def seconds_of(self, identifier: str) -> float:
         """
         :param identifier: A test's node id.
         :return: Its recorded seconds, or the median of those recorded for a test that
             has none.
         """
-        if identifier in self.seconds:
-            return self.seconds[identifier]
-        if not self.seconds:
-            return UNRECORDED_SECONDS
-        return median(self.seconds.values())
+        return max(self.seconds.get(identifier, 0.0), QUICK_TEST_SECONDS)
 
 
 def join_records() -> None:
     """
     Write the records named on the command line, joined, to the first path it names.
     """
```

## Change 20

Commit message:

Leave comments of a review not submitted yet out of every read

In a cloud session, which reads over REST, a thread started by a pending review
was still listed as an unresolved thread without any comment, and the plan
site's ranking counted it, and the pending review, as if everyone could see
them. Both now leave them out: a read over REST drops the comments of pending
reviews and the threads left without one, and the listing of open pull requests
asks for the state of each thread's first comment and for submitted reviews.

Made with AI assistance

File: `packages/reviews/src/basstler/upstream_reviews/readers.py`

```diff
             RestReview.from_json(data=entry).review
             for page in self.client.get_pages(
                 path=self.route.reviews(number=pull_request_number)
             )
             for entry in page
         ]
-        return [review for review in reviews if review.is_submitted]
 
     def read_review_threads(self, *, pull_request_number: int) -> list[ReviewThread]:
         comments = {
             comment.database_identifier: comment
             for comment in (
                 RestReviewComment.from_json(data=entry).comment
```

## Change 21

Commit message:

Test a repository timing out beside others that answer

Made with AI assistance

File: `packages/plan/tests/plan/test_merged_items.py`

```diff
         {
             **plan.manifest.content,
             ManifestKey.IDENTIFIER.key: "another-plan",
             ManifestKey.DEFAULT_REPOSITORY.key: other_repository.full_name,
         }
     )
-    other_path = first_path.parent.parent / "another-plan" / PlanDocument.MANIFEST
+    other_path = plans_root / other_manifest.identifier / PlanDocument.MANIFEST
     other_path.parent.mkdir()
     other_manifest.write(other_path)
     other_reference = PullRequestReference(
         other_repository,
         plan.item_with_status(ItemStatus.IN_PROGRESS).pull_request_number,
     )
```

## Change 22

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

## Change 23

Commit message:

Test that main's failure issue is filed whatever the escape step reads, and that annotations are paged

Made with AI assistance

File: `packages/github/tests/github/test_main_failure.py`

```diff
 def test_the_failed_suites_are_read_from_the_annotations_of_the_failed_jobs():
     """
     ``pytest on Python 3.12`` named the hub's and the shared helpers' suites as failed.
     """
     run = finished_run(CheckOutcome.FAILURE)
 
-    assert run.failed_suites(client_naming_failed_suites(HUB_SUITE, SHARED_SUITE)) == (
+    assert finished_run(CheckOutcome.FAILURE).failed_suites(client) == (
         HUB_SUITE,
         SHARED_SUITE,
     )
 
 
 def test_a_failed_suite_the_selection_would_have_skipped_is_a_candidate_escape():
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
             run = StepRun(step, executor.submit(step.run, project_root))
             if step.phase is not SessionStartPhase.CHECK:
                 wait((run.answer,))
             runs.append(run)
         wait([run.answer for run in runs], timeout=checks_deadline_seconds)
         executor.shutdown(wait=False, cancel_futures=True)
-        return tuple(run.row(checks_deadline_seconds) for run in runs)
+        unstarted = self.ordered_steps[len(runs) :]
+        return tuple(run.row(deadline_seconds) for run in runs) + tuple(
+            SummaryRow.from_lateness(step.summary_label, deadline_seconds)
+            for step in unstarted
+        )
 
 
 # %% the command line
 
 app = App(help=__doc__)
 """
```

## Change 25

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

## Change 26

Commit message:

Wait for every setup check where somebody runs setup themselves

Only a session start gives up on a check after 20 s, as the session waits for it.
Setup and its check stop a git command only when its remote falls silent.

Made with AI assistance

File: `packages/notes/src/basstler/setup/inspection.py`

```diff
         :param check: The check that ran.
         :param answer: Its answer, not done where it hung.
         :param time_limit_seconds: How long it was waited for.
         :return: What it found, of the clone and then of other repositories, or why it
             was not checked.
         """
-        if not answer.done():
+        if time_limit_seconds is not None and not answer.done():
             late = SummaryRow.from_lateness(
                 summary_label=check.check_name, deadline_seconds=time_limit_seconds
             )
             return (cls.from_unanswered(check=check, row=late),)
         error = answer.exception()
         if error is not None:
```

## Change 27

Commit message:

Find the git subcommand behind global options and say what NETWORK_TIMEOUT does

A fetch run as git -c key=value fetch now gets the network timeout. The
NETWORK_TIMEOUT docstrings no longer promise wording that nothing produces yet.

Part of #224.

Made with AI assistance

File: `packages/git/src/basstler/git/commands.py`

```diff
 
         :param arguments: The git subcommand and its arguments.
         :param environment: Variables to set for this command on top of the process's
             own.
         :return: The finished command.
         """
-        talks_to_remote = arguments[0] in set(RemoteSubcommand)
+        talks_to_remote = self._subcommand(arguments) in set(RemoteSubcommand)
         try:
             completed = subprocess.run(
                 ["git", *arguments],
                 cwd=self.working_directory,
                 capture_output=True,
                 encoding="utf-8",
```

## Change 28

Commit message:

Keep the Windows tests at four shards

Five balanced shards took 894 seconds of wall time but 63 billed minutes,
more than four shards take, which is the owner's decision.

Made with AI assistance

File: `.github/actions_budget.py`

```diff
     :return: This repository's Actions budget.
     """
     return ActionsBudget(
         overrides={
             # The Windows shards it calls run only for a push to main, yet are counted
             # on every pull-request push.
-            "tests.yml": WorkflowLimits(jobs_per_push_run=9),
-            # The choice of distributions and the five Windows shards it calls; a draft
+            "tests.yml": WorkflowLimits(jobs_per_push_run=8),
+            # The choice of distributions and the four Windows shards it calls; a draft
             # runs none of them, and a change affecting no distribution only the first.
             "windows-pull-request-tests.yml": WorkflowLimits(jobs_per_push_run=6),
         },
     )
 
```

## Change 29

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

## Change 30

Commit message:

Redact only values as long as a token, the longest first, without their line break

Made with AI assistance

File: `packages/core/src/basstler/credential_redaction.py`

```diff
 
     @classmethod
     def from_environment(cls) -> CredentialRedaction:
         """
         :return: The redaction that knows every token the environment holds.
         """
-        values = (variable.read() for variable in GitHubCredentialVariable)
-        return cls(tuple(value for value in values if value))
+        values = (
+            (variable.read() or "").strip() for variable in GitHubCredentialVariable
+        )
+        return cls(
+            tuple(value for value in values if len(value) >= SHORTEST_CREDENTIAL_LENGTH)
+        )
 
     def redacted(self, text: str) -> str:
         """
         :param text: Any text.
         :return: The text with :attr:`replacement` in place of each credential.
         """
```