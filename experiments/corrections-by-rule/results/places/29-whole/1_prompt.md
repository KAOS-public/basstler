# The rule

Never duplicate code. Never put methods in a catch-all module such as `utils.py`; move them onto the class that owns the behaviour

## Place 1

`packages/github/tests/github/test_actions_budget.py`

```python
      A job timeout above the ceiling is reported.
      """
      workflow = dataset_workflow("timeout-over-ceiling.yml")
      (job,) = workflow.jobs
  
      assert budget.violations_of(workflow=workflow) == (
          JobTimeoutOverCeiling(
              workflow=workflow.file_name,
              job=job.identifier,
              timeout_minutes=job.timeout_minutes,
              ceiling_minutes=budget.limits_of(
                  file_name=workflow.file_name
              ).job_timeout_minutes,
          ),
      )
  
  
  def test_a_first_job_without_the_fork_guard_is_reported(budget: ActionsBudget):
      """
      Only the job nothing else waits on needs the guard: a job that ``needs`` a skipped
      job is skipped with it.
      """
      workflow = dataset_workflow("unguarded-push.yml")
      (first_job,) = workflow.first_jobs
  
>     assert budget.violations_of(workflow=workflow) == (
>         MissingForkGuard(
>             workflow=workflow.file_name,
>             job=first_job.identifier,
>             condition=WorkflowLimits.fork_push_condition,
>         ),
>     )
  
  
  def test_a_first_job_pinned_to_one_repository_skips_forks(budget: ActionsBudget):
      """
      A first job pinned to one repository skips forks.
      """
      assert (
          budget.violations_of(workflow=dataset_workflow("repository-pinned-push.yml"))
          == ()
      )
  
  
  def test_a_repository_pin_with_an_alternative_is_no_fork_guard(budget: ActionsBudget):
      """
      A repository pin with an alternative is no fork guard.
      """
      workflow = dataset_workflow("repository-pin-bypassed-push.yml")
      (first_job,) = workflow.first_jobs
  
      assert budget.violations_of(workflow=workflow) == (
          MissingForkGuard(
              workflow=workflow.file_name,
              job=first_job.identifier,
              condition=WorkflowLimits.fork_push_condition,
          ),
      )
  
  
  def test_a_pull_request_target_workflow_running_on_every_push_must_cancel(
      budget: ActionsBudget,
  ):
      """
      A pull request target workflow running on every push must cancel.
      """
      workflow = dataset_workflow("uncancelled-pull-request-target.yml")
  
      assert budget.violations_of(workflow=workflow) == (
          MissingPullRequestCancellation(workflow=workflow.file_name),
      )
  
  
  def test_a_first_job_without_a_label_check_is_reported(budget: ActionsBudget):
      """
      A first job without a label check is reported.
      """
      workflow = dataset_workflow("unguarded-label.yml")
      (first_job,) = workflow.first_jobs
  
      assert budget.violations_of(workflow=workflow) == (
```

## Place 2

`packages/hub/src/basstler/plan_site/logon_task.py`

```python
      """
  
      task_name: str = LogonTaskLocation.DEFINITION.stem
      """
      The name the Task Scheduler lists the task under.
      """
  
      @classproperty
      def controller(cls) -> str:
          return "schtasks"
  
      @classmethod
      def for_current_user(
          cls,
          command: tuple[str, ...],
          release: ReleaseVersion | None = None,
          environment: Mapping[str, str] = os.environ,
      ) -> Self:
          """
          :return: The task of the account *environment* names, kept in the user's own
              configuration directory.
          """
          return cls(
              command,
              UserDirectoryVariable.CONFIGURATION_HOME.directory(environment)
>             / LogonTaskLocation.DIRECTORY,
>             f"{environment[OperatingSystemVariable.WINDOWS_USER_DOMAIN]}\\"
>             f"{environment[OperatingSystemVariable.WINDOWS_USER_NAME]}",
              release=release,
          )
  
      @classmethod
      def installed_for_current_user(
          cls, environment: Mapping[str, str] = os.environ
      ) -> Self | None:
          service = cls.for_current_user((), environment=environment)
          installed = service.read_record()
          if installed is None:
              return None
          return replace(service, command=installed.command, release=installed.release)
  
      @property
      def definition_path(self) -> Path:
          """
          The task as the Task Scheduler registers it.
          """
          return self.directory / LogonTaskLocation.DEFINITION
  
      @property
      def record_path(self) -> Path:
          """
          The record of what the registered task was installed with.
          """
          return self.directory / LogonTaskLocation.RECORD
  
      def render(self) -> str:
          """
          :return: The task's definition, in the Task Scheduler's schema and in ASCII
              alone, which reads the same in whichever encoding the file is taken to be.
          """
          definition = TemplatePage.render_named_template(
              SiteTemplate.LOGON_TASK.name,
              account=self.account,
              program=ConsoleHostWord.PROGRAM,
              arguments=subprocess.list2cmdline(
                  [ConsoleHostWord.HEADLESS, *self.command]
              ),
          ).strip()
          return definition.encode("ascii", "xmlcharrefreplace").decode("ascii")
  
      def read_record(self) -> InstalledLogonTask | None:
          """
          :return: What the registered task was installed with, ``None`` when no task was
              installed.
          """
          if not self.record_path.is_file():
              return None
          return InstalledLogonTask.from_json(
              json.loads(TextFile(self.record_path).read())
          )
  
```

## Place 3

`packages/basstler/tests/hooks/test_unsaved_local_instructions.py`

```python
  
  def test_an_edit_is_copied_once_and_kept_by_the_starts_after(
      session_repository: ScratchRepository,
  ):
      """
      A second start in a row finds the file the first one wrote.
      """
      start_session(session_repository)
      path = local_instructions(session_repository)
      TextFile(path=path).write(text=EDIT + TextFile(path=path).read())
      start_session(session_repository)
      copies = kept_copies(session_repository)
  
      start_session(session_repository)
  
      assert len(copies) == 1
      assert kept_copies(session_repository) == copies
  
  
  def test_only_the_oldest_copies_are_dropped(session_repository: ScratchRepository):
      """
      The copy just made is never the one dropped.
      """
      start_session(session_repository)
      path = local_instructions(session_repository)
>     TextFile(path=path).write(text=EDIT + TextFile(path=path).read())
>     start_session(session_repository)
      (first,) = kept_copies(session_repository)
      older = [
          first.with_name(f"200001{day:02}T000000Z-0123456789ab.md")
          for day in range(1, KEPT_COPIES + 1)
      ]
      for copy in older:
          shutil.copy(first, copy)
      edited = EDIT * 2 + TextFile(path=path).read()
      TextFile(path=path).write(text=edited)
  
      start_session(session_repository)
  
      copies = kept_copies(session_repository)
      assert len(copies) == KEPT_COPIES
      assert not set(older[:2]) & set(copies)
      assert {first, *older[2:]} < set(copies)
      (latest,) = set(copies) - {first, *older}
      assert TextFile(path=latest).read() == edited
  
```

## Place 4

`packages/basstler/tests/hooks/test_check_setup.py`

```python
  
  # %% who commits here would be authored as
  
  
  def test_reports_a_recorded_identity_that_matches_this_clone(
      check_setup_repository: ScratchRepository,
  ):
      """Reports a recorded identity that matches this clone."""
      report = run_check_setup(check_setup_repository)
      assert report.results[SetupCheckName.GIT_IDENTITY].status == CheckStatus.OK
      assert (
          f"{SCRATCH_IDENTITY.name} <{SCRATCH_IDENTITY.email}>"
          in report.results[SetupCheckName.GIT_IDENTITY].detail
      )
  
  
  def test_reports_a_notes_branch_that_records_no_identity(
      check_setup_repository: ScratchRepository,
  ):
      """Reports a notes branch that records no identity."""
      check_setup_repository.remove_from_notes_branch(
          relative_path=ProjectLocation.GIT_IDENTITY
      )
  
      report = run_check_setup(check_setup_repository)
>     assert report.exit_code is SetupCheckExitCode.SETUP_INCOMPLETE
>     assert report.results[SetupCheckName.GIT_IDENTITY].status == CheckStatus.NEEDS_SETUP
      assert (
          f"{SCRATCH_IDENTITY.name} <{SCRATCH_IDENTITY.email}>"
          in report.results[SetupCheckName.GIT_IDENTITY].detail
      )
  
  
  def test_reports_a_recorded_identity_this_clone_does_not_commit_as(
      check_setup_repository: ScratchRepository,
  ):
      """Reports a recorded identity this clone does not commit as."""
      check_setup_repository.run_git("config", "user.name", "Somebody Else")
  
      report = run_check_setup(check_setup_repository)
      assert report.exit_code is SetupCheckExitCode.SETUP_INCOMPLETE
      assert report.results[SetupCheckName.GIT_IDENTITY].status == CheckStatus.NEEDS_SETUP
      detail = report.results[SetupCheckName.GIT_IDENTITY].detail
      assert f"{SCRATCH_IDENTITY.name} <{SCRATCH_IDENTITY.email}>" in detail
      assert f"Somebody Else <{SCRATCH_IDENTITY.email}>" in detail
  
  
  def test_reads_the_identity_the_environment_overrides_config_with(
      check_setup_repository: ScratchRepository,
  ):
      """Reads the identity the environment overrides config with."""
      report = run_check_setup(
          check_setup_repository,
          GIT_AUTHOR_NAME="Environment Author",
          GIT_AUTHOR_EMAIL="environment@example.com",
      )
      assert report.exit_code is SetupCheckExitCode.SETUP_INCOMPLETE
      assert report.results[SetupCheckName.GIT_IDENTITY].status == CheckStatus.NEEDS_SETUP
      assert (
          "Environment Author <environment@example.com>"
          in report.results[SetupCheckName.GIT_IDENTITY].detail
      )
  
  
  def test_does_not_check_the_identity_when_the_notes_branch_is_missing(
      check_setup_repository: ScratchRepository, tmp_path: Path
  ):
      """Does not check the identity when the notes branch is missing."""
      check_setup_repository.resolve_notes_remote_to(
          remote=initialize_bare_repository(tmp_path / "empty-remote.git")
      )
  
      report = run_check_setup(check_setup_repository)
      assert report.results[SetupCheckName.GIT_IDENTITY].status == CheckStatus.NEEDS_SETUP
      assert report.results[SetupCheckName.GIT_IDENTITY].detail == (
          "not checked - the branch that would record it doesn't exist yet"
      )
  
  
  # %% how each setting was resolved
  
```

## Place 5

`packages/basstler/tests/test_tests_workflow.py`

```python
  @pytest.mark.parametrize(
      ("changed_file", "output"),
      [
          ("README.md", "changed=false\n"),
          ("uv.lock", ""),
          ("pyproject.toml", ""),
          ("packages/hub/pyproject.toml", ""),
      ],
  )
  def test_a_changed_requirement_is_found_in_the_merge_of_the_pull_request(
      scratch_repository: ScratchRepository,
      tmp_path: Path,
      changed_file: str,
      output: str,
  ):
      """
      GitHub checks out the merge with the base, whose first parent is the base.
      """
      scratch_repository.run_git("commit", "--allow-empty", "-m", "the base")
      scratch_repository.write(relative_path=changed_file, content="changed\n")
      scratch_repository.commit_everything(message="the pull request")
  
      assert requirement_step_output(scratch_repository, tmp_path) == output
  
  
> def test_a_base_that_cannot_be_read_counts_as_a_changed_requirement(
>     scratch_repository: ScratchRepository, tmp_path: Path
> ):
>     """
>     Without an answer both versions run.
>     """
>     scratch_repository.run_git("commit", "--allow-empty", "-m", "no base before it")
> 
>     assert requirement_step_output(scratch_repository, tmp_path) == ""
  
  
  def requirement_step_output(repository: ScratchRepository, directory: Path) -> str:
      """
      Run the step looking for a changed requirement as GitHub does.
  
      :param repository: What is checked out.
      :param directory: Where the step's output file is made.
      :return: What the step wrote into that file.
      """
      usage = parsed_job_of(JobKey.USAGE)
      step = usage.step_identified_as(
          identifier=usage.outputs[REQUIREMENTS_CHANGED_OUTPUT].step_identifier
      )
      written = TextFile(path=directory / "step-output.txt")
      written.write(text="")
      subprocess.run(
          Bash.locate(environment=os.environ).command("-e", "-c", step.command),
          cwd=repository.project_root,
          env={
              **os.environ,
              GitHubActionsOutputVariable.OUTPUT: written.path.as_posix(),
          },
          check=True,
      )
      return written.read()
  
  
  # %% the caches
  
  
  def cache_step_for(download: CachedDownload) -> tuple[int, dict[str, str]]:
      """
      :param download: A download a shard caches.
      :return: The position in the shard job of the step that caches it, and its inputs.
      """
      (cache_step,) = (
          (position, step.inputs)
          for position, step in enumerate(LINUX_TESTS.jobs[JobKey.SHARD].steps)
          if step.action == CACHE_ACTION and step.inputs[CacheInput.PATH] == download
      )
      return cache_step
  
  
  def position_of_suite_step() -> int:
      """
      :return: The position in the shard job of the step that runs the suites.
```

## Place 6

`packages/notes/tests/setup/test_session_checks.py`

```python
      """
      notes_repository.update_notes_branch_file(
          relative_path=ProjectLocation.GIT_IDENTITY,
          content=SCRATCH_IDENTITY.to_git_config_file(),
      )
      return notes_repository
  
  
  # %% the access to the notes
  
  
  @pytest.mark.parametrize(
      ("in_cloud_session", "status"),
      [("true", CheckStatus.NEEDS_SETUP), ("", CheckStatus.OK)],
  )
  def test_only_a_cloud_session_has_to_attach_a_separate_notes_repository(
      in_cloud_session: str,
      status: CheckStatus,
      notes_repository: ScratchRepository,
      monkeypatch: pytest.MonkeyPatch,
  ):
      """
      Elsewhere git's own credential reaches it, or the fetch says why not.
      """
      monkeypatch.setenv(ClaudeCodeVariable.REMOTE, in_cloud_session)
>     notes_repository.run_git(
>         "config", "claude.personalNotesRemote", SEPARATE_NOTES.clone_url
>     )
>     client = PathAnsweringClient(forbidden={SEPARATE_NOTES.api_path})
> 
>     result = NotesRepositoryAccessCheck(client=client).result(
>         clone=clone_of(notes_repository)
>     )
  
      assert result.status is status
  
  
  def test_a_missing_access_is_said_with_the_way_to_get_it(
      notes_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
  ):
      """
      The session is told to run the setup checks again.
      """
      monkeypatch.setenv(ClaudeCodeVariable.REMOTE, "true")
      notes_repository.run_git(
          "config", "claude.personalNotesRemote", SEPARATE_NOTES.clone_url
      )
      client = PathAnsweringClient(forbidden={SEPARATE_NOTES.api_path})
  
      result = NotesRepositoryAccessCheck(client=client).result(
          clone=clone_of(notes_repository)
      )
  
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
```

## Place 7

`packages/github/tests/github/test_release_version.py`

```python
      answers = GitHubAnswers(
          directory=tmp_path / "answers", repository=Repository.parse(text="owner/name")
      )
      answers.keep_merged(feature, batch, released)
      answers.keep_pull_request_of_commits(
          commits=[feature.head, feature.merge_commit, batch.merge_commit], branch=batch
      )
  
      planned = PullRequestReading(
          checkout=released_checkout,
          answers=answers,
          files=release_step_files,
          stub_bin=stub_bin,
      ).planned_release()
  
      assert planned == PlannedRelease(version=version(ReleaseSampleVersion.NEXT_MINOR))
  
  
  @NEEDS_SCRIPT_AS_EXECUTABLE
  def test_a_repository_without_a_release_yet_releases_its_first_version(
      release_step_files: ReleaseStepFiles,
      stub_bin: ExecutableStubDirectory,
      tmp_path: Path,
  ):
      """Its first commit is unreleased too, and has no parent."""
>     repository = ScratchRepository.create(parent_directory=tmp_path)
>     repository.write(relative_path=ReleaseSampleFile.PACKAGE_MODULE, content="")
>     repository.commit_everything(message="First")
      answers = GitHubAnswers(
          directory=tmp_path / "answers", repository=Repository.parse(text="owner/name")
      )
      answers.keep_merged()
  
      planned = PullRequestReading(
          checkout=repository,
          answers=answers,
          files=release_step_files,
          stub_bin=stub_bin,
      ).planned_release()
  
      assert planned == PlannedRelease(version=version(ReleaseSampleVersion.FIRST))
  
  
  # %% versions
  
  
  @pytest.mark.parametrize(
      ("part", "expected"),
      [
          (VersionPart.PATCH, ReleaseSampleVersion.NEXT_PATCH),
          (VersionPart.MINOR, ReleaseSampleVersion.NEXT_MINOR),
          (VersionPart.MAJOR, ReleaseSampleVersion.NEXT_MAJOR),
      ],
  )
  def test_a_version_bumps_by_the_part_named(part, expected):
      """A version bumps by the part named."""
      assert version(ReleaseSampleVersion.RELEASED).bumped(part=part) == version(expected)
  
  
  def test_a_version_that_is_not_three_numbers_is_refused_with_a_correction():
      """A version that is not three numbers is refused with a correction."""
      with pytest.raises(MalformedVersion, match="Suggestion: "):
          ReleaseVersion.parse(text=f"v{ReleaseSampleVersion.RELEASED}")
  
  
  def test_a_release_runs_git_without_a_network_limit(tmp_path):
      """A release runs git without a network limit."""
      assert Release(checkout=tmp_path).git.network_timeout is None
  
```

## Place 8

`packages/notes/tests/setup/test_plugin_updates.py`

```python
  
  def test_a_plugin_that_does_not_update_itself_needs_setup_naming_its_marketplace(
      state_directory: Path, tmp_path: Path
  ):
      """
      The row names the marketplace to turn updates on for in ``/plugin``.
      """
      status = installed_from_marketplace(state_directory, tmp_path).update_status(
          running=ReleaseVersion(major=4, minor=9, patch=1),
          latest=ReleaseVersion(major=4, minor=9, patch=1),
      )
  
      assert status.status == CheckStatus.NEEDS_SETUP
      assert f"choose '{MARKETPLACE}'" in status.detail
  
  
  def test_a_plugin_that_updates_itself_is_set_up(state_directory: Path, tmp_path: Path):
      """
      A plugin that updates itself is set up.
      """
      write_json(
          state_directory / ClaudeCodeStateLocation.KNOWN_MARKETPLACES,
          {MARKETPLACE: marketplace_entry(True)},
      )
  
>     status = installed_from_marketplace(state_directory, tmp_path).update_status(
>         running=ReleaseVersion(major=4, minor=9, patch=1),
>         latest=ReleaseVersion(major=4, minor=9, patch=1),
>     )
  
      assert status.status == CheckStatus.OK
  
  
  @pytest.mark.parametrize(
      ("latest", "says_newer"),
      [
          (ReleaseVersion(major=4, minor=10, patch=0), True),
          (ReleaseVersion(major=4, minor=9, patch=1), False),
          (None, False),
      ],
      ids=["newer", "current", "not read"],
  )
  def test_a_newer_release_is_said_only_when_one_is_out(
      state_directory: Path,
      tmp_path: Path,
      latest: ReleaseVersion | None,
      says_newer: bool,
  ):
      """
      A newer release is said only when one is out.
      """
      status = installed_from_marketplace(state_directory, tmp_path).update_status(
          running=ReleaseVersion(major=4, minor=9, patch=1), latest=latest
      )
  
      assert (f"basstler {latest} is out" in status.detail) is says_newer
  
  
  def test_the_account_copy_is_context_not_a_setup_step(
      state_directory: Path, tmp_path: Path
  ):
      """
      ``/plugin``'s setting does not reach the copy synced from the account.
      """
      installation = PluginInstallation(
          plugin_root=state_directory
          / ClaudeCodeStateLocation.SYNCED_PLUGINS
          / "bucket"
          / "basstler",
          state_directory=state_directory,
          project_root=tmp_path,
      )
  
      status = installation.update_status(
          running=ReleaseVersion(major=4, minor=9, patch=1), latest=None
      )
  
      assert status.status == CheckStatus.INFORMATIONAL
  
  
  def test_a_cloud_session_is_never_asked_to_turn_updates_on(
```

## Place 9

`packages/stack/tests/maintenance/test_report.py`

```python
          stack=stack,
          fast_forward_report=fast_forward(
              make_configuration(), fork_checkout.git, client_seeing_a_public_upstream()
          ),
          restacked=restack(stack, fork_checkout.git, RecordingPullRequests()),
      )
      document = json.loads(report.to_json_text())
  
      assert document["fast_forward"]["outcome"] == FastForwardOutcome.ALREADY_CURRENT
      assert {entry["branch"] for entry in document["restacked"]} == {
          StackBranch.PARENT,
          StackBranch.CHILD,
      }
      assert document["promotable"] == [StackBranch.PARENT]
      assert document["landed"] == []
      assert document["reparents"] == []
  
  
  def test_a_refused_push_is_printed_with_the_address_git_named_alone(
      fork_checkout: ForkCheckout, capsys: pytest.CaptureFixture[str]
  ):
      """
      The summary shows what the fork answered, whatever address the answer names.
      """
      token = "a-token-of-no-known-shape"
>     a_parent_and_child(fork_checkout)
>     fork_checkout.commit_on(
>         branch=StackBranch.PARENT,
>         name=fork_checkout.own_file(branch=StackBranch.PARENT),
>         content="the parent moved\n",
>     )
      shutil.copy(
          DatasetLocation.MESSAGE_REFUSING_HOOK,
          fork_checkout.fork_path / "hooks" / "pre-receive",
      )
      GitCommandRunner(working_directory=fork_checkout.fork_path).run(
          "config", "refusal.message", f"refused by 'https://{token}@github.com'"
      )
      stack = a_stack(fork_checkout, the_board())
  
      MaintenanceReport.from_pass(
          stack=stack,
          fast_forward_report=None,
          restacked=restack(stack, fork_checkout.git, RecordingPullRequests()),
      ).print_summary()
  
      printed = capsys.readouterr()
      assert "@github.com'" in printed.out
      assert token not in printed.out + printed.err
  
  
  def test_a_whole_pass_leaves_no_board_behind(fork_checkout: ForkCheckout):
      """
      A pass that has finished with the board it was given removes it, so the next pass
      exports a fresh one.
      """
      a_parent_and_child(fork_checkout)
      maintenance = AlreadyResolvedPass.over(fork_checkout, the_board())
      maintenance.board.write_text("{}", encoding="utf-8")
  
      RunReportCommand().run(
          maintenance=maintenance,
          arguments=argparse.Namespace(json=True, summaries=None, stacked_on=None),
      )
  
      assert not maintenance.board.exists()
  
  
  # %% pull requests whose head is not on the fork
  
  
  def a_board_with_a_head_outside_the_fork(
      head_repository: Repository | None,
      base: str = StackBranch.PARENT,
  ) -> list[PullRequest]:
      """
      :param head_repository: Where the extra pull request's head lives, ``None`` once
          deleted.
      :param base: The fork branch the extra pull request is based on.
      :return: The two-branch board plus a ready pull request whose head the fork remote
          has no copy of, read through the export as a pass reads it.
```

## Place 10

`packages/hub/tests/plan_site/test_plan_page_actions.py`

```python
      pull_requests_by_repository = {
          "owner/repo": {
              "1": PullRequestRecord(state=RestPullRequestState.OPEN, draft=False)
          }
      }
      items = [
          item("a", ItemStatus.IN_PROGRESS, pull_request_number=1),
          item("b", ItemStatus.NOT_STARTED, depends_on=["a"]),
      ]
      renderer = make_renderer(
          items, pull_requests_by_repository=pull_requests_by_repository
      )
      page = renderer.render()
      assert page.cards_by_identifier["b"].action is not None
  
  
  def test_action_none_for_a_not_started_item_when_dependency_is_still_a_draft():
      """
      A dependency whose pull request is a draft holds its dependent's button back.
      """
      pull_requests_by_repository = {
          "owner/repo": {
              "1": PullRequestRecord(state=RestPullRequestState.OPEN, draft=True)
          }
      }
>     items = [
>         item("a", ItemStatus.IN_PROGRESS, pull_request_number=1),
>         item("b", ItemStatus.NOT_STARTED, depends_on=["a"]),
>     ]
>     renderer = make_renderer(
>         items, pull_requests_by_repository=pull_requests_by_repository
>     )
      page = renderer.render()
      assert page.cards_by_identifier["b"].action is None
  
  
  def test_action_ready_check_is_order_independent():
      """
      A dependency listed after its dependent still counts as ready.
      """
      # "b" depends on "a", but "a" appears later in plan.items - the
      # dependency's live_state must still be classified before "b"'s
      # action is computed.
      items = [
          item("b", ItemStatus.NOT_STARTED, depends_on=["a"]),
          item("a", ItemStatus.DONE),
      ]
      renderer = make_renderer(items)
      page = renderer.render()
      assert (
          page.cards_by_identifier["b"].action.command == "/plan-item-kickoff test-plan b"
      )
  
  
  def test_action_none_for_a_done_item():
      """
      A done item gets no button.
      """
      renderer = make_renderer([item("a", ItemStatus.DONE)])
      page = renderer.render()
      assert page.cards_by_identifier["a"].action is None
  
  
  def test_action_is_resolve_for_a_blocked_item():
      """
      A blocked item gets the resolve command, labelled Resolve.
      """
      renderer = make_renderer([item("a", ItemStatus.BLOCKED)])
      page = renderer.render()
      action = page.cards_by_identifier["a"].action
      assert action.label == "Resolve"
      assert action.command == "/plan-item-resolve test-plan a"
  
  
  def test_action_is_resume_for_an_in_progress_item():
      """
      An in-progress item gets the resolve command, labelled Resume.
      """
      renderer = make_renderer([item("a", ItemStatus.IN_PROGRESS)])
      page = renderer.render()
      action = page.cards_by_identifier["a"].action
```

