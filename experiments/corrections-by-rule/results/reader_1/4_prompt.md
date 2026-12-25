## Change 1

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

## Change 2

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

## Change 3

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

## Change 4

Commit message:

Name the missing hub file key's error a key error, as it was

Made with AI assistance

File: `packages/hub/src/basstler/plan_site/exceptions.py`

```diff
 
     def suggest_correction(self) -> str:
         return "name the registry with --registry <owner>/<repository>"
 
 
 @dataclass(kw_only=True)
-class HubFileKeyMissingError(DataclassException, ValueError):
+class MissingHubFileKeyError(DataclassException, LookupError):
     """
     Raised when a hub file lacks a key it cannot be read without.
     """
 
     hub_path: PurePath
     """
```

## Change 5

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

## Change 6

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

## Change 7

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

## Change 8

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

## Change 10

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

## Change 11

Commit message:

Write the item records through the JSON contract, keyed by card

Both record classes are JSONSerializable, as the local build state is, and a
plan's records are one object keyed by each card's id, so the page needs no
lookup of its own.

Made with AI assistance

File: `packages/hub/src/basstler/plan_site/__main__.py`

```diff
         }
         repository_directory = output / str(self.notes.repository)
         for directory_name, plan in published.items():
             self.write_page(repository_directory / directory_name, plan.page.html)
             TextFile(
                 repository_directory / directory_name / SiteFile.ITEM_RECORDS
-            ).write(plan.page.item_records.to_json_text())
+            ).write(json.dumps(plan.page.item_records.to_json()))
         repository = RepositorySummary.over_plans(
             str(self.notes.repository),
             self.address.repository_url(self.notes.repository),
             [plan.summary for plan in published.values()],
             list(skipped.values()),
         )
```

## Change 12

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

## Change 13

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

## Change 14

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

## Change 15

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

## Change 16

Commit message:

Test that main's failure issue is filed whatever the escape step reads, and that annotations are paged

Made with AI assistance

File: `packages/github/tests/github/test_main_failure.py`

```diff
 
 
 def test_a_candidate_escape_is_named_in_the_post():
     """
     The post lists each failed suite the selection would have skipped.
     """
-    run = finished_run(CheckOutcome.FAILURE)
-    escaped = main_failure.FinishedRun(
-        run.repository, run.workflow_run, run.failed_jobs, (HUB_SUITE,)
+    run = finished_run(CheckOutcome.FAILURE).with_candidate_escapes(
+        documentation_selection(), client_annotating(*pages)
+    )
+
+    assert (run.candidate_escapes, run.describe().candidate_escapes) == ((), None)
+
+
+def test_each_candidate_escape_is_listed_in_the_post():
+    """
+    The post lists each failed suite the selection would have skipped, after saying that
+    it is only a candidate.
+    """
+    run = replace(
+        finished_run(CheckOutcome.FAILURE), candidate_escapes=(HUB_SUITE, NOTES_SUITE)
     )
 
     assert escaped.describe().candidate_escapes.splitlines()[-1] == f"- `{HUB_SUITE}`"
 
```

## Change 17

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

## Change 18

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

## Change 19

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

## Change 20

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

## Change 21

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

## Change 22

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

## Change 23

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

## Change 24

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

## Change 25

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

## Change 28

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

## Change 29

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

## Change 30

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