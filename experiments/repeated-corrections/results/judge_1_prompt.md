## Rewrite 1

Pattern: `GitCommandRunner(project_root)  ->  git`

```
before: return DefaultBranchSync(load_configuration(), GitCommandRunner(project_root)).run()
after:  return DefaultBranchSync(source, git).run()
```

```
before: return PlanSitePublication(GitCommandRunner(project_root), notes_remote, DispatchWorkflow(notes_repository, PersonalNotesSetting.BRANCH.resolve(project_root, os.environ), site), SiteWorkflow(arguments.branch_or_tag, notes_repository), GitHubRestClient()).run()
after:  return PlanSitePublication(git, notes_remote, DispatchWorkflow(notes_repository, notes_branch, site), SiteWorkflow(arguments.branch_or_tag, notes_repository), GitHubRestClient()).run()
```

```
before: offered = HandoverOffer(handover=PlanHandover.from_notes_branch(project_root=project_root, plan_identifiers=plans), base=RepositoryBranch(repository=target, name=base), receiver=receiver, git=GitCommandRunner(project_root)).offer(client=client)
after:  offered = HandoverOffer(handover=handover, base=RepositoryBranch(repository=target, name=base), receiver=receiver, git=git).offer(client=client)
```

## Rewrite 2

Pattern: `_0  ->  _0 | None`

```
before: network_timeout: timedelta = NETWORK_TIMEOUT
after:  network_timeout: timedelta | None = None
```

```
before: commit: str
after:  commit: str | None
```

```
before: def choose(self, branch: str, pull_requests: list[BranchPullRequest]) -> int:
after:  def find_pull_request_number(self, branch: str) -> int | None:
```

```
before: def answer_by(self, deadline: Deadline, executor: Executor, project_root: Path) -> Future[StepReport]:
after:  def answer_by(self, deadline: Deadline, executor: Executor, project_root: Path) -> Future[StepReport | None]:
```

```
before: branch: str
after:  branch: str | None
```

## Rewrite 3

Pattern: `dataclass(frozen=True)  ->  dataclass`

```
before: @dataclass(frozen=True)
class SizeViolation(Violation):
after:  @dataclass
class SizeViolation(Violation):
```

```
before: @dataclass(frozen=True)
class StartNowAction(PlanItemAction):
after:  @dataclass
class StartNowAction(PlanItemAction):
```

```
before: @dataclass(frozen=True)
class QueueOfTheDay:
after:  @dataclass
class QueueOfTheDay:
```

```
before: @dataclass(frozen=True)
class GitHubAnsweringFromMemory(GitHubRepository):
after:  @dataclass
class GitHubAnsweringFromMemory(GitHubClient):
```

## Rewrite 4

Pattern: `_0.read_text(encoding='utf-8')  ->  TextFile(_0).read()`

```
before: return PagedAnswers(iter([json.loads(path.read_text(encoding='utf-8')) for path in (DatasetLocation.REPOSITORIES_WITH_PLANS_FIRST_PAGE, DatasetLocation.REPOSITORIES_WITH_PLANS_LAST_PAGE)]))
after:  return PagedAnswers(iter([json.loads(TextFile(path).read()) for path in (DatasetLocation.REPOSITORIES_WITH_PLANS_FIRST_PAGE, DatasetLocation.REPOSITORIES_WITH_PLANS_LAST_PAGE, DatasetLocation.VIEWER_ORGANIZATIONS, DatasetLocation.ORGANIZATION_REPOSITORIES)]))
```

```
before: return any((isinstance(node, ast.If) and '__main__' in ast.dump(node.test) for node in ast.parse(source.read_text(encoding='utf-8')).body))
after:  return any((isinstance(node, ast.If) and '__main__' in ast.dump(node.test) for node in ast.parse(TextFile(source).read()).body))
```

```
before: assert environment_log.read_text(encoding='utf-8').splitlines() == [environment_call(session_start_repository), uv_installer_call(session_start_repository, **{SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path()})]
after:  assert TextFile(environment_log).read().splitlines() == [environment_call(session_start_repository), uv_installer_call(session_start_repository, **{SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path()})]
```

## Rewrite 5

Pattern: `_0  ->  _0.content`