## Place 11

`packages/review-triage/src/basstler/review_triage/python_source.py`

```python
      source: str
      """
      The dotted path of the module or module member the statement imports.
      """
  
      bound_path: str
      """
      The dotted path of what the name is bound to: :attr:`source`, or its top package
      when a module is imported without an alias.
      """
  
      def may_bind(self, *, name: str) -> bool:
          """
          :param name: A name the file may refer to.
          :return: Whether the import binds it, as a star import may bind any name.
          """
          return self.bound_name in (name, STAR)
  
  
  @dataclass(frozen=True, kw_only=True)
  class ImportBindings:
      """
      Every name a file's import statements bind.
      """
  
>     bindings: tuple[ImportBinding, ...]
      """
      The bindings, in the order their import statements occur in the file.
      """
  
      def sources_of(self, *, bound_name: str) -> frozenset[str]:
          """
          :param bound_name: A name the imports may bind.
          :return: Everything the statements that may bind it import.
          """
          return frozenset(
              binding.source
              for binding in self.bindings
              if binding.may_bind(name=bound_name)
          )
  
      def successive_paths_of(self, *, bound_name: str) -> list[str]:
          """
          :param bound_name: A name the imports may bind.
          :return: What it may be bound to, one after the other.
          """
          return [
              bound_path
              for bound_path, _ in itertools.groupby(
                  binding.bound_path
                  for binding in self.bindings
                  if binding.may_bind(name=bound_name)
              )
          ]
  
      def agrees_with(self, *, other: ImportBindings) -> bool:
          """
          :param other: The bindings of another version of the file.
          :return: Whether every name both may bind is bound from the same sources, in the
              same order, by both.
          """
          bound_names = {
              binding.bound_name for binding in (*self.bindings, *other.bindings)
          }
          return all(
              self.sources_of(bound_name=bound_name)
              == other.sources_of(bound_name=bound_name)
              and self.successive_paths_of(bound_name=bound_name)
              == other.successive_paths_of(bound_name=bound_name)
              for bound_name in bound_names
              if self.sources_of(bound_name=bound_name)
              and other.sources_of(bound_name=bound_name)
          )
  
  
  # %% the file's parts
  
  
  @dataclass(frozen=True, kw_only=True)
  class PythonSource:
      """
```

## Place 12

`packages/stack/tests/stack/test_model.py`

```python
      :return: An approved branch on the base, otherwise promotable.
      """
      return PullRequest(
          number=1,
          head=StackBranch.FEATURE,
          base=StackBranch.BASE,
          draft=False,
          check_state=check_state,
          head_repository=StackRepository.FORK.value.full_name,
      )
  
  
  def test_failing_checks_withhold_a_branch_from_promotion():
      """
      Failing checks withhold a branch from promotion.
      """
      stack = build(
          [
              a_ready_branch_whose_checks_reached(state)
              for state in (CombinedCheckState.FAILURE, CombinedCheckState.ERROR)
          ]
      )
      assert stack.promotion_order() == []
  
  
> def test_checks_that_have_not_failed_leave_a_branch_promotable():
>     """
>     Checks that have not failed leave a branch promotable.
>     """
>     for state in (
>         CombinedCheckState.NOT_REPORTED,
>         CombinedCheckState.SUCCESS,
>         CombinedCheckState.PENDING,
>         CombinedCheckState.EXPECTED,
>     ):
>         stack = build([a_ready_branch_whose_checks_reached(state)])
>         assert [branch.name for branch in stack.promotion_order()] == [
>             StackBranch.FEATURE
>         ], state
  
  
  def test_only_branches_promotion_would_otherwise_take_count_as_held_by_their_checks():
      """
      Only branches promotion would otherwise take count as held by their checks.
      """
      stack = build(
          [
              a_ready_branch_whose_checks_reached(CombinedCheckState.FAILURE),
              PullRequest(
                  number=2,
                  head=StackBranch.CHILD,
                  base=StackBranch.FEATURE,
                  draft=False,
                  check_state=CombinedCheckState.FAILURE,
                  head_repository=StackRepository.FORK.value.full_name,
              ),
              PullRequest(
                  number=3,
                  head=StackBranch.PARSER,
                  base=StackBranch.BASE,
                  draft=True,
                  check_state=CombinedCheckState.FAILURE,
                  head_repository=StackRepository.FORK.value.full_name,
              ),
          ]
      )
  
      assert [branch.name for branch in stack.withheld_by_failing_checks()] == [
          StackBranch.FEATURE
      ]
  
  
  @pytest.mark.parametrize(
      "state", [CombinedCheckState.PENDING, CombinedCheckState.NOT_REPORTED]
  )
  def test_the_board_reads_the_check_state_back_as_its_verdict(
      tmp_path: Path, state: CombinedCheckState
  ):
      """
      The board reads the check state back as its verdict.
      """
```

## Place 13

`packages/core/tests/test_affected_tests.py`

```python
      )
  
  
  @pytest.mark.parametrize(
      "changed",
      [
          PurePosixPath("docs", "SETUP.md"),
          PurePosixPath("plugin", "skills", "plan-create", "plan-schema.md"),
          PurePosixPath("README.md"),
      ],
      ids=str,
  )
  def test_prose_outside_the_distributions_affects_none(
      affected: AffectedDistributions, changed: PurePosixPath
  ):
      """
      No test runs differently on Windows for a change to documentation.
      """
      assert affected.find_affected_directories(paths=[changed]) == []
  
  
  # %% running every suite
  
  
  @pytest.fixture(scope="module")
> def suite_run(affected: AffectedDistributions) -> SuiteRun:
>     """
>     A run of this workspace's suites at the lowest versions allowed, on a named Python,
>     with arguments for pytest.
>     """
>     return SuiteRun(
>         workspace=affected.workspace,
>         resolution=Resolution.LOWEST_DIRECT,
>         python_version="3.12",
>         pytest_arguments=("-x",),
>     )
  
  
  def test_each_distributions_tests_run_in_the_environment_of_that_distribution(
      suite_run: SuiteRun,
  ):
      """
      A suite sees only its distribution and what that distribution lists for it.
      """
      assert suite_run.suites[:-1] == tuple(
          PytestSuite(
              tests=directory / WorkspaceLocation.TESTS, distribution=distribution
          )
          for distribution, directory in (
              suite_run.workspace.distribution_directories.items()
          )
      )
  
  
  def test_the_shared_helpers_tests_run_in_the_environment_holding_every_distribution(
      suite_run: SuiteRun,
  ):
      """
      The helpers serve every distribution's tests, so their own run beside all of them.
      """
      assert suite_run.suites[-1] == PytestSuite(
          tests=suite_run.workspace.root / WorkspaceLocation.TEST_SUPPORT,
          distribution=Distribution.META_PACKAGE,
      )
  
  
  def test_a_suites_environment_installs_its_distribution_as_the_run_resolves_it(
      suite_run: SuiteRun,
  ):
      """
      The oldest Python runs at the lowest versions allowed, so a lower bound is tested.
      """
      suite = PytestSuite(tests=Path("tests"), distribution=Distribution.HUB)
  
      assert suite_run.sync_call(distribution=suite.distribution).words == (
          UvWord.PROGRAM,
          UvWord.SYNC,
          *Resolution.LOWEST_DIRECT.value,
          UvWord.PACKAGE,
          Distribution.HUB,
          UvWord.PYTHON,
```

## Place 14

`packages/hub/src/basstler/plan_site/local_server.py`

```python
              served_build=state.served_build,
              failure=state.failure,
              rebuilding=state.rebuilding,
              build_state_path=LocalSiteServer.build_state_path,
              poll_milliseconds=round(
                  self.server.rebuild_poll_interval / timedelta(milliseconds=1)
              ),
              reload_script_template=SiteTemplate.LOCAL_BUILD_RELOAD_SCRIPT.name,
              build_state_field=LocalBuildStateField,
              release_notice=self.server.release_notice,
              release_update=self.server.release_update,
              update_state=UpdateState,
              update_field=ReleaseUpdateField,
              update_path=LocalSiteServer.release_update_path,
              form_token=self.server.form_token,
              page_path=self.path,
              plugin_update_command=PluginUpdateCommand,
              plugin_source=PluginSource,
              local_build_attribute=LocalBuildAttribute,
          )
          encoded = (
              BuiltPage(markup=page).add_build_status(build_status=build_status).encode()
          )
          self.send_response(status)
          self.send_header("Content-Type", "text/html; charset=utf-8")
>         self.send_header("Content-Length", str(len(encoded)))
>         self.end_headers()
>         self.wfile.write(encoded)
  
```

## Place 15

`packages/git/src/basstler/git/commands.py`

```python
      and wrong here: a push that silently did nothing would be indistinguishable from one
      that worked.
      """
  
      working_directory: Path
      """
      The checkout every command runs in.
      """
  
      network_timeout: timedelta = NETWORK_TIMEOUT
      """
      How long a command that talks to a remote may run before it is stopped.
      """
  
      def attempt(
          self, *arguments: str, environment: Mapping[str, str] | None = None
      ) -> GitCommandResult:
          """
          Run a command whose failure is an expected outcome.
  
          :param arguments: The git subcommand and its arguments.
          :param environment: Variables to set for this command on top of the process's
              own.
          :return: The finished command.
          """
>         talks_to_remote = arguments[0] in set(RemoteSubcommand)
          try:
              completed = subprocess.run(
                  ["git", *arguments],
                  cwd=self.working_directory,
                  capture_output=True,
                  encoding="utf-8",
                  env={**os.environ, **(environment or {})},
                  timeout=self.network_timeout.total_seconds()
                  if talks_to_remote
                  else None,
              )
          except subprocess.TimeoutExpired:
              return GitCommandResult(
                  arguments=arguments,
                  exit_status=TimedOutStatus.TIMED_OUT,
                  output="",
                  error_output=f"no answer within {self.network_timeout.total_seconds():g} s",
              )
          return GitCommandResult(
              arguments=arguments,
              exit_status=completed.returncode,
              output=completed.stdout.strip(),
              error_output=completed.stderr.strip(),
          )
  
      def run(self, *arguments: str, environment: Mapping[str, str] | None = None) -> str:
          """
          Run a command this module depends on the result of.
  
          :param arguments: The git subcommand and its arguments.
          :param environment: Variables to set for this command on top of the process's
              own.
          :return: Git's stripped stdout.
          :raises GitCommandFailed: If git exits non-zero.
          """
          return (
              self.attempt(*arguments, environment=environment).raise_if_failed().output
          )
  
      def repository_state_path(self, location: RepositoryStateFile) -> Path:
          """
          :param location: Scratch state kept per repository.
          :return: Where it lives for this checkout's repository, the same from every
              worktree of it.
          """
          common_directory = self.run(
              "rev-parse", GitOption.ABSOLUTE_PATHS, GitOption.COMMON_GIT_DIRECTORY
          )
          return Path(common_directory) / location
  
      def fetch(self, remote: str, *references: str) -> None:
          """
          Refresh what this checkout knows about a remote.
  
          :param remote: The remote to fetch from.
```

## Place 16

`packages/basstler/tests/hooks/test_session_start.py`

```python
  """
  
  
  def installed_uv_directory(repository: ScratchRepository) -> Path:
      """
      :param repository: The fixture-built scratch repository.
      :return: Where the session start installs ``uv`` for itself.
      """
      return Path(
          repository.configuration_value(variable_name=ConfigurationVariable.UV_DIRECTORY)
      )
  
  
  def test_installs_uv_when_no_supported_interpreter_is_on_the_path(
      session_start_repository: ScratchRepository,
      stub_bin: ExecutableStubDirectory,
      tmp_path: Path,
  ):
      """
      A machine with no ``uv`` and only an interpreter too old for the package still gets
      an environment: ``uv`` is installed with the ``pip`` there is, and fetches one.
      """
      without_an_environment(session_start_repository)
      stub_bin.install(executable_name=PackageManager.PIP)
      install_log = tmp_path / "pip-calls"
>     environment_log = tmp_path / "uv-calls"
>     search_path = {
>         SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of(
>             search_path=path_without_a_supported_interpreter(tmp_path)
>         )
>     }
> 
>     result = publish_and_run(
>         session_start_repository,
>         environment={
>             **search_path,
>             StubVariable.PIP_CALL_LOG: str(install_log),
>             StubVariable.PIP_INSTALLED_UV: str(
>                 ExecutableStubDirectory.stub_for(executable_name=PackageManager.UV)
>             ),
>             StubVariable.UV_CALL_LOG: str(environment_log),
>             StubVariable.UV_PYTHON: sys.executable,
>         },
>     )
  
      assert result.returncode == 0, result.stderr
      assert summary_value(result.stdout, SummaryLine.DEPENDENCIES) == summary_message(
          SummaryMessage.DEPENDENCIES_ENVIRONMENT_CREATED,
          environment_directory(session_start_repository),
          package_source(session_start_repository),
      )
      assert TextFile(path=install_log).read().splitlines() == [
          "install --target "
          f"{session_start_repository.configuration_value(variable_name=ConfigurationVariable.UV_DIRECTORY)} "
          f"{PackageManager.UV}"
      ]
      assert TextFile(path=environment_log).read().splitlines() == [
          environment_call(session_start_repository),
          uv_installer_call(session_start_repository, **search_path),
      ]
  
  
  def test_installs_uv_with_the_pip_of_an_interpreter_found_by_name(
      session_start_repository: ScratchRepository,
      stub_bin: ExecutableStubDirectory,
      tmp_path: Path,
  ):
      """
      Without ``uv``, the newest supported interpreter on the path installs it, so a
      machine with only a supported Python and its pip still gets an environment.
      """
      without_an_environment(session_start_repository)
      newest = configuration_value(ConfigurationVariable.PYTHON_VERSIONS).split()[0]
      stub_bin.install(executable_name=f"python{newest}")
      stub_bin.install(executable_name=PackageManager.PIP)
      install_log = tmp_path / "pip-calls"
      environment_log = tmp_path / "uv-calls"
      search_path = {
          SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of(
              search_path=path_without_a_supported_interpreter(tmp_path)
          )
```

## Place 17

`packages/plan/tests/plan/test_tracking_issue.py`

```python
  TRACKING_ISSUE = NewPlanTrackingIssue.for_plan(REPOSITORY, PLAN_IDENTIFIER, PLAN_PAGE)
  """
  The plan's tracking issue, not yet opened.
  """
  
  
  def test_the_post_reads_back_from_its_markdown():
      """
      The post renders to Markdown and parses back to the same post.
      """
      post = TRACKING_ISSUE.body
  
      assert PlanTrackingPost.from_markdown(post.markdown) == post
  
  
  def test_a_change_post_reads_back_from_its_markdown():
      """
      A post announcing a change to the plan renders to Markdown and parses back to the
      same post.
      """
      post = PlanChangePost(
          changes="Item **an-item** now depends on **another-item**.",
          reason="The owner agreed to it in the review of #1.",
      )
  
>     assert PlanChangePost.from_markdown(post.markdown) == post
  
  
  def test_the_post_links_the_plan_address():
      """
      The post carries the address of the plan it was given.
      """
      assert TRACKING_ISSUE.body.plan_address == PLAN_PAGE
  
  
  def test_the_title_is_the_bracketed_label_and_the_plan_id():
      """
      The title is the tracking label in brackets followed by the plan's id.
      """
      assert TRACKING_ISSUE.title.split() == [
          f"[{GitHubLabel.PLAN_TRACKING}]",
          PLAN_IDENTIFIER,
      ]
  
  
  def test_the_issue_carries_the_tracking_label():
      """
      The issue is labelled so the listing finds it again.
      """
      assert TRACKING_ISSUE.labels == [GitHubLabel.PLAN_TRACKING]
  
  
  # %% finding or opening the issue
  
  OPEN_ISSUES = json.loads(TextFile(DatasetLocation.PLAN_TRACKING_OPEN_ISSUES).read())
  """
  The open tracking issues of two plans, one of them :data:`PLAN_IDENTIFIER`.
  """
  
  
  def client_listing(listed: list[Any]) -> IssueOpeningClient:
      """
      :param listed: The open tracking issues the listing answers with.
      :return: A client listing them and answering an opening with the recorded issue.
      """
      return IssueOpeningClient(
          opened_issue=json.loads(
              TextFile(DatasetLocation.PLAN_TRACKING_OPENED_ISSUE).read()
          ),
          pages={TRACKING_ISSUE.open_issues_path: [listed]},
      )
  
  
  def test_an_open_issue_of_the_plan_is_taken_rather_than_a_second_opened():
      """
      A rerun after an opening whose save failed finds the issue it opened.
      """
      client = client_listing(OPEN_ISSUES)
  
      found = TRACKING_ISSUE.existing_or_opened(client)
  
```

## Place 18

`packages/core/tests/playbook/test_skill.py`

```python
      An extension heading names the root step it adds to.
      """
      match = SkillInstructions.extended_step_number_pattern.search(heading)
  
      assert (int(match[StepHeadingGroup.STEP_NUMBER]) if match else None) == step_number
  
  
  def test_the_steps_of_a_skill_are_its_numbered_headings():
      """
      The steps of a skill are its numbered headings.
      """
      assert SkillInstructions(
          plugin_root=EXTENDING_PLUGIN, skill=ProcedureSkill()
      ).step_numbers == {1, 2}
  
  
  def test_the_steps_an_extension_adds_to_are_named_by_its_headings():
      """
      The steps an extension adds to are named by its headings.
      """
      assert SkillInstructions(
          plugin_root=EXTENDING_PLUGIN, skill=ExtensionSkill()
      ).extended_step_numbers == {1}
  
  
> def test_a_section_replacing_a_step_is_not_additive():
>     """
>     A section replacing a step is not additive.
>     """
>     assert SkillInstructions(
>         plugin_root=EXTENDING_PLUGIN, skill=ReplacingExtensionSkill()
>     ).non_additive_headings == ("## Instead of step 2: a plan",)
  
```

## Place 19

`packages/basstler/tests/hooks/test_saves_of_two_sessions.py`

```python
      saving = NOTES.save(two_session_repository)
  
      assert saving.returncode == 0, saving.stderr
      assert NOTES.saved(two_session_repository) == note
  
  
  # %% a file with other line endings
  
  
  @either_section
  def test_a_file_whose_every_line_ends_another_way_is_saved_and_merged(
      two_session_repository: ScratchRepository, document: SavedSection
  ):
      """
      An editor may end every line with a carriage return too, which changes no text.
      """
      document.save_from_another_session(two_session_repository, FIRST + MIDDLE + LAST)
      document.start_session(two_session_repository)
      document.save_from_another_session(
          two_session_repository, "- Theirs.\n" + MIDDLE + LAST
      )
      document.edit(two_session_repository, FIRST + MIDDLE + "- Ours.\n")
      path = document.local_instructions(two_session_repository).path
      path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
  
>     saving = document.save(two_session_repository)
> 
>     both = "- Theirs.\n" + MIDDLE + "- Ours.\n"
>     assert saving.returncode == 0, saving.stderr
      assert document.saved(two_session_repository) == both
      assert document.text(two_session_repository) == both
  
  
  # %% a file in another encoding
  
  
  @NEEDS_STUB_AHEAD_OF_GIT_TOOLS
  def test_notes_that_are_no_utf_8_are_saved_and_merged(
      two_session_repository: ScratchRepository,
      stub_bin: ExecutableStubDirectory,
      tmp_path: Path,
  ):
      """
      An editor may write another encoding, which macOS's text tools stop at.
      """
      ours, theirs = "- Un café.\n", "- Theirs.\n"
      NOTES.save_from_another_session(two_session_repository, FIRST + MIDDLE + LAST)
      NOTES.start_session(two_session_repository)
      NOTES.save_from_another_session(two_session_repository, theirs + MIDDLE + LAST)
      NOTES.edit(two_session_repository, FIRST + MIDDLE + ours)
      path = NOTES.local_instructions(two_session_repository).path
      path.write_bytes(path.read_bytes().replace(ours.encode(), ours.encode("latin-1")))
      for executable_name in ("awk", "grep"):
          stub_bin.install(
              executable_name=executable_name, stub_name="text_tool_of_macos"
          )
  
      saving = NOTES.save(
          two_session_repository,
          **{
              SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path()
          },
      )
  
      both = tmp_path / "both.md"
      both.write_bytes((theirs + MIDDLE + ours).encode("latin-1"))
      saved_blob = two_session_repository.run_git(
          "rev-parse",
          f"{ScratchBranch.PERSONAL_NOTES}:{NOTES.saved_path.as_posix()}",
          cwd=two_session_repository.notes_remote_path,
      )
      expected_blob = two_session_repository.run_git("hash-object", str(both))
      assert saving.returncode == 0, saving.stderr
      assert saved_blob.stdout == expected_blob.stdout
      assert both.read_bytes() in path.read_bytes()
  
  
  # %% notes written without the section
  
  
  def test_a_file_written_anew_after_the_session_start_does_not_replace_the_notes(
```

## Place 20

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

## Place 21

`packages/stack/tests/maintenance/test_report.py`

```python
                  draft=False,
                  head_repository=PullRequestHeadRepository.FORK.value.full_name,
              ),
          )
      ).write(path=fork_checkout.project_root / StackStateLocation.BOARD.name)
      monkeypatch.setattr(Configuration, "load", make_configuration)
      monkeypatch.chdir(fork_checkout.project_root)
  
      Stack.load(board=board)
  
      assert (
          fork_checkout.published_commit(
              remote=RemoteName.ORIGIN, branch=StackBranch.LONG_LIVED_BASE
          )
          == published
      )
  
  
  def test_loading_the_stack_names_a_base_the_fork_does_not_have(
      fork_checkout: ForkCheckout, monkeypatch: pytest.MonkeyPatch
  ):
      """
      Loading the stack names a base the fork does not have.
      """
      fork_checkout.branch_from(name=StackBranch.PARENT, start_point=UPSTREAM_BASE)
>     board = BoardExport(
>         pull_requests=(
>             PullRequest(
>                 number=StackPullRequestNumber.PARENT,
>                 head=StackBranch.PARENT,
>                 base=StackBranch.LONG_LIVED_BASE,
>                 draft=False,
>                 head_repository=PullRequestHeadRepository.FORK.value.full_name,
>             ),
>         )
>     ).write(path=fork_checkout.project_root / StackStateLocation.BOARD.name)
      monkeypatch.setattr(Configuration, "load", make_configuration)
      monkeypatch.chdir(fork_checkout.project_root)
  
      stack = Stack.load(board=board)
  
      assert stack.fork_refresh == ForkRefresh(
          missing_branches=(StackBranch.LONG_LIVED_BASE,)
      )
  
  
  def test_the_report_carries_the_branches_the_fork_does_not_have():
      """
      The report carries the branches the fork does not have.
      """
      stack = Stack.build(
          configuration=make_configuration(),
          pull_requests=[],
          is_merged=lambda branch: False,
          is_contained_by=lambda candidate, container: False,
          fork_refresh=ForkRefresh(missing_branches=(StackBranch.LONG_LIVED_BASE,)),
      )
  
      report = MaintenanceReport.from_pass(
          stack=stack, fast_forward_report=None, restacked=[]
      )
  
      assert report.fork_refresh == stack.fork_refresh
  
  
  def test_the_summary_warns_about_each_branch_the_fork_does_not_have(
      caplog: pytest.LogCaptureFixture,
  ):
      """
      The summary warns about each branch the fork does not have.
      """
      report = MaintenanceReport(
          fork_refresh=ForkRefresh(missing_branches=(StackBranch.LONG_LIVED_BASE,))
      )
  
      report.print_summary()
  
      warnings = [
          record.getMessage()
          for record in caplog.records
          if record.levelno == logging.WARNING
```

## Place 22

`packages/rules/src/basstler/code_rules/bash_by_name.py`

