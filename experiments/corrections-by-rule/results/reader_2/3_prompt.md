## Change 1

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

## Change 2

Commit message:

Send an import moved past code binding its name to the reviewer

An import that moved past an assignment or a definition of the same
name was still called mechanical, as only imports were compared with
each other. The names the file's other code binds now count too, in
the order they are written.

Made with AI assistance

File: `packages/review-triage/src/basstler/review_triage/python_source.py`

```diff
 @dataclass(frozen=True, kw_only=True)
 class ImportBindings:
     """
     Every name a file's import statements bind.
     """
 
-    bindings: tuple[ImportBinding, ...]
+    bindings: tuple[NameBinding, ...]
     """
     The bindings, in the order their import statements occur in the file.
     """
 
     def sources_of(self, *, bound_name: str) -> frozenset[str]:
         """
```

## Change 3

Commit message:

Test the review's changes to the criteria catalogue

An entry is called by its name, each contradiction is its own error, a
second retirement of one entry and a notes branch never fetched are
refused, a refused entry names the key and the failure, and a comment
link carries its web address as the other GitHub models do.

Made with AI assistance

File: `packages/notes/tests/review_criteria/test_catalogue.py`

```diff
 def test_an_entry_without_a_slug_is_refused():
     """
     Every entry has a slug to be refined by.
     """
     entry = criterion("unnamed").to_json() | {"id": ""}
 
-    with pytest.raises(ValidationError):
+    with pytest.raises(ValidationError) as raised:
         Criterion.from_json(entry)
 
 
 @pytest.mark.parametrize(
     "misspelling",
     [
```

## Change 4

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

## Change 5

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

## Change 6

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

## Change 7

Commit message:

Build the page's git runner with the network timeout

Made with AI assistance

File: `packages/hub/src/basstler/plan_site/session_page.py`

```diff
     @classproperty
     def summary_label(cls) -> str:
         return "plan site"
 
     def run(self, project_root: Path) -> StepReport:
         location = PersonalNotesLocation.resolve(project_root, os.environ)
-        git = GitCommandRunner(project_root, network_timeout=NETWORK_TIMEOUT)
+        git = GitCommandRunner.with_network_timeout(project_root)
         place = SessionPlace(PersonalNotesBranch(location, git))
         hub = PlanHub.from_yaml(place.fetched_file(SiteProjectLocation.PLAN_HUB))
         if hub is None:
             return StepReport(
                 SessionPageLine.NOT_REGISTERED.format(branch_name=location.branch)
             )
```

## Change 8

Commit message:

Test that a suite whose tests a shard did not all run is reported lost

Made with AI assistance

File: `packages/core/tests/test_affected_tests.py`

```diff
     )
     (lost,) = (
         path
         for path in (records / "shard-2").iterdir()
         if SuiteRecord.read(path).suite == suite_run.suite_directory(hub)
     )
-    lost.unlink()
 
     with pytest.raises(SystemExit) as exit_status:
         join_reads(records, shard_count=SHARD_COUNT, root=suite_run.workspace.root)
 
     hub_directory = suite_run.suite_directory(hub)
     text = TextFile(summary).read()
```

## Change 9

Commit message:

Write the item records through the JSON contract, keyed by card

Both record classes are JSONSerializable, as the local build state is, and a
plan's records are one object keyed by each card's id, so the page needs no
lookup of its own.

Made with AI assistance

File: `packages/hub/src/basstler/plan_site/item_records.py`

```diff
         return [record.to_json() for record in self.records]
 
     def to_json_text(self) -> str:
         """
         :return: :meth:`to_json`, written as the records file holds it.
         """
-        return json.dumps(self.to_json())
+        return {record.anchor: record.to_json() for record in self.records}
 
```

## Change 10

Commit message:

Freeze the read answers and narrow their failure type to the base's

Made with AI assistance

File: `packages/plan/src/basstler/plan/merged_items/every_plan.py`

```diff
         if not self.unreadable_repositories:
             return line
         repositories = ", ".join(sorted(map(str, self.unreadable_repositories)))
         return line + MergedItemsLine.UNREADABLE.format(repositories=repositories)
 
 
-@dataclass
+@dataclass(frozen=True)
 class RepositoryAnswers:
     """
     What a pull request source answered about one repository.
     """
 
     failure: GitHubCallFailed | None
```

## Change 11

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

## Change 12

Commit message:

Keep the difficulty reference in its own skill document

