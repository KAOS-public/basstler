# The rule

A field that means the same thing in several classes is declared once, in a mixin or base those classes inherit, never redeclared in each; a set of fields that travels together, such as a pull request's base and head, is one such mixin. Two classes that mean the same thing under different names are one class

## Place 1

`packages/plan/src/basstler/plan/dependencies.py`

```python
      @abstractmethod
      def classify_live_state(
          self,
          *,
          live_pull_requests: LivePullRequests,
      ) -> None:
          """
          Fill in the live GitHub state of every item this dependency names, against the
          repository that item's own plan uses.
  
          :param live_pull_requests: What was read of the plans' repositories.
          """
  
  
  @dataclass(frozen=True, kw_only=True)
  class ItemDependency(Dependency):
      """
      A ``depends_on`` entry that named an item, and the plan holding it.
      """
  
      item: Item
      """
      The item the entry names.
      """
  
>     plan: Plan
      """
      The plan holding that item.
      """
  
      @property
      def target(self) -> Item:
          return self.item
  
      @property
      def set_aside(self) -> SetAside | None:
          return self.plan.set_aside_of(item=self.item)
  
      @property
      def repository(self) -> Repository:
          """
          The repository this dependency's pull request lives in.
          """
          return self.plan.repository_of(item=self.item)
  
      @property
      def live_state(self) -> LiveState:
          return self.item.live_state
  
      @property
      def item_dependencies(self) -> list[ItemDependency]:
          return [self]
  
      @property
      def onward_references(self) -> list[DependencyReference]:
          return [
              DependencyReference.from_text(text=entry)
              .qualified_in(plan_id=self.plan.id)
              .in_notes_of(notes_repository=self.reference.notes_repository)
              for entry in self.item.depends_on
          ]
  
      @property
      def pull_request_references(self) -> list[PullRequestReference]:
          if self.item.pull_request_number is None:
              return []
          return [
              PullRequestReference(
                  repository=self.repository, number=self.item.pull_request_number
              )
          ]
  
      @property
      def draft_pull_request(self) -> PullRequestReference | None:
          """
          The open draft pull request that alone keeps this dependency from unblocking its
          dependents, or ``None`` when no draft does.
          """
          if (
              self.item.live_state is not LiveState.OPEN_DRAFT
              or self.item.is_effectively_done()
```

## Place 2

`packages/notes/src/basstler/setup/dependencies.py`

```python
  
  @dataclass(frozen=True, kw_only=True)
  class WorkspaceDeclaration(RequirementSource):
      """
      A checkout's workspace, whose ``basstler`` distribution requires what its own
      ``pyproject.toml`` and those of the basstler distributions it lists declare.
      """
  
      root: Path
      """
      The workspace's root.
      """
  
      def requirements(self) -> tuple[Dependency, ...]:
          """
          :return: The ``basstler`` distribution, then each requirement its declaration
              lists, each workspace distribution among them followed by its own.
          :raises UnreadableDependencyDeclarationError: If a declaration is absent.
          """
          return self.reached(
              declarations=self.declarations(),
              requirement=Dependency(specifier=PackageLocation.DIRECTORY.value.name),
              found=[],
          )
  
>     def missing(self) -> tuple[Dependency, ...]:
>         """
>         :meth:`RequirementSource.missing`, with each workspace distribution installed
>         with other entry points than it declares now.
>         """
>         declarations = self.declarations()
>         return tuple(
>             requirement
>             for requirement in self.requirements()
>             if requirement.is_missing
>             or (
>                 requirement.distribution_name in declarations
>                 and not declarations[
>                     requirement.distribution_name
>                 ].is_registered_as_declared
>             )
>         )
  
      def declarations(self) -> dict[str, DependencyDeclaration]:
          """
          :return: Each workspace distribution's declaration, by its name.
          :raises UnreadableDependencyDeclarationError: If a declaration is absent.
          """
          return {
              declaration.project().specifier: declaration
              for declaration in (
                  DependencyDeclaration(path=path)
                  for path in sorted(
                      (self.root / WorkspaceLocation.PACKAGES).glob(
                          f"*/{WorkspaceLocation.METADATA}"
                      )
                  )
              )
          }
  
      def reached(
          self,
          *,
          declarations: dict[str, DependencyDeclaration],
          requirement: Dependency,
          found: list[Dependency],
      ) -> tuple[Dependency, ...]:
          """
          :param declarations: Each workspace distribution's declaration, by its name.
          :param requirement: A requirement to add to *found*.
          :param found: The requirements reached so far, extended in place.
          :return: *found*, with *requirement* and, for a workspace distribution, what it
              declares in turn.
          """
          declaration = declarations.get(requirement.distribution_name)
          if declaration is None:
              if requirement not in found:
                  found.append(requirement)
              return tuple(found)
          own = Dependency(specifier=requirement.distribution_name)
          if own in found:
```

## Place 3

`packages/hub/src/basstler/plan_site/setup_checks.py`

```python
          """
          branch_name = record.notes.branch.location.branch
          command = f"{Path(sys.executable).as_posix()} -m {publication.__name__}"
          hub = record.hub()
          if hub is None or hub.site_url is None:
              return (
                  f"'{branch_name}' does not start a plan site build - to publish this "
                  f"repository's plans, run: {command}"
              )
          return (
              f"the plan site {hub.site_url} exists, but '{branch_name}' has no workflow "
              f"starting its build on a push - to add it, run: {command}"
          )
  
  
  # %% starting the build in this session
  
  
  @dataclass(frozen=True, kw_only=True)
  class PlanSiteAccessCheck(SetupCheck):
      """
      A cloud session reaches the repository the plan site is built in, so a plan save can
      start the build; elsewhere a missing access is only context.
      """
  
>     client: GitHubAttemptClient = field(default_factory=GitHubRestClient)
      """
      Reads the site repository.
      """
  
      @classproperty
      def check_name(cls) -> SetupCheckName:
          return SetupCheckName.PLAN_SITE_ACCESS
  
      def result(self, *, clone: InspectedClone) -> CheckResult:
          notes = clone.fetched_notes()
          if notes.serving_remote is None:
              return CheckResult(
                  status=CheckStatus.INFORMATIONAL,
                  detail="not checked - the branch that would list the plan site doesn't "
                  "exist yet",
              )
          record = FetchedSiteRecord(notes=notes)
          if not record.lists_a_site:
              return CheckResult(
                  status=CheckStatus.INFORMATIONAL,
                  detail="no plan site lists this repository, so no build is started",
              )
          site = record.site_repository()
          if site is None:
              return CheckResult(
                  status=CheckStatus.INFORMATIONAL, detail=NO_SITE_REPOSITORY
              )
          in_cloud_session = ClaudeCodeVariable.REMOTE.is_true()
          missing = SharedSiteAccess(site=site).missing_access(
              client=self.client, in_cloud_session=in_cloud_session
          )
          if missing is None:
              return CheckResult(
                  status=CheckStatus.OK,
                  detail="this session can start the plan site's build",
              )
          return CheckResult(
              status=CheckStatus.NEEDS_SETUP
              if in_cloud_session
              else CheckStatus.INFORMATIONAL,
              detail=" ".join(missing.split()),
          )
  
```

## Place 4

`packages/stack/src/basstler/stack/model.py`

```python
      parent: str
      """The parent branch (the pull request base)."""
  
      pull_request_number: int
      """The fork pull request number."""
  
      status: BranchStatus
      """Lifecycle status."""
  
      strategy: IntegrationStrategy
      """Integration strategy onto the parent."""
  
      labels: list[str]
      """Labels carried by the pull request."""
  
      skipped_pull_request: SkippedPullRequest | None
      """The pull request in its role as one the pass leaves out, ``None`` when the branch
      is on the fork."""
  
      check_state: CombinedCheckState = CombinedCheckState.NOT_REPORTED
      """The verdict over the checks reported on the pull request head."""
  
      upstream_pull_request: int | None = None
      """The open upstream pull request opened from this branch, if any."""
  
>     session: str | None = None
      """URL of the Claude session working this pull request, if any."""
  
      title: str | None = None
      """The pull request's title, if known."""
  
      description: str | None = None
      """The pull request's description without the sections a pass writes, if known."""
  
      @property
      def owner_address(self) -> str:
          """:return: The session link to address a comment to, or a note that the
          description names none."""
          if self.session:
              return f"\n\n{self.session}"
          return "\n\nThis pull request's description names no session to address."
  
      upstream_link: str | None = None
      """The URL of the upstream pull request linked on the pull request, if any."""
  
      @property
      def checks_failed(self) -> bool:
          """:return: Whether the checks on the pull request head have failed."""
          return self.check_state.failed
  
      @classmethod
      def from_pull_request(
          cls,
          *,
          pull_request: PullRequest,
          configuration: Configuration,
          is_merged: Callable[[str], bool],
      ) -> StackBranch:
          """:param pull_request: The exported pull request the node names.
          :param configuration: The static configuration naming the labels.
          :param is_merged: Maps a branch name to whether it has landed upstream.
          :return: The stack node the pull request describes."""
          skip_reason = pull_request.skip_reason(fork=configuration.fork_repository)
          return cls(
              repository=configuration.fork_repository,
              name=pull_request.head,
              parent=pull_request.base,
              pull_request_number=pull_request.number,
              status=BranchStatus.derive(
                  draft=pull_request.draft,
                  merged=is_merged(pull_request.head),
                  in_review=pull_request.upstream_pull_request is not None,
              ),
              strategy=(
                  IntegrationStrategy.REBASE
                  if configuration.rebase_label in pull_request.labels
                  else IntegrationStrategy.MERGE
              ),
              labels=pull_request.labels,
              skipped_pull_request=(
                  None
```

## Place 5

`packages/plan/src/basstler/plan/item_bootstrap/documents.py`

```python
          unapplied = PlanMerge(
              read=self.version, session=session, latest=landed.version
          ).unapplied_parts
          if unapplied:
              raise PlanNotWrittenError(
                  plan_identifier=self.plan_identifier,
                  documents=tuple(dict.fromkeys(part.document for part in unapplied)),
              )
  
  
  # %% saving through the hook script
  
  
  @dataclass(frozen=True, kw_only=True)
  class PlanSaveScript:
      """
      ``save-plan.sh``, saving one plan's documents as edits of the plan as it stood at a
      commit of the personal-notes branch.
      """
  
      plan_identifier: str
      """
      The plan's id.
      """
  
>     read_at: str
      """
      The personal-notes commit the edits are made against; a plan that commit lacks is
      saved whole.
      """
  
      def run(self, *, version: PlanVersion, project_root: Path) -> None:
          """
          Save both documents of *version*.
  
          :param version: The manifest and roadmap to save.
          :param project_root: The repository to run the script from.
          :raises PlanSaveRefusedError: If the script refuses the documents.
          """
          with tempfile.TemporaryDirectory() as scratch_directory:
              scratch = Path(scratch_directory)
              version.write(directory=scratch)
              saved = subprocess.run(
                  Bash.locate(environment=os.environ).command(
                      PluginRoot.locate(environment=os.environ).path_of(
                          location=PlanPluginLocation.PLAN_SAVING_SCRIPT
                      ),
                      self.plan_identifier,
                      PlanSavingOption.MANIFEST,
                      str(scratch / PlanDocument.MANIFEST.value),
                      PlanSavingOption.ROADMAP,
                      str(scratch / PlanDocument.ROADMAP.value),
                      PlanSavingOption.READ_AT,
                      self.read_at,
                  ),
                  cwd=project_root,
                  capture_output=True,
                  encoding="utf-8",
              )
          if saved.returncode != 0:
              raise PlanSaveRefusedError(detail=saved.stderr.strip())
  
```

## Place 6

`packages/plan/src/basstler/plan/item_bootstrap/exceptions.py`

```python
      ManifestKey,
      PlanDocument,
  )
  
  # %% failures
  
  
  @dataclass(kw_only=True)
  class BootstrapError(CommandFailure, DataclassException, ABC):
      """
      Base for every refusal this tool reports, each carrying its own exit status.
      """
  
  
  @dataclass(kw_only=True)
  class UnknownPlanError(BootstrapError):
      """
      Raised when the named plan has no manifest on the personal-notes branch.
      """
  
      @classproperty
      def exit_code(cls) -> PlanItemBootstrapExitCode:
          """:return: The status this kind of error ends a command with."""
          return PlanItemBootstrapExitCode.UNKNOWN_PLAN
  
>     plan_identifier: str
      """
      The plan that could not be found.
      """
  
      manifest_path: str
      """
      Where its manifest was looked for.
      """
  
      def error_message(self) -> str:
          return (
              f"no plan {self.plan_identifier!r} on the personal-notes branch "
              f"({self.manifest_path} is not there)"
          )
  
      def suggest_correction(self) -> str:
          return "Run /plan-create to bootstrap it, or check the plan id for a typo."
  
  
  @dataclass(kw_only=True)
  class UnknownItemError(BootstrapError):
      """
      Raised when the named item is absent from an otherwise resolvable plan.
      """
  
      @classproperty
      def exit_code(cls) -> PlanItemBootstrapExitCode:
          """:return: The status this kind of error ends a command with."""
          return PlanItemBootstrapExitCode.UNKNOWN_ITEM
  
      plan_identifier: str
      """
      The plan that was searched.
      """
  
      item_identifier: str
      """
      The item that is not in it.
      """
  
      def error_message(self) -> str:
          return f"no item {self.item_identifier!r} in plan {self.plan_identifier!r}"
  
      def suggest_correction(self) -> str:
          return (
              "Record the item first - /add-plan-item decides where new work belongs, and "
              "this tool's record operation writes the entry."
          )
  
  
  @dataclass(kw_only=True)
  class ItemInBracketsError(BootstrapError):
      """
      Raised when the text to edit is written in brackets or braces, or as no list, not
      over lines of its own.
```

## Place 7

`packages/notes/tests/personal_notes/test_branch.py`

```python
      branch = notes_branch(notes_repository)
      state = branch.git.repository_state_path(location=RepositoryStateLocation.DIRECTORY)
      DirectoryTree(root=state).remove()
      TextFile(path=state).write(text="a file where the directory belongs")
      notes_repository.track_notes_on_fork()
      notes_repository.resolve_notes_remote_to(remote=Path("no-such-remote"))
  
      assert (
          NotesBranchWriter(branch=notes_branch(notes_repository)).write(
              edit=NotesFileChanges(changes={PurePosixPath("a-note.md"): "a note\n"}),
              message="Add a note",
          )
          is NotesWriteOutcome.PUSHED
      )
  
  
  # %% saving only to the notes repository that is named
  
  
  @dataclass(frozen=True, kw_only=True)
  class UpstreamHoldingNotes:
      """
      A remote the current branch tracks, which has a notes branch of its own.
      """
  
>     repository: ScratchRepository
      """
      The clone.
      """
  
      name: str
      """
      The remote's name.
      """
  
      def set_up(self) -> None:
          """
          Add the remote with its notes branch, and track it from the current branch.
          """
          address = initialize_bare_repository(
              self.repository.project_root.parent / f"{self.name}.git"
          )
          git = self.repository.run_git
          git("remote", "add", self.name, str(address))
          git("push", "--quiet", self.name, f"HEAD:refs/heads/{ScratchBranch.WORK}")
          git("push", "--quiet", self.name, ScratchBranch.PERSONAL_NOTES)
          git("fetch", "--quiet", self.name)
          git(
              *("branch", "--quiet", "--set-upstream-to"),
              f"{self.name}/{ScratchBranch.WORK}",
          )
  
      def notes_commit(self) -> str:
          """
          :return: The commit of the remote's notes branch.
          """
          return self.repository.run_git(
              "ls-remote", self.name, f"refs/heads/{ScratchBranch.PERSONAL_NOTES}"
          ).stdout
  
  
  @pytest.fixture(params=["origin", "fork"])
  def upstream_holding_notes(
      request: pytest.FixtureRequest, notes_repository: ScratchRepository
  ) -> UpstreamHoldingNotes:
      """
      The project's own repository, or a fork of it, as the current branch's upstream; git
      config names another repository for the notes.
      """
      upstream = UpstreamHoldingNotes(repository=notes_repository, name=request.param)
      upstream.set_up()
      return upstream
  
  
  def write_a_note(repository: ScratchRepository) -> NotesWriteOutcome:
      """
      :param repository: The clone to save from.
      :return: What saving one note did.
      """
      return NotesBranchWriter(branch=notes_branch(repository)).write(
          edit=NotesFileChanges(changes={PurePosixPath("a-note.md"): "a note\n"}),
```

## Place 8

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

