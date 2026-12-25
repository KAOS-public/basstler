# The rule

Never duplicate code. Never put methods in a catch-all module such as `utils.py`; move them onto the class that owns the behaviour

## Place 1

`packages/stack/tests/maintenance/test_landed_closing.py`

```python
  def test_a_landed_pull_request_is_commented_on_with_its_branch_and_the_base(
      parent_landed: ForkCheckout,
  ):
      """
      A landed pull request is commented on with its branch and the base.
      """
      fork = RecordingPullRequests()
      stack = a_stack(parent_landed, the_board())
  
      LandedPullRequestClosing(stack=stack, fork=fork).apply()
  
      (comment,) = fork.comments
      assert comment.pull_request_number == StackPullRequestNumber.PARENT
      assert StackBranch.PARENT in comment.body
      assert f"{RemoteName.UPSTREAM}/{UPSTREAM_BASE}" in comment.body
  
  
  def test_a_pull_request_that_has_not_landed_is_left_open(fork_checkout: ForkCheckout):
      """
      A pull request that has not landed is left open.
      """
      a_parent_and_child(fork_checkout)
      fork = RecordingPullRequests()
      stack = a_stack(fork_checkout, the_board())
  
>     closed = LandedPullRequestClosing(stack=stack, fork=fork).apply()
> 
>     assert closed == ()
>     assert fork.closed == []
      assert fork.label_writes == []
      assert fork.comments == []
  
  
  def test_a_branch_with_no_commits_of_its_own_is_left_open(
      fork_checkout: ForkCheckout,
  ):
      """
      Such a branch is an ancestor of the upstream base, as a landed one is, but nothing
      of it landed.
      """
      fork_checkout.run_git("branch", StackBranch.PARENT, UPSTREAM_BASE)
      fork_checkout.run_git("push", "--quiet", RemoteName.ORIGIN, StackBranch.PARENT)
      fork_checkout.run_git("fetch", "--quiet", RemoteName.ORIGIN)
      fork = RecordingPullRequests()
      stack = a_stack(fork_checkout, the_board()[:1])
  
      closed = LandedPullRequestClosing(stack=stack, fork=fork).apply()
  
      assert closed == ()
      assert fork.closed == []
  
  
  def test_a_pull_request_whose_base_the_fork_no_longer_has_is_left_open_and_warned_about(
      parent_landed: ForkCheckout, capsys: pytest.CaptureFixture[str]
  ):
      """
      A pull request whose base the fork no longer has is left open and warned about.
      """
      parent_landed.run_git(
          "update-ref", "-d", f"refs/remotes/{RemoteName.ORIGIN}/{StackBranch.PARENT}"
      )
      land_upstream(parent_landed, StackBranch.CHILD)
      fork = RecordingPullRequests()
      stack = a_stack(parent_landed, the_board()[1:])
  
      closed = LandedPullRequestClosing(stack=stack, fork=fork).apply()
  
      assert closed == ()
      assert fork.closed == []
      assert StackBranch.CHILD in capsys.readouterr().err
  
  
  # %% what the pass does with them
  
  
  @pytest.fixture
  def child_landed(fork_checkout: ForkCheckout) -> ForkCheckout:
      """
      The two-branch stack with the child's commits in the upstream base, as when the work
      landed through a pull request of its own and left the child stacked on its parent.
  
```

## Place 2

`packages/core/src/basstler/affected_tests.py`

```python
              PythonVariable.IMPORT_PATH: str(
                  self.workspace.root / WorkspaceLocation.TEST_SUPPORT
              ),
              OperatingSystemVariable.EXECUTABLE_SEARCH_PATH: os.pathsep.join(
                  (
                      str(environment.executables),
                      os.environ[OperatingSystemVariable.EXECUTABLE_SEARCH_PATH],
                  )
              ),
          }
  
      def install(self, *, distribution: Distribution) -> SuiteInstallation:
          """
          Install the environment of *distribution*'s suites, and the browser if their
          tests need it.
          """
          variables = self.environment_variables_of(distribution=distribution)
          sync = self.run_installer(
              call=self.sync_call(distribution=distribution), variables=variables
          )
          if (
              not sync.succeeded
              or not self.environment_of(distribution=distribution).has_playwright
          ):
              return sync
>         browser = self.run_installer(
              call=self.browser_call(distribution=distribution), variables=variables
          )
          return replace(browser, output=f"{sync.output}{browser.output}")
  
      @staticmethod
      def run_installer(
          *, call: ProgramCall, variables: Mapping[str, str]
      ) -> SuiteInstallation:
          """
          Run one installing program, keeping what it prints from the output of the tests
          running meanwhile.
          """
          installer = subprocess.run(
              call.words,
              env=variables,
              stdout=subprocess.PIPE,
              stderr=subprocess.STDOUT,
              encoding="utf-8",
              errors="backslashreplace",
          )
          # A Windows console's encoding lacks the characters progress bars are drawn with.
          output = installer.stdout.encode("ascii", errors="replace")
          return SuiteInstallation(
              succeeded=installer.returncode == 0, output=output.decode("ascii")
          )
  
      def failed_suites(self, *, suites: Sequence[PytestSuite]) -> FailedSuites:
          """
          Run *suites* one after another, showing their output, while the environments of
          the later ones are installed.
  
          :return: Those that failed, or whose environment did not install.
          """
          with ThreadPoolExecutor(max_workers=1) as installer:
              installations = {
                  distribution: installer.submit(self.install, distribution=distribution)
                  for distribution in dict.fromkeys(
                      suite.distribution for suite in suites
                  )
              }
              return FailedSuites(
                  suite_directories=tuple(
                      self.suite_directory(suite=suite)
                      for suite in suites
                      if not self.passes(
                          suite=suite,
                          installation=installations[suite.distribution].result(),
                      )
                  )
              )
  
      def passes(self, *, suite: PytestSuite, installation: SuiteInstallation) -> bool:
          """
          Run the suite's tests, showing their output below its environment's.
  
```

## Place 3

`packages/plan/src/basstler/plan/item_bootstrap/manifest_text.py`

```python
                      and ManifestLinePattern.BLOCK_VALUE.matches(line=lines[index])
                  ),
                  patched.last_populated_line(start=start, end=end) + 1,
              )
              lines[insertion:insertion] = rendered
              end += len(rendered)
          return patched.text
  
      def item_field_line(
          self, *, block: tuple[int, int], manifest_key: ManifestKey
      ) -> int | None:
          """
          A key nested deeper in the item, and prose reading like the key, are not its
          field.
  
          :param block: The bounds of the item.
          :param manifest_key: The field to find.
          :return: The line the item's own field starts on, or ``None`` where it has none.
          """
          field_width = len(self.item_indentation(block=block).field_indent)
          start, end = block
          lines = [self.without_marker(line_number=start), *self.lines[start + 1 : end]]
          return next(
              (
                  index
>                 for index, line in enumerate(lines, start=start)
>                 if self.indentation_width(line=line) == field_width
>                 and manifest_key.pattern.match(line)
              ),
              None,
          )
  
      def value_end(
          self, *, key_line: int, key_indent: int, end: int, manifest_key: ManifestKey
      ) -> int:
          """
          One past the last line a key's value occupies.
  
          A value written beneath its key owns every following line indented past the key.
          A block sequence also owns the entries at the key's own depth, since YAML lets
          them sit flush with their key.
  
          :param key_line: The line the key sits on.
          :param key_indent: How many columns stand before the key.
          :param end: One past the item block's last line.
          :param manifest_key: The key whose value is being measured.
          :return: One past the value's last line.
          """
          entries_sit_flush = manifest_key.style is ValueStyle.SEQUENCE
          last_value_line = key_line
          for index in range(key_line + 1, end):
              line = self.lines[index]
              if not line.strip():
                  continue
              indent = self.indentation_width(line=line)
              if indent > key_indent:
                  last_value_line = index
                  continue
              if (
                  indent < key_indent
                  or not entries_sit_flush
                  or not ManifestLinePattern.SEQUENCE_ENTRY.matches(line=line)
              ):
                  break
              last_value_line = index
          return last_value_line + 1
  
      @staticmethod
      def indentation_width(*, line: str) -> int:
          """
          :param line: The line to measure.
          :return: How many columns its leading whitespace takes.
          """
          return len(line) - len(line.lstrip())
  
      def block_scalar_style(
          self, *, plan_identifier: str, item_identifier: str, manifest_key: ManifestKey
      ) -> BlockScalarStyle:
          """
          The style one item's key is written in, which parsing the manifest discards.
  
```

