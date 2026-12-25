## Change 1

Commit message:

Freeze the read answers and narrow their failure type to the base's

Made with AI assistance

File: `packages/plan/src/basstler/plan/merged_items/every_plan.py`

```diff
             {reference: source.pull_request(reference) for reference in references},
         )
 
     def pull_request(self, reference: PullRequestReference) -> PullRequestRecord | None:
         return self.answers[reference.repository].records[reference]
 
-    def read_failure_of(self, repository: Repository) -> GitHubCallFailed | None:
+    def read_failure_of(self, repository: Repository) -> GitHubRequestFailed | None:
         return self.answers[repository].failure
 
     def issue_url(self, repository: Repository, number: int) -> str | None:
         return self.source.issue_url(repository, number)
 
 
```

## Change 2

Commit message:

Hold new work back only past the awaiting-review limit

The policy's limit is the most pull requests that may wait for review
while new work starts, so new work waits only once more than that wait.
The strip counts plan items' pull requests, whoever opened them, and says
so. From the review: Refresh on the local site stops when the server
refuses to rebuild, and the tests read their width check from a script
file and name their status codes.

Made with AI assistance

File: `packages/hub/tests/plan_site/test_recommendations.py`

```diff
     """
     :return: *ranking* as a build an hour later published it.
     """
     return dataclasses.replace(ranking, built_at=ranking.built_at + timedelta(hours=1))
 
 
-def ranking_status(page: Page):
+def ranking_status(page: Page) -> Locator:
     """
     :return: The text saying whether a newer ranking is ready or awaited.
     """
     return page.locator(f"[{RankingPanelAttribute.STATUS}]")
 
 
```

## Change 3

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
             )
 
     def _restore_local_branches_not_published(self) -> None:
         """
         Put the local copy of every branch the restack did not publish back where it was.
         """
-        for branch_name, restack in self.outcomes.items():
+        for branch, restack in self.outcomes.items():
             if restack.outcome is BranchRestackOutcome.RESTACKED:
                 continue
             local = self.local_before[branch_name]
             self.remote.git.restore_branch(
                 branch_name, local.object_hash if local else None
             )
```

## Change 4

Commit message:

Let the error of an unusable stack.toml through

The row that could not be checked says what is wrong as the reader of the
file words it, without naming the file.

Made with AI assistance

File: `packages/notes/src/basstler/setup/notes_checks.py`

```diff
         with ThreadPoolExecutor(max_workers=1) as executor:
             upstream = executor.submit(
                 lambda: CommittedStackConfiguration.named_upstream_repository(
                     values=tomllib.loads(read())
                 )
             )
-        error = upstream.exception()
-        if isinstance(error, ValueError):
-            raise UnusableStackConfigurationError(
-                path=path, reason=str(error)
-            ) from error
-        return upstream.result() is not None
+            is not None
+        )
 
```

## Change 5

Commit message:

Test an environment apart from the step that removes it

Made with AI assistance

File: `packages/notes/tests/setup/test_package_steps.py`

```diff
     """
     project.rmdir()
     lock_directory = environment.install_lock.directory
     lock_directory.parent.mkdir()
     TextFile(path=lock_directory).write(text="")
 
-    with pytest.raises(InstallLockError) as raised:
-        environment.remove_if_abandoned()
+    monkeypatch.setattr(PackageEnvironment, "is_abandoned", refuse_the_first)
 
     assert environments_row(tmp_path) == StepReport(
         line=f"{NONE_REMOVED.line}; not removed: {environment.directory.as_posix()} "
         f"({SummaryRow.reason_of(error=raised.value)})"
     )
     assert environment.directory.is_dir()
```

## Change 6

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

File: `packages/orchestration/src/basstler/orchestration/command_line.py`

```diff
 The ``orchestration`` command group.
 """
 
 
 @orchestration_app.command(name=OrchestrationCommand.DELEGATION)
 def print_delegation(
-    orchestrator_session: str, *, reserved_decision: tuple[str, ...] = ()
+    orchestrator_session: str,
+    *,
+    reserved_decision: tuple[str, ...] = (),
+    mode: OrchestrationMode = OrchestrationMode.PRODUCTION,
 ) -> OrchestrationExitCode:
     """
     Print the delegation to append to the system prompt of a session the orchestrator
     starts.
 
     :param orchestrator_session: The orchestrator session's id.
```

## Change 7

Commit message:

Keep how a path waiting for its process's directory was read

The waiting paths were all taken as opened, so a failed lookup in a child, such as
pdb's of a missing .pdbrc, was reported as an undeclared read.

Made with AI assistance

File: `packages/core/src/basstler/suite_reads.py`

```diff
         if directory is None and not posixpath.isabs(path):
             self.unplaced_paths.setdefault(process, []).append(path)
             return
         absolute = self.keep(
             path if directory is None else posixpath.join(directory, path)
         )
-        if call.call_name in ContentCall and not call.failed:
+        if call.opens:
             self.opened_texts.add(absolute)
         if call.call_name == DirectoryChange.BY_PATH and call.succeeded:
             self.move(process, absolute)
 
     def completed_call(self, line: str) -> TracedCall | None:
         """