## Place 9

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

## Place 10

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

## Place 11

`packages/core/src/basstler/affected_tests.py`

```python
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
>         with ThreadPoolExecutor(max_workers=1) as installer:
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
  
          :param installation: How installing the suite's environment ended.
          :return: Whether the environment installed and no test failed.
          """
          logger.info(installation.output)
          if not installation.succeeded:
              return False
          return PytestExitStatus.passes(
              status=self.pytest_status(
                  suite=suite,
                  variables=self.environment_variables_of(
                      distribution=suite.distribution
                  ),
              )
          )
  
      def pytest_status(self, *, suite: PytestSuite, variables: Mapping[str, str]) -> int:
          """
          Run the suite's tests in the environment *variables* make.
  
          :return: The status pytest exited with.
          """
          return subprocess.run(
              self.pytest_call(suite=suite).words, env=variables
          ).returncode
  
  
  @dataclass(frozen=True, kw_only=True)
  class TracedSuiteRun(SuiteRun):
      """
      A run of every suite that records the repository paths each one reads, one record
      file per suite.
      """
  
      record_directory: Path
```

## Place 12

`packages/hub/tests/plan_site/test_private_repositories.py`

```python
  VISIBILITY_UNKNOWN = PublicRepositoriesOnly(
      github=visibility_client(public=[SiteRepository.NOTES.value])
  )
  """
  The public build's scope, over GitHub refusing to describe the private repository.
  """
  
  
  # %% the public build
  
  
  @pytest.mark.parametrize("scope", [PUBLIC_ONLY, VISIBILITY_UNKNOWN])
  def test_the_public_build_writes_a_private_plan_into_no_file(
      scope: PublicationScope, private_plan: Plan, remotes: Path, tmp_path: Path
  ):
      """
      The public build writes a private plan into no file.
      """
      site = tmp_path / "site"
      build(scope, remotes, site)
      assert files_holding(private_plan.title, site) == []
      assert not (site / str(SiteRepository.PRIVATE.value)).exists()
  
  
  @pytest.mark.parametrize("scope", [PUBLIC_ONLY, VISIBILITY_UNKNOWN])
> def test_the_public_build_shows_a_private_repository_as_left_out(
>     scope: PublicationScope, remotes: Path, tmp_path: Path
> ):
>     """
>     The public build shows a private repository as left out.
>     """
>     summary = build(scope, remotes, tmp_path / "site")
>     private = SiteRepository.PRIVATE.value
>     assert summary.repositories[1] == RepositorySummary.left_out(
>         name=str(private), reason=scope.exclusion_of(repository=private)
>     )
  
  
  def test_the_public_build_counts_only_the_public_repository(
      remotes: Path, tmp_path: Path
  ):
      """
      The public build counts only the public repository.
      """
      summary = build(PUBLIC_ONLY, remotes, tmp_path / "site")
      public, _ = summary.repositories
      assert summary.total == public.total
  
  
  def test_the_public_build_publishes_a_public_repository(remotes: Path, tmp_path: Path):
      """
      The public build publishes a public repository.
      """
      summary = build(PUBLIC_ONLY, remotes, tmp_path / "site")
      assert summary.repositories[0].left_out_reason is None
  
  
  # %% the local build
  
  
  def test_the_local_build_publishes_a_private_plan(
      private_plan: Plan, remotes: Path, tmp_path: Path
  ):
      """
      The local build publishes a private plan.
      """
      site = tmp_path / "site"
      build(EveryRepository(), remotes, site)
      private_page = Path(str(SiteRepository.PRIVATE.value), private_plan.id)
      assert private_page / SiteFile.PAGE in files_holding(private_plan.title, site)
  
```

## Place 13

`packages/plan/src/basstler/plan/structure.py`

```python
          pull request open and out of draft.
          """
          return self.is_effectively_done() or self.live_state is LiveState.OPEN_READY
  
      def is_ready_for_dependent_review(self) -> bool:
          """
          Whether a dependent's pull request is worth reviewing yet: this item's own pull request
          exists and has reached review, open or landed.
  
          .. note:: Weaker than :meth:`is_ready_to_unblock_dependents`, which also requires
              being out of draft.
          """
          return self.has_open_pull_request or self.is_effectively_done()
  
  
  # %% the plan
  
  
  @dataclass(kw_only=True)
  class Plan(PlannedWork):
      """
      A full initiative spanning multiple pull requests and sessions, as read from
      plan.yaml.
      """
  
>     id: str
      """The plan's stable identifier - the directory name under ``plans/``."""
  
      description: str
      """
      A one-line description shown under the title.
      """
  
      default_repository: str
      """
      The ``"owner/repo"`` items resolve pull requests against unless they override it.
      """
  
      waves: list[Wave]
      """
      The plan's sequential phases, in order.
      """
  
      tracks: list[Track]
      """
      The plan's parallel lines of work, each tagged with a wave.
      """
  
      items: list[Item]
      """
      The plan's tracked units of work, each tagged with a track.
      """
  
      tracking_issue: int | None = None
      """
      The coordination-mailbox issue or pull request number for structural changes, if
      any.
      """
  
      landed_item_count: int = 0
      """
      How many items landed and were dropped from the plan, which still count as done.
      """
  
      focus: list[str] = field(default_factory=list)
      """
      The areas of work the plan serves, which an item naming none serves too.
      """
  
      handover_record: HandoverRecord | None = None
      """
      To whom the plan was handed over, ``None`` while its owner keeps it.
      """
  
      @cached_property
      def items_by_identifier(self) -> dict[str, Item]:
          """
          Each of :attr:`items`, by its effective id.
          """
          return {item.identifier: item for item in self.items}
  
```

## Place 14

`packages/hub/src/basstler/plan_site/__main__.py`

```python
              ),
          ).compiled_for_bytes()
  
      @property
      def value(self) -> str:
          """
          The fingerprint, as a hexadecimal SHA-256, leaving out :attr:`SiteFile.DIGEST`.
          """
          digest = hashlib.sha256()
          for path in sorted(self.site_directory.rglob("*")):
              relative_path = path.relative_to(self.site_directory)
              if not path.is_file() or relative_path == Path(SiteFile.DIGEST):
                  continue
              digest.update(relative_path.as_posix().encode())
              digest.update(hashlib.sha256(self.content_of(path)).digest())
          return digest.hexdigest()
  
      @staticmethod
      def content_of(path: Path) -> bytes:
          """
          :param path: A built file.
          :return: Its content without the build time, so a build that changed nothing
              else has the published digest and skips the deploy.
          """
          content = SiteDigest.build_time_pattern.sub(b"", path.read_bytes())
>         if path.name != SiteFile.RECOMMENDATIONS:
              return content
          ranking = Recommendations.from_json(json.loads(content))
          undated = dataclasses.replace(ranking, built_at=DIGESTED_BUILD_TIME)
          return json.dumps(undated.to_json()).encode()
  
      def write(self) -> None:
          """
          Write :attr:`value` to the site's :attr:`SiteFile.DIGEST`.
          """
          TextFile(self.site_directory / SiteFile.DIGEST).write(f"{self.value}\n")
  
  
  # %% a plan as the notes branch stores it
  
  
  @dataclass
  class PlanSource:
      """
      One plan's manifest and roadmap, as read from its directory on the notes branch.
      """
  
      directory_name: str
      """
      The plan's directory name, which is also the path its page is published under.
      """
  
      manifest: dict[str, Any]
      """
      The parsed ``plan.yaml``, not yet validated.
      """
  
      roadmap_text: str
      """
      The plan's ``roadmap.md``, or an empty string if it has none.
      """
  
      @classmethod
      def from_directory(cls, directory: Path) -> PlanSource:
          """
          Read one plan's directory.
  
          :param directory: The directory holding the plan's manifest.
          :return: The plan's source.
          """
          roadmap = directory / PlanDocument.ROADMAP
          return cls(
              directory_name=directory.name,
              manifest=yaml.safe_load(TextFile(directory / PlanDocument.MANIFEST).read()),
              roadmap_text=TextFile(roadmap).read() if roadmap.exists() else "",
          )
  
      @classmethod
      def every_plan_in(cls, plans_directory: Path) -> list[PlanSource]:
          """
          Read every plan under a ``plans`` directory, in directory-name order.
```

## Place 15

`packages/plan/src/basstler/plan/dependencies.py`

```python
              notes it names cannot be read, an :class:`UnresolvedDependency` when the
              plan, or the item it names within, doesn't exist.
          """
          local = reference.relative_to(notes_repository=self.repository)
          if (
              local.notes_repository is not None
              and self.plans_of(repository=local.notes_repository) is None
          ):
              return UnverifiedDependency(reference=local)
          plan = self.plan_named(reference=local)
          if plan is None:
              return UnresolvedDependency(reference=local)
          return local.resolve_in(plan=plan)
  
  
  @dataclass(kw_only=True)
  class DependencyResolver:
      """
      Every ``depends_on`` entry one plan writes, resolved to what it names.
  
      The single place an entry becomes a dependency, so the readiness rule, the chips and
      the sidebar lists cannot disagree about what an entry means. Only the plans some
      entry actually names are read; the rest of the plans directory is never touched.
      """
  
>     plan: Plan
      """
      The plan whose entries are being resolved.
      """
  
      plan_directory: PlanDirectory | None = None
      """
      The other plans an entry naming another plan resolves against, or ``None`` when only
      this plan's own items are available.
      """
  
      dependencies_by_reference: dict[str, Dependency] = field(init=False)
      """
      What each entry resolved to, keyed by the entry that names it: each of this plan's
      own items by its bare id, plus every entry its items write.
      """
  
      def __post_init__(self) -> None:
          """
          Index each item of the plan as a dependency, by its id.
          """
          self.dependencies_by_reference = {
              item.identifier: ItemDependency(
                  reference=ItemReference(item_identifier=item.identifier),
                  item=item,
                  plan=self.plan,
              )
              for item in self.plan.items
          }
          for item in self.plan.items:
              self.dependencies_of(item=item)
  
      def resolve(self, *, dependency_identifier: str) -> Dependency:
          """
          Resolve one ``depends_on`` entry to what it names.
  
          :param dependency_identifier: The entry, as the manifest wrote it.
          :return: The dependency it names, or an :class:`UnresolvedDependency`
              when nothing does - never nothing at all, so no reader can skip
              past a mistyped entry as though the item had one dependency
              fewer.
          """
          known = self.dependencies_by_reference.get(dependency_identifier)
          if known is not None:
              return known
          reference = DependencyReference.from_text(text=dependency_identifier)
          resolved: Dependency = UnresolvedDependency(reference=reference)
          if reference.names_another_plan and self.plan_directory is not None:
              resolved = self.plan_directory.resolve(reference=reference)
          self.dependencies_by_reference[dependency_identifier] = resolved
          return resolved
  
      def collect_plans_depended_on(self) -> list[str]:
          """
          :return: The ids of every plan :attr:`plan` depends on, directly or through
              another plan, sorted; a plan :attr:`plan_directory` lacks is named but not
```

## Place 16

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

## Place 17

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

## Place 18

`packages/hub/src/basstler/plan_site/local_site.py`

```python
      """
  
      FAILURE = "failure"
      """
      Why the last build failed, ``null`` when it succeeded.
      """
  
  
  @dataclass(frozen=True, kw_only=True)
  class LocalBuildState(JSONSerializable):
      """
      Which build a site serves and whether a newer one is being made, as a page waiting
      for a rebuild reads it.
      """
  
      served_build: str | None
      """
      The name of the served build's directory, ``None`` before one succeeded.
      """
  
      rebuilding: bool
      """
      Whether a rebuild is running.
      """
  
>     failure: str | None
      """
      Why the last build failed, ``None`` when it succeeded.
      """
  
      def to_json(self) -> dict[str, Any]:
          return {
              LocalBuildStateField.SERVED_BUILD: self.served_build,
              LocalBuildStateField.REBUILDING: self.rebuilding,
              LocalBuildStateField.FAILURE: self.failure,
          }
  
  
  # %% building
  
  
  class SiteBuild(ABC):
      """
      Writes the whole site into a directory.
      """
  
      @abstractmethod
      def build(self, *, output: Path) -> str | None:
          """
          :param output: The directory to write the site into, which does not exist.
          :return: ``None`` on success, otherwise why the build failed.
          """
  
  
  # %% the record of the current build
  
  
  class RecordedBuild(ValidatedJSONModel):
      """
      Which build a server last served, kept so the next server starts from it.
      """
  
      number: int
      """
      The build's number, which names its directory.
      """
  
      built_at: datetime
      """
      When it was built.
      """
  
      @staticmethod
      def directory_name(*, number: int) -> str:
          """
          :return: The name of the directory build *number* is written into.
          """
          return f"build-{number}"
  
      @classmethod
      def read(cls, *, directory: Path) -> RecordedBuild | None:
```

## Place 19

`packages/hub/src/basstler/plan_site/listed_repository_plans.py`

```python
  """
  
  from __future__ import annotations
  
  from dataclasses import dataclass, field
  
  from basstler.github.repository import Repository
  from basstler.plan.dependencies import PlanDirectory, RepositoryPlansReader
  
  # %% the reader
  
  
  @dataclass(kw_only=True)
  class ListedRepositoryPlans(RepositoryPlansReader):
      """
      The plans of each repository the site publishes, so an entry naming one resolves
      against its notes without another fetch; a repository the site does not publish
      cannot be read.
      """
  
      plans_by_repository: dict[Repository, PlanDirectory] = field(default_factory=dict)
      """
      Each published repository's plans.
      """
  
>     def add(self, *, repository: Repository, plans: PlanDirectory) -> None:
>         """
>         :param repository: A repository the site publishes.
>         :param plans: The plans its notes hold.
>         """
>         self.plans_by_repository[repository] = plans
  
      def read(self, *, repository: Repository) -> PlanDirectory | None:
          return self.plans_by_repository.get(repository)
  
```

## Place 20

`packages/stack/src/basstler/stack/model.py`

```python
      pull_request_number: int
      """The fork pull request number."""
  
      status: BranchStatus
      """Lifecycle status."""
  
      strategy: IntegrationStrategy
      """Integration strategy onto the parent."""
  
      labels: list[str]
      """Labels carried by the pull request."""
  
      skipped_pull_request: SkippedPullRequest | None
      """The pull request in its role as one the pass leaves out, ``None`` when the branch
      is on the fork."""
  
      check_state: CombinedCheckState = CombinedCheckState.NOT_REPORTED
      """The verdict over the checks reported on the pull request head."""
  
      upstream_pull_request: int | None = None
      """The open upstream pull request opened from this branch, if any."""
  
      session: str | None = None
      """URL of the Claude session working this pull request, if any."""
  
>     title: str | None = None
      """The pull request's title, if known."""
  
      description: str | None = None
      """The pull request's description without the sections a pass writes, if known."""
  
      @property
      def owner_address(self) -> str:
          """:return: The session link to address a comment to, or a note that the
          description names none."""
          if self.session:
              return f"\n\n{self.session}"
          return "\n\nThis pull request's description names no session to address."
  
      upstream_link: str | None = None
      """The URL of the upstream pull request linked on the pull request, if any."""
  
      @property
      def checks_failed(self) -> bool:
          """:return: Whether the checks on the pull request head have failed."""
          return self.check_state.failed
  
      @classmethod
      def from_pull_request(
          cls,
          *,
          pull_request: PullRequest,
          configuration: Configuration,
          is_merged: Callable[[str], bool],
      ) -> StackBranch:
          """:param pull_request: The exported pull request the node names.
          :param configuration: The static configuration naming the labels.
          :param is_merged: Maps a branch name to whether it has landed upstream.
          :return: The stack node the pull request describes."""
          skip_reason = pull_request.skip_reason(fork=configuration.fork_repository)
          return cls(
              repository=configuration.fork_repository,
              name=pull_request.head,
              parent=pull_request.base,
              pull_request_number=pull_request.number,
              status=BranchStatus.derive(
                  draft=pull_request.draft,
                  merged=is_merged(pull_request.head),
                  in_review=pull_request.upstream_pull_request is not None,
              ),
              strategy=(
                  IntegrationStrategy.REBASE
                  if configuration.rebase_label in pull_request.labels
                  else IntegrationStrategy.MERGE
              ),
              labels=pull_request.labels,
              skipped_pull_request=(
                  None
                  if skip_reason is None
                  else SkippedPullRequest(pull_request=pull_request, reason=skip_reason)
              ),
```

## Place 21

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

## Place 22

`test_support/basstler_testing/workflow_definition.py`