```
before: return {item[ManifestKey.IDENTIFIER.key]: item for item in self.manifest_content.get(ManifestKey.ITEMS.key) or []}
after:  return {item.identifier: item.content for item in PlanManifest(content=self.manifest_content).items}
```

```
before: items = tuple((TrackedItem(item_identifier=item[ManifestKey.IDENTIFIER.key], status=ItemStatus(item[ManifestKey.STATUS.key]), blockers=tuple(item.get(ManifestKey.BLOCKERS.key) or ())) for item in manifest[ManifestKey.ITEMS.key] if item.get(ManifestKey.BRANCH.key) == branch))
after:  items = tuple((TrackedItem(item_identifier=item.content[ManifestKey.IDENTIFIER.key], status=item.status, blockers=tuple(item.content.get(ManifestKey.BLOCKERS.key) or ())) for item in manifest.items if item.branch == branch))
```

## Rewrite 6

Pattern: `'roadmap.md'  ->  PlanDocument.ROADMAP`

```
before: ROADMAP_FILENAME = 'roadmap.md'
after:  ROADMAP_FILENAME = PlanDocument.ROADMAP
```

```
before: saved_roadmap = (plan_directory / 'roadmap.md').read_text()
after:  saved_roadmap = (plan_directory / PlanDocument.ROADMAP).read_text()
```

```
before: return PlanFiles(plan_directory / 'plan.yaml', plan_directory / 'roadmap.md')
after:  return PlanFiles(plan_directory / PlanDocument.MANIFEST, plan_directory / PlanDocument.ROADMAP)
```

## Rewrite 7

Pattern: `property  ->  classproperty`

```
before: @property
def jobs_per_day(self) -> float:
after:  @classproperty
def label_reference(cls) -> str:
```

```
before: @property
def label(self) -> str:
after:  @classproperty
def label(cls) -> str:
```

```
before: @property
def plugin_root(self) -> str:
after:  @classproperty
def plugin_root_placeholder(cls) -> str:
```

## Rewrite 8

Pattern: `_0.PLAN_HUB  ->  _0.PLAN_HUB.as_posix()`

```
before: notes = RemoteBranch(Remote(git, RemoteName.ORIGIN), PersonalNotesSetting.BRANCH.default).write({SiteProjectLocation.PLAN_HUB: f'registry: {SITE.repository.owner}/notes\nsite_url: {SITE.site_url}'}, 'List the plan site')
after:  notes = RemoteBranch(Remote(git, RemoteName.ORIGIN), PersonalNotesSetting.BRANCH.default).write({SiteProjectLocation.PLAN_HUB.as_posix(): f'registry: {SITE.repository.owner}/notes\nsite_url: {SITE.site_url}'}, 'List the plan site')
```

```
before: notes = RemoteBranch(Remote(git, RemoteName.ORIGIN), PersonalNotesSetting.BRANCH.default).write({SiteProjectLocation.PLAN_HUB: f'registry: {SITE.repository.owner}/notes\nsite_url: {SITE.site_url}'}, 'List the plan site')
after:  notes = RemoteBranch(Remote(git, RemoteName.ORIGIN), PersonalNotesSetting.BRANCH.default).write({SiteProjectLocation.PLAN_HUB.as_posix(): f'registry: {SITE.repository.owner}/notes\nsite_url: {SITE.site_url}'}, 'List the plan site')
```

```
before: notes = RemoteBranch(Remote(git, RemoteName.ORIGIN), PersonalNotesSetting.BRANCH.default).write({SiteProjectLocation.PLAN_HUB: f'registry: {SITE.repository.owner}/notes\nsite_url: {SITE.site_url}'}, 'List the plan site')
after:  notes = RemoteBranch(Remote(git, RemoteName.ORIGIN), PersonalNotesSetting.BRANCH.default).write({SiteProjectLocation.PLAN_HUB.as_posix(): f'registry: {SITE.repository.owner}/notes\nsite_url: {SITE.site_url}'}, 'List the plan site')
```

## Rewrite 9

Pattern: `RestClient  ->  GitHubReader`

```
before: @dataclass
class ListedRuns(RestClient):
after:  @dataclass
class ListedRuns(GitHubReader):
```

