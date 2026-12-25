# The rule

A dataclass is `frozen=True` by default: a value that is built once and then only read - a request, a parsed payload, a setting, a result, a button on a page - is frozen, so it can be hashed, used as a key, shared and cached, and no reader sees it change after reading it

## Place 1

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

## Place 2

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

## Place 3

`packages/recommender/src/basstler/recommender/exceptions.py`

```python
  
  
  @dataclass(kw_only=True)
  class SizeBucketsOutOfOrder(PolicyViolation):
      """
      Raised when a size bucket other than the last does not end above the one before it.
      """
  
      most_changed_lines: tuple[int | None, ...]
      """
      Where each bucket but the last ends, in the file's order; ``None`` for one that does
      not end.
      """
  
      def error_message(self) -> str:
          bounds = ", ".join(str(bound) for bound in self.most_changed_lines)
          return f"the size buckets end at {bounds}, not each above the one before"
  
      def suggest_correction(self) -> str:
          return (
              "list the buckets smallest first, each but the last with a "
              "most_changed_lines above the one before"
          )
  
  
> @dataclass(kw_only=True)
> class SizePointsNotRising(PolicyViolation):
      """
      Raised when a size bucket counts no more points than the one before it.
      """
  
      points: tuple[int, ...]
      """
      The points of each bucket, in the file's order.
      """
  
      def error_message(self) -> str:
          points = ", ".join(str(bucket_points) for bucket_points in self.points)
          return (
              f"the size buckets count {points} points, not each more than the one before"
          )
  
      def suggest_correction(self) -> str:
          return "give each bucket more points than the one before it"
  
  
  @dataclass(kw_only=True)
  class SizeWithoutBucket(PolicyViolation):
      """
      Raised when the last size bucket ends, so the largest changes fall in none.
      """
  
      largest_bucket_name: str
      """
      The name of the last bucket, which ends.
      """
  
      def error_message(self) -> str:
          return f"the last size bucket, {self.largest_bucket_name}, ends"
  
      def suggest_correction(self) -> str:
          return f"leave most_changed_lines out of {self.largest_bucket_name}"
  
  
  @dataclass(kw_only=True)
  class EmptyWorkMatcher(PolicyViolation):
      """
      Raised when a work matcher names no repository, path, label or keyword, so it
      matches no work.
      """
  
      def error_message(self) -> str:
          return "a work matcher names no repository, path pattern, label or keyword"
  
      def suggest_correction(self) -> str:
          return (
              "give it a repository, path pattern, label or keyword, or remove its owner"
          )
  
  
  @dataclass(kw_only=True)
```

## Place 4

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

## Place 5

`packages/plan/src/basstler/plan/structure.py`

```python
  
  from basstler.github.pull_request_state import LiveState, PullRequestRecord
  from basstler.github.repository import (
      GitHubAddress,
      PullRequestReference,
      Repository,
  )
  from basstler.plan.difficulty import ItemDifficulty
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
  
  
> @dataclass(kw_only=True)
> class Wave:
      """A sequential phase of the initiative - wave 2 generally starts once
      wave 1 has landed."""
  
      id: str
      """The wave's stable identifier, referenced by :attr:`Track.wave`."""
  
      name: str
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
```

## Place 6

`packages/hub/src/basstler/plan_site/__main__.py`

```python
      One plan rendered to its page, with the entry the index lists it under.
      """
  
      page: RenderedPlanPage
      """
      The plan's rendered page.
      """
  
      summary: PlanSummary
      """
      The plan's card on its repository's index.
      """
  
      dependencies: DependencyResolver
      """
      The plan with its dependencies resolved, every item holding the live state the
      page shows.
      """
  
      directory_name: str
      """
      The plan's directory on the notes branch, which its page is published under.
      """
  
  
> @dataclass(kw_only=True)
> class SiteSection[SectionCard: ProgressCard](ABC):
      """
      One part of the site: the pages it writes under the site's root, and the card that
      stands for it on the page above: a repository's on the hub, or the whole site's.
      """
  
      address: SiteAddress
      """
      The address the whole site is served from, which every link is built on.
      """
  
      pull_request_source: PullRequestSource
      """
      Where the live pull request state comes from.
      """
  
      built_at: datetime = field(default_factory=lambda: datetime.now(UTC), kw_only=True)
      """
      When the site is built, which every plan page shows as its last refresh.
      """
  
      @property
      def stylesheet_url(self) -> str:
          """
          The address of the site's one stylesheet, which every page links.
          """
          return f"{self.address.hub_url}{SiteFile.STYLESHEET}"
  
      @abstractmethod
      def build(self, *, output: Path) -> SectionCard:
          """
          Render this part of the site.
  
          :param output: The site's root directory.
          :return: The card summing this part up.
          """
  
      @staticmethod
      def write_page(*, directory: Path, html: str) -> None:
          """
          :param directory: The directory the page is served from.
          :param html: The page's rendered HTML.
          """
          directory.mkdir(parents=True, exist_ok=True)
          TextFile(path=directory / SiteFile.PAGE).write(text=html)
  
  
  @dataclass(kw_only=True)
  class RepositorySite(SiteSection[RepositorySummary]):
      """
      One repository's plans: their pages plus the index linking them.
      """
  
      notes: NotesBranch
      """
```

## Place 7

`packages/hub/src/basstler/plan_site/cards.py`

```python
      """
  
  
  class RefreshSource(StrEnum):
      """
      Where the states a plan page shows were last read from, as the page words it.
      """
  
      BUILD = "from the site build"
      """
      The build read them; the browser has not, or found nothing to read.
      """
  
      LIVE = "live from GitHub"
      """
      The browser read every pull request from GitHub.
      """
  
      REFUSED = "from the site build; GitHub refused the live check"
      """
      The browser asked GitHub, which refused or did not answer, as when the viewer's
      hourly limit is spent.
      """
  
  
> @dataclass(kw_only=True)
> class DependencyChip:
      """One ready-to-render ``needs`` chip on an item's card - see
      :attr:`ItemCard.dependency_chips`."""
  
      dependency: Dependency
      """The dependency the chip stands for."""
  
      tooltip: str
      """The chip's hover title: the dependency's title, plus the plan holding
      it and its live state when that plan isn't this one, the plan's title for
      a plan depended on as a whole, or the raw entry if it doesn't resolve at
      all."""
  
      card_url: str | None = None
      """Where the dependency is shown: an anchor on this page for an item of
      this plan, that card on its own plan's page, or the page of a plan
      depended on as a whole - ``None`` when the entry resolves to nothing, or
      that page has no known address."""
  
      draft_pull_request: PullRequestReference | None = None
      """
      The open draft pull request that alone keeps the dependency from being ready, or
      ``None`` when no draft does.
      """
  
      @classproperty
      def tooltip_separator(cls) -> str:
          """Joins the parts of a cross-plan chip's hover title."""
          return " · "
  
      @classmethod
      def from_dependency(
          cls, *, dependency: Dependency, published_plan_pages: PublishedPlanPages | None
      ) -> DependencyChip:
          """Build the chip for a dependency, resolved or not.
  
          :param dependency: The dependency this chip stands for.
          :param published_plan_pages: Where other plans' pages are published, or
              ``None`` when plan pages have no known address.
          """
          if isinstance(dependency, DependencyWithoutTarget):
              return cls.unresolved(dependency=dependency)
          if isinstance(dependency, PlanDependency):
              return cls.from_plan_dependency(
                  dependency=dependency, published_plan_pages=published_plan_pages
              )
          return cls.from_item_dependency(
              dependency=dependency, published_plan_pages=published_plan_pages
          )
  
      @classmethod
      def unresolved(cls, *, dependency: DependencyWithoutTarget) -> DependencyChip:
          """Build the chip for a ``depends_on`` entry nothing resolves, or whose notes
          were not read.
  
```

## Place 8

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

## Place 9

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

## Place 10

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

## Place 11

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

## Place 12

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

## Place 13

`packages/plan/src/basstler/plan/deferred_dependencies.py`

```python
                  for entry in deferred_item.depends_on
              ),
          )
  
      @property
      def text(self) -> str:
          """
          The pair as one line, each item but the dependent named as the dependent's
          manifest writes it.
          """
          dependent_plan_id = self.dependent.plan_id
          deferred_dependencies = ", ".join(
              reference.written_in(plan_id=dependent_plan_id).text
              for reference in self.deferred_dependencies
          )
          return (
              f"{self.dependent.text} depends on "
              f"{self.deferred.written_in(plan_id=dependent_plan_id).text}, which is deferred and "
              f"depends on {deferred_dependencies or 'nothing'}"
          )
  
  
  # %% the report
  
  
> @dataclass(kw_only=True)
> class DeferredDependencyReport:
      """
      The items depending on a deferred item that a plan leaves: its own, and those of
      other plans that depend on its deferred items.
      """
  
      plan: Plan
      """
      The plan reported on.
      """
  
      plan_directory: PlanDirectory | None = None
      """
      The other plans, or ``None`` to report only the plan's own items.
      """
  
      @cached_property
      def deferred_dependencies(self) -> list[DeferredDependency]:
          """
          Every pair: the plan's own items in manifest order, then other plans' items.
          """
          return [*self.dependents_in_plan, *self.dependents_in_other_plans]
  
      @property
      def dependents_in_plan(self) -> list[DeferredDependency]:
          """
          The plan's own items that depend on a deferred item of any plan, named alone or
          through a plan whose every item is deferred.
          """
          resolver = DependencyResolver(
              plan=self.plan, plan_directory=self.plan_directory
          )
          return [
              DeferredDependency.from_deferred_item(
                  dependent=ItemReference(
                      item_identifier=item.identifier, plan_id=self.plan.id
                  ),
                  deferred_item=item_dependency.item,
                  plan=item_dependency.plan,
                  notes_repository=item_dependency.reference.notes_repository,
              )
              for item in self.plan.items
              for dependency in resolver.dependencies_of(item=item)
              if dependency.is_deferred
              for item_dependency in dependency.item_dependencies
          ]
  
      @property
      def dependents_in_other_plans(self) -> list[DeferredDependency]:
          """
          Other plans' items that depend on a deferred item of the plan, or on the whole
          plan once it is deferred.
          """
          if self.plan_directory is None:
              return []
```

## Place 14

`packages/plan/src/basstler/plan/model_scale_store.py`

