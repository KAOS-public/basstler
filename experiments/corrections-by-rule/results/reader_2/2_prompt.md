## Change 1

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

## Change 2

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

## Change 3

Commit message:

Count only successful opens, numbers given as arguments, the workspace's settings and the directories holding a suite's areas as no undeclared reads

Made with AI assistance

File: `packages/core/src/basstler/suite_reads.py`

```diff
         if directory is None and not posixpath.isabs(path):
             self.unplaced_paths.setdefault(process, []).append(path)
             return
         absolute = self.keep(
             path if directory is None else posixpath.join(directory, path)
         )
-        if call.call_name in ContentCall:
+        if call.call_name in ContentCall and not call.failed:
             self.opened_texts.add(absolute)
         if call.call_name == DirectoryChange.BY_PATH and call.succeeded:
             self.move(process, absolute)
 
     def completed_call(self, line: str) -> TracedCall | None:
         """
```

## Change 4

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

## Change 5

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

## Change 6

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

## Change 7

Commit message:

Keep which remote served the notes in the fetch itself

The fetch writes the notes and the serving remote's own ref together or not at
all, so the two cannot disagree and nothing outside git's refs is written. A
malformed index line is named by its text, since its number could be off.

Made with AI assistance

File: `packages/notes/src/basstler/personal_notes/branch.py`

```diff
             raise NotesBranchMissingError(
                 branch=self.location.branch,
                 attempted_remotes=tuple(self.candidate_remotes()),
             )
         return remote
 
-    @property
-    def fallback_remote_record(self) -> TextFile:
-        """
-        :return: The file naming the upstream remote the last fetch fell back to, there
-            only when it did.
-        """
-        return TextFile(
-            path=self.git.repository_state_path(
-                location=RepositoryStateLocation.NOTES_FALLBACK_REMOTE_RECORD
-            )
-        )
-
-    def record_serving_remote(self, *, remote: str) -> None:
+    def source_reference(self, *, remote: str) -> str:
         """
         Keep which remote served the branch, for :meth:`serving_remote`.
 
         :param remote: The candidate the branch was just fetched from.
         """
         record = self.fallback_remote_record
```

## Change 8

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

## Change 9

Commit message:

Give the network timeout only to runners a hook builds, and keep it in the notes worktrees

Release.git, the notes access read, the plan site's serve commands, the reviews
Action's run and a build a save starts build runners with no limit. The
worktrees the notes are written in take the checkout's runner, so the push of
merged items and review comments keeps its limit.

Part of #224.

Made with AI assistance

File: `packages/github/src/basstler/github/release_version.py`

```diff
         """:return: The version a repository with no release yet releases."""
         return ReleaseVersion(0, 1, 0)
 
     @property
     def git(self) -> GitCommandRunner:
         """:return: A runner for git in the checkout."""
-        return GitCommandRunner.with_network_timeout(self.checkout)
+        return GitCommandRunner(working_directory=self.checkout)
 
     @staticmethod
     def released(tags: str) -> list[ReleaseVersion]:
         """
         :param tags: Tag names, one per line.
         :return: The versions those that are release tags release.
```

## Change 10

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

File: `packages/hub/src/basstler/plan_site/user_service.py`

```diff
 
         :raises UserServiceInstallError: If there is no :attr:`controller` or it
             refuses.
         """
         missing = UserServiceInstallError(f"{self.controller} is not on PATH")
         if shutil.which(self.controller) is None:
-            raise missing
+            raise UserServiceInstallError(f"{self.controller} is not on PATH")
         self.write_definition()
         for words in self.starting_steps():
             answer = self.ask_controller(*words)
             if answer is None:
                 raise missing
             if answer.returncode != 0:
```

## Change 11

Commit message:

Take a suite that reads nothing through git as the example of one installing the changed code

The basstler suite reads the repository through git, so it runs for that reason first.

Made with AI assistance

File: `packages/core/tests/test_affected_tests.py`

