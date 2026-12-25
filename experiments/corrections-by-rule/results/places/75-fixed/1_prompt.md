# The rule

A dataclass is `frozen=True` by default: a value that is built once and then only read - a request, a parsed payload, a setting, a result, a button on a page - is frozen, so it can be hashed, used as a key, shared and cached, and no reader sees it change after reading it

## Place 1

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

## Place 2

`packages/core/src/basstler/suite_reads.py`

```python
          """
          identifier, _, written = line.strip().partition(" ")
          written = written.lstrip()
          if not identifier.isdigit():
              return None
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
  
>     def move(self, process: int, directory: PurePosixPath) -> None:
          """
          Set the working directory of *process*, placing the paths it waited for.
          """
          for path in self.unplaced_paths.pop(process, []):
              self.keep(directory / path)
          self.working_directories[process] = directory
  
      def keep(self, path: PurePosixPath) -> PurePosixPath:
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
```

## Place 3

`packages/plan/tests/plan/test_check_scope_overlap.py`

```python
          repository.write(relative_path="docs/something-else.md", content="unrelated\n")
          repository.commit_everything(message="unrelated work")
  
          repository.run_git("checkout", "--quiet", BASE_BRANCH)
          return cls(repository=repository)
  
      @property
      def project_root(self) -> Path:
          """
          The repository the script runs against.
          """
          return self.repository.project_root
  
      def commit_to_base(self, *, relative_path: str) -> None:
          """
          Add a file to the base branch after the candidates already branched off it.
  
          :param relative_path: The file to add, relative to the project root.
          """
          self.repository.run_git("checkout", "--quiet", BASE_BRANCH)
          self.repository.write(relative_path=relative_path, content="landed later\n")
          self.repository.commit_everything(message="later work on the base")
  
  
  @pytest.fixture
> def candidate_repository(tmp_path: Path) -> CandidateScratchRepository:
>     """
>     A scratch repository with a base branch and both candidate branches.
>     """
>     return CandidateScratchRepository.create(parent_directory=tmp_path)
  
  
  # %% the fold test - does the base already have these paths?
  
  
  def test_path_missing_from_base_is_reported_and_present_one_is_not(
      candidate_repository: CandidateScratchRepository,
  ) -> None:
      """Path missing from base is reported and present one is not."""
      report = build_scope_report(
          candidate_repository.project_root,
          BASE_BRANCH,
          [NEW_SKILL_PATH, EXISTING_PATH],
          [],
      )
  
      assert report.paths_absent_from_base == [NEW_SKILL_PATH]
  
  
  def test_directory_on_base_is_not_reported_absent(
      candidate_repository: CandidateScratchRepository,
  ) -> None:
      """Directory on base is not reported absent."""
      candidate_repository.commit_to_base(relative_path=f"{EXISTING_DIRECTORY}/module.py")
  
      report = build_scope_report(
          candidate_repository.project_root,
          BASE_BRANCH,
          [EXISTING_DIRECTORY],
          [],
      )
  
      assert report.paths_absent_from_base == []
  
  
  # %% candidate overlap - which unlanded branches already touch them?
  
  
  def test_candidate_touching_a_requested_path_reports_it_as_shared(
      candidate_repository: CandidateScratchRepository,
  ) -> None:
      """Candidate touching a requested path reports it as shared."""
      report = build_scope_report(
          candidate_repository.project_root,
          BASE_BRANCH,
          [NEW_SKILL_PATH],
          [Candidate(label="the parent", branch="overlapping")],
      )
  
      assert [overlap.shared_paths for overlap in report.candidates] == [[NEW_SKILL_PATH]]
  
```

## Place 4

`packages/plan/src/basstler/plan/item_bootstrap/sources_to_add.py`

```python
  """
  The sources a request adds to an item.
  """
  
  from __future__ import annotations
  
  from dataclasses import dataclass, field
  
  from krrood.patterns.mixin import ParameterMixin
  
  from basstler.plan.model import ReferenceSource
  
  # %% sources a request adds
  
  
> @dataclass(eq=False, repr=False, kw_only=True)
> class HasSourcesToAdd(ParameterMixin):
      """
      A request that adds sources to an item.
      """
  
      sources_to_add: list[ReferenceSource] = field(default_factory=list)
      """
      Pages to add to the item's sources, each replacing the source at its address.
      """
  
```

## Place 5