```python
  from basstler.plan.model_scale import ModelScaleSetting
  from basstler.plan.notes_document import NotesDocumentStore
  
  
  @dataclass(frozen=True)
  class ModelScaleStore(NotesDocumentStore[ModelScaleSetting]):
      """
      Reads and writes the model-scale setting every person on a notes branch reads until
      they pick their own.
      """
  
      @classproperty
      def document_path(cls) -> PurePosixPath:
          return PurePosixPath(ProjectLocation.MODEL_SCALE)
  
      @classmethod
      def for_session(cls, project_root: Path, client: GitHubAttemptClient) -> Self:
          """
          :param project_root: The clone whose settings say where the notes are.
          :param client: Asks GitHub whose credential the session holds.
          :return: The store of the account the session works as; the branch's default
              store when GitHub does not say who that is.
          """
          login = GitIdentityRecord.of_session(
              project_root=project_root, environment=os.environ, client=client
>         ).login
          branch = cls.from_project_root(project_root).branch
          if login is None:
              return cls(branch)
          return PersonalModelScaleStore(branch, login)
  
      def read_in_force(self) -> ModelScaleSetting:
          """
          Fetch the notes branch, then read this store's setting.
  
          :raises NotesBranchMissingError: If no remote has the notes branch.
          :return: The setting this store holds; the branch's default when it holds none.
          """
          self.branch.fetch()
          if self.has_fetched_document():
              return self.read_fetched()
          return ModelScaleStore(self.branch).read_fetched()
  
  
  @dataclass(frozen=True)
  class PersonalModelScaleStore(ModelScaleStore):
      """
      Reads and writes the model-scale setting one person picked on a notes branch shared
      with others.
      """
  
      login: str
      """
      The GitHub login of the person the setting belongs to.
      """
  
      @property
      def document_path(self) -> PurePosixPath:
          return PurePosixPath(
              ProjectLocation.PERSONAL_MODEL_SCALES
          ) / ModelScaleSetting.personal_file_name(self.login)
  
```

## Place 15

`packages/plan/src/basstler/plan/exceptions.py`

```python
  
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
  
  
> @dataclass(kw_only=True)
> class UnknownRecommendedModel(ValidationProblem):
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
  
  
  @dataclass(kw_only=True)
  class UnknownManifestValue(ValidationProblem):
      """
      A ``kind``, ``focus``, ``size``, ``verdict`` or ``difficulty`` holds a value outside
      those it accepts.
      """
  
      key: ManifestKey
      """
      The key holding the value.
      """
  
      value: Any
      """
      Whatever the key actually held.
      """
  
      item_identifier: str | None
      """
      The offending item's effective id, or ``None`` when the plan itself holds it.
      """
  
      def error_message(self) -> str:
          owner = (
              "the plan" if self.item_identifier is None else repr(self.item_identifier)
          )
          return f"{owner} has unknown {self.key.key} {self.value!r}"
  
  
  @dataclass(kw_only=True)
  class MissingRequiredKey(ValidationProblem):
      """
```

## Place 16

`packages/hub/src/basstler/plan_site/local_server.py`

```python
          if isinstance(response.failure, GitHubRequestFailed):
              self.send_error(response.failure.status)
              return
          if response.failure is not None:
              self.send_error(HTTPStatus.BAD_GATEWAY)
              return
          self.send_json(response.body)
  
      def send_json(self, body: object) -> None:
          """
          :param body: What to answer with, written as JSON.
          """
          encoded = json.dumps(body).encode()
          self.send_response(HTTPStatus.OK)
          self.send_header("Content-Type", "application/json")
          self.send_header("Content-Length", str(len(encoded)))
          self.end_headers()
          self.wfile.write(encoded)
  
      def send_page(self, status: HTTPStatus, page: str) -> None:
          """
          :param status: The answer's status.
          :param page: The built page, which the build's status is added to.
          """
          site = self.server.site
>         state = site.state
          build_status = TemplatePage.render_named_template(
              SiteTemplate.LOCAL_BUILD_STATUS.name,
              built_at=(
                  site.built_at.astimezone().strftime("%Y-%m-%d %H:%M:%S")
                  if site.built_at is not None
                  else None
              ),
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
          encoded = BuiltPage(page).with_build_status(build_status).encode()
          self.send_response(status)
          self.send_header("Content-Type", "text/html; charset=utf-8")
          self.send_header("Content-Length", str(len(encoded)))
          self.end_headers()
          self.wfile.write(encoded)
  
```

## Place 17

`packages/notes/tests/setup/test_notes_checks.py`

```python
      ),
      pytest.param(UPSTREAM_CONFIGURATION.encode("utf-8-sig"), id="byte order mark"),
  ]
  """
  What a ``stack.toml`` can hold that nothing reading it can use.
  """
  
  
  @pytest.mark.parametrize("content", BROKEN_STACK_CONFIGURATIONS)
  def test_a_project_configuration_nothing_can_use_is_named(
      content: bytes, notes_repository: ScratchRepository
  ):
      """
      The line naming the upstream is there, but may not be taken for an answer.
      """
      path = ProjectLocation.PROJECT_STACK_CONFIGURATION
      notes_repository.write(relative_path=path, content="")
      (notes_repository.project_root / path).write_bytes(content)
  
      with pytest.raises(UnusableStackConfigurationError) as raised:
          StackUpstreamCheck().result(clone=clone_of(notes_repository))
  
      assert raised.value.path == path.value
  
  
> def test_a_notes_configuration_nothing_can_use_is_named(
      notes_repository: ScratchRepository,
  ):
      """
      By its path on the notes branch.
      """
      path = ProjectLocation.PERSONAL_STACK_CONFIGURATION
      notes_repository.update_notes_branch_file(
          relative_path=path, content=f"{UPSTREAM_CONFIGURATION}[broken\n"
      )
  
      with pytest.raises(UnusableStackConfigurationError) as raised:
          StackUpstreamCheck().result(clone=clone_of(notes_repository))
  
      assert raised.value.path == path.value
  
```

## Place 18

`test_support/basstler_testing/scratch_repository.py`

```python
          ["git", "init", "--quiet", "--bare", str(path)],
          check=True,
          capture_output=True,
      )
      return path
  
  
  def write_scratch_git_settings(checkout: Path) -> None:
      """
      Give a repository :data:`SCRATCH_IDENTITY`, and turn off what a throwaway repository
      has no use for.
  
      :param checkout: The repository's working tree, already initialized.
      """
      # Written as text because a git run for each setting is slow on Windows. Signing would
      # need a reachable signing service, and upkeep starts a program after every commit.
      settings = TextFile(path=checkout / ".git" / "config")
      settings.write(
          text=f"{settings.read()}"
          f"[user]\n\tname = {SCRATCH_IDENTITY.name}\n\temail = {SCRATCH_IDENTITY.email}\n"
          "[commit]\n\tgpgsign = false\n"
          "[maintenance]\n\tauto = false\n"
      )
  
  
> @dataclass(kw_only=True)
> class ScratchClone:
      """
      A clone a test works in.
      """
  
      project_root: Path
      """
      The clone's own directory.
      """
  
      def lock_reference(self, *, reference: str) -> None:
          """
          Hold the lock git takes on a reference while it updates it, as another git
          process doing so at the same moment does, so updating it fails.
  
          :param reference: The full reference, such as ``refs/heads/main``.
          """
          lock = self.project_root / ".git" / f"{reference}.lock"
          lock.parent.mkdir(parents=True, exist_ok=True)
          TextFile(path=lock).write(text="")
  
  
  @dataclass(kw_only=True)
  class ScratchRepository(ScratchClone):
      """
      A scratch project root, a bare repository standing in for its notes remote, and the
      git operations the hook tests perform on the pair.
      """
  
      notes_remote_path: Path
      """
      The bare repository the notes branch is pushed to and fetched from.
      """
  
      work_remote_path: Path | None = None
      """
      The bare repository standing in for the project's own remote, created only by
      :meth:`serve_origin_as`, so a test that names no ``origin`` has none.
      """
  
      @property
      def checkout_root(self) -> Path:
          """
          The scratch basstler checkout the plugin under test sits in, beside the project.
          """
          return self.project_root.parent / "basstler-checkout"
  
      @property
      def package_declaration(self) -> Path:
          """
          The scratch checkout's ``basstler`` distribution metadata, which a checkout's
          requirements are read from.
          """
          return self.checkout_root / PackageLocation.META_PACKAGE_METADATA.relative_to(
              PackageLocation.SOURCE_TREE
```

## Place 19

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

## Place 20

`packages/hub/src/basstler/plan_site/hub_page.py`

```python
      """
      What a day's queue picks its tasks by.
      """
  
      plan_time_attribute: type[PlanTimeAttribute] = field(
          default=PlanTimeAttribute, init=False
      )
      """
      The attribute marking the time the ranking was built, which the site's digest
      leaves out.
      """
  
      ranking_build_time_key: str = field(default="built_at", init=False)
      """
      The key the ranking's file holds :attr:`Recommendations.built_at` under.
      """
  
      local_build_attribute: type[LocalBuildAttribute] = field(
          default=LocalBuildAttribute, init=False
      )
      """
      The attributes of the build status the local server puts on every page.
      """
  
  
> @dataclass(kw_only=True)
> class LiveProgressPage(TemplatePage, ABC):
      """
      A site page whose progress cards its script recounts from GitHub's live pull
      request states.
      """
  
      api_root: str = field(default=GitHubAddress.API, kw_only=True)
      """
      Where the page's script reads GitHub's REST API.
      """
  
      def render_template(self, **context: Any) -> str:
          """
          :meth:`TemplatePage.render_template`, also passing the recounting scripts and
          the :class:`HubPageVocabulary` they are written with.
          """
          return super().render_template(
              vocabulary=HubPageVocabulary(api_root=self.api_root),
              live_state_script_template=SiteTemplate.LIVE_STATE_SCRIPT.name,
              live_progress_script_template=SiteTemplate.LIVE_PROGRESS_SCRIPT.name,
              **context,
          )
  
  
  @dataclass(kw_only=True)
  class HubPage(LiveProgressPage):
      """
      The hub page: a card per registered repository, and the ranking of what to work on
      next when the site publishes one.
      """
  
      site: SiteSummary
      """
      The whole site, whose repositories are listed in the order they should appear.
      """
  
      stylesheet_url: str
      """
      The address of the site's :class:`SiteStylesheet`.
      """
  
      ranking_panel: RankingPanel | None = field(default=None, kw_only=True)
      """
      The ranking of what to work on next, ``None`` when the site publishes none.
      """
  
      @classproperty
      def template(cls) -> str:
          return SiteTemplate.HUB.name
  
      def render(self) -> str:
          """
          :return: The rendered HTML page.
          """
          return self.render_template(
```

## Place 21

`packages/orchestration/src/basstler/orchestration/command_line.py`

```python
  
  class OrchestrationExitCode(ExitCode):
      """
      What a ``basstler orchestration`` command's exit status means.
      """
  
      SUCCESS = 0
      """
      The command did what it was asked.
      """
  
  
  # %% the commands
  
  orchestration_app = App(
      name=OrchestrationCommand.group,
      help="Print the delegation an orchestrator session's children carry.",
  )
  """
  The ``orchestration`` command group.
  """
  
  
  @orchestration_app.command(name=OrchestrationCommand.DELEGATION)
  def print_delegation(
>     orchestrator_session: str, *, reserved_decision: tuple[str, ...] = ()
  ) -> OrchestrationExitCode:
      """
      Print the delegation to append to the system prompt of a session the orchestrator
      starts.
  
      :param orchestrator_session: The orchestrator session's id.
      :param reserved_decision: A decision the project reserves to the user beyond the
          built-in ones; repeatable.
      :return: :attr:`OrchestrationExitCode.SUCCESS`; a failure raises instead.
      """
      logger.info(
          Delegation(
              CloudSession(orchestrator_session), reserved_decision
          ).system_prompt_text
      )
      return OrchestrationExitCode.SUCCESS
  
```

