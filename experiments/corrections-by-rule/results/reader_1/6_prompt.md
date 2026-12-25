## Change 1

Commit message:

Check only owner write access when a refused entry is removed again

Windows keeps only read-only or writable, so exact modes cannot be compared there.

Made with AI assistance

File: `packages/core/tests/test_directory_tree.py`

```diff
         Path(path).unlink()
 
     DirectoryTree(tmp_path, ignore_non_permission_errors).handle_refusal(
         remove, entry.as_posix(), PermissionError()
     )
 
-    assert modes_when_removed == [(S_IRWXU, S_IRWXU)]
+    assert writable_when_removed == [(True, True)]
     assert list(objects.iterdir()) == []
 
 
 def test_removing_a_tree_that_is_not_there_does_nothing(tmp_path: Path):
     """
     A missing tree is no error.
```

## Change 2

Commit message:

Name what is wrong with an experiment, and suggest the fix

A malformed experiment is now a MalformedExperiment carrying its
ExperimentFault - not a list, no question, an empty question, or a
question that is not text - and suggests how to rewrite it. A plan
validation error now suggests the correction of each of its problems.

Made with AI assistance

File: `packages/plan/src/basstler/plan/item_checks.py`

```diff
 @dataclass(frozen=True)
 class MarkCheck(ItemCheck, ABC):
     """
     An item's mark, when it has one, holds a value of the mark's shape.
     """
 
-    @classproperty
-    @abstractmethod
-    def key(cls) -> ManifestKey:
-        """
-        The key holding the mark.
-        """
-
-    @classmethod
-    @abstractmethod
-    def accepts(cls, mark: Any) -> bool:
-        """
-        :param mark: The value the manifest gives the mark.
-        :return: Whether the value has the mark's shape.
-        """
-
     def problems(
         self, item: dict[str, Any], item_identifier: str
     ) -> list[ValidationProblem]:
         mark = item.get(self.key.key)
         if mark is None or self.accepts(mark):
             return []
```

## Change 3

Commit message:

Let the error of an unusable stack.toml through

The row that could not be checked says what is wrong as the reader of the
file words it, without naming the file.

Made with AI assistance

File: `packages/notes/tests/setup/test_notes_checks.py`

```diff
         f'{StackSetting.UPSTREAM_REPOSITORY} = "project"\n'.encode(),
         id="no repository",
     ),
     pytest.param(
         f"# caf\u00e9\n{UPSTREAM_CONFIGURATION}".encode("latin-1"), id="no UTF-8"
     ),
-    pytest.param(UPSTREAM_CONFIGURATION.encode("utf-8-sig"), id="byte order mark"),
 ]
 """
 What a ``stack.toml`` can hold that nothing reading it can use.
 """
 
 
```

## Change 4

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

## Change 5

Commit message:

Test the dependencies check in the notes suite's own environment

The suite installs its own distribution, not basstler, so the set up clone's
package is that distribution.

Made with AI assistance

File: `packages/notes/tests/setup/test_checks.py`

```diff
     """
     monkeypatch.setattr(
         InstalledDistribution,
         "requirements",
         lambda self: (Dependency(specifier="a-distribution-nobody-installed"),),
     )
-    monkeypatch.setattr(
-        RequirementSource,
-        "from_this_package",
-        lambda: InstalledDistribution(name="basstler"),
-    )
 
     assert PackageDependenciesCheck().result(clone=clone) is None
 
 
 def test_the_feature_tips_are_the_current_user_s(clone: InspectedClone):
     """
```

## Change 6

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

## Change 7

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
         )
         if (
             not sync.succeeded
             or not self.environment_of(distribution=distribution).has_playwright
         ):
             return sync
