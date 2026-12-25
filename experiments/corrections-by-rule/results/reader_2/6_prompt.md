## Change 1

Commit message:

Clean what a service answered before a session start row lists it

A refusal's body holding a tab, a no-break or a zero-width space no longer
raises, which hid the status and the remedy. A step's own lines are still
checked.

The tests write the hub file under a path with forward slashes, name the
reason the access check gives, and declare the empty playbook where the
access check is not their subject.

Made with AI assistance

File: `packages/basstler/tests/hooks/test_session_start.py`

```diff
     (site_row,) = (
         row
         for row, line in enumerate(lines)
         if line.startswith(f"  {SummaryLine.PLAN_SITE}:")
     )
     access, workflow, removal = lines[site_row + 1 : site_row + 4]
-    assert access.startswith(
-        f"    {SiteAccessCheck.summary_label}: {NOT_CHECKED_PREFIX}"
-    )
+    with pytest.raises(TypeError) as untold:
+        site_repository.SiteRepository.from_dispatch_workflow(unreadable_workflow)
+    failure = SummaryRow.from_failure(SiteAccessCheck.summary_label, untold.value)
+    assert access == f"    {failure.summary_label}: {failure.line}"
     assert site_workflow_refresh.__name__ in workflow
     assert merge_workflow_removal.__name__ in removal
 
 
 # %% the local site's service
 
```

## Change 2

Commit message:

Move two added parts to where other branches add nothing

The examples and the test stay as they are; beside other pending changes to the
same files they no longer conflict.

Made with AI assistance

File: `test_support/basstler_testing/constants/paths.py`

```diff
     """
     A directory for each fixable checker, named after its class, holding one directory
     per example with a :class:`RuleFixExampleFile` of each kind.
     """
 
 
-class ProgramToFix(PathEnumeration):
-    """
-    Programs that break rules and print what each place that may be fixed gives, which
-    is to stay the same once they are fixed.
-    """
-
-    DIRECTORY = DatasetLocation.DIRECTORY / "programs-to-fix"
-    """
-    The directory holding them.
-    """
-
-    TEXT_FILES = DIRECTORY / "text-files.py"
-    """
-    Text and bytes read and written through functions and methods named alike.
-    """
-
-    FILE_URLS = DIRECTORY / "file-urls.py"
-    """
-    Paths, hosts and texts put after ``file://``.
-    """
-
-    UNPROVED_NAMES = DIRECTORY / "unproved-names.py"
-    """
-    Functions and methods named as those of files and paths, of what the program does
-    not prove to be one.
-    """
-
-
 class RuleFixExampleFile(StrEnum):
     """
     The files of one example of a fix.
     """
 
     BEFORE = "before.py"
```

## Change 3

Commit message:

Give a GitHub account and a Windows account one base

Account, in basstler-core, holds the name an account signs in with. GitHub's
account, renamed GitHubAccount, and WindowsAccount, which adds its domain, both
inherit it.

Made with AI assistance

File: `packages/hub/src/basstler/plan_site/logon_task.py`

```diff
 
 
 # %% the account
 
 
 @dataclass(frozen=True)
-class WindowsAccount:
+class WindowsAccount(Account):
     """
     A user's account on a Windows computer or in its domain.
     """
 
     domain: str
     """
```

## Change 4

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

## Change 5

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

File: `packages/rules/src/basstler/code_rules/checker.py`

```diff
             changed = None if self.staged is None else self.staged.of(path)
             found = [
                 violation
                 for checker in self.checkers
                 if path.match(checker.checked_file)
                 for violation in checker.violations(path)
-                if changed is None
-                or checker.checks_whole_file
-                or violation.touches(changed)
+                if changed is None or violation.touches(changed)
             ]
             violations.extend(sorted(found, key=lambda violation: violation.first_line))
         return violations
 
```

## Change 6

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

## Change 7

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

## Change 8

Commit message:

Read the title of the item directly

File: `packages/plan/src/basstler/plan/page.py`

```diff
     def heading(self, *, item: PlanItem) -> str:
-        return f"## {getattr(item, 'title')}"
+        return f"## {item.title}"
```

## Change 9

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

## Change 10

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

## Change 11

Commit message:

Fetch the notes with a git older than 2.31 too

A remote counts as the serving one only while its own ref equals the notes' ref,
so a fetch cut off between the two needs no atomic update to be told apart.

Made with AI assistance

File: `packages/notes/tests/personal_notes/test_branch.py`