## Place 22

`packages/github/src/basstler/github/pull_request_state.py`

```python
          read_failure = live_pull_requests.read_failures.get(
              Repository.parse(text=repository)
          )
          if isinstance(read_failure, GitHubRateLimitReached):
              return LiveState.NOT_CHECKED
          if read_failure is not None:
              return LiveState.REPOSITORY_UNREADABLE
          repository_pull_requests = live_pull_requests.pull_requests_by_repository.get(
              repository, {}
          )
          pull_request = repository_pull_requests.get(str(pull_request_number))
          if pull_request is None:
              return LiveState.NOT_FOUND
          if pull_request.was_merged:
              return LiveState.MERGED
          if pull_request.state is RestPullRequestState.CLOSED:
              return LiveState.CLOSED_UNMERGED
          if pull_request.draft:
              return LiveState.OPEN_DRAFT
          return LiveState.OPEN_READY
  
  
  # %% pr_data.json records
  
  
> @dataclass(kw_only=True)
> class PullRequestRecord:
      """
      The live GitHub state of one pull request, as gathered by the skill.
      """
  
      state: RestPullRequestState
      """
      GitHub's own coarse-grained state.
      """
  
      draft: bool = False
      """
      Whether the pull request is currently a draft.
      """
  
      merged_at: datetime | None = None
      """
      The pull request's merge timestamp, or ``None`` if GitHub never recorded a merge
      through its own merge API.
      """
  
      labels: list[str] = field(default_factory=list)
      """
      The pull request's raw GitHub labels, including ones this codebase does not know;
      :attr:`identified_labels` holds those it recognizes, such as the
      :attr:`GitHubLabel.MERGED` label :meth:`was_merged` reads.
      """
  
      upstream_link: str | None = None
      """
      The URL of the upstream pull request a maintenance pass linked in the pull request's
      description, ``None`` while none is linked.
      """
  
      head_commit: str | None = None
      """
      The commit the pull request's head branch points at, ``None`` when the source it was
      read from does not say.
      """
  
      assignees: list[str] = field(default_factory=list)
      """
      The logins of the accounts the pull request is assigned to.
      """
  
      base: str | None = None
      """
      The branch the pull request merges into, ``None`` when the source it was read from
      does not say.
      """
  
      title: str | None = None
      """
      The pull request's title, ``None`` when the source it was read from does not say.
      """
```

## Place 23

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

## Place 24

`packages/plan/src/basstler/plan/exceptions.py`

```python
  
  @dataclass(kw_only=True)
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
  
  
> @dataclass(kw_only=True)
> class InvalidExternalDependencies(ValidationProblem):
      """
      An item's ``external_dependencies`` isn't a list of records of items left out of the
      plan's handover.
      """
  
      item_identifier: str
      """
      The offending item's effective id.
      """
  
      actual: Any
      """
      The list, or the entry of it, that is not what ``external_dependencies`` holds.
      """
  
      def error_message(self) -> str:
          return (
              f"item {self.item_identifier!r} external_dependencies must be a list of "
              f"records of the items stacked on, got {self.actual!r}"
          )
  
  
  @dataclass(kw_only=True)
  class InvalidSources(ValidationProblem):
      """
      An item's ``sources`` isn't a list of pages, each with a title and a web address.
      """
  
      item_identifier: str
      """
      The offending item's effective id.
      """
  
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
```

## Place 25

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

## Place 26

`packages/plan/src/basstler/plan/exceptions.py`

```python
      """
  
      item_identifier: str
      """
      The offending item's effective id.
      """
  
      key: ManifestKey
      """
      The key the item must set.
      """
  
      def error_message(self) -> str:
          return f"new item {self.item_identifier!r} has no {self.key.key}"
  
      def suggest_correction(self) -> str:
          """
          :meth:`ValidationProblem.suggest_correction`, for the missing key.
          """
          return (
              f"set {self.key.key} in plan.yaml (see plugin/skills/plan-create/"
              "plan-schema.md), or leave it out of the playbook's new item requirements"
          )
  
  
> @dataclass(kw_only=True)
> class InvalidFocus(ValidationProblem):
      """
      A plan's ``focus`` is not a list of area names, or an item's is neither an area name
      nor a list.
      """
  
      value: Any
      """
      Whatever ``focus`` actually held.
      """
  
      item_identifier: str | None
      """
      The offending item's effective id, or ``None`` when the plan itself holds it.
      """
  
      def error_message(self) -> str:
          owner = (
              "the plan" if self.item_identifier is None else repr(self.item_identifier)
          )
          return f"{owner} has a focus of the wrong shape: {self.value!r}"
  
      def suggest_correction(self) -> str:
          """
          :meth:`ValidationProblem.suggest_correction`, for the plan's or the item's
          focus.
          """
          if self.item_identifier is None:
              return "write the plan's focus as a list, one area name per entry"
          return "give the item the name of the one area it serves"
  
  
  @dataclass(kw_only=True)
  class MalformedHandoverRecord(ValidationProblem):
      """
      A plan's ``handed_over`` is not a receiver's login with, at most, the address of the
      pull request the plan was offered in.
      """
  
      value: Any
      """
      Whatever ``handed_over`` actually held.
      """
  
      def error_message(self) -> str:
          return f"the plan's handed_over cannot be read: {self.value!r}"
  
      def suggest_correction(self) -> str:
          """
          Unlike :meth:`ValidationProblem.suggest_correction`, says how to write the
          record.
          """
          return (
              "write handed_over as a mapping of receiver_login, the receiver's GitHub "
              "login, and pull_request_url, the address of the handover pull request, if "
```

## Place 27

`packages/hub/tests/plan_site/test_release_update.py`

```python
      """
      assert ReleaseInstaller.for_running_service(None, MOVE_ARGUMENTS) is None
  
  
  def test_a_process_other_than_the_installed_service_cannot_update_it(tmp_path: Path):
      """
      A ``serve`` started by hand leaves the installed service, run by another
      interpreter, alone.
      """
      service = SystemdUserService(
          ProgramCall(str(tmp_path / "other" / "python")),
          unit_directory=tmp_path,
          search_path="",
      )
  
      assert ReleaseInstaller.for_running_service(service, MOVE_ARGUMENTS) is None
  
  
  def test_the_service_cannot_update_itself_without_a_uv(
      tmp_path: Path, monkeypatch: pytest.MonkeyPatch
  ):
      """
      Where no ``uv`` is on ``PATH`` or in basstler's home, nothing can install a release.
      """
      monkeypatch.setenv("PATH", str(tmp_path / "empty"))
>     environment = {SiteBasstlerVariable.HOME: str(tmp_path / "home")}
  
      installer = ReleaseInstaller.for_running_service(
          running_service(tmp_path), MOVE_ARGUMENTS, environment
      )
  
      assert installer is None
  
  
  def test_the_service_installs_with_the_uv_basstler_installed(
      tmp_path: Path, monkeypatch: pytest.MonkeyPatch
  ):
      """
      Without a ``uv`` on ``PATH``, the one basstler installed in its home is used, and
      the release goes into the service's environment there.
      """
      monkeypatch.setenv("PATH", str(tmp_path / "empty"))
      home = tmp_path / "home"
      programs = home / BasstlerHomeLocation.INSTALLED_UV
      programs.mkdir(parents=True)
      uv = programs / ("uv.exe" if sys.platform == "win32" else "uv")
      uv.touch(mode=0o755)
      environment = {SiteBasstlerVariable.HOME: str(home)}
  
      installer = ReleaseInstaller.for_running_service(
          running_service(tmp_path), MOVE_ARGUMENTS, environment
      )
  
      assert installer == ReleaseInstaller(
          running_service(tmp_path),
          uv,
          ServiceEnvironment(home / BasstlerHomeLocation.SERVICE_ENVIRONMENT),
          MOVE_ARGUMENTS,
      )
  
  
  def test_basstler_home_is_in_the_user_data_directory_where_no_variable_names_it(
      tmp_path: Path,
  ):
      """
      Unnamed, basstler's home is where its shell configuration puts it.
      """
      environment = {UserDirectoryVariable.DATA_HOME.variable: str(tmp_path)}
  
      assert ServiceEnvironment.basstler_home(environment) == (
          tmp_path / BasstlerHomeLocation.HOME_UNDER_DATA
      )
  
  
  # %% the update's progress
  
  
  @dataclass(frozen=True)
  class InstallerOfPythonCalls(ReleaseInstaller):
      """
      An installer whose steps are Python one-liners ending with the given exit codes,
```

## Place 28

`packages/hub/src/basstler/plan_site/__main__.py`

```python
          return cls(
              directory_name=directory.name,
              manifest=yaml.safe_load(
                  TextFile(path=directory / PlanDocument.MANIFEST).read()
              ),
              roadmap_text=TextFile(path=roadmap).read() if roadmap.exists() else "",
          )
  
      @classmethod
      def every_plan_in(cls, *, plans_directory: Path) -> list[PlanSource]:
          """
          Read every plan under a ``plans`` directory, in directory-name order.
  
          :param plans_directory: The directory holding one subdirectory per plan.
          :return: Each subdirectory that carries a manifest.
          """
          return [
              cls.from_directory(directory=manifest.parent)
              for manifest in sorted(plans_directory.glob(f"*/{PlanDocument.MANIFEST}"))
          ]
  
  
  # %% the site
  
  
> @dataclass(kw_only=True)
> class PublishedPlan:
      """
      One plan rendered to its page, with the entry the index lists it under.
      """
  
      page: RenderedPlanPage
      """
      The plan's rendered page.
      """
  
      summary: PlanSummary
      """
      The plan's card on its repository's index.
      """
  
      dependencies: DependencyResolver
      """
      The plan with its dependencies resolved, every item holding the live state the
      page shows.
      """
  
      directory_name: str
      """
      The plan's directory on the notes branch, which its page is published under.
      """
  
  
  @dataclass(kw_only=True)
  class SiteSection[SectionCard: ProgressCard](ABC):
      """
      One part of the site: the pages it writes under the site's root, and the card that
      stands for it on the page above: a repository's on the hub, or the whole site's.
      """
  
      address: SiteAddress
      """
      The address the whole site is served from, which every link is built on.
      """
  
      pull_request_source: PullRequestSource
      """
      Where the live pull request state comes from.
      """
  
      built_at: datetime = field(default_factory=lambda: datetime.now(UTC), kw_only=True)
      """
      When the site is built, which every plan page shows as its last refresh.
      """
  
      @property
      def stylesheet_url(self) -> str:
          """
          The address of the site's one stylesheet, which every page links.
          """
          return f"{self.address.hub_url}{SiteFile.STYLESHEET}"
```

## Place 29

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

## Place 30

`packages/recommender/src/basstler/recommender/exceptions.py`