```python
      A command line starting bash by its name, and the environment to locate bash in.
      """
  
      node: libcst.List | libcst.Tuple
      """
      The command line.
      """
  
      environment: BashEnvironment
      """
      The environment the fix locates bash in.
      """
  
  
  @dataclass
  class CommandLineFinder(libcst.CSTVisitor):
      """
      Collects the command lines a module starts bash by its name with.
      """
  
      module: PositionedModule
      """
      The module visited.
      """
  
>     found: list[StartedCommandLine] = field(default_factory=list)
      """
      Each command line, in the order of the source.
      """
  
      scopes: list[bool] = field(default_factory=list)
      """
      For each function being visited, whether it has an environment parameter.
      """
  
      @override
      def visit_FunctionDef(self, node: libcst.FunctionDef) -> None:
          """
          Enter the function's scope, noting whether it has an environment parameter.
          """
          self.scopes.append(
              any(
                  parameter.name.value == BashEnvironment.ENVIRONMENT_PARAMETER
                  for parameter in node.params.params
              )
          )
  
      @override
      def leave_FunctionDef(self, original_node: libcst.FunctionDef) -> None:
          """
          Leave the function's scope.
          """
          self.scopes.pop()
  
      @override
      def visit_Call(self, node: libcst.Call) -> None:
          """
          Collect the command line a :mod:`subprocess` function runs.
          """
          self.collect(node)
  
      @override
      def visit_Return(self, node: libcst.Return) -> None:
          """
          Collect the command line a function returns.
          """
          self.collect(node)
  
      def collect(self, node: libcst.CSTNode) -> None:
          """
          Keep the command line *node* hands on when it starts bash by its name.
          """
          captures = BashStarted.captures(node, self.module.metadata)
          if captures is None:
              return
          command = libcst.ensure_type(
              captures[BashStarted.saved_command_name], libcst.List | libcst.Tuple
          )
          self.found.append(
              StartedCommandLine(
                  self.module.positions[command],
```

## Place 23

`packages/stack/tests/maintenance/test_superseded_merges.py`

```python
      )
      fork_checkout.commit_on(
          branch=StackBranch.PARENT, name="a-parent-file", content="moved again\n"
      )
      fork_checkout.run_git(
          "checkout",
          "--quiet",
          "-B",
          StackBranch.CHILD,
          f"{RemoteName.ORIGIN}/{StackBranch.CHILD}",
      )
      fork_checkout.run_git(
          "merge", "--quiet", "--message", restack_message, StackBranch.PARENT
      )
      fork_checkout.run_git(
          "push", "--quiet", RemoteName.ORIGIN, f"{StackBranch.CHILD}:{StackBranch.CHILD}"
      )
      fork_checkout.run_git("fetch", "--quiet", RemoteName.ORIGIN)
      hand_made_merge = fork_checkout.published_commit(
          remote=RemoteName.ORIGIN, branch=StackBranch.CHILD
      )
      fork_checkout.commit_on(
          branch=StackBranch.PARENT, name="a-parent-file", content="and again\n"
      )
  
>     child = restack_once(fork_checkout)[StackBranch.CHILD]
> 
>     assert child.outcome == RestackOutcome.PUSHED
>     assert fork_checkout.git.contains(
>         candidate=hand_made_merge, descendant=f"{RemoteName.ORIGIN}/{StackBranch.CHILD}"
>     )
  
  
  def test_replacing_a_merge_never_overwrites_a_push_the_pass_did_not_see(
      fork_checkout: ForkCheckout,
  ):
      """
      Staleness is arranged by winding the remote-tracking ref back to the merge, which is
      the state a concurrent push leaves this checkout in.
      """
      a_parent_and_child(fork_checkout)
      fork_checkout.commit_on(
          branch="a-parent", name="a-parent-file", content="the parent moved\n"
      )
      restack_once(fork_checkout)
      stale = fork_checkout.published_commit(remote="origin", branch="a-child")
      fork_checkout.run_git("checkout", "--quiet", "-B", "a-side-line", stale)
      fork_checkout.commit_on(
          branch="a-parent", name="a-parent-file", content="moved again\n"
      )
      fork_checkout.run_git("checkout", "--quiet", "a-side-line")
      somebody_else_s = fork_checkout.commit(
          name="a-file-somebody-else-pushed", content="not ours\n"
      )
      fork_checkout.run_git("push", "--quiet", "origin", "a-side-line:a-child")
      fork_checkout.run_git("update-ref", "refs/remotes/origin/a-child", stale)
  
      child = restack_once(fork_checkout)["a-child"]
  
      assert child.outcome == RestackOutcome.PUSH_REJECTED
      assert fork_checkout.commit_on_the_fork(branch="a-child") == somebody_else_s
  
  
  def test_replacing_superseded_merges_authorises_rewriting_published_history():
      """
      A merge that replaces superseded merges is pushed with a lease.
      """
      replacing = ProposedPush.publishing(
          remote=make_configuration().fork_remote,
          branch="a-branch",
          strategy=IntegrationStrategy.MERGE,
          replaces_superseded_merges=True,
      )
  
      assert replacing.lease == PushLease()
  
  
  # %% a repository naming no upstream
  
  
  def test_a_branch_on_the_base_keeps_one_merge_of_it_with_no_upstream(
```

## Place 24

`packages/git/src/basstler/git/remote_traffic.py`

```python
          """
  
      @property
      @abstractmethod
      def destination(self) -> str:
          """
          :return: The path git opens to note its traffic.
          """
  
      @property
      def inherited_descriptors(self) -> tuple[int, ...]:
          """
          :return: The file descriptors the command has to inherit to note its traffic.
          """
          return ()
  
      @property
      def environment(self) -> dict[GitVariable, str]:
          """
          :return: The variables that make git note its traffic.
          """
          return dict.fromkeys(
              (GitVariable.TRACE_PACKETS, GitVariable.TRACE_PACKFILE), self.destination
          )
  
>     def has_been_silent_for(self, *, limit: timedelta) -> bool:
>         """
>         :param limit: The longest silence allowed.
>         :return: Whether there was no traffic for that long.
>         """
>         return time.monotonic() - self.last_seen >= limit.total_seconds()
  
      def has_lasted(self, *, limit: timedelta) -> bool:
          """
          :param limit: The longest a command may run.
          :return: Whether the command started that long ago.
          """
          return time.monotonic() - self.started >= limit.total_seconds()
  
  
  # %% noted in a pipe
  
  
  @dataclass(kw_only=True)
  class PipedRemoteTraffic(RemoteTraffic):
      """
      Traffic git notes in a pipe, of which nothing stays once this process ends, however
      it ends.
      """
  
      write_descriptor: int
      """
      The end of the pipe git writes to.
      """
  
      @classmethod
      @contextmanager
      def watched(cls) -> Iterator[Self]:
          read_descriptor, write_descriptor = os.pipe()
          # A program git runs may close what it inherits and reuse the number for a file
          # of its own, which git would then write to: scripts reuse only low numbers.
          inherited = fcntl.fcntl(write_descriptor, fcntl.F_DUPFD_CLOEXEC, 100)
          os.close(write_descriptor)
          with open(inherited, "wb", buffering=0):
              traffic = cls(write_descriptor=inherited)
              threading.Thread(
                  target=traffic.read_all,
                  kwargs={"read_descriptor": read_descriptor},
                  daemon=True,
              ).start()
              yield traffic
  
      @property
      def destination(self) -> str:
          return f"/dev/fd/{self.write_descriptor}"
  
      @property
      def inherited_descriptors(self) -> tuple[int, ...]:
          """
          :attr:`RemoteTraffic.inherited_descriptors`: the end git writes to.
          """
```

## Place 25

`packages/basstler/tests/hooks/test_session_start.py`

```python
              SummaryMessage.SESSION_START_STEP_NOT_CHECKED
          )
  
  
  def test_a_runner_that_fails_leaves_one_row_saying_so(
      session_start_repository: ScratchRepository,
  ):
      """
      A playbook the runner cannot read fails it; the summary says so on one row, and
      its other lines are still there.
      """
      result = run_with_playbook(session_start_repository, PlaybookSnippet.UNDECLARED)
  
      assert result.returncode == 0, result.stderr
      error = PlaybookNotDeclared(
          path=session_start_repository.project_root / ProjectLocation.PLAYBOOK,
          variable=PlaybookFileVariable.PLAYBOOK,
      )
      assert summary_value(result.stdout, SummaryLine.SESSION_START_STEPS) == (
          summary_message(
              SummaryMessage.SESSION_START_STEPS_NOT_RUN,
              str(error).splitlines()[-1],
              f'"${{BASSTLER_PYTHON}}" -m {basstler.playbook.session_start.__name__}',
          )
      )
>     for label in (SummaryLine.RELEASE, SummaryLine.ENVIRONMENTS):
>         assert summary_value(result.stdout, label) == summary_message(
>             SummaryMessage.SESSION_START_STEP_NOT_CHECKED
>         )
      assert summary_value(result.stdout, SummaryLine.SETUP) == summary_message(
          SummaryMessage.SETUP_NOT_CHECKED, SetupVerdict.retry_command
      )
  
  
  # %% one environment per project
  
  
  def other_project(repository: ScratchRepository) -> Path:
      """
      :param repository: The fixture-built scratch repository.
      :return: A second git repository beside its project, sharing its package home.
      """
      project = repository.project_root.parent / "other-project"
      project.mkdir()
      repository.run_git("init", "--quiet", cwd=project)
      return project
  
  
  def configuration_value_in(
      repository: ScratchRepository, project: Path, variable_name: str, **overrides: str
  ) -> str:
      """
      :param repository: The fixture-built scratch repository, whose plugin is sourced.
      :param project: The project the session names as its own.
      :param variable_name: A variable the shell configuration assigns.
      :param overrides: Further variables the run sets.
      :return: Its value once the configuration is sourced for *project*.
      """
      return repository.configuration_output(
          command=f'printf "%s" "${{{variable_name}}}"',
          **{ScrubbedEnvironmentPrefix.PROJECT_DIRECTORY: str(project), **overrides},
      )
  
  
  def environment_of(repository: ScratchRepository, project: Path) -> Path:
      """
      Stand in for the environment a session start in *project* created, recording the
      project it belongs to.
  
      :param repository: The fixture-built scratch repository.
      :param project: The project the environment belongs to.
      :return: The environment's directory.
      """
      directory = Path(
          configuration_value_in(
              repository, project, BasstlerVariable.ENVIRONMENT_DIRECTORY
          )
      )
      directory.mkdir(parents=True)
      repository.configuration_output(
          command=ShellConfigurationFunction.RECORD_BASSTLER_PROJECT,
```

## Place 26

`packages/core/src/basstler/suite_reads.py`

```python
                  TraceMarker.RESUMED_END
              )
              arguments = self.unfinished_arguments.pop(process, "")
              return TracedCall(
                  process, name, arguments, rest.rpartition(TraceMarker.RESULT)[2]
              )
          name, parenthesis, rest = written.partition(TraceMarker.ARGUMENTS_START)
          if not parenthesis or not name.isidentifier():
              return None
          if rest.endswith(TraceMarker.UNFINISHED):
              self.unfinished_arguments[process] = rest.removesuffix(
                  TraceMarker.UNFINISHED
              )
              return None
          arguments, _, result = rest.rpartition(TraceMarker.RESULT)
          return TracedCall(process, name, arguments, result)
  
      def move(self, process: int, directory: PurePosixPath) -> None:
          """
          Set the working directory of *process*, placing the paths it waited for.
          """
          for path in self.unplaced_paths.pop(process, []):
              self.keep(directory / path)
          self.working_directories[process] = directory
  
>     def keep(self, path: PurePosixPath) -> PurePosixPath:
          """
          Add *path* to :attr:`paths` when it is within :attr:`root`.
  
          :return: *path* without its ``..`` and ``.`` parts.
          """
          normal = PurePosixPath(posixpath.normpath(path))
          if normal.is_relative_to(self.root):
              self.paths.add(normal)
          return normal
  
      def repository_paths(self) -> list[PurePosixPath]:
          """
          :return: Each path read that a change to the repository can hold - outside git's
              own records and what it ignores - relative to the root, in order.
          """
          relative = sorted(
              path.relative_to(self.root)
              for path in self.paths
              if not path.relative_to(self.root).is_relative_to(
                  WorkspaceLocation.GIT_DIRECTORY.as_posix()
              )
          )
          ignored = subprocess.run(
              (GitWord.PROGRAM, GitWord.CHECK_IGNORE, GitWord.STANDARD_INPUT),
              input="".join(f"{path}\n" for path in relative),
              cwd=self.root,
              capture_output=True,
              encoding="utf-8",
          ).stdout.splitlines()
          ignored_paths = {PurePosixPath(path) for path in ignored}
          return [path for path in relative if path not in ignored_paths]
  
      def report(self, suite: PurePosixPath, own_areas: Iterable[PurePosixPath]) -> str:
          """
          :param suite: The suite's directory, relative to the root.
          :param own_areas: The directories the suite reads by its own nature, whose
              paths are only counted.
          :return: The paths read outside *own_areas*, by directory, in Markdown.
          """
          paths = self.repository_paths()
          own = tuple(own_areas)
          outside = [
              path for path in paths if not any(path.is_relative_to(area) for area in own)
          ]
          entries = Counter(
              path.parent if path.parent.parts else path for path in outside
          )
          lines = [
              f"### Reads of `{suite}`",
              "",
              f"{len(paths)} repository paths, {len(outside)} of them outside the "
              "suite's own areas:",
              "",
              "| Directory or file | Paths read |",
              "|---|---|",
```

## Place 27

`packages/plan/src/basstler/plan/structure.py`

```python
  
      @property
      def identifier(self) -> str:
          """
          The item's effective identifier: :attr:`id`, or :attr:`branch` if unset.
          """
          return self.id or self.branch
  
      @property
      def anchor(self) -> str:
          """
          The ``id`` of this item's card on its plan's page, which a link names after
          ``#`` to reach that card.
          """
          return self.anchor_of(identifier=self.identifier)
  
      @staticmethod
      def anchor_of(*, identifier: str) -> str:
          """
          :param identifier: An item's :attr:`identifier`.
          :return: The :attr:`anchor` of that item's card.
          """
          return f"item-{identifier}"
  
      @property
>     def status_and_drift_css_class(self) -> str:
>         """
>         The item card's dynamic CSS class suffix: ``status-<member name>``, plus ``has-
>         drift`` once :attr:`drift_description` is set.
>         """
>         drift_suffix = " has-drift" if self.drift_description else ""
>         return f"{self.status_css_class(status=self.status)}{drift_suffix}"
  
      @staticmethod
      def status_css_class(*, status: ItemStatus) -> str:
          """
          :param status: An item status.
          :return: The CSS class a card with that status carries.
          """
          return f"status-{status.name.lower()}"
  
      @classmethod
      def from_mapping(
          cls, *, data: dict[str, Any], plan_focus: list[str] | None = None
      ) -> Item:
          """Build an item from one entry of plan.yaml's ``items[]`` - only
          called after :meth:`PlanValidator.validate` has already confirmed the data
          is well-formed, except that a malformed ``experiment`` reads as a blocker.
  
          :param plan_focus: The focus the item serves when it names none.
          """
          notes = data.get(ManifestKey.NOTES.key)
          kind = data.get(ManifestKey.KIND.key)
          own_focus = data.get(ManifestKey.FOCUS.key)
          experiment = data.get(ManifestKey.EXPERIMENT.key)
          experiment_problem = (
              None
              if experiment is None
              else MalformedExperiment.from_experiment(
                  experiment=experiment, item_identifier=PlanItem(content=data).identifier
              )
          )
          return cls(
              title=data[ManifestKey.TITLE.key],
              branch=data.get(ManifestKey.BRANCH.key),
              track=data[ManifestKey.TRACK.key],
              status=ItemStatus(data[ManifestKey.STATUS.key]),
              id=data.get(ManifestKey.IDENTIFIER.key),
              pull_request_number=data.get(ManifestKey.PULL_REQUEST_NUMBER.key),
              repository=data.get(ManifestKey.REPOSITORY.key),
              session=sanitize_http_url(data.get(ManifestKey.SESSION.key)),
              difficulty=PlanItem(content=data).difficulty,
              kind=WorkKind(kind) if kind else None,
              focus=[own_focus] if own_focus else list(plan_focus or []),
              size_estimate=data.get(ManifestKey.SIZE.key),
              notes=notes.strip() if notes else None,
              depends_on=list(data.get(ManifestKey.DEPENDS_ON.key) or []),
              external_dependencies=[
                  ExternalDependency.from_content(content=entry)
                  for entry in data.get(ManifestKey.EXTERNAL_DEPENDENCIES.key) or []
              ],
```

## Place 28

`packages/reviews/tests/upstream_reviews/test_command_line.py`

```python
  # %% pull request resolution
  
  
  def test_a_branch_resolves_to_the_forks_own_pull_request():
      """A branch resolves to the forks own pull request."""
      client = ReplayingClient(responses=[RecordedResponse.BRANCH_PULL_REQUESTS.load()])
  
      number = make_reader(client).resolve_pull_request_number(branch=Example.BRANCH)
  
      assert number == RECORDED_PULL_REQUEST_NUMBER
  
  
  def test_the_branch_name_and_upstream_are_sent_as_variables():
      """The branch name and upstream are sent as variables."""
      client = ReplayingClient(responses=[RecordedResponse.BRANCH_PULL_REQUESTS.load()])
  
      make_reader(client).resolve_pull_request_number(branch=Example.BRANCH)
  
      assert client.calls[0].variables == {
          QueryVariable.OWNER: Example.UPSTREAM_OWNER,
          QueryVariable.NAME: Example.UPSTREAM_NAME,
          QueryVariable.HEAD_REF_NAME: Example.BRANCH,
      }
  
  
> def test_a_branch_is_claimed_in_any_letter_case_of_the_fork_owner():
>     """
>     GitHub names an account regardless of letter case, so the fork's owner may be given
>     in another one than the account was created in.
>     """
>     reader = UpstreamPullRequestReader(
>         client=ReplayingClient(
>             responses=[RecordedResponse.BRANCH_PULL_REQUESTS.load()]
>         ),
>         upstream_repository=UPSTREAM,
>         fork_owner=Example.FORK_OWNER.upper(),
>     )
> 
>     number = reader.resolve_pull_request_number(branch=Example.BRANCH)
> 
>     assert number == RECORDED_PULL_REQUEST_NUMBER
  
  
  def test_a_branch_of_another_contributor_is_not_claimed():
      """A branch of another contributor is not claimed."""
      client = ReplayingClient(
          responses=[RecordedResponse.BRANCH_PULL_REQUESTS_FOREIGN_OWNER.load()]
      )
  
      with pytest.raises(UpstreamPullRequestNotFound) as raised:
          make_reader(client).resolve_pull_request_number(branch=Example.BRANCH)
  
      assert raised.value.branch == Example.BRANCH
      assert raised.value.fork_owner == Example.FORK_OWNER
  
  
  def test_a_branch_never_promoted_upstream_is_reported_clearly():
      """A branch never promoted upstream is reported clearly."""
      client = ReplayingClient(
          responses=[RecordedResponse.BRANCH_PULL_REQUESTS_NONE.load()]
      )
  
      with pytest.raises(UpstreamPullRequestNotFound) as raised:
          make_reader(client).resolve_pull_request_number(
              branch=Example.UNPROMOTED_BRANCH
          )
  
      assert raised.value.upstream == UPSTREAM
  
  
  # %% errors
  
  
  def declared_errors() -> list[type[UpstreamReadError]]:
      """
      :return: Every error class declared as a dataclass of its own, at any depth below
          :class:`UpstreamReadError`.
      """
      declared, pending = [], [UpstreamReadError]
      while pending:
          error = pending.pop()
```

## Place 29

`packages/plan/tests/plan/test_size_limits.py`

```python
          ],
      )
      PlanFiles(
          manifest=DatasetLocation.PLAN_WITH_LANDED_ITEMS,
          roadmap=DatasetLocation.ROADMAP_OF_STANDING_RULES,
      ).stage(destination=destination)
      assert dependencies_saved_in(dependent_directory) == [
          reference_to(plan.manifest, open_item.identifier)
      ]
  
  
  def test_staging_a_finished_plan_drops_every_dependency_on_it(tmp_path):
      """
      Staging a finished plan drops every dependency on it.
      """
      plan = PlanManifest.from_file(path=DatasetLocation.PLAN_ALL_LANDED)
      destination = PlanFiles(
          manifest=tmp_path / plan.identifier / PlanDocument.MANIFEST,
          roadmap=tmp_path / plan.identifier / PlanDocument.ROADMAP,
      )
      dependent_directory = tmp_path / "dependent-plan"
      plan_depending_on(
          dependent_directory,
          [reference_to(plan, item.identifier) for item in plan.items],
      )
>     PlanFiles(
>         manifest=DatasetLocation.PLAN_ALL_LANDED,
>         roadmap=DatasetLocation.ROADMAP_OF_STANDING_RULES,
>     ).stage(destination=destination)
>     assert dependencies_saved_in(dependent_directory) == []
  
  
  def test_staging_a_finished_plan_drops_a_dependency_on_it_as_a_whole(tmp_path):
      """
      A plan waiting for every item of the finished one no longer waits for it.
      """
      plan = PlanManifest.from_file(path=DatasetLocation.PLAN_ALL_LANDED)
      destination = PlanFiles(
          manifest=tmp_path / plan.identifier / PlanDocument.MANIFEST,
          roadmap=tmp_path / plan.identifier / PlanDocument.ROADMAP,
      )
      dependent_directory = tmp_path / "dependent-plan"
      plan_depending_on(
          dependent_directory, [PlanReference(plan_id=plan.identifier).text]
      )
  
      PlanFiles(
          manifest=DatasetLocation.PLAN_ALL_LANDED,
          roadmap=DatasetLocation.ROADMAP_OF_STANDING_RULES,
      ).stage(destination=destination)
  
      assert dependencies_saved_in(dependent_directory) == []
  
  
  def test_staging_an_unfinished_plan_keeps_a_dependency_on_it_as_a_whole(tmp_path):
      """
      A plan waiting for every item of another goes on waiting while one is open.
      """
      plan = LandedItemsPlan.read()
      destination = PlanFiles(
          manifest=tmp_path / plan.manifest.identifier / PlanDocument.MANIFEST,
          roadmap=tmp_path / plan.manifest.identifier / PlanDocument.ROADMAP,
      )
      dependent_directory = tmp_path / "dependent-plan"
      dependencies = [PlanReference(plan_id=plan.manifest.identifier).text]
      plan_depending_on(dependent_directory, dependencies)
  
      PlanFiles(
          manifest=DatasetLocation.PLAN_WITH_LANDED_ITEMS,
          roadmap=DatasetLocation.ROADMAP_OF_STANDING_RULES,
      ).stage(destination=destination)
  
      assert dependencies_saved_in(dependent_directory) == dependencies
  
  
  def test_staging_saves_an_edit_to_another_item_when_an_unchanged_item_is_over_its_limit(
      tmp_path,
  ):
      """
      Staging saves an edit to another item when an unchanged item is over its limit.
      """
```

## Place 30

`packages/plan/tests/plan/test_item_brief.py`

```python
          path for path in client.reads if path.startswith(f"/{upstream.api_path}/")
      ] == []
  
  
  # %% work stacked on that was not handed over
  
  
  def test_the_brief_of_an_item_with_external_dependencies_says_what_to_do_with_them():
      """
      The session continuing the item is told to decide what to do with the external work,
      and the records it decides from are the item's own.
      """
      record = ExternalDependency(
          reference="other-plan/some-item",
          title="Some item",
          status=ItemStatus.IN_PROGRESS,
          plan_description="What the other plan is for.",
      )
      item = PlanItem(
          content={
              **BRIEFED_ITEM.content,
              ManifestKey.EXTERNAL_DEPENDENCIES.key: [record.content],
          }
      )
  
>     brief = yaml.safe_load(
>         ItemBrief(
>             manifest=BRIEFED_MANIFEST,
>             item=item,
>             live_state=UNREAD_LIVE_STATE,
>             dependencies=[],
>             roadmap=Roadmap(entries=[], format_violations=[]),
>             repository_rules=RepositoryRules(),
>         ).render()
>     )
  
      assert brief[ItemBriefKey.EXTERNAL_DEPENDENCIES_GUIDANCE] == (
          ExternalDependency.guidance
      )
  
  
  def test_the_brief_of_an_item_without_external_dependencies_has_no_such_guidance(
      briefed_repository: ScratchRepository,
      pull_request_source: RecordedPullRequestSource,
  ):
      """
      The brief of an item without external dependencies has no such guidance.
      """
      brief = read_brief(briefed_repository, pull_request_source)
  
      assert ItemBriefKey.EXTERNAL_DEPENDENCIES_GUIDANCE not in brief
  
  
  # %% pages to read while implementing the item
  
  
  def test_the_brief_of_an_item_with_sources_says_to_read_and_compare_with_them():
      """
      An item naming sources is told to read and compare with them.
      """
      item = PlanItem(
          content={
              **BRIEFED_ITEM.content,
              ManifestKey.SOURCES.key: [ITEM_SOURCE.to_json()],
          }
      )
  
      brief = yaml.safe_load(
          ItemBrief(
              manifest=BRIEFED_MANIFEST,
              item=item,
              live_state=UNREAD_LIVE_STATE,
              dependencies=[],
              roadmap=Roadmap(entries=[], format_violations=[]),
              repository_rules=RepositoryRules(),
          ).render()
      )
  
      assert brief[ItemBriefKey.SOURCES_GUIDANCE] == ReferenceSource.guidance
  
  
```

## Place 31

`packages/plan/tests/plan/test_size_limits.py`