## Place 4

`packages/github/tests/github/test_main_failure.py`

```python
  def client_naming_failed_suites(*suites: PurePosixPath) -> RecordedGitHubClient:
      """
      :return: A client listing the recorded failed run's jobs: ``ruff`` with no
          annotation, and ``pytest on Python 3.12`` naming *suites* as failed beside an
          annotation of something else.
      """
      jobs = RunJobPage.from_json(recorded(DatasetLocation.MAIN_FAILURE_RUN_JOBS)).jobs
      return RecordedGitHubClient(
          responses={
              RUN_JOBS_PATH: recorded(DatasetLocation.MAIN_FAILURE_RUN_JOBS),
              REPOSITORY.check_run_annotations_path(jobs[1].identifier): [],
              REPOSITORY.check_run_annotations_path(jobs[2].identifier): [
                  annotation(None, "Process completed with exit code 1."),
                  annotation(AnnotationTitle.FAILED_SUITES, FailedSuites(suites).message),
              ],
          }
      )
  
  
  def test_the_failed_suites_are_read_from_the_annotations_of_the_failed_jobs():
      """
      ``pytest on Python 3.12`` named the hub's and the shared helpers' suites as failed.
      """
      run = finished_run(CheckOutcome.FAILURE)
  
>     assert run.failed_suites(client_naming_failed_suites(HUB_SUITE, SHARED_SUITE)) == (
          HUB_SUITE,
          SHARED_SUITE,
      )
  
  
  def test_a_failed_suite_the_selection_would_have_skipped_is_a_candidate_escape():
      """
      For a change to ``docs/index.md``, the selection runs the shared helpers' suite,
      which declares reading it, and skips the hub's: only the hub's failure escaped.
      """
      selection = SuiteSelection(
          SuiteRun(Workspace(RepositoryLocation.ROOT.value)),
          (PurePosixPath("docs/index.md"),),
          UnreadFile.RUNS_NO_SUITE,
      )
  
      run = finished_run(CheckOutcome.FAILURE).with_candidate_escapes(
          selection, client_naming_failed_suites(HUB_SUITE, SHARED_SUITE)
      )
  
      assert run.candidate_escapes == (HUB_SUITE,)
  
  
  def test_a_candidate_escape_is_named_in_the_post():
      """
      The post lists each failed suite the selection would have skipped.
      """
      run = finished_run(CheckOutcome.FAILURE)
      escaped = main_failure.FinishedRun(
          run.repository, run.workflow_run, run.failed_jobs, (HUB_SUITE,)
      )
  
      assert escaped.describe().candidate_escapes.splitlines()[-1] == f"- `{HUB_SUITE}`"
  
```

## Place 5

`packages/plan/src/basstler/plan/item_mode.py`

```python
      """
      :return: The project the command acts on, as Claude Code names it, else the current
          directory.
      """
      return Path(os.environ.get(ClaudeCodeVariable.PROJECT_DIRECTORY, Path.cwd()))
  
  
  @item_mode_app.command(name=Subcommand.RESOLVE)
  def resolve(
      *,
      skill: Annotated[PlanItemSkill, Parameter(name=CommandLineOption.SKILL)],
      requested: Annotated[
          str | None, Parameter(name=CommandLineOption.REQUESTED)
      ] = None,
  ) -> Report:
      """
      Report which mode a skill runs in.
  
      :param skill: The skill to answer for.
      :param requested: The mode this one run asks for, overriding every setting.
      """
      return resolve_mode(skill, requested, project_root())
  
  
  @item_mode_app.command(name=Subcommand.SET)
> def pin(
>     *,
>     skills: Annotated[list[PlanItemSkill], Parameter(name=CommandLineOption.SKILL)],
>     mode: Annotated[str, Parameter(name=CommandLineOption.MODE)],
> ) -> Report:
>     """
>     Pin each skill's mode in the personal settings file, in one push.
> 
>     :param skills: A skill to pin; repeat per skill.
>     :param mode: The mode to pin.
>     """
>     return write_mode(
>         skills,
>         ModeSetting(key=CommandLineOption.MODE, value=mode).parse(),
>         project_root(),
>     )
  
  
  def main() -> int:
      """
      Run the invoked command and print its report, or the refusal that stopped it.
      """
      try:
          report = item_mode_app(sys.argv[1:], result_action="return_value")
      except ModeError as error:
          logger.error(f"{error.exit_code.name_for_a_caller}: {error}")
          return int(error.exit_code)
  
      if report is None:
          return PlanItemModeExitCode.SUCCESS
      logger.info(json.dumps(report.to_json()))
      return int(report.exit_code)
  
  
  if __name__ == "__main__":
      sys.exit(main())
  
```

## Place 6

`test_support/basstler_testing/fork_checkout.py`

```python
                      source_directory.as_uri(), parent_directory.as_uri()
                  )
              )
          # The index records when and where each file was written, which copying changed.
          copy.run_git("update-index", "--refresh")
          return copy
  
      def name_the_upstream(self) -> None:
          """
          Write the project's stack settings naming its upstream, untracked, so checking
          out a branch these tests cut never deletes them.
          """
          destination = self.project_root / ProjectLocation.PROJECT_STACK_CONFIGURATION
          destination.parent.mkdir(parents=True, exist_ok=True)
          shutil.copy(DatasetLocation.SCRATCH_FORK_STACK_CONFIGURATION, destination)
  
      @staticmethod
      def _bare_repository(*, path: Path) -> Path:
          """
          :param path: Where to create the bare repository, parents included.
          :return: The same path.
          """
          path.parent.mkdir(parents=True, exist_ok=True)
          return initialize_bare_repository(path)
  
>     def run_git(self, *arguments: str) -> str:
>         """
>         Run git in the clone, failing the test if it reports an error.
> 
>         :param arguments: The arguments to pass to git.
>         :return: The command's stripped stdout.
>         """
>         result = subprocess.run(
>             ["git", *arguments],
>             cwd=self.project_root,
>             capture_output=True,
>             encoding="utf-8",
>         )
>         if result.returncode != 0:
>             pytest.fail(result.stderr)
>         return result.stdout.strip()
  
      def commit(self, *, name: str, content: str) -> str:
          """
          Write a file and commit it on the checked-out branch.
  
          :param name: The file to write.
          :param content: What to write into it.
          :return: The new commit's hash.
          """
          TextFile(path=self.project_root / name).write(text=content)
          self.run_git("add", name)
          self.run_git("commit", "--quiet", "-m", f"write {name}")
          return self.run_git("rev-parse", "HEAD")
  
      def branch_from(self, *, name: str, start_point: str) -> str:
          """
          Create a branch with a commit of its own, and publish it to the fork.
  
          The commit is what makes the branch a stack node rather than another name for
          its start point: a branch containing nothing of its own is an ancestor of the
          upstream base, which the derived stack reads - correctly - as already landed.
  
          :param name: The branch to create.
          :param start_point: What to start it from.
          :return: The branch's published commit hash.
          """
          self.run_git("checkout", "--quiet", "-B", name, start_point)
          commit = self.commit(
              name=self.own_file(branch=name), content=f"the work on {name}\n"
          )
          self.run_git("push", "--quiet", RemoteName.ORIGIN, f"{name}:{name}")
          self.run_git("fetch", "--quiet", RemoteName.ORIGIN)
          return commit
  
      @staticmethod
      def own_file(*, branch: str) -> str:
          """
          :param branch: The branch whose own file is wanted.
          :return: The file :meth:`branch_from` writes to give that branch a commit of its
              own, which is also what a test rewrites to move it. It sits at the top of
```

