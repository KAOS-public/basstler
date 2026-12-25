# The rule

A field that means the same thing in several classes is declared once, in a mixin or base those classes inherit, never redeclared in each; a set of fields that travels together, such as a pull request's base and head, is one such mixin. Two classes that mean the same thing under different names are one class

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

`packages/core/src/basstler/exceptions.py`

```python
      The key both fields read.
      """
  
      fields: tuple[str, str]
      """
      The two fields reading it.
      """
  
      def error_message(self) -> str:
          first, second = self.fields
          return f"{self.model}.{first} and {self.model}.{second} both read {self.key!r}"
  
      def suggest_correction(self) -> str:
          return "Give one of the fields the key it should read instead as its alias."
  
  
  # %% enumerations of dataclass instances
  
  
  @dataclass(kw_only=True)
  class MixedInDataclassMissingError(DataclassException, TypeError):
      """
      Raised when an enumeration of dataclass instances mixes in no dataclass.
      """
  
>     enumeration: type
      """
      The enumeration that was defined.
      """
  
      def error_message(self) -> str:
          return (
              f"{self.enumeration.__name__} mixes in no dataclass whose instances its "
              f"members could be."
          )
  
      def suggest_correction(self) -> str:
          return (
              f"Mix a dataclass in before the enumeration base, as in "
              f"class {self.enumeration.__name__}(MyDataclass, DataclassInstanceEnum)."
          )
  
  
  @dataclass(kw_only=True)
  class MemberValueNotAnInstanceError(DataclassException, TypeError):
      """
      Raised when a member of an enumeration of dataclass instances is written as
      something other than an instance of the dataclass the enumeration mixes in.
      """
  
      enumeration: type
      """
      The enumeration that was defined.
      """
  
      member_value: Any
      """
      The value written for the member.
      """
  
      dataclass_type: type
      """
      The dataclass the enumeration mixes in.
      """
  
      def error_message(self) -> str:
          return (
              f"A member of {self.enumeration.__name__} is written as "
              f"{self.member_value!r}, not as an instance of "
              f"{self.dataclass_type.__name__}."
          )
  
      def suggest_correction(self) -> str:
          return (
              f"Write the member as {self.dataclass_type.__name__}(...), passing its "
              f"fields by keyword."
          )
  
```

## Place 5

`packages/core/src/basstler/exceptions.py`

```python
      enumeration: type
      """
      The enumeration that was defined.
      """
  
      def error_message(self) -> str:
          return (
              f"{self.enumeration.__name__} mixes in no dataclass whose instances its "
              f"members could be."
          )
  
      def suggest_correction(self) -> str:
          return (
              f"Mix a dataclass in before the enumeration base, as in "
              f"class {self.enumeration.__name__}(MyDataclass, DataclassInstanceEnum)."
          )
  
  
  @dataclass(kw_only=True)
  class MemberValueNotAnInstanceError(DataclassException, TypeError):
      """
      Raised when a member of an enumeration of dataclass instances is written as
      something other than an instance of the dataclass the enumeration mixes in.
      """
  
>     enumeration: type
      """
      The enumeration that was defined.
      """
  
      member_value: Any
      """
      The value written for the member.
      """
  
      dataclass_type: type
      """
      The dataclass the enumeration mixes in.
      """
  
      def error_message(self) -> str:
          return (
              f"A member of {self.enumeration.__name__} is written as "
              f"{self.member_value!r}, not as an instance of "
              f"{self.dataclass_type.__name__}."
          )
  
      def suggest_correction(self) -> str:
          return (
              f"Write the member as {self.dataclass_type.__name__}(...), passing its "
              f"fields by keyword."
          )
  
```

## Place 6

`test_support/basstler_testing/suite_shard.py`

```python
          """
          :param test_identifier: A test's node id.
          :return: Whether the test falls in this shard, the same in every process.
          """
          measured_index = self.measured_shard_indices.get(test_identifier)
          if measured_index is not None:
              return measured_index == self.index
          return zlib.crc32(test_identifier.encode("utf-8")) % self.count == self.index
  
  
  # %% recording durations
  
  
  @dataclass
  class DurationRecording:
      """
      The durations of the tests a run has finished so far, added to :attr:`path` when
      the run ends.
      """
  
      path: Path
      """
      The file of durations this run adds to.
      """
  
>     seconds_by_test: dict[str, float] = field(default_factory=dict)
      """
      The seconds each finished test took so far, by its node id.
      """
  
      def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
          """
          Add the seconds of one phase of a test.
  
          :param report: The phase's report.
          """
          self.seconds_by_test[report.nodeid] = (
              self.seconds_by_test.get(report.nodeid, 0.0) + report.duration
          )
  
      def pytest_sessionfinish(self) -> None:
          """
          Add the durations of this run's tests lasting at least
          :data:`MINIMUM_RECORDED_SECONDS` to the file, replacing earlier ones of the
          same tests.
          """
          earlier = (
              MeasuredDurations.read(self.path).seconds_by_test
              if self.path.exists()
              else {}
          )
          recorded = {
              test_identifier: round(seconds, RECORDED_DECIMAL_PLACES)
              for test_identifier, seconds in self.seconds_by_test.items()
              if seconds >= MINIMUM_RECORDED_SECONDS
          }
          MeasuredDurations({**earlier, **recorded}).write(self.path)
  
  
  # %% the shard of the suite this run takes
  
  
  def pytest_addoption(parser: pytest.Parser) -> None:
      """
      Declare the options choosing the :class:`SuiteShard` a run takes.
  
      :param parser: The run's option parser.
      """
      parser.addoption(
          SuiteShardOption.INDEX,
          type=int,
          default=0,
          help="Run only the shard of the suite with this index, counting from zero.",
      )
      parser.addoption(
          SuiteShardOption.COUNT,
          type=int,
          default=1,
          help="Split the suite into this many shards.",
      )
      parser.addoption(
```