```python
              f"the size buckets count {points} points, not each more than the one before"
          )
  
      def suggest_correction(self) -> str:
          return "give each bucket more points than the one before it"
  
  
  @dataclass(kw_only=True)
  class SizeWithoutBucket(PolicyViolation):
      """
      Raised when the last size bucket ends, so the largest changes fall in none.
      """
  
      largest_bucket_name: str
      """
      The name of the last bucket, which ends.
      """
  
      def error_message(self) -> str:
          return f"the last size bucket, {self.largest_bucket_name}, ends"
  
      def suggest_correction(self) -> str:
          return f"leave most_changed_lines out of {self.largest_bucket_name}"
  
  
> @dataclass(kw_only=True)
> class EmptyWorkMatcher(PolicyViolation):
      """
      Raised when a work matcher names no repository, path, label or keyword, so it
      matches no work.
      """
  
      def error_message(self) -> str:
          return "a work matcher names no repository, path pattern, label or keyword"
  
      def suggest_correction(self) -> str:
          return (
              "give it a repository, path pattern, label or keyword, or remove its owner"
          )
  
  
  @dataclass(kw_only=True)
  class UndeclaredFocusArea(PolicyViolation):
      """
      Raised when a weekly target or a topic names a focus area the policy's own
      ``focus_areas`` do not declare, so no item can serve it.
      """
  
      focus_area_names: tuple[str, ...]
      """
      The area names a weekly target or a topic gives that the policy does not declare.
      """
  
      declared_area_names: tuple[str, ...]
      """
      The names of the areas the policy declares.
      """
  
      def error_message(self) -> str:
          return (
              "a weekly target or a topic names focus areas the policy does not "
              f"declare: {', '.join(self.focus_area_names)}"
          )
  
      def suggest_correction(self) -> str:
          declared = ", ".join(self.declared_area_names) or "none so far"
          return (
              f"name one of the policy's focus areas ({declared}), or declare the area "
              "under focus_areas"
          )
  
  
  # %% what a ranked task lacks
  
  
  @dataclass(kw_only=True)
  class ItemLacksRankingKey(DataclassException):
      """
      Raised as a finding when a plan item sets no value for a key the ranking compares.
      """
  
```

## Place 31

`packages/plan/src/basstler/plan/exceptions.py`

```python
  
  @dataclass(kw_only=True)
  class InvalidSources(ValidationProblem):
      """
      An item's ``sources`` isn't a list of pages, each with a title and a web address.
      """
  
      item_identifier: str
      """
      The offending item's effective id.
      """
  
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
  
  
> @dataclass(kw_only=True)
> class UnknownDependency(ValidationProblem):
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
```

## Place 32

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

## Place 33

`packages/plan/src/basstler/plan/exceptions.py`

```python
  
  
  @dataclass(kw_only=True)
  class ValidationProblem(DataclassException):
      """A single problem found while validating a plan.yaml - see plan-schema.md.
  
      One subclass per validation rule, carrying the fields that rule cares about;
      :class:`PlanValidator` raises them together as one :class:`PlanValidationError`.
      """
  
      def suggest_correction(self) -> str:
          """
          No validation rule suggests a correction of its own.
          """
          return ""
  
      @property
      def item_blocker(self) -> str | None:
          """
          What the plan's page shows as a blocker on the offending item, which publishes
          the plan anyway; ``None`` when the problem leaves the plan out.
          """
          return None
  
  
> @dataclass(kw_only=True)
> class InvalidManifestRoot(ValidationProblem):
      """The manifest didn't parse to a mapping - an empty file (``yaml.safe_load``
      returns ``None``) or a manifest whose top level is a list or scalar."""
  
      actual_value: Any
      """
      Whatever the manifest actually parsed to.
      """
  
      def error_message(self) -> str:
          return f"plan.yaml must parse to a mapping, got {type(self.actual_value).__name__}: {self.actual_value!r}"
  
  
  @dataclass(kw_only=True)
  class InvalidSchemaVersion(ValidationProblem):
      """
      The manifest's ``schema_version`` is missing or not :attr:`supported_version`.
      """
  
      actual_value: Any
      """
      Whatever ``schema_version`` actually held.
      """
  
      @classproperty
      def supported_version(cls) -> int:
          """
          The only ``schema_version`` a plan.yaml may declare.
          """
          return 1
  
      def error_message(self) -> str:
          return (
              f"schema_version must be {self.supported_version}, "
              f"got {self.actual_value!r}"
          )
  
  
  @dataclass(kw_only=True)
  class InvalidLandedItemCount(ValidationProblem):
      """
      The manifest's ``landed_item_count`` is not a whole number of at least zero.
      """
  
      actual_value: Any
      """
      Whatever ``landed_item_count`` actually held.
      """
  
      def error_message(self) -> str:
          return (
              f"landed_item_count must be a whole number of at least 0, "
              f"got {self.actual_value!r}"
          )
  
```

## Place 34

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

## Place 35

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

## Place 36

`packages/hub/src/basstler/plan_site/__main__.py`

```python
      def content_of(*, path: Path) -> bytes:
          """
          :param path: A built file.
          :return: Its content without the build time, so a build that changed nothing
              else has the published digest and skips the deploy.
          """
          content = SiteDigest.build_time_pattern.sub(b"", path.read_bytes())
          if path.name != SiteFile.RECOMMENDATIONS.name:
              return content
          ranking = Recommendations.from_json(data=json.loads(content))
          undated = dataclasses.replace(ranking, built_at=DIGESTED_BUILD_TIME)
          return json.dumps(undated.to_json()).encode()
  
      def write(self) -> None:
          """
          Write :attr:`value` to the site's :attr:`SiteFile.DIGEST`.
          """
          TextFile(path=self.site_directory / SiteFile.DIGEST).write(
              text=f"{self.value}\n"
          )
  
  
  # %% a plan as the notes branch stores it
  
  
> @dataclass(kw_only=True)
> class PlanSource:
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
      def from_directory(cls, *, directory: Path) -> PlanSource:
          """
          Read one plan's directory.
  
          :param directory: The directory holding the plan's manifest.
          :return: The plan's source.
          """
          roadmap = directory / PlanDocument.ROADMAP
          return cls(
              directory_name=directory.name,
              manifest=yaml.safe_load(
                  TextFile(path=directory / PlanDocument.MANIFEST).read()
              ),
              roadmap_text=TextFile(path=roadmap).read() if roadmap.exists() else "",
          )
  
      @classmethod
      def every_plan_in(cls, *, plans_directory: Path) -> list[PlanSource]:
          """
          Read every plan under a ``plans`` directory, in directory-name order.
  
          :param plans_directory: The directory holding one subdirectory per plan.
          :return: Each subdirectory that carries a manifest.
          """
          return [
              cls.from_directory(directory=manifest.parent)
              for manifest in sorted(plans_directory.glob(f"*/{PlanDocument.MANIFEST}"))
          ]
  
  
  # %% the site
  
  
  @dataclass(kw_only=True)
```

## Place 37

`packages/hub/src/basstler/plan_site/hub_page.py`

```python
  @dataclass(kw_only=True)
  class LiveProgressPage(TemplatePage, ABC):
      """
      A site page whose progress cards its script recounts from GitHub's live pull
      request states.
      """
  
      api_root: str = field(default=GitHubAddress.API, kw_only=True)
      """
      Where the page's script reads GitHub's REST API.
      """
  
      def render_template(self, **context: Any) -> str:
          """
          :meth:`TemplatePage.render_template`, also passing the recounting scripts and
          the :class:`HubPageVocabulary` they are written with.
          """
          return super().render_template(
              vocabulary=HubPageVocabulary(api_root=self.api_root),
              live_state_script_template=SiteTemplate.LIVE_STATE_SCRIPT.name,
              live_progress_script_template=SiteTemplate.LIVE_PROGRESS_SCRIPT.name,
              **context,
          )
  
  
> @dataclass(kw_only=True)
> class HubPage(LiveProgressPage):
      """
      The hub page: a card per registered repository, and the ranking of what to work on
      next when the site publishes one.
      """
  
      site: SiteSummary
      """
      The whole site, whose repositories are listed in the order they should appear.
      """
  
      stylesheet_url: str
      """
      The address of the site's :class:`SiteStylesheet`.
      """
  
      ranking_panel: RankingPanel | None = field(default=None, kw_only=True)
      """
      The ranking of what to work on next, ``None`` when the site publishes none.
      """
  
      @classproperty
      def template(cls) -> str:
          return SiteTemplate.HUB.name
  
      def render(self) -> str:
          """
          :return: The rendered HTML page.
          """
          return self.render_template(
              site=self.site,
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
```

## Place 38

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

## Place 39

`packages/plan/src/basstler/plan/size_limits.py`

```python
      One measure a document holds more of than its limit allows.
      """
  
      measure: DocumentMeasure
      """
      What was counted.
      """
  
      location: DocumentLocation
      """
      Where in the document it was counted.
      """
  
      measured: int
      """
      How much the document holds.
      """
  
      def __str__(self) -> str:
          return (
              f"{self.location}: {self.measured} {self.measure.description}, "
              f"over the limit of {self.measure.maximum}"
          )
  
  
> @dataclass(kw_only=True)
> class RoadmapFormatViolation(Violation):
      """
      A roadmap line that is neither the title, an entry, nor an entry's continuation.
      """
  
      line_number: int
      """
      The line's number, counted from one.
      """
  
      line: str
      """
      The line as written.
      """
  
      def __str__(self) -> str:
          return (
              f"roadmap line {self.line_number} is not a '- ' entry or its indented "
              f"continuation: {self.line[:80]!r}"
          )
  
  
  @dataclass(frozen=True)
  class DocumentSummary:
      """
      How a refusal names a document, and what it tells the author to keep.
      """
  
      description: str
      """
      The document, as a phrase.
      """
  
      content_to_keep: str
      """
      What the document is for, which is all it should hold.
      """
  
  
  class LimitedDocument(DocumentSummary, Enum):
      """
      A document the limits are enforced on, with what to keep when it is refused.
      """
  
      PLAN = ("the plan", "the next step, what blocks it and the plan's standing rules")
      """
      A plan's manifest and roadmap.
      """
  
      PROGRESS_NOTES = ("the progress notes", "the plan, what is done and what is next")
      """
      A pull request's progress notes.
      """
  
  
```

## Place 40

`packages/stack/src/basstler/stack/model.py`

```python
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
  
      branch: str
      """The branch to build on, which is the named parent itself when nothing carries it."""
  
      situation: ParentSituation
      """What became of the named parent."""
  
  
> @dataclass(kw_only=True)
> class Stack:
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
                  )
                  for pull_request in pull_requests
              ],
              is_merged=is_merged,
              is_contained_by=is_contained_by,
              fork_refresh=fork_refresh or ForkRefresh(),
          )
```

## Place 41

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

## Place 42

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

## Place 43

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

## Place 44

`packages/basstler/tests/hooks/test_basstler_entry_point.py`