## Place 7

`packages/stack/tests/pull_request_stack/test_restack.py`

```python
      [
          pytest.param("a-file", False, id="changed"),
          pytest.param("a-new-file", False, id="untracked"),
          pytest.param("a-new-file", True, id="ignored"),
      ],
  )
  def test_a_file_of_the_checkout_in_the_way_of_the_restacked_branch_is_kept(
      fork_checkout: ForkCheckout, name: str, ignored: bool
  ):
      """
      Its branch is published all the same, and the report says what to do.
      """
      listed = a_chain(fork_checkout)
      fork_checkout.commit_on(
          branch=StackBranch.BASE, name=name, content="the root's line\n"
      )
      fork_checkout.run_git("checkout", "--quiet", StackBranch.ENGINE)
      before = fork_checkout.git.commit_at(reference="HEAD")
      if ignored:
          TextFile(path=fork_checkout.project_root / ".git" / "info" / "exclude").write(
              text=f"{name}\n"
          )
      written = TextFile(path=fork_checkout.project_root / name)
      written.write(text="only here\n")
  
>     run = restack(fork_checkout, listed, StackBranch.ENGINE)
> 
>     assert set(run.outcomes.values()) == {BranchRestackOutcome.RESTACKED}
      assert written.read() == "only here\n"
      assert fork_checkout.git.checked_out_branch() == StackBranch.ENGINE
      assert fork_checkout.git.commit_at(reference="HEAD") == before
      assert name in unmoved_copy(run, StackBranch.ENGINE).reason
      assert unmoved_copy(run, StackBranch.ENGINE_UI) is None
  
  
  def test_a_branch_whose_reference_is_locked_holds_those_above_it_back(
      fork_checkout: ForkCheckout,
  ):
      """
      Another git process may be moving it, and no worktree has it checked out.
      """
      listed = a_chain(fork_checkout)
      move_the_root(fork_checkout, checked_out=StackBranch.BASE)
      lock = fork_checkout.project_root / ".git" / f"refs/heads/{StackBranch.ENGINE}.lock"
      lock.touch()
  
      run = restack(fork_checkout, listed, StackBranch.ENGINE)
  
      assert run.outcomes == {
          StackBranch.ENGINE: BranchRestackOutcome.LOCAL_COPY_NOT_WRITABLE,
          StackBranch.ENGINE_UI: BranchRestackOutcome.BLOCKED_BY_BRANCH_BELOW,
          StackBranch.ENGINE_DOCS: BranchRestackOutcome.BLOCKED_BY_BRANCH_BELOW,
      }
  
  
  def test_a_copy_locked_once_its_branch_is_published_is_reported(
      fork_checkout: ForkCheckout, monkeypatch: pytest.MonkeyPatch
  ):
      """
      Git writing a configuration file there stands in for the process holding the lock.
      """
      listed = a_chain(fork_checkout)
      move_the_root(fork_checkout, checked_out=StackBranch.BASE)
      before = fork_checkout.git.commit_at(reference=StackBranch.ENGINE)
      lock = f".git/refs/heads/{StackBranch.ENGINE}.lock"
      work_in_another_worktree(
          monkeypatch,
          fork_checkout,
          during=ServerHook.PRE_RECEIVE,
          worktree=fork_checkout.project_root,
          command=f"config --file {lock} held.by another-process",
      )
  
      run = restack(fork_checkout, listed, StackBranch.ENGINE)
  
      assert run.outcomes[StackBranch.ENGINE] is BranchRestackOutcome.RESTACKED
      assert fork_checkout.git.commit_at(reference=StackBranch.ENGINE) == before
      assert lock in unmoved_copy(run, StackBranch.ENGINE).reason
  
  
  def test_the_upstream_of_a_branch_is_set_as_it_was(fork_checkout: ForkCheckout):
```

## Place 8

`packages/notes/tests/setup/test_session_checks.py`

```python
      monkeypatch: pytest.MonkeyPatch,
  ):
      """
      Elsewhere git's own credential reaches it, or the fetch says why not.
      """
      monkeypatch.setenv(ClaudeCodeVariable.REMOTE, in_cloud_session)
      notes_repository.run_git(
          "config", "claude.personalNotesRemote", SEPARATE_NOTES.clone_url
      )
      client = PathAnsweringClient(forbidden={SEPARATE_NOTES.api_path})
  
      result = NotesRepositoryAccessCheck(client=client).result(
          clone=clone_of(notes_repository)
      )
  
      assert result.status is status
  
  
  def test_a_missing_access_is_said_with_the_way_to_get_it(
      notes_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
  ):
      """
      The session is told to run the setup checks again.
      """
      monkeypatch.setenv(ClaudeCodeVariable.REMOTE, "true")
>     notes_repository.run_git(
>         "config", "claude.personalNotesRemote", SEPARATE_NOTES.clone_url
>     )
>     client = PathAnsweringClient(forbidden={SEPARATE_NOTES.api_path})
> 
>     result = NotesRepositoryAccessCheck(client=client).result(
>         clone=clone_of(notes_repository)
>     )
  
      assert result.detail == NotesRepositoryAccess(
          notes_repository=SEPARATE_NOTES, checkout_repository=None
      ).missing_access(client=client, retry_command=SetupVerdict.retry_command)
  
  
  def test_a_cloud_session_reaching_the_notes_passes(
      notes_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
  ):
      """
      The repository answers the session's credential.
      """
      monkeypatch.setenv(ClaudeCodeVariable.REMOTE, "true")
      notes_repository.run_git(
          "config", "claude.personalNotesRemote", SEPARATE_NOTES.clone_url
      )
  
      result = NotesRepositoryAccessCheck(
          client=PathAnsweringClient(answers={SEPARATE_NOTES.api_path: {}})
      ).result(clone=clone_of(notes_repository))
  
      assert result.status is CheckStatus.OK
  
  
  # %% the git identity
  
  
  def test_the_recorded_identity_passes(recorded_repository: ScratchRepository):
      """
      The row names it, and where it is recorded.
      """
      result = GitIdentityCheck(client=PathAnsweringClient()).result(
          clone=clone_of(recorded_repository)
      )
  
      assert result == CheckResult(
          status=CheckStatus.OK,
          detail=f"commits here are authored as {SHOWN_IDENTITY}, matching "
          f"'{ProjectLocation.GIT_IDENTITY.as_posix()}' on "
          f"'{ScratchBranch.PERSONAL_NOTES}'",
      )
  
  
  def test_a_session_without_a_credential_is_compared_with_the_owner_s_identity(
      recorded_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
  ):
      """
      Whose session it is stays unknown, so the notes' first identity file applies.
```