```diff
             "packages/hub/tests",
             "packages/hub/src/basstler/plan_site/page.py",
             ChoiceRule.OWN_AREA,
         ),
         ("packages/hub/tests", "packages/hub/tests/test_page.py", ChoiceRule.OWN_AREA),
         (
-            "packages/basstler/tests",
-            "packages/hub/tests/test_page.py",
+            "packages/notes/tests",
+            "packages/core/tests/test_bash.py",
             ChoiceRule.OWN_AREA,
         ),
         ("packages/git/tests", "packages/hub/src/basstler/plan_site/page.py", None),
         ("packages/hub/tests", "plugin/skills/a/SKILL.md", ChoiceRule.DECLARED_READ),
         ("packages/hub/tests", "docs/index.md", None),
         ("test_support", "docs/index.md", ChoiceRule.DECLARED_READ),
```

## Change 12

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

## Change 15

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

File: `packages/rules/src/basstler/code_rules/pattern_building.py`

```diff
 
     exempt_modules: tuple[ShippedPath, ...] = (ShippedPath.REGULAR_EXPRESSION_MODULE,)
     """
     The module building every pattern.
     """
 
-    @classproperty
-    def checks_whole_file(cls) -> bool:
-        """
-        Every line, unlike :attr:`~basstler.code_rules.checker.CodeRuleChecker.checks_whole_file`'s
-        default, since no module but the exempt one holds a pattern written as text.
-        """
-        return True
-
     def is_exempt(self, path: Path) -> bool:
         """
         :param path: A file.
         :return: Whether it is one of :attr:`exempt_modules` in the ``basstler``
             package, whichever distribution of it is installed here.
         """
```

## Change 16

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

## Change 17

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

## Change 18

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

## Change 19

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

## Change 20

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

## Change 21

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

## Change 22

Commit message:

Report a suite as lost when a shard's pytest did not run all its tests

A run that stopped at a collection error, an internal error or a kill recorded
only part of what its tests read. Each record now says whether its pytest ran
every test, and the join treats a record that did not as missing.

Made with AI assistance

File: `packages/core/src/basstler/affected_tests.py`

```diff
     def joined_record(self, suite_directory: PurePosixPath) -> SuiteRecord | None:
         """
         :param suite_directory: A suite's directory, relative to the workspace's root.
         :return: What every shard of the suite read together; none when a shard wrote
             no record of it, so its reads are lost.
         """
-        records = [record for record in self.records if record.suite == suite_directory]
+        records = [
+            record
+            for record in self.records
+            if record.suite == suite_directory and record.ran_every_test
+        ]
         if len(records) != self.shard_count:
             return None
         return reduce(SuiteRecord.merged_with, records)
 
 
 # %% the command
```

## Change 23

Commit message:

Refuse outside a git work tree and list repositories as the script does

The command gave a traceback or rows where check-setup.sh says in one line that
nothing was checked, and put the rows about other repositories last.

Made with AI assistance

File: `packages/basstler/tests/hooks/test_check_setup.py`

```diff
         script_name=SetupPluginLocation.SETUP_CHECK_SCRIPT.name
     )
     script_interpreter = check_setup_repository.configuration_value(
         variable_name=ConfigurationVariable.PYTHON
     )
 
-    command = subprocess.run(
-        [sys.executable, "-m", "basstler", setup_app.name[0], "check"],
-        cwd=check_setup_repository.project_root,
-        env=check_setup_repository.runner_environment(
-            **{BasstlerVariable.PLUGIN_ROOT: str(check_setup_repository.plugin_root)}
-        ),
-        capture_output=True,
-        encoding="utf-8",
+    runs = SetupCheckRuns.in_directory(
+        repository=check_setup_repository, directory=check_setup_repository.project_root
     )
 
     # The script names its interpreter as a session calls it and a directory as Git Bash
     # writes it on Windows; the command names both by their native path.
     script_report = script.stdout.replace(
         f"installed for {script_interpreter}",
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

## Change 26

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

## Change 27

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

## Change 28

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

## Change 29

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

## Change 30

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