```python
  
  # %% workflow parts
  
  
  @dataclass(frozen=True, kw_only=True)
  class WorkflowStep:
      """
      One step of a job.
      """
  
      identifier: str | None
      """
      Its ``id``, unset when nothing reads its outputs.
      """
  
      action: str | None
      """
      The action it uses, without the version it pins, unset for a shell step.
      """
  
      command: str | None
      """
      The shell it runs, unset for an action step.
      """
  
>     condition: str | None
      """
      The condition it runs under, unset when it always runs.
      """
  
      environment: dict[str, str]
      """
      The environment variables it sets, by variable.
      """
  
      inputs: dict[str, str]
      """
      The inputs it passes its action, by input; none for a shell step.
      """
  
      @classmethod
      def from_json(cls, *, data: dict[str, Any]) -> WorkflowStep:
          """
          :param data: The step as the workflow file writes it.
          :return: The parsed step.
          """
          uses = data.get(WorkflowKey.USES)
          return cls(
              identifier=data.get(WorkflowKey.IDENTIFIER),
              action=uses.partition(ActionVersionSeparator.AT)[0] if uses else None,
              command=data.get(WorkflowKey.RUN),
              condition=data.get(WorkflowKey.CONDITION),
              environment=data.get(WorkflowKey.ENVIRONMENT, {}),
              inputs=data.get(WorkflowKey.INPUTS, {}),
          )
  
  
  @dataclass(frozen=True, kw_only=True)
  class WorkflowJob:
      """
      One job of a workflow.
      """
  
      name: str
      """
      Its key under ``jobs``.
      """
  
      steps: list[WorkflowStep]
      """
      Its steps, in order.
      """
  
      outputs: dict[str, StepOutputReference]
      """
      Each output it declares, by name, and the step output it reads.
      """
  
      condition: str | None
      """
      The condition it runs under, unset when it always runs.
```

## Place 23

`packages/plan/src/basstler/plan/structure.py`

```python
  from basstler.plan.exceptions import MalformedExperiment
  from basstler.plan.model import (
      Deferral,
      ExternalDependency,
      HandoverRecord,
      ItemStatus,
      ManifestKey,
      PlanItem,
      ReferenceSource,
      SetAside,
  )
  from basstler.plan.work_classification import WorkKind
  from basstler.render_common import sanitize_http_url
  
  # %% waves and tracks
  
  
  @dataclass(kw_only=True)
  class Wave:
      """A sequential phase of the initiative - wave 2 generally starts once
      wave 1 has landed."""
  
      id: str
      """The wave's stable identifier, referenced by :attr:`Track.wave`."""
  
>     name: str
      """
      The wave's display name.
      """
  
      description: str | None = None
      """
      An optional one-line note about the wave, shown in the plan page's header.
      """
  
      @classmethod
      def from_mapping(cls, *, data: dict[str, Any]) -> Wave:
          """Build a wave from one entry of plan.yaml's ``waves[]`` - only
          called after :meth:`PlanValidator.validate` has already confirmed the data
          is well-formed."""
          return cls(
              id=data[ManifestKey.IDENTIFIER.key],
              name=data[ManifestKey.NAME.key],
              description=data.get(ManifestKey.DESCRIPTION.key),
          )
  
  
  @dataclass(kw_only=True)
  class Track:
      """A parallel line of work within a wave - its items can proceed
      independently of other tracks in the same wave."""
  
      id: str
      """
      The track's stable identifier, referenced by :attr:`Item.track`.
      """
  
      name: str
      """
      The track's display name.
      """
  
      wave: str
      """
      The :attr:`Wave.id` this track belongs to.
      """
  
      description: str | None = None
      """
      Shown in place of an item list when the track has no items yet.
      """
  
      @classmethod
      def from_mapping(cls, *, data: dict[str, Any]) -> Track:
          """Build a track from one entry of plan.yaml's ``tracks[]`` - only
          called after :meth:`PlanValidator.validate` has already confirmed the data
          is well-formed."""
          return cls(
              id=data[ManifestKey.IDENTIFIER.key],
              name=data[ManifestKey.NAME.key],
              wave=data[ManifestKey.WAVE.key],
```

## Place 24

`packages/core/src/basstler/package_map.py`

```python
      The user's delegation to an orchestrator session, which the sessions it starts
      carry in their system prompt.
      """
  
      META_PACKAGE = "basstler", Layer.META_PACKAGE
      """
      The command tree every command is mounted on, installing every default
      distribution.
      """
  
  
  # %% declarations
  
  
  @dataclass(frozen=True, kw_only=True)
  class DistributionDeclaration:
      """
      What one distribution ships and which distributions its ``pyproject.toml`` lists.
      """
  
      distribution: Distribution
      """
      The distribution declared.
      """
  
>     layer: Layer
      """
      The layer it sits in.
      """
  
      modules: tuple[str, ...]
      """
      The dotted names, within ``basstler``, of the modules and subpackages it ships; a
      subpackage ships every module under it that a longer name does not claim.
      """
  
      dependencies: tuple[Distribution, ...] = ()
      """
      The distributions it may import.
      """
  
      libraries: tuple[str, ...] = ()
      """
      The names, as its ``pyproject.toml`` spells them, of the third-party libraries it
      requires itself.
      """
  
      test_dependencies: tuple[Distribution, ...] = ()
      """
      The distributions its ``dev`` group installs for its tests besides its own.
      """
  
      declared_reads: DeclaredReads = DeclaredReads()
      """
      What its tests read in the repository besides their own areas.
      """
  
      @classmethod
      def read(cls, *, directory: Path) -> DistributionDeclaration:
          """
          :param directory: A distribution's directory in the workspace.
          :return: The distribution its ``pyproject.toml`` names, shipping every module and
              subpackage of its part of ``basstler``, listing every basstler distribution
              it requires.
          """
          metadata = DistributionMetadata.from_json(
              data=tomllib.loads(
                  (directory / WorkspaceLocation.METADATA).read_text(encoding="utf-8")
              )
          )
          distribution = Distribution(metadata.project.name)
          source = directory / WorkspaceLocation.PACKAGE_SOURCE
          modules = sorted(
              entry.stem
              for entry in source.iterdir()
              if (entry.suffix == ".py" and entry.stem != "__init__")
              or (entry.is_dir() and any(entry.rglob("*.py")))
          )
          names = {member.value for member in Distribution}
          return cls(
              distribution=distribution,
```

## Place 25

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

## Place 26

`packages/plan/src/basstler/plan/exceptions.py`

```python
      areas: list[Any]
      """
      The areas the item's ``focus`` lists.
      """
  
      def error_message(self) -> str:
          return f"item {self.item_identifier!r} serves several areas: {self.areas!r}"
  
      def suggest_correction(self) -> str:
          """
          :meth:`ValidationProblem.suggest_correction`, for an item serving several areas.
          """
          return (
              "split the item into one item per area, each doing that area's part of the "
              "work; never drop areas until one is left, which hides work the item still "
              "does"
          )
  
  
  @dataclass(kw_only=True)
  class MissingDifficulty(ValidationProblem):
      """
      A new item carries no ``difficulty``.
      """
  
>     item_identifier: str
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
              "plugin/skills/plan-recommend-models/difficulty.md): set "
              "difficulty in plan.yaml, or pass --difficulty to "
              "basstler.plan.item_bootstrap's record or update"
          )
  
  
  @dataclass(kw_only=True)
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
  
  
  @dataclass(kw_only=True)
  class InvalidBlockers(ValidationProblem):
      """
      An item's ``blockers`` isn't a list.
  
      A plain string is iterable character-by-character in Python, so without this check a
      string ``blockers`` would silently be misread as one blocker per character instead
      of failing loudly.
      """
  
      item_identifier: str
```

## Place 27

`packages/github/src/basstler/github/review_models.py`

```python
      """
      A conversation anchored to one location in the pull request's diff.
      """
  
      is_outdated: Annotated[bool, Field(alias="isOutdated")]
      """
      Whether the diff hunk the thread was anchored to has since changed.
      """
  
      path: str
      """
      The file the thread is attached to.
      """
  
      line: int | None
      """
      The line the thread is attached to, absent once the hunk is outdated.
      """
  
      comments: GraphQLConnection[ThreadComment]
      """
      Every comment in the thread, oldest first.
      """
  
      @property
>     def submitted_comments(self) -> list[ThreadComment]:
>         """:return: The comments everyone can read, oldest first."""
>         return [
>             comment
>             for comment in self.comments
>             if comment.state is ReviewCommentState.SUBMITTED
>         ]
  
      @property
      def location(self) -> str:
          """:return: The thread's ``path:line``, or just its path when it is outdated."""
          if self.line is None:
              return self.path
          return f"{self.path}:{self.line}"
  
      @property
      def markers(self) -> list[ThreadMarker]:
          """:return: The annotations this thread carries."""
          carried = []
          if self.is_resolved:
              carried.append(ThreadMarker.RESOLVED)
          if self.is_outdated:
              carried.append(ThreadMarker.OUTDATED)
          return carried
  
  
  class Review(ValidatedJSONModel):
      """
      A review, separate from the threads it may have opened.
      """
  
      author: Author
      """
      Whoever submitted the review.
      """
  
      state: ReviewState
      """
      The verdict the reviewer submitted.
      """
  
      body: str
      """
      The review's summary text, which is often empty.
      """
  
      submitted_at: Annotated[str | None, Field(alias="submittedAt")]
      """
      When the review was submitted, as an ISO 8601 timestamp, ``None`` while it is not.
      """
  
      @property
      def is_submitted(self) -> bool:
          """
          Whether everyone can read the review, which GitHub lists to its author alone
          until then.
```

## Place 28

`packages/plan/src/basstler/plan/item_mode.py`

```python
          """
          :return: The process status this report exits with.
          """
  
      @abstractmethod
      def to_json(self) -> dict[str, Any]:
          """
          :return: The report a caller reads, led by the status it can act on.
          """
  
  
  # %% resolving
  
  
  @dataclass(frozen=True, kw_only=True)
  class ModeResolution(Report):
      """
      Which mode a skill runs in, and what decided it.
      """
  
      skill: PlanItemSkill
      """
      The skill the mode was resolved for.
      """
  
>     mode: ExecutionMode
      """
      The mode in force.
      """
  
      source: ModeSource
      """
      What decided it.
      """
  
      exit_code: PlanItemModeExitCode = PlanItemModeExitCode.SUCCESS
      """
      The process status this resolution exits with.
      """
  
      def to_json(self) -> dict[str, Any]:
          """
          :return: The mode in force, what decided it, and where to change it.
          """
          return {
              ReportKey.STATUS: ReportStatus.RESOLVED,
              ReportKey.EXIT_CODE: int(self.exit_code),
              ReportKey.SKILL: str(self.skill),
              ReportKey.MODE: str(self.mode),
              ReportKey.SOURCE: str(self.source),
              ReportKey.SETTING_KEY: self.skill.setting_key,
              ReportKey.PERSONAL_SETTING_PATH: PlanProjectLocation.PERSONAL_PLAN_ITEM_MODES.as_posix(),
          }
  
  
  def resolve_mode(
      skill: PlanItemSkill, requested: str | None, project_root: Path
  ) -> ModeResolution:
      """
      Work out which mode *skill* runs in, in precedence order.
  
      :param skill: The skill to resolve for.
      :param requested: A mode asked for on the command line, if any.
      :param project_root: The repository to read within.
      :raises UnknownModeError: If a named mode is not one this tool defines.
      :raises MalformedModeSettingsError: If a settings file cannot be read.
      :return: The mode and what decided it.
      """
      if requested is not None:
          return ModeResolution(
              skill=skill,
              mode=ModeSetting(key=CommandLineOption.REQUESTED, value=requested).parse(),
              source=ModeSource.INVOCATION_ARGUMENT,
          )
  
      overrides = personal_settings(project_root)
      if skill.setting_key in overrides:
          return ModeResolution(
              skill=skill,
              mode=ModeSetting(
                  key=skill.setting_key, value=overrides[skill.setting_key]
```

## Place 29

`packages/hub/src/basstler/plan_site/hub.py`

```python
              "# site is built from every listed repository's plans by basstler.plan_site.\n"
          )
  
      @classmethod
      def from_mapping(cls, *, data: dict[str, Any]) -> PlanHub:
          """
          :param data: The parsed hub file.
          :return: The hub it describes.
          :raises MissingHubFileKeyError: If the file names no registry.
          """
          if HubFileKey.REGISTRY not in data:
              raise MissingHubFileKeyError(
                  hub_path=SiteProjectLocation.PLAN_HUB, key=HubFileKey.REGISTRY
              )
          return cls(
              registry=data[HubFileKey.REGISTRY],
              repositories=cls.distinct_names(
                  names=data.get(HubFileKey.REPOSITORIES) or []
              ),
              site_url=data.get(HubFileKey.SITE_URL),
              notes_branch=data.get(HubFileKey.NOTES_BRANCH)
              or PersonalNotesSetting.BRANCH.default,
          )
  
      @staticmethod
>     def distinct_names(*, names: list[str]) -> list[str]:
>         """
>         :param names: Repositories as ``owner/repo``.
>         :return: Each repository once, as it is spelled first; a further spelling of it
>             is warned about.
>         """
>         listed_names: dict[Repository, str] = {}
>         for name in names:
>             listed_name = listed_names.setdefault(Repository.parse(text=name), name)
>             if listed_name != name:
>                 logger.warning(
>                     f"{SiteProjectLocation.PLAN_HUB.as_posix()} lists {listed_name} and {name}, "
>                     f"which are one repository; it is shown once, as {listed_name}."
>                 )
>         return list(listed_names.values())
  
      @classmethod
      def from_yaml(cls, *, text: str | None) -> PlanHub | None:
          """
          :param text: The hub file's content, which may be absent.
          :return: The hub, or ``None`` when there is no file or it is empty.
          """
          data = yaml.safe_load(
              NamedTextStream(text=text or "", path=SiteProjectLocation.PLAN_HUB)
          )
          return cls.from_mapping(data=data) if data else None
  
      @classmethod
      def load(cls, *, path: Path) -> PlanHub | None:
          """
          :param path: The hub file, which may not exist.
          :return: The hub, or ``None`` when the file is absent or empty.
          """
          return (
              cls.from_yaml(text=TextFile(path=path).read()) if path.is_file() else None
          )
  
      @classmethod
      def from_registry(
          cls, *, registry: Repository, remote_root: str = GitHubAddress.WEB
      ) -> PlanHub | None:
          """
          Read the hub file off the registry's notes branch.
  
          :param registry: The repository whose notes hold the hub file.
          :param remote_root: Where repositories are fetched from, as
              :meth:`Repository.clone_url_under` takes it.
          :return: The hub file, or ``None`` when the registry has none.
          :raises RegistryUnreadableError: If the registry's notes branch cannot be
              fetched.
          """
          return cls.from_yaml(
              text=NotesBranch.read_registry_file(
                  registry=registry,
                  path=SiteProjectLocation.PLAN_HUB,
                  remote_root=remote_root,
```

## Place 30

`test_support/basstler_testing/session_start_steps.py`

```python
      def summary_label(cls) -> str:
          """
          :attr:`LocalStep.summary_label`, naming this step.
          """
          return "slow update"
  
      def run(self, *, project_root: Path) -> StepReport:
          """
          :meth:`LocalStep.run`, after writing :attr:`written_file`.
          """
          time.sleep(self.seconds)
          TextFile(path=project_root / self.written_file).write(text=self.line)
          return super().run(project_root=project_root)
  
  
  # %% a step that changes the checkout
  
  
  @dataclass(frozen=True, kw_only=True)
  class CheckoutChange(ChangingStep):
      """
      A step whose change of the checkout, and the preparation before it, each take as
      long as they are given.
      """
  
>     line: str
      """
      What its row says, and what it writes.
      """
  
      preparing_seconds: float = 0.0
      """
      How long the preparation takes.
      """
  
      changing_seconds: float = 0.0
      """
      How long the change takes, after which it writes :attr:`changed_file`.
      """
  
      prepared: Event = field(default_factory=Event, compare=False)
      """
      Set once the preparation is over.
      """
  
      begun_file: str = "begun.txt"
      """
      The file it writes when the change begins, relative to the project's root.
      """
  
      changed_file: str = "changed.txt"
      """
      The file it writes, relative to the project's root.
      """
  
      @classproperty
      def phase(cls) -> SessionStartPhase:
          return SessionStartPhase.UPDATE
  
      @classproperty
      def summary_label(cls) -> str:
          return "checkout"
  
      def prepare(self, *, project_root: Path) -> Callable[[], StepReport]:
          time.sleep(self.preparing_seconds)
          self.prepared.set()
          return lambda: self.change(project_root=project_root)
  
      def change(self, *, project_root: Path) -> StepReport:
          """
          :param project_root: The checkout to write to.
          :return: The step's row, once the file is written.
          """
          TextFile(path=project_root / self.begun_file).write(text="")
          time.sleep(self.changing_seconds)
          TextFile(path=project_root / self.changed_file).write(text=self.line)
          return StepReport(line=self.line)
  
  
  # %% steps that misbehave
  
```