## Place 9

`packages/hub/tests/plan_site/test_plan_page_next_steps.py`

```python
      summary = renderer.render().overview
      assert summary.ready_to_review == ["a"]
  
  
  def test_blocked_item_with_draft_pull_request_is_not_ready_to_review():
      """
      Blocked item with draft pull request is not ready to review.
      """
      pull_requests_by_repository = {
          "owner/repo": {
              "1": PullRequestRecord(state=RestPullRequestState.OPEN, draft=True)
          }
      }
      renderer = make_renderer(
          [item("a", ItemStatus.BLOCKED, pull_request_number=1)],
          pull_requests_by_repository=pull_requests_by_repository,
      )
      summary = renderer.render().overview
      assert summary.ready_to_review == []
  
  
  def test_deferred_item_with_draft_pull_request_is_not_ready_to_review():
      """
      Deferred item with draft pull request is not ready to review.
      """
>     pull_requests_by_repository = {
>         "owner/repo": {
>             "1": PullRequestRecord(state=RestPullRequestState.OPEN, draft=True)
>         }
>     }
>     renderer = make_renderer(
>         [item("a", ItemStatus.DEFERRED, pull_request_number=1)],
>         pull_requests_by_repository=pull_requests_by_repository,
>     )
      summary = renderer.render().overview
      assert summary.ready_to_review == []
  
  
  def test_item_not_ready_to_review_while_dependency_has_no_pull_request():
      """
      Item not ready to review while dependency has no pull request.
      """
      pull_requests_by_repository = {
          "owner/repo": {
              "2": PullRequestRecord(state=RestPullRequestState.OPEN, draft=True)
          }
      }
      items = [
          item("a", ItemStatus.NOT_STARTED),
          item("b", ItemStatus.IN_PROGRESS, pull_request_number=2, depends_on=["a"]),
      ]
      renderer = make_renderer(
          items, pull_requests_by_repository=pull_requests_by_repository
      )
      summary = renderer.render().overview
      assert summary.ready_to_review == []
  
  
  def test_item_ready_to_review_once_dependency_has_an_open_pull_request():
      """
      Item ready to review once dependency has an open pull request.
      """
      # The dependency need not itself be past review - it just needs a pull
      # request open, so a whole reviewable stack can surface before its base merges.
      pull_requests_by_repository = {
          "owner/repo": {
              "1": PullRequestRecord(state=RestPullRequestState.OPEN, draft=True),
              "2": PullRequestRecord(state=RestPullRequestState.OPEN, draft=True),
          }
      }
      items = [
          item("a", ItemStatus.IN_PROGRESS, pull_request_number=1),
          item("b", ItemStatus.IN_PROGRESS, pull_request_number=2, depends_on=["a"]),
      ]
      renderer = make_renderer(
          items, pull_requests_by_repository=pull_requests_by_repository
      )
      summary = renderer.render().overview
      assert summary.ready_to_review == ["a", "b"]
  
  
```

## Place 10

`packages/basstler/tests/hooks/test_basstler_entry_point.py`

```python
  
  def a_process_that_has_exited() -> int:
      """
      :return: The id of a process that has already exited.
      """
      finished = subprocess.Popen(["true"])
      finished.wait()
      return finished.pid
  
  
  def uv_stub_path(stub_bin: ExecutableStubDirectory, tmp_path: Path) -> str:
      """
      :param stub_bin: The stub directory, holding the ``uv`` stub.
      :param tmp_path: pytest's per-test temporary directory.
      :return: A ``PATH`` finding the ``uv`` stub ahead of any real ``uv``.
      """
      stub_bin.install(executable_name=PackageManager.UV)
      return stub_bin.ahead_of(
          search_path=path_hiding_executables(tmp_path, PackageManager.UV)
      )
  
  
  # %% a ready package
  
  
> def test_a_ready_package_runs_the_module(entry_point_repository: ScratchRepository):
>     """
>     A ready package runs the module.
>     """
>     result = run_entry_point(entry_point_repository, MODULE_WITH_HELP, "--help")
> 
>     assert result.returncode == 0, result.stderr
>     assert f"basstler.{MODULE_WITH_HELP}" in result.stdout
  
  
  # %% outside a git work tree
  
  
  @pytest.fixture
  def outside_any_repository(tmp_path: Path) -> Path:
      """
      :return: A directory no git work tree contains.
      """
      outside = tmp_path / "outside-any-repository"
      outside.mkdir()
      return outside
  
  
  def run_entry_point_outside(
      repository: ScratchRepository, outside: Path, *arguments: str
  ) -> subprocess.CompletedProcess[str]:
      """
      :param repository: The repository whose plugin and home are used.
      :param outside: The directory to run in.
      :param arguments: The entry point's arguments.
      :return: The finished basstler.sh run.
      """
      runner = BashScriptRunner(
          project_root=outside,
          removed_variable_prefixes=tuple(ScrubbedEnvironmentPrefix),
          script_path=repository.plugin_root
          / PluginLocation.HOOKS.value.name
          / PluginLocation.ENTRY_POINT_SCRIPT.name,
      )
      return runner.run(
          *arguments, **{ConfigurationVariable.HOME: str(repository.basstler_home)}
      )
  
  
  def test_run_outside_a_work_tree_exits_with_the_configuration_status(
      entry_point_repository: ScratchRepository, outside_any_repository: Path
  ):
      """
      Run outside a work tree exits with the configuration status.
      """
      result = run_entry_point_outside(
          entry_point_repository, outside_any_repository, MODULE_WITH_HELP, "--help"
      )
  
      assert result.returncode == ShellConfigurationExitCode.NOT_IN_REPOSITORY
  
```

## Place 11

`packages/stack/tests/maintenance/test_restack.py`

```python
  
  def test_naming_a_subtree_leaves_its_collisions_to_the_caller():
      """
      Naming a subtree leaves its collisions to the caller.
      """
      assert (
          type(ConflictResponse.chosen_for(stacked_on=StackBranch.PARENT))
          is LeaveItToTheCaller
      )
  
  
  def test_a_whole_board_pass_tells_the_branch_owner_of_its_collisions():
      """
      A whole board pass tells the branch owner of its collisions.
      """
      assert type(ConflictResponse.chosen_for(stacked_on=None)) is TellTheBranchOwner
  
  
  def test_the_restack_command_passes_the_subtree_it_was_given(
      fork_checkout: ForkCheckout,
  ):
      """
      The flag is what a session carrying a fix down its own stack invokes, so what it
      names has to reach the pass rather than only the parser.
      """
>     a_stack_three_deep(fork_checkout)
>     fork_checkout.commit_on(
>         branch=UPSTREAM_BASE, name=FixtureFile.ON_THE_BASE, content="the base moved\n"
>     )
>     before = fork_checkout.published_commit(
>         remote="origin", branch=StackBranch.OFF_THE_CHAIN
>     )
  
      status = RestackCommand().run(
          maintenance=AlreadyResolvedPass.over(fork_checkout, the_deeper_board()),
          arguments=argparse.Namespace(stacked_on=StackBranch.PARENT),
      )
  
      assert status == StackExitCode.SUCCESS
      assert (
          fork_checkout.published_commit(
              remote="origin", branch=StackBranch.OFF_THE_CHAIN
          )
          == before
      )
  
  
  def test_naming_a_branch_nothing_is_stacked_on_says_there_is_nothing_to_carry(
      fork_checkout: ForkCheckout, capsys: pytest.CaptureFixture[str]
  ):
      """
      Carrying a fix is run after every resolve, so a branch with no descendants is an
      answer the caller reads rather than silence.
      """
      a_parent_and_child(fork_checkout)
  
      status = RestackCommand().run(
          maintenance=AlreadyResolvedPass.over(fork_checkout, the_board()),
          arguments=argparse.Namespace(stacked_on=StackBranch.CHILD),
      )
  
      assert status == StackExitCode.SUCCESS
      assert capsys.readouterr().out.splitlines() == [
          RestackCommand.nothing_to_restack(stacked_on=StackBranch.CHILD)
      ]
  
```