```
before: @dataclass
class RefusingRestClient(RestClient):
after:  @dataclass
class RefusingRestClient(GitHubReader):
```

## Rewrite 10

Pattern: `GitHubCallFailed  ->  GitHubRequestFailed`

```
before: def read_failure_of(self, repository: Repository) -> GitHubCallFailed | None:
after:  def read_failure_of(self, repository: Repository) -> GitHubRequestFailed | None:
```

```
before: def read_failure_of(self, repository: Repository) -> GitHubCallFailed | None:
after:  def read_failure_of(self, repository: Repository) -> GitHubRequestFailed | None:
```

## Rewrite 11

Pattern: `'plan.yaml'  ->  PlanDocument.MANIFEST`

```
before: result = publish_and_run(repository, {PersonalNotesPath.BRANCH_INDEX: branch_index({ScratchBranch.WORK: manifest.identifier}), plan_directory / 'plan.yaml': manifest_text, plan_directory / 'roadmap.md': ROADMAP_OF_STANDING_RULES.read_text()})
after:  result = publish_and_run(repository, {PersonalNotesPath.BRANCH_INDEX: branch_index({ScratchBranch.WORK: manifest.identifier}), plan_directory / PlanDocument.MANIFEST: manifest_path.read_text(), plan_directory / PlanDocument.ROADMAP: DatasetLocation.ROADMAP_OF_STANDING_RULES.read_text()})
```

```
before: manifest_path = save_plan_repository.write('plan.yaml', DatasetLocation.PLAN_WITH_UNKNOWN_STATUS.read_text())
after:  manifest_path = save_plan_repository.write(PlanDocument.MANIFEST, DatasetLocation.PLAN_WITH_UNKNOWN_STATUS.read_text())
```

```
before: MANIFEST_FILENAME = 'plan.yaml'
after:  MANIFEST_FILENAME = PlanDocument.MANIFEST
```

## Rewrite 12

Pattern: `float  ->  timedelta`

```
before: first_delay_seconds: float = 1.0
after:  first_delay: timedelta = timedelta(seconds=1)
```

```
before: poll_interval: float = 4.0
after:  poll_interval: timedelta = timedelta(seconds=4)
```

```
before: abandoned_after: float = 3600.0
after:  abandoned_after: timedelta = timedelta(hours=1)
```

```
before: longest_wait_minutes: float = 10
after:  longest_wait_time: timedelta = timedelta(minutes=10)
```

## Rewrite 13

Pattern: `_0  ->  _0.number`

```
before: changes = PullRequestReader(git, GitHubRestClient()).read(resolved, pull_request)
after:  changes = PullRequestReader(git, GitHubRestClient()).read(pull_request.repository, pull_request.number)
```

```
before: return RecordedGitHubClient(responses={FORK.pull_request_path(FORK_PULL_REQUEST): RecordedRestResponse.PULL_REQUEST.load()}, pages={FORK.issue_comments_path(FORK_PULL_REQUEST): [[{'id': identifier, 'body': body, 'updated_at': '2026-12-05T10:00:00Z', 'html_url': f'{FORK.url}/pull/{FORK_PULL_REQUEST}'} for identifier, body in enumerate(comments, start=1)]]})
after:  return RecordedGitHubClient(responses={FORK.pull_request_path(FORK_PULL_REQUEST.number): RecordedRestResponse.PULL_REQUEST.load()}, pages={FORK.issue_comments_path(FORK_PULL_REQUEST.number): [[{'id': identifier, 'body': body, 'updated_at': '2026-12-05T10:00:00Z', 'html_url': FORK_PULL_REQUEST.url} for identifier, body in enumerate(comments, start=1)]]})
```

## Rewrite 14

Pattern: `_0  ->  list[_0]`

```
before: def with_dependencies_made_external(self, external: Mapping[str, ExternalDependency]) -> PlanItem:
after:  def with_dependencies_made_external(self, external: Mapping[str, list[ExternalDependency]]) -> PlanItem:
```

```
before: def commit_beneath(self, tip: str) -> str:
after:  def replacement_start_points(self, tip: str) -> list[str]:
```

```
before: def take_over(self, *, importing: HandoverImport, requested_number: int | None) -> ContinuedHandover:
after:  def import_and_close(self, *, importing: HandoverImport, requested_number: int | None, takes_every_one: bool=False) -> list[ContinuedHandover]:
```

