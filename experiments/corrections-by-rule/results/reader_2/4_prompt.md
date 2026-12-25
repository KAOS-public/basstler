## Change 1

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

## Change 2

Commit message:

Follow a pointer only to a network address or a remote of the clone

A pointer names a repository by its network address or by a remote of the clone. A
path belongs in a person's own git config or variable, where it is taken as before.

Made with AI assistance

File: `packages/basstler/tests/hooks/test_saves_to_the_named_notes.py`

```diff
     name_by_a_pointer_not_followed,
 ]
 """
 Every way to name the notes repository.
 """
 
-Naming = Callable[[ProjectWithNotesElsewhere], None]
+Naming = Callable[[ProjectWithNotesElsewhere], str]
 """
 One of :data:`NAMINGS`.
 """
 
 
 # %% a notes repository that cannot be reached
```

## Change 3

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

## Change 4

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

## Change 5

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

## Change 6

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

## Change 7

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

## Change 8

Commit message:

Repeat why an install failed at the next hooks, not the install

Two hooks started together after a pull install once.

Made with AI assistance

File: `packages/basstler/tests/hooks/test_basstler_entry_point.py`

```diff
     assert not call_log.exists()
 
 
 # %% a clone whose declarations changed since the install
 
 
-def test_a_hook_installs_once_what_a_pull_registers(
+@dataclass(frozen=True, kw_only=True)
+class PulledClone:
+    """
+    A clone the plugin runs from, installed and then pulled to a commit that declares an
+    entry point more.
+    """
+
+    repository: ScratchRepository
+    """
+    The scratch repository whose plugin runs from the clone.
+    """
+
+    installed_entry_points: Path
+    """
+    The entry points the environment has installed, which the ``uv`` stub brings up to
+    date.
+    """
+
+    call_log: Path
+    """
+    The file the ``uv`` stub logs its invocations to.
+    """
+
+    executable_search_path: str
+    """
+    A ``PATH`` finding the ``uv`` stub.
+    """
+
+    def run_hook(self, **environment: str) -> subprocess.CompletedProcess[str]:
+        """
+        :param environment: Variables to set for the run.
+        :return: The finished hook.
+        """
+        return run_entry_point(
+            self.repository,
+            PackageModuleCommand.hook_flag,
+            MODULE_WITH_HELP,
+            "--help",
+            **{
+                PythonVariable.IMPORT_PATH: str(
+                    self.installed_entry_points.parent.parent
+                ),
+                SearchPathVariable.EXECUTABLE_SEARCH_PATH: self.executable_search_path,
+                StubVariable.UV_CALL_LOG: str(self.call_log),
+                StubVariable.UV_WATCHED_FILE: str(
+                    InstalledRegistrations.AFTER_THE_PULL.value
+                ),
+                StubVariable.UV_WATCHED_FILE_COPY: str(self.installed_entry_points),
+                **environment,
+            },
+        )
+
+    @property
+    def install_count(self) -> int:
+        """
+        How often the package was installed since the pull.
+        """
+        return len(TextFile(path=self.call_log).read().splitlines())
+
+
+... 28 more lines
     entry_point_repository: ScratchRepository,
     stub_bin: ExecutableStubDirectory,
     tmp_path: Path,
 ):
     """
     An entry point the clone declares since the install takes effect at the next hook,
```

## Change 9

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

## Change 10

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

## Change 11

Commit message:

Freeze the released version, which is only read

File: `packages/build/src/basstler/build/released_version.py`

```diff
 # %% the version
 
 
-@dataclass(kw_only=True)
+@dataclass(frozen=True, kw_only=True)
 class ReleasedVersion:
     """
     A version that was released.
     """
 
     tag: GitTag
```

## Change 12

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

## Change 13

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

## Change 14

Commit message:

Remember which remote the notes were fetched from instead of asking again

A remote that refused the connection read as one without the notes branch, so
the session's page could name the upstream's repository. The hooks' fetch and
the package's now record a fallback to the upstream, and nothing is asked again.

