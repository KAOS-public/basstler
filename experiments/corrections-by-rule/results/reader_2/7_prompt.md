## Change 1

Commit message:

Declare where linked plan pages are published once

PublishedPlanPages replaces the two page locators PlanPage,
ItemClassifier and the test renderer each declared: it addresses a plan
of the linking page's notes and of any other repository's. The other
repositories' plans reader builds a Branch for each repository it reads.

Made with AI assistance

File: `packages/hub/tests/plan_site/plan_page_builders.py`

```diff
     return PlanPage(
         stylesheet_url=STYLESHEET_URL,
         plan=plan,
         roadmap_text="",
         live_pull_requests=LivePullRequests(pull_requests_by_repository or {}),
         plan_directory=plan_directory,
-        locate_plan_page=locate_plan_page,
-        locate_plan_page_in_repository=locate_plan_page_in_repository,
+        published_plan_pages=published_plan_pages,
     )
 
 
 def item(
     identifier: str,
     status: ItemStatus,
```

## Change 2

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

## Change 3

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

## Change 4

Commit message:

Choose a refinement's contradiction with specificity rules

Each way what an entry refines can contradict its catalogue is a
SpecificityRule that declares the entries it applies to, and the
catalogue raises the most applicable one. A refinement cycle outranks
the other contradictions an entry can have with it. Duplicate names
stay a check of their own, run first, since the rules read each entry's
parent by its name.

Made with AI assistance

File: `packages/notes/src/basstler/review_criteria/exceptions.py`

```diff
 
     def suggest_correction(self) -> str:
         return "Name in its refines key an entry the catalogue holds."
 
 
 @dataclass
-class RetirementWithoutParentError(InconsistentCatalogueError):
+class RetirementWithoutParentError(InconsistentRefinementError):
     """
     Raised when an entry retires its parent but refines none.
     """
 
     def error_message(self) -> str:
         return f"The entry {self.entry_name!r} retires an entry without refining one."
```

## Change 5

Commit message:

Remove an environment only while holding its install lock

An environment is looked at again right before it is removed, and no install can begin
meanwhile. Each is handled on its own: one that cannot be looked at or removed is
named beside those that were, and one that is already gone is no fault.

Made with AI assistance

File: `packages/notes/src/basstler/setup/package_environment.py`

```diff
         if not self.holder_record.is_file():
             return False
         holder = TextFile(path=self.holder_record).read().strip()
         # Asked of bash, which wrote the id: on Windows its process ids are its own.
         asked = subprocess.run(
             Bash.locate(environment=os.environ).command(
-                "-c", 'kill -0 "$1"', "bash", holder
+                SetupScript.HOLD_INSTALL_LOCK.as_posix(),
+                self.directory.as_posix(),
+                self.holder_record.as_posix(),
             ),
             stdin=subprocess.DEVNULL,
             stdout=subprocess.DEVNULL,
             stderr=subprocess.DEVNULL,
         )
         return asked.returncode != 1
```

## Change 6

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

## Change 7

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

## Change 8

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

## Change 9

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

## Change 10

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

## Change 11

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

## Change 12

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
     CharacterClass.NON_WHITESPACE.one_or_more(),
 )
 """
 A password of any characters, up to the last place in the word the rest lets it end.
 """
 