## Place 31

`packages/github/src/basstler/github/issue.py`

```python
      @classproperty
      def method(cls) -> HttpMethod:
          return HttpMethod.POST
  
      @property
      def path(self) -> str:
          return self.repository.issues_path
  
  
  class IssueWrite(RepositoryWrite, ABC):
      """
      A change to one issue or pull request, which GitHub numbers alike.
      """
  
      number: Annotated[int, Field(exclude=True)]
      """
      The issue's or pull request's number in the repository.
      """
  
  
  class IssueComment(IssueWrite):
      """
      A comment on an issue or pull request, as it is posted.
      """
  
>     body: Annotated[GitHubPost, PostMarkdown()]
      """
      The comment.
      """
  
      @classproperty
      def method(cls) -> HttpMethod:
          return HttpMethod.POST
  
      @property
      def path(self) -> str:
          return self.repository.issue_comments_path(number=self.number)
  
  
  class IssueCommentEdit(RepositoryWrite):
      """
      A new body for a comment already posted on an issue or pull request.
      """
  
      comment: Annotated[int, Field(exclude=True)]
      """
      The comment's own number, unique across the repository.
      """
  
      body: Annotated[GitHubPost, PostMarkdown()]
      """
      The comment's new body.
      """
  
      @classproperty
      def method(cls) -> HttpMethod:
          return HttpMethod.PATCH
  
      @property
      def path(self) -> str:
          return self.repository.issue_comment_path(comment=self.comment)
  
  
  class ListedIssueComment(HasWebUrl):
      """
      One comment of an issue or pull request, as its comment listing describes it.
      """
  
      identifier: Annotated[int, Field(alias="id")]
      """
      The comment's own number, unique across the repository.
      """
  
      body: str
      """
      The comment's Markdown.
      """
  
      updated_at: datetime
      """
      When the comment was posted or last edited.
```

## Place 32

`packages/notes/tests/setup/test_plugin_updates.py`

```python
      """
      A plugin that updates itself is set up.
      """
      write_json(
          state_directory / ClaudeCodeStateLocation.KNOWN_MARKETPLACES,
          {MARKETPLACE: marketplace_entry(True)},
      )
  
      status = installed_from_marketplace(state_directory, tmp_path).update_status(
          running=ReleaseVersion(major=4, minor=9, patch=1),
          latest=ReleaseVersion(major=4, minor=9, patch=1),
      )
  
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
> def test_a_newer_release_is_said_only_when_one_is_out(
>     state_directory: Path,
>     tmp_path: Path,
>     latest: ReleaseVersion | None,
>     says_newer: bool,
> ):
>     """
>     A newer release is said only when one is out.
>     """
>     status = installed_from_marketplace(state_directory, tmp_path).update_status(
>         running=ReleaseVersion(major=4, minor=9, patch=1), latest=latest
>     )
> 
>     assert (f"basstler {latest} is out" in status.detail) is says_newer
  
  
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
      state_directory: Path, tmp_path: Path
  ):
      """
      ``/plugin``'s setting does not reach a cloud session's plugin, even one in the
      marketplace cache with updates off.
      """
      local = installed_from_marketplace(state_directory, tmp_path)
      cloud = PluginInstallation(
          plugin_root=local.plugin_root,
          state_directory=local.state_directory,
          project_root=local.project_root,
          in_cloud_session=True,
      )
  
      assert cloud.update_status(
          running=ReleaseVersion(major=4, minor=9, patch=1), latest=None
      ).status == (CheckStatus.INFORMATIONAL)
```

## Place 33

`packages/plan/src/basstler/plan/exceptions.py`

```python
  
      actual: Any
      """
      The list, or the entry of it, that is not what ``sources`` holds.
      """
  
      def error_message(self) -> str:
          return (
              f"item {self.item_identifier!r} sources must be a list of pages, each with "
              f"a title, an http or https url and optionally its relevance, got "
              f"{self.actual!r}"
          )
  
  
  @dataclass(kw_only=True)
  class UnknownDependency(ValidationProblem):
      """
      An item's ``depends_on`` names an id that doesn't resolve to another item.
      """
  
      item_identifier: str
      """
      The offending item's effective id.
      """
  
>     dependency_identifier: str
      """
      The unresolvable id named in ``depends_on``.
      """
  
      def error_message(self) -> str:
          return f"item {self.item_identifier!r} depends_on unknown id {self.dependency_identifier!r}"
  
  
  @dataclass(kw_only=True)
  class UnknownDependencyPlan(ValidationProblem):
      """
      An item's ``depends_on`` names a plan that isn't in the plans directory.
      """
  
      item_identifier: str
      """
      The offending item's effective id.
      """
  
      dependency_identifier: str
      """
      The whole reference, as the manifest wrote it.
      """
  
      def error_message(self) -> str:
          return f"item {self.item_identifier!r} depends_on {self.dependency_identifier!r}, whose plan is not in the plans directory"
  
  
  @dataclass(kw_only=True)
  class SelfPlanReference(ValidationProblem):
      """
      An item's ``depends_on`` qualifies an id with this plan's own id.
  
      The bare id already names that item, so admitting the qualified form would give one
      edge two spellings.
      """
  
      item_identifier: str
      """
      The offending item's effective id.
      """
  
      dependency_identifier: str
      """
      The whole reference, as the manifest wrote it.
      """
  
      def error_message(self) -> str:
          return f"item {self.item_identifier!r} depends_on {self.dependency_identifier!r}, which is this plan - name it by its bare id"
  
  
  @dataclass(kw_only=True)
  class ItemDependsOnOwnPlan(ValidationProblem):
      """
      An item's ``depends_on`` names every item of the plan holding it.
```

## Place 34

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

## Place 35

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

## Place 36

`packages/github/src/basstler/github/issue.py`

```python
      Where its pull request is read from, ``None`` for an issue that is no pull request:
      the issues API lists pull requests among the issues.
      """
  
      def is_assigned_only_to_others(self, *, account: GitHubAccount | None) -> bool:
          """
          :param account: The account the ranking is for, ``None`` when it is unknown.
          :return: Whether the issue has assignees and that account is none of them.
          """
          return bool(self.assignees) and account not in self.assignees
  
  
  # %% what is sent to GitHub
  
  
  class NewIssue(RepositoryWrite):
      """
      An issue to open.
      """
  
      title: str
      """
      The issue's title.
      """
  
>     body: Annotated[GitHubPost, PostMarkdown()]
      """
      The issue's description.
      """
  
      labels: list[str]
      """
      The names of the labels it is opened with.
      """
  
      @classproperty
      def method(cls) -> HttpMethod:
          return HttpMethod.POST
  
      @property
      def path(self) -> str:
          return self.repository.issues_path
  
  
  class IssueWrite(RepositoryWrite, ABC):
      """
      A change to one issue or pull request, which GitHub numbers alike.
      """
  
      number: Annotated[int, Field(exclude=True)]
      """
      The issue's or pull request's number in the repository.
      """
  
  
  class IssueComment(IssueWrite):
      """
      A comment on an issue or pull request, as it is posted.
      """
  
      body: Annotated[GitHubPost, PostMarkdown()]
      """
      The comment.
      """
  
      @classproperty
      def method(cls) -> HttpMethod:
          return HttpMethod.POST
  
      @property
      def path(self) -> str:
          return self.repository.issue_comments_path(number=self.number)
  
  
  class IssueCommentEdit(RepositoryWrite):
      """
      A new body for a comment already posted on an issue or pull request.
      """
  
      comment: Annotated[int, Field(exclude=True)]
      """
```

## Place 37

`packages/reviews/src/basstler/upstream_reviews/action/open_pull_requests.py`

```python
              ),
          }
  
  
  # %% what the run found
  
  
  # %% what the export reads beside the fork's pull requests
  
  
  class UpstreamPullRequestsKey(StrEnum):
      """
      The keys :class:`UpstreamPullRequests` is written to JSON under.
      """
  
      FORK = "fork"
      PULL_REQUEST_BY_BRANCH = "pull_request_by_branch"
  
  
  @dataclass(frozen=True, kw_only=True)
  class UpstreamPullRequests:
      """
      The open upstream pull requests opened from the fork's branches.
      """
  
>     fork: Repository
      """
      The fork whose branches are reviewed.
      """
  
      pull_request_by_branch: Mapping[str, int]
      """
      Each fork branch under review, and the upstream pull request reviewing it.
      """
  
      def pull_request_for(self, *, head: PullRequestHead) -> int | None:
          """:param head: A fork pull request's head.
          :return: The open upstream pull request opened from it, ``None`` when there is
              none or the head lives outside the fork."""
          if not head.is_on(repository=self.fork):
              return None
          return self.pull_request_by_branch.get(head.branch)
  
      @classmethod
      def from_json(cls, *, data: Mapping[str, Any]) -> UpstreamPullRequests:
          """
          :param data: What :meth:`to_json` wrote.
          :return: The pull requests it holds.
          """
          return cls(
              fork=Repository.parse(text=data[UpstreamPullRequestsKey.FORK]),
              pull_request_by_branch=dict(
                  data[UpstreamPullRequestsKey.PULL_REQUEST_BY_BRANCH]
              ),
          )
  
      def to_json(self) -> dict[str, Any]:
          """:return: The fork and each of its branches' upstream pull request."""
          return {
              UpstreamPullRequestsKey.FORK: self.fork.full_name,
              UpstreamPullRequestsKey.PULL_REQUEST_BY_BRANCH: dict(
                  self.pull_request_by_branch
              ),
          }
  
      @classmethod
      def from_api_records(
          cls, *, records: Iterable[PullRequestRecord], fork: Repository
      ) -> UpstreamPullRequests:
          """
          :param records: The upstream's open pull requests.
          :param fork: The fork whose branches to look for.
          :return: The ones whose head is a branch of *fork*.
          :raises MissingPullRequestFieldError: If a record omits its number or its head.
          """
          return cls(
              fork=fork,
              pull_request_by_branch=PullRequestHead.numbers_by_branch(
                  records=records, repository=fork
              ),
          )
```

## Place 38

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

## Place 39

`packages/github/src/basstler/github/repository_resources.py`

```python
  
  class ResourceWrite[ResourceType: ValidatedJSONModel](
      TypeBinding, RepositoryWrite, ABC
  ):
      """
      A change to one resource of a repository, bound to the model of the resource it
      changes.
      """
  
      @classproperty
      def resource_type(cls) -> type[ResourceType]:
          """
          The model of the resource this write changes.
          """
          return cls.bound_type_argument(generic_base=ResourceWrite)
  
  
  class SettingWrite[ResourceType: ValidatedJSONModel](ResourceWrite[ResourceType], ABC):
      """
      A change to one setting of a repository, which the user can make by hand where
      GitHub refuses it.
      """
  
      @property
      @abstractmethod
>     def manual_step(self) -> UserStep:
>         """
>         The same change, as the step the user takes when GitHub refuses the write.
>         """
  
```

## Place 40

`packages/plan/src/basstler/plan/model.py`

```python
          return {
              key: value for key, value in self.to_json().items() if value is not None
          }
  
  
  class ReferenceSource(
      ManifestEntry, HasGuidance, config=pydantic.ConfigDict(extra="forbid")
  ):
      """
      A page discussed while planning an item, to read while implementing it and compare
      the implementation with, written as a Citation Style Language (CSL) item.
  
      Only the CSL fields declared here are accepted, so every source is a valid CSL item.
      """
  
      citation_key: Annotated[str, pydantic.Field(alias="id")]
      """
      The key the page is cited by.
      """
  
      citation_type: Annotated[CitationType, pydantic.Field(alias="type")]
      """
      What kind of work the page is.
      """
  
>     title: str
      """
      What the page is, as its link reads.
      """
  
      web_url: Annotated[pydantic.HttpUrl, pydantic.Field(alias="URL")]
      """
      Where the page is.
      """
  
      relevance: Annotated[str | None, pydantic.Field(alias="note")] = None
      """
      What to look for in the page or compare with the implementation, ``None`` when the
      title says it.
      """
  
      @classproperty
      def guidance(cls) -> str:
          return (
              "Read each of the item's sources before planning the work, and compare the "
              "implementation with them before finishing; say in the pull request "
              "description where it differs and why."
          )
  
      @classmethod
      def is_readable(cls, *, content: Any) -> bool:
          """
          :param content: One entry of an item's ``sources``, as parsed.
          :return: Whether it is a CSL item :meth:`from_json` can read, every key spelled
              as CSL spells it.
          """
          return TypeAdapter(cls).validator.isinstance_python(content, by_name=False)
  
      @classmethod
      def read_list(cls, *, path: Path) -> list[ReferenceSource]:
          """
          :param path: A YAML file listing sources as an item's ``sources`` lists them.
          :raises pydantic.ValidationError: If the file lists anything but CSL items
              whose keys are spelled as CSL spells them.
          :return: The sources the file lists, in its order.
          """
          return TypeAdapter(list[cls]).validate_python(
              yaml.safe_load(TextFile(path=path).read()), by_name=False
          )
  
  
  class SetAside(Interface):
      """
      Why planned work is not worked on for now, which leaves it out of the ranking and
      offers no action on it.
      """
  
      label: str
      """
      Why the work is set aside, as its page shows it.
      """
```

## Place 41

`packages/stack/src/basstler/stack/model.py`

```python
      target_base: str
      """The base it must be retargeted at."""
  
  
  class ParentSituation(StrEnum):
      """Where a parent branch's commits are, which decides what its child builds on."""
  
      TRACKED = "tracked"
      """It is the upstream base, or a branch an open pull request on the board describes."""
  
      LANDED = "landed"
      """Its commits are in the upstream base."""
  
      IN_ANOTHER_BRANCH = "in-another-branch"
      """Its commits are in another branch of the stack, having merged there rather than
      upstream."""
  
      GONE = "gone"
      """Its commits are in nothing the stack can see, so no base follows from them."""
  
  
  @dataclass(frozen=True, kw_only=True)
  class EffectiveParent:
      """The branch a child has to build on now, and what became of the one it names."""
  
>     branch: str
      """The branch to build on, which is the named parent itself when nothing carries it."""
  
      situation: ParentSituation
      """What became of the named parent."""
  
  
  @dataclass(kw_only=True)
  class Stack:
      """The whole stack: configuration plus the branches derived from GitHub and git."""
  
      configuration: Configuration
      """The static configuration."""
  
      branches: list[StackBranch]
      """The derived stack nodes."""
  
      is_merged: Callable[[str], bool]
      """Maps any branch name - tracked by this stack or not - to whether it has landed
      upstream."""
  
      is_contained_by: Callable[[str, str], bool]
      """Maps a pair of branch names to whether the first's commits are in the second."""
  
      fork_refresh: ForkRefresh = ForkRefresh()
      """What refreshing the fork's references left out."""
  
      @classmethod
      def build(
          cls,
          *,
          configuration: Configuration,
          pull_requests: list[PullRequest],
          is_merged: Callable[[str], bool],
          is_contained_by: Callable[[str, str], bool],
          fork_refresh: ForkRefresh | None = None,
      ) -> Stack:
          """Assemble the stack from the pull request export and the two git facts it needs.
  
          :param configuration: The static configuration.
          :param pull_requests: The exported pull requests.
          :param is_merged: Maps a branch name to whether it has landed upstream; injected so
              the pure assembly logic can be tested without git.
          :param is_contained_by: Maps a pair of branch names to whether the first's commits
              are in the second, injected for the same reason.
          :param fork_refresh: What refreshing the fork's references left out, nothing when
              omitted.
          :return: The assembled stack.
          """
          return cls(
              configuration=configuration,
              branches=[
                  StackBranch.from_pull_request(
                      pull_request=pull_request,
                      configuration=configuration,
                      is_merged=is_merged,
```

## Place 42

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

## Place 43

`packages/plan/tests/plan/test_validation.py`