```python
      dependent_directory = tmp_path / "dependent-plan"
      plan_depending_on(
          dependent_directory,
          [
              *(
                  reference_to(plan.manifest, identifier)
                  for identifier in landed_identifiers
              ),
              reference_to(plan.manifest, open_item.identifier),
          ],
      )
      PlanFiles(
          manifest=DatasetLocation.PLAN_WITH_LANDED_ITEMS,
          roadmap=DatasetLocation.ROADMAP_OF_STANDING_RULES,
      ).stage(destination=destination)
      assert dependencies_saved_in(dependent_directory) == [
          reference_to(plan.manifest, open_item.identifier)
      ]
  
  
  def test_staging_a_finished_plan_drops_every_dependency_on_it(tmp_path):
      """
      Staging a finished plan drops every dependency on it.
      """
      plan = PlanManifest.from_file(path=DatasetLocation.PLAN_ALL_LANDED)
>     destination = PlanFiles(
>         manifest=tmp_path / plan.identifier / PlanDocument.MANIFEST,
>         roadmap=tmp_path / plan.identifier / PlanDocument.ROADMAP,
>     )
      dependent_directory = tmp_path / "dependent-plan"
      plan_depending_on(
          dependent_directory,
          [reference_to(plan, item.identifier) for item in plan.items],
      )
      PlanFiles(
          manifest=DatasetLocation.PLAN_ALL_LANDED,
          roadmap=DatasetLocation.ROADMAP_OF_STANDING_RULES,
      ).stage(destination=destination)
      assert dependencies_saved_in(dependent_directory) == []
  
  
  def test_staging_a_finished_plan_drops_a_dependency_on_it_as_a_whole(tmp_path):
      """
      A plan waiting for every item of the finished one no longer waits for it.
      """
      plan = PlanManifest.from_file(path=DatasetLocation.PLAN_ALL_LANDED)
      destination = PlanFiles(
          manifest=tmp_path / plan.identifier / PlanDocument.MANIFEST,
          roadmap=tmp_path / plan.identifier / PlanDocument.ROADMAP,
      )
      dependent_directory = tmp_path / "dependent-plan"
      plan_depending_on(
          dependent_directory, [PlanReference(plan_id=plan.identifier).text]
      )
  
      PlanFiles(
          manifest=DatasetLocation.PLAN_ALL_LANDED,
          roadmap=DatasetLocation.ROADMAP_OF_STANDING_RULES,
      ).stage(destination=destination)
  
      assert dependencies_saved_in(dependent_directory) == []
  
  
  def test_staging_an_unfinished_plan_keeps_a_dependency_on_it_as_a_whole(tmp_path):
      """
      A plan waiting for every item of another goes on waiting while one is open.
      """
      plan = LandedItemsPlan.read()
      destination = PlanFiles(
          manifest=tmp_path / plan.manifest.identifier / PlanDocument.MANIFEST,
          roadmap=tmp_path / plan.manifest.identifier / PlanDocument.ROADMAP,
      )
      dependent_directory = tmp_path / "dependent-plan"
      dependencies = [PlanReference(plan_id=plan.manifest.identifier).text]
      plan_depending_on(dependent_directory, dependencies)
  
      PlanFiles(
          manifest=DatasetLocation.PLAN_WITH_LANDED_ITEMS,
          roadmap=DatasetLocation.ROADMAP_OF_STANDING_RULES,
      ).stage(destination=destination)
  
```

## Place 32

`packages/hub/tests/plan_site/test_live_progress.py`

```python
      newer = [
          api_pull_request(
              PullRequestReference(repository=OPEN_PULL_REQUEST.repository, number=number)
          )
          for number in range(
              OPEN_PULL_REQUEST.number + MAXIMUM_PULL_REQUESTS_PER_PAGE,
              OPEN_PULL_REQUEST.number,
              -1,
          )
      ]
      merged = api_pull_request(OPEN_PULL_REQUEST, MERGED_NOW)
      pages = {1: newer, 2: [merged]}
  
      open_with_listings(
          browser_page,
          hub_page(tmp_path),
          {
              OPEN_PULL_REQUEST.repository: lambda number: (
                  HTTPStatus.OK,
                  pages.get(number, []),
              ),
              ELSEWHERE_PULL_REQUEST.repository: refused,
          },
      )
  
>     (repository,) = built.repositories
>     expect(progress_line(browser_page, REPOSITORY_CARD)).to_have_text(
>         merged_since_build(repository).progress_label
>     )
  
  
  # %% the stages an item reaches
  
  
  def test_an_item_not_started_without_a_pull_request_reaches_no_stage():
      """
      An item not started without a pull request reaches no stage.
      """
      stages = LiveStateDisplay().reached_stages
      assert stages[ItemStatus.NOT_STARTED][LiveState.NO_PULL_REQUEST] == []
  
  
  def test_an_item_with_a_draft_pull_request_is_only_started():
      """
      An item with a draft pull request is only started.
      """
      stages = LiveStateDisplay().reached_stages
      assert stages[ItemStatus.IN_PROGRESS][LiveState.OPEN_DRAFT] == [
          ProgressStage.STARTED
      ]
  
  
  def test_an_item_whose_pull_request_merged_reaches_every_stage():
      """
      An item whose pull request merged reaches every stage.
      """
      stages = LiveStateDisplay().reached_stages
      assert stages[ItemStatus.IN_PROGRESS][LiveState.MERGED] == list(ProgressStage)
  
  
  # %% how the script writes a share
  
  
  @pytest.mark.parametrize(
      "percentage",
      [12.5, 13.5, 12.25, 12.35, 4.45, 100 / 3, 0.0, 100.0],
      ids=lambda percentage: f"{percentage:g}",
  )
  @pytest.mark.parametrize(
      "decimal_places",
      [StageShare.label_decimal_places, StageShare.width_decimal_places],
      ids=["label", "width"],
  )
  def test_the_script_writes_a_share_as_the_build_does(
      browser_page: Page, percentage: float, decimal_places: int
  ):
      """
      The script writes a share as the build does.
      """
      script = TemplatePage.render_named_template(
          template_name=SiteTemplate.LIVE_PROGRESS_SCRIPT.name,
```

## Place 33

`test_support/basstler_testing/recorded_durations.py`

```python
          """
          :return: The record :meth:`write` wrote at *path*.
          """
          return cls(**json.loads(path.read_bytes()))
  
      def write(self, path: Path) -> None:
          """
          Write the record to *path*, its tests in name order.
          """
          content = json.dumps(asdict(self), indent=2, sort_keys=True) + "\n"
          path.write_bytes(content.encode("utf-8"))
  
      def merged_with(self, other: RecordedDurations) -> RecordedDurations:
          """
          :param other: A later record.
          :return: Both records, *other*'s duration of a test replacing this one's.
          """
          return RecordedDurations({**self.seconds, **other.seconds})
  
      def seconds_of(self, identifier: str) -> float:
          """
          :param identifier: A test's node id.
          :return: Its recorded seconds, or the median of those recorded for a test that
              has none.
          """
>         if identifier in self.seconds:
>             return self.seconds[identifier]
>         if not self.seconds:
>             return UNRECORDED_SECONDS
>         return median(self.seconds.values())
  
  
  def join_records() -> None:
      """
      Write the records named on the command line, joined, to the first path it names.
      """
      parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
      parser.add_argument("joined", type=Path, help="The record to write.")
      parser.add_argument("records", type=Path, nargs="+", help="The records to join.")
      arguments = parser.parse_args()
      joined = RecordedDurations({})
      for record in arguments.records:
          joined = joined.merged_with(RecordedDurations.read(record))
      joined.write(arguments.joined)
  
  
  if __name__ == "__main__":
      join_records()
  
```

## Place 34

`packages/hub/tests/plan_site/test_promotion_recheck.py`

```python
      site.build(output=tmp_path)
      draft = api_pull_request(OPEN_PULL_REQUEST, {PullRequestField.DRAFT: True})
      open_first_plan_page(browser_page, tmp_path, answers_with((HTTPStatus.OK, draft)))
      card = open_item_card(browser_page)
  
      card.locator(CHECKS_OVERRIDE).check()
  
      expect(card.locator(PROMOTION_REASON)).to_have_text(PromotionBlocker.DRAFT.value)
  
  
  def test_overriding_failed_checks_works_when_github_refuses_the_recheck(
      a_failing_fork_source: RecordedPullRequestSource,
      site: RepositorySite,
      browser_page: Page,
      tmp_path: Path,
  ):
      """
      A recheck GitHub answers as not found still lets the override enable the button.
      """
      site.build(output=tmp_path)
      open_first_plan_page(
          browser_page, tmp_path, answers_with((HTTPStatus.NOT_FOUND, {}))
      )
      card = open_item_card(browser_page)
  
>     card.locator(CHECKS_OVERRIDE).check()
> 
>     expect(card.locator(CONTRIBUTE)).to_have_attribute("href", LinkAttribute.present)
  
```

## Place 35

`packages/basstler/tests/plan/item_bootstrap/test_open.py`

```python
          pull_request_opener=RecordingPullRequestOpener(number=99),
      )
  
      result = WorkOpener(project_root=bootstrap_repository.project_root).open(
          request=open_request(pull_request_number=57),
          pull_request_opener=RecordingPullRequestOpener(),
      )
  
      assert result.pull_request_number == 57
  
  
  # %% creating the pull request on GitHub
  
  
  def a_new_pull_request() -> NewPullRequest:
      """:return: A pull request to create from the new branch."""
      repository = Repository(owner="example-owner", name="example-repo")
      return NewPullRequest(
          base=Branch(repository=repository, name=ScratchBranch.WORK),
          head=Branch(repository=repository, name=NEW_BRANCH),
          title="An item that has not been started",
          body="What it does.",
      )
  
  
> def test_a_lost_connection_while_creating_a_pull_request_ends_as_a_bootstrap_error():
      """
      The command prints a :class:`BootstrapError`; anything else ends in a traceback.
      """
      with silent_server() as port_nothing_listens_on_afterwards:
          api_root = f"http://127.0.0.1:{port_nothing_listens_on_afterwards}"
  
      with pytest.raises(BootstrapError):
          GitHubPullRequestOpener(api_root=api_root).open_pull_request(
              pull_request=a_new_pull_request()
          )
  
  
  def test_creating_a_pull_request_waits_no_longer_than_the_network_timeout(
      monkeypatch: pytest.MonkeyPatch,
  ):
      """
      A request that sets no timeout of its own waits for ever.
      """
      github = AnswersEveryRequest(
          body={PullRequestField.NUMBER.key: PULL_REQUEST_NUMBER},
          status=HTTPStatus.CREATED,
      )
      monkeypatch.setattr(urllib.request.OpenerDirector, "open", github.open)
      pull_request = a_new_pull_request()
  
      created = GitHubPullRequestOpener().open_pull_request(pull_request=pull_request)
  
      assert created == PullRequestReference(
          repository=pull_request.base.repository, number=PULL_REQUEST_NUMBER
      )
      assert github.allowed_waits == [NETWORK_TIMEOUT.total_seconds()]
  
  
  def test_a_pull_request_github_refuses_is_reported_as_refused(
      monkeypatch: pytest.MonkeyPatch,
  ):
      """
      The failure carries the reason GitHub gave.
      """
      reason = "No commits between the two branches"
      github = AnswersEveryRequest(
          body={"message": reason}, status=HTTPStatus.UNPROCESSABLE_ENTITY
      )
      monkeypatch.setattr(urllib.request.OpenerDirector, "open", github.open)
  
      with pytest.raises(PullRequestRefusedError) as refusal:
          GitHubPullRequestOpener().open_pull_request(pull_request=a_new_pull_request())
  
      assert reason in refusal.value.detail
  
  
  @pytest.mark.parametrize(
      ("token", "authorization"),
      [("example-token", "Bearer example-token"), ("", None)],
      ids=["a token in the environment", "no token in the environment"],
```

## Place 36

`test_support/basstler_testing/constants/paths.py`

```python
  
  
  class RuleFixExample(PathEnumeration):
      """
      The examples every fix is tested on.
      """
  
      DIRECTORY = DatasetLocation.DIRECTORY / "rule-fixes"
      """
      A directory for each fixable checker, named after its class, holding one directory
      per example with a :class:`RuleFixExampleFile` of each kind.
      """
  
  
  class ProgramToFix(PathEnumeration):
      """
      Programs that break rules and print what each place that may be fixed gives, which
      is to stay the same once they are fixed.
      """
  
      DIRECTORY = DatasetLocation.DIRECTORY / "programs-to-fix"
      """
      The directory holding them.
      """
  
>     TEXT_FILES = DIRECTORY / "text-files.py"
>     """
>     Text and bytes read and written through functions and methods named alike.
>     """
  
>     FILE_URLS = DIRECTORY / "file-urls.py"
>     """
>     Paths, hosts and texts put after ``file://``.
>     """
  
>     UNPROVED_NAMES = DIRECTORY / "unproved-names.py"
>     """
>     Functions and methods named as those of files and paths, of what the program does
>     not prove to be one.
>     """
  
  
  class RuleFixExampleFile(StrEnum):
      """
      The files of one example of a fix.
      """
  
      BEFORE = "before.py"
      """
      The code breaking the rule.
      """
  
      AFTER = "after.py"
      """
      The same code once fixed, exactly as the fix writes it.
      """
  
  
  class PlaybookSnippet(PathEnumeration):
      """
      Projects' playbook modules and a plugin built from a playbook.
      """
  
      DIRECTORY = DatasetLocation.DIRECTORY / "playbook"
      """
      The snippets' directory.
      """
  
      DECLARED = DIRECTORY / "declared"
      """
      A project whose playbook module declares a playbook of basstler-core alone.
      """
  
      EMPTY = DIRECTORY / "empty"
      """
      A project whose playbook module declares a playbook with no components.
      """
  
      FEATURE_HINTS = DIRECTORY / "feature-hints"
      """
      A project whose playbook module declares two feature hints and nothing else.
```

## Place 37

`packages/basstler/tests/hooks/test_saves_of_two_sessions.py`

```python
      scratch_repository.publish_notes_branch(
          files={ProjectLocation.GIT_IDENTITY: SCRATCH_IDENTITY.to_git_config_file()}
      )
      scratch_repository.resolve_notes_remote_to()
      return scratch_repository
  
  
  # %% changes to different lines
  
  
  @either_section
  def test_changes_of_two_sessions_to_different_lines_are_both_kept(
      two_session_repository: ScratchRepository, document: SavedSection
  ):
      """
      A save keeps what another session saved since this one read the section, on the
      branch and in the local instructions.
      """
      document.save_from_another_session(two_session_repository, FIRST + MIDDLE + LAST)
      document.start_session(two_session_repository)
      document.save_from_another_session(
          two_session_repository, "- Theirs.\n" + MIDDLE + LAST
      )
      document.edit(two_session_repository, FIRST + MIDDLE + "- Ours.\n")
  
>     saving = document.save(two_session_repository)
> 
>     both = "- Theirs.\n" + MIDDLE + "- Ours.\n"
>     assert saving.returncode == 0, saving.stderr
      assert document.saved(two_session_repository) == both
      assert document.text(two_session_repository) == both
  
  
  @either_section
  def test_a_change_after_the_sessions_own_save_is_kept(
      two_session_repository: ScratchRepository, document: SavedSection
  ):
      """
      A second save of one session compares with its first, not with what the session
      start read.
      """
      document.save_from_another_session(two_session_repository, "- Read.\n")
      document.start_session(two_session_repository)
      document.edit(two_session_repository, FIRST + MIDDLE + LAST)
      assert document.save(two_session_repository).returncode == 0
      document.save_from_another_session(
          two_session_repository, "- Theirs.\n" + MIDDLE + LAST
      )
      document.edit(two_session_repository, FIRST + MIDDLE + "- Ours.\n")
  
      saving = document.save(two_session_repository)
  
      assert saving.returncode == 0, saving.stderr
      assert (
          document.saved(two_session_repository) == "- Theirs.\n" + MIDDLE + "- Ours.\n"
      )
  
  
  # %% changes to the same line
  
  
  @either_section
  def test_changes_to_the_same_line_are_saved_only_once_joined(
      two_session_repository: ScratchRepository, document: SavedSection
  ):
      """
      Where both sessions changed a line, nothing is saved and the section holds both
      versions, until the session has joined them.
      """
      document.save_from_another_session(two_session_repository, FIRST)
      document.start_session(two_session_repository)
      document.save_from_another_session(two_session_repository, "- Theirs.\n")
      document.edit(two_session_repository, "- Ours.\n")
  
      stopped = document.save(two_session_repository)
      shown = document.text(two_session_repository).splitlines()
      stopped_again = document.save(two_session_repository)
      left_on_the_branch = document.saved(two_session_repository)
      document.edit(two_session_repository, "- Ours and theirs.\n")
      saving = document.save(two_session_repository)
  
```

## Place 38

`packages/plan/tests/plan/test_structure.py`

```python
      Item from mapping reads the questions the item is an experiment on.
      """
      questions = experiment_plan_questions()
      item = Item.from_mapping(data=manifest_item("a", experiment=questions))
      assert (item.experiment_questions, item.is_experiment) == (questions, True)
  
  
  def test_item_from_mapping_reads_whether_the_item_is_a_verdict():
      """
      Item from mapping reads whether the item is a verdict.
      """
      assert Item.from_mapping(data=manifest_item("a", verdict=True)).is_verdict
  
  
  def test_item_from_mapping_is_neither_experiment_nor_verdict_unless_marked():
      """
      Item from mapping is neither experiment nor verdict unless marked.
      """
      plain_item = Item.from_mapping(data=manifest_item("a"))
      assert (plain_item.is_experiment, plain_item.is_verdict) == (False, False)
  
  
  # %% where an item's pull request lives
  
  
> def test_an_item_without_its_own_repository_lives_in_the_plan_default():
>     """
>     An item without its own repository lives in the plan default.
>     """
>     plan = plan_holding([item_in_live_state("a", LiveState.NO_PULL_REQUEST)])
>     assert plan.repository_of(item=plan.items[0]) == Repository.parse(
>         text=plan.default_repository
>     )
  
  
  def test_an_item_naming_its_own_repository_lives_there():
      """
      An item naming its own repository lives there.
      """
      own_item = item_in_live_state("a", LiveState.NO_PULL_REQUEST)
      own_item.repository = "elsewhere/repo"
      plan = plan_holding([own_item])
      assert plan.repository_of(item=own_item) == Repository.parse(
          text=own_item.repository
      )
  
  
  # %% a whole plan as a dependency
  
  
  def plan_holding(items: list[Item], landed_item_count: int = 0) -> Plan:
      """
      :param items: The plan's items.
      :param landed_item_count: How many items landed and were dropped.
      :return: A plan holding exactly those items.
      """
      return Plan(
          id="p",
          title="P",
          description="d",
          default_repository="owner/repo",
          waves=[],
          tracks=[],
          items=items,
          landed_item_count=landed_item_count,
      )
  
  
  def item_in_live_state(identifier: str, live_state: LiveState) -> Item:
      """
      :param identifier: The item's id.
      :param live_state: Its pull request's live state.
      :return: An in-progress item whose pull request is in *live_state*.
      """
      in_progress_item = Item(
          title=identifier,
          branch=identifier,
          track="track-1",
          status=ItemStatus.IN_PROGRESS,
          id=identifier,
      )
```

## Place 39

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
>     fork_repository = Repository.parse(text=fork)
>     github = GitHubRestClient()
>     fork_pull_request = ForkPullRequestTarget.from_command_line(
>         fork=fork_repository, pull_request=pull_request, branch=branch
>     ).find(github=github)
      refreshes = MirrorRefreshes(
          fork=fork_repository,
          action_branch=RemoteBranch(
              repository=GitHubRemote(
                  git=GitCommandRunner(working_directory=project_root or Path.cwd()),
                  location=remote,
              ),
              name=ActionBranch.NAME,
          ),
          upstream=Repository.parse(text=upstream),
      )
      installed = refreshes.installed_commit()
      if installed is None:
          raise MirrorNotInstalled(remote=remote)
      commit = refreshes.commit_refresh(
          installed=installed, fork_pull_request=fork_pull_request
      )
      refreshes.push_refresh(
          commit=commit, fork_pull_request=fork_pull_request
      ).raise_if_failed()
      run = MirrorRunStart(
          refreshes=refreshes, fork_pull_request=fork_pull_request, runs=github
      ).started_run(commit=commit)
      logger.info(
          f"Refreshing the upstream review of #{fork_pull_request.number} in "
          f"{run.web_url}; read it once that run ends."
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
      fork_repository = Repository.parse(text=fork)
      github = GitHubRestClient()
      fork_pull_request = ForkPullRequestTarget.from_command_line(
          fork=fork_repository, pull_request=pull_request, branch=branch
      ).find(github=github)
      comment = StickyComment(
          issue=fork_pull_request, post_type=UpstreamReviewsPost
      ).find(github=github)
```

## Place 40

`packages/plan/src/basstler/plan/exceptions.py`

```python
              "does"
          )
  
  
  @dataclass
  class MissingDifficulty(ValidationProblem):
      """
      A new item carries no ``difficulty``.
      """
  
      item_identifier: str
      """
      The offending item's effective id.
      """
  
      def error_message(self) -> str:
          return f"new item {self.item_identifier!r} has no difficulty"
  
      def suggest_correction(self) -> str:
          """
          Unlike :meth:`ValidationProblem.suggest_correction`, names the difficulties and
          where one is set.
          """
          return (
              f"judge how hard the item is ({', '.join(ItemDifficulty)}; see "
>             "plugin/skills/plan-create/plan-schema.md, 'Choosing the difficulty'): set "
              "difficulty in plan.yaml, or pass --difficulty to "
              "basstler.plan.item_bootstrap's record or update"
          )
  
  
  @dataclass
  class InvalidDependsOn(ValidationProblem):
      """
      An item's ``depends_on`` isn't a list.
  
      A plain string is iterable character-by-character in Python, so without this check a
      string ``depends_on`` would silently be misread as one dependency per character
      instead of failing loudly.
      """
  
      item_identifier: str
      """
      The offending item's effective id.
      """
  
      actual_type: type
      """
      The type ``depends_on`` actually held, instead of ``list``.
      """
  
      def error_message(self) -> str:
          return f"item {self.item_identifier!r} depends_on must be a list, got {self.actual_type.__name__}"
  
  
  @dataclass
  class InvalidBlockers(ValidationProblem):
      """
      An item's ``blockers`` isn't a list.
  
      A plain string is iterable character-by-character in Python, so without this check a
      string ``blockers`` would silently be misread as one blocker per character instead
      of failing loudly.
      """
  
      item_identifier: str
      """
      The offending item's effective id.
      """
  
      actual_type: type
      """
      The type ``blockers`` actually held, instead of ``list``.
      """
  
      def error_message(self) -> str:
          return f"item {self.item_identifier!r} blockers must be a list, got {self.actual_type.__name__}"
  
  
  @dataclass
  class InvalidExternalDependencies(ValidationProblem):
```

## Place 41

`packages/git/src/basstler/git/remote_branch.py`

```python
  
      def fetch_attempt(self) -> GitCommandResult:
          """
          :return: The fetch of this branch into :attr:`local_reference`, whether or not it
              succeeded.
          """
          return self.repository.git.attempt(
              "fetch",
              GitOption.QUIET,
              GitOption.NO_TAGS,
              GitOption.NO_WRITE_FETCH_HEAD,
              GitOption.END_OF_OPTIONS,
              self.repository.location,
              f"+{self.reference}:{self.local_reference}",
          )
  
      def read_latest(self, *, path: str | Path) -> str | None:
          """
          :param path: The file's path from the branch's root.
          :return: Its text at the branch's current tip without the final newline, or
              ``None`` when the remote has no such branch or the branch no such file.
          """
          tip = self.fetch()
          return self.repository.git.file_at(commit=tip, path=path) if tip else None
  