```

## Change 8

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

## Change 9

Commit message:

Let the notes repository's owner's pick also set the branch default

A site published by the workflow reads the branch default, so the owner's 'model-scale set'
writes it too; anyone else's leaves it alone.

Made with AI assistance

File: `packages/plan/src/basstler/plan/model_scale_store.py`

```diff
         :param client: Asks GitHub whose credential the session holds.
         :return: The store of the account the session works as; the branch's default
             store when GitHub does not say who that is.
         """
         login = GitIdentityRecord.of_session(
             project_root=project_root, environment=os.environ, client=client
-        ).login
+        )
         branch = cls.from_project_root(project_root).branch
         if login is None:
             return cls(branch)
         return PersonalModelScaleStore(branch, login)
 
     def read_in_force(self) -> ModelScaleSetting:
```

## Change 10

Commit message:

Hold back only a branch that has to move

A branch another worktree has checked out held those above it back even when
it already was where it belongs, so a stack with nothing to do asked for
attention, and a moved branch in the middle was not carried further up.

The published commit of such a branch is now rebased without the branch. It
is left behind, and holds back those above it, only when that gives another
commit. The worktrees are read the way catching up the default branch does.

Made with AI assistance

File: `packages/git/tests/git/test_commands.py`

```diff
     assert (
         GitCommandRunner.build_with_network_timeout(
             working_directory=tmp_path
         ).network_timeout
         == NETWORK_TIMEOUT
     )
-
-
-# %% branches checked out
-
-
-def test_the_checked_out_references_are_those_of_every_worktree(tmp_path: Path) -> None:
-    """
-    A branch no worktree has checked out is left out.
-    """
-    git = GitCommandRunner(working_directory=tmp_path / "project")
-    git.working_directory.mkdir()
-    git.run("init", "--quiet", "--initial-branch", "main")
-    git.run("config", "user.name", "Test Author")
-    git.run("config", "user.email", "author@example.com")
-    first = git.commit_files(parent=None, files={"a.txt": "a"}, message="First")
-    git.run("reset", "--quiet", "--hard", first)
-    git.run("branch", "idle")
-    git.run("worktree", "add", "--quiet", "-b", "elsewhere", str(tmp_path / "other"))
-
-    assert git.checked_out_references() == {"refs/heads/main", "refs/heads/elsewhere"}
 
```

## Change 11

Commit message:

List the newest release first

File: `packages/build/src/basstler/build/release_list.py`

```diff
     def sorted_releases(self) -> list[Release]:
         """
         :return: The releases in the order they are listed.
         """
-        return sorted(self.releases, key=lambda release: release.date)
+        return sorted(self.releases, key=lambda release: release.date, reverse=True)
```

## Change 12

Commit message:

Remember which remote the notes were fetched from instead of asking again

A remote that refused the connection read as one without the notes branch, so
the session's page could name the upstream's repository. The hooks' fetch and
the package's now record a fallback to the upstream, and nothing is asked again.

The page is named by the URL the clone configures, as the hooks do. The index of
branches may hold a blank line, and a malformed one is named.

Made with AI assistance

File: `packages/notes/tests/personal_notes/test_branch.py`

```diff
     branch = notes_branch(notes_repository)
 
     assert branch.serving_remote() == branch.fetch()
     assert (branch.serving_remote() == "fork") is not configured_has_the_branch
 
 
-def test_a_remote_that_does_not_answer_is_not_taken_to_lack_the_branch(
+def test_a_remote_refusing_the_connection_after_the_fetch_still_served_the_branch(
     notes_repository,
 ):
     """
     Taking the upstream for it could name a repository that holds other notes.
     """
     notes_repository.run_git("remote", "add", "fork", "nowhere")
```

## Change 13

Commit message:

Send a repeated import that changes what a name last held to the reviewer

An import repeated around another binding of its name hid a change: one more copy above
the place that reads the name looked the same as before. When a file binds a name to more
than one thing, all its bindings are now compared in order, with how much is read above
each.

The documentation names a further limit: a name read only through `locals()` or
`globals()`.

Made with AI assistance

File: `packages/review-triage/src/basstler/review_triage/python_source.py`

```diff
             other_imports = other.imports_of(bound_name=bound_name)
             may_clash = (imports and other_imports) or (
                 (imports or other_imports) and bound_name in names_bound_by_code
             )
             if may_clash and (
                 imports != other_imports
-                or self.successive_paths_of(bound_name=bound_name)
-                != other.successive_paths_of(bound_name=bound_name)
+                or self.rebindings_of(bound_name=bound_name)
+                != other.rebindings_of(bound_name=bound_name)
             ):
                 return False
         return Counter(map(self.imports_found_by, self.readings)) == Counter(
             map(other.imports_found_by, other.readings)
         )
 
```

## Change 14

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

## Change 15

Commit message:

Warn about a deferred item in another repository's notes

The save's deferred-dependency report reads other repositories' plans
live, as validation does, and names a deferred item there with its
repository. Both read one fetch per repository for the whole save.

Made with AI assistance

File: `packages/plan/src/basstler/plan/other_repository_plans.py`

```diff
         if not fetched.succeeded:
             logger.warning(
                 f"{repository.full_name}: cannot read {self.notes_branch}: "
                 f"{fetched.error_output}; its plans are unverified"
             )
             return None
-        plans = notes / OtherRepositoryNotesLocation.PLANS
         plans.mkdir()
         ProjectCheckout(checkout).check_out_manifests(plans)
         return PlanDirectory(plans, repository=repository)
 
```

## Change 16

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

## Change 17

Commit message:

Refuse outside a git work tree and list repositories as the script does

The command gave a traceback or rows where check-setup.sh says in one line that
nothing was checked, and put the rows about other repositories last.

Made with AI assistance

File: `packages/basstler/tests/hooks/test_check_setup.py`

```diff
     ):
         script_report = script_report.replace(
             BashPath(path=directory).text, directory.as_posix()
         )
     assert command.stdout.splitlines() == script_report.splitlines()
     assert (
-        command.returncode
-        == script.returncode
+        runs.command.returncode
+        == runs.script.returncode
         == (
             SetupCheckExitCode.SUCCESS
             if is_set_up
             else SetupCheckExitCode.SETUP_INCOMPLETE
         )
     )
```

## Change 18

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
     ),
 )
 """
 The user and password of an address without a scheme, as ``host:path`` is.
 """
 
-PARAMETER_NAME_CHARACTER = CharacterSet.any_except("=?&#", Separator.WHITESPACE)
+PARAMETER_NAME_CHARACTER = CharacterSet.any_of(
+    CharacterRange.ASCII_ALPHANUMERIC, "_.%-"
+)
 """
 A character of a URL parameter's name.
 """
 
 CREDENTIAL_PARAMETER_NAME = RegularExpression.sequence(
     CharacterSet.any_of("?&"),
```

## Change 19

Commit message:

Give up on the Windows site only after quick stops in a row

A server its console stops after it ran a minute is always restarted; only three stops
in a row, each within a minute of starting, end the task, as systemd gives up only on
a service that keeps failing at once.

Made with AI assistance

File: `packages/hub/src/basstler/plan_site/hidden_console.py`

```diff
                 time.sleep(self.restart_delay.total_seconds())
             exit_code = subprocess.run(
                 self.command.words, creationflags=subprocess.CREATE_NO_WINDOW
             ).returncode
             if exit_code != STOPPED_BY_CONSOLE:
                 return exit_code
-        return exit_code
+            stopped_quickly = ran_for < self.settled_after
+            quick_stops_in_a_row = quick_stops_in_a_row + 1 if stopped_quickly else 0
+            if quick_stops_in_a_row >= self.quick_stop_limit:
+                return exit_code
+            time.sleep(self.restart_delay.total_seconds())
 
 
 if __name__ == "__main__":
     sys.exit(
         HiddenConsoleCall(
             ProgramCall.from_command_line(sys.argv[1:], __doc__)
```

## Change 20

Commit message:

Hold new work back only past the awaiting-review limit

The policy's limit is the most pull requests that may wait for review
while new work starts, so new work waits only once more than that wait.
The strip counts plan items' pull requests, whoever opened them, and says
so. From the review: Refresh on the local site stops when the server
refuses to rebuild, and the tests read their width check from a script
file and name their status codes.

Made with AI assistance

File: `packages/hub/tests/plan_site/test_recommendations.py`

```diff
         ),
     )
     assert ranking.awaiting_review_count == 2
 
 
 @pytest.mark.parametrize(
-    ("limit", "is_reached"),
-    [(1, True), (2, True), (3, False)],
+    ("limit", "is_exceeded"),
+    [(1, True), (2, False), (3, False)],
     ids=["below the count", "equal to the count", "above the count"],
 )
 def test_the_limit_is_reached_once_as_many_wait_as_it_allows(
     recommendations: Recommendations, limit: int, is_reached: bool
 ):
     """