## Place 12

`packages/hub/tests/plan_site/test_local_server.py`

```python
              move_arguments=(),
          ),
          start_installing=lambda update: None,
      )
  
  
  @pytest.mark.parametrize(
      ("plugin_release", "says_behind"),
      [
          (ReleaseVersion(major=4, minor=6, patch=0), True),
          (ReleaseVersion(major=4, minor=7, patch=0), False),
          (None, False),
      ],
      ids=["older", "same", "no release"],
  )
  def test_a_page_says_when_the_sessions_plugin_runs_an_older_release_than_the_site(
      numbered_build: NumberedBuild,
      tmp_path: Path,
      plugin_release: ReleaseVersion | None,
      says_behind: bool,
  ):
      """
      The site names both releases when the plugin sessions run is behind it.
      """
      plugin = SessionPluginRecord(PluginSource.MARKETPLACE, plugin_release)
>     server = serve_with_newer_release(numbered_build, tmp_path, None, plugin)
>     with answering(server):
>         _, body, _ = request(server)
  
      behind = (
          f"This site runs basstler {server.release_notice.served_release}, but your "
          f"sessions' plugin runs {plugin_release}"
      )
      assert (behind in body) is says_behind
  
  
  @pytest.mark.parametrize(
      ("source", "step"),
      [
          (PluginSource.ACCOUNT_COPY, "catalog is republished"),
          (PluginSource.CLOUD, "catalog is republished"),
          (PluginSource.CHECKOUT, "It runs from a basstler checkout: pull it."),
          (PluginSource.MARKETPLACE, f"<code>{PluginUpdateCommand.PLUGIN}</code>"),
          (PluginSource.DIRECTORY, "install it from the basstler marketplace"),
      ],
  )
  def test_the_plugin_is_told_to_update_the_way_its_source_updates(
      numbered_build: NumberedBuild, tmp_path: Path, source: PluginSource, step: str
  ):
      """
      Each kind of plugin installation gets the step that updates it.
      """
      plugin = SessionPluginRecord(source, ReleaseVersion(major=4, minor=6, patch=0))
      server = serve_with_newer_release(numbered_build, tmp_path, None, plugin)
      with answering(server):
          _, body, _ = request(server)
  
      assert step in body
  
  
  def test_an_account_copy_is_not_told_to_run_marketplace_commands(
      numbered_build: NumberedBuild, tmp_path: Path
  ):
      """
      Commands of a marketplace would not reach the copy the account syncs.
      """
      plugin = SessionPluginRecord(
          source=PluginSource.ACCOUNT_COPY,
          release=ReleaseVersion(major=4, minor=7, patch=0),
      )
      server = serve_with_newer_release(numbered_build, tmp_path, None, plugin)
      with answering(server):
          _, body, _ = request(server)
  
      assert PluginUpdateCommand.PLUGIN not in body
  
  
  def test_the_update_button_warns_before_moving_the_site_past_the_plugin(
      numbered_build: NumberedBuild, tmp_path: Path
  ):
      """
```

## Place 13

`packages/plan/tests/plan/test_check_dependency_readiness.py`

```python
                      fixture_pull_request_number(
                          FixturePlanId.OTHER, ForeignItemId.READY
                      ): PullRequestRecord(state=RestPullRequestState.OPEN, draft=False)
                  }
              }
          ),
          plan_directory=PlanDirectory(directory=DatasetLocation.PLANS),
      )
      assert [readiness.to_json() for readiness in results] == [
          reported(
              identifier=reference,
              title=fixture_item(FixturePlanId.OTHER, ForeignItemId.READY)[
                  ManifestKey.TITLE.key
              ],
              live_state=LiveState.OPEN_READY,
              is_ready=True,
          )
      ]
  
  
  def test_foreign_dependency_is_not_ready_without_a_plans_directory():
      """
      Foreign dependency is not ready without a plans directory.
      """
      # Nothing can resolve it, and an unresolvable dependency is never ready.
>     reference = foreign_reference(ForeignItemId.READY)
>     plan = make_plan([item("b", ItemStatus.NOT_STARTED, depends_on=[reference])])
      results = DependencyReadiness.from_item(
          plan=plan, item_identifier="b", live_pull_requests=LivePullRequests()
      )
      assert [readiness.to_json() for readiness in results] == [
          reported(identifier=reference, title=None, live_state=None, is_ready=False)
      ]
  
  
  # %% dependencies in another repository's notes
  
  
  def test_a_dependency_in_notes_that_cannot_be_read_is_not_ready(tmp_path: Path):
      """
      An unverified dependency is reported unreadable and not ready.
      """
      reference = item_in_other_repository(
          ForeignItemId.DONE, notes_repository=NotesRepository.UNREADABLE
      )
      plan = make_plan([item("a", ItemStatus.NOT_STARTED, depends_on=[reference.text])])
      readiness = DependencyReadiness.from_item(
          plan=plan,
          item_identifier="a",
          live_pull_requests=LivePullRequests(),
          plan_directory=plans_reading_other_repositories(
              tmp_path / "remotes", tmp_path / "scratch"
          ),
      )
      assert [entry.to_json() for entry in readiness] == [
          reported(reference.text, None, LiveState.REPOSITORY_UNREADABLE, False)
      ]
  
  
  def test_a_landed_dependency_in_another_repositorys_notes_is_ready(tmp_path: Path):
      """
      A done item of another repository's notes is ready to build on.
      """
      publish_fixture_plans(tmp_path / "remotes")
      reference = item_in_other_repository(ForeignItemId.DONE)
      plan = make_plan([item("a", ItemStatus.NOT_STARTED, depends_on=[reference.text])])
      readiness = DependencyReadiness.from_item(
          plan=plan,
          item_identifier="a",
          live_pull_requests=LivePullRequests(),
          plan_directory=plans_reading_other_repositories(
              tmp_path / "remotes", tmp_path / "scratch"
          ),
      )
      assert [entry.to_json() for entry in readiness] == [
          reported(
              reference.text,
              fixture_item(FixturePlanId.OTHER, ForeignItemId.DONE)[
                  ManifestKey.TITLE.key
              ],
              LiveState.NO_PULL_REQUEST,
```

## Place 14

`packages/basstler/tests/hooks/test_personal_notes_saving.py`