The page is named by the URL the clone configures, as the hooks do. The index of
branches may hold a blank line, and a malformed one is named.

Made with AI assistance

File: `packages/hub/tests/plan_site/test_session_page.py`

```diff
     """
     fetch_notes(fork_checkout, SITE.site_url)
     GitCommandRunner(working_directory=fork_checkout.project_root).run(
         "remote", "set-url", RemoteName.ORIGIN, str(fork_checkout.fork_path)
     )
 
-    assert session_place(fork_checkout).page_url(site=SITE) == (SITE.site_url)
+    assert session_notes(fork_checkout).page_url(site=SITE) == (SITE.site_url)
+
+
+def test_links_the_repository_the_clone_configures_not_git_s_rewrite_of_it(
+    fork_checkout: ForkCheckout,
+):
+    """
+    The site files the plans under the owner the notes remote was given with.
+    """
+    notes = fetch_notes(fork_checkout, SITE.site_url)
+    git = GitCommandRunner(working_directory=fork_checkout.project_root)
+    configured = git.configured_remote_url(remote=RemoteName.ORIGIN)
+    rewritten = configured.replace(notes.owner, "another-owner")
+    git.run("config", f"url.{rewritten}.insteadOf", configured)
+
+    assert Remote(git=git, location=RemoteName.ORIGIN).url == rewritten
+    assert session_notes(fork_checkout).page_url(site=SITE) == (
+        SITE.repository_url(repository=notes)
+    )
 
```

## Change 15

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

## Change 16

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

## Change 17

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

## Change 18

Commit message:

Test that quick tests are split by count and left out of the joined record

Made with AI assistance

File: `test_support/basstler_testing/test_recorded_durations.py`

```diff
 
     assert earlier.merged_with(later) == RecordedDurations(
         {"suite.py::test_kept": 1.0, "suite.py::test_rerun": 3.0}
     )
 
 
-def test_the_command_joins_the_records_of_the_shards_into_one(tmp_path: Path):
+@pytest.mark.parametrize("seconds", [{}, {"suite.py::test_case": 0.0}], ids=str)
+def test_a_test_with_no_record_or_a_quicker_one_weighs_as_a_quick_test(seconds):
+    assert (
+        RecordedDurations(seconds).seconds_of("suite.py::test_case")
+        == QUICK_TEST_SECONDS
+    )
+
+
+def test_the_slow_tests_of_a_record_leave_the_quick_ones_out():
+    record = RecordedDurations(
+        {
+            "suite.py::test_slow": QUICK_TEST_SECONDS,
+            "suite.py::test_quick": QUICK_TEST_SECONDS / 2,
+        }
+    )
+
+    assert record.slow_tests() == RecordedDurations(
+        {"suite.py::test_slow": QUICK_TEST_SECONDS}
+    )
+
+
+def test_the_command_joins_the_slow_tests_of_the_shards_into_one_record(tmp_path: Path):
     shards = [
         RecordedDurations({"suite.py::test_first": 1.0}),
         RecordedDurations({"suite.py::test_second": 2.0}),
     ]
     inputs = [tmp_path / f"shard-{index}.json" for index in range(len(shards))]
     for shard, path in zip(shards, inputs, strict=True):
```

## Change 19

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
     RECORDED_PULL_REQUEST_NUMBER,
     UPSTREAM,
     Example,
     failing_job_identifier,
 )
 
-FORK_PULL_REQUEST = 42
+FORK_PULL_REQUEST = PullRequestReference(FORK, 42)
 """
 The fork pull request whose upstream review is mirrored.
 """
 
 OTHER_FORK_PULL_REQUEST = 43
 """
```

## Change 20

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

## Change 21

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

## Change 22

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

## Change 23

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

## Change 24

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

## Change 25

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

## Change 26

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

## Change 27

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

## Change 28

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

## Change 29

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

## Change 30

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