```

## Change 21

Commit message:

Give up on the Windows site only after quick stops in a row

A server its console stops after it ran a minute is always restarted; only three stops
in a row, each within a minute of starting, end the task, as systemd gives up only on
a service that keeps failing at once.

Made with AI assistance

File: `packages/hub/tests/plan_site/test_hidden_console.py`

```diff
     tmp_path: Path,
 ):
     """
     A command stopped by its console, not failing by itself, is run again, and the call
     ends with the exit code of that later run.
     """
-    call = call_stopped_on_runs(tmp_path / "runs", stopped_runs=1)
+    call = call_stopped_on_runs(
+        tmp_path / "runs", stopped_runs=1, settled_after=timedelta(hours=1)
+    )
 
     assert call.run_to_exit_code() == 0
 
 
 @pytest.mark.skipif(sys.platform != "win32", reason="runs in a Windows console")
 def test_a_command_its_console_keeps_stopping_is_restarted_only_up_to_the_limit(
```

## Change 22

Commit message:

Restart a console-stopped site at most three times

A console that stops the server on every run would otherwise have it restarted once a
minute forever; three restarts match the task's own RestartOnFailure count.

Made with AI assistance

File: `packages/hub/tests/plan_site/test_hidden_console.py`

```diff
     tmp_path: Path,
 ):
     """
     A command stopped by its console, not failing by itself, is run again, and the call
     ends with the exit code of that later run.
     """