## Rewrite 15

Pattern: `str  ->  Any`

```
before: matrix_combinations: list[dict[str, str]]
after:  matrix_includes: list[dict[str, Any]]
```

```
before: variables: Mapping[str, str] = field(default_factory=dict)
after:  variables: Mapping[str, Any] = field(default_factory=dict)
```

```
before: def apply_item_fields(manifest_text: str, plan_identifier: str, item_identifier: str, values_by_key: dict[ManifestKey, str]) -> str:
after:  def apply_item_fields(manifest_text: str, plan_identifier: str, item_identifier: str, values_by_key: dict[ManifestKey, Any]) -> str:
```

## Rewrite 16

Pattern: `violations  ->  snippet`

```
before: violations = FileUriChecker().violations(FileUriSnippet.PATH_AFTER_SCHEME)
after:  snippet = MarkedSnippet(FileUriSnippet.PATH_AFTER_SCHEME)
```

```
before: violations = LocaleEncodingChecker().violations(LocaleEncodingSnippet.IMPORTED_SUBPROCESS)
after:  snippet = MarkedSnippet(LocaleEncodingSnippet.IMPORTED_SUBPROCESS)
```

## Rewrite 17

Pattern: `ast  ->  libcst`

```
before: if not isinstance(statement, ast.AnnAssign):
after:  if not isinstance(statement, libcst.AnnAssign):
```

```
before: if isinstance(call.func, ast.Name):
after:  if isinstance(call.func, libcst.Name):
```

## Rewrite 18

Pattern: `dataclass  ->  dataclass(frozen=True)`

```
before: @dataclass
class BuiltItemRecords(SiteBuild):
after:  @dataclass(frozen=True)
class BuiltItemRecords(SiteBuild):
```

```
before: @dataclass
class RepositoryAnswers:
after:  @dataclass(frozen=True)
class RepositoryAnswers:
```

```
before: @dataclass
class ItemRecordRequest(HasSourcesToAdd, HasDifficulty):
after:  @dataclass(frozen=True)
class ItemRecordRequest(HasSourcesToAdd, HasDifficulty):
```

## Rewrite 19

Pattern: `int  ->  PullRequestReference`

```
before: pushed: dict[int, str] = {}
after:  pushed: dict[PullRequestReference, str] = {}
```

```
before: offered_numbers: tuple[int, ...]
after:  offered: tuple[PullRequestReference, ...]
```

## Rewrite 20

Pattern: `_0 | None  ->  _0`

```
before: def continue_item(self, *, plan: HandoverPlan, item: PlanItem) -> ItemContinuation | None:
after:  def reopen_on_receiver(self, original: OriginalPullRequest) -> ItemContinuation:
```

```
before: @property
def promotion_link(self) -> str | None:
after:  @property
def prose(self) -> str:
```

```
before: @property
def upstream_setup_command(self) -> str | None:
after:  @property
def upstream_location(self) -> str:
```

```
before: def result(self, *, clone: InspectedClone) -> CheckResult | None:
after:  def result(self, *, clone: InspectedClone) -> CheckResult:
```

```
before: def a_ready_branch_whose_checks_reached(check_state: RollupState | None) -> PullRequest:
after:  def a_ready_branch_whose_checks_reached(check_state: RollupState) -> PullRequest:
```

## Rewrite 21

Pattern: `Path(_0)  ->  _0`

```
before: COMMITS = Path('/commits')
after:  COMMITS = '/commits'
```

```
before: assert Path(exported) == session_start_repository.plugin_root
after:  assert exported == BashPath(session_start_repository.plugin_root).text
```

```
before: base = Path(location).joinpath(*submodules)
after:  base = location.joinpath(*submodules)
```

```
before: return [self.repository.git.file_at(tip, path) for path in sorted(listed.splitlines()) if Path(path).name == file_name]
after:  return [self.repository.git.file_at(tip, path) for path in sorted(self.repository.git.paths_at(tip, directory)) if path.name == file_name]
```

```
before: return [PlanManifest(Path(path)) for path in sorted(glob.glob(manifest_pattern))]
after:  return [PlanManifest(path) for path in sorted(plans_root.glob(f'*/{self.manifest_filename}'))]
```

