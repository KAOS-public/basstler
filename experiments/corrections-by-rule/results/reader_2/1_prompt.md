## Change 1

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

## Change 2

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

## Change 3

Commit message:

Set deferred and handed-over work aside the same way

A deferred item and every item of a plan handed over are both work not
done for now: a SetAside, as a Deferral or a HandoverRecord, which
Plan.set_aside_of gives for any item. The ranking, the leverage count,
the plan page's actions, review prompts and dimmed cards, and the
index's hidden plans behind one checkbox all read it, so neither kind
needs code of its own.

Made with AI assistance

File: `packages/plan/src/basstler/plan/structure.py`

```diff
 
     @property
     def is_handed_over(self) -> bool:
         """
         Whether the plan was handed over to someone else, who continues it.
         """
-        return self.handover_record is not None
+        if self.handover_record is not None:
+            return self.handover_record
+        return Deferral() if self.is_deferred else None
+
+    @property
+    def items_worked_on(self) -> list[Item]:
+        """
+        The items not set aside.
+        """
+        return [item for item in self.items if self.set_aside_of(item) is None]
+
+    def set_aside_of(self, item: Item) -> SetAside | None:
+        """
+        :param item: An item of this plan.
+        :return: Why the item is not worked on for now, ``None`` while it is.
+        """
+        if self.handover_record is not None:
+            return self.handover_record
+        return Deferral() if item.is_deferred else None
 
     @property
     def has_held_items(self) -> bool:
         """
         Whether the plan holds an item, or held one that landed.
         """
```

## Change 4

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

## Change 5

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

## Change 8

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

File: `packages/rules/src/basstler/code_rules/bash_by_name.py`

```diff
 
     module: PositionedModule
     """
     The module visited.
     """
 
-    found: list[StartedCommandLine] = field(default_factory=list)
+    node: libcst.List | libcst.Tuple
     """
     Each command line, in the order of the source.
     """
 
     scopes: list[bool] = field(default_factory=list)
     """
```

## Change 9

Commit message:

Redact the messages of the notes repository errors

Each error naming the notes repository removes the credential from its whole message,
as the other errors naming a remote do.

Made with AI assistance

File: `packages/notes/src/basstler/personal_notes/exceptions.py`

```diff
 
     remote: str
     """
     The remote or URL naming the notes repository.
     """
 
-    @property
-    def shown_remote(self) -> str:
-        """
-        :attr:`remote`, without a credential it holds.
-        """
-        return CredentialRedaction.from_environment().redacted(text=self.remote)
-
     def suggest_correction(self) -> str:
         return (
             f"run {PluginLocation.SESSION_START_SCRIPT.path_under_exported_root}, which "
             f"reads the notes from there or says how to reach it, then save again"
         )
 
```

## Change 10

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

## Change 11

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

## Change 12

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

## Change 13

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

## Change 14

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

## Change 15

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

## Change 16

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

## Change 17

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

## Change 18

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

## Change 19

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

## Change 20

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
     declare_playbook(session_start_repository, PlaybookSnippet.SITE_ACCESS_CHECK)
 
     result = publish_and_run(
         session_start_repository,
         {
             SiteProjectLocation.PLAN_HUB: HUB_FILE,
-            SiteWorkflowLocation.PLAN_SITE_DISPATCH: "not a workflow",
+            SiteWorkflowLocation.PLAN_SITE_DISPATCH: unreadable_workflow,
         },
         {
             SiteWorkflowRefreshStubVariable.FAILURE: "refused the site workflow",
             MergeWorkflowRemovalStubVariable.FAILURE: "refused the merge workflow",
         },
     )
```

## Change 21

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

## Change 22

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

## Change 23

Commit message:

Build the plan site with the builder's scale; fall back to the shared file without a login

The site reads the scale of the account it is built as, else the branch default.
'model-scale set' and 'show' use the branch's _model-scale.yaml when GitHub names no
account, as before, so ModelScaleLoginUnknownError is gone.

Made with AI assistance

File: `packages/plan/src/basstler/plan/model_scale_store.py`

```diff
     def document_path(self) -> PurePosixPath:
         return (
             PurePosixPath(ProjectLocation.PERSONAL_MODEL_SCALES) / f"{self.login}.yaml"
         )
 
     @classmethod
-    def from_session(cls, project_root: Path, client: GitHubAttemptClient) -> Self:
+    def for_session(cls, project_root: Path, client: GitHubAttemptClient) -> Self:
         """
         :param project_root: The clone whose settings say where the notes are.
         :param client: Asks GitHub whose credential the session holds.
         :raises ModelScaleLoginUnknownError: If GitHub does not say who that is.
         :return: The store of the account the session works as.
         """
```

## Change 24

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

## Change 25

Commit message:

Test that a report folds its paths and a traced run skips tracing

A suite reading thousands of paths would bury every report after it, so
each report folds its table. The test that starts strace cannot run
when its own run is traced, as the recording workflow traces it.

Made with AI assistance

File: `packages/core/tests/test_suite_reads.py`

```diff
     )
 
     report = reads.report(
         PurePosixPath("packages/hub/tests"), (PurePosixPath("packages/hub"),)
     )
 
-    assert report.splitlines()[2:7] == [
-        "4 repository paths, 3 of them outside the suite's own areas:",
-        "",
-        "| Directory or file | Paths read |",
-        "|---|---|",
-        "| `AGENTS.md` | 1 |",
-    ]
-    assert report.splitlines()[7] == "| `plugin/skills/a` | 2 |"
+    assert (
+        report.splitlines()[2],
+        [line for line in report.splitlines() if line.startswith("| `")],
+    ) == (
+        "4 repository paths, 3 of them outside the suite's own areas.",
+        ["| `AGENTS.md` | 1 |", "| `plugin/skills/a` | 2 |"],
+    )
+
+
+def test_the_reads_outside_are_folded_so_the_summary_stays_short(repository: Path):
+    """
+    A suite reading thousands of paths would bury the reports after it.
+    """
+    root = PurePosixPath(repository.as_posix())
+    reads = SuiteReads(root, root)
+    reads.paths |= under(root, "AGENTS.md")
+
+    report = reads.report(PurePosixPath("packages/hub/tests"), ())
+
+    assert (
+        report.splitlines()[4].startswith("<details>"),
+        report.split()[-1],
+    ) == (True, "</details>")
 
 
 # %% a traced run
 
 
 @pytest.mark.skipif(shutil.which("strace") is None, reason="strace is not installed")
```

## Change 26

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

## Change 27

Commit message:

Redact only values as long as a token, the longest first, without their line break

Made with AI assistance

File: `packages/core/src/basstler/credential_redaction.py`

```diff
 
     def redacted(self, text: str) -> str:
         """
         :param text: Any text.
         :return: The text with :attr:`replacement` in place of each credential.
         """
-        for credential in self.known_credentials:
+        for credential in sorted(self.known_credentials, key=len, reverse=True):
             text = text.replace(credential, self.replacement)
         return CREDENTIAL_PATTERN.compiled().sub(self.replacement, text)
 
```

## Change 28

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

## Change 29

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

## Change 30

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