-    first_run_record = tmp_path / "first-run"
-    call = HiddenConsoleCall(
-        ProgramCall(
-            sys.executable,
-            (str(DatasetLocation.CONSOLE_PROGRAM_STOPPED_ONCE), str(first_run_record)),
-        ),
-        restart_delay=timedelta(0),
-    )
+    call = call_stopped_on_runs(tmp_path / "runs", stopped_runs=1)
 
     assert call.run_to_exit_code() == 0
 
```

## Change 23

Commit message:

Test that one deadline covers the whole session start

A local step that has not answered by the deadline ends the run there,
and it and the steps still to come are reported not checked.

Made with AI assistance

File: `packages/core/tests/playbook/test_session_start.py`

```diff
     )
     result = subprocess.run(
         (
             sys.executable,
             "-m",
             basstler.playbook.session_start.__name__,
-            "--checks-deadline-seconds",
-            str(CHECKS_DEADLINE_SECONDS),
+            "--deadline-seconds",
+            str(DEADLINE_SECONDS),
         ),
         capture_output=True,
         encoding="utf-8",
         env={
             **os.environ,
             ClaudeCodeVariable.PROJECT_DIRECTORY: str(tmp_path),
```

## Change 24

Commit message:

Test that the site workflow's write is waited for once it has begun

Also covered: a step still running at the deadline names its command, and the rows
about the site's repository are printed once. A publication's git commands no longer
take a network timeout nobody passes, and the local service's row reads its command
from the step.

Made with AI assistance

File: `packages/hub/src/basstler/plan_site/session_start_steps.py`

```diff
 
     @classproperty
     def summary_label(cls) -> str:
         return "site access"
 
     def run(self, *, project_root: Path) -> StepReport | None:
-        site = self.site(project_root=project_root)
+        site = self.read_site(project_root=project_root)
         if site is None:
             return None
         missing = SiteAccess(site=site).missing_access(
             client=self.client, in_cloud_session=ClaudeCodeVariable.REMOTE.is_true()
         )
         return None if missing is None else StepReport.from_text(text=missing)
```

## Change 25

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

## Change 26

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

File: `packages/hub/src/basstler/plan_site/__main__.py`

```diff
         """
         :param path: A built file.
         :return: Its content without the build time, so a build that changed nothing
             else has the published digest and skips the deploy.
         """
         content = SiteDigest.build_time_pattern.sub(b"", path.read_bytes())
-        if path.name != SiteFile.RECOMMENDATIONS:
+        if path.name != SiteFile.RECOMMENDATIONS.name:
             return content
         ranking = Recommendations.from_json(json.loads(content))
         undated = dataclasses.replace(ranking, built_at=DIGESTED_BUILD_TIME)
         return json.dumps(undated.to_json()).encode()
 
     def write(self) -> None:
```

## Change 27

Commit message:

Name the fence marks and code indentations the release check matches

Add CodeFenceMark and CodeIndentation, call a declaration's part
version_part, and give both description patterns doctest examples.

Made with AI assistance

File: `packages/github/src/basstler/github/release_label_check.py`

```diff
                         Separator.SPACE_OR_TAB.zero_or_more(),
                         RegularExpression.backreference(group=DescriptionGroup.FENCE),
                     ),
                     RegularExpression.negative_lookahead(piece=Wildcard.ANY_CHARACTER),
                 ),
             ),