```diff
 
     assert notes_branch(notes_repository).serving_remote() == str(
         notes_repository.notes_remote_path
     )
 
 
-def test_a_fetch_that_cannot_keep_the_serving_remote_leaves_the_notes_as_they_were(
-    notes_repository,
+@pytest.mark.parametrize("cut_off_remote_is_configured", [True, False])
+@pytest.mark.parametrize("notes_moved", [True, False])
+def test_a_fetch_cut_off_between_its_two_references_names_no_wrong_remote_as_known(
+    notes_repository, cut_off_remote_is_configured: bool, notes_moved: bool
 ):
     """
     The notes and the remote they came from are kept together or not at all.
     """
     branch = notes_branch(notes_repository)
     branch.fetch()
```

## Change 12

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

## Change 13

Commit message:

Count pytest's search for its configuration as a tool probe

Made with AI assistance

File: `packages/core/src/basstler/suite_reads.py`

```diff
             return False
         return (
             any(
                 part in ProbedName or ProbeMark.REVISION_RANGE in part for part in parts
             )
             or (len(parts) == 1 and path.name in self.argument_words)
-            or path / ProbedName.VIRTUAL_ENVIRONMENT in looked_up
+            or any(path / name in looked_up for name in ProbedName)
         )
 
     @property
     def read_paths(self) -> list[PurePosixPath]:
         """
         Each of :attr:`paths` but the :attr:`tool_probes`, relative to the root, in
```

## Change 14

Commit message:

Test a repository timing out beside others that answer

Made with AI assistance

File: `packages/plan/tests/plan/test_merged_items.py`

```diff
     first_path = notes_root_holding(plan, tmp_path)
     other_repository = Repository.parse("an-owner/another-repository")
     other_manifest = PlanManifest(
         {
             **plan.manifest.content,
             ManifestKey.IDENTIFIER.key: "another-plan",
-            ManifestKey.DEFAULT_REPOSITORY.key: other_repository.full_name,
+            ManifestKey.DEFAULT_REPOSITORY.key: "an-owner/another-repository",
         }
     )
     other_path = first_path.parent.parent / "another-plan" / PlanDocument.MANIFEST
     other_path.parent.mkdir()
     other_manifest.write(other_path)
     other_reference = PullRequestReference(
```

## Change 15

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

## Change 16

Commit message:

Compare the command's and the script's rows in one form of path

Git Bash writes /tmp/... for what Python names D:/... on Windows.

Made with AI assistance

File: `packages/basstler/tests/hooks/test_check_setup.py`

```diff
             **{BasstlerVariable.PLUGIN_ROOT: str(check_setup_repository.plugin_root)}
         ),
         capture_output=True,
         encoding="utf-8",
     )
 
-    # The script names its interpreter as a session calls it, the command by its path.
-    assert command.stdout.splitlines() == [
-        row.replace(
-            f"installed for {script_interpreter}",
-            f"installed for {Path(sys.executable).as_posix()}",
+    # The script names its interpreter as a session calls it and a directory as Git Bash
+    # writes it on Windows; the command names both by their native path.
+    script_report = script.stdout.replace(
+        f"installed for {script_interpreter}",
+        f"installed for {Path(sys.executable).as_posix()}",
+    )
+    for directory in (
+        check_setup_repository.plugin_root,
+        check_setup_repository.project_root,
+    ):
+        script_report = script_report.replace(
+            BashPath(path=directory).text, directory.as_posix()
         )
         for row in script.stdout.splitlines()
     ]
     assert (
         command.returncode
         == script.returncode
```

## Change 17

Commit message:

Say what the access check looked at, and test its wordless last line

The notes a plan save reads may name a site while the configured remote, where
the build start looks, does not. The status moves to the command's own table.

Made with AI assistance

File: `packages/hub/src/basstler/plan_site/build_start.py`

```diff
         printed is the answer; :attr:`StackExitCode.PLAN_SITE_UNRESOLVED` when there is
         no site repository to reach.
     """
     site = recorded_site()
     if site is None:
         logger.info(
-            "the notes a plan save reads name no repository the plan site is built in, "
-            "so it starts no build"
+            "no repository the plan site is built in was found on the configured notes "
+            "remote, so a plan save starts no build"
         )
         return StackExitCode.PLAN_SITE_UNRESOLVED
     missing = SiteAccess(site=site).missing_access(
         client=GitHubRestClient(), in_cloud_session=ClaudeCodeVariable.REMOTE.is_true()
     )
     if missing is not None:
```

## Change 18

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

## Change 19

Commit message:

Fill in the git identity where another session completed the package

It stayed "not checked" until the next start when nothing was left to install
by the time the steps looked.

Made with AI assistance

File: `packages/basstler/tests/hooks/test_session_start.py`