The plan schema and the set-up skill went over the skill document
length limit. The five levels and the model scales move to
`plan-recommend-models/difficulty.md`, which the schema links, and the
set-up note is one line.

Made with AI assistance

File: `packages/plan/src/basstler/plan/exceptions.py`

```diff
         """
         Unlike :meth:`ValidationProblem.suggest_correction`, names the difficulties and
         where one is set.
         """
         return (
             f"judge how hard the item is ({', '.join(ItemDifficulty)}; see "
-            "plugin/skills/plan-create/plan-schema.md, 'Choosing the difficulty'): set "
+            "plugin/skills/plan-recommend-models/difficulty.md): set "
             "difficulty in plan.yaml, or pass --difficulty to "
             "basstler.plan.item_bootstrap's record or update"
         )
 
 
 @dataclass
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
                 return
             index, conflicting = next(
                 (index, pull_request)
                 for index, pull_request in enumerate(chain.pull_requests)
                 if self.remote.git.contains(
                     conflict.commit.object_hash,
-                    self.published[pull_request.role_taker.head.name].object_hash,
+                    self.published[pull_request.head.branch].object_hash,
                 )
             )
             head = conflicting.role_taker.head
             self.outcomes[head.name] = BranchRestack(
                 conflicting,
                 BranchRestackOutcome.CONFLICTS,
```

## Change 16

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

## Change 17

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

## Change 18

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

## Change 19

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

## Change 20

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
     :return: The renames of the samples: ``old_name`` to ``new_name``.
     """
     return RenameMap((Rename("old_name", "new_name", RenameDetection()),))
 
 
 def committed_payload(
-    scratch_repository: ScratchRepository, base: SampleTrees, head: SampleTrees
+    scratch_repository: ScratchRepository, sample: type[SampleTrees]
 ) -> dict[str, Any]:
     """
     Commit a sample's base tree, then its head tree on top.
 
     :param scratch_repository: The repository to commit in.
     :param base: The sample's base tree.