```python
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
  
      assert result.returncode == 0, result.stderr
      assert not call_log.exists()
  
  
  # %% a clone whose declarations changed since the install
  
  
> def test_a_hook_installs_once_what_a_pull_registers(
      entry_point_repository: ScratchRepository,
      stub_bin: ExecutableStubDirectory,
      tmp_path: Path,
  ):
      """
      An entry point the clone declares since the install takes effect at the next hook,
      without a session start between them, and the hook after it installs nothing.
      """
      run_entry_point(entry_point_repository, MODULE_WITH_HELP, "--help")
      added = DatasetLocation.ENTRY_POINT_REGISTRATIONS.value / "added"
      declaration = PackageLocation.META_PACKAGE_METADATA.relative_to(
          PackageLocation.SOURCE_TREE
      )
      TextFile(path=entry_point_repository.package_declaration).write(
          text=TextFile(path=added / declaration).read()
      )
      call_log = tmp_path / "uv-calls"
      call_log.touch()
      search_path = uv_stub_path(stub_bin, tmp_path)
      installs_after_each_hook = []
  
      for _ in range(2):
          result = run_entry_point(
              entry_point_repository,
              PackageModuleCommand.hook_flag,
              MODULE_WITH_HELP,
              "--help",
              **{
                  SearchPathVariable.EXECUTABLE_SEARCH_PATH: search_path,
                  StubVariable.UV_CALL_LOG: str(call_log),
              },
          )
          assert f"basstler.{MODULE_WITH_HELP}" in result.stdout, result.stderr
          installs_after_each_hook.append(
              len(TextFile(path=call_log).read().splitlines())
          )
  
      assert installs_after_each_hook == [1, 1]
  
  
  # %% a package that cannot run
  
  
  def test_a_failed_install_is_one_line_naming_what_to_run(
      entry_point_repository: ScratchRepository,
      stub_bin: ExecutableStubDirectory,
      tmp_path: Path,
  ):
      """
      A failed install ends the hook with one line naming the command that installs it.
      """
      installed_source_file(entry_point_repository).unlink()
      search_path = {
          SearchPathVariable.EXECUTABLE_SEARCH_PATH: uv_stub_path(stub_bin, tmp_path)
      }
```

## Place 45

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

## Place 46

`packages/plan/src/basstler/plan/exceptions.py`

```python
      """
  
      claiming_items: list[str]
      """
      Every item naming it: a bare id for an item of the validated plan, a ``<plan-
      id>/<item- id>`` reference for one in another plan.
      """
  
      def error_message(self) -> str:
          return (
              f"branch {self.branch!r} is named by several items: {self.claiming_items}"
          )
  
      def suggest_correction(self) -> str:
          """
          Unlike :meth:`ValidationProblem.suggest_correction`, names the item to keep the
          branch on.
          """
          return (
              "Keep the branch on the one item that owns it; fold each other item into "
              "it, or leave the branch off that item and say in its notes that it lands "
              "there."
          )
  
  
> @dataclass(kw_only=True)
> class RemovedItemStillNamed(ValidationProblem):
      """
      A save removes an item that another plan's item still names.
      """
  
      reference_text: str
      """
      The removed item, as ``<plan-id>/<item-id>``.
      """
  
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
  
      item_identifier: str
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
  
```

## Place 47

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

## Place 48

`packages/reviews/src/basstler/upstream_reviews/report.py`

```python
  from basstler.github.review_models import (
      ReviewThread,
  )
  from basstler.upstream_reviews.failure_logs import (
      FailureLog,
      FailureLogSource,
  )
  
  # %% report
  
  
  class ReportText(StrEnum):
      """
      The fixed lines the report states rather than computes.
      """
  
      CHECKS_HEADING = "## Checks"
      NO_CHECKS = "No checks have reported."
      FAILURE_LOGS_HEADING = "## What each failed check left behind"
      REVIEWS_HEADING = "## Reviews"
      NO_REVIEWS = "No reviews submitted."
      NO_UNRESOLVED_HEADING = "## No unresolved review threads"
      NOTHING_TO_ACT_ON = "Nothing to act on."
  
  
> @dataclass(kw_only=True)
> class UpstreamPullRequestReport:
      """
      Renders a pull request's current upstream state as the markdown a session or a phone
      reads.
      """
  
      snapshot: UpstreamPullRequestSnapshot
      """
      The upstream state to describe.
      """
  
      include_resolved: bool = False
      """
      Whether threads already marked resolved are shown too.
      """
  
      failure_logs: list[FailureLog] = field(default_factory=list)
      """
      The excerpts to quote under the checks, empty where none were read.
      """
  
      def render(self) -> str:
          """:return: The report as markdown."""
          lines = [
              f"# Upstream pull request: #{self.snapshot.reference.number} {self.snapshot.title}",
              "",
              self.snapshot.reference.url,
              "",
          ]
          lines.extend(self._render_checks())
          lines.extend(self._render_failure_logs())
          lines.extend(self._render_reviews())
          lines.extend(self._render_threads())
          return "\n".join(lines)
  
      def heading(self, *, shown_count: int) -> str:
          """
          Describe the set actually being listed, not just the unresolved one.
  
          :param shown_count: How many threads the section goes on to list.
          :return: The section heading.
          """
          unresolved_count = len(self.snapshot.unresolved_threads)
          if not unresolved_count:
              return ReportText.NO_UNRESOLVED_HEADING
          if self.include_resolved:
              return f"## {shown_count} review threads, {unresolved_count} unresolved"
          return f"## {unresolved_count} unresolved review threads"
  
      @property
      def shown_threads(self) -> list[ReviewThread]:
          """:return: The threads this report lists."""
          if self.include_resolved:
              return self.snapshot.threads
          return self.snapshot.unresolved_threads
```

## Place 49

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

## Place 50

`packages/hub/tests/plan_site/test_local_site.py`

```python
      held_site.start()
  
      assert (held_site.rebuilding, len(held_rebuilds.held)) == (True, 1)
  
  
  def test_a_first_view_during_the_starting_build_waits_for_it(
      held_site: LocalSite, held_rebuilds: HeldRebuilds, numbered_build: NumberedBuild
  ):
      """
      With nothing built yet, a view waits for the build starting began instead of
      building a second time.
      """
      held_site.start()
      view = threading.Thread(target=held_site.refresh_if_stale)
      view.start()
      view.join(timeout=0.2)
      waited = view.is_alive()
  
      held_rebuilds.run()
      view.join(timeout=5)
  
      assert (waited, view.is_alive(), numbered_build.runs) == (True, False, 1)
      assert page_of(held_site) == "build 1"
  
  
> @dataclass(kw_only=True)
> class HeldBuild(SiteBuild):
      """
      Writes a page once the test lets it go on, so a test can view while it builds.
      """
  
      started: threading.Event = field(default_factory=threading.Event)
      """
      Set once a build began.
      """
  
      released: threading.Event = field(default_factory=threading.Event)
      """
      Set by the test to let the build finish.
      """
  
      def build(self, *, output: Path) -> str | None:
          self.started.set()
          self.released.wait()
          output.mkdir(parents=True)
          TextFile(path=output / "index.html").write(text="build 1")
          return None
  
  
  def test_a_first_view_while_the_starting_build_runs_waits_for_it(tmp_path: Path):
      """
      A view after the starting build began, with nothing built yet, waits for that build
      instead of answering that nothing is built.
      """
      build = HeldBuild()
      site = LocalSite(site_build=build, directory=tmp_path)
      site.start()
      build.started.wait(timeout=5)
      view = threading.Thread(target=site.refresh_if_stale)
      view.start()
      view.join(timeout=0.2)
      waited = view.is_alive()
  
      build.released.set()
      view.join(timeout=5)
  
      assert (waited, view.is_alive(), page_of(site)) == (True, False, "build 1")
  
  
  # %% a build that raises
  
  
  @dataclass(kw_only=True)
  class RaisingBuild(SiteBuild):
      """
      Raises :attr:`error` from its first build, as a full disk does, and succeeds after.
      """
  
      error: OSError = field(default_factory=lambda: OSError("No space left on device"))
      """
      What the first build raises.
```

## Place 51

`packages/reviews/src/basstler/upstream_reviews/exceptions.py`

```python
      """
  
      def error_message(self) -> str:
          return (
              f"no pull request on {self.upstream} has head "
              f"'{self.fork_owner}:{self.branch}'"
          )
  
      def suggest_correction(self) -> str:
          return (
              "The branch has most likely not been promoted upstream yet; read it once "
              "its upstream pull request is open"
          )
  
  
  # %% reading through the fork's Action
  
  
  class ActionUnavailable(UpstreamReadError, ABC):
      """
      Raised when the fork's Action cannot answer at all, as opposed to answering that the
      read failed.
      """
  
  
> @dataclass(kw_only=True)
> class ActionNotInstalled(ActionUnavailable):
      """
      Raised when a read is requested from a fork whose Action branch does not exist.
      """
  
      remote: str
      """
      The remote that was looked at.
      """
  
      def error_message(self) -> str:
          return CredentialRedaction.from_environment().redacted(
              text=f"'{self.remote}' has no {ActionBranch.NAME} branch"
          )
  
      def suggest_correction(self) -> str:
          return f"Install it with {ActionBranch.install_command}"
  
  
  @dataclass(kw_only=True)
  class ActionRunNotStarted(ActionUnavailable):
      """
      Raised when GitHub started no run for the pushed request.
      """
  
      fork: Repository | None
      """
      The fork whose Actions were to run it, when its remote names one.
      """
  
      waited: int
      """
      How many seconds passed without one.
      """
  
      def error_message(self) -> str:
          return f"no run started within {self.waited} s of the request"
  
      def suggest_correction(self) -> str:
          actions = f"{self.fork.url}/actions" if self.fork else "the fork's Actions page"
          return (
              "Actions are most likely disabled on the fork, as GitHub starts every "
              f"fork - enable them at {actions}"
          )
  
  
  @dataclass(kw_only=True)
  class ActionResultMissing(ActionUnavailable):
      """
      Raised when no run answered the request in time.
      """
  
      request_identifier: str
      """
      The request no result answered.
```

## Place 52

`packages/plan/src/basstler/plan/exceptions.py`

```python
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
  
      dependency_identifier: str
      """
      The unresolvable id named in ``depends_on``.
      """
  
      def error_message(self) -> str:
          return f"item {self.item_identifier!r} depends_on unknown id {self.dependency_identifier!r}"
  
  
> @dataclass(kw_only=True)
> class UnknownDependencyPlan(ValidationProblem):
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
      """
  
      item_identifier: str
      """
      The offending item's effective id.
      """
  
      dependency_identifier: str
      """
```

## Place 53

`packages/hub/src/basstler/plan_site/hub_page.py`