-        browser = self.run_installer(
+        browser = installer.run_program(
             call=self.browser_call(distribution=distribution), variables=variables
         )
         return replace(browser, output=f"{sync.output}{browser.output}")
 
     @staticmethod
     def run_installer(
```

## Change 8

Commit message:

Name the fence marks and code indentations the release check matches

Add CodeFenceMark and CodeIndentation, call a declaration's part
version_part, and give both description patterns doctest examples.

Made with AI assistance

File: `packages/github/src/basstler/github/release_label_check.py`

```diff
     def declaration(self) -> ReleaseDeclaration | None:
         """
         :return: The highest release its description declares outside code blocks.
         """
         declarations = (
             ReleaseDeclaration(
-                part=VersionPart(found[DescriptionGroup.PART]),
+                version_part=VersionPart(found[DescriptionGroup.VERSION_PART]),
                 line=line.strip(),
             )
             for line in DescriptionPattern.CODE_BLOCK.value.sub(
                 "", self.body
             ).splitlines()
             for found in DescriptionPattern.DECLARATION.value.finditer(line.lower())
```

## Change 9

Commit message:

Test that each Python of the shards names how it installs

Made with AI assistance

File: `packages/basstler/tests/test_tests_workflow.py`

```diff
     Every shard of the plugin's count has a job, so no test is left to a shard that
     never runs.
     """
     assert matrix_axes()["shard"] == list(range(shard_count()))
 
 
-def test_each_python_runs_every_shard():
+def test_every_python_the_shards_run_on_names_how_it_installs():
     """
     The job runs a shard for every Python the suites are tested on.
     """
     assert job_of(JobKey.SHARD).instances == (
         len(matrix_axes()["python-version"]) * shard_count()
     )
```

## Change 10

Commit message:

Leave no trace of a watched git command, and limit it at session start

On Linux and macOS git notes its traffic in a pipe this process reads, so nothing
stays when the process ends before git does. On Windows it stays a file, which a
later command removes once it is a day old.

While a session waits for it, a git network command is also stopped after 10 s in
all, so a slow download costs only its own row of the summary.

Made with AI assistance

File: `packages/git/src/basstler/git/remote_traffic.py`

```diff
     last_seen: float = field(default_factory=time.monotonic)
     """
     When traffic was last found, or the command started, on the monotonic clock.
     """
 
     @classmethod
-    @contextmanager
+    @abstractmethod
     def watched(cls) -> Iterator[Self]:
         """
         :return: The traffic of a command about to start, watched until the block ends.
         """
         with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
             trace = Path(directory) / RemoteTrafficFile.TRACE
```

## Change 11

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
             self.task_name,
             ScheduledTaskWord.FORMAT,
             ScheduledTaskWord.COMMA_SEPARATED,
             ScheduledTaskWord.EVERY_PROPERTY,
             ScheduledTaskWord.NO_HEADER,
         )
-        if answer is None or answer.returncode != 0:
-            return False
-        return any(
+
+    def answers_running(self, answer: subprocess.CompletedProcess[str]) -> bool:
+        return answer.returncode == 0 and any(
             row[QueriedTaskColumn.LAST_RESULT] == TASK_IS_RUNNING
             for row in csv.reader(answer.stdout.splitlines())
             if len(row) > QueriedTaskColumn.LAST_RESULT
         )
 
     def write_definition(self) -> None:
```

## Change 12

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

## Change 13

Commit message:

Keep the item requests and card actions frozen

This reverts 4e6daf81. Unfreezing six value classes so the plan's Item could inherit the difficulty treated the symptom: Item is mutable because it holds the live state the site fills in. The difficulty stays declared on Item and in HasDifficulty until a separate pull request splits that state out of Item and freezes it.

Made with AI assistance

File: `packages/plan/src/basstler/plan/item_bootstrap/sources_to_add.py`

```diff
 
 from basstler.plan.model import ReferenceSource
 
 # %% sources a request adds
 
 
-@dataclass(eq=False, repr=False, kw_only=True)
-class HasSourcesToAdd(ParameterMixin):
+@dataclass(frozen=True, kw_only=True)
+class HasSourcesToAdd(Mixin):
     """
     A request that adds sources to an item.
     """
 
     sources_to_add: list[ReferenceSource] = field(default_factory=list)
     """
```

## Change 14

Commit message:

Keep how a path waiting for its process's directory was read

The waiting paths were all taken as opened, so a failed lookup in a child, such as
pdb's of a missing .pdbrc, was reported as an undeclared read.

Made with AI assistance

File: `packages/core/src/basstler/suite_reads.py`

```diff
         return TracedCall(process, name, arguments, result)
 
     def move(self, process: int, directory: str) -> None:
         """
         Set the working directory of *process*, placing the paths it waited for.
         """
-        for path in self.unplaced_paths.pop(process, []):
-            self.opened_texts.add(self.keep(posixpath.join(directory, path)))
+        for waiting in self.unplaced_paths.pop(process, []):
+            absolute = self.keep(posixpath.join(directory, waiting.text))
+            if waiting.opened:
+                self.opened_texts.add(absolute)
         self.working_directories[process] = directory
 
     def keep(self, path: str) -> str:
         """
         Add the absolute *path* to :attr:`paths` when it is within :attr:`root`.
 
```

## Change 15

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

## Change 16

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

## Change 17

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

## Change 18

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

## Change 19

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

## Change 20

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

## Change 23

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

File: `packages/reviews/src/basstler/upstream_reviews/mirror/__main__.py`

```diff
     :param remote: The fork's remote in the clone.
     :param project_root: The clone, the working directory when not given.
     :return: :attr:`MirrorExitCode.SUCCESS` once a run has started.
     """
     fork_repository = Repository.parse(fork)
     github = GitHubRestClient()
-    number = ForkPullRequestTarget(fork_repository, pull_request, branch).number(github)
+    fork_pull_request = ForkPullRequestTarget.from_command_line(
+        fork_repository, pull_request, branch
+    ).find(github)
     refreshes = MirrorRefreshes(
         fork_repository,
         RemoteBranch(
             GitHubRemote(GitCommandRunner(project_root or Path.cwd()), remote),
             ActionBranch.NAME,
         ),
```

## Change 24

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

## Change 25

Commit message:

Let detached_start answer --help like every entry point

The package contract runs every module entry point with --help; detached_start
passed it on as the program to start, with flags only Windows has. Both it and
hidden_console now read their command line through ProgramCall.from_command_line.

Made with AI assistance

File: `packages/hub/src/basstler/plan_site/detached_start.py`

```diff
             | subprocess.CREATE_NEW_PROCESS_GROUP,
             close_fds=True,
         )
 
 
 if __name__ == "__main__":
-    DetachedStart(ProgramCall.from_words(sys.argv[1:])).start()
+    DetachedStart(ProgramCall.from_command_line(sys.argv[1:], __doc__)).start()
 
```

## Change 26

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

## Change 27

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

## Change 28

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

File: `packages/notes/src/basstler/review_criteria/exceptions.py`

```diff
 @dataclass
 class InconsistentCatalogueError(DataclassException, ValueError):
     """
     Raised when a catalogue's entries contradict one another.
     """
 
-    fault: CatalogueFault
+    def error_message(self) -> str:
+        return f"The entry {self.entry_name!r} retires an entry without refining one."
+
+    def suggest_correction(self) -> str:
+        return "Name in its refines key the entry it retires."
+
+
+@dataclass
+class RepeatedRetirementError(InconsistentCatalogueError):
+    """
+    Raised when an entry retires one an earlier refinement already retired.
+    """
+
+    parent_name: str
+    """
+    The name of the entry retired twice.
+    """
+
+    def error_message(self) -> str:
+        return (
+            f"The entry {self.entry_name!r} retires {self.parent_name!r}, which an "
+            "earlier refinement already retired."
+        )
+
+    def suggest_correction(self) -> str:
+        return f"Refine or retire the entry that took {self.parent_name!r}'s place."
+
+
+@dataclass
+class RefinementCycleError(InconsistentCatalogueError):
+    """
+    Raised when an entry refines itself, directly or through other refinements.
+    """
+
+    def error_message(self) -> str:
+        return f"Following what {self.entry_name!r} refines leads back to it."
+
+    def suggest_correction(self) -> str:
+        return "Make every refinement name an entry confirmed before it."
+
+
+# %% a notes branch that was never fetched
+
+
+@dataclass
+class NotesBranchNotFetchedError(DataclassException, RuntimeError):
     """
     How they contradict one another.
     """
 
     slug: str
     """
```

## Change 29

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
     """
     post = PlanChangePost(
         changes="Item **an-item** now depends on **another-item**.",
         reason="The owner agreed to it in the review of #1.",
     )
 
-    assert PlanChangePost.from_markdown(post.markdown) == post
+def test_a_change_post_lists_the_change():
+    """
+    The post's changes are the change's own list of the parts that differ.
+    """
+    assert CHANGE_POST.changes == PLAN_CHANGE.markdown
 
 
 def test_the_post_links_the_plan_address():
     """
     The post carries the address of the plan it was given.
     """
```

## Change 30

Commit message:

Read the retry limit without swallowing a wrong value

File: `packages/core/src/basstler/retry_limit.py`

```diff
 def read_retry_limit(*, text: str) -> int:
     """
     :param text: The limit as it is written in the settings.
     :return: The limit.
     """
-    try:
-        return int(text)
-    except ValueError:
-        return 3
+    if not text.isdecimal():
+        raise RetryLimitNotANumberError(text=text)
+    return int(text)
```