```

## Change 21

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

## Change 22

Commit message:

Keep the comment below a field that is set, and refuse items in brackets

Setting a field took every deeper line below it for its value and so
dropped a comment written there. The value now ends where YAML ends it.

An item in braces was "no item", and an item added to a list in brackets
landed in the section after it; both are now refused by naming the line.
A plan whose items are written `null` takes its first item, and an item
with an empty id is found by its branch.

Made with AI assistance

File: `packages/plan/src/basstler/plan/item_bootstrap/manifest_text.py`

```diff
         """
         field_width = len(self.item_indentation(block=block).field_indent)
         start, end = block
         lines = [self.without_marker(line_number=start), *self.lines[start + 1 : end]]
         return next(
             (
-                index
-                for index, line in enumerate(lines, start=start)
-                if self.indentation_width(line=line) == field_width
-                and manifest_key.pattern.match(line)
+                (line, self.last_written_line(end=following) + 1)
+                for (key, _), (line, following) in zip(
+                    item.value, itertools.pairwise([*key_lines, end]), strict=True
+                )
+                if key.value == manifest_key.key
             ),
             None,
         )
 
     def value_end(
         self, *, key_line: int, key_indent: int, end: int, manifest_key: ManifestKey
```

## Change 23

Commit message:

Leave a service being moved to the session that is moving it

The release is recorded before the restart again and taken back only where the restart is refused, so a session starting meanwhile makes no second move. A move another session finished first leaves no empty row.

Made with AI assistance

File: `packages/hub/tests/plan_site/test_session_start_steps.py`

```diff
     monkeypatch.setenv(ServiceControllerStubVariable.SECONDS, str(CONTROLLER_SECONDS))
 
     session_start = start_session_moving_the_service(tmp_path, 30)
     wait_until(systemctl_log.exists)
     os.killpg(session_start.pid, signal.SIGKILL)
 
-    assert session_start.wait() == -signal.SIGKILL
-    assert SystemctlWord.RESTART not in TextFile(systemctl_log).read()
-    assert_the_service_was_moved(service_kind, systemctl_log)
+
+@NEEDS_SCRIPT_AS_EXECUTABLE
+def test_a_session_starting_while_the_old_server_stops_does_not_find_its_port_taken(
+    service_kind: type[UserService],
+    systemctl_log: Path,
+    let_go: Path,
+    tmp_path: Path,
+    monkeypatch: pytest.MonkeyPatch,
+):
+    """
+    The server on the port is the user's own site, which the first move is replacing.
+    """
+    with socket.socket() as old_server:
+        old_server.bind((LocalSiteServer.loopback_address, 0))
+        service_kind.for_current_user(
+            ServeSettings(port=old_server.getsockname()[1]).service_command(),
+            OLDER_RELEASE,
+        ).write_definition()
+        move = HeldMove.begin(
+            tmp_path, systemctl_log, let_go, held_call=SystemctlWord.RESTART
+        )
+        old_server.listen()
+        # The controller no longer calls the stopping service active.
+        monkeypatch.setenv(ServiceControllerStubVariable.EXIT_CODE, "3")
+
+        report = LocalServiceUpdate().run(tmp_path)
+
+    assert report is None
+    assert move.finish() == starting_calls(service_kind)
 
 
 # %% the default playbook
 
 
 def test_the_move_is_in_the_default_playbook():
```

## Change 24

Commit message:

Name the fence marks and code indentations the release check matches

Add CodeFenceMark and CodeIndentation, call a declaration's part
version_part, and give both description patterns doctest examples.

Made with AI assistance

File: `packages/github/src/basstler/github/release_label_check.py`

```diff
     CODE_BLOCK = RegularExpression.sequence(
         Anchor.LINE_START,
         RegularExpression.either(
             RegularExpression.sequence(
                 Separator.SPACE_OR_TAB.zero_or_more(),
                 RegularExpression.sequence(
-                    RegularExpression.either(CodeBlockLanguage.fence, "~~~"),
+                    RegularExpression.either(*CodeFenceMark),
                     CharacterSet.any_of("`~").zero_or_more(),
                 ).captured_as(group=DescriptionGroup.FENCE),
                 CharacterSet.any_except("`", Separator.LINE_BREAK).zero_or_more(),
                 Anchor.LINE_END,
                 Wildcard.ANY_CHARACTER.zero_or_more(shortest=True),
                 RegularExpression.either(
```

## Change 25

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

## Change 26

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

## Change 27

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

## Change 28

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
                 TraceMarker.UNFINISHED
             )
             return None
         arguments, _, result = rest.rpartition(TraceMarker.RESULT)
         return TracedCall(process, name, arguments, result)
 
-    def move(self, process: int, directory: PurePosixPath) -> None:
+    def move(self, process: int, directory: str) -> None:
         """
         Set the working directory of *process*, placing the paths it waited for.
         """
         for path in self.unplaced_paths.pop(process, []):
             self.keep(directory / path)
         self.working_directories[process] = directory
```

## Change 29

Commit message:

Say what the access check looked at, and test its wordless last line

The notes a plan save reads may name a site while the configured remote, where
the build start looks, does not. The status moves to the command's own table.

Made with AI assistance

File: `packages/hub/src/basstler/plan_site/build_start.py`

```diff
     site = recorded_site()
     if site is None:
         logger.info(
             "the notes a plan save reads name no repository the plan site is built in, "
             "so it starts no build"
         )
-        return StackExitCode.PLAN_SITE_UNRESOLVED
+        return BuildStartExitCode.PLAN_SITE_UNRESOLVED
     missing = SiteAccess(site=site).missing_access(
         client=GitHubRestClient(), in_cloud_session=ClaudeCodeVariable.REMOTE.is_true()
     )
     if missing is not None:
         logger.info(missing)
     return StackExitCode.SUCCESS
```

## Change 30

Commit message:

Release a repository's first version again, and test what an unread answer means

**The release step.** Reading the commits of a batch asked for each commit's first
parent, which the repository's first commit does not have, so a repository without a
release yet stopped there. The commit's parent is now left out only where there is one.

**Tests.** The batch test also lists a pull request of an earlier release labelled
`release:major`, whose label must not count again. A lost connection while a pull request
is created must end as unconfirmed, and no longer as any failure of the command.

Made with AI assistance

File: `packages/basstler/tests/plan/item_bootstrap/test_open.py`

```diff
         head=Branch(repository=repository, name=NEW_BRANCH),
         title="An item that has not been started",
         body="What it does.",
     )
 
 
-def test_a_lost_connection_while_creating_a_pull_request_ends_as_a_bootstrap_error():
+def test_a_lost_connection_while_creating_a_pull_request_leaves_it_unconfirmed():
     """
     The command prints a :class:`BootstrapError`; anything else ends in a traceback.
     """
     with silent_server() as port_nothing_listens_on_afterwards:
         api_root = f"http://127.0.0.1:{port_nothing_listens_on_afterwards}"
 
```