```python
      """
      items = [manifest_item("a", depends_on=["a"])]
      with pytest.raises(PlanValidationError) as error:
          PlanValidator(manifest=minimal_plan(items=items)).validate()
      assert error.value.problems == [DependencyCycle(cycle_identifiers=["a", "a"])]
  
  
  def test_validation_reports_a_cycle_from_its_earliest_listed_item():
      """
      Validation reports a cycle from its earliest listed item.
      """
      # The walk may enter the cycle anywhere; the report starts where the
      # manifest does, so it reads the same however the search ran.
      items = [
          manifest_item("a", depends_on=["c"]),
          manifest_item("b", depends_on=["a"]),
          manifest_item("c", depends_on=["b"]),
      ]
      with pytest.raises(PlanValidationError) as error:
          PlanValidator(manifest=minimal_plan(items=items)).validate()
      assert error.value.problems == [
          DependencyCycle(cycle_identifiers=["a", "c", "b", "a"])
      ]
  
  
> def test_validation_accepts_a_dependency_chain_without_a_cycle():
>     """
>     Validation accepts a dependency chain without a cycle.
>     """
>     items = [
>         manifest_item("a"),
>         manifest_item("b", depends_on=["a"]),
>         manifest_item("c", depends_on=["a", "b"]),
>     ]
>     PlanValidator(manifest=minimal_plan(items=items)).validate()  # must not raise
  
  
  # %% cross-plan references - validation
  
  
  def plan_depending_on(dependency_text: str) -> dict[str, Any]:
      """
      A one-item manifest whose single item depends on *dependency_text*.
  
      :param dependency_text: The one entry of that item's ``depends_on``.
      """
      return minimal_plan(
          items=[
              manifest_item("a", depends_on=[dependency_text]),
          ]
      )
  
  
  def test_validation_accepts_a_reference_into_another_plan():
      """
      Validation accepts a reference into another plan.
      """
      PlanValidator(
          manifest=plan_depending_on(foreign_reference(ForeignItemId.READY)),
          plan_directory=PlanDirectory(directory=DatasetLocation.PLANS),
      ).validate()
  
  
  def test_validation_rejects_an_unknown_plan():
      """
      Validation rejects an unknown plan.
      """
      with pytest.raises(PlanValidationError) as error:
          PlanValidator(
              manifest=plan_depending_on(
                  foreign_reference(ForeignItemId.READY, FixturePlanId.ABSENT)
              ),
              plan_directory=PlanDirectory(directory=DatasetLocation.PLANS),
          ).validate()
      assert error.value.problems == [
          UnknownDependencyPlan(
              item_identifier="a",
              dependency_identifier=foreign_reference(
                  ForeignItemId.READY, FixturePlanId.ABSENT
              ),
          )
```

## Place 44

`packages/rules/src/basstler/code_modification/exceptions.py`

```python
      """
  
      CONTENT = "holding the content the action names"
      """
      The tree holds the file with exactly the content the action names.
      """
  
  
  @dataclass(kw_only=True)
  class FileActionTargetError(DataclassException, LookupError):
      """
      Raised when the tree a file action is applied to does not hold its file as the action
      expects.
      """
  
      path: Path
      """
      The file the action changes, relative to the tree's root.
      """
  
      expectation: FileExpectation
      """
      What the action expected of the file.
      """
  
>     def error_message(self) -> str:
>         return f"{self.path.as_posix()} is not {self.expectation}"
  
      def suggest_correction(self) -> str:
          return (
              "Apply the action to the tree it was made for, or to the tree the action "
              "before it in its plan produced."
          )
  
  
  @dataclass(kw_only=True)
  class UnrewritableImportError(DataclassException, ValueError):
      """
      Raised when a relocation would have to rewrite an import whose rewrite changes the
      name the statement binds.
      """
  
      path: Path
      """
      The module holding the import, relative to the tree's root.
      """
  
      line: int
      """
      The line the import starts on, counted from one.
      """
  
      module: str
      """
      The dotted name of the moved module the statement imports.
      """
  
      def error_message(self) -> str:
          return (
              f"{self.path.as_posix()}:{self.line} imports {self.module} by its dotted "
              "name, which binds a name a moved module no longer has"
          )
  
      def suggest_correction(self) -> str:
          return (
              f"Import it as 'from <package> import <module>' or 'import {self.module} "
              "as <name>' before relocating it."
          )
  
```

## Place 45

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

## Place 46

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

## Place 47

`packages/rules/src/basstler/code_modification/exceptions.py`

```python
      """
  
      PRESENT = "present"
      """
      The tree holds the file.
      """
  
      ABSENT = "absent"
      """
      The tree holds no file at the path.
      """
  
      CONTENT = "holding the content the action names"
      """
      The tree holds the file with exactly the content the action names.
      """
  
  
  @dataclass(kw_only=True)
  class FileActionTargetError(DataclassException, LookupError):
      """
      Raised when the tree a file action is applied to does not hold its file as the action
      expects.
      """
  
>     path: Path
      """
      The file the action changes, relative to the tree's root.
      """
  
      expectation: FileExpectation
      """
      What the action expected of the file.
      """
  
      def error_message(self) -> str:
          return f"{self.path.as_posix()} is not {self.expectation}"
  
      def suggest_correction(self) -> str:
          return (
              "Apply the action to the tree it was made for, or to the tree the action "
              "before it in its plan produced."
          )
  
  
  @dataclass(kw_only=True)
  class UnrewritableImportError(DataclassException, ValueError):
      """
      Raised when a relocation would have to rewrite an import whose rewrite changes the
      name the statement binds.
      """
  
      path: Path
      """
      The module holding the import, relative to the tree's root.
      """
  
      line: int
      """
      The line the import starts on, counted from one.
      """
  
      module: str
      """
      The dotted name of the moved module the statement imports.
      """
  
      def error_message(self) -> str:
          return (
              f"{self.path.as_posix()}:{self.line} imports {self.module} by its dotted "
              "name, which binds a name a moved module no longer has"
          )
  
      def suggest_correction(self) -> str:
          return (
              f"Import it as 'from <package> import <module>' or 'import {self.module} "
              "as <name>' before relocating it."
          )
  
```

## Place 48

`packages/plan/src/basstler/plan/item_bootstrap/manifest_text.py`

```python
      lines: list[str]
      """
      The manifest, split into lines.
      """
  
      @classmethod
      def from_text(cls, *, manifest_text: str) -> ManifestText:
          """
          :param manifest_text: The manifest's raw text.
          :return: The manifest, split into lines.
          """
          return cls(lines=manifest_text.split("\n"))
  
      @property
      def text(self) -> str:
          """
          The manifest's raw text.
          """
          return "\n".join(self.lines)
  
      @property
      def items_node(self) -> yaml.Node | None:
          """
          What YAML reads the manifest's items from, ``None`` when it does not set them.
          """
>         return self.value_node(
              mapping=yaml.compose(self.text, Loader=yaml.SafeLoader),
              manifest_key=ManifestKey.ITEMS,
          )
  
      @staticmethod
      def value_node(
          *, mapping: yaml.Node, manifest_key: ManifestKey
      ) -> yaml.Node | None:
          """
          :param mapping: The mapping to look in.
          :param manifest_key: The key to look up.
          :return: What the mapping sets the key to, ``None`` when it does not set it.
          """
          return next(
              (value for key, value in mapping.value if key.value == manifest_key.key),
              None,
          )
  
      def item_block_bounds(self) -> list[tuple[int, int]]:
          """
          :return: The half-open line range of every item block, in manifest order; none
              when the items are not written one below the other.
          """
          items = self.items_node
          if self.lists_no_items(items=items) or items.flow_style:
              return []
          starts = [self.item_opening_line(item=item) for item in items.value]
          after_items = self.line_at(index=items.end_mark.index)
          if items.end_mark.index == len(self.text):
              after_items = len(self.lines)
          last_line = max(
              index
              for index in range(starts[-1], after_items)
              if self.lines[index].strip()
              and not ManifestLinePattern.TOP_LEVEL_KEY.matches(line=self.lines[index])
          )
          end_of_items = next(
              (
                  index
                  for index in range(last_line + 1, after_items)
                  if self.lines[index].strip()
              ),
              after_items,
          )
          return list(itertools.pairwise([*starts, end_of_items]))
  
      @staticmethod
      def lists_no_items(*, items: yaml.Node | None) -> bool:
          """
          :param items: What the manifest's items are read from.
          :return: Whether that is an empty list or nothing at all.
          """
          return not isinstance(items, yaml.SequenceNode) or not items.value
  
      def line_at(self, *, index: int) -> int:
```

## Place 49

`packages/stack/src/basstler/stack/model.py`

```python
  
      draft: bool
      """Whether the pull request is a draft (not yet approved for review)."""
  
      head_repository: str | None
      """The ``owner/name`` of the repository the head branch lives in, ``None`` once that
      repository is deleted."""
  
      labels: list[str] = field(default_factory=list)
      """Labels currently on the pull request."""
  
      check_state: CombinedCheckState = CombinedCheckState.NOT_REPORTED
      """The verdict over every check and commit status reported on the pull request's
      head."""
  
      upstream_pull_request: int | None = None
      """The number of the open upstream pull request opened from the head branch, ``None``
      while none is open."""
  
      session: str | None = None
      """URL of the Claude session working this pull request, parsed from the pull request body (None if none)."""
  
      title: str | None = None
      """The pull request's title, ``None`` when the export did not carry one."""
  
>     description: str | None = None
      """The pull request's description without the sections a pass writes,
      ``None`` when the export did not carry one."""
  
      upstream_link: str | None = None
      """The URL of the upstream pull request a pass linked in the pull request body,
      ``None`` while none is linked."""
  
      def skip_reason(self, *, fork: Repository) -> SkipReason | None:
          """:param fork: The fork the pass maintains.
          :return: Why the pass has to leave this pull request out, ``None`` when its head
              is a branch of *fork*."""
          if self.head_repository is None:
              return SkipReason.HEAD_REPOSITORY_DELETED
          if Repository.parse(text=self.head_repository) != fork:
              return SkipReason.HEAD_ON_ANOTHER_FORK
          return None
  
      @classmethod
      def read_board(cls, *, path: Path) -> list[PullRequest]:
          """Parse ``board.json`` into the list of fork pull requests.
  
          :param path: The board export file.
          :return: The exported pull requests.
          :raises BoardUnavailable: If *path* does not exist.
          """
          if not path.exists():
              raise BoardUnavailable(board=path)
          board = json.loads(TextFile(path=path).read())
          return [
              cls.from_board_entry(entry=entry) for entry in board[BoardKey.PULL_REQUESTS]
          ]
  
      @classmethod
      def from_board_entry(cls, *, entry: dict[str, Any]) -> PullRequest:
          """:param entry: One pull request as ``board.json`` holds it.
          :return: The pull request, its check state read back as its verdict."""
          pull_request = cls(**entry)
          return replace(
              pull_request, check_state=CombinedCheckState(pull_request.check_state)
          )
  
  
  @dataclass(frozen=True, kw_only=True)
  class StackBranch(Branch[Repository]):
      """A stack node derived from a fork pull request plus git state, named after the pull
      request's head."""
  
      parent: str
      """The parent branch (the pull request base)."""
  
      pull_request_number: int
      """The fork pull request number."""
  
      status: BranchStatus
      """Lifecycle status."""
```

## Place 50

`packages/notes/src/basstler/setup/session_checks.py`

```python
              )
          )
          if missing is None:
              return CheckResult(
                  status=CheckStatus.OK,
                  detail="the notes repository is the checkout's own, or this session "
                  "reaches it",
              )
          return CheckResult(
              status=CheckStatus.NEEDS_SETUP, detail=" ".join(missing.split())
          )
  
  
  @dataclass(frozen=True, kw_only=True)
  class GitIdentityCheck(SetupCheck):
      """
      A commit made in the clone is authored by the identity the notes record.
      """
  
      client: GitHubAttemptClient = field(default_factory=GitHubRestClient)
      """
      Asks GitHub whose credential the session holds.
      """
  
      @classproperty
>     def check_name(cls) -> SetupCheckName:
>         return SetupCheckName.GIT_IDENTITY
  
      @classproperty
      def precedence_note(cls) -> str:
          """
          Where to look for what sets an identity other than the recorded one.
          """
          if any(variable.read() for variable in GitAuthorVariable):
              return (
                  f"{'/'.join(GitAuthorVariable)} are set in this environment, which "
                  "outranks every git config file"
              )
          return "check user.name and user.email in git config --local and --global"
  
      def result(self, *, clone: InspectedClone) -> CheckResult:
          notes = clone.fetched_notes()
          if notes.serving_remote is None:
              return CheckResult(
                  status=CheckStatus.NEEDS_SETUP,
                  detail="not checked - the branch that would record it doesn't exist yet",
              )
          in_force = CommitAuthor.in_force(git=notes.branch.git)
          if in_force is None:
              return CheckResult(
                  status=CheckStatus.NEEDS_SETUP,
                  detail="git cannot determine an author identity here at all - commits "
                  "will fail until user.name and user.email are set",
              )
          return self.compare(in_force=in_force, notes=notes, clone=clone)
  
      def compare(
          self, *, in_force: CommitAuthor, notes: FetchedNotes, clone: InspectedClone
      ) -> CheckResult:
          """
          :param in_force: Who a commit made now is authored by.
          :param notes: The notes, which record who it should be.
          :param clone: The clone to check.
          :return: Whether they are the same.
          """
          path = GitIdentityRecord.from_session(
              project_root=clone.project_root, environment=os.environ, client=self.client
          ).path
          where = f"'{path}' on '{notes.branch.location.branch}'"
          configuration = notes.text_of(path=path)
          recorded = (
              None
              if configuration is None
              else CommitAuthor.from_configuration(
                  git=notes.branch.git, configuration=configuration
              )
          )
          if recorded is None:
              return CheckResult(
                  status=CheckStatus.NEEDS_SETUP,
                  detail=f"no complete {where} - commits here are authored as {in_force},"
```

## Place 51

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

## Place 52

`packages/plan/src/basstler/plan/item_bootstrap/exceptions.py`

```python
      def error_message(self) -> str:
          return CredentialRedaction.from_environment().redacted(
              text=f"branch {self.branch!r} already exists on {self.remote!r} - it is already "
              "being worked, and republishing it would discard those commits"
          )
  
      def suggest_correction(self) -> str:
          return (
              "Pass --pull-request-number if its pull request already exists, or choose a "
              "branch name that is not taken."
          )
  
  
  @dataclass(kw_only=True)
  class PullRequestDetailsMissingError(BootstrapError):
      """
      Raised when opening the work must create a pull request but was given nothing to
      create it from.
      """
  
      @classproperty
      def exit_code(cls) -> PlanItemBootstrapExitCode:
          """:return: The status this kind of error ends a command with."""
          return PlanItemBootstrapExitCode.PULL_REQUEST_DETAILS_MISSING
  
>     item_identifier: str
      """
      The item whose work was being opened.
      """
  
      def error_message(self) -> str:
          return (
              f"opening {self.item_identifier!r} has to create a pull request, but was "
              "given neither a title nor a body to create one from"
          )
  
      def suggest_correction(self) -> str:
          return (
              "Pass --pull-request-number for one you already created - which keeps your "
              "identity on it - or --pull-request-title and --pull-request-body."
          )
  
  
  @dataclass(kw_only=True)
  class PullRequestRefusedError(BootstrapError):
      """
      Raised when the remote declines to create the pull request.
      """
  
      @classproperty
      def exit_code(cls) -> PlanItemBootstrapExitCode:
          """:return: The status this kind of error ends a command with."""
          return PlanItemBootstrapExitCode.PULL_REQUEST_REFUSED
  
      detail: str
      """
      What the remote said.
      """
  
      def error_message(self) -> str:
          return f"the remote refused to create the pull request: {self.detail}"
  
      def suggest_correction(self) -> str:
          return (
              "The branch is published, so create the pull request yourself and re-run "
              "with --pull-request-number."
          )
  
  
  @dataclass(kw_only=True)
  class PullRequestUnconfirmedError(BootstrapError):
      """
      Raised when the remote does not answer the creation of the pull request, so it may
      or may not exist.
      """
  
      @classproperty
      def exit_code(cls) -> PlanItemBootstrapExitCode:
          """:return: The status this kind of error ends a command with."""
          return PlanItemBootstrapExitCode.PULL_REQUEST_UNCONFIRMED
  
```

## Place 53

`packages/stack/src/basstler/maintenance/default_branch_sync.py`