-            "    ",
-            "\t",
+            *CodeIndentation,
         ),
         Wildcard.ANY_CHARACTER_EXCEPT_LINE_BREAK.zero_or_more(),
     ).compiled()
     """
     A fenced code block, which an unclosed fence extends to the end, or one line of an
     indented code block.
```

## Change 28

Commit message:

Read the fetched notes at one commit, and name the stack.toml

Every setup check of the notes now reads the commit the branch was at when
this process fetched it, so a fetch by another process in between no longer
gives two rows different notes.

A stack.toml that is no TOML, no UTF-8, or names an upstream that is no
repository is named in the row that could not be checked.

Tests hold what nothing did: notes fetched earlier are fetched again, the
fetch stops at the network timeout, a second remote that cannot be read
leaves the branch unknown, and the remote is shown redacted.

Made with AI assistance

File: `packages/notes/src/basstler/setup/notes_checks.py`

```diff
             f"{Path(sys.executable).as_posix()} -m {steps.__name__} "
             f"{SetupCommand.CONFIGURE_UPSTREAM} {SetupCommandOption.REPOSITORY} "
             "<owner>/<name>",
         )
 
     @staticmethod
-    def names_upstream(*, stack_configuration: str) -> bool:
+    def names_upstream(*, path: PurePath, read: Callable[[], str]) -> bool:
         """
         :param stack_configuration: The text of a ``stack.toml``.
         :return: Whether it names the upstream.
         :raises tomllib.TOMLDecodeError: If the text is no TOML.
         """
         return (
```

## Change 29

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

## Change 30

Commit message:

Name catalogue entries, and give each contradiction its own error

An entry is called by its name, under the key name. Each way a
catalogue's entries contradict one another is a subclass of
InconsistentCatalogueError, and a refinement may no longer retire an
entry that an earlier one already retired. Reading the catalogue from a
notes branch the clone never fetched raises NotesBranchNotFetchedError
instead of reading as empty. A comment link takes its web_url from
HasWebUrl.

Made with AI assistance

File: `packages/notes/src/basstler/review_criteria/catalogue.py`

```diff
         for entry in self.entries:
             fault = self._refinement_fault(entry, parents)
             if fault is not None:
                 raise InconsistentCatalogueError(fault, entry.slug)
 
     @staticmethod
-    def _refinement_fault(
+    def _ensure_refinement_holds(
         entry: CatalogueEntry, parents: Mapping[str, str | None]
     ) -> CatalogueFault | None:
         """
         :param entry: An entry of the catalogue.
         :param parents: The slug each entry refines, by the entry's slug.
         :return: What is wrong with what *entry* refines, ``None`` when nothing is.
```