>     def read_every_latest(self, *, directory: str | Path, file_name: str) -> list[str]:
>         """
>         :param directory: A directory from the branch's root.
>         :param file_name: The name of the files to read.
>         :return: The text of every file of that name anywhere under the directory at
>             the branch's current tip, in path order; empty when the remote has no such
>             branch.
>         """
>         tip = self.fetch()
>         if tip is None:
>             return []
>         return [
>             self.repository.git.file_at(commit=tip, path=path)
>             for path in sorted(self.repository.git.paths_at(directory, commit=tip))
>             if path.name == file_name
>         ]
  
      def attempt_write(
          self, *, files: Mapping[str, FileContent], message: str, attempts: int = 3
      ) -> FileWrite:
          """
          Commit files onto the branch's latest tip and push them, again on top of another
          writer's commit when that landed first.
  
          :param files: What to write, by path, each without its final newline.
          :param message: The commit message.
          :param attempts: How many times to commit and push before giving up.
          :return: The last commit and its push, failed when every attempt was refused.
          """
          for _ in range(attempts):
              commit = self.commit_on(parent=self.fetch(), files=files, message=message)
              pushed = self.repository.git.push(
                  proposed=ProposedPush(
                      remote=self.repository.location,
                      refspec=f"{commit}:{self.reference}",
                  )
              )
              if pushed.succeeded:
                  break
          return FileWrite(commit=commit, push=pushed)
  
      def write(
          self, *, files: Mapping[str, FileContent], message: str, attempts: int = 3
      ) -> str:
          """
          Like :meth:`attempt_write`, but a refused push is an error.
  
          :return: The pushed commit.
          :raises GitCommandFailed: If the last push is refused too.
          """
          written = self.attempt_write(files=files, message=message, attempts=attempts)
          written.push.raise_if_failed()
          return written.commit
  
      def attempt_create(
          self,
```

## Place 42

`packages/plan/tests/plan/test_merged_items.py`

```python
  
  def notes_root_holding(plan: LandedItemsPlan, root: Path) -> Path:
      """
      :param plan: The dataset plan.
      :param root: An empty directory standing in for a checkout of the notes branch.
      :return: The plan's manifest there, written with an empty branch index beside it.
      """
      manifest_path = (
          root / ProjectLocation.PLANS / plan.manifest.identifier / PlanDocument.MANIFEST
      )
      manifest_path.parent.mkdir(parents=True)
      plan.manifest.write(path=manifest_path)
      (root / ProjectLocation.PLAN_BRANCH_INDEX).parent.mkdir(parents=True)
      (root / ProjectLocation.PLAN_BRANCH_INDEX).write_text("", encoding="utf-8")
      return manifest_path
  
  
  def test_every_plan_drops_its_merged_items_as_a_save_would(
      plan: LandedItemsPlan, tmp_path: Path
  ):
      """
      Recording every plan prunes a merged item exactly as saving its plan would.
      """
      manifest_path = notes_root_holding(plan, tmp_path)
      in_progress = plan.item_with_status(status=ItemStatus.IN_PROGRESS)
>     source = RecordedPullRequestSource(
>         records={
>             plan.pull_request_of_item_with_status(status=ItemStatus.IN_PROGRESS): MERGED
>         }
>     )
> 
>     MergedItemsInEveryPlan(pull_request_source=source).apply(root=tmp_path)
  
      assert (
          PlanManifest.from_file(path=manifest_path)
          == plan.manifest.mark_items_done(
              identifiers={in_progress.identifier}
          ).without_landed_items()
      )
  
  
  def test_every_plan_whose_items_all_merged_is_removed(
      plan: LandedItemsPlan, tmp_path: Path
  ):
      """
      A plan whose every item merged is removed from the notes branch.
      """
      manifest_path = notes_root_holding(plan, tmp_path)
      plan_of_pull_requests = PlanManifest(
          content={
              **plan.manifest.content,
              ManifestKey.ITEMS.key: [
                  item.content
                  for item in plan.manifest.items
                  if item.pull_request_number is not None
              ],
          }
      )
      plan_of_pull_requests.write(path=manifest_path)
      source = RecordedPullRequestSource(
          records={
              plan.pull_request_of_item_with_status(status=ItemStatus.IN_PROGRESS): MERGED
          }
      )
  
      MergedItemsInEveryPlan(pull_request_source=source).apply(root=tmp_path)
  
      assert not manifest_path.parent.exists()
  
  
  def test_every_plan_regenerates_the_branch_index(plan: LandedItemsPlan, tmp_path: Path):
      """
      The index names the branches of the items left, and no longer the landed ones'.
      """
      manifest_path = notes_root_holding(plan, tmp_path)
      queued = plan.item_with_status(status=ItemStatus.NOT_STARTED)
      queued_branch = "queued-branch"
      PlanManifest(
          content={
              **plan.manifest.content,
              ManifestKey.ITEMS.key: [
```

## Place 43

`packages/stack/tests/maintenance/test_restack.py`

```python
      )
  
      child = next(outcome for outcome in outcomes if outcome.branch == StackBranch.CHILD)
      assert child.outcome == RestackOutcome.PUSHED
      after = fork_checkout.published_commit(
          remote=RemoteName.ORIGIN, branch=StackBranch.CHILD
      )
      assert after != before
      assert child.pushed_commit == after
  
  
  def test_a_branch_is_integrated_where_git_merges_only_by_fast_forward(
      fork_checkout: ForkCheckout,
  ):
      """
      A person's setting for their own merges does not stop a restack.
      """
      a_parent_and_child(fork_checkout)
      fork_checkout.commit_on(
          branch=StackBranch.PARENT,
          name=fork_checkout.own_file(branch=StackBranch.PARENT),
          content="the parent moved\n",
      )
      fork_checkout.git.run("config", "merge.ff", "only")
  
>     outcomes = restack(
>         a_stack(fork_checkout, the_board()), fork_checkout.git, RecordingPullRequests()
>     )
> 
>     child = next(outcome for outcome in outcomes if outcome.branch == StackBranch.CHILD)
      assert child.outcome is RestackOutcome.PUSHED
      assert child.pushed_commit == fork_checkout.published_commit(
          remote=RemoteName.ORIGIN, branch=StackBranch.CHILD
      )
  
  
  def test_a_conflicting_integration_pushes_nothing_and_names_the_files(
      fork_checkout: ForkCheckout,
  ):
      """
      A conflicting integration pushes nothing and names the files.
      """
      a_parent_and_child(fork_checkout)
      fork_checkout.commit_on(
          branch=StackBranch.PARENT,
          name=FixtureFile.CONTESTED,
          content="the parent's version\n",
      )
      fork_checkout.commit_on(
          branch=StackBranch.CHILD,
          name=FixtureFile.CONTESTED,
          content="the child's version\n",
      )
      before = fork_checkout.published_commit(
          remote=RemoteName.ORIGIN, branch=StackBranch.CHILD
      )
  
      outcomes = restack(
          a_stack(fork_checkout, the_board()), fork_checkout.git, RecordingPullRequests()
      )
  
      child = next(outcome for outcome in outcomes if outcome.branch == StackBranch.CHILD)
      assert child.outcome == RestackOutcome.CONFLICT
      assert child.conflicting_paths == (FixtureFile.CONTESTED,)
      assert (
          fork_checkout.published_commit(
              remote=RemoteName.ORIGIN, branch=StackBranch.CHILD
          )
          == before
      )
  
  
  def a_local_commit_never_published(fork_checkout: ForkCheckout, branch: str) -> str:
      """
      Commit on a branch without publishing it, as a resolved conflict is before its push.
  
      :param fork_checkout: The checkout to commit in.
      :param branch: The branch to commit on.
      :return: The commit, which only this checkout has.
      """
      fork_checkout.run_git("checkout", "--quiet", branch)
```

## Place 44

`packages/plan/tests/plan/test_model_scale.py`

```python
      ]
  
  
  # %% the personal setting
  
  
  def test_no_setting_is_the_standard_scale():
      """
      A person who picked no scale is on the standard one.
      """
      assert ModelScaleSetting.from_yaml(text="") == ModelScaleSetting(
          scale=ModelScale.STANDARD
      )
  
  
  @pytest.mark.parametrize("scale", list(ModelScale))
  def test_a_setting_reads_back_what_it_renders(scale: ModelScale):
      """
      The file a setting writes is one it reads.
      """
      setting = ModelScaleSetting(scale=scale)
  
      assert ModelScaleSetting.from_yaml(text=setting.render()) == setting
  
  
> def test_a_setting_naming_no_shipped_scale_is_refused():
>     """
>     A scale basstler does not ship is an error, not a fallback to the default.
>     """
>     rendered = ModelScaleSetting(scale=ModelScale.MAX).render()
> 
>     with pytest.raises(pydantic.ValidationError):
>         ModelScaleSetting.from_yaml(text=rendered.replace(ModelScale.MAX, "unlimited"))
  
  
  def test_a_missing_setting_file_is_the_default_setting(tmp_path: Path):
      """
      The plan site builds for an owner who never picked a scale.
      """
      assert (
          ModelScaleSetting.from_file(path=tmp_path / "absent.yaml")
          == ModelScaleSetting()
      )
  
  
  # %% a person's own setting in a checked-out plans directory
  
  BUILDER_LOGIN = "a-builder"
  """
  The login of a person whose own scale file a plans directory may hold.
  """
  
  BRANCH_DEFAULT = ModelScale.MAX
  """
  The scale the branch's ``_model-scale.yaml`` holds in :func:`plans_directory`, which is
  not :attr:`ModelScale.STANDARD`, so a result that is it can only come from that file.
  """
  
  OWN_PICK = ModelScale.STANDARD
  """
  The scale :data:`BUILDER_LOGIN` picked for themselves in :func:`plans_directory`.
  """
  
  
  @pytest.fixture
  def plans_directory(tmp_path: Path) -> Path:
      """
      :return: A plans directory whose branch default is :data:`BRANCH_DEFAULT` and whose
          builder picked :data:`OWN_PICK`.
      """
      TextFile(path=tmp_path / ProjectLocation.MODEL_SCALE.name).write(
          text=ModelScaleSetting(scale=BRANCH_DEFAULT).render()
      )
      personal = tmp_path / ProjectLocation.PERSONAL_MODEL_SCALES.name
      personal.mkdir()
      TextFile(
          path=personal / ModelScaleSetting.personal_file_name(login=BUILDER_LOGIN)
      ).write(text=ModelScaleSetting(scale=OWN_PICK).render())
      return tmp_path
  
  
```

## Place 45

`packages/rules/tests/code_rules/test_checker.py`

```python
      Moving the module keeps its committed overlong docstring out of the check.
      """
      subprocess.run(["git", "mv", "module.py", "moved.py"], cwd=repository, check=True)
      check = CodeRulesCheck(
          (ProseLengthChecker(),), StagedLines(GitCommandRunner(repository))
      )
  
      violations = check.violations([repository / "moved.py"])
  
      assert violations == []
  
  
  def test_a_whole_file_checker_reports_code_the_staged_change_leaves_alone(tmp_path):
      """
      Moving a module with a pattern written as text still reports the pattern, as the
      pattern check reads every line of each file it is given.
      """
      CommittedFile(PatternSnippet.HAND_WRITTEN).commit_into(tmp_path)
      subprocess.run(["git", "mv", "module.py", "moved.py"], cwd=tmp_path, check=True)
      path = tmp_path / "moved.py"
      checker = HandWrittenPatternChecker()
      check = CodeRulesCheck((checker,), StagedLines(GitCommandRunner(tmp_path)))
  
      violations = check.violations([path])
  
>     assert violations == list(checker.violations(path))
  
  
  # %% the kind of file each checker reads
  
  
  @dataclass(frozen=True)
  class EveryFileReportingChecker(CodeRuleChecker):
      """
      Reports the first line of every file it is given.
      """
  
      def violations(self, path: Path) -> Iterator[CodeRuleViolation]:
          yield CodeRuleViolation(path, 1, 1, "given")
  
  
  @dataclass(frozen=True)
  class EveryMetadataReportingChecker(EveryFileReportingChecker):
      """
      Reads distribution metadata, reporting the first line of every file it is given.
      """
  
      @classproperty
      @override
      def checked_file(cls) -> CheckedFile:
          return CheckedFile.DISTRIBUTION_METADATA
  
  
  def test_each_file_is_given_only_to_the_checkers_reading_its_kind():
      """
      A Python file goes to the checker reading Python sources, a ``pyproject.toml`` to
      the one reading distribution metadata.
      """
      python_checker = EveryFileReportingChecker()
      metadata_checker = EveryMetadataReportingChecker()
      python_source = ProseSnippet.OVERLONG_MODULE_DOCSTRING.value
      metadata = DownstreamRequirementSnippet.SIBLING_PINS.value
  
      given = {
          checker: [
              violation.path
              for violation in CodeRulesCheck((checker,)).violations(
                  [python_source, metadata]
              )
          ]
          for checker in (python_checker, metadata_checker)
      }
  
      assert given == {python_checker: [python_source], metadata_checker: [metadata]}
  
```

## Place 46

`packages/review-triage/src/basstler/review_triage/python_source.py`

```python
      def imports_found_by(self, reading: NameReading) -> frozenset[NameBinding]:
          """
          :param reading: One of :attr:`readings`.
          :return: The imports that may bind its name; where one stands counts only below
              the reading, which finds it when it is in a function called later.
          """
          return frozenset(
              replace(binding, readings_above=0)
              if number < reading.bindings_above
              else binding
              for number, binding in enumerate(self.bindings)
              if binding.source is not None and binding.may_bind(name=reading.name)
          )
  
      def agrees_with(self, *, other: NameBindings) -> bool:
          """
          :param other: The bindings of another version of the file, the same but for its
              imports.
          :return: Whether every name both may import is bound from the same sources, in
              the same order, by both, and every reading finds the same imports.
          """
          bound_names = {
              binding.bound_name for binding in (*self.bindings, *other.bindings)
          }
          return all(
>             self.sources_of(bound_name=bound_name)
>             == other.sources_of(bound_name=bound_name)
>             and self.successive_paths_of(bound_name=bound_name)
>             == other.successive_paths_of(bound_name=bound_name)
>             for bound_name in bound_names
>             if self.sources_of(bound_name=bound_name)
>             and other.sources_of(bound_name=bound_name)
>         ) and Counter(map(self.imports_found_by, self.readings)) == Counter(
              map(other.imports_found_by, other.readings)
          )
  
  
  # %% the file's parts
  
  
  @dataclass(frozen=True, kw_only=True)
  class PythonSource:
      """
      One version of a Python file, split into the parts a change to it is judged by.
      """
  
      text: str
      """
      The file's content.
      """
  
      @cached_property
      def tree(self) -> ast.Module:
          """
          The file's syntax tree.
  
          :raises SyntaxError: If the file is not valid Python.
          """
          return ast.parse(self.text)
  
      def renamed_tree(self, *, renames: RenameMap) -> ast.Module:
          """
          :param renames: The renames to apply.
          :return: A copy of :attr:`tree` with every identifier the renames rename
              replaced.
          """
          tree = copy.deepcopy(self.tree)
          IdentifierRenamer(renames=renames).visit(tree)
          return tree
  
      def code(self, *, renames: RenameMap) -> str:
          """
          :param renames: The renames to apply first.
          :return: The file's syntax tree without its imports, other than those of
              ``__future__`` and those whose place matters, and with every documentation
              string emptied, dumped as text.
          """
          tree = self.renamed_tree(renames=renames)
          fixed_nodes = self.nodes_whose_place_matters(tree=tree)
          for node in list(ast.walk(tree)):
              for field_name, value in ast.iter_fields(node):
```

## Place 47

`packages/hub/tests/plan_site/test_recommendations.py`

```python
          )
          for position, reason in enumerate(reasons)
      )
  
  
  def test_only_pull_requests_waiting_for_review_count_against_the_limit(
      recommendations: Recommendations,
  ):
      """
      Of two pull requests waiting for review, one whose checks run and an assigned issue,
      the two count.
      """
      ranking = dataclasses.replace(
          recommendations,
          waiting=waiting_for(
              WaitingReason.REVIEW,
              WaitingReason.CHECKS_RUNNING,
              WaitingReason.REVIEW,
              WaitingReason.ASSIGNEE,
          ),
      )
      assert ranking.awaiting_review_count == 2
  
  
  @pytest.mark.parametrize(
>     ("limit", "is_reached"),
>     [(1, True), (2, True), (3, False)],
      ids=["below the count", "equal to the count", "above the count"],
  )
  def test_the_limit_is_reached_once_as_many_wait_as_it_allows(
      recommendations: Recommendations, limit: int, is_reached: bool
  ):
      """
      Two pull requests wait for review.
      """
      ranking = dataclasses.replace(
          recommendations,
          waiting=waiting_for(WaitingReason.REVIEW, WaitingReason.REVIEW),
          awaiting_review_limit=limit,
      )
      assert ranking.is_at_awaiting_review_limit is is_reached
  
  
  # %% the ranked list by kind
  
  
  def test_the_tasks_are_grouped_by_kind_in_rank_order(
      recommendations: Recommendations,
  ):
      """
      A bug, a task of no kind, another bug and a feature: each kind is listed where its
      first task ranks, holding its tasks in rank order.
      """
      first, second = recommendations.tasks
      bug, no_kind, other_bug, feature = (
          dataclasses.replace(first, kind=WorkKind.BUG),
          dataclasses.replace(second, kind=None),
          dataclasses.replace(second, title="another bug", kind=WorkKind.BUG),
          dataclasses.replace(first, title="a feature", kind=WorkKind.FEATURE),
      )
      ranking = dataclasses.replace(
          recommendations, tasks=(bug, no_kind, other_bug, feature)
      )
      assert ranking.tasks_by_kind == (
          TasksOfOneKind(WorkKind.BUG, (bug, other_bug)),
          TasksOfOneKind(None, (no_kind,)),
          TasksOfOneKind(WorkKind.FEATURE, (feature,)),
      )
  
  
  def test_only_tasks_with_a_finding_are_listed_to_fix(recommendations: Recommendations):
      """
      The issue has no finding; the open item names no kind.
      """
      assert recommendations.tasks_to_fix == (recommendations.tasks[1],)
  
  
  # %% the hub page
  
  
  def test_the_hub_shows_every_task_with_why_it_is_actionable_and_its_command(
```

## Place 48

`test_support/basstler_testing/maintenance/forked_scratch_repository.py`

```python
      def advance_default_branch_of(self, *, destination: str, commit_count: int) -> str:
          """
          Add commits to a remote's default branch that this clone does not have, leaving
          this clone's own copy where it was and the work branch checked out.
  
          :param destination: The remote name or URL to publish the commits to.
          :param commit_count: How many commits to add.
          :return: The remote's new tip.
          """
          starting_point = self.local_default_branch_tip()
          self.check_out_default_branch()
          for index in range(commit_count):
              self.repository.write(
                  relative_path=SHARED_FILE,
                  content=f"a revision from elsewhere ({index})\n",
              )
              self.repository.commit_everything(
                  message=f"a commit from elsewhere ({index})"
              )
          tip = self.local_default_branch_tip()
          self.publish_default_branch_to(destination=destination)
          self.repository.run_git("checkout", "--quiet", ScratchBranch.WORK)
          self.set_local_default_branch_to(commit=starting_point)
          return tip
  
>     def advance_local_default_branch(self) -> str:
>         """
>         Commit onto this clone's default branch alone, the one state a fast-forward cannot
>         reconcile.
> 
>         :return: The commit the default branch now points at.
>         """
>         self.check_out_default_branch()
>         self.repository.write(
>             relative_path="a-local-only-change.txt", content="only here\n"
>         )
>         self.repository.commit_everything(message="a commit the upstream does not have")
>         self.repository.run_git("checkout", "--quiet", ScratchBranch.WORK)
>         return self.local_default_branch_tip()
  
      def set_local_default_branch_to(self, *, commit: str) -> None:
          """
          Move this clone's default branch without touching the fork's.
  
          :param commit: The commit to move it to.
          """
          self.repository.run_git("update-ref", f"refs/heads/{DEFAULT_BRANCH}", commit)
  
      def delete_local_default_branch(self) -> None:
          """
          Leave this clone with no copy of the default branch, as a clone checked out
          straight onto a work branch has.
          """
          self.repository.run_git("branch", "--quiet", "-D", DEFAULT_BRANCH)
  
      def check_out_default_branch(self) -> None:
          """
          Put the working tree on the default branch, as a session doing trunk work is.
          """
          self.repository.run_git("checkout", "--quiet", DEFAULT_BRANCH)
  
      def start_a_session_branch(self) -> None:
          """
          Cut a branch from this clone's default branch and check it out, as a cloud session
          is started on one with no commits of its own.
          """
          self.repository.run_git(
              "checkout", "--quiet", "-B", SESSION_BRANCH, DEFAULT_BRANCH
          )
  
      def track_the_session_branch_without_publishing_it(self) -> None:
          """
          Point the fork's tracking ref for the session branch at its tip without pushing
          it, as a cloud session's setup does for a branch the fork does not have yet.
          """
          self.repository.run_git(
              "update-ref", self.session_branch_tracking_reference, "HEAD"
          )
  
      def commit_on_the_session_branch(self) -> str:
          """
```

## Place 49

`packages/reviews/tests/upstream_reviews/test_open_pull_requests_action.py`

```python
      )
  
      assert (
          OpenPullRequestsAnswer.from_json(data=json.loads(json.dumps(answer.to_json())))
          == answer
      )
  
  
  # %% the run
  
  
  def test_the_run_commits_its_answer_onto_the_request_s_branch(
      fork: Fork, tmp_path, monkeypatch
  ):
      """
      The run commits its answer onto the request s branch.
      """
      monkeypatch.setattr(
          GitHubRepository,
          "from_environment",
          classmethod(lambda cls, repository: an_upstream()),
      )
      ActionInstallation(branch_or_tag=BRANCH_OR_TAG).install(branch=fork.branch)
      read = ActionRead(branch=fork.branch, request=a_request())
      read.send()
>     request_file = tmp_path / ActionFile.REQUEST
>     request_file.write_text(json.dumps(a_request().to_sent_json()), encoding="utf-8")
  
      status = main(
          [
              "--project-root",
              str(fork.clone),
              ActionCommand.RUN,
              "--request",
              str(request_file),
          ]
      )
  
      assert status == 0
      assert read.collect() == OpenPullRequestsAnswer.answering(
          request=a_request(), upstream=an_upstream()
      )
  
  
  def test_the_run_deletes_abandoned_requests_after_answering(
      fork: Fork, tmp_path, monkeypatch
  ):
      """
      The run deletes abandoned requests after answering.
      """
      monkeypatch.setattr(
          GitHubRepository,
          "from_environment",
          classmethod(lambda cls, repository: an_upstream()),
      )
      ActionInstallation(branch_or_tag=BRANCH_OR_TAG).install(branch=fork.branch)
      abandoned = sent_long_ago(fork, monkeypatch)
      read = ActionRead(branch=fork.branch, request=a_request())
      read.send()
      request_file = tmp_path / ActionFile.REQUEST
      request_file.write_text(json.dumps(a_request().to_sent_json()), encoding="utf-8")
  
      main(
          [
              "--project-root",
              str(fork.clone),
              ActionCommand.RUN,
              "--request",
              str(request_file),
          ]
      )
  
      assert abandoned.request_branch.name not in fork.branches()
      assert read.request_branch.name in fork.branches()
  
  
  # %% the session's side
  
  
  def test_the_answer_committed_for_the_request_is_collected(fork: Fork):
      """
```

## Place 50

`packages/rules/tests/code_rules/test_command_line.py`

```python
          (LocaleEncodingChecker(), PrintCallChecker()),
      )
      endless = TextFile(path=tmp_path / CodeModificationSnippet.PRINT_CALL.name)
      shutil.copyfile(CodeModificationSnippet.PRINT_CALL, endless.path)
      source = TextFile(path=tmp_path / example.before.name)
      shutil.copyfile(example.before, source.path)
  
      assert fix([endless.path, source.path]) == CodeRulesExitCode.CHANGES_NEEDED
      assert endless.path.as_posix() in capsys.readouterr().err
      assert endless.read() == TextFile(path=CodeModificationSnippet.PRINT_CALL).read()
      assert source.read() == TextFile(path=example.after).read()
  
  
  # %% fixing another project's code
  
  
  @pytest.mark.parametrize(
      "project",
      [
          ProjectToFix.WITHOUT_BASSTLER,
          ProjectToFix.DEVELOPING_WITH_BASSTLER,
          ProjectToFix.REQUIRING_BASSTLER,
      ],
      ids=lambda project: project.name,
  )
> def test_fixing_imports_basstler_only_where_the_project_requires_it(project, tmp_path):
>     """
>     A fix writing one of basstler's own classes is made only in a project that requires
>     basstler; every other fix is made in each.
>     """
>     shutil.copytree(project, tmp_path, dirs_exist_ok=True)
>     source = TextFile(path=tmp_path / RuleFixExampleFile.BEFORE)
> 
>     assert fix([source.path]) == CodeRulesExitCode.CHANGES_NEEDED
>     assert source.read() == TextFile(path=project / RuleFixExampleFile.AFTER).read()
  
  
  def test_fixing_goes_on_where_one_fix_leaves_a_place_for_another(tmp_path):
      """
      Text read without an encoding is first given one and then read as a text file, which
      is one place breaking a rule after each step.
      """
      (example,) = (
          example
          for example in FixExample.all_of(checker=TextFileChecker())
          if example.directory.name == "no-encoding-named"
      )
      shutil.copytree(ProjectToFix.REQUIRING_BASSTLER, tmp_path, dirs_exist_ok=True)
      source = TextFile(path=tmp_path / RuleFixExampleFile.BEFORE)
      shutil.copyfile(example.before, source.path)
  
      assert fix([source.path]) == CodeRulesExitCode.CHANGES_NEEDED
      assert source.read() == TextFile(path=example.after).read()
  
  
  def test_checking_promises_no_fix_that_fixing_leaves(tmp_path, monkeypatch, capsys):
      """
      Once a project without basstler is fixed, what is still reported is not said to be
      fixed by the command.
      """
      shutil.copytree(ProjectToFix.WITHOUT_BASSTLER, tmp_path, dirs_exist_ok=True)
      monkeypatch.chdir(tmp_path)
  
      assert check([tmp_path / RuleFixExampleFile.AFTER], all_lines=True) == (
          CodeRulesExitCode.CHANGES_NEEDED
      )
      reported = capsys.readouterr()
      assert f"`{CodeRulesCommand.FIX.invocation}` leaves it" in (
          reported.out + reported.err
      )
      assert f"`{CodeRulesCommand.FIX.invocation}` fixes it" not in (
          reported.out + reported.err
      )
  
  
  def test_checking_promises_the_fix_that_fixing_makes(tmp_path, monkeypatch, capsys):
      """
      In a project requiring basstler, every place is said to be fixed by the command.
      """
      shutil.copytree(ProjectToFix.REQUIRING_BASSTLER, tmp_path, dirs_exist_ok=True)
      monkeypatch.chdir(tmp_path)
```

## Place 51

`packages/stack/tests/maintenance/test_restack.py`

```python
      fork_checkout.run_git("checkout", "--quiet", UPSTREAM_BASE)
      advanced = fork_checkout.commit(name="another-file", content="upstream moved\n")
      fork_checkout.run_git("push", "--quiet", RemoteName.UPSTREAM, UPSTREAM_BASE)
      fork_checkout.run_git(
          "push", "--quiet", "--force", RemoteName.ORIGIN, f"HEAD~1:{UPSTREAM_BASE}"
      )
      fork_checkout.run_git("fetch", "--quiet", RemoteName.ORIGIN)
  
      report = fast_forward(
          make_configuration(), fork_checkout.git, client_seeing_a_public_upstream()
      )
  
      assert report.outcome == FastForwardOutcome.PUSHED
      assert (
          fork_checkout.published_commit(remote=RemoteName.ORIGIN, branch=UPSTREAM_BASE)
          == advanced
      )
  
  
  def test_the_fork_base_is_fast_forwarded_from_an_upstream_with_no_remote(
      fork_checkout: ForkCheckout,
  ):
      """
      A cloud session may not add the upstream as a remote, so a pass reaches it by URL.
      """
>     fork_checkout.run_git("checkout", "--quiet", UPSTREAM_BASE)
>     advanced = fork_checkout.commit(name="another-file", content="upstream moved\n")
>     fork_checkout.run_git("push", "--quiet", RemoteName.UPSTREAM, UPSTREAM_BASE)
      fork_checkout.run_git(
          "push", "--quiet", "--force", RemoteName.ORIGIN, f"HEAD~1:{UPSTREAM_BASE}"
      )
      fork_checkout.run_git("fetch", "--quiet", RemoteName.ORIGIN)
      fork_checkout.run_git("remote", "remove", RemoteName.UPSTREAM)
      configuration = replace(
          make_configuration(), upstream_location=fork_checkout.upstream_path.as_uri()
      )
  
      report = fast_forward(
          configuration, fork_checkout.git, client_seeing_a_public_upstream()
      )
  
      assert report.outcome == FastForwardOutcome.PUSHED
      assert (
          fork_checkout.published_commit(remote=RemoteName.ORIGIN, branch=UPSTREAM_BASE)
          == advanced
      )
  
  
  def test_a_fork_base_already_level_with_the_upstream_is_left_alone(
      fork_checkout: ForkCheckout,
  ):
      """
      A fork base already level with the upstream is left alone.
      """
      report = fast_forward(
          make_configuration(), fork_checkout.git, client_seeing_a_public_upstream()
      )
  
      assert report.outcome == FastForwardOutcome.ALREADY_CURRENT
  
  
  def test_a_non_fast_forward_is_refused_and_the_fork_base_is_untouched(
      fork_checkout: ForkCheckout,
  ):
      """
      The doctrine says stop rather than force; this makes it unable to force, and the
      assertion is on the destination ref rather than on the command having failed.
      """
      fork_checkout.run_git("checkout", "--quiet", UPSTREAM_BASE)
      fork_checkout.commit(name="a-fork-only-file", content="only on the fork\n")
      fork_checkout.run_git("push", "--quiet", RemoteName.ORIGIN, UPSTREAM_BASE)
      fork_checkout.run_git("checkout", "--quiet", "-B", "a-divergent-line", "HEAD~1")
      fork_checkout.commit(name="an-upstream-only-file", content="only upstream\n")
      fork_checkout.run_git(
          "push", "--quiet", "--force", RemoteName.UPSTREAM, f"HEAD:{UPSTREAM_BASE}"
      )
      fork_checkout.run_git("fetch", "--quiet", RemoteName.ORIGIN)
      fork_checkout.run_git("fetch", "--quiet", RemoteName.UPSTREAM)
      before = fork_checkout.published_commit(
          remote=RemoteName.ORIGIN, branch=UPSTREAM_BASE
      )
```

## Place 52

`packages/notes/src/basstler/setup/inspection.py`

```python
          :return: The finding that its subject was not checked, as the project decided.
          """
          return cls(
              subject=check_name,
              result=CheckResult(
                  status=CheckStatus.INFORMATIONAL,
                  detail=f"{NOT_CHECKED_PREFIX}the project's playbook holds no such check",
              ),
          )
  
      @classmethod
      def from_answer(
          cls,
          *,
          check: SetupCheck,
          answer: Future[CheckResult],
          time_limit_seconds: float,
      ) -> tuple[SetupFinding, ...]:
          """
          :param check: The check that ran.
          :param answer: Its answer, not done where it hung.
          :param time_limit_seconds: How long it was waited for.
          :return: What it found, of the clone and then of other repositories, or why it
              was not checked.
          """
>         if not answer.done():
              late = SummaryRow.from_lateness(
                  summary_label=check.check_name, deadline_seconds=time_limit_seconds
              )
              return (cls.from_unanswered(check=check, row=late),)
          error = answer.exception()
          if error is not None:
              failed = SummaryRow.from_failure(
                  summary_label=check.check_name, error=error
              )
              return (cls.from_unanswered(check=check, row=failed),)
          result = answer.result()
          return (
              cls(subject=check.check_name, result=result),
              *(
                  cls(subject=RepositoryCheck.PLAN_SITE_REPOSITORY, result=other)
                  for other in result.other_repositories
              ),
          )
  
      @property
      def report_row(self) -> str:
          """
          The finding as one row of the report.
          """
          return f"{self.subject}{ReportRowField.SEPARATOR}{self.result.fields}"
  
      @property
      def summary_line(self) -> str:
          """
          The finding as the session start lists it, without the status where that is only
          that something needs setup.
          """
          if self.result.status is CheckStatus.NEEDS_SETUP:
              return f"{self.subject}: {self.result.detail}"
          return f"{self.subject} ({self.result.status}): {self.result.detail}"
  
  
  # %% checking a clone
  
  
  @dataclass(frozen=True, kw_only=True)
  class SetupInspection:
      """
      The checks of a clone's setup.
      """
  
      checks: tuple[SetupCheck, ...]
      """
      Every check the project's playbook holds.
      """
  
      clone: InspectedClone
      """
      The clone they check.
      """
```

## Place 53

`packages/plan/src/basstler/plan/exceptions.py`

```python
  from krrood.patterns.specificity_ranking import SpecificityRule
  
  from basstler.class_property import classproperty
  from basstler.exit_codes import CommandFailure, ManifestToolsExitCode, StackExitCode
  from basstler.github.repository import PullRequestReference, Repository
  from basstler.plan.difficulty import ItemDifficulty
  from basstler.plan.handover_options import PlanHandoverOption
  from basstler.plan.model import DependencyReferenceSyntax, ManifestKey
  
  if TYPE_CHECKING:
      from basstler.plan.merge import PlanPart
  
  # %% a scale with no person to belong to
  
  
  @dataclass
  class ModelScaleLoginUnknownError(CommandFailure, DataclassException, LookupError):
      """
      Raised when a person's own model scale is needed but GitHub does not say who they
      are.
      """
  
      @classproperty
      def exit_code(cls) -> StackExitCode:
          """:return: The status this kind of error ends a command with."""
>         return StackExitCode.CREDENTIAL_UNAVAILABLE
  
      def error_message(self) -> str:
          return "GitHub does not say whose model scale this is"
  
      def suggest_correction(self) -> str:
          return (
              "sign in to GitHub with a credential that can read your account, and retry"
          )
  
  
  # %% the plan changed since it was read
  
  
  @dataclass
  class ConcurrentEditError(CommandFailure, DataclassException, RuntimeError):
      """
      Raised when another writer changed a part of the plan the session also changed,
      since the session read it, to a different value.
      """
  
      @classproperty
      def exit_code(cls) -> ManifestToolsExitCode:
          """:return: The status this kind of error ends a command with."""
          return ManifestToolsExitCode.CHANGED_SINCE_READ
  
      plan_identifier: str
      """
      The plan being saved.
      """
  
      parts: tuple[PlanPart, ...]
      """
      Every part both writers changed, in the order the plan holds them.
      """
  
      def error_message(self) -> str:
          return (
              f"plan {self.plan_identifier!r} changed since it was read, in parts this "
              f"save also changes: {', '.join(part.description for part in self.parts)}"
          )
  
      def suggest_correction(self) -> str:
          return (
              "Read the plan again, apply the edit to what is there now, and save that."
          )
  
  
  @dataclass
  class PlanRemovedSinceReadError(CommandFailure, DataclassException, RuntimeError):
      """
      Raised when the plan the session read is no longer on the notes branch.
      """
  
      @classproperty
      def exit_code(cls) -> ManifestToolsExitCode:
```

## Place 54

`packages/plan/tests/plan/test_check_dependency_readiness.py`

```python
              item("a", ItemStatus.IN_PROGRESS, pull_request_number=1),
              item("b", ItemStatus.NOT_STARTED, depends_on=["a"]),
          ]
      )
      results = DependencyReadiness.from_item(
          plan=plan,
          item_identifier="b",
          live_pull_requests=LivePullRequests(
              pull_requests_by_repository=pull_requests_by_repository
          ),
      )
      assert [readiness.to_json() for readiness in results] == [
          reported(
              identifier="a",
              title="a",
              live_state=LiveState.OPEN_READY,
              is_ready=True,
          )
      ]
  
  
  def test_dependency_on_a_repository_not_read_is_reported_unreadable_and_not_ready():
      """
      Dependency on a repository not read is reported unreadable and not ready.
      """