```python
      assert address in generated
      assert address in saving.stdout
      for shown in (
          session_start.stdout,
          session_start.stderr,
          generated,
          saving.stdout,
          saving.stderr,
      ):
          assert token not in shown
  
  
  # %% notes whose last line does not end
  
  
  def test_notes_whose_last_line_does_not_end_are_saved_alone(
      notes_saving_repository: ScratchRepository,
  ):
      """
      Notes edited without a final line break, as on GitHub, are saved back without the
      sections that follow them.
      """
      notes_saving_repository.update_notes_branch_file(
          relative_path=ProjectLocation.PERSONAL_NOTES_DOCUMENT, content="- Last."
      )
>     session_start = notes_saving_repository.run_hook_script(
>         script_name=PluginLocation.SESSION_START_SCRIPT.name
>     )
>     assert session_start.returncode == 0, session_start.stderr
>     local_instructions = TextFile(
>         path=notes_saving_repository.project_root / PersonalNotesPath.LOCAL_INSTRUCTIONS
>     )
      local_instructions.write(
          text=local_instructions.read().replace("- Last.", "- Added.\n- Last.")
      )
  
      saving = notes_saving_repository.run_hook_script(
          script_name=PluginLocation.PERSONAL_NOTES_SAVING_SCRIPT.name
      )
  
      assert saving.returncode == 0, saving.stderr
      assert (
          notes_saving_repository.published_file(
              path=ProjectLocation.PERSONAL_NOTES_DOCUMENT
          )
          == "- Added.\n- Last.\n"
      )
  
  
  def test_progress_whose_last_line_does_not_end_keeps_its_section_apart(
      notes_saving_repository: ScratchRepository,
  ):
      """
      The marker ending the section stands on a line of its own, where a save looks for
      it.
      """
      progress = "- Next: write the tests."
      notes_saving_repository.update_notes_branch_file(
          relative_path=PersonalNotesPath.PULL_REQUEST_PROGRESS
          / f"{ScratchBranch.WORK}{FileSuffix.MARKDOWN}",
          content=progress,
      )
  
      session_start = notes_saving_repository.run_hook_script(
          script_name=PluginLocation.SESSION_START_SCRIPT.name
      )
  
      assert session_start.returncode == 0, session_start.stderr
      local_instructions = TextFile(
          path=notes_saving_repository.project_root / PersonalNotesPath.LOCAL_INSTRUCTIONS
      ).read()
      assert (
          ClaudeLocalSection.PULL_REQUEST_PROGRESS.around(content=f"{progress}\n")
          in local_instructions
      )
  
  
  # %% the project's commit hooks
  
  
  def test_the_projects_commit_hooks_do_not_stop_the_save(
```

## Place 15

`packages/core/src/basstler/playbook/session_start.py`

```python
          return f"  {self.summary_label + ':':<{SUMMARY_LABEL_WIDTH}} {self.line}"
  
  
  @dataclass(frozen=True)
  class StepRun:
      """
      One step started by a session start, and the answer it will give.
      """
  
      step: SessionStartStep
      """
      The step that runs.
      """
  
      answer: Future[StepReport]
      """
      Its report, once it answers.
      """
  
      def row(self, checks_deadline_seconds: float) -> SummaryRow:
          """
          :param checks_deadline_seconds: How long the checks were waited for.
          :return: The step's row: its report, or why its subject was not checked.
          """
          if not self.answer.done():
>             return SummaryRow.from_lateness(
>                 self.step.summary_label, checks_deadline_seconds
>             )
          error = self.answer.exception()
          if error is not None:
              return SummaryRow.from_failure(self.step.summary_label, error)
          return SummaryRow(self.step.summary_label, self.answer.result().line)
  
  
  # %% the runner
  
  
  @dataclass(frozen=True)
  class SessionStart:
      """
      The session-start steps of a playbook.
      """
  
      playbook: Playbook
      """
      The playbook whose steps run.
      """
  
      @property
      def ordered_steps(self) -> list[SessionStartStep]:
          """
          The steps by phase, in playbook order within one.
          """
          return sorted(
              self.playbook.components_of(SessionStartStep), key=lambda step: step.phase
          )
  
      def run(
          self, project_root: Path, checks_deadline_seconds: float
      ) -> tuple[SummaryRow, ...]:
          """
          Run the steps before the checks one after another, then the checks at the same
          time until the deadline, leaving a check still running then to run on.
  
          :param project_root: The checkout the session works in.
          :param checks_deadline_seconds: How long the checks are waited for.
          :return: A row for each step, in :attr:`ordered_steps` order.
          """
          executor = ThreadPoolExecutor()
          runs = []
          for step in self.ordered_steps:
              run = StepRun(step, executor.submit(step.run, project_root))
              if step.phase is not SessionStartPhase.CHECK:
                  wait((run.answer,))
              runs.append(run)
          wait([run.answer for run in runs], timeout=checks_deadline_seconds)
          executor.shutdown(wait=False, cancel_futures=True)
          return tuple(run.row(checks_deadline_seconds) for run in runs)
  
  
  # %% the command line
```

## Place 16

`packages/reviews/tests/upstream_reviews/test_session_start_steps.py`

```python
  
      report = UpstreamReviewsActionUpdate().run(project_root=fork.clone)
  
      assert git(fork.remote, "rev-parse", ActionBranch.NAME) == installed
      assert report == StepReport(
          line=ActionLine.CURRENT.format(release=session_installation.branch_or_tag)
      )
  
  
  # %% what stops it
  
  
  def test_says_how_to_update_an_action_the_fork_refuses_to_change(
      fork: Fork, session_installation: ActionInstallation
  ):
      """
      The Action stays at its release, and the row names the command to run by hand.
      """
      ActionInstallation(branch_or_tag=OTHER_RELEASE).install(branch=fork.branch)
      installed = git(fork.remote, "rev-parse", ActionBranch.NAME)
      shutil.copy(
          DatasetLocation.MESSAGE_REFUSING_HOOK, fork.remote / "hooks" / "pre-receive"
      )
      release = session_installation.branch_or_tag
  
>     report = UpstreamReviewsActionUpdate().run(project_root=fork.clone)
> 
>     assert git(fork.remote, "rev-parse", ActionBranch.NAME) == installed
      assert report == StepReport(
          line=ActionLine.UPDATE_REFUSED.format(
              previous_release=OTHER_RELEASE,
              release=release,
              interpreter=sys.executable,
              install_command=ActionBranch.install_module_options(branch_or_tag=release),
          )
      )
  
  
  def test_a_fork_that_cannot_be_read_is_not_reported_as_having_no_action(fork: Fork):
      """
      The Action may well be there, so the row names what failed instead.
      """
      ActionInstallation(branch_or_tag=OTHER_RELEASE).install(branch=fork.branch)
      git(
          fork.clone,
          "remote",
          "set-url",
          "origin",
          (fork.remote.parent / "gone").as_uri(),
      )
      step = UpstreamReviewsActionUpdate()
  
      (row,) = SessionStart(playbook=Playbook(components=(step,))).run(
          project_root=fork.clone, deadline_seconds=20.0
      )
  
      with pytest.raises(GitCommandFailed) as unread:
          fork.branch.read_tip()
      assert row == SummaryRow.from_failure(
          summary_label=step.summary_label, error=unread.value
      )
  
  
  def test_checks_nothing_for_a_plugin_naming_no_release(
      fork: Fork, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
  ):
      """
      A plugin outside a checkout whose manifest names no version runs no release.
      """
      plugin = tmp_path / "plugin"
      shutil.copytree(RepositoryLocation.HOOKS, plugin / "hooks")
      monkeypatch.setenv(BasstlerVariable.PLUGIN_ROOT, str(plugin))
  
      assert UpstreamReviewsActionUpdate().run(project_root=fork.clone) == StepReport(
          line=ActionLine.RELEASE_NOT_NAMED
      )
  
  
  # %% the default playbook
  
  
```

## Place 17

`packages/hub/tests/plan_site/test_plan_page_live_state.py`