`packages/hub/src/basstler/plan_site/cards.py`

```python
          """:return: The ``plan-item-kickoff`` skill."""
          return "/plan-item-kickoff"
  
  
  class ResolveLabel(StrEnum):
      """
      What a :class:`ResolveAction`'s button reads, by what stalls its item.
      """
  
      RESOLVE = "Resolve"
      """
      The item is blocked, or its open pull request needs its owner.
      """
  
      RESUME = "Resume"
      """
      The item is in progress.
      """
  
      RECONSIDER = "Reconsider"
      """
      The item is set aside.
      """
  
  
> @dataclass
> class ResolveAction(PlanItemAction):
      """Routes a blocked, in-progress, or deferred item to
      ``plan-item-resolve`` - :attr:`PlanItemAction.label` is worded to match
      which of those three it actually is."""
  
      @classproperty
      def skill_command_name(cls) -> str:
          """:return: The ``plan-item-resolve`` skill."""
          return "/plan-item-resolve"
  
  
  # %% promotion button
  
  
  @dataclass(frozen=True)
  class PromotionButton:
      """
      The button on an item's card that opens its pull request's prefilled form on the
      upstream, or says why it cannot.
      """
  
      upstream_repository: Repository
      """
      The repository the pull request would be opened in.
      """
  
      form_url: str
      """
      The compare-and-create page, whether or not something blocks the promotion.
      """
  
      blockers: list[PromotionBlocker]
      """
      Every reason the pull request may not be promoted yet.
      """
  
      @property
      def url(self) -> str | None:
          """
          :return: :attr:`form_url`, ``None`` while something blocks the promotion.
          """
          return None if self.blockers else self.form_url
  
      @property
      def is_draft(self) -> bool:
          """
          :return: Whether the pull request was a draft when the page was built.
          """
          return PromotionBlocker.DRAFT in self.blockers
  
      @property
      def checks_failed(self) -> bool:
          """
          :return: Whether failed checks block the promotion, so the card offers to
              override them.
```

## Place 6

`packages/plan/src/basstler/plan/merged_items/every_plan.py`

```python
      """
      Every item dropped as landed, as ``<plan-id>/<item-id>``.
      """
  
      unreadable_repositories: set[Repository] = field(default_factory=set)
      """
      The repositories whose pull requests could not be read, whose plans' items stay.
      """
  
      @property
      def line(self) -> str:
          """
          :return: The summary in one line.
          """
          line = (
              MergedItemsLine.DROPPED.format(items=", ".join(self.dropped_items))
              if self.dropped_items
              else MergedItemsLine.NONE.value
          )
          if not self.unreadable_repositories:
              return line
          repositories = ", ".join(sorted(map(str, self.unreadable_repositories)))
          return line + MergedItemsLine.UNREADABLE.format(repositories=repositories)
  
  
> @dataclass
> class RepositoryAnswers:
      """
      What a pull request source answered about one repository.
      """
  
      failure: GitHubCallFailed | None
      """
      Why the repository cannot be read, ``None`` when it can.
      """
  
      records: dict[PullRequestReference, PullRequestRecord | None]
      """
      Each asked pull request's record, ``None`` for one the repository does not have.
      """
  
  
  @dataclass
  class PrefetchedPullRequests(PullRequestSource):
      """
      Answers from what another source said about every repository, read at the same time.
      """
  
      source: PullRequestSource
      """
      Where the answers were read from.
      """
  
      answers: dict[Repository, RepositoryAnswers]
      """
      What :attr:`source` answered about each repository.
      """
  
      @classmethod
      def read(
          cls, source: PullRequestSource, manifests: list[PlanManifest]
      ) -> PrefetchedPullRequests:
          """
          :param source: Where the pull requests are read from.
          :param manifests: The plans whose repositories and pending items are read.
          :return: The answers of *source* about every repository the plans name, each
              repository read at the same time as the others; a read that raises is
              raised, the first in the order the plans list the repositories.
          """
          references: dict[Repository, dict[PullRequestReference, None]] = {}
          for manifest in manifests:
              for repository in manifest.repositories:
                  references.setdefault(repository, {})
              for reference in MergedItems(manifest, source).pending_references.values():
                  references[reference.repository][reference] = None
          with ThreadPoolExecutor() as executor:
              reads = {
                  repository: executor.submit(
                      cls.read_repository, source, repository, pending
                  )
                  for repository, pending in references.items()
```