```python
      outcome: BaseOutcome
      """
      What became of this clone's copy of the base.
      """
  
      base_branch: str = ""
      """
      The branch caught up, as the upstream names it.
      """
  
      upstream: str = ""
      """
      The upstream, as ``owner/name``.
      """
  
      reason: str = ""
      """
      Why nothing was synced, in the words the resolution refused with.
      """
  
      commits_behind: int = 0
      """
      How many commits this clone's base was behind the upstream.
      """
  
>     fork_remote: str = ""
      """
      The remote the fork's copy was published to.
      """
  
      fork_fast_forward: FastForwardOutcome | None = None
      """
      What became of the fork's copy, absent when it was not attempted.
      """
  
      checked_out_branch: str = ""
      """
      The branch the session is on, empty when it is the base or no branch at all.
      """
  
      checked_out_branch_fast_forwarded: int = 0
      """
      How many commits the checked-out branch was fast-forwarded onto the base.
      """
  
      checked_out_branch_behind: int = 0
      """
      How many commits the checked-out branch is still behind the base.
      """
  
      dropped_tracking_reference: str = ""
      """
      The tracking ref of the fast-forwarded branch that was deleted because the fork has
      no such branch, empty when none was.
      """
  
      @property
      def outcome_line(self) -> str:
          """
          :return: The first line of the report, saying what became of the base.
          """
          match self.outcome:
              case BaseOutcome.NOT_SYNCED:
                  return f"not synced - {self.reason}"
              case BaseOutcome.UPSTREAM_UNREACHABLE:
                  return f"'{self.base_branch}' left as it is - {self.upstream} is unreachable"
              case BaseOutcome.DIVERGED:
                  return (
                      f"'{self.base_branch}' has commits {self.upstream} does not - "
                      f"left as it is, nothing force-pushed"
                  )
              case BaseOutcome.LOCAL_UPDATE_REFUSED:
                  return (
                      f"'{self.base_branch}' is behind {self.upstream} but is checked out "
                      f"with changes git will not overwrite - left as it is"
                  )
              case BaseOutcome.CURRENT:
                  return f"'{self.base_branch}' already matches {self.upstream}"
              case BaseOutcome.FAST_FORWARDED:
                  return (
                      f"'{self.base_branch}' fast-forwarded {self.commits_behind} "
```

## Place 54

`packages/plan/src/basstler/plan/exceptions.py`

```python
  class UnknownDependency(ValidationProblem):
      """
      An item's ``depends_on`` names an id that doesn't resolve to another item.
      """
  
      item_identifier: str
      """
      The offending item's effective id.
      """
  
      dependency_identifier: str
      """
      The unresolvable id named in ``depends_on``.
      """
  
      def error_message(self) -> str:
          return f"item {self.item_identifier!r} depends_on unknown id {self.dependency_identifier!r}"
  
  
  @dataclass(kw_only=True)
  class UnknownDependencyPlan(ValidationProblem):
      """
      An item's ``depends_on`` names a plan that isn't in the plans directory.
      """
  
>     item_identifier: str
      """
      The offending item's effective id.
      """
  
      dependency_identifier: str
      """
      The whole reference, as the manifest wrote it.
      """
  
      def error_message(self) -> str:
          return f"item {self.item_identifier!r} depends_on {self.dependency_identifier!r}, whose plan is not in the plans directory"
  
  
  @dataclass(kw_only=True)
  class SelfPlanReference(ValidationProblem):
      """
      An item's ``depends_on`` qualifies an id with this plan's own id.
  
      The bare id already names that item, so admitting the qualified form would give one
      edge two spellings.
      """
  
      item_identifier: str
      """
      The offending item's effective id.
      """
  
      dependency_identifier: str
      """
      The whole reference, as the manifest wrote it.
      """
  
      def error_message(self) -> str:
          return f"item {self.item_identifier!r} depends_on {self.dependency_identifier!r}, which is this plan - name it by its bare id"
  
  
  @dataclass(kw_only=True)
  class ItemDependsOnOwnPlan(ValidationProblem):
      """
      An item's ``depends_on`` names every item of the plan holding it.
      """
  
      item_identifier: str
      """
      The offending item's effective id.
      """
  
      dependency_identifier: str
      """
      The whole reference, as the manifest wrote it.
      """
  
      def error_message(self) -> str:
          return f"item {self.item_identifier!r} depends_on {self.dependency_identifier!r}, which is the plan holding it - an item can depend on every item of another plan only"
  
```

## Place 55

`packages/stack/src/basstler/stack/model.py`

```python
  
  @dataclass(frozen=True, kw_only=True)
  class StackBranch(Branch[Repository]):
      """A stack node derived from a fork pull request plus git state, named after the pull
      request's head."""
  
      parent: str
      """The parent branch (the pull request base)."""
  
      pull_request_number: int
      """The fork pull request number."""
  
      status: BranchStatus
      """Lifecycle status."""
  
      strategy: IntegrationStrategy
      """Integration strategy onto the parent."""
  
      labels: list[str]
      """Labels carried by the pull request."""
  
      skipped_pull_request: SkippedPullRequest | None
      """The pull request in its role as one the pass leaves out, ``None`` when the branch
      is on the fork."""
  
>     check_state: CombinedCheckState = CombinedCheckState.NOT_REPORTED
      """The verdict over the checks reported on the pull request head."""
  
      upstream_pull_request: int | None = None
      """The open upstream pull request opened from this branch, if any."""
  
      session: str | None = None
      """URL of the Claude session working this pull request, if any."""
  
      title: str | None = None
      """The pull request's title, if known."""
  
      description: str | None = None
      """The pull request's description without the sections a pass writes, if known."""
  
      @property
      def owner_address(self) -> str:
          """:return: The session link to address a comment to, or a note that the
          description names none."""
          if self.session:
              return f"\n\n{self.session}"
          return "\n\nThis pull request's description names no session to address."
  
      upstream_link: str | None = None
      """The URL of the upstream pull request linked on the pull request, if any."""
  
      @property
      def checks_failed(self) -> bool:
          """:return: Whether the checks on the pull request head have failed."""
          return self.check_state.failed
  
      @classmethod
      def from_pull_request(
          cls,
          *,
          pull_request: PullRequest,
          configuration: Configuration,
          is_merged: Callable[[str], bool],
      ) -> StackBranch:
          """:param pull_request: The exported pull request the node names.
          :param configuration: The static configuration naming the labels.
          :param is_merged: Maps a branch name to whether it has landed upstream.
          :return: The stack node the pull request describes."""
          skip_reason = pull_request.skip_reason(fork=configuration.fork_repository)
          return cls(
              repository=configuration.fork_repository,
              name=pull_request.head,
              parent=pull_request.base,
              pull_request_number=pull_request.number,
              status=BranchStatus.derive(
                  draft=pull_request.draft,
                  merged=is_merged(pull_request.head),
                  in_review=pull_request.upstream_pull_request is not None,
              ),
              strategy=(
                  IntegrationStrategy.REBASE
```

## Place 56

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

## Place 57

`packages/notes/src/basstler/document_references.py`

```python
  class ShippedModules:
      """
      Every module and subpackage of the installed package, named below the package.
      """
  
      modules: frozenset[str]
      """
      Every module's dotted name, e.g. ``"plan.manifest_tools"``.
      """
  
      major_version: int
      """
      The major release these modules belong to.
      """
  
      @classmethod
      @cache
      def installed(cls) -> ShippedModules:
          """:return: The modules and major release of the package this runs from."""
          return cls(
              modules=frozenset(module.name for module in package_modules()),
              major_version=int(version(Distribution.NOTES).partition(".")[0]),
          )
  
      @property
>     def subpackages(self) -> frozenset[str]:
>         """
>         Every package that holds a module, by its dotted name.
>         """
>         return frozenset(
>             ".".join(parts[:end])
>             for parts in (module.split(".") for module in self.modules)
>             for end in range(1, len(parts))
>         )
  
      def ships(self, *, cited: str) -> bool:
          """
          :param cited: A dotted name below the package, its classes already removed.
          :return: Whether it is a module or subpackage, or a function of a module.
          """
          parent = cited.rpartition(".")[0]
          return (
              cited in self.modules or cited in self.subpackages or parent in self.modules
          )
  
      def replacement_for(self, *, cited: str) -> str | None:
          """
          :param cited: A dotted name below the package that :meth:`ships` refuses.
          :return: The import path of the one module it moved to - the same name with its
              dots and underscores swapped, or else the only module of the same last
              name - or ``None`` when there is no such module.
          """
          flattened = cited.replace(".", "_")
          renamed = [
              module for module in self.modules if module.replace(".", "_") == flattened
          ]
          last_name = cited.rpartition(".")[2]
          same_last_name = [
              module for module in self.modules if module.rpartition(".")[2] == last_name
          ]
          moved_to = renamed or same_last_name
          if len(moved_to) != 1:
              return None
          return f"{PACKAGE_NAME}.{moved_to[0]}"
  
  
  # %% reading a document
  
  
  @dataclass(frozen=True, kw_only=True)
  class CitedNames:
      """
      The package's modules and the slash commands one document cites.
      """
  
      modules: frozenset[str]
      """
      Every cited module's dotted name below the package, without any class or method
      named after it.
      """
  
```

## Place 58

`packages/plan/src/basstler/plan/exceptions.py`

```python
      """
  
      dependency_identifier: str
      """
      The whole reference, as the manifest wrote it.
      """
  
      def error_message(self) -> str:
          return f"item {self.item_identifier!r} depends_on {self.dependency_identifier!r}, whose plan is not in the plans directory"
  
  
  @dataclass(kw_only=True)
  class SelfPlanReference(ValidationProblem):
      """
      An item's ``depends_on`` qualifies an id with this plan's own id.
  
      The bare id already names that item, so admitting the qualified form would give one
      edge two spellings.
      """
  
      item_identifier: str
      """
      The offending item's effective id.
      """
  
>     dependency_identifier: str
      """
      The whole reference, as the manifest wrote it.
      """
  
      def error_message(self) -> str:
          return f"item {self.item_identifier!r} depends_on {self.dependency_identifier!r}, which is this plan - name it by its bare id"
  
  
  @dataclass(kw_only=True)
  class ItemDependsOnOwnPlan(ValidationProblem):
      """
      An item's ``depends_on`` names every item of the plan holding it.
      """
  
      item_identifier: str
      """
      The offending item's effective id.
      """
  
      dependency_identifier: str
      """
      The whole reference, as the manifest wrote it.
      """
  
      def error_message(self) -> str:
          return f"item {self.item_identifier!r} depends_on {self.dependency_identifier!r}, which is the plan holding it - an item can depend on every item of another plan only"
  
  
  @dataclass(kw_only=True)
  class MalformedExperiment(ValidationProblem, SpecificityRule, ABC):
      """
      A plan's or an item's ``experiment`` does not list the questions it answers; each
      subclass is one way it fails to.
      """
  
      value: Any
      """
      Whatever ``experiment`` actually held.
      """
  
      item_identifier: str | None
      """
      The offending item's effective id, or ``None`` when the plan itself holds it.
      """
  
      @classmethod
      def from_experiment(
          cls, *, experiment: Any, item_identifier: str | None
      ) -> MalformedExperiment | None:
          """
          :param experiment: The value a manifest gives ``experiment``.
          :param item_identifier: The item holding it, or ``None`` for the plan.
          :return: What is wrong with the value, or ``None`` when it lists its questions.
          """
          problem = cls.most_applicable(experiment=experiment)
```

## Place 59

`packages/stack/src/basstler/maintenance/session_start_steps.py`

```python
  from basstler.maintenance.default_branch_sync import DefaultBranchSync
  from basstler.playbook.session_start import (
      SessionStartPhase,
      SessionStartStep,
      StepReport,
  )
  
  # %% the step
  
  
  @dataclass(frozen=True)
  class DefaultBranchCatchUp(SessionStartStep):
      """
      Fast-forwards the default branch every session starts from, and the fork's copy of
      it, to the upstream.
      """
  
      @classproperty
      def phase(cls) -> SessionStartPhase:
          return SessionStartPhase.UPDATE
  
      @classproperty
      def summary_label(cls) -> str:
          return "default branch"
  
>     def run(self, project_root: Path) -> StepReport:
>         report = DefaultBranchSync.catch_up_checkout(
              project_root, ReaderWithoutCredential.client_from_environment_or_this()
          )
          outcome, *rows = report.render().splitlines()
          return StepReport(outcome, tuple(row.strip() for row in rows))
  
```

## Place 60

`packages/github/src/basstler/github/file_proposal.py`

```python
      """
  
      branch: Annotated[Branch[Repository], Field(alias="ref"), BranchFullReference()]
      """
      The branch the reference names.
      """
  
  
  class ExistingBranch(BranchReference):
      """
      A branch of a repository, as the git references API returns it.
      """
  
      target: Annotated[GitObject, Field(alias="object")]
      """
      The commit the branch points at.
      """
  
  
  @dataclass(frozen=True, kw_only=True)
  class BranchReferenceRead(RepositoryRead[ExistingBranch]):
      """
      Reads where one branch of a repository points.
      """
  
>     branch: Branch[Repository]
      """
      The branch.
      """
  
      @property
      def path(self) -> str:
          return self.repository.branch_reference_path(branch=self.branch)
  
  
  class NewBranch(RepositoryWrite, BranchReference):
      """
      A branch that does not exist yet, starting at one commit.
      """
  
      start_commit: Annotated[str, Field(alias="sha")]
      """
      The hash of the commit the branch starts at.
      """
  
      @classproperty
      def method(cls) -> HttpMethod:
          return HttpMethod.POST
  
      @property
      def path(self) -> str:
          return self.repository.git_references_path
  
  
  # %% proposing the file
  
  
  @dataclass(frozen=True, kw_only=True)
  class ProposalOutcome:
      """
      What proposing a file came to.
      """
  
      pull_request: PullRequestPage | None = None
      """
      The pull request proposing the file, ``None`` when none could be opened.
      """
  
      opened_now: bool = False
      """
      Whether this proposal opened it, rather than finding it open.
      """
  
      failure: GitHubCallFailed | None = None
      """
      Why no pull request could be opened, ``None`` otherwise.
      """
  
      form_url: str = ""
      """
      GitHub's form opening the pull request with everything filled in, when the branch
```

## Place 61

`packages/rules/src/basstler/code_modification/subclass_names.py`

```python
      )
      """
      The directories whose packages are read whether or not they are installed.
      """
  
      names_by_module: dict[str, frozenset[str]] = field(default_factory=dict)
      """
      The names found so far in each module imported from, by its absolute name.
      """
  
      def names_in(self, *, module: libcst.Module) -> frozenset[str]:
          """
          :return: The names *module* binds to a subclass of :attr:`base_class`.
          """
          names: set[str] = set()
          for statement in BodySyntax(body=module).statements:
              if isinstance(statement, libcst.ImportFrom):
                  names |= self.imported_names(statement=statement)
              if isinstance(statement, libcst.ClassDef) and any(
                  get_full_name_for_node(base.value) in {self.base_class.__name__, *names}
                  for base in statement.bases
              ):
                  names.add(statement.name.value)
          return frozenset(names)
  
>     def imported_names(self, *, statement: libcst.ImportFrom) -> set[str]:
>         """
>         :return: The names *statement* binds to a subclass of :attr:`base_class`; none
>             for a relative or star import.
>         """
>         if (
>             statement.relative
>             or statement.module is None
>             or isinstance(statement.names, libcst.ImportStar)
>         ):
>             return set()
>         exported = self.names_in_module(
>             dotted_name=get_full_name_for_node(statement.module)
>         )
>         return {
>             alias.evaluated_alias or alias.evaluated_name
>             for alias in statement.names
>             if alias.evaluated_name in exported
>         }
  
      def names_in_module(self, *, dotted_name: str) -> frozenset[str]:
          """
          :param dotted_name: The absolute name of a module.
          :return: The names it binds to a subclass of :attr:`base_class`; none where its
              source is not found, or is still being read in an import cycle.
          """
          if dotted_name not in self.names_by_module:
              self.names_by_module[dotted_name] = frozenset()
              source_file = ImportableSourceFile.from_module(
                  dotted_name=dotted_name, source_directories=self.source_directories
              )
              if source_file is not None:
                  self.names_by_module[dotted_name] = self.names_in(
                      module=source_file.parse()
                  )
          return self.names_by_module[dotted_name]
  
```

## Place 62

`packages/hub/src/basstler/plan_site/exceptions.py`