```python
          pull_requests_by_repository=pull_requests_by_repository,
      )
      summary = renderer.render().overview
      assert summary.drift_items == ["a"]
  
  
  def test_pull_request_missing_from_live_data_is_not_found_and_drifted():
      """
      Pull request missing from live data is not found and drifted.
      """
      renderer = make_renderer(
          [item("a", ItemStatus.NOT_STARTED, pull_request_number=999)]
      )
      summary = renderer.render().overview
      assert renderer.plan.items[0].live_state is LiveState.NOT_FOUND
      assert summary.drift_items == ["a"]
  
  
  def test_closed_unmerged_pull_request_marks_done_item_as_drifted():
      """
      Closed unmerged pull request marks done item as drifted.
      """
      pull_requests_by_repository = {
          "owner/repo": {"1": PullRequestRecord(state=RestPullRequestState.CLOSED)}
      }
>     renderer = make_renderer(
>         [item("a", ItemStatus.DONE, pull_request_number=1)],
>         pull_requests_by_repository=pull_requests_by_repository,
>     )
>     summary = renderer.render().overview
      assert renderer.plan.items[0].live_state is LiveState.CLOSED_UNMERGED
      assert summary.drift_items == ["a"]
  
  
  @pytest.mark.parametrize("status", [ItemStatus.IN_PROGRESS, ItemStatus.BLOCKED])
  def test_closed_unmerged_pull_request_marks_in_progress_or_blocked_item_as_drifted(
      status,
  ):
      """
      Closed unmerged pull request marks in progress or blocked item as drifted.
      """
      pull_requests_by_repository = {
          "owner/repo": {"1": PullRequestRecord(state=RestPullRequestState.CLOSED)}
      }
      renderer = make_renderer(
          [item("a", status, pull_request_number=1)],
          pull_requests_by_repository=pull_requests_by_repository,
      )
      summary = renderer.render().overview
      assert summary.drift_items == ["a"]
  
  
  def test_matching_status_and_live_state_is_not_drifted():
      """
      Matching status and live state is not drifted.
      """
      pull_requests_by_repository = {
          "owner/repo": {
              "1": PullRequestRecord(state=RestPullRequestState.OPEN, draft=True)
          }
      }
      renderer = make_renderer(
          [item("a", ItemStatus.IN_PROGRESS, pull_request_number=1)],
          pull_requests_by_repository=pull_requests_by_repository,
      )
      summary = renderer.render().overview
      assert summary.drift_items == []
  
  
  def test_a_handed_over_plans_closed_pull_request_is_not_drift():
      """
      The handover closes the sender's pull requests, so their page asks for no fix.
      """
      pull_requests_by_repository = {
          "owner/repo": {"1": PullRequestRecord(state=RestPullRequestState.CLOSED)}
      }
      renderer = make_renderer(
          [item("a", ItemStatus.IN_PROGRESS, pull_request_number=1)],
          pull_requests_by_repository=pull_requests_by_repository,
      )
      renderer.plan.handover_record = HandoverRecord(receiver_login="receiver")
```

## Place 18

`packages/hub/src/basstler/plan_site/local_commands.py`

```python
          return replace(
              self, registry=self.registry_of_checkout(project_root=Path.cwd())
          )
  
  
  # %% following the session's release
  
  
  @dataclass(frozen=True, kw_only=True)
  class ServiceMove:
      """
      The installed service's move onto the release this interpreter runs.
      """
  
      installed: UserService
      """
      The service as it is installed.
      """
  
      release: ReleaseVersion
      """
      The release it is to serve.
      """
  
      @classmethod
>     def pending(cls) -> ServiceMove | None:
>         """
>         :return: The move still to make, ``None`` when no service is installed or it
>             already serves this release.
>         """
>         release = ReleaseVersion.installed(distribution=Distribution.HUB)
>         installed = (
>             Desktop.from_this_computer().service_kind.installed_for_current_user()
>         )
>         if (
>             release is None
>             or installed is None
>             or not installed.should_move_to(release=release)
>         ):
>             return None
>         return cls(installed=installed, release=release)
  
      def carry_out(self) -> None:
          """
          Serve the service from this interpreter, with the settings and ``PATH`` it had.
  
          :raises UserServiceInstallError: If the service's controller refuses to restart
              it.
          :raises LocalSitePortTaken: If a server the service does not run listens on its
              port, so the service moved would find it taken.
          """
          settings = ServeSettings.from_service_command(command=self.installed.command)
          if LocalSiteServer.port_is_taken(port=settings.port) and not settings.served_by(
              service=self.installed
          ):
              raise LocalSitePortTaken(port=settings.port)
          replace(
              self.installed, command=settings.service_command(), release=self.release
          ).install()
  
  
  # %% the commands
  
  plan_site_app = App(
      name="plan-site",
      help="Serve the plan site on this computer, private repositories included.",
  )
  """
  The ``plan-site`` command group.
  """
  
  
  @plan_site_app.command(name=LocalSiteCommand.SERVE)
  def serve(*, settings: Annotated[ServeSettings | None, Parameter()] = None) -> None:
      """
      Serve the plan site on 127.0.0.1 until stopped, from the last build kept on disk
      while a new one is built.
  
      A page view rebuilds a stale site; the page's Refresh button rebuilds at once. Run
      as the installed service, its page's Update button updates it to a newer release.
  
```

## Place 19

`packages/reviews/src/basstler/upstream_reviews/mirror/__main__.py`

```python
  publishing it on the runner.
  """
  
  
  @app.command
  def refresh(
      *,
      fork: str,
      upstream: str,
      pull_request: int | None = None,
      branch: str | None = None,
      remote: str = "origin",
      project_root: Path | None = None,
  ) -> MirrorExitCode:
      """
      Ask the fork's mirror to read a fork pull request's upstream review again.
  
      :param fork: The fork, as ``owner/name``.
      :param upstream: The repository the fork's branches are contributed to.
      :param pull_request: The fork pull request's number.
      :param branch: The fork branch whose open pull request is meant, without a number.
      :param remote: The fork's remote in the clone.
      :param project_root: The clone, the working directory when not given.
      :return: :attr:`MirrorExitCode.SUCCESS` once a run has started.
      """
>     fork_repository = Repository.parse(fork)
>     github = GitHubRestClient()
>     number = ForkPullRequestTarget(fork_repository, pull_request, branch).number(github)
      refreshes = MirrorRefreshes(
          fork_repository,
          RemoteBranch(
              GitHubRemote(GitCommandRunner(project_root or Path.cwd()), remote),
              ActionBranch.NAME,
          ),
          Repository.parse(upstream),
      )
      installed = refreshes.installed_commit()
      if installed is None:
          raise MirrorNotInstalled(remote)
      commit = refreshes.commit_refresh(installed, number)
      refreshes.push_refresh(commit, number).raise_if_failed()
      run = MirrorRunStart(refreshes, number, github).started_run(commit)
      logger.info(
          f"Refreshing the upstream review of #{number} in {run.page_url}; read it once "
          "that run ends."
      )
      return MirrorExitCode.SUCCESS
  
  
  @app.command
  def read(
      *, fork: str, pull_request: int | None = None, branch: str | None = None
  ) -> MirrorExitCode:
      """
      Print a fork pull request's mirrored upstream review.
  
      :param fork: The fork, as ``owner/name``.
      :param pull_request: The fork pull request's number.
      :param branch: The fork branch whose open pull request is meant, without a number.
      :return: :attr:`MirrorExitCode.SUCCESS`, also when nothing is mirrored yet: the
          line printed says so.
      """
      fork_repository = Repository.parse(fork)
      github = GitHubRestClient()
      number = ForkPullRequestTarget(fork_repository, pull_request, branch).number(github)
      comment = StickyComment(fork_repository, number, UpstreamReviewsPost).find(github)
      if comment is None:
          logger.info(
              f"No upstream review is mirrored on #{number} yet: its branch was never "
              "contributed, or no refresh has run since."
          )
          return MirrorExitCode.SUCCESS
      post = UpstreamReviewsPost.from_markdown(comment.body)
      logger.info(
          f"Mirrored {comment.updated_at.isoformat()} {post.mirrored} "
          f"<{comment.page_url}>\n\n{post.report}"
      )
      return MirrorExitCode.SUCCESS
  
  
  @app.command
```