```diff
     :param checked_file: What the package needs to tell whose session it is.
     :param stub_bin: Holds the ``uv`` that installs *checked_file*.
     :return: The finished session-start.sh process.
     """
     repository.replace_package_module(
         module=git_identity,
-        stand_in=DatasetLocation.GIT_IDENTITY_AFTER_AN_INSTALL_STUB,
+        stand_in=module_stub,
     )
     repository.record_complete_package()
     repository.clear_local_git_identity()
     stub_bin.install(executable_name=PackageManager.UV)
     return run_with_playbook(
         repository,
```

## Change 20

Commit message:

Go on with the session start when its records cannot be kept

Keeping records of CLAUDE.local.md could end the whole session start, without a
summary: a file that is not UTF-8 stopped macOS's tr, and a record that cannot be
written, or a directory of that name, stopped the script. The start now goes on, and
says when it could not record what it wrote.

The two other lines say that the file may hold unsaved edits, since at the first
start after an update nothing tells whether it was edited.

Made with AI assistance

File: `packages/basstler/tests/hooks/test_unsaved_local_instructions.py`

```diff
     Loading the notes again is worth less than the edits.
     """
     start_session(session_repository)
     path = local_instructions(session_repository)
     edited = EDIT + TextFile(path=path).read()
     TextFile(path=path).write(text=edited)
-    git_directory = session_repository.project_root / ".git"
-    in_the_way = git_directory / WorktreeStateLocation.UNSAVED_LOCAL_INSTRUCTIONS
+    in_the_way = state_path(
+        session_repository, WorktreeStateLocation.UNSAVED_LOCAL_INSTRUCTIONS
+    )
     TextFile(path=in_the_way).write(text="a file, not a directory\n")
 
     output = start_session(session_repository)
 
     assert TextFile(path=path).read() == edited
     assert summary_value(output, SummaryLine.UNSAVED_EDITS).startswith(
```

## Change 21

Commit message:

Name the constructor for what it reads

File: `packages/git/src/basstler/git/branch_state.py`

```diff
     @classmethod
-    def of(cls, *, branch: Branch) -> BranchState:
+    def from_branch(cls, *, branch: Branch) -> BranchState:
         """
         :param branch: The branch to read.
         """
         return cls(head=branch.head, base=branch.base)
```

## Change 22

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

## Change 23

Commit message:

Take the build state before choosing a page's build, and hide an older failure

Made with AI assistance

File: `packages/hub/src/basstler/plan_site/local_server.py`

```diff
     def send_page(self, status: HTTPStatus, page: str) -> None:
         """
         :param status: The answer's status.
         :param page: The built page, which the build's status is added to.
         """
         site = self.server.site
-        state = site.state
         build_status = TemplatePage.render_named_template(
             SiteTemplate.LOCAL_BUILD_STATUS.name,
             built_at=(
                 site.built_at.astimezone().strftime("%Y-%m-%d %H:%M:%S")
                 if site.built_at is not None
                 else None
```

## Change 24

Commit message:

Remove an environment only while holding its install lock

An environment is looked at again right before it is removed, and no install can begin
meanwhile. Each is handled on its own: one that cannot be looked at or removed is
named beside those that were, and one that is already gone is no fault.

Made with AI assistance

File: `packages/notes/src/basstler/setup/package_steps.py`

```diff
                 home=BasstlerHome.from_current_user()
             )
             if environment.is_abandoned()
         )
         return lambda: self.remove(environments=abandoned)
 
-    def remove(self, *, environments: tuple[PackageEnvironment, ...]) -> StepReport:
+    def remove(self, *, looks: tuple[EnvironmentAttempt, ...]) -> StepReport:
         """
         :param environments: The environments to remove.
         :return: The row naming each.
         """
         for environment in environments:
             environment.remove()
```

## Change 25

Commit message:

Say on the plan page when a repository can be checked again

A page told its reader to run a command again. A wait or a renewal time with
too many digits stopped the read; it now counts as unknown. New tests cover a
429 on the first read of a repository, and a limit that is not used up.

Made with AI assistance

File: `packages/github/tests/github/test_pull_request_source.py`

```diff
     """
     source = GitHubPullRequestSource(client=RecordedGitHubClient())
     failure = source.read_failure_of(repository=UPSTREAM_REPOSITORY)
     assert failure.error_message() in capsys.readouterr().err
 
 
-def test_a_repository_met_by_the_rate_limit_is_not_checked_rather_than_unreadable():
+@pytest.mark.parametrize("status", [HTTPStatus.FORBIDDEN, HTTPStatus.TOO_MANY_REQUESTS])
+def test_a_repository_met_by_the_rate_limit_is_not_checked_rather_than_unreadable(
+    status: HTTPStatus,
+):
     """
     The limit says nothing about whether the repository can be read.
     """
     details = RequestLine.get(target=f"/{ELSEWHERE_PULL_REQUEST.repository.api_path}")
     server = RecordingApiServer(
         responses={str(details): CannedResponse.rate_limited(headers={})}
```