```python
      def suggest_correction(self) -> str:
          """
          :return: Unlike :meth:`ExternalCallFailed.suggest_correction`, the fix for
              :attr:`refusal`, every fix when git names none, and reaching GitHub over SSH.
          """
          refusals = [self.refusal] if self.refusal else list(PushRefusal)
          fixes = " or ".join(f"`{refusal.fix}`" for refusal in refusals)
          ssh_url = self.notes_repository.clone_url_under(root=GitHubAddress.SSH)
          return CredentialRedaction.from_environment().redacted(
              text=f"run {fixes}, or reach GitHub over SSH: point the notes remote "
              f"'{self.notes_remote}' at {ssh_url}, and publication pushes every "
              "repository over SSH"
          )
  
  
  # %% reading the hub file
  
  
  @dataclass(kw_only=True)
  class RegistryUnreadableError(DataclassException):
      """
      Raised when the registry's notes branch cannot be fetched, so the site cannot know
      which repositories to publish.
      """
  
>     registry: Repository
      """
      The repository whose notes hold the hub file.
      """
  
      notes_branch: str
      """
      The branch the hub file was looked for on.
      """
  
      private_repository_correction: str
      """
      How the build comes to read the registry should it be private, as a clause of the
      correction.
      """
  
      def error_message(self) -> str:
          return f"cannot fetch {self.notes_branch} from the registry {self.registry}"
  
      def suggest_correction(self) -> str:
          return (
              f"Check that {self.registry} exists, that it has a {self.notes_branch} "
              "branch, and that the build's credential can read it: "
              f"{self.private_repository_correction}."
          )
  
  
  @dataclass(kw_only=True)
  class NoRegistryNamed(DataclassException, LookupError):
      """
      Raised when a command is given no registry and the checkout it runs in names none.
      """
  
      working_directory: Path
      """
      The directory the command ran in.
      """
  
      def error_message(self) -> str:
          return f"the notes of the checkout at {self.working_directory} name no registry"
  
      def suggest_correction(self) -> str:
          return "name the registry with --registry <owner>/<repository>"
  
  
  @dataclass(kw_only=True)
  class MissingHubFileKeyError(DataclassException, KeyError):
      """
      Raised when a hub file lacks a key it cannot be read without.
      """
  
      hub_path: PurePath
      """
      The hub file, relative to the notes branch's root.
      """
  
```

## Place 63

`packages/github/src/basstler/github/release_version.py`

```python
  
      def output_lines(self) -> str:
          """:return: The release as ``<key>=<value>`` lines for ``$GITHUB_OUTPUT``."""
          return f"{ReleaseOutputKey.TAG}={self.version.tag}"
  
  
  @dataclass(frozen=True)
  class Release:
      """
      One checkout, the commit checked out in it, and the releases before it.
      """
  
      checkout: Path
      """
      The root of the checkout.
      """
  
      @classproperty
      def first(cls) -> ReleaseVersion:
          """:return: The version a repository with no release yet releases."""
          return ReleaseVersion(0, 1, 0)
  
      @property
      def git(self) -> GitCommandRunner:
          """:return: A runner for git in the checkout."""
>         return GitCommandRunner.with_network_timeout(self.checkout)
  
      @staticmethod
      def released(tags: str) -> list[ReleaseVersion]:
          """
          :param tags: Tag names, one per line.
          :return: The versions those that are release tags release.
          """
          versions = (ReleaseVersion.from_tag(tag) for tag in tags.splitlines())
          return [version for version in versions if version]
  
      def latest_release(self) -> ReleaseVersion | None:
          """
          :return: The highest version whose tag the checked-out commit contains, or
              ``None`` before the first release.
          """
          tags = self.git.run("tag", GitOption.MERGED, "HEAD", GitOption.LIST)
          return max(self.released(tags), default=None)
  
      def is_released(self) -> bool:
          """
          :return: Whether a release tag already contains the checked-out commit, as when
              a later merge's run has released it, or this run is run again.
          """
          return bool(
              self.released(
                  self.git.run("tag", GitOption.CONTAINS, "HEAD", GitOption.LIST)
              )
          )
  
      def changed_since(self, release: ReleaseVersion) -> bool:
          """
          :param release: A released version.
          :return: Whether the checked-out commit differs from that release.
          """
          return not self.git.attempt(
              "diff", GitOption.QUIET, release.tag, "HEAD"
          ).succeeded
  
      def unreleased_commits(self) -> tuple[str, ...]:
          """
          :return: The commits on the first-parent line since the latest release, oldest
              first: one merge commit per merged pull request, plus any direct push.
          """
          latest = self.latest_release()
          revisions = f"{latest.tag}..HEAD" if latest else "HEAD"
          listed = self.git.run(
              "rev-list", GitOption.FIRST_PARENT, GitOption.REVERSE, revisions
          )
          return tuple(listed.splitlines())
  
      def plan(self, merged: tuple[MergedPullRequest, ...]) -> PlannedRelease | None:
          """
          Decide the release of everything since the latest one: the latest release with
          the most significant part any merged pull request's labels ask for, else its
          patch, incremented.
```

## Place 64

`packages/hub/src/basstler/plan_site/site_read.py`

```python
          :param read: GitHub's answer to reading the site repository, which failed.
          :param access: How this session reaches the site repository, and what it runs
              then.
          :param in_cloud_session: Whether this runs in a Claude Code cloud session.
          :return: The fix for why the read failed.
          """
          refusal = read.failure
          if isinstance(refusal, (GitHubCredentialRejected, GitHubRepositoryMoved)):
              return RefusalCorrectionFix(
                  refusal=refusal, retry_command=access.retry_command
              )
          if isinstance(refusal, GitHubUnreachableError) or read.is_server_error:
              return GitHubOutageFix(waits=read.waits, retry_command=access.retry_command)
          if SessionProxyAnswer.REPOSITORY_NOT_ATTACHED in refusal.detail:
              return RepositoryAttachmentFix(access=access)
          return CredentialAccessFix(access=access, in_cloud_session=in_cloud_session)
  
  
  @dataclass(frozen=True, kw_only=True)
  class RepositoryAttachmentFix(SiteReadFix):
      """
      A cloud session's proxy refused the read in GitHub's place: the repository is not
      attached to the session.
      """
  
>     access: SiteAccess
      """
      How the session attaches the site repository, and what it runs then.
      """
  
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
  
      def describe(self) -> str:
          return (
              f"GitHub refuses this session's credential, as it does for a private "
              f"repository its account cannot read, an organization that requires SSO, "
              f"or a repository the Claude GitHub App is not installed on. "
              f"{self.access.remedy(in_cloud_session=self.in_cloud_session)}"
          )
  
  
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
```

## Place 65

`packages/hub/src/basstler/plan_site/exceptions.py`

```python
  from basstler.exit_codes import CommandFailure, StackExitCode
  from basstler.git.commands import GitCommandFailed, GitCommandResult
  from basstler.github.credential import GitHubCommand
  from basstler.github.exceptions import GitHubCallFailed
  from basstler.github.repository import GitHubAddress, Repository
  
  if TYPE_CHECKING:
      from basstler.plan_site.hub import HubFileKey
      from basstler.plan_site.site_read import SiteReadFix
  
  # %% publishing the site
  
  
  @dataclass(kw_only=True)
  class NotesRepositoryUnresolvedError(DataclassException, LookupError):
      """
      Raised when the notes remote names no GitHub repository, so there is nothing to
      publish the site for.
      """
  
      notes_remote: str
      """
      The notes remote as configured.
      """
  
>     def error_message(self) -> str:
>         return CredentialRedaction.from_environment().redacted(
>             text=f"the notes remote '{self.notes_remote}' names no GitHub repository"
>         )
  
      def suggest_correction(self) -> str:
          return (
              "point the notes remote at a GitHub repository with /setup-personal-notes"
          )
  
  
  @dataclass(kw_only=True)
  class SiteRepositoryUnreachableError(CommandFailure, DataclassException):
      """
      Raised when GitHub refuses to show the site repository, so whether it exists, and
      whether creating it would help, is not known.
      """
  
      @classproperty
      def exit_code(cls) -> StackExitCode:
          """:return: The status this kind of error ends a command with."""
          return StackExitCode.GITHUB_REQUEST_FAILED
  
      site_repository: Repository
      """
      The repository that builds and serves the plan site.
      """
      refusal: GitHubCallFailed
      """
      Why GitHub would not show it.
      """
      fix: SiteReadFix
      """
      What makes it readable again, chosen by why it could not be read.
      """
  
      def error_message(self) -> str:
          return (
              f"cannot read the site repository {self.site_repository.full_name}, "
              f"so whether it exists is not known: {self.refusal.error_message()}"
          )
  
      def suggest_correction(self) -> str:
          return f"Do not create it again: it may exist. {self.fix.describe()}"
  
  
  class PushRefusal(StrEnum):
      """
      Why GitHub refused a push, each member's value the text git reports it with.
      """
  
      NO_CREDENTIAL = "could not read Username"
      """
      Git has no credential to push to GitHub over HTTPS.
      """
  
```

## Place 66

`packages/plan/src/basstler/plan/size_limits.py`

```python
              if not self.item_is_changed(item=item)
              for violation in self.item_violations(item=item)
          ]
  
  
  @dataclass(frozen=True, kw_only=True)
  class ProgressNotes(MeasuredDocument):
      """
      A pull request's progress notes.
      """
  
      text: str
      """
      The notes as written.
      """
  
      @classmethod
      def from_file(cls, *, path: Path) -> ProgressNotes:
          """
          :param path: A file holding a pull request's progress notes.
          :return: The notes it holds.
          """
          return cls(text=TextFile(path=path).read())
  
      @property
>     def limited_document(self) -> LimitedDocument:
>         return LimitedDocument.PROGRESS_NOTES
  
      def violations(self) -> list[Violation]:
          return DocumentMeasure.PROGRESS_LENGTH.violations(
              location=WholePartLocation(part=DocumentPart.PROGRESS_NOTES),
              measured=len(self.text.strip()),
          )
  
  
  # %% staging a plan
  
  
  class StagedPlan(StrEnum):
      """
      What staging a plan's files left at their destination.
      """
  
      SAVED = "saved"
      """
      The pruned manifest and the roadmap were written.
      """
  
      REMOVED = "removed"
      """
      No item was left, so the plan's directory was deleted.
      """
  
  
  @dataclass(frozen=True, kw_only=True)
  class PlanFiles:
      """
      A plan's manifest and roadmap.
      """
  
      manifest: Path
      """
      The plan's ``plan.yaml``.
      """
  
      roadmap: Path
      """
      The plan's ``roadmap.md``.
      """
  
      def stage(self, *, destination: PlanFiles) -> StagedPlan:
          """
          Write the plan, without its landed items, to *destination*, or delete its directory
          when no item is left; an item already saved unchanged, and a plan taking too much of an
          item's brief, are warned about rather than refused.
  
          :param destination: Where the plan is saved; both files share one directory.
          :raises DocumentOverLimitError: If the pruned plan breaks a limit, other than
              in an unchanged item.
          :raises NewPlanWithoutItemsError: If the plan has no items and was never saved.
          :return: Which of the two happened.
```

## Place 67

`packages/core/src/basstler/affected_tests.py`

```python
  from basstler.standard_streams import StandardStreamHandler
  from basstler.suite_reads import DeclaredReads, ReadTracer, RecordSuffix, SuiteRecord
  
  logger = StandardStreamHandler.logger_for(module_name=__name__)
  """
  This module's logger, which prints the command's answer.
  """
  
  # %% the selection
  
  
  class ProseSuffix(StrEnum):
      """
      The suffixes of files no test runs differently on Windows.
      """
  
      MARKDOWN = ".md"
  
  
  @dataclass(frozen=True, kw_only=True)
  class AffectedDistributions:
      """
      The distributions whose tests a set of changed files can make pass or fail.
      """
  
>     workspace: Workspace
      """
      The workspace the files belong to.
      """
  
      @cached_property
      def directories(self) -> dict[Distribution, Path]:
          """
          Each distribution's directory, relative to the workspace's root.
          """
          return {
              distribution: directory.relative_to(self.workspace.root)
              for distribution, directory in (
                  self.workspace.distribution_directories.items()
              )
          }
  
      def find_affected_directories(
          self, *, paths: Iterable[PurePosixPath]
      ) -> list[Path]:
          """
          :param paths: The changed files, relative to the workspace's root.
          :return: The directory of each distribution whose tests they can affect, in
              name order.
          """
          affected = {
              distribution
              for path in paths
              for distribution in self.find_affected_distributions(path=path)
          }
          return [
              directory
              for distribution, directory in self.directories.items()
              if distribution in affected
          ]
  
      def find_affected_distributions(self, *, path: PurePosixPath) -> set[Distribution]:
          """
          :param path: A changed file, relative to the workspace's root.
          :return: A distribution's own when it changes only its tests, that distribution
              and every one depending on it when it changes its code, none for prose
              outside the distributions and the shared test helpers, and every
              distribution for anything else, which the tests of most of them read.
          """
          owner = next(
              (
                  distribution
                  for distribution, directory in self.directories.items()
                  if path.is_relative_to(directory.as_posix())
              ),
              None,
          )
          if owner is None:
              shared = path.is_relative_to(WorkspaceLocation.TEST_SUPPORT.as_posix())
              if path.suffix == ProseSuffix.MARKDOWN and not shared:
                  return set()
```

## Place 68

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

## Place 69

`packages/hub/src/basstler/plan_site/hub_page.py`

```python
              repositories=self.site.repositories,
              stylesheet_url=self.stylesheet_url,
              ranking_panel=self.ranking_panel,
              ranking_script_template=SiteTemplate.RANKING_SCRIPT.name,
              copy_command_script_template=SiteTemplate.COPY_COMMAND_SCRIPT.name,
          )
  
  
  @dataclass(kw_only=True)
  class RepositoryIndexPage(LiveProgressPage):
      """
      One repository's index on the site: a card per published plan, and a banner naming
      every plan the build left out.
      """
  
      repository: RepositorySummary
      """
      The repository whose plans the page lists.
      """
  
      hub_url: str
      """
      The hub's address, linked back up to.
      """
  
>     stylesheet_url: str
      """
      The address of the site's :class:`SiteStylesheet`.
      """
  
      @classproperty
      def template(cls) -> str:
          return SiteTemplate.REPOSITORY_INDEX.name
  
      def render(self) -> str:
          """
          :return: The rendered HTML page.
          """
          return self.render_template(
              repository=self.repository,
              hub_url=self.hub_url,
              stylesheet_url=self.stylesheet_url,
          )
  
```

## Place 70

`packages/core/src/basstler/affected_tests.py`

```python
                  call.words,
                  cwd=self.directory,
                  env=variables,
                  stdout=printed,
                  stderr=subprocess.STDOUT,
              ) as program,
          ):
              while program.poll() is None and not self.leaving.wait(
                  timeout=self.seconds_between_looks
              ):
                  continue
              program.kill()
              program.wait()
              printed.seek(0)
              # A Windows console's encoding lacks the characters progress bars use.
              output = printed.read().encode("ascii", errors="replace").decode("ascii")
          return SuiteInstallation(succeeded=program.returncode == 0, output=output)
  
  
  @dataclass(frozen=True, kw_only=True)
  class SuiteRun:
      """
      A run of every suite of a workspace, each in its distribution's own environment.
      """
  
>     workspace: Workspace
      """
      The workspace whose suites run.
      """
  
      resolution: Resolution = Resolution.LOCKED
      """
      The versions each environment installs.
      """
  
      python_version: str | None = None
      """
      The Python each environment is made with, as ``uv`` requests one; ``uv``'s choice
      when none.
      """
  
      browser_system_dependencies: bool = False
      """
      Whether the browser's install also installs the system packages it needs, which
      takes administrator rights.
      """
  
      pytest_arguments: tuple[str, ...] = ()
      """
      What every suite's pytest is called with after the suite's directory.
      """
  
      @cached_property
      def suites(self) -> tuple[PytestSuite, ...]:
          """
          Each distribution's tests, then the shared helpers' own tests in the environment
          of the distribution that installs every other.
          """
          return (
              *(
                  PytestSuite(
                      tests=directory / WorkspaceLocation.TESTS, distribution=distribution
                  )
                  for distribution, directory in (
                      self.workspace.distribution_directories.items()
                  )
              ),
              PytestSuite(
                  tests=self.workspace.root / WorkspaceLocation.TEST_SUPPORT,
                  distribution=Distribution.META_PACKAGE,
              ),
          )
  
      def suite_directory(self, *, suite: PytestSuite) -> PurePosixPath:
          """
          :return: The directory of *suite*'s tests, relative to the workspace's root.
          """
          return PurePosixPath(suite.tests.relative_to(self.workspace.root).as_posix())
  
      def declared_reads_of(self, *, suite: PytestSuite) -> DeclaredReads:
          """
```

## Place 71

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

## Place 72