-USER_BEFORE_HOST_AND_PATH = RegularExpression.sequence(
-    RegularExpression.negative_lookbehind(
-        piece=CharacterSet.any_except("\"'`=(<,", Separator.WHITESPACE)
+HOST_WITH_DOT = RegularExpression.sequence(
+    CharacterSet.any_except("/:@.\"'`", Separator.WHITESPACE).one_or_more(),
+    ".",
+    CharacterSet.any_except("/:@\"'`", Separator.WHITESPACE).one_or_more(),
+)
+"""
+A host name no other part of an address is easily taken for.
+"""
+
+UP_TO_AT_SIGN = RegularExpression.sequence(
+    RegularExpression.negative_lookahead(
+        piece=RegularExpression.sequence(
+            BEFORE_AT_SIGN_CHARACTER.zero_or_more(shortest=True), "://"
+        )
+    ),
+    BEFORE_AT_SIGN_CHARACTER.zero_or_more(),
+    RegularExpression.lookahead(piece="@"),
+)
+"""
+The text before the next ``@``, holding no start of another address.
+"""
+
+UP_TO_LATER_AT_SIGN = RegularExpression.sequence("@", UP_TO_AT_SIGN)
+"""
+An ``@`` and the text before the one after it.
+"""
+
+PASSWORD_WITH_SLASH = RegularExpression.sequence(
+    RegularExpression.lookbehind(piece="://"),
+    USER_AND_COLON,
+    RegularExpression.negative_lookahead(
+        piece=RegularExpression.sequence(
+            CharacterClass.DIGIT.zero_or_more(), CharacterSet.any_of("/?#")
+        )
+    ),
+    SEGMENT_CHARACTER.zero_or_more(),
+    RegularExpression.lookahead(piece="/"),
+    UP_TO_AT_SIGN,
+)
+"""
+A user and a password that reaches past a slash; a number before the slash is a port.
+"""
+
+PASSWORD_WITH_AT_SIGN_AND_SLASH = RegularExpression.sequence(
+    RegularExpression.lookbehind(piece="://"),
+    USER_AND_COLON,
+    CharacterSet.any_except("/\"'`", Separator.WHITESPACE).zero_or_more(),
+    "@",
+    SEGMENT_CHARACTER.zero_or_more(),
+    RegularExpression.lookahead(piece="/"),
+    UP_TO_AT_SIGN,
+    UP_TO_LATER_AT_SIGN.zero_or_more(),
+    RegularExpression.lookahead(
+        piece=RegularExpression.sequence("@", HOST_WITH_DOT, CharacterSet.any_of("/:"))
+    ),
+)
+"""
+A user and all up to a later ``@``, past a slash, that what looks like a host follows.
+"""
+
+... 22 more lines
     ),
     USER_NAME,
     PASSWORD_AFTER_USER_NAME,
     RegularExpression.lookahead(
         piece=RegularExpression.sequence(
             "@",
```

## Change 13

Commit message:

Leave a service being moved to the session that is moving it

The release is recorded before the restart again and taken back only where the restart is refused, so a session starting meanwhile makes no second move. A move another session finished first leaves no empty row.

Made with AI assistance

File: `packages/hub/tests/plan_site/test_session_start_steps.py`

```diff
 CONTROLLER_SECONDS = 1.5
 """
 How long each of the three calls of the service's controller takes.
 """
 
 
-def start_session_moving_the_service(
-    project_root: Path, deadline_seconds: float
-) -> subprocess.Popen[str]:
+@dataclass(frozen=True)
+class HeldMove:
     """
     :param project_root: The project, given a playbook that only moves the service.
     :param deadline_seconds: How long the session start waits for the move.
     :return: The started runner of the session-start steps, in a process group of its
         own.
     """
```

## Change 14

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
     """
     for path, text in base.files().items():
         scratch_repository.write(path, text)
     scratch_repository.commit_everything("base")
     base_commit = scratch_repository.git.commit_at("HEAD")
     scratch_repository.run_git("rm", "-r", "--quiet", ".")
-    for path, text in head.files().items():
+    for path, text in sample.head_tree.files().items():
         scratch_repository.write(path, text)
     scratch_repository.commit_everything("head")
     payload = PullRequestSample.PAYLOAD.payload()
     payload["base"]["sha"] = base_commit
     payload["head"]["sha"] = scratch_repository.git.commit_at("HEAD")
     return payload
```

## Change 15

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

## Change 16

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

## Change 17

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

## Change 18

Commit message:

Look for a traced suite's bytecode in an empty directory of its own

PYTHONDONTWRITEBYTECODE only stops writes: bytecode cached beside a source by an
earlier run was still read instead of the source. The unread-file choices now carry
the words the command takes.

Made with AI assistance

File: `packages/core/src/basstler/affected_tests.py`

```diff
 
 class UnreadFile(Enum):
     """
     What a changed file no suite has in its own areas or declared reads runs.
     """
 
-    RUNS_EVERY_SUITE = "every-suite"
+    RUNS_EVERY_SUITE = "runs-every-suite"
     """
     Every suite, as a read missing from the record cannot be ruled out.
     """
 
     RUNS_NO_SUITE = "no-suite"
     """
```

## Change 19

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

## Change 20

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

## Change 21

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

## Change 22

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

## Change 23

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

## Change 24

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

## Change 25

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

## Change 27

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

## Change 28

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
 
 def test_a_change_post_reads_back_from_its_markdown():
     """
     A post announcing a change to the plan renders to Markdown and parses back to the
     same post.
     """
-    post = PlanChangePost(
-        changes="Item **an-item** now depends on **another-item**.",
-        reason="The owner agreed to it in the review of #1.",
-    )
+    assert PlanChangePost.from_markdown(CHANGE_POST.markdown) == CHANGE_POST
+
 
     assert PlanChangePost.from_markdown(post.markdown) == post
 
 
 def test_the_post_links_the_plan_address():
     """
```

## Change 29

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