>     plan = make_plan(
>         [
>             item("a", ItemStatus.IN_PROGRESS, pull_request_number=1),
>             item("b", ItemStatus.NOT_STARTED, depends_on=["a"]),
>         ]
>     )
      repository = Repository.parse(text=plan.default_repository)
      results = DependencyReadiness.from_item(
          plan=plan,
          item_identifier="b",
          live_pull_requests=LivePullRequests(
              read_failures={repository: refusal(repository, HTTPStatus.NOT_FOUND)}
          ),
      )
      assert [readiness.to_json() for readiness in results] == [
          reported(
              identifier="a",
              title="a",
              live_state=LiveState.REPOSITORY_UNREADABLE,
              is_ready=False,
          )
      ]
  
  
  def test_open_draft_dependency_is_not_ready():
      """
      Open draft dependency is not ready.
      """
      pull_requests_by_repository = {
          "owner/repo": {
              "1": PullRequestRecord(state=RestPullRequestState.OPEN, draft=True)
          }
      }
      plan = make_plan(
          [
              item("a", ItemStatus.IN_PROGRESS, pull_request_number=1),
              item("b", ItemStatus.NOT_STARTED, depends_on=["a"]),
          ]
      )
      results = DependencyReadiness.from_item(
          plan=plan,
          item_identifier="b",
          live_pull_requests=LivePullRequests(
              pull_requests_by_repository=pull_requests_by_repository
          ),
      )
      assert [readiness.to_json() for readiness in results] == [
          reported(
              identifier="a",
              title="a",
              live_state=LiveState.OPEN_DRAFT,
              is_ready=False,
          )
      ]
  
  
```

## Place 55

`packages/stack/tests/maintenance/test_branch_owner.py`

```python
      assert fork.comments == []
  
  
  def test_a_branch_whose_conflicts_github_has_not_worked_out_stays_withheld(
      fork_checkout: ForkCheckout,
  ):
      """
      GitHub answers ``unknown`` until it has compared a branch with its moved base, which
      says nothing about whether the owner resolved the conflict.
      """
      a_parent_and_child(fork_checkout)
      fork_checkout.commit_on(
          branch=StackBranch.PARENT,
          name=FixtureFile.CONTESTED,
          content="the parent's version\n",
      )
      fork_checkout.commit_on(
          branch=StackBranch.CHILD,
          name=FixtureFile.CONTESTED,
          content="the child's version\n",
      )
      fork = RecordingPullRequests(
          states={StackPullRequestNumber.CHILD: MergeableState.UNKNOWN}
      )
  
>     outcomes = restack(
>         a_stack(
>             fork_checkout,
>             the_board(labels=[make_configuration().needs_resolution_label]),
>         ),
>         fork_checkout.git,
>         fork,
>     )
> 
>     child = next(outcome for outcome in outcomes if outcome.branch == StackBranch.CHILD)
      assert child.outcome == RestackOutcome.WITHHELD
      assert fork.label_writes == []
      assert fork.comments == []
  
  
  def test_a_branch_that_no_longer_conflicts_has_its_label_cleared_and_is_restacked(
      fork_checkout: ForkCheckout,
  ):
      """
      GitHub reports ``dirty`` only while there are conflicts, so anything else means the
      owner has resolved it and the branch rejoins the pass.
      """
      a_parent_and_child(fork_checkout)
      fork_checkout.commit_on(
          branch=StackBranch.PARENT,
          name=fork_checkout.own_file(branch=StackBranch.PARENT),
          content="the parent moved\n",
      )
      fork = RecordingPullRequests(
          states={StackPullRequestNumber.CHILD: MergeableState.CLEAN}
      )
  
      outcomes = restack(
          a_stack(
              fork_checkout,
              the_board(labels=[make_configuration().needs_resolution_label]),
          ),
          fork_checkout.git,
          fork,
      )
  
      child = next(outcome for outcome in outcomes if outcome.branch == StackBranch.CHILD)
      assert child.outcome == RestackOutcome.PUSHED
      assert fork.label_writes == [
          RecordedLabelWrite(pull_request_number=StackPullRequestNumber.CHILD, labels=())
      ]
  
```

## Place 56

`packages/hub/tests/plan_site/test_plan_page_dependency_chips.py`

```python
      )
      page = renderer.render()
      chip = page.cards_by_identifier["b"].dependency_chips[0]
      assert chip.dependency.is_ready_to_unblock_dependents() is False
  
  
  def test_dependency_chip_is_ready_when_the_dependency_is_done():
      """
      A done dependency is ready.
      """
      renderer = make_renderer(
          [
              item("a", ItemStatus.DONE),
              item("b", ItemStatus.NOT_STARTED, depends_on=["a"]),
          ]
      )
      page = renderer.render()
      chip = page.cards_by_identifier["b"].dependency_chips[0]
      assert chip.dependency.is_ready_to_unblock_dependents() is True
  
  
  def test_dependency_chip_is_not_ready_when_unresolved():
      """
      An unresolved dependency is never ready.
      """
>     renderer = make_renderer([item("a", ItemStatus.NOT_STARTED, depends_on=["ghost"])])
>     page = renderer.render()
>     chip = page.cards_by_identifier["a"].dependency_chips[0]
      assert chip.dependency.is_ready_to_unblock_dependents() is False
  
  
  def test_render_marks_an_unmet_dependency_chip_with_the_chip_unmet_class():
      """
      A chip whose dependency is not ready renders with the unmet class.
      """
      plan = Plan(
          id=PLAN_UNDER_TEST_ID,
          title="Test Plan",
          description="desc",
          default_repository="owner/repo",
          waves=[Wave(id="wave-1", name="Wave One")],
          tracks=[Track(id="track-1", name="Track One", wave="wave-1")],
          items=[
              item("a", ItemStatus.NOT_STARTED),
              item("b", ItemStatus.NOT_STARTED, depends_on=["a"]),
          ],
      )
      renderer = PlanPage(
          stylesheet_url=STYLESHEET_URL,
          plan=plan,
          roadmap_text="",
          live_pull_requests=LivePullRequests(),
      )
      output = renderer.render().html
      assert 'class="chip chip-unmet"' in output
  
  
  def test_render_does_not_mark_a_ready_dependency_chip_as_unmet():
      """
      Render does not mark a ready dependency chip as unmet.
      """
      plan = Plan(
          id=PLAN_UNDER_TEST_ID,
          title="Test Plan",
          description="desc",
          default_repository="owner/repo",
          waves=[Wave(id="wave-1", name="Wave One")],
          tracks=[Track(id="track-1", name="Track One", wave="wave-1")],
          items=[
              item("a", ItemStatus.DONE),
              item("b", ItemStatus.NOT_STARTED, depends_on=["a"]),
          ],
      )
      renderer = PlanPage(
          stylesheet_url=STYLESHEET_URL,
          plan=plan,
          roadmap_text="",
          live_pull_requests=LivePullRequests(),
      )
      output = renderer.render().html
      assert 'class="chip"' in output
```

## Place 57

`packages/stack/tests/maintenance/test_landed_closing.py`

```python
      a_parent_and_child(fork_checkout)
      fork = RecordingPullRequests()
      stack = a_stack(fork_checkout, the_board())
  
      closed = LandedPullRequestClosing(stack=stack, fork=fork).apply()
  
      assert closed == ()
      assert fork.closed == []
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
  
>     closed = LandedPullRequestClosing(stack=stack, fork=fork).apply()
> 
>     assert closed == ()
>     assert fork.closed == []
  
  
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
  
      :param fork_checkout: The scratch fork.
      :return: The same fork.
      """
      a_parent_and_child(fork_checkout)
      land_upstream(fork_checkout, StackBranch.CHILD)
      return fork_checkout
  
  
  def test_a_whole_pass_closes_the_landed_pull_request(
      child_landed: ForkCheckout,
  ):
      """
      A whole pass closes the landed pull request.
      """
      maintenance = AlreadyResolvedPass.over(child_landed, the_board()[1:])
  
      report = RunReportCommand().perform(
          maintenance=maintenance, print_json=True, summaries=PromotionSummaries()
      )
  
      assert report.closed_as_landed == (
```

## Place 58

`packages/basstler/tests/hooks/test_check_setup.py`

```python
          repository.plugin_root / SetupPrerequisiteFile.PLUGIN_MANIFEST,
          repository.plugin_root / SetupPrerequisiteFile.PLAN_SCHEMA,
          repository.plugin_root / PluginLocation.HOOK_REGISTRATIONS,
          repository.project_root / ".gitignore",
          repository.project_root / ProjectLocation.LOCAL_INSTRUCTIONS,
      ):
          path.unlink()
  
  
  @pytest.mark.parametrize("is_set_up", [True, False], ids=["set up", "not set up"])
  def test_the_command_prints_the_script_s_rows(
      check_setup_repository: ScratchRepository, is_set_up: bool
  ):
      """
      Until the script calls the command, a check answered by both says the same in both.
      """
      if not is_set_up:
          break_everything_checked_in_process(check_setup_repository)
      script = check_setup_repository.run_hook_script(
          script_name=SetupPluginLocation.SETUP_CHECK_SCRIPT.name
      )
      script_interpreter = check_setup_repository.configuration_value(
          variable_name=ConfigurationVariable.PYTHON
      )
  
>     command = subprocess.run(
>         [sys.executable, "-m", "basstler", setup_app.name[0], "check"],
>         cwd=check_setup_repository.project_root,
>         env=check_setup_repository.runner_environment(
>             **{BasstlerVariable.PLUGIN_ROOT: str(check_setup_repository.plugin_root)}
>         ),
>         capture_output=True,
>         encoding="utf-8",
      )
  
      # The script names its interpreter as a session calls it and a directory as Git Bash
      # writes it on Windows; the command names both by their native path.
      script_report = script.stdout.replace(
          f"installed for {script_interpreter}",
          f"installed for {Path(sys.executable).as_posix()}",
      )
      for directory in (
          check_setup_repository.plugin_root,
          check_setup_repository.project_root,
      ):
          script_report = script_report.replace(
              BashPath(path=directory).text, directory.as_posix()
          )
      assert command.stdout.splitlines() == script_report.splitlines()
      assert (
          command.returncode
          == script.returncode
          == (
              SetupCheckExitCode.SUCCESS
              if is_set_up
              else SetupCheckExitCode.SETUP_INCOMPLETE
          )
      )
  
```

## Place 59

`test_support/basstler_testing/suite_shard.py`

```python
  from pathlib import Path
  
  import pytest
  import xdist
  
  from basstler_testing.recorded_durations import RecordedDurations
  
  # %% the options choosing a shard
  
  
  class SuiteShardOption(StrEnum):
      """
      The command line options of :class:`SuiteShard`.
      """
  
      INDEX = "--shard-index"
      """
      Which shard this run takes, counting from zero.
      """
  
      COUNT = "--shard-count"
      """
      How many shards the suite is split into.
      """
  
>     DURATIONS = "--shard-durations"
>     """
>     A record of the seconds each test took, which the shards split the suite by so each
>     takes about as long.
>     """
  
>     RECORD_DURATIONS = "--record-test-durations"
>     """
>     A record to add the seconds each test this run ran took to.
>     """
  
  
  # %% the shard
  
  
  @dataclass(frozen=True)
  class SuiteShard:
      """
      One of :attr:`count` shards of the suite; every test falls in exactly one.
      """
  
      index: int
      """
      Which shard this is, counting from zero.
      """
  
      count: int
      """
      How many shards the suite is split into.
      """
  
      def __post_init__(self) -> None:
          if not 0 <= self.index < self.count:
              raise pytest.UsageError(
                  f"{SuiteShardOption.INDEX} {self.index} is not a shard of "
                  f"{SuiteShardOption.COUNT} {self.count}"
              )
  
      @classmethod
      def from_options(cls, config: pytest.Config) -> SuiteShard:
          """
          :param config: The run's configuration.
          :return: The shard its options choose, the whole suite when they choose none.
          """
          return cls(
              index=config.getoption(SuiteShardOption.INDEX),
              count=config.getoption(SuiteShardOption.COUNT),
          )
  
      def holds(self, test_identifier: str) -> bool:
          """
          :param test_identifier: A test's node id.
          :return: Whether the test falls in this shard, the same in every process.
          """
          return zlib.crc32(test_identifier.encode("utf-8")) % self.count == self.index
  
```

## Place 60

`packages/hub/tests/plan_site/test_publication.py`

```python
  
  
  def test_the_read_access_step_warns_that_the_public_site_shows_those_repositories():
      """
      The token lets the build put what it reads from the private repositories on a
      public site, so the step names the site and every repository it would expose.
      """
      site = SiteRepository(repository=Repository(owner="an-owner", name="plans"))
      notes = Repository(owner="an-owner", name="notes")
      access = PrivateRepositoryAccess(
          site=site, private_repositories=(notes, WORK_REPOSITORY)
      )
  
      warning = access.pending.warning
  
      assert all(
          name in warning
          for name in (site.site_url, notes.full_name, WORK_REPOSITORY.full_name)
      )
  
  
  def test_the_site_workflow_passes_the_read_token_to_the_build():
      """
      The site repository's secret reaches the build under the name the build accepts.
      """
>     workflow = SiteWorkflow(
>         branch_or_tag=BRANCH_OR_TAG,
>         registry=Repository(owner="an-owner", name="a-registry"),
>     )
> 
>     job = WorkflowFile.from_yaml(workflow_text=workflow.text).jobs[PlanSiteJob.BUILD]
  
      assert job.secrets == {
          BuildSecret.READ_TOKEN: f"${{{{ secrets.{PlanSiteSecret.READ_TOKEN} }}}}"
      }
  
  
  # %% a fork
  
  
  @pytest.fixture
  def published_fork(publishing: Publishing) -> Publishing:
      """:return: A notes repository that is a fork, published once."""
      publishing.create(repository=publishing.site.repository)
      publishing.publication(runs=publishing.fork_runs()).publish()
      return publishing
  
  
  def test_a_fork_still_gets_the_dispatch_workflow(published_fork):
      """A fork still gets the dispatch workflow."""
      assert published_fork.file(
          repository=published_fork.notes_repository,
          branch=NOTES_BRANCH,
          path=DispatchWorkflow.location.as_posix(),
      ) == (
          DispatchWorkflow(
              notes_repository=published_fork.notes_repository,
              notes_branch=NOTES_BRANCH,
              site=published_fork.site,
          ).text
      )
  
  
  # %% re-running
  
  
  def test_publishing_again_writes_nothing(published):
      """Publishing again writes nothing."""
      report = published.publication(runs=published.runs_none()).publish()
  
      assert report.written == []
  
  
  def test_without_successful_runs_pages_and_the_token_are_left_to_the_user(published):
      """Without successful runs pages and the token are left to the user."""
      report = published.publication(runs=published.runs_none()).publish()
  
      assert [pending.step for pending in report.pending] == [
          UserStep.TURN_ON_PAGES,
          UserStep.CREATE_TOKEN,
          UserStep.STORE_TOKEN,
```

## Place 61

`packages/basstler/tests/hooks/test_check_setup.py`

```python
      command = subprocess.run(
          [sys.executable, "-m", "basstler", setup_app.name[0], "check"],
          cwd=check_setup_repository.project_root,
          env=check_setup_repository.runner_environment(
              **{BasstlerVariable.PLUGIN_ROOT: str(check_setup_repository.plugin_root)}
          ),
          capture_output=True,
          encoding="utf-8",
      )
  
      # The script names its interpreter as a session calls it and a directory as Git Bash
      # writes it on Windows; the command names both by their native path.
      script_report = script.stdout.replace(
          f"installed for {script_interpreter}",
          f"installed for {Path(sys.executable).as_posix()}",
      )
      for directory in (
          check_setup_repository.plugin_root,
          check_setup_repository.project_root,
      ):
          script_report = script_report.replace(
              BashPath(path=directory).text, directory.as_posix()
          )
      assert command.stdout.splitlines() == script_report.splitlines()
      assert (
>         command.returncode
>         == script.returncode
          == (
              SetupCheckExitCode.SUCCESS
              if is_set_up
              else SetupCheckExitCode.SETUP_INCOMPLETE
          )
      )
  
```

## Place 62

`packages/basstler/tests/hooks/test_save_pr_progress.py`

```python
      result = save_progress(
          progress_repository,
          "- Next: a step.\n",
          **{variable: "" for variable in GitHubCredentialVariable},
      )
  
      assert result.returncode == 0, result.stderr
      checkout = progress_repository.clone_notes_branch(
          destination=progress_repository.project_root.parent / "verify"
      )
      assert (checkout / other_notes).exists()
      assert str(NoGitHubCredentialError()) in result.stderr
  
  
  # %% the project's commit hooks
  
  
  def test_the_projects_commit_hooks_do_not_stop_the_save(
      progress_repository: ScratchRepository,
  ):
      """
      The project's pre-commit checks do not run on the notes branch, which carries none of
      the files they check.
      """
      progress_repository.reject_every_commit()
>     progress = "- Next: write the tests.\n"
> 
>     result = save_progress(progress_repository, progress)
> 
>     assert result.returncode == 0, result.stderr
>     assert saved_progress(progress_repository) == progress
  
  
  # %% two sessions of one clone
  
  
  def test_progress_is_saved_while_another_save_is_pushing(
      progress_repository: ScratchRepository,
  ):
      """
      A save that has not finished, or was cut off before it could clean up, does not stop
      the next one.
      """
      progress = "- Next: write the tests.\n"
      progress_repository.write(
          relative_path=PersonalNotesPath.LOCAL_INSTRUCTIONS,
          content=ClaudeLocalSection.PULL_REQUEST_PROGRESS.around(content=progress),
      )
  
      progress_repository.run_save_twice_at_once(
          script_name=HookFile.SAVE_PULL_REQUEST_PROGRESS
      )
  
      assert saved_progress(progress_repository) == progress
  
```

## Place 63

`packages/recommender/src/basstler/recommender/work_task.py`

```python
      @classproperty
      def starts_new_work(cls) -> bool:
          return True
  
      @property
      def actionable_because(self) -> str:
          return "not started, and everything it depends on is ready to build on"
  
  
  @dataclass(frozen=True, kw_only=True)
  class PullRequestStageTask(PlanItemTask):
      """
      Moving a plan item's open pull request past the stage it needs its owner at.
      """
  
      stage: type[PullRequestStage]
      """
      What the pull request needs from its owner.
      """
  
      @classproperty
      def starts_new_work(cls) -> bool:
          return False
  
      @property
>     def takes_no_effort(self) -> bool:
>         """
>         :meth:`WorkTask.takes_no_effort`, which the stage decides.
>         """
>         return self.stage.takes_no_effort
  
      @property
      def was_reviewed(self) -> bool:
          """
          :meth:`WorkTask.was_reviewed`, read from the pull request; reviews that were not
          read count as none.
          """
          return bool(self.item.pull_request_record.review_count)
  
      @property
      def pull_request_url(self) -> str | None:
          """
          :attr:`WorkTask.pull_request_url`: the item's pull request.
          """
          return self.item.pull_request_reference.url
  
      @property
      def actionable_because(self) -> str:
          return (
              f"pull request #{self.item.pull_request_number} needs you to "
              f"{self.stage.owner_action}"
          )
  
  
  @dataclass(frozen=True, kw_only=True)
  class IssueTask(WorkTask):
      """
      Taking an open issue that nobody else is assigned to, ranked as a bug.
      """
  
      issue: AuthoredIssue
      """
      The issue to take.
      """
  
      @classproperty
      def starts_new_work(cls) -> bool:
          return True
  
      @property
      def title(self) -> str:
          return self.issue.title
  
      @property
      def kind(self) -> WorkKind | None:
          return WorkKind.BUG
  
      @property
      def actionable_because(self) -> str:
          assigned = "assigned to you" if self.issue.assignees else "assigned to nobody"
          return (
```

## Place 64

`packages/stack/tests/maintenance/test_superseded_merges.py`

```python
      A merge of a branch the parent does not hold is kept.
      """
      a_parent_and_child(fork_checkout)
      sibling_s = fork_checkout.branch_from(name="a-sibling", start_point=UPSTREAM_BASE)
      fork_checkout.run_git("checkout", "--quiet", "a-child")
      fork_checkout.run_git("merge", "--quiet", "--no-edit", "a-sibling")
      fork_checkout.run_git("push", "--quiet", "origin", "a-child:a-child")
      fork_checkout.run_git("fetch", "--quiet", "origin")
      fork_checkout.commit_on(
          branch="a-parent", name="a-parent-file", content="the parent moved\n"
      )
  
      child = restack_once(fork_checkout)["a-child"]
  
      assert child.outcome == RestackOutcome.PUSHED
      assert fork_checkout.git.contains(candidate=sibling_s, descendant="origin/a-child")
  
  
  def test_a_merge_with_work_committed_on_top_of_it_is_kept(
      fork_checkout: ForkCheckout,
  ):
      """
      A merge with work committed on top of it is kept.
      """
      a_parent_and_child(fork_checkout)