## Place 20

`packages/basstler/tests/test_tests_workflow.py`

```python
  
  
  def test_a_push_to_main_runs_the_shards_whatever_the_files_changed():
      """
      The release waits for a run of everything, so no filter narrows a push.
      """
      push = TESTS.trigger(TriggerEvent.PUSH)
  
      assert (push.branches, push.paths) == (frozenset({"main"}), frozenset())
  
  
  # %% shares balanced by the seconds each test took
  
  
  @pytest.mark.parametrize(
      "fragment", balancing_fragments(RepositoryLocation.LINUX_TEST_DURATIONS)
  )
  def test_a_shard_balances_by_this_runners_durations_and_records_its_own(fragment):
      """
      Each test goes to the shard that so far takes the least time, by what it took on
      runners of this operating system.
      """
      assert fragment in shard_script()
  
  
> def test_a_shard_keeps_the_durations_it_recorded_whether_its_tests_passed_or_not():
>     upload = durations_upload(LINUX_TESTS.jobs[JobKey.SHARD])
  
>     assert (upload.condition, upload.inputs["path"]) == (ALWAYS, DURATIONS_RECORD)
  
```

## Place 21

`test_support/basstler_testing/project_declaration.py`

```python
      """
      The parts of a ``[project]`` table the suites read or write.
      """
  
      name: str
      """
      The distribution name.
      """
  
      dependencies: tuple[str, ...] = ()
      """
      The requirement specifiers, in the order the table states them.
      """
  
      requires_python: str | None = None
      """
      The interpreters the project supports, when the table states them.
      """
  
      dynamic: tuple[str, ...] = ()
      """
      The keys left for the build backend to resolve.
      """
  
      @classmethod
>     def read(cls, *, path: Path) -> ProjectDeclaration:
>         """
>         :param path: A ``pyproject.toml``.
>         :return: Its ``[project]`` table.
>         """
>         table = tomllib.loads(path.read_text(encoding="utf-8"))[PyprojectKey.PROJECT]
>         return cls(
>             name=table[PyprojectKey.NAME],
>             dependencies=tuple(table.get(PyprojectKey.DEPENDENCIES, ())),
>             requires_python=table.get(ProjectTableKey.REQUIRES_PYTHON),
>             dynamic=tuple(table.get(ProjectTableKey.DYNAMIC, ())),
>         )
  
      @classmethod
      def from_this_package(cls) -> ProjectDeclaration:
          """
          :return: The package's own ``[project]`` table, read straight from its source.
          """
          return cls.read(path=PackageLocation.META_PACKAGE_METADATA.value)
  
      def to_toml(self) -> str:
          """
          :return: A ``pyproject.toml`` holding this table's name, dependencies and
              interpreter requirement.
          """
          # A JSON string or list of strings is also a TOML one.
          lines = [
              f"[{PyprojectKey.PROJECT}]",
              f"{PyprojectKey.NAME} = {json.dumps(self.name)}",
              f"{PyprojectKey.DEPENDENCIES} = {json.dumps(list(self.dependencies))}",
          ]
          if self.requires_python is not None:
              lines.append(
                  f"{ProjectTableKey.REQUIRES_PYTHON} = "
                  f"{json.dumps(self.requires_python)}"
              )
          return "\n".join(lines) + "\n"
  
  
  @dataclass(frozen=True, kw_only=True)
  class HatchVersionSource:
      """
      Where a ``pyproject.toml`` tells hatchling to read the version from.
      """
  
      source: str
      """
      The version source plugin, e.g. ``vcs`` for the latest git tag.
      """
  
      fallback_version: str | None
      """
      The version a source with no git history builds as, if one is set.
      """
  
      @classmethod
```

## Place 22

`packages/stack/src/basstler/maintenance/default_branch_sync.py`

```python
          :return: The report's checked-out-branch fields.
          """
          branch = self.git.attempt("branch", GitOption.SHOW_CURRENT).output
          behind = int(self.git.run("rev-list", GitOption.COUNT, f"HEAD..{base_tip}"))
          if not branch or branch == self.base_branch or not behind:
              return {"checked_out_branch_behind": behind}
          head = self.git.commit_at(reference="HEAD")
          if self.git.contains(candidate=head, descendant=base_tip) and (
              self.git.attempt(
                  "merge",
                  GitOption.FAST_FORWARD_ONLY,
                  GitOption.NO_AUTOSTASH,
                  GitOption.QUIET,
                  base_tip,
              ).succeeded
          ):
              return {
                  "checked_out_branch": branch,
                  "checked_out_branch_fast_forwarded": behind,
                  "dropped_tracking_reference": self.drop_stale_tracking_reference(
                      branch=branch, previous_tip=head, base_tip=base_tip
                  ),
              }
          return {"checked_out_branch": branch, "checked_out_branch_behind": behind}
  
>     def drop_stale_tracking_reference(
>         self, *, branch: str, previous_tip: str, base_tip: str
>     ) -> str:
>         """
>         Delete the fork's tracking ref of a fast-forwarded branch when it still points
>         at the branch's previous tip, that tip has no commit the base lacks, and the
>         fork has no such branch.
> 
>         :param branch: The branch that was fast-forwarded.
>         :param previous_tip: The commit the branch pointed at before.
>         :param base_tip: The commit the base points at.
>         :return: The deleted ref, empty when it was kept.
>         """
>         tracking_reference = f"refs/remotes/{self.source.fork_remote}/{branch}"
>         if self.git.commit_or_none(reference=tracking_reference) != previous_tip:
>             return ""
>         if not self.git.contains(candidate=previous_tip, descendant=base_tip):
>             return ""
>         listed = self.git.attempt(
>             "ls-remote",
>             GitOption.EXIT_CODE,
>             GitOption.HEADS,
>             GitOption.END_OF_OPTIONS,
>             self.source.fork_remote,
>             f"refs/heads/{branch}",
>         )
>         if listed.exit_status != NO_MATCHING_REFERENCES_STATUS:
>             return ""
>         deleted = self.git.attempt(
>             "update-ref", GitOption.DELETE_REFERENCE, tracking_reference, previous_tip
          )
          return tracking_reference if deleted.succeeded else ""
  
      def move_local_base(self, *, local_tip: str | None, upstream_tip: str) -> bool:
          """
          Fast-forward this clone's base onto the upstream's tip.
  
          Two ways to move the same ref: a fast-forward merge in the worktree that has the
          base checked out, so its files move too, and a ref update guarded by the old tip
          when none has.
  
          :param local_tip: Where the base points now, ``None`` if this clone has none.
          :param upstream_tip: Where it is to point.
          :return: Whether it moved.
          """
          worktree = self.git.worktree_holding(branch=self.base_branch)
          if worktree is None:
              return self.git.attempt(
                  "update-ref", self.local_reference, upstream_tip, local_tip or ""
              ).succeeded
          return (
              replace(self.git, working_directory=worktree)
              .attempt(
                  "merge",
                  GitOption.FAST_FORWARD_ONLY,
                  GitOption.NO_AUTOSTASH,
```