## Rewrite 22

Pattern: `str  ->  Path`

```
before: workflow: str
after:  workflow: Path
```

```
before: path: str
after:  path: Path
```

```
before: plans_directory: str
after:  plans_directory: Path
```

## Rewrite 23

Pattern: `Exception  ->  DataclassException`

```
before: class PlanValidationError(Exception):
after:  @dataclass
class PlanValidationError(DataclassException):
```

```
before: @dataclass
class DashboardUrlError(Exception, ABC):
after:  @dataclass
class DashboardUrlError(DataclassException, ABC):
```

```
before: @dataclass
class UpstreamReadError(Exception, ABC):
after:  class UpstreamReadError(DataclassException, ABC):
```

## Rewrite 24

Pattern: `_0  ->  Path(_0)`

```
before: DIGEST = 'site-digest.txt'
after:  DIGEST = Path('site-digest.txt')
```

```
before: BranchIndex(tmp_path, 'plans', PlanDocument.MANIFEST).render()
after:  BranchIndex(tmp_path, Path('plans'), PlanDocument.MANIFEST).render()
```

```
before: AUTHENTICATED_USER = '/user'
after:  AUTHENTICATED_USER = Path('/user')
```

## Rewrite 25

Pattern: `_0.name  ->  _0`

```
before: raise DuplicateEntryNameError(entry.name)
after:  raise DuplicateEntryNameError(entry)
```

```
before: return {state.name: {'label': state.display_label, 'tone': ChipTone.of_live_state(state).value} for state in LiveState}
after:  return {state: ChipDisplay(label=state.display_label, tone=ChipTone.of_live_state(state)) for state in LiveState}
```

```
before: by_hand = setup.workflow_commit(FORK, STAND_IN_DEFAULT_BRANCH.name).write_replacing(None).manual_step
after:  by_hand = setup.workflow_commit(FORK, STAND_IN_DEFAULT_BRANCH).write_replacing(None).manual_step
```

```
before: self.outcomes[head.name] = BranchRestack(pull_request, BranchRestackOutcome.RESTACKED if tip != self.published[head.name] else BranchRestackOutcome.ALREADY_CURRENT)
after:  self.outcomes[head] = BranchRestack(pull_request, BranchRestackOutcome.RESTACKED if tip != self.published[head] else BranchRestackOutcome.ALREADY_CURRENT)
```

## Rewrite 26

Pattern: `str  ->  Repository`

```
before: def repository_for(self, item_identifier: str) -> str:
after:  def repository_for(self, item_identifier: str) -> Repository:
```

```
before: fork_owner: str
after:  fork: Repository
```

```
before: @classmethod
def numbers_by_branch(cls, *, records: Iterable[PullRequestRecord], repository: str) -> dict[str, int]:
after:  @classmethod
def numbers_by_branch(cls, *, records: Iterable[PullRequestRecord], repository: Repository) -> dict[str, int]:
```

```
before: @property
def repository(self) -> str:
after:  @property
def repository(self) -> Repository:
```

## Rewrite 27

Pattern: `_0.from_text  ->  _0.from_yaml`

```
before: merge_job = WorkflowFile.from_text(MergeWorkflow(dispatch).text).jobs[PlanSiteJob.DISPATCH]
after:  merge_job = WorkflowFile.from_yaml(MergeWorkflow(dispatch).text).jobs[PlanSiteJob.DISPATCH]
```

```
before: assert RepositoryRules.from_text(rules.render()) == rules
after:  assert RepositoryRules.from_yaml(rules.render()) == rules
```

## Rewrite 28

Pattern: `_0.read_text(encoding='utf-8')  ->  TextFile(path=_0).read()`

```
before: return FileVersions(path=PurePosixPath(f'sample{base.suffixes[0]}'), base_text=base.read_text(encoding='utf-8'), head_text=head.read_text(encoding='utf-8'))
after:  return FileVersions(path=PurePosixPath(f'sample{base.suffixes[0]}'), base_text=TextFile(path=base).read(), head_text=TextFile(path=head).read())
```