>     fork_checkout.commit_on(
>         branch="a-parent", name="a-parent-file", content="the parent moved\n"
>     )
>     restack_once(fork_checkout)
>     first_merge = fork_checkout.published_commit(remote="origin", branch="a-child")
      fork_checkout.commit_on(
          branch="a-child", name="a-later-file", content="work after the merge\n"
      )
      fork_checkout.commit_on(
          branch="a-parent", name="a-parent-file", content="moved again\n"
      )
  
      child = restack_once(fork_checkout)["a-child"]
  
      assert child.outcome == RestackOutcome.PUSHED
      assert fork_checkout.git.contains(
          candidate=first_merge, descendant="origin/a-child"
      )
  
  
  def test_a_replacement_that_conflicts_falls_back_to_merging_onto_the_tip(
      fork_checkout: ForkCheckout,
  ):
      """
      Replacing an earlier merge falls back to merging onto the tip when merging onto the
      branch's own commit would conflict where the restack did not.
      """
      a_parent_and_child(fork_checkout)
      fork_checkout.commit_on(
          branch="a-parent", name="a-shared-file", content="the same change\n"
      )
      fork_checkout.commit_on(
          branch="a-child", name="a-shared-file", content="the same change\n"
      )
      restack_once(fork_checkout)
      first_merge = fork_checkout.published_commit(remote="origin", branch="a-child")
      fork_checkout.commit_on(
          branch="a-parent", name="a-shared-file", content="the parent changed it\n"
      )
      fork = RecordingPullRequests()
  
      outcomes = restack(a_stack(fork_checkout, the_board()), fork_checkout.git, fork)
  
      child = next(outcome for outcome in outcomes if outcome.branch == "a-child")
      assert child.outcome == RestackOutcome.PUSHED
      assert fork_checkout.git.contains(
          candidate=first_merge, descendant="origin/a-child"
      )
      assert fork.label_writes == []
      assert fork.comments == []
  
  
  @NEEDS_SCRIPT_AS_EXECUTABLE
  @pytest.mark.usefixtures("old_git")
  def test_a_git_that_cannot_try_a_merge_keeps_it_and_restacks_onto_the_tip(
      fork_checkout: ForkCheckout,
```

## Place 65

`packages/basstler/tests/plan/item_bootstrap/test_command_line.py`

```python
      )
  
      assert result.returncode == 0, result.stderr
      assert (
          published_items(bootstrap_repository)[EXISTING_ITEM][ManifestKey.KIND.key]
          == WorkKind.MAINTENANCE
      )
  
  
  def test_the_record_subcommand_writes_the_sources_a_file_lists(
      bootstrap_repository: ScratchRepository,
  ):
      """
      The record subcommand writes the sources a file lists.
      """
      sources = bootstrap_repository.write(
          relative_path="sources.yaml",
          content=yaml.safe_dump([ITEM_SOURCE.manifest_entry]),
      )
  
      result = run_bootstrap(
          bootstrap_repository,
          *record_arguments(PLAN_IDENTIFIER, "--sources", str(sources)),
      )
  
>     assert result.returncode == PlanItemBootstrapExitCode.SUCCESS, result.stderr
>     item = PlanItem(content=published_items(bootstrap_repository)[EXISTING_ITEM])
      assert item.sources == [ITEM_SOURCE]
  
  
  def test_the_record_subcommand_refuses_a_kind_that_is_no_member(
      bootstrap_repository: ScratchRepository,
  ):
      """
      The record subcommand refuses a kind that is no member.
      """
      result = run_bootstrap(
          bootstrap_repository, *record_arguments(PLAN_IDENTIFIER, "--kind", "cleanup")
      )
  
      assert result.returncode == PlanItemBootstrapExitCode.USAGE
  
  
  def test_the_record_subcommand_refuses_a_model_that_is_no_alias(
      bootstrap_repository: ScratchRepository,
  ):
      """
      The record subcommand refuses a model that is no alias.
      """
      result = run_bootstrap(
          bootstrap_repository,
          *record_arguments(PLAN_IDENTIFIER, "--recommended-model", "claude-opus-5"),
      )
  
      assert result.returncode == PlanItemBootstrapExitCode.USAGE
  
  
  def test_the_command_line_names_the_status_it_failed_with(
      bootstrap_repository: ScratchRepository,
  ):
      """
      The command line names the status it failed with.
      """
      result = run_bootstrap(bootstrap_repository, *record_arguments(plan="no-such-plan"))
  
      assert result.returncode == PlanItemBootstrapExitCode.UNKNOWN_PLAN
      assert PlanItemBootstrapExitCode.UNKNOWN_PLAN.name_for_a_caller in result.stderr
  
  
  def test_the_command_line_prints_why_the_plan_save_refused(
      bootstrap_repository: ScratchRepository,
  ):
      """
      The command line prints why the plan save refused.
      """
      entry = an_entry_over_the_length_limit()
  
      result = run_bootstrap(
          bootstrap_repository,
          *record_arguments(PLAN_IDENTIFIER, "--roadmap-entry", entry),
      )
```

## Place 66

`packages/rules/src/basstler/code_rules/pattern_building.py`

```python
      """
  
      SPLIT = "split"
      """
      Splits a text at every match of a pattern.
      """
  
      ESCAPE = "escape"
      """
      Writes a text as the pattern matching only itself.
      """
  
  
  # %% the checker
  
  
  class PatternTextCall(CodePattern):
      """
      A call of a :class:`PatternFunction`, whichever way the file imports :mod:`re`.
  
          >>> PatternTextCall.sources_in(source="import re; re.compile(text); pattern.match(text)")
          ['re.compile(text)']
      """
  
      @classproperty
>     def matcher(cls) -> matchers.Call:
>         return matchers.Call(
>             func=matchers.OneOf(
>                 *(
>                     ReferenceTo(qualified_name=f"{re.__name__}.{function}").matcher
>                     for function in PatternFunction
>                 )
>             )
>         )
  
  
  @dataclass(frozen=True, kw_only=True)
  class HandWrittenPatternChecker(SyntaxTreeChecker):
      """
      Reports every call of a :class:`PatternFunction` outside :attr:`exempt_modules`.
      """
  
      exempt_modules: tuple[ShippedPath, ...] = (ShippedPath.REGULAR_EXPRESSION_MODULE,)
      """
      The module building every pattern.
      """
  
      def is_exempt(self, *, path: Path) -> bool:
          """
          :param path: A file.
          :return: Whether it is one of :attr:`exempt_modules` in the ``basstler``
              package, whichever distribution of it is installed here.
          """
          return any(
              path.resolve()
              .as_posix()
              .endswith(f"/{PackageLocation.DIRECTORY.name}/{module.as_posix()}")
              for module in self.exempt_modules
          )
  
      @override
      def violations_of_module(
          self, *, path: Path, module: PositionedModule
      ) -> Iterator[CodeRuleViolation]:
          if self.is_exempt(path=path):
              return
          for occurrence in PatternTextCall.found_in(module=module):
              yield CodeRuleViolation(
                  path=path,
                  first_line=occurrence.location.start.line,
                  last_line=occurrence.location.end.line,
                  description="a pattern written as regular expression text; build it from "
                  "named parts with basstler.regular_expression",
              )
  
```

## Place 67

`packages/hub/src/basstler/plan_site/site_read.py`

```python
  
      def describe(self) -> str:
          return (
              f"This session's proxy answers that it is not attached. "
              f"{self.access.remedy(in_cloud_session=True)}"
          )
  
  
  @dataclass(frozen=True, kw_only=True)
  class CredentialAccessFix(SiteReadFix):
      """
      GitHub itself refused this session's credential.
      """
  
      access: SiteAccess
      """
      How the session gets access to the site repository, and what it runs then.
      """
  
      in_cloud_session: bool
      """
      Whether this runs in a Claude Code cloud session, which gets access by attaching the
      repository rather than by logging gh in.
      """
  
>     def describe(self) -> str:
>         return (
>             f"GitHub refuses this session's credential, as it does for a private "
>             f"repository its account cannot read, an organization that requires SSO, "
>             f"or a repository the Claude GitHub App is not installed on. "
>             f"{self.access.remedy(in_cloud_session=self.in_cloud_session)}"
>         )
  
  
  @dataclass(frozen=True, kw_only=True)
  class GitHubOutageFix(SiteReadFix):
      """
      GitHub did not answer, or answered with a server error: it clears without any change
      to the session's access.
      """
  
      waits: tuple[timedelta, ...]
      """
      The wait before each time the read was asked again, first first.
      """
  
      retry_command: str
      """
      The command to run once GitHub or the network recovers.
      """
  
      def describe(self) -> str:
          waited = sum(self.waits, timedelta()).total_seconds()
          return (
              f"GitHub did not answer, or answered with a server error. Attempts made: "
              f"{len(self.waits) + 1}, with {waited:g} seconds of waiting between them. "
              f"{GitHubAddress.STATUS} shows whether GitHub has an incident; if it has "
              f"none, this session's network may be failing. Run {self.retry_command} "
              f"once it recovers."
          )
  
  
  @dataclass(frozen=True, kw_only=True)
  class RefusalCorrectionFix(SiteReadFix):
      """
      GitHub's refusal says how to fix it: the credential is rejected, or the repository
      moved.
      """
  
      refusal: GitHubRequestFailed
      """
      The refusal, whose own correction is the fix.
      """
  
      retry_command: str
      """
      The command to run once the refusal is fixed.
      """
  
      def describe(self) -> str:
          return f"{self.refusal.suggest_correction()} Then run {self.retry_command}."
```

## Place 68

`packages/basstler/tests/hooks/test_basstler_entry_point.py`

```python
          basstler.playbook.session_start.__name__.removeprefix("basstler."),
      )
  
      (check,) = (
          PlaybookFile(project_root=entry_point_repository.project_root).read().components
      )
      assert result.stdout.splitlines() == [
          SummaryRow(summary_label=check.summary_label, line=str(total_limit)).rendered
      ]
  
  
  # %% an install that is not finished
  
  
  def test_an_install_that_never_finished_is_completed_before_the_module_runs(
      entry_point_repository: ScratchRepository,
      stub_bin: ExecutableStubDirectory,
      tmp_path: Path,
  ):
      """
      The session start died holding the lock, mid-install: the lock is taken over and the
      install run again.
      """
      installed_source_file(entry_point_repository).unlink()
      hold_install_lock(entry_point_repository, a_process_that_has_exited())
>     call_log = tmp_path / "uv-calls"
> 
>     result = run_entry_point(
>         entry_point_repository,
>         MODULE_WITH_HELP,
>         "--help",
>         **{
>             SearchPathVariable.EXECUTABLE_SEARCH_PATH: uv_stub_path(stub_bin, tmp_path),
>             StubVariable.UV_CALL_LOG: str(call_log),
>         },
>     )
  
      assert result.returncode == 0, result.stderr
      assert len(call_log.read_text(encoding="utf-8").splitlines()) == 1
      assert not install_lock(entry_point_repository).exists()
  
  
  def test_an_install_still_running_is_waited_for_rather_than_repeated(
      entry_point_repository: ScratchRepository,
      stub_bin: ExecutableStubDirectory,
      tmp_path: Path,
  ):
      """
      An install another live process holds the lock for is waited for, not run twice.
      """
      source_file = installed_source_file(entry_point_repository)
      source = source_file.read_text(encoding="utf-8")
      source_file.unlink()
      lock = install_lock(entry_point_repository)
      running_install = subprocess.Popen(
          Bash.locate(environment=os.environ).command(
              "-c",
              'printf "%s\n" "$$"; sleep 5; printf "%s" "$1" > "$2"; rm -rf "$3"',
              "running-install",
              source,
              str(source_file),
              str(lock),
          ),
          stdout=subprocess.PIPE,
          encoding="utf-8",
      )
      assert running_install.stdout is not None
      hold_install_lock(entry_point_repository, int(running_install.stdout.readline()))
      call_log = tmp_path / "uv-calls"
  
      result = run_entry_point(
          entry_point_repository,
          MODULE_WITH_HELP,
          "--help",
          **{
              SearchPathVariable.EXECUTABLE_SEARCH_PATH: uv_stub_path(stub_bin, tmp_path),
              StubVariable.UV_CALL_LOG: str(call_log),
          },
      )
      running_install.wait()
  
```

## Place 69

`packages/stack/src/basstler/stack/model.py`

```python
              visit(branch)
          return ordered
  
      def branches_stacked_on(self, *, branch_name: str) -> list[StackBranch]:
          """Every not-yet-merged branch whose parent chain reaches *branch_name*.
  
          A branch is stacked on another when its pull request's base is that branch,
          directly or through the branches between them - the same parent relation
          :meth:`restack_plan` works from. A merged branch is left out along with everything
          only it carries, since its commits are already in the upstream base.
  
          :param branch_name: The branch whose subtree is wanted; it is never in the result.
          :return: The branches stacked on it, parent before child.
          """
          stacked: set[str] = set()
          found = []
          for branch in self.maintained_branches():
              if branch.status == BranchStatus.MERGED:
                  continue
              if branch.parent != branch_name and branch.parent not in stacked:
                  continue
              stacked.add(branch.name)
              found.append(branch)
          return found
  
>     def scoped_to(self, *, branch_name: str | None) -> Stack:
>         """
>         The part of this stack one branch belongs to.
> 
>         :param branch_name: The branch to scope to, or ``None`` for the whole stack.
>         :return: A stack of the branch, the branches it is stacked on and the branches
>             stacked on it; empty when no pull request names the branch or anything
>             stacked on it.
>         :raises BaseBranchScopeError: When *branch_name* is the upstream base.
>         """
>         if branch_name is None:
>             return self
>         if branch_name == self.configuration.upstream_base:
>             raise BaseBranchScopeError(upstream_base=branch_name)
>         by_name = {branch.name: branch for branch in self.branches}
>         kept = {
>             branch.name for branch in self.branches_stacked_on(branch_name=branch_name)
>         }
>         beneath = by_name.get(branch_name)
>         while beneath is not None and beneath.name not in kept:
>             kept.add(beneath.name)
>             beneath = by_name.get(beneath.parent)
>         return replace(
>             self, branches=[branch for branch in self.branches if branch.name in kept]
>         )
  
      def parent_landed(self, *, branch: StackBranch) -> bool:
          """
          Whether a branch's parent has merged into its base, so it can promote, judged by git
          ancestry for a parent no open fork pull request describes.
  
          :param branch: The branch to check.
          :return: Whether the branch's parent has landed.
          """
          effective_parent = self.effective_parent(branch=branch)
          if effective_parent.situation is not ParentSituation.TRACKED:
              return effective_parent.situation is ParentSituation.LANDED
          parent = next(
              (
                  candidate
                  for candidate in self.branches
                  if candidate.name == branch.parent
              ),
              None,
          )
          if parent is None:
              return True
          return parent.status is BranchStatus.MERGED
  
      def integration_parent(self, *, branch: StackBranch) -> str:
          """
          :param branch: A branch of the stack.
          :return: What it is brought up to date with: its parent, or the branch that now
              carries the parent's commits - the upstream base once the parent landed.
          """
          return self.effective_parent(branch=branch).branch
```

## Place 70

`packages/basstler/tests/hooks/test_session_start.py`

```python
      search_path = {
          SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of(
              search_path=path_without_a_supported_interpreter(tmp_path)
          )
      }
  
      result = publish_and_run(
          session_start_repository,
          environment={
              **search_path,
              StubVariable.PIP_CALL_LOG: str(install_log),
              StubVariable.PIP_INSTALLED_UV: str(
                  ExecutableStubDirectory.stub_for(executable_name=PackageManager.UV)
              ),
              StubVariable.UV_CALL_LOG: str(environment_log),
              StubVariable.UV_PYTHON: sys.executable,
          },
      )
  
      assert result.returncode == 0, result.stderr
      assert TextFile(path=install_log).read().splitlines() == [
          "install --target "
          f"{session_start_repository.configuration_value(variable_name=ConfigurationVariable.UV_DIRECTORY)} "
          f"{PackageManager.UV}"
      ]
>     assert TextFile(path=environment_log).read().splitlines() == [
>         environment_call(session_start_repository),
>         uv_installer_call(session_start_repository, **search_path),
>     ]
  
  
  def test_reuses_the_uv_it_installed_before(
      session_start_repository: ScratchRepository,
      stub_bin: ExecutableStubDirectory,
      tmp_path: Path,
  ):
      """
      The ``uv`` a session start installed is used again rather than installed again.
      """
      without_an_environment(session_start_repository)
      stub_bin.install(executable_name=PackageManager.PIP)
      installed_uv = (
          installed_uv_directory(session_start_repository) / "bin" / PackageManager.UV
      )
      installed_uv.parent.mkdir(parents=True)
      shutil.copy(
          ExecutableStubDirectory.stub_for(executable_name=PackageManager.UV),
          installed_uv,
      )
      installed_uv.chmod(FileMode.EXECUTABLE)
      pip_log = tmp_path / "pip-calls"
      uv_log = tmp_path / "uv-calls"
      search_path = {
          SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of(
              search_path=path_without_a_supported_interpreter(tmp_path)
          )
      }
  
      result = publish_and_run(
          session_start_repository,
          environment={
              **search_path,
              StubVariable.PIP_CALL_LOG: str(pip_log),
              StubVariable.UV_CALL_LOG: str(uv_log),
              StubVariable.UV_PYTHON: sys.executable,
          },
      )
  
      assert result.returncode == 0, result.stderr
      assert summary_value(result.stdout, SummaryLine.DEPENDENCIES) == summary_message(
          SummaryMessage.DEPENDENCIES_ENVIRONMENT_CREATED,
          environment_directory(session_start_repository),
          package_source(session_start_repository),
      )
      assert TextFile(path=uv_log).read().splitlines() == [
          environment_call(session_start_repository),
          uv_installer_call(session_start_repository, **search_path),
      ]
      assert not pip_log.exists()
  
  
```

## Place 71

`packages/basstler/tests/hooks/test_basstler_entry_point.py`

```python
      tmp_path: Path,
  ):
      """
      An install another live process holds the lock for is waited for, not run twice.
      """
      source_file = installed_source_file(entry_point_repository)
      source = source_file.read_text(encoding="utf-8")
      source_file.unlink()
      lock = install_lock(entry_point_repository)
      running_install = subprocess.Popen(
          Bash.locate(environment=os.environ).command(
              "-c",
              'printf "%s\n" "$$"; sleep 5; printf "%s" "$1" > "$2"; rm -rf "$3"',
              "running-install",
              source,
              str(source_file),
              str(lock),
          ),
          stdout=subprocess.PIPE,
          encoding="utf-8",
      )
      assert running_install.stdout is not None
      hold_install_lock(entry_point_repository, int(running_install.stdout.readline()))
      call_log = tmp_path / "uv-calls"
  
>     result = run_entry_point(
>         entry_point_repository,
>         MODULE_WITH_HELP,
>         "--help",
>         **{
>             SearchPathVariable.EXECUTABLE_SEARCH_PATH: uv_stub_path(stub_bin, tmp_path),
>             StubVariable.UV_CALL_LOG: str(call_log),
>         },
>     )
      running_install.wait()
  
      assert result.returncode == 0, result.stderr
      assert not call_log.exists()
  
  
  # %% a clone whose declarations changed since the install
  
  
  @dataclass(frozen=True, kw_only=True)
  class PulledClone:
      """
      A clone the plugin runs from, installed and then pulled to a commit that declares an
      entry point more.
      """
  
      repository: ScratchRepository
      """
      The scratch repository whose plugin runs from the clone.
      """
  
      installed_entry_points: Path
      """
      The entry points the environment has installed, which the ``uv`` stub brings up to
      date.
      """
  
      call_log: Path
      """
      The file the ``uv`` stub logs its invocations to.
      """
  
      executable_search_path: str
      """
      A ``PATH`` finding the ``uv`` stub.
      """
  
      @property
      def environment(self) -> dict[str, str]:
          """
          The variables that make the ``uv`` stub install what the pull registers.
          """
          return {
              PythonVariable.IMPORT_PATH: str(self.installed_entry_points.parent.parent),
              SearchPathVariable.EXECUTABLE_SEARCH_PATH: self.executable_search_path,
              StubVariable.UV_CALL_LOG: str(self.call_log),
              StubVariable.UV_WATCHED_FILE: str(
```

## Place 72

`packages/basstler/tests/hooks/test_session_start.py`

```python
          )
          == Path(common_directory) / RepositoryStateLocation.NOTES_REPOSITORY_RECORD
      )
  
  
  def test_a_configured_notes_remote_wins_over_origin_s_pointer(
      pointing_origin: ScratchRepository,
  ):
      """
      A clone that names its notes remote never reads the pointer, so the pointer naming
      an empty repository changes nothing.
      """
      point_origin_at(
          pointing_origin,
          str(initialize_bare_repository(pointing_origin.project_root.parent / "empty")),
      )
      pointing_origin.resolve_notes_remote_to()
  
      result = run_session_start(pointing_origin)
  
      assert result.returncode == 0, result.stderr
      assert loaded_notes(pointing_origin) == POINTED_NOTES
      assert f"  {SummaryLine.NOTES_REPOSITORY}:" not in result.stdout
  
  
> def test_a_pointer_naming_origin_itself_is_refused(
>     pointing_origin: ScratchRepository,
> ):
>     """
>     A pointer naming origin itself is a cycle: refused, reported, and the notes stay on
>     origin.
>     """
>     assert pointing_origin.work_remote_path is not None
>     point_origin_at(pointing_origin, str(pointing_origin.work_remote_path))
> 
>     result = run_session_start(pointing_origin)
> 
>     assert result.returncode == 0, result.stderr
>     assert summary_value(
>         result.stdout, SummaryLine.NOTES_REPOSITORY
>     ) == summary_message(
>         SummaryMessage.NOTES_REPOSITORY_POINTER_NAMES_ORIGIN,
>         str(pointing_origin.work_remote_path),
>     )
>     assert (
>         pointing_origin.configuration_value(
>             variable_name=ConfigurationVariable.NOTES_REMOTE
>         )
>         == PersonalNotesSetting.REMOTE.default
>     )
  
  
  def test_a_pointer_naming_no_repository_is_reported(
      pointing_origin: ScratchRepository,
  ):
      """
      An empty pointer is refused and reported, and the notes stay on origin.
      """
      pointing_origin.publish_origin_notes_branch(
          files={ProjectLocation.NOTES_REPOSITORY_POINTER: ""}
      )
  
      result = run_session_start(pointing_origin)
  
      assert result.returncode == 0, result.stderr
      assert summary_value(
          result.stdout, SummaryLine.NOTES_REPOSITORY
      ) == summary_message(
          SummaryMessage.NOTES_REPOSITORY_POINTER_UNREADABLE,
          ProjectLocation.NOTES_REPOSITORY_POINTER,
      )
      assert (
          pointing_origin.configuration_value(
              variable_name=ConfigurationVariable.NOTES_REMOTE
          )
          == PersonalNotesSetting.REMOTE.default
      )
  
  
  def test_a_pointer_back_to_origin_from_the_notes_repository_is_never_followed(
      pointing_origin: ScratchRepository,
```

## Place 73

`packages/git/src/basstler/git/remote_traffic.py`

```python
      The end of the pipe git writes to.
      """
  
      @classmethod
      @contextmanager
      def watched(cls) -> Iterator[Self]:
          read_descriptor, write_descriptor = os.pipe()
          # A program git runs may close what it inherits and reuse the number for a file
          # of its own, which git would then write to: scripts reuse only low numbers.
          inherited = fcntl.fcntl(write_descriptor, fcntl.F_DUPFD_CLOEXEC, 100)
          os.close(write_descriptor)
          with open(inherited, "wb", buffering=0):
              traffic = cls(write_descriptor=inherited)
              threading.Thread(
                  target=traffic.read_all,
                  kwargs={"read_descriptor": read_descriptor},
                  daemon=True,
              ).start()
              yield traffic
  
      @property
      def destination(self) -> str:
          return f"/dev/fd/{self.write_descriptor}"
  
      @property