```python
              if share.stage is not ProgressStage.DONE
          ]
  
      @property
      def stage_shares_label(self) -> str | None:
          """
          The :attr:`labelled_stage_shares` as text, or ``None`` when there are none.
          """
          if not self.labelled_stage_shares:
              return None
          return self.stage_label_separator.join(
              share.label for share in self.labelled_stage_shares
          )
  
      @property
      def css_class(self) -> str:
          """
          The card's CSS class list: :attr:`card_css_class`, plus
          :attr:`complete_css_class` once every item is done.
          """
          if self.is_complete:
              return f"{self.card_css_class} {self.complete_css_class}"
          return self.card_css_class
  
  
> @dataclass(kw_only=True)
> class PlanSummary(ProgressCard):
      """
      One plan's card on its repository's index.
      """
  
      id: str
      """
      The plan's identifier: a short kebab-case slug such as ``rdr-refactor``, which is also
      its directory name and the ``<plan-id>`` a person types.
      """
  
      title: str
      """
      The plan's display title.
      """
  
      description: str
      """
      A one-line description shown under the title.
      """
  
      page_url: str | None = None
      """
      The address of the plan's page on the site, or ``None`` when it has none.
      """
  
      set_aside: SetAside | None = None
      """
      Why the whole plan is not worked on for now, ``None`` while it is.
      """
  
      @property
      def progress_label_format(self) -> str:
          if not self.total:
              return "no items yet"
          return f"{LabelPlaceholder.DONE} / {self.total} done"
  
  
  # %% the pages
  
  
  @dataclass(frozen=True, kw_only=True)
  class SkippedPage:
      """
      A part of the site the build left out, and why.
      """
  
      site_path: str
      """
      Where it would have been published below the site's address: ``owner/repo`` for a
      repository, ``owner/repo/plan-id`` for a plan.
      """
  
      reason: str
      """
```

## Place 54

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

## Place 55

`packages/reviews/src/basstler/upstream_reviews/readers.py`

```python
          open_candidates = [
              pull_request
              for pull_request in candidates
              if pull_request.state is PullRequestState.OPEN
          ]
          chosen = open_candidates or candidates
          return chosen[0].number if chosen else None
  
      def resolve_pull_request_number(self, *, branch: str) -> int:
          """
          Like :meth:`find_pull_request_number`, but a branch with no upstream pull
          request is an error.
  
          :raises UpstreamPullRequestNotFound: If the fork has no such pull request.
          """
          number = self.find_pull_request_number(branch=branch)
          if number is None:
              raise UpstreamPullRequestNotFound(
                  branch=branch,
                  upstream=self.upstream_repository,
                  fork_owner=self.fork_owner,
              )
          return number
  
  
> @dataclass(kw_only=True)
> class UpstreamPullRequestReader(PullRequestSource):
      """
      Reads one upstream pull request's checks and review state through GraphQL, which a
      runner reaches and a Claude Code session does not.
      """
  
      client: GraphQLClient
      """
      How GraphQL queries reach GitHub.
      """
  
      upstream_repository: Repository
      """
      The repository the fork's pull requests are opened against.
      """
  
      fork_owner: str
      """
      The owner whose branches this reader will claim as its own.
      """
  
      @property
      def _repository_variables(self) -> dict[str, Any]:
          """:return: The owner and name every query in this script takes."""
          return {
              QueryVariable.OWNER: self.upstream_repository.owner,
              QueryVariable.NAME: self.upstream_repository.name,
          }
  
      def pull_requests_from_branch(self, *, branch: str) -> list[BranchPullRequest]:
          data = self.client.execute(
              query=GraphQLDocument.PULL_REQUEST_FOR_BRANCH.read(),
              variables={
                  **self._repository_variables,
                  QueryVariable.HEAD_REF_NAME: branch,
              },
          )
          return PullRequestForBranchResult.from_json(data=data).pull_requests
  
      def read_current_state(
          self, *, pull_request_number: int
      ) -> UpstreamPullRequestSnapshot:
          """
          See :meth:`PullRequestSource.read_current_state`.
          """
          listing = GraphQLListing(
              query=GraphQLDocument.REVIEW_THREADS_PAGE.read(),
              read_page=lambda result: (
                  ReviewThreadsPageResult.from_json(
                      data=result, read=HasRepository(repository=self.upstream_repository)
                  ).pull_request
              ),
              connections={
                  QueryVariable.THREAD_CURSOR: lambda page: page.review_threads.page_info,
                  QueryVariable.REVIEW_CURSOR: lambda page: page.reviews.page_info,
```

## Place 56

`packages/plan/src/basstler/plan/exceptions.py`

```python
              "point each of them at the item's new <plan-id>/<item-id>, or drop it "
              "there, and save them before removing it; mark a finished item done instead"
          )
  
  
  @dataclass(kw_only=True)
  class UnknownTrack(ValidationProblem):
      """
      An item's ``track`` doesn't resolve to a declared track.
      """
  
      item_identifier: str
      """
      The offending item's effective id.
      """
  
      track: Any
      """
      Whatever ``track`` actually held.
      """
  
      def error_message(self) -> str:
          return f"item {self.item_identifier!r} has unknown track {self.track!r}"
  
  
> @dataclass(kw_only=True)
> class UnknownStatus(ValidationProblem):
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
  
  
  @dataclass(kw_only=True)
  class UnknownManifestValue(ValidationProblem):
      """
      A ``kind``, ``focus``, ``size``, ``verdict`` or ``difficulty`` holds a value outside
      those it accepts.
      """
  
      key: ManifestKey
      """
      The key holding the value.
      """
  
```

## Place 57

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

## Place 58

`packages/plan/src/basstler/plan/exceptions.py`

```python
  
  @dataclass(kw_only=True)
  class MissingPlanDirectory(ValidationProblem):
      """
      An item's ``depends_on`` reaches into another plan, with no plans directory given to
      resolve it against.
  
      Accepting it unchecked would let a reference nothing can resolve count as satisfied,
      which is the fault this form exists to remove.
      """
  
      item_identifier: str
      """
      The offending item's effective id.
      """
  
      dependency_identifier: str
      """
      The reference that could not be resolved.
      """
  
      def error_message(self) -> str:
          return f"item {self.item_identifier!r} depends_on {self.dependency_identifier!r} in another plan, but no plans directory was given to resolve it against"
  
  
> @dataclass(kw_only=True)
> class UnknownWave(ValidationProblem):
      """
      A track's ``wave`` doesn't resolve to a declared wave.
      """
  
      track_identifier: str
      """
      The offending track's id.
      """
  
      wave: Any
      """
      Whatever ``wave`` actually held.
      """
  
      def error_message(self) -> str:
          return f"track {self.track_identifier!r} has unknown wave {self.wave!r}"
  
  
  @dataclass(kw_only=True)
  class PlanInAnotherRepository(ValidationProblem):
      """
      The plan is saved from a checkout of a repository other than the one its work is
      for.
      """
  
      plan_identifier: Any
      """
      The plan's id.
      """
  
      default_repository: Repository
      """
      The repository the plan's work is for, its ``default_repository``.
      """
  
      checkout_repository: Repository
      """
      The repository the ``origin`` of the checkout saving the plan names.
      """
  
      def error_message(self) -> str:
          return (
              f"plan {self.plan_identifier!r} is for {self.default_repository} but was "
              f"to be saved from a checkout of {self.checkout_repository}"
          )
  
      def suggest_correction(self) -> str:
          """
          Unlike :meth:`ValidationProblem.suggest_correction`, names the checkout to save
          from.
          """
          return f"Save the plan from a checkout of {self.default_repository}."
  
  
```

## Place 59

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

## Place 60

`test_support/basstler_testing/fork_checkout.py`

```python
  
  UPSTREAM_BASE = "main"
  """
  The branch every stack in these tests ultimately targets.
  """
  
  # %% a real fork checkout to execute against
  
  
  class GitFileNamingRemotes(StrEnum):
      """
      The files of a clone's git directory that hold its remotes' addresses.
      """
  
      CONFIGURATION = "config"
      """
      The clone's configuration, naming each remote.
      """
  
      FETCHED_HEADS = "FETCH_HEAD"
      """
      What the last fetch brought, and from where.
      """
  
  
> @dataclass(kw_only=True)
> class ForkCheckout(ScratchClone):
      """
      A work clone plus the bare repositories standing in for its fork and its upstream.
  
      Bare repositories live at paths ending ``<owner>/<name>.git`` and are addressed as
      ``file://`` URLs, because a remote is matched by the repository its URL names and a
      plain local path deliberately names none.
      """
  
      fork_path: Path
      """
      The bare repository the fork remote points at.
      """
  
      upstream_path: Path
      """
      The bare repository the upstream remote points at.
      """
  
      @classmethod
      def create(cls, *, parent_directory: Path) -> ForkCheckout:
          """
          Build a checkout with both remotes wired up and ``main`` published to each.
  
          :param parent_directory: Where to put the clone and the bare repositories.
          :return: The new checkout.
          """
          project_root = parent_directory / "project"
          project_root.mkdir(parents=True)
          checkout = cls(
              project_root=project_root,
              fork_path=cls._bare_repository(
                  path=parent_directory / "a-fork-owner" / "a-fork.git"
              ),
              upstream_path=cls._bare_repository(
                  path=parent_directory / "an-upstream-owner" / "a-project.git"
              ),
          )
          checkout.run_git("init", "--quiet")
          checkout.run_git("symbolic-ref", "HEAD", f"refs/heads/{UPSTREAM_BASE}")
          checkout.run_git("config", "user.name", "Scratch Fork")
          checkout.run_git("config", "user.email", "scratch-fork@example.com")
          checkout.run_git(
              "remote", "add", RemoteName.ORIGIN, checkout.fork_path.as_uri()
          )
          checkout.run_git(
              "remote", "add", RemoteName.UPSTREAM, checkout.upstream_path.as_uri()
          )
          checkout.commit(name="a-file", content="the first line\n")
          checkout.run_git("push", "--quiet", RemoteName.ORIGIN, UPSTREAM_BASE)
          checkout.run_git("push", "--quiet", RemoteName.UPSTREAM, UPSTREAM_BASE)
          checkout.run_git("fetch", "--quiet", RemoteName.ORIGIN)
          checkout.run_git("fetch", "--quiet", RemoteName.UPSTREAM)
          return checkout
  
```

## Place 61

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

## Place 62

`packages/basstler/tests/plan/item_bootstrap/bootstrap_scenario.py`

```python
      create instead of calling it.
      """
  
      number: int = 99
      """
      The pull request number handed back to the caller.
      """
  
      requests: list[NewPullRequest] = field(default_factory=list)
      """
      Every request this opener was given, in call order.
      """
  
      def open_pull_request(
          self, *, pull_request: NewPullRequest
      ) -> PullRequestReference:
          """
          Record *pull_request* and hand back a pull request as GitHub would.
          """
          self.requests.append(pull_request)
          return PullRequestReference(
              repository=pull_request.base.repository, number=self.number
          )
  
  
> @dataclass(kw_only=True)
> class RefusingPullRequestOpener(PullRequestOpener):
      """
      Stands in for a GitHub endpoint that refuses the creation.
      """
  
      def open_pull_request(
          self, *, pull_request: NewPullRequest
      ) -> PullRequestReference:
          """
          Refuse the creation the way the real opener does on a non-success response.
  
          :raises PullRequestRefusedError: Always.
          """
          raise PullRequestRefusedError(detail="422 refused")
  
  
  @dataclass(kw_only=True)
  class AnswersEveryRequest:
      """
      Answers every HTTP request the same way without a network, recording each request and
      how long it was allowed to wait.
      """
  
      body: dict[str, Any]
      """
      The JSON body answered.
      """
  
      status: HTTPStatus
      """
      The status answered.
      """
  
      requests: list[urllib.request.Request] = field(default_factory=list)
      """
      Every request made, in call order.
      """
  
      allowed_waits: list[float] = field(default_factory=list)
      """
      How many seconds each request was allowed to wait for an answer, in call order.
      """
  
      def open(
          self,
          request: urllib.request.Request,
          data: bytes | None = None,
          timeout: float | None = None,
      ) -> addinfourl:
          """
          Stand in for :meth:`urllib.request.OpenerDirector.open`.
          """
          self.requests.append(request)
          self.allowed_waits.append(timeout)
          return addinfourl(
```