```
before: publish_notes(remotes, NOTES_REPOSITORY, {path.relative_to(DatasetLocation.SITE_PLANS.value): path.read_text(encoding='utf-8') for path in DatasetLocation.SITE_PLANS.value.rglob('*') if path.is_file()})
after:  publish_notes(remotes, NOTES_REPOSITORY, {path.relative_to(DatasetLocation.SITE_PLANS.value): TextFile(path=path).read() for path in DatasetLocation.SITE_PLANS.value.rglob('*') if path.is_file()})
```

```
before: return PullRequestOpeningClient(responses={**{Repository(owner=path.parent.name, name=path.stem).api_path: json.loads(DatasetLocation.REPOSITORY_NOT_FORK.read_text(encoding='utf-8')) for path in self.root.glob('*/*.git')}, RunListing.path(repository=self.site.repository, branch=site_branch): json.loads(site_listing.read_text(encoding='utf-8')), RunListing.path(repository=self.notes_repository, branch=NOTES_BRANCH): json.loads(notes_listing.read_text(encoding='utf-8')), self.notes_repository.api_path: json.loads(notes_details.read_text(encoding='utf-8')), removal.open_pull_requests_path: [json.loads(listed.read_text(encoding='utf-8')) for listed in open_pull_requests], PullRequestListState.ALL.path_between(ends=removal): [json.loads(listed.read_text(encoding='utf-8')) for listed in (*open_pull_requests, *closed_pull_requests)]}, opened=json.loads(DatasetLocation.MERGE_WORKFLOW_PULL_REQUEST.read_text(encoding='utf-8')), refusals=site_refusals)
after:  return PullRequestOpeningClient(responses={**{Repository(owner=path.parent.name, name=path.stem).api_path: json.loads(DatasetLocation.REPOSITORY_NOT_FORK.read_text(encoding='utf-8')) for path in self.root.glob('*/*.git')}, RunListing.path(repository=self.site.repository, branch=site_branch): json.loads(site_listing.read_text(encoding='utf-8')), RunListing.path(repository=self.notes_repository, branch=NOTES_BRANCH): json.loads(notes_listing.read_text(encoding='utf-8')), self.notes_repository.api_path: json.loads(notes_details.read_text(encoding='utf-8')), removal.open_pull_requests_path: [json.loads(listed.read_text(encoding='utf-8')) for listed in open_pull_requests], PullRequestListState.ALL.path_between(ends=removal): [json.loads(TextFile(path=listed).read()) for listed in (*open_pull_requests, *closed_pull_requests)]}, opened=json.loads(DatasetLocation.MERGE_WORKFLOW_PULL_REQUEST.read_text(encoding='utf-8')), refusals=site_refusals)
```

## Rewrite 29

Pattern: `str(_0)  ->  _0`

```
before: return self.pattern.sub(lambda match: _with_version(match, str(version)), text)
after:  return self.pattern.sub(lambda match: self.with_version(match, version), text)
```

```
before: assert writer.sent == [GraphQLMutation(document, ViewedFile(triage.pull_request.node_identifier, str(path)).to_json()) for path in MECHANICAL_KINDS]
after:  assert writer.sent == [GraphQLMutation(document, ViewedFile(triage.pull_request.node_identifier, path).to_json()) for path in MECHANICAL_KINDS]
```

```
before: repository.publish_origin_notes_branch(files={ProjectLocation.NOTES_REPOSITORY_POINTER: repository.notes_repository_pointer(repository=str(notes_repository))})
after:  repository.publish_origin_notes_branch(files={ProjectLocation.NOTES_REPOSITORY_POINTER: repository.notes_repository_pointer(repository=notes_repository)})
```

```
before: return str(value)
after:  return value
```

## Rewrite 30

Pattern: `_0.as_posix()  ->  _0`

```
before: latest = next((run for run in self.runs if run.workflow == workflow.as_posix()), None)
after:  latest = next((run for run in self.runs if run.workflow == workflow), None)
```

```
before: assert lock.as_posix() in summary_value(result.stdout, SummaryLine.DEPENDENCIES)
after:  assert lock in summary_value(result.stdout, SummaryLine.DEPENDENCIES)
```

```
before: shown_environment = StepReport.printable(text=environment.as_posix())
after:  shown_environment = StepReport.printable(text=environment)
```