>     def inherited_descriptors(self) -> tuple[int, ...]:
>         """
>         :attr:`RemoteTraffic.inherited_descriptors`: the end git writes to.
>         """
>         return (self.write_descriptor,)
  
      def read_all(self, *, read_descriptor: int) -> None:
          """
          Read what git notes until no process can write any more, then close the pipe.
  
          :param read_descriptor: The end of the pipe to read from.
          """
          while os.read(read_descriptor, 1024 * 1024):
              self.last_seen = time.monotonic()
          os.close(read_descriptor)
  
  
  # %% noted in a file
  
  
  @dataclass(kw_only=True)
  class FiledRemoteTraffic(RemoteTraffic):
      """
      Traffic git notes in a file, for Windows, where a command cannot inherit a pipe by
      its number.
  
      A process that ends before its command leaves the file behind, which a later command
      removes.
      """
  
      trace: Path
      """
      The file, emptied each time it is looked at.
      """
  
      @classmethod
      @contextmanager
      def watched(cls) -> Iterator[Self]:
          cls.remove_abandoned(age=timedelta(days=1))
          with tempfile.TemporaryDirectory(
              prefix=RemoteTrafficDirectory.PREFIX,
              ignore_cleanup_errors=True,
          ) as directory:
              trace = Path(directory) / RemoteTrafficFile.TRACE
              trace.touch()
              yield cls(trace=trace)
  
      @staticmethod
      def remove_abandoned(*, age: timedelta) -> None:
          """
          Remove the files of commands whose watching process ended before them, but for
          those Windows refuses to remove because a command still has them open.
  
          :param age: How long ago a file was made at the least.
          """
          oldest_kept = time.time() - age.total_seconds()
```

## Place 74

`packages/basstler/tests/setup/test_personal_notes.py`

```python
          "-c",
          str(setup.plugin_root.path_of(location=SetupPluginLocation.SETUP_CHECK_SCRIPT)),
      ]
  
  
  def test_points_the_notes_remote_at_the_one_it_was_given(
      setup_repository: ScratchRepository,
  ):
      """
      Points the notes remote at the one it was given.
      """
      setup_for(setup_repository, *identity_arguments(SCRATCH_IDENTITY)).run()
  
      configured = setup_repository.run_git(
          "config", "--get", PersonalNotesSetting.REMOTE.git_config_key
      )
      assert configured.stdout.strip() == str(setup_repository.notes_remote_path)
  
  
  def test_leaves_a_new_notes_file_empty_without_starter_notes(
      setup_repository: ScratchRepository, tmp_path: Path
  ):
      """
      Leaves a new notes file empty without starter notes.
      """
>     setup_for(setup_repository, *identity_arguments(SCRATCH_IDENTITY)).run()
> 
>     checkout = setup_repository.clone_notes_branch(destination=tmp_path / "notes")
      assert (checkout / ProjectLocation.PERSONAL_NOTES_DOCUMENT).read_text(
          encoding="utf-8"
      ) == ""
  
  
  def test_seeds_a_new_notes_file_from_the_starter_notes_when_asked(
      setup_repository: ScratchRepository, tmp_path: Path
  ):
      """
      Seeds a new notes file from the starter notes when asked.
      """
      setup_for(
          setup_repository,
          *identity_arguments(SCRATCH_IDENTITY),
          SetupOption.STARTER_NOTES,
      ).run()
  
      checkout = setup_repository.clone_notes_branch(destination=tmp_path / "notes")
      assert (checkout / ProjectLocation.PERSONAL_NOTES_DOCUMENT).read_text(
          encoding="utf-8"
      ) == PluginRoot(directory=RepositoryLocation.PLUGIN.value).path_of(
          location=SetupPluginSkillLocation.STARTER_NOTES
      ).read_text(encoding="utf-8")
  
  
  def test_never_seeds_over_notes_that_already_exist(
      setup_repository: ScratchRepository, tmp_path: Path
  ):
      """
      Never seeds over notes that already exist.
      """
      setup_repository.publish_notes_branch(
          files={ProjectLocation.PERSONAL_NOTES_DOCUMENT: "my own notes\n"}
      )
  
      setup_for(
          setup_repository,
          *identity_arguments(SCRATCH_IDENTITY),
          SetupOption.STARTER_NOTES,
      ).run()
  
      checkout = setup_repository.clone_notes_branch(destination=tmp_path / "notes")
      assert (checkout / ProjectLocation.PERSONAL_NOTES_DOCUMENT).read_text(
          encoding="utf-8"
      ) == "my own notes\n"
  
  
  def test_a_second_run_changes_nothing(setup_repository: ScratchRepository):
      """
      A second run changes nothing.
      """
      arguments = (*identity_arguments(SCRATCH_IDENTITY), SetupOption.STARTER_NOTES)
      setup_for(setup_repository, *arguments).run()
```

## Place 75

`packages/plan/tests/plan/test_size_limits.py`

```python
      landed_identifiers = sorted(plan.manifest.landed_identifiers)
      dependent_directory = tmp_path / "dependent-plan"
      plan_depending_on(
          dependent_directory,
          [
              *(
                  reference_to(plan.manifest, identifier)
                  for identifier in landed_identifiers
              ),
              reference_to(plan.manifest, open_item.identifier),
          ],
      )
      PlanFiles(
          manifest=DatasetLocation.PLAN_WITH_LANDED_ITEMS,
          roadmap=DatasetLocation.ROADMAP_OF_STANDING_RULES,
      ).stage(destination=destination)
      assert dependencies_saved_in(dependent_directory) == [
          reference_to(plan.manifest, open_item.identifier)
      ]
  
  
  def test_staging_a_finished_plan_drops_every_dependency_on_it(tmp_path):
      """
      Staging a finished plan drops every dependency on it.
      """
>     plan = PlanManifest.from_file(path=DatasetLocation.PLAN_ALL_LANDED)
>     destination = PlanFiles(
>         manifest=tmp_path / plan.identifier / PlanDocument.MANIFEST,
>         roadmap=tmp_path / plan.identifier / PlanDocument.ROADMAP,
>     )
      dependent_directory = tmp_path / "dependent-plan"
      plan_depending_on(
          dependent_directory,
          [reference_to(plan, item.identifier) for item in plan.items],
      )
      PlanFiles(
          manifest=DatasetLocation.PLAN_ALL_LANDED,
          roadmap=DatasetLocation.ROADMAP_OF_STANDING_RULES,
      ).stage(destination=destination)
      assert dependencies_saved_in(dependent_directory) == []
  
  
  def test_staging_a_finished_plan_drops_a_dependency_on_it_as_a_whole(tmp_path):
      """
      A plan waiting for every item of the finished one no longer waits for it.
      """
      plan = PlanManifest.from_file(path=DatasetLocation.PLAN_ALL_LANDED)
      destination = PlanFiles(
          manifest=tmp_path / plan.identifier / PlanDocument.MANIFEST,
          roadmap=tmp_path / plan.identifier / PlanDocument.ROADMAP,
      )
      dependent_directory = tmp_path / "dependent-plan"
      plan_depending_on(
          dependent_directory, [PlanReference(plan_id=plan.identifier).text]
      )
  
      PlanFiles(
          manifest=DatasetLocation.PLAN_ALL_LANDED,
          roadmap=DatasetLocation.ROADMAP_OF_STANDING_RULES,
      ).stage(destination=destination)
  
      assert dependencies_saved_in(dependent_directory) == []
  
  
  def test_staging_an_unfinished_plan_keeps_a_dependency_on_it_as_a_whole(tmp_path):
      """
      A plan waiting for every item of another goes on waiting while one is open.
      """
      plan = LandedItemsPlan.read()
      destination = PlanFiles(
          manifest=tmp_path / plan.manifest.identifier / PlanDocument.MANIFEST,
          roadmap=tmp_path / plan.manifest.identifier / PlanDocument.ROADMAP,
      )
      dependent_directory = tmp_path / "dependent-plan"
      dependencies = [PlanReference(plan_id=plan.manifest.identifier).text]
      plan_depending_on(dependent_directory, dependencies)
  
      PlanFiles(
          manifest=DatasetLocation.PLAN_WITH_LANDED_ITEMS,
          roadmap=DatasetLocation.ROADMAP_OF_STANDING_RULES,
      ).stage(destination=destination)
```

## Place 76

`packages/hub/tests/plan_site/test_local_server.py`

```python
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
      Updating to a release newer than the sessions' plugin asks to confirm first.
      """
      plugin = SessionPluginRecord(
          source=PluginSource.MARKETPLACE,
          release=ReleaseVersion(major=4, minor=7, patch=0),
      )
>     server = serve_with_newer_release(
>         numbered_build, tmp_path, updatable_release_update(tmp_path), plugin
>     )
>     with answering(server):
>         _, body, _ = request(server)
  
      assert f"Your sessions' plugin runs {plugin.release}: updating moves" in body
      assert f'data-plugin-release="{plugin.release}"' in body
  
  
  def test_the_update_button_asks_nothing_when_the_plugin_has_the_release(
      numbered_build: NumberedBuild, tmp_path: Path
  ):
      """
      A plugin already on the newer release is not left behind by the update.
      """
      plugin = SessionPluginRecord(
          source=PluginSource.MARKETPLACE,
          release=ReleaseVersion(major=4, minor=8, patch=0),
      )
      server = serve_with_newer_release(
          numbered_build, tmp_path, updatable_release_update(tmp_path), plugin
      )
      with answering(server):
          _, body, _ = request(server)
  
      assert "data-plugin-release" not in body
  
  
  # %% reloading a page once the rebuild its view started finishes
  
  
  def start_held_rebuild(server: LocalSiteServer) -> HeldRebuilds:
      """
      Serve the first build, then start a rebuild that waits for the test to run it.
  
      :return: The held rebuild.
      """
      request(server)
      held = HeldRebuilds()
      server.site.start_rebuild = held
      request(server, "POST", "/")
      return held
  
  
  def test_the_build_state_names_the_served_build_and_a_running_rebuild(
      server: LocalSiteServer,
  ):
      """
      A page reads which build is served and that a newer one is being made.
      """
      start_held_rebuild(server)
  
      status, body, headers = request(server, path=LocalSiteServer.build_state_path)
  
      assert (status, headers["Content-Type"]) == (HTTPStatus.OK, "application/json")
```

## Place 77

`packages/core/src/basstler/suite_reads.py`

```python
          process = int(identifier)
          if written.startswith(TraceMarker.RESUMED_START):
              name, _, rest = written.removeprefix(TraceMarker.RESUMED_START).partition(
                  TraceMarker.RESUMED_END
              )
              arguments = self.unfinished_arguments.pop(process, "")
              return TracedCall(
                  process, name, arguments, rest.rpartition(TraceMarker.RESULT)[2]
              )
          name, parenthesis, rest = written.partition(TraceMarker.ARGUMENTS_START)
          if not parenthesis or not name.isidentifier():
              return None
          if rest.endswith(TraceMarker.UNFINISHED):
              self.unfinished_arguments[process] = rest.removesuffix(
                  TraceMarker.UNFINISHED
              )
              return None
          arguments, _, result = rest.rpartition(TraceMarker.RESULT)
          return TracedCall(process, name, arguments, result)
  
      def move(self, process: int, directory: str) -> None:
          """
          Set the working directory of *process*, placing the paths it waited for.
          """
          for path in self.unplaced_paths.pop(process, []):
>             self.opened_texts.add(self.keep(posixpath.join(directory, path)))
          self.working_directories[process] = directory
  
      def keep(self, path: str) -> str:
          """
          Add the absolute *path* to :attr:`paths` when it is within :attr:`root`.
  
          :return: *path* without its ``..`` and ``.`` parts.
          """
          normal = posixpath.normpath(path)
          if normal in self.kept_texts or not (
              normal.startswith(self.root_prefix) or normal == str(self.root)
          ):
              return normal
          self.kept_texts.add(normal)
          self.paths.add(PurePosixPath(normal))
          return normal
  
      @cached_property
      def root_prefix(self) -> str:
          """
          The text every path within :attr:`root` starts with.
          """
          return f"{self.root}{posixpath.sep}"
  
      @property
      def tool_probes(self) -> set[PurePosixPath]:
          """
          Each of :attr:`paths` a tool looked up whatever the suite reads: a name it
          searches every directory for, a directory it searched, a word or number a
          program was called with, a revision range, pytest's cache, and the root.
          """
          looked_up = {path for path in self.paths if str(path) not in self.opened_texts}
          return {path for path in self.paths if self.is_tool_probe(path, looked_up)}
  
      def is_tool_probe(self, path: PurePosixPath, looked_up: set[PurePosixPath]) -> bool:
          """
          :param looked_up: The paths no call opened.
          :return: Whether *path* is one of :attr:`tool_probes`; a path opened is one
              only within pytest's cache.
          """
          parts = path.relative_to(self.root).parts
          if not parts or any(part.startswith(ProbeMark.PYTEST_CACHE) for part in parts):
              return True
          if path not in looked_up:
              return False
          return (
              any(
                  part in ProbedName or ProbeMark.REVISION_RANGE in part for part in parts
              )
              or (
                  len(parts) == 1
                  and (path.name in self.argument_words or path.name.isdigit())
              )
              or any(path / name in looked_up for name in ProbedName)
          )
```

## Place 78

`packages/basstler/tests/hooks/test_session_start.py`

```python
      assert TextFile(path=install_log).read().splitlines() == [
          "install --target "
          f"{session_start_repository.configuration_value(variable_name=ConfigurationVariable.UV_DIRECTORY)} "
          f"{PackageManager.UV}"
      ]
      assert TextFile(path=environment_log).read().splitlines() == [
          environment_call(session_start_repository),
          uv_installer_call(session_start_repository, **search_path),
      ]
  
  
  def test_installs_uv_with_the_pip_of_an_interpreter_found_by_name(
      session_start_repository: ScratchRepository,
      stub_bin: ExecutableStubDirectory,
      tmp_path: Path,
  ):
      """
      Without ``uv``, the newest supported interpreter on the path installs it, so a
      machine with only a supported Python and its pip still gets an environment.
      """
      without_an_environment(session_start_repository)
      newest = configuration_value(ConfigurationVariable.PYTHON_VERSIONS).split()[0]
      stub_bin.install(executable_name=f"python{newest}")
      stub_bin.install(executable_name=PackageManager.PIP)
      install_log = tmp_path / "pip-calls"
>     environment_log = tmp_path / "uv-calls"
>     search_path = {
>         SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of(
>             search_path=path_without_a_supported_interpreter(tmp_path)
>         )
>     }
> 
>     result = publish_and_run(
>         session_start_repository,
>         environment={
>             **search_path,
>             StubVariable.PIP_CALL_LOG: str(install_log),
>             StubVariable.PIP_INSTALLED_UV: str(
>                 ExecutableStubDirectory.stub_for(executable_name=PackageManager.UV)
>             ),
>             StubVariable.UV_CALL_LOG: str(environment_log),
>             StubVariable.UV_PYTHON: sys.executable,
>         },
>     )
  
      assert result.returncode == 0, result.stderr
      assert TextFile(path=install_log).read().splitlines() == [
          "install --target "
          f"{session_start_repository.configuration_value(variable_name=ConfigurationVariable.UV_DIRECTORY)} "
          f"{PackageManager.UV}"
      ]
      assert TextFile(path=environment_log).read().splitlines() == [
          environment_call(session_start_repository),
          uv_installer_call(session_start_repository, **search_path),
      ]
  
  
  def test_reuses_the_uv_it_installed_before(
      session_start_repository: ScratchRepository,
      stub_bin: ExecutableStubDirectory,
      tmp_path: Path,
  ):
      """
      The ``uv`` a session start installed is used again rather than installed again.
      """
      without_an_environment(session_start_repository)
      stub_bin.install(executable_name=PackageManager.PIP)
      installed_uv = (
          installed_uv_directory(session_start_repository) / "bin" / PackageManager.UV
      )
      installed_uv.parent.mkdir(parents=True)
      shutil.copy(
          ExecutableStubDirectory.stub_for(executable_name=PackageManager.UV),
          installed_uv,
      )
      installed_uv.chmod(FileMode.EXECUTABLE)
      pip_log = tmp_path / "pip-calls"
      uv_log = tmp_path / "uv-calls"
      search_path = {
          SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of(
              search_path=path_without_a_supported_interpreter(tmp_path)
```

## Place 79

`packages/basstler/tests/hooks/test_unsaved_local_instructions.py`

```python
          env=runner.environment(overrides=session_repository.layout_variables),
          input=TextFile(path=DatasetLocation.SESSION_START_AFTER_COMPACTION).read(),
          capture_output=True,
          encoding="utf-8",
      )
  
      (copy,) = kept_copies(session_repository)
      assert result.returncode == 0, result.stderr
      assert EDIT in TextFile(path=copy).read()
      assert {
          group.matcher for group in registered_hook_groups(HookEvent.SESSION_START)
      } == {None}
  
  
  @pytest.mark.skipif(os.name == "nt", reason="a directory cannot be made read-only")
  def test_a_file_that_cannot_be_copied_is_left_as_it_is(
      session_repository: ScratchRepository,
  ):
      """
      Loading the notes again is worth less than the edits.
      """
      start_session(session_repository)
      path = local_instructions(session_repository)
      edited = EDIT + TextFile(path=path).read()
      TextFile(path=path).write(text=edited)
>     git_directory = session_repository.project_root / ".git"
>     in_the_way = git_directory / WorktreeStateLocation.UNSAVED_LOCAL_INSTRUCTIONS
      TextFile(path=in_the_way).write(text="a file, not a directory\n")
  
      output = start_session(session_repository)
  
      assert TextFile(path=path).read() == edited
      assert summary_value(output, SummaryLine.UNSAVED_EDITS).startswith(
          "CLAUDE.local.md"
      )
  
  
  # %% nothing that could be lost
  
  
  def test_no_copy_is_kept_where_nothing_was_edited(
      session_repository: ScratchRepository,
  ):
      """
      There is no old file at the first start, and the later ones find what the last
      wrote, also after the notes changed on their branch.
      """
      outputs = [start_session(session_repository), start_session(session_repository)]
      session_repository.update_notes_branch_file(
          relative_path=ProjectLocation.PERSONAL_NOTES_DOCUMENT, content="- another\n"
      )
      outputs.append(start_session(session_repository))
  
      assert kept_copies(session_repository) == []
      assert not any(f"{SummaryLine.UNSAVED_EDITS}:" in output for output in outputs)
  
  
  def test_no_copy_is_kept_of_other_line_endings_alone(
      session_repository: ScratchRepository,
  ):
      """
      An editor that ends every line another way changed no text.
      """
      start_session(session_repository)
      path = local_instructions(session_repository)
      path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
  
      start_session(session_repository)
  
      assert kept_copies(session_repository) == []
  
  
  def test_no_copy_is_kept_of_an_edit_that_was_saved(
      session_repository: ScratchRepository,
  ):
      """
      The next session start writes the saved edit into the file itself.
      """
      start_session(session_repository)
      path = local_instructions(session_repository)
      edited = written_into(ClaudeLocalSection.PERSONAL_NOTES)(TextFile(path=path).read())
```

## Place 80

`packages/notes/src/basstler/setup/notes_location_checks.py`

```python
      """
      What one setting of where the notes are kept is, and what named it: context for the
      checks after it.
      """
  
      @classproperty
      @abstractmethod
      def setting(cls) -> PersonalNotesSetting:
          """
          The setting.
          """
  
      def result(self, *, clone: InspectedClone) -> CheckResult:
          resolved = self.setting.resolve_with_source(
              project_root=clone.project_root, environment=os.environ
          )
          shown_value = CredentialRedaction.from_environment().redacted(
              text=resolved.value
          )
          return CheckResult(
              status=CheckStatus.INFORMATIONAL,
              detail=f"{shown_value} (from {self.origin_of(resolved, clone=clone)})",
          )
  
      def origin_of(
>         self, resolved: ResolvedPersonalNotesSetting, *, clone: InspectedClone
      ) -> str:
          """
          :param resolved: The setting's value, and the kind of source that named it.
          :param clone: The clone it is in force in.
          :return: That source by name.
          """
          match resolved.source:
              case PersonalNotesSettingSource.GIT_CONFIGURATION:
                  return f"{resolved.source} {self.setting.git_config_key}"
              case PersonalNotesSettingSource.ENVIRONMENT_VARIABLE:
                  return f"{resolved.source} {self.setting.environment_variable}"
              case PersonalNotesSettingSource.RECORDED_POINTER:
                  branch_name = PersonalNotesSetting.BRANCH.resolve(
                      project_root=clone.project_root, environment=os.environ
                  )
                  return f"the pointer on origin's {branch_name}"
              case PersonalNotesSettingSource.DEFAULT:
                  return resolved.source
  
  
  @dataclass(frozen=True, kw_only=True)
  class NotesRemoteCheck(NotesSettingCheck):
      """
      The remote the notes branch is on.
      """
  
      @classproperty
      def check_name(cls) -> SetupCheckName:
          return SetupCheckName.NOTES_REMOTE
  
      @classproperty
      def setting(cls) -> PersonalNotesSetting:
          return PersonalNotesSetting.REMOTE
  
  
  @dataclass(frozen=True, kw_only=True)
  class NotesBranchNameCheck(NotesSettingCheck):
      """
      The notes branch's name.
      """
  
      @classproperty
      def check_name(cls) -> SetupCheckName:
          return SetupCheckName.NOTES_BRANCH_NAME
  
      @classproperty
      def setting(cls) -> PersonalNotesSetting:
          return PersonalNotesSetting.BRANCH
  
  
  @dataclass(frozen=True, kw_only=True)
  class NotesPathCheck(NotesSettingCheck):
      """
      The notes file's path on the notes branch.
      """
```