## Place 63

`packages/plan/tests/plan/test_merged_items.py`

```python
      """
      Every plan names each repository it cannot read.
      """
      notes_root_holding(plan, tmp_path)
      repository = plan.manifest.default_repository
      recording = MergedItemsInEveryPlan(
          pull_request_source=RecordedPullRequestSource(
              read_failures={repository: refusal(repository, HTTPStatus.NOT_FOUND)}
          )
      )
  
      recording.apply(root=tmp_path)
  
      assert recording.summary.unreadable_repositories == {repository}
  
  
  # %% reading the repositories at the same time
  
  
  BARRIER_TIMEOUT_SECONDS = 10.0
  """
  How long a read waits for the others before the test fails instead of hanging.
  """
  
  
> @dataclass(kw_only=True)
> class SimultaneousRepositorySource(RecordedPullRequestSource):
      """
      Answers a repository's details only once every repository's are being asked for,
      which only reads made at the same time reach.
      """
  
      barrier: threading.Barrier = field(default_factory=lambda: threading.Barrier(2))
      """
      Released once every repository's details are asked for.
      """
  
      def read_failure_of(self, *, repository: Repository) -> GitHubRequestFailed | None:
          self.barrier.wait(BARRIER_TIMEOUT_SECONDS)
          return super().read_failure_of(repository=repository)
  
  
  def plan_of_another_repository(
      plan: LandedItemsPlan, plans_root: Path
  ) -> LandedItemsPlan:
      """
      :param plan: The dataset plan.
      :param plans_root: The directory holding every plan's own directory.
      :return: The same items in a second plan, on a repository of its own, written there.
      """
      other_manifest = PlanManifest(
          content={
              **plan.manifest.content,
              ManifestKey.IDENTIFIER.key: "another-plan",
              ManifestKey.DEFAULT_REPOSITORY.key: "an-owner/another-repository",
          }
      )
      other_path = plans_root / other_manifest.identifier / PlanDocument.MANIFEST
      other_path.parent.mkdir()
      other_manifest.write(path=other_path)
      return LandedItemsPlan(manifest=other_manifest)
  
  
  def test_every_repository_is_read_at_the_same_time_and_each_pull_request_once(
      plan: LandedItemsPlan, tmp_path: Path
  ):
      """
      The plans' repositories are read together, and each pull request is looked up once,
      in the order the plans list them.
      """
      first_path = notes_root_holding(plan, tmp_path)
      other_plan = plan_of_another_repository(plan, first_path.parent.parent)
      other_reference = other_plan.pull_request_of_item_with_status(
          status=ItemStatus.IN_PROGRESS
      )
      in_progress = plan.pull_request_of_item_with_status(status=ItemStatus.IN_PROGRESS)
      source = SimultaneousRepositorySource(
          records={in_progress: MERGED, other_reference: MERGED}
      )
  
      recording = MergedItemsInEveryPlan(pull_request_source=source)
```

## Place 64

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

## Place 65

`packages/plan/src/basstler/plan/structure.py`

```python
      @property
      def is_deferred(self) -> bool:
          return self.status is ItemStatus.DEFERRED
  
      def is_ready_to_unblock_dependents(self) -> bool:
          """
          Whether a dependent item can stack its own branch on this one: done, merged, or its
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
  
  
> @dataclass(kw_only=True)
> class Plan(PlannedWork):
      """
      A full initiative spanning multiple pull requests and sessions, as read from
      plan.yaml.
      """
  
      id: str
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
  
```

## Place 66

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

## Place 67

`packages/stack/src/basstler/stack/model.py`

```python
  
  
  class SkipReason(StrEnum):
      """Why a pull request open on the fork is left out of the pass that maintains it."""
  
      HEAD_ON_ANOTHER_FORK = "head-on-another-fork"
      """Its head branch lives on another contributor's fork, which the pass cannot push
      to."""
  
      HEAD_REPOSITORY_DELETED = "head-repository-deleted"
      """The repository its head branch lived in has been deleted, so there is no branch
      left to maintain."""
  
  
  class BoardKey(StrEnum):
      """
      The keys of ``board.json`` that are not a :class:`PullRequest` field.
      """
  
      PULL_REQUESTS = "pull_requests"
      """
      The exported pull requests, one object per :class:`PullRequest`.
      """
  
  
> @dataclass(kw_only=True)
> class PullRequest:
      """One fork pull request as exported into ``board.json``."""
  
      number: int
      """The pull request number on the fork."""
  
      head: str
      """The pull request's head branch - the branch this stack node names."""
  
      base: str
      """The pull request's base branch - its parent in the stack (``base = parent``)."""
  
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
  
      description: str | None = None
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
```

## Place 68

`packages/hub/src/basstler/plan_site/hub_page.py`

```python
      """
  
      ranking_panel: RankingPanel | None = field(default=None, kw_only=True)
      """
      The ranking of what to work on next, ``None`` when the site publishes none.
      """
  
      @classproperty
      def template(cls) -> str:
          return SiteTemplate.HUB.name
  
      def render(self) -> str:
          """
          :return: The rendered HTML page.
          """
          return self.render_template(
              site=self.site,
              repositories=self.site.repositories,
              stylesheet_url=self.stylesheet_url,
              ranking_panel=self.ranking_panel,
              ranking_script_template=SiteTemplate.RANKING_SCRIPT.name,
              copy_command_script_template=SiteTemplate.COPY_COMMAND_SCRIPT.name,
          )
  
  
> @dataclass(kw_only=True)
> class RepositoryIndexPage(LiveProgressPage):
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
  
      stylesheet_url: str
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

## Place 69

`packages/github/src/basstler/github/release_label_check.py`

```python
      """
      What is looked for in a description to find the release it declares.
      """
  
      CODE_BLOCK = RegularExpression.sequence(
          Anchor.LINE_START,
          RegularExpression.either(
              RegularExpression.sequence(
                  Separator.SPACE_OR_TAB.zero_or_more(),
                  RegularExpression.sequence(
                      RegularExpression.either(CodeBlockLanguage.fence, "~~~"),
                      CharacterSet.any_of("`~").zero_or_more(),
                  ).captured_as(group=DescriptionGroup.FENCE),
                  CharacterSet.any_except("`", Separator.LINE_BREAK).zero_or_more(),
                  Anchor.LINE_END,
                  Wildcard.ANY_CHARACTER.zero_or_more(shortest=True),
                  RegularExpression.either(
                      RegularExpression.sequence(
                          Anchor.LINE_START,
                          Separator.SPACE_OR_TAB.zero_or_more(),
                          RegularExpression.backreference(group=DescriptionGroup.FENCE),
                      ),
                      RegularExpression.negative_lookahead(piece=Wildcard.ANY_CHARACTER),
                  ),
              ),
>             "    ",
>             "\t",
          ),
          Wildcard.ANY_CHARACTER_EXCEPT_LINE_BREAK.zero_or_more(),
      ).compiled()
      """
      A fenced code block, which an unclosed fence extends to the end, or one line of an
      indented code block.
      """
  
      DECLARATION = RegularExpression.sequence(
          RegularExpression.either(
              Anchor.LINE_START,
              RegularExpression.sequence(CharacterSet.any_of(".!?"), Separator.SPACE),
              RegularExpression.sequence(
                  ": ", RegularExpression.lookahead(piece="release: ")
              ),
          ),
          CharacterSet.any_of(Separator.SPACE_OR_TAB, "#*_+`-").zero_or_more(),
          RegularExpression.sequence(
              RegularExpression.either("release", "labelled", "label"),
              CharacterSet.any_of(Separator.SPACE, ":*_`").one_or_more(),
          ).repeated(minimum=0, maximum=2),
          RegularExpression.literal(text="a ").optional(),
          RegularExpression.literal(text=VersionPart.label_prefix).optional(),
          RegularExpression.either(*VersionPart).captured_as(group=DescriptionGroup.PART),
          RegularExpression.negative_lookahead(
              piece=RegularExpression.sequence(
                  ", ", RegularExpression.either(*VersionPart)
              )
          ),
          RegularExpression.literal(text=" release").optional(),
          CharacterSet.any_of(Separator.SPACE, "*_`").zero_or_more(),
          RegularExpression.either(
              CharacterSet.any_of(".,:;()—–→"), "- ", Anchor.LINE_END
          ),
      ).compiled()
      """
      A sentence, in lower case, naming the version part or its label as the release.
  
      >>> pattern = DescriptionPattern.DECLARATION.value
      >>> pattern.search("**release:** `release:minor`, new flags.")["part"]
      'minor'
      >>> pattern.search("minor changes to the wording.")
      """
  
  
  @dataclass(frozen=True, kw_only=True)
  class ReleaseDeclaration:
      """
      One place where a description declares the pull request's release.
      """
  
      part: VersionPart
      """
      The part of the version it declares.
```

## Place 70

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

## Place 71

`packages/hub/src/basstler/plan_site/published_plan_pages.py`

```python
      """
  
      notes_repository: Repository
      """
      The repository whose notes hold the linking page's plan.
      """
  
      def plan_page_url(
          self, *, plan_id: str, notes_repository: Repository | None = None
      ) -> str:
          """
          :param plan_id: The plan's id.
          :param notes_repository: The repository whose notes hold the plan, ``None`` for
              :attr:`notes_repository`.
          :return: The address the plan's page is served from.
          """
          return self.site_address.plan_url(
              repository=notes_repository or self.notes_repository,
              plan_identifier=plan_id,
          )
  
  
  # %% the mixin
  
  
> @dataclass(kw_only=True)
> class HasPublishedPlanPages:
      """
      Links other plans' pages.
      """
  
      published_plan_pages: PublishedPlanPages | None = field(default=None, kw_only=True)
      """
      Where the plan pages linked to are published, or ``None`` when they have no known
      address.
      """
  