`packages/hub/tests/plan_site/test_publication.py`

```python
      opened: Any = None
      """
      The pull request every write answers with.
      """
  
      failure: GitHubCallFailed | None = None
      """
      Why every write fails, ``None`` when none does.
      """
  
      writes: list[GitHubWrite] = field(default_factory=list)
      """
      Every write sent, oldest first.
      """
  
      refusals: dict[str, GitHubCallFailed] = field(default_factory=dict)
      """
      Why each path that is refused is refused, by path.
      """
  
      refusal_waits: tuple[timedelta, ...] = ()
      """
      The waits every refused read reports it was asked again after.
      """
  
>     def attempt_get(self, *, path: str) -> GitHubResponse:
>         """
>         Like :meth:`ReplayingRestClient.attempt_get`, but a path in :attr:`refusals` is
>         answered with its refusal.
>         """
>         if path in self.refusals:
>             self.calls.append(path)
>             return GitHubResponse(
>                 body=None, failure=self.refusals[path], waits=self.refusal_waits
>             )
>         return super().attempt_get(path=path)
  
      def attempt_send(self, *, write: GitHubWrite) -> GitHubResponse:
          self.writes.append(write)
          if self.failure is not None:
              return GitHubResponse(body=None, failure=self.failure)
          return GitHubResponse(body=self.opened)
  
  
  def refusal_of(
      path: str,
      status: HTTPStatus,
      detail: str = "",
      kind: type[GitHubRequestFailed] = GitHubRequestFailed,
  ) -> GitHubRequestFailed:
      """
      :param path: The API path GitHub refuses.
      :param status: The status it refuses it with.
      :param detail: The body the refusal comes with.
      :param kind: The refusal's type.
      :return: The refusal.
      """
      return kind(
          status=status,
          detail=detail,
          method=HttpMethod.GET,
          path=path,
          credential_origin=CredentialProvider.CALLER,
      )
  
  
  def bare_repository(path: Path) -> Path:
      """
      :param path: Where to create it, ending ``<owner>/<name>.git``.
      :return: The new, empty bare repository.
      """
      path.parent.mkdir(parents=True, exist_ok=True)
      subprocess.run(
          ["git", "init", "--quiet", "--bare", "--initial-branch=main", str(path)],
          check=True,
          capture_output=True,
      )
      return path
  
  
  @dataclass(frozen=True, kw_only=True)
```

## Place 73

`packages/hub/src/basstler/plan_site/site_read.py`

```python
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
  
>     retry_command: str
      """
      The command to run once the refusal is fixed.
      """
  
      def describe(self) -> str:
          return f"{self.refusal.suggest_correction()} Then run {self.retry_command}."
  
```

## Place 74

`packages/plan/src/basstler/plan/structure.py`

```python
      The wave's display name.
      """
  
      description: str | None = None
      """
      An optional one-line note about the wave, shown in the plan page's header.
      """
  
      @classmethod
      def from_mapping(cls, *, data: dict[str, Any]) -> Wave:
          """Build a wave from one entry of plan.yaml's ``waves[]`` - only
          called after :meth:`PlanValidator.validate` has already confirmed the data
          is well-formed."""
          return cls(
              id=data[ManifestKey.IDENTIFIER.key],
              name=data[ManifestKey.NAME.key],
              description=data.get(ManifestKey.DESCRIPTION.key),
          )
  
  
  @dataclass(kw_only=True)
  class Track:
      """A parallel line of work within a wave - its items can proceed
      independently of other tracks in the same wave."""
  
>     id: str
      """
      The track's stable identifier, referenced by :attr:`Item.track`.
      """
  
      name: str
      """
      The track's display name.
      """
  
      wave: str
      """
      The :attr:`Wave.id` this track belongs to.
      """
  
      description: str | None = None
      """
      Shown in place of an item list when the track has no items yet.
      """
  
      @classmethod
      def from_mapping(cls, *, data: dict[str, Any]) -> Track:
          """Build a track from one entry of plan.yaml's ``tracks[]`` - only
          called after :meth:`PlanValidator.validate` has already confirmed the data
          is well-formed."""
          return cls(
              id=data[ManifestKey.IDENTIFIER.key],
              name=data[ManifestKey.NAME.key],
              wave=data[ManifestKey.WAVE.key],
              description=data.get(ManifestKey.DESCRIPTION.key),
          )
  
  
  # %% planned work
  
  
  @dataclass(kw_only=True)
  class PlannedWork(ABC):
      """
      A plan or one of its items: work tracked under a title, which may be an experiment.
      """
  
      title: str
      """
      The display title.
      """
  
      experiment_questions: list[str] = field(default_factory=list, kw_only=True)
      """
      The questions this work is an experiment to answer, which a verdict item decides
      on; empty when it is no experiment.
      """
  
      @property
      def is_experiment(self) -> bool:
          """
```

## Place 75

`packages/plan/src/basstler/plan/exceptions.py`

```python
      named_by: list[str]
      """
      Each other plan's item naming it, as ``<plan-id>/<item-id>``.
      """
  
      def error_message(self) -> str:
          return f"{self.reference_text!r} is removed but still named by {self.named_by}"
  
      def suggest_correction(self) -> str:
          """
          :meth:`ValidationProblem.suggest_correction`, for the plans still naming the
          item.
          """
          return (
              "point each of them at the item's new <plan-id>/<item-id>, or drop it "
              "there, and save them before removing it; mark a finished item done instead"
          )
  
  
  @dataclass(kw_only=True)
  class UnknownTrack(ValidationProblem):
      """
      An item's ``track`` doesn't resolve to a declared track.
      """
  
>     item_identifier: str
      """
      The offending item's effective id.
      """
  
      track: Any
      """
      Whatever ``track`` actually held.
      """
  
      def error_message(self) -> str:
          return f"item {self.item_identifier!r} has unknown track {self.track!r}"
  
  
  @dataclass(kw_only=True)
  class UnknownStatus(ValidationProblem):
      """
      An item's ``status`` isn't one of :class:`ItemStatus`'s values.
      """
  
      item_identifier: str
      """
      The offending item's effective id.
      """
  
      status: Any
      """
      Whatever ``status`` actually held.
      """
  
      def error_message(self) -> str:
          return f"item {self.item_identifier!r} has unknown status {self.status!r}"
  
  
  @dataclass(kw_only=True)
  class UnknownRecommendedModel(ValidationProblem):
      """
      The model an item recorded in place of a difficulty isn't one of
      :class:`ModelAlias`'s values.
      """
  
      item_identifier: str
      """
      The offending item's effective id.
      """
  
      recommended_model: Any
      """
      Whatever ``recommended_model`` actually held.
      """
  
      def error_message(self) -> str:
          return (
              f"item {self.item_identifier!r} has unknown recommended_model "
              f"{self.recommended_model!r}"
          )
```

## Place 76

`packages/stack/tests/maintenance/test_session_start_steps.py`

```python
      The base is caught up, and what became of the fork and the checked-out branch is
      listed below the outcome.
      """
      upstream_tip = forked.advance_upstream(2)
  
      report = DefaultBranchCatchUp().run(forked.repository.project_root)
  
      assert forked.local_default_branch_tip() == upstream_tip
      assert "2 commit(s)" in report.line
      assert len(report.details) == 2
  
  
  def test_the_row_says_what_the_catching_up_s_own_report_says(
      forked: ForkedScratchRepository,
  ):
      """
      A clone with nothing left to catch up with reports the same each time.
      """
      project_root = forked.repository.project_root
  
      row = DefaultBranchCatchUp().run(project_root)
  
      report = DefaultBranchSync.catch_up_checkout(
          project_root, visibility_client(public=[UPSTREAM_REPOSITORY])
      )
>     assert "\n".join(
>         (row.line, *(f"{FOLLOW_UP_ROW_INDENT}{detail}" for detail in row.details))
>     ) == (report.render())
  
  
  # %% the default playbook
  
  
  def test_the_catching_up_is_in_the_default_playbook():
      """
      Every session start without a playbook of its own catches the default branch up.
      """
      assert StackContribution in PackageContribution.installed_package_contributions()
      assert DefaultBranchCatchUp() in StackContribution.playbook_components
  
```

## Place 77

`packages/hub/src/basstler/plan_site/exceptions.py`

```python
      """
  
      hub_path: PurePath
      """
      The hub file, relative to the notes branch's root.
      """
  
      key: HubFileKey
      """
      The key it lacks.
      """
  
      def error_message(self) -> str:
          return f"{self.hub_path.as_posix()} has no '{self.key}'"
  
      def suggest_correction(self) -> str:
          return f"add '{self.key}' to it on the notes branch"
  
  
  @dataclass(kw_only=True)
  class RegistryFileMissing(DataclassException, LookupError):
      """
      Raised when the registry's notes lack a file a command needs.
      """
  
>     registry: Repository
      """
      The repository whose notes were read.
      """
  
      path: Path
      """
      The missing file, relative to the notes branch's root.
      """
  
      def error_message(self) -> str:
          return f"the notes of {self.registry} hold no {self.path.as_posix()}"
  
      def suggest_correction(self) -> str:
          return f"save {self.path.name} to the notes branch of {self.registry}"
  
  
  @dataclass(kw_only=True)
  class PlansCheckoutFailedError(DataclassException):
      """
      Raised when a fetched notes branch's plans cannot be written out, so publishing the
      repository would show none of them.
      """
  
      repository: Repository
      """
      The repository whose notes branch was fetched.
      """
  
      error_output: str
      """
      What git printed refusing to check the plans out.
      """
  
      def error_message(self) -> str:
          return f"cannot check out the plans of {self.repository}: {self.error_output}"
  
      def suggest_correction(self) -> str:
          return "build the site again; if it fails the same way, fetch the notes branch by hand"
  
  
  # %% storing the token
  
  
  @dataclass(kw_only=True)
  class PlanSiteUnrecordedError(DataclassException, LookupError):
      """
      Raised when the notes branch records no plan site, so a token has no build to start.
      """
  
      notes_branch: str
      """
      The notes branch that was read.
      """
  
      def error_message(self) -> str:
```

## Place 78

`packages/basstler/tests/hooks/test_session_start.py`

```python
      The notes name a site whose repository cannot be told, so the check fails before it
      asks GitHub anything.
      """
      declare_playbook(session_start_repository, PlaybookSnippet.SITE_ACCESS_CHECK)
  
      result = publish_and_run(
          session_start_repository,
          {
              SiteProjectLocation.PLAN_HUB: HUB_FILE,
              SiteWorkflowLocation.PLAN_SITE_DISPATCH: "not a workflow",
          },
          {
              SiteWorkflowRefreshStubVariable.FAILURE: "refused the site workflow",
              MergeWorkflowRemovalStubVariable.FAILURE: "refused the merge workflow",
          },
      )
  
      assert result.returncode == 0, result.stderr
      lines = result.stdout.splitlines()
      (site_row,) = (
          row
          for row, line in enumerate(lines)
          if line.startswith(f"  {SummaryLine.PLAN_SITE}:")
      )
      access, workflow, removal = lines[site_row + 1 : site_row + 4]
>     assert access.startswith(
>         f"    {SiteAccessCheck.summary_label}: {NOT_CHECKED_PREFIX}"
>     )
      assert site_workflow_refresh.__name__ in workflow
      assert merge_workflow_removal.__name__ in removal
  
  
  # %% the local site's service
  
  
  @NEEDS_SCRIPT_AS_EXECUTABLE
  def test_the_local_service_s_move_is_listed_below_the_plan_site(
      session_start_repository: ScratchRepository, tmp_path: Path
  ):
      """
      A session start moves the service of an older release, and says so where the summary
      names the plan site, not on a row of its own.
      """
      older, session_release = ReleaseVersion(4, 7, 0), ReleaseVersion(4, 8, 0)
      write_installed_release(tmp_path / "installed", Distribution.HUB, session_release)
      user = session_start_repository.layout_variables
      SystemdUserService.for_current_user(
          ServeSettings().service_command(), older, user
      ).write_definition()
      stubs = ExecutableStubDirectory.create(tmp_path)
      stubs.install(SystemdUserService.controller)
  
      result = publish_and_run(
          session_start_repository,
          environment={
              PythonVariable.IMPORT_PATH: str(tmp_path / "installed"),
              SearchPathVariable.EXECUTABLE_SEARCH_PATH: stubs.ahead_of_inherited_path(),
              ServiceControllerStubVariable.CALL_LOG: str(tmp_path / "systemctl.log"),
          },
      )
  
      assert result.returncode == 0, result.stderr
      lines = result.stdout.splitlines()
      site_row = lines.index(
          SummaryRow(
              SummaryLine.PLAN_SITE,
              summary_message(
                  SummaryMessage.HUB_NOT_REGISTERED, ScratchBranch.PERSONAL_NOTES
              ),
          ).rendered
      )
      assert lines[site_row + 1].startswith(
          f"    moved the local site's service from {older} to {session_release}, "
      )
      assert SystemdUserService.installed_for_current_user(user).release == (
          session_release
      )
  
  
  @NEEDS_SCRIPT_AS_EXECUTABLE
  def test_a_local_service_that_cannot_be_read_is_named_below_the_plan_site(
```

## Place 79

`packages/rules/src/basstler/code_rules/posix_path_text.py`

```python
              args=[matchers.Arg(value=RelativePathCall.matcher)],
          )
  
  
  # %% the places
  
  
  @dataclass(frozen=True, kw_only=True)
  class PathText(Specification, ABC):
      """
      A place turning a path into text; each subclass is one way to.
      """
  
      @classmethod
      @abstractmethod
      def found_in(
          cls, *, module: PositionedModule, enumeration_names: frozenset[str]
      ) -> Iterator[PathText]:
          """
          :param enumeration_names: The names *module* binds to a
              :class:`~basstler.locations.PathEnumeration` subclass.
          :return: Every place in *module* turning a path into text this way.
          """
  
      @property
>     def required_imports(self) -> tuple[type, ...]:
>         """
>         The classes :attr:`posix_text` needs imported.
>         """
>         return ()
  
      @property
      @abstractmethod
      def posix_text(self) -> libcst.CSTNode:
          """
          The code taking the place of :attr:`node` that gives the path as POSIX text.
          """
  
  
  @dataclass(frozen=True, kw_only=True)
  class ConvertedPath(PathText):
      """
      A path passed to :class:`str`.
      """
  
      node: libcst.Call
      """
      The call of :class:`str`.
      """
  
      @classmethod
      def found_in(
          cls, *, module: PositionedModule, enumeration_names: frozenset[str]
      ) -> Iterator[ConvertedPath]:
          for occurrence in StringConversion.found_in(module=module):
              conversion = libcst.ensure_type(occurrence.node, libcst.Call)
              if PathExpression.describes(
                  expression=conversion.args[0].value, enumeration_names=enumeration_names
              ):
                  yield cls(location=occurrence.location, node=conversion)
  
      @property
      def posix_text(self) -> libcst.BaseExpression:
          return (
              SymbolicExpression(syntax_tree=self.node.args[0].value)
              .as_posix()
              .syntax_tree
          )
  
  
  @dataclass(frozen=True, kw_only=True)
  class InterpolatedPath(PathText):
      """
      A path interpolated in an f-string field.
      """
  
      node: libcst.FormattedStringExpression
      """
      The field.
      """
  
```

## Place 80

`packages/plan/src/basstler/plan/exceptions.py`

```python
              )
          return (
              f"{self.repository.full_name} has {len(self.offered)} open handover pull "
              f"requests:{offered}"
          )
  
      def suggest_correction(self) -> str:
          if not self.offered:
              return (
                  "Ask the sender to offer the plans to this repository with "
                  "'basstler plan-handover offer', or import the directory they sent."
              )
          return (
              f"Take them all over with {PlanHandoverOption.ALL}, or name the one to "
              f"take over with {PlanHandoverOption.PULL_REQUEST}."
          )
  
  
  @dataclass(kw_only=True)
  class PlanStillNamedError(DataclassException, ValueError):
      """
      Raised when a plan to be removed from the notes branch holds an item that a plan
      staying there still depends on.
      """
  
>     plan_identifier: str
      """
      The plan to be removed.
      """
  
      named_by: tuple[str, ...]
      """
      Every item staying on the notes branch that depends on one of its items, as ``<plan-
      id>/<item-id>``.
      """
  
      def error_message(self) -> str:
          return (
              f"plan {self.plan_identifier!r} is still depended on by "
              f"{', '.join(self.named_by)}"
          )
  
      def suggest_correction(self) -> str:
          return (
              "Drop those dependencies, or remove the plans holding them together with "
              "it."
          )
  
```