## Change 26

Commit message:

Tell the local site's viewer when the sessions' plugin is behind the site

Each session start records the release and source of the plugin it runs
(marketplace, account copy, cloud, checkout or another directory) in
basstler's home, as SessionPluginRecord. When the site runs a newer release
than that plugin, its page names both and the step that updates that kind of
plugin, and the Update button asks before moving the site past it. basstler's
home directory is now resolved once, by BasstlerHome in the notes package.

Made with AI assistance

File: `packages/hub/tests/plan_site/test_release_update.py`

```diff
     tmp_path: Path, monkeypatch: pytest.MonkeyPatch
 ):
     """
     Where no ``uv`` is on ``PATH`` or in basstler's home, nothing can install a release.
     """
     monkeypatch.setenv("PATH", str(tmp_path / "empty"))
-    environment = {SiteBasstlerVariable.HOME: str(tmp_path / "home")}
+    environment = {SetupBasstlerVariable.HOME: str(tmp_path / "home")}
 
     installer = ReleaseInstaller.for_running_service(
         running_service(tmp_path), MOVE_ARGUMENTS, environment
     )
 
     assert installer is None
```

## Change 27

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

## Change 28

Commit message:

Take DataclassInstanceEnum from krrood-core 26.12 instead of a copy

krrood-core 26.12.0 ships krrood.patterns.dataclass_instance_enumeration, the
module basstler had copied, so core requires that release and drops the copy,
its exceptions and its tests.

Made with AI assistance

File: `packages/core/src/basstler/exceptions.py`

```diff
     def error_message(self) -> str:
         first, second = self.fields
         return f"{self.model}.{first} and {self.model}.{second} both read {self.key!r}"
 
     def suggest_correction(self) -> str:
         return "Give one of the fields the key it should read instead as its alias."
-
-
-# %% enumerations of dataclass instances
-
-
-@dataclass(kw_only=True)
-class MixedInDataclassMissingError(DataclassException, TypeError):
-    """
-    Raised when an enumeration of dataclass instances mixes in no dataclass.
-    """
-
-    enumeration: type
-    """
-    The enumeration that was defined.
-    """
-
-    def error_message(self) -> str:
-        return (
-            f"{self.enumeration.__name__} mixes in no dataclass whose instances its "
-            f"members could be."
-        )
-
-    def suggest_correction(self) -> str:
-        return (
-            f"Mix a dataclass in before the enumeration base, as in "
-            f"class {self.enumeration.__name__}(MyDataclass, DataclassInstanceEnum)."
-        )
-
-
-@dataclass(kw_only=True)
-class MemberValueNotAnInstanceError(DataclassException, TypeError):
-    """
-    Raised when a member of an enumeration of dataclass instances is written as
-    something other than an instance of the dataclass the enumeration mixes in.
-    """
-
-    enumeration: type
-    """
-    The enumeration that was defined.
-    """
-
-    member_value: Any
-    """
-    The value written for the member.
-    """
-
-    dataclass_type: type
-    """
-    The dataclass the enumeration mixes in.
-    """
-
-    def error_message(self) -> str:
-        return (
-            f"A member of {self.enumeration.__name__} is written as "
-            f"{self.member_value!r}, not as an instance of "
-            f"{self.dataclass_type.__name__}."
-        )
-
-    def suggest_correction(self) -> str:
-        return (
-... 3 more lines
 
```

## Change 29

Commit message:

Test that the site workflow's write is waited for once it has begun

Also covered: a step still running at the deadline names its command, and the rows
about the site's repository are printed once. A publication's git commands no longer
take a network timeout nobody passes, and the local service's row reads its command
from the step.

Made with AI assistance

File: `packages/hub/src/basstler/plan_site/site_workflow_refresh.py`

```diff
             return None
         write = clone_publication(
             BasstlerSource.LATEST_RELEASE.value, self.site.repository.full_name
         ).prepare_site_workflow_refresh()
         return None if write is None else lambda: self.outcome_of(write=write)
 
-    def outcome_of(self, *, write: Callable[[], None]) -> str:
+    def write_and_describe(self, *, write: Callable[[], None]) -> str:
         """
         :param write: What writes the current site workflow.
         :return: What was written, once it is.
         """
         write()
         return (
```

## Change 30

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