```

## Place 72

`packages/plan/src/basstler/plan/exceptions.py`

```python
      Whatever ``landed_item_count`` actually held.
      """
  
      def error_message(self) -> str:
          return (
              f"landed_item_count must be a whole number of at least 0, "
              f"got {self.actual_value!r}"
          )
  
  
  @dataclass(kw_only=True)
  class DuplicateItemId(ValidationProblem):
      """
      Two or more items resolve to the same effective id.
      """
  
      duplicate_identifiers: list[str]
      """
      Every identifier that occurred more than once.
      """
  
      def error_message(self) -> str:
          return f"duplicate item id(s): {sorted(self.duplicate_identifiers)}"
  
  
> @dataclass(kw_only=True)
> class SharedBranch(ValidationProblem):
      """
      More than one item names the same branch, though a branch carries the work of
      exactly one item.
      """
  
      branch: str
      """
      The branch named more than once.
      """
  
      claiming_items: list[str]
      """
      Every item naming it: a bare id for an item of the validated plan, a ``<plan-
      id>/<item- id>`` reference for one in another plan.
      """
  
      def error_message(self) -> str:
          return (
              f"branch {self.branch!r} is named by several items: {self.claiming_items}"
          )
  
      def suggest_correction(self) -> str:
          """
          Unlike :meth:`ValidationProblem.suggest_correction`, names the item to keep the
          branch on.
          """
          return (
              "Keep the branch on the one item that owns it; fold each other item into "
              "it, or leave the branch off that item and say in its notes that it lands "
              "there."
          )
  
  
  @dataclass(kw_only=True)
  class RemovedItemStillNamed(ValidationProblem):
      """
      A save removes an item that another plan's item still names.
      """
  
      reference_text: str
      """
      The removed item, as ``<plan-id>/<item-id>``.
      """
  
      named_by: list[str]
      """
      Each other plan's item naming it, as ``<plan-id>/<item-id>``.
      """
  
      def error_message(self) -> str:
          return f"{self.reference_text!r} is removed but still named by {self.named_by}"
  
      def suggest_correction(self) -> str:
          """
```

## Place 73

`packages/plan/src/basstler/plan/exceptions.py`

```python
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
              "plugin/skills/plan-recommend-models/difficulty.md): set "
              "difficulty in plan.yaml, or pass --difficulty to "
              "basstler.plan.item_bootstrap's record or update"
          )
  
  
> @dataclass(kw_only=True)
> class InvalidDependsOn(ValidationProblem):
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
      """
      The offending item's effective id.
      """
  
      actual_type: type
      """
      The type ``blockers`` actually held, instead of ``list``.
      """
  
      def error_message(self) -> str:
          return f"item {self.item_identifier!r} blockers must be a list, got {self.actual_type.__name__}"
  
  
  @dataclass(kw_only=True)
  class InvalidExternalDependencies(ValidationProblem):
      """
      An item's ``external_dependencies`` isn't a list of records of items left out of the
      plan's handover.
      """
  
      item_identifier: str
```

## Place 74

`packages/hub/tests/plan_site/test_local_server.py`

```python
          "<form>status</form>plans"
      )
  
  
  # %% updating to a newer release from the page
  
  
  @dataclass
  class UpdatingSite:
      """
      A server telling of a newer release, whose page may update the site to it.
      """
  
      server: LocalSiteServer
      """
      The server, answering on a thread of its own.
      """
  
      started: list[Callable[[], None]]
      """
      The updates the server started, held instead of run.
      """
  
  
  def serve_with_newer_release(
>     numbered_build: NumberedBuild, tmp_path: Path, update: ReleaseUpdate | None
  ) -> LocalSiteServer:
      """
      :return: A server on a free port that knows of a newer release than its own.
      """
      notice = ReleaseNotice(
          ReleaseVersion(4, 7, 0), FixedReleases(None, "", ReleaseVersion(4, 8, 0))
      )
      notice.check()
      return LocalSiteServer(
          LocalSite(
              numbered_build, tmp_path, clock=SettableClock(), start_rebuild=run_at_once
          ),
          port=0,
          release_notice=notice,
          release_update=update,
      )
  
  
  @contextmanager
  def answering(server: LocalSiteServer) -> Iterator[LocalSiteServer]:
      """
      :return: *server*, answering on a thread of its own until the block ends.
      """
      thread = threading.Thread(target=server.serve_forever)
      thread.start()
      yield server
      server.shutdown()
      thread.join()
      server.server_close()
  
  
  @pytest.fixture
  def updating_site(
      numbered_build: NumberedBuild, tmp_path: Path
  ) -> Iterator[UpdatingSite]:
      """
      A server that may update itself, holding the updates it starts.
      """
      started: list[Callable[[], None]] = []
      update = ReleaseUpdate(
          ReleaseInstaller(
              SystemdUserService(
                  ProgramCall(sys.executable), tmp_path / "units", search_path=""
              ),
              tmp_path / "uv",
              ServiceEnvironment(tmp_path / "plan-site"),
              (),
          ),
          start_installing=started.append,
      )
      server = serve_with_newer_release(numbered_build, tmp_path, update)
      with answering(server):
          yield UpdatingSite(server, started)
  
  
```

## Place 75

`packages/hub/src/basstler/plan_site/plan_page.py`

```python
  from collections.abc import Mapping
  from dataclasses import dataclass, field
  
  from basstler.class_property import classproperty
  from basstler.github.pull_request_state import LivePullRequests
  from basstler.github.repository import GitHubAddress, Repository
  from basstler.plan_site.locations import SiteTemplate
  from basstler.plan.dependencies import DependencyResolver, PlanDirectory
  from basstler.plan.model import ItemStatus
  from basstler.plan.model_scale import ModelScale
  from basstler.plan.repository_rules import RepositoryRules
  from basstler.plan.structure import Item, Plan
  from basstler.plan_site.published_plan_pages import HasPublishedPlanPages
  from basstler.plan_site.cards import ItemCard, TrackSection, WaveSection
  from basstler.plan_site.handover_button import HandoverButton
  from basstler.plan_site.item_classifier import ItemClassifier
  from basstler.plan_site.item_records import PlanItemRecords
  from basstler.plan_site.plan_overview import NextSteps, PlanOverview
  from basstler.plan_site.plan_page_header import PlanPageHeader
  from basstler.plan_site.plan_page_vocabulary import PlanPageVocabulary
  from basstler.render_common import TemplatePage, render_markdown_to_html
  
  # %% the rendered page
  
  
> @dataclass(kw_only=True)
> class RenderedPlanPage:
      """
      What rendering one plan's page produces.
      """
  
      html: str
      """
      The page.
      """
  
      overview: PlanOverview
      """
      The plan's state the page was rendered from.
      """
  
      cards_by_identifier: Mapping[str, ItemCard]
      """
      The card the page shows for each item, by item id.
      """
  
      item_records: PlanItemRecords
      """
      The item records the page was built from, which the open page compares re-read ones
      with.
      """
  
      handover_button: HandoverButton
      """
      The button copying the command that offers the plan to another person.
      """
  
  
  # %% the plan page
  
  
  @dataclass(kw_only=True)
  class PlanPage(HasPublishedPlanPages, TemplatePage):
      """
      A plan's page on the site: one column per wave, each item a card with its status,
      pull request, CI, assignee and dependency chips, plus the plan's next steps.
  
      In the browser, the page reads every pull request's state from GitHub, shows it
      live, and shows the items no draft holds back any longer as startable.
      """
  
      stylesheet_url: str
      """
      The address of the site's stylesheet.
      """
  
      api_root: str = GitHubAddress.API
      """
      Where the page's script reads GitHub's REST API.
      """
  
```

## Place 76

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

## Place 77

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

## Place 78

`packages/notes/src/basstler/setup/dependencies.py`

```python
      """
  
  
  SCRIPTS_GROUP = "console_scripts"
  """
  The entry point group an installed distribution lists its commands under.
  """
  
  
  class DependencyExitCode(ExitCode):
      """
      How the command ended, as its caller reads it.
      """
  
      SUCCESS = 0
      """
      The missing requirements, if any, were printed.
      """
  
      UNREADABLE_DECLARATION = 1
      """
      The declaration could not be read, so nothing was printed.
      """
  
  
> @dataclass(kw_only=True)
> class UnreadableDependencyDeclarationError(CommandFailure):
      """
      Raised when the declaration cannot be read, so nothing can be said about what is
      missing.
  
      Distinct from *nothing is missing*, which is what a caller would otherwise conclude
      from an empty answer and act on by installing nothing.
      """
  
      @classproperty
      def exit_code(cls) -> DependencyExitCode:
          """:return: The status this kind of error ends a command with."""
          return DependencyExitCode.UNREADABLE_DECLARATION
  
      declaration: Path
      """
      The file that was to be read.
      """
  
      def __str__(self) -> str:
          """:return: What to tell a reader who asked what is missing and cannot be told."""
          return (
              f"{self.declaration} does not exist, so this package's dependencies cannot "
              f"be read"
          )
  
  
  @dataclass(kw_only=True)
  class MalformedDependencyDeclarationError(UnreadableDependencyDeclarationError):
      """
      Raised when the declaration exists but is not valid TOML.
      """
  
      def __str__(self) -> str:
          """:return: What to tell a reader who asked what is missing and cannot be told."""
          return (
              f"{self.declaration} is not valid TOML, so this package's dependencies "
              f"cannot be read"
          )
  
  
  @dataclass(frozen=True, kw_only=True)
  class Dependency:
      """
      One requirement this package declares.
      """
  
      specifier: str
      """
      The requirement as ``pyproject.toml`` writes it, version bounds and all.
      """
  
      constraint_start: re.Pattern[str] = field(
          default=CharacterSet.any_of(*ConstraintStart, Separator.SPACE).compiled(),
          repr=False,
```

## Place 79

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

## Place 80

`packages/core/src/basstler/standard_streams.py`

```python
  """
  The package's logging, which is also how its commands print what they output.
  
  A record at information level is a command's output and goes to standard output; a
  warning or an error goes to standard error. Either is written as its bare message,
  because a command's caller reads that output as data.
  """
  
  from __future__ import annotations
  
  import logging
  import sys
  from dataclasses import dataclass
  from typing import TextIO
  
  
> @dataclass(eq=False, kw_only=True)
> class StandardStreamHandler(logging.Handler):
      """
      Writes each record's bare message to the standard output, or to the standard error
      from a warning upward, whichever stream ``sys`` names when the record is written.
  
      .. note:: Compared by identity, as every handler is, so that the logging module can
          tell two of them apart.
      """
  
      message_format: str = "%(message)s"
      """
      How a record is written: its message alone, with no level or logger name.
      """
  
      def __post_init__(self) -> None:
          """
          Set the handler up, formatting each record with :attr:`message_format`.
          """
          super().__init__()
          self.setFormatter(logging.Formatter(self.message_format))
  
      @staticmethod
      def stream_for(*, record: logging.LogRecord) -> TextIO:
          """
          :param record: The record to write.
          :return: The standard stream a record of its level belongs on.
          """
          return sys.stderr if record.levelno >= logging.WARNING else sys.stdout
  
      def emit(self, record: logging.LogRecord) -> None:
          """
          Write *record*'s message, and a line break, to its standard stream, and flush
          it.
  
          :param record: The record to write.
          """
          stream = self.stream_for(record=record)
          stream.write(f"{self.format(record)}\n")
          stream.flush()
  
      @staticmethod
      def import_name(*, module_name: str) -> str:
          """
          A module run with ``python -m`` is named ``__main__``, which no package logger
          is the parent of, so the name is read from the module's spec, which holds the
          name it is imported by however it was run.
  
          :param module_name: The ``__name__`` of a module that has been loaded.
          :return: The name the module is imported by.
          """
          return sys.modules[module_name].__spec__.name
  
      @classmethod
      def logger_for(cls, *, module_name: str) -> logging.Logger:
          """
```