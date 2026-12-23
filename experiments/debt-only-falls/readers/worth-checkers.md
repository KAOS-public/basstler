## Case 1

Rule: Turn a path into text with `as_posix()`, never with `str()`, an f-string field or a bare `os.path.relpath`: Windows separates the parts with `\`, where git, the documents and every comparison expect `/` (checked by `basstler code-rules check`)

Pull request #513 (`git diff d0183a4a7cac 54fd7fddaa6f`), `packages/core/src/basstler/suite_reads.py` line 456. Reported: turns a path into text that separates its parts with \ on Windows; call as_posix() on the path; `basstler code-rules fix` fixes it

````python
  431     The repository whose paths are kept.
  432     """
  433 
  434     def run(
  435         self, call: ProgramCall, variables: Mapping[str, str], directory: Path
  436     ) -> TracedRun:
  437         """
  438         :param variables: The environment the program runs in.
  439         :param directory: The working directory the program starts in.
  440         :return: The program's exit status and what it read, the trace reduced as
  441             ``strace`` writes it, so no trace is stored.
  442         """
  443         reading_end, writing_end = os.pipe()
  444         traced_calls = ",".join(
  445             (StraceWord.FILE_CALLS, DirectoryChange.BY_DESCRIPTOR, *ProcessCreation)
  446         )
  447         words = (
  448             StraceWord.PROGRAM,
  449             StraceWord.FOLLOW_CHILDREN,
  450             StraceWord.QUIET,
  451             StraceWord.PATHS_OF_DESCRIPTORS,
  452             StraceWord.FILTER_IN_KERNEL,
  453             StraceWord.EXPRESSION,
  454             f"{StraceWord.TRACE}{traced_calls}",
  455             StraceWord.OUTPUT,
  456             str(SystemLocation.FILE_DESCRIPTORS / str(writing_end)),
  457             *call.words,
  458         )
  459         reads = SuiteReads(
  460             PurePosixPath(self.root.as_posix()), PurePosixPath(directory.as_posix())
  461         )
  462         with subprocess.Popen(
  463             words, env=variables, cwd=directory, pass_fds=(writing_end,)
  464         ) as process:
  465             os.close(writing_end)
  466             with open(reading_end, encoding="utf-8", errors="surrogateescape") as trace:
  467                 for line in trace:
  468                     reads.record(line)
  469         return TracedRun(process.returncode, reads)
````

## Case 2

Rule: Turn a path into text with `as_posix()`, never with `str()`, an f-string field or a bare `os.path.relpath`: Windows separates the parts with `\`, where git, the documents and every comparison expect `/` (checked by `basstler code-rules check`)

Pull request #508 (`git diff 6ae50ce962ff 11038acdf86b`), `packages/basstler/tests/hooks/test_session_start.py` line 2899. Reported: turns a path into text that separates its parts with \ on Windows; call as_posix() on the path; `basstler code-rules fix` fixes it

````python
 2874     assert result.returncode == 0, result.stderr
 2875     assert summary_value(result.stdout, SummaryLine.MAIN_TESTS) == summary_message(
 2876         SummaryMessage.MAIN_TESTS_NOT_CHECKED
 2877     )
 2878 
 2879 
 2880 # %% the playbook's session-start steps
 2881 
 2882 
 2883 def run_with_playbook(
 2884     repository: ScratchRepository, playbook_directory: PlaybookSnippet
 2885 ) -> subprocess.CompletedProcess[str]:
 2886     """
 2887     Give the project the playbook module in *playbook_directory*, then run the hook.
 2888 
 2889     :param repository: The fixture-built scratch repository.
 2890     :param playbook_directory: The snippet whose playbook module the project declares.
 2891     :return: The finished session-start.sh process.
 2892     """
 2893     TextFile(repository.project_root / ProjectLocation.PLAYBOOK).write(
 2894         TextFile(playbook_directory / ProjectLocation.PLAYBOOK).read()
 2895     )
 2896     return publish_and_run(
 2897         repository,
 2898         environment={
 2899             PythonVariable.IMPORT_PATH: str(
 2900                 Path(basstler_testing.__file__).parent.parent
 2901             )
 2902         },
 2903     )
 2904 
 2905 
 2906 def test_the_rows_of_the_playbook_s_steps_are_in_the_summary(
 2907     session_start_repository: ScratchRepository,
 2908 ):
 2909     """
 2910     A step the project's playbook declares reports its row among the summary's lines.
 2911     """
 2912     result = run_with_playbook(
 2913         session_start_repository, PlaybookSnippet.SESSION_START_CHECK
 2914     )
 2915 
 2916     assert result.returncode == 0, result.stderr
 2917     (check,) = PlaybookFile(session_start_repository.project_root).read().components
 2918     assert SummaryRow(check.summary_label, check.line).rendered in (
 2919         result.stdout.splitlines()
 2920     )
 2921 
 2922 
 2923 def test_a_runner_that_fails_leaves_one_row_saying_so(
 2924     session_start_repository: ScratchRepository,
 2925 ):
 2926     """
 2927     A playbook the runner cannot read fails it; the summary says so on one row, and
 2928     its other lines are still there.
 2929     """
 2930     result = run_with_playbook(session_start_repository, PlaybookSnippet.UNDECLARED)
 2931 
 2932     assert result.returncode == 0, result.stderr
 2933     error = PlaybookNotDeclared(
 2934         session_start_repository.project_root / ProjectLocation.PLAYBOOK,
 2935         PlaybookFileVariable.PLAYBOOK,
 2936     )
 2937     assert summary_value(result.stdout, SummaryLine.SESSION_START_STEPS) == (
 2938         summary_message(
 2939             SummaryMessage.SESSION_START_STEPS_NOT_RUN,
 2940             str(error).splitlines()[-1],
 2941             f'"${{BASSTLER_PYTHON}}" -m {basstler.playbook.session_start.__name__}',
 2942         )
 2943     )
 2944     assert summary_value(result.stdout, SummaryLine.MAIN_TESTS) == summary_message(
````

## Case 3

Rule: Every module, class, function and field has a docstring. A field's docstring goes directly below the field, not in the class docstring. A method implementing an abstract method is exempt: the abstract method's docstring is enough (checked by `basstler code-rules check`)

Pull request #505 (`git diff 7200a4fdf426 6ae50ce962ff`), `test_support/basstler_testing/network_timeout.py` line 21. Reported: function has no docstring; add one

````python
    1 """
    2 Stand-ins that show which git runners are built with the network timeout.
    3 """
    4 
    5 from __future__ import annotations
    6 
    7 from pathlib import Path
    8 
    9 import pytest
   10 
   11 from basstler.git.commands import GitCommandRunner
   12 
   13 
   14 def forbid_runners_with_network_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
   15     """
   16     Make building a runner with the network timeout fail, for code no hook runs.
   17 
   18     :param monkeypatch: The fixture undoing the change after the test.
   19     """
   20 
   21     def refuse(cls: type[GitCommandRunner], working_directory: Path) -> None:
   22         raise AssertionError(f"{cls.__name__} built with a network timeout")
   23 
   24     monkeypatch.setattr(GitCommandRunner, "with_network_timeout", classmethod(refuse))
````

## Case 4

Rule: Read and write text through `basstler.text_file.TextFile`, never with a path's `read_text` and `write_text`: it is always UTF-8, so no caller spells the encoding (checked by `basstler code-rules check`)

Pull request #499 (`git diff 8e762b27d94c f3b4e95c06d1`), `packages/basstler/tests/test_tests_workflow.py` line 112. Reported: reads or writes text through the path; use TextFile for encoding="utf-8"; `basstler code-rules fix` fixes it

````python
   87 
   88 def shard_script() -> str:
   89     """
   90     :return: The shell the shard job runs the suites with.
   91     """
   92     (command,) = (
   93         step.command
   94         for step in parsed_job_of(JobKey.SHARD).steps
   95         if step.command and "pytest" in step.command
   96     )
   97     return command
   98 
   99 
  100 def shard_count() -> int:
  101     """
  102     :return: How many shards the job's script splits each Python's suites into.
  103     """
  104     return int(parsed_job_of(JobKey.SHARD).environment[ShellVariable.SHARD_COUNT])
  105 
  106 
  107 def declared_job(identifier: JobKey) -> dict:
  108     """
  109     :return: The job under *identifier* as the workflow file writes it.
  110     """
  111     workflow = yaml.safe_load(
  112         RepositoryLocation.TESTS_WORKFLOW.value.read_text(encoding="utf-8")
  113     )
  114     return workflow[WorkflowKey.JOBS][identifier]
  115 
  116 
  117 def matrix_axes() -> dict[str, list]:
  118     """
  119     :return: The shard job's matrix, each axis by name with its values.
  120     """
  121     return declared_job(JobKey.SHARD)[WorkflowKey.STRATEGY][WorkflowKey.MATRIX]
  122 
  123 
  124 # %% the shards
  125 
  126 
  127 def test_the_shards_are_numbered_from_zero_up_to_their_count():
  128     """
  129     Every shard of the plugin's count has a job, so no test is left to a shard that
  130     never runs.
  131     """
  132     assert matrix_axes()["shard"] == list(range(shard_count()))
  133 
  134 
  135 def test_every_python_the_shards_run_on_names_how_it_installs():
  136     """
  137     The shards of each Python install at the versions that Python's combination names.
  138     """
  139     assert matrix_axes()["python-version"] == [
  140         combination["python-version"] for combination in matrix_axes()["include"]
  141     ]
  142 
  143 
  144 @pytest.mark.parametrize(
  145     "fragment",
  146     [
  147         f"-p {suite_shard.__name__}",
  148         f'{suite_shard.SuiteShardOption.INDEX} "${{{{ matrix.shard }}}}"',
  149         f'{suite_shard.SuiteShardOption.COUNT} "${{{ShellVariable.SHARD_COUNT}}}"',
  150     ],
  151 )
  152 def test_each_suite_runs_only_its_shard(fragment):
  153     """
  154     The plugin the Windows shards use leaves out every test another shard holds.
  155     """
  156     assert fragment in shard_script()
  157 
````

## Case 5

Rule: Every module, class, function and field has a docstring. A field's docstring goes directly below the field, not in the class docstring. A method implementing an abstract method is exempt: the abstract method's docstring is enough (checked by `basstler code-rules check`)

Pull request #505 (`git diff 7200a4fdf426 6ae50ce962ff`), `packages/reviews/tests/upstream_reviews/test_action.py` line 700. Reported: class has no docstring; add one

````python
  675 def test_the_latest_release_is_read_from_the_release_branch():
  676     """
  677     The latest release is read from the branch the release moves to its tag.
  678     """
  679     assert BasstlerSource.LATEST_RELEASE == release_branch()
  680 
  681 
  682 # %% the network limit of each command
  683 
  684 
  685 def runner_each_command_uses(
  686     monkeypatch, tmp_path, *arguments: str
  687 ) -> GitCommandRunner:
  688     """
  689     :return: The runner ``main`` hands to the action's classes for these arguments.
  690     """
  691     runners: list[GitCommandRunner] = []
  692 
  693     class RecordingRun:
  694         def __init__(self, request, git, remote):
  695             runners.append(git)
  696 
  697         def publish_answer(self) -> None:
  698             return None
  699 
  700     class RecordingAbandoned:
  701         def __init__(self, git, remote):
  702             return None
  703 
  704         def delete(self) -> None:
  705             return None
  706 
  707     class RecordingBranch:
  708         def __init__(self, remote, name):
  709             runners.append(remote.git)
  710 
  711     class RecordingInstallation:
  712         def __init__(self, branch_or_tag):
  713             return None
  714 
  715         def state(self, branch):
  716             return "current", None
  717 
  718     action = basstler.upstream_reviews.action.__main__
  719     monkeypatch.setattr(action, "ActionRun", RecordingRun)
  720     monkeypatch.setattr(action, "AbandonedRequests", RecordingAbandoned)
  721     monkeypatch.setattr(action, "RemoteBranch", RecordingBranch)
  722     monkeypatch.setattr(action, "ActionInstallation", RecordingInstallation)
  723 
  724     main(["--project-root", str(tmp_path), *arguments])
  725 
  726     return runners[0]
  727 
  728 
  729 def test_the_run_on_the_actions_runner_has_no_network_limit(monkeypatch, tmp_path):
  730     runner = runner_each_command_uses(monkeypatch, tmp_path, ActionCommand.RUN)
  731 
  732     assert runner.network_timeout is None
  733 
  734 
  735 def test_the_status_a_hook_prints_has_the_network_limit(monkeypatch, tmp_path):
  736     runner = runner_each_command_uses(
  737         monkeypatch, tmp_path, ActionCommand.STATUS, "--branch-or-tag", "v10.0.0"
  738     )
  739 
  740     assert runner.network_timeout == NETWORK_TIMEOUT
````

## Case 6

Rule: Every module, class, function and field has a docstring. A field's docstring goes directly below the field, not in the class docstring. A method implementing an abstract method is exempt: the abstract method's docstring is enough (checked by `basstler code-rules check`)

Pull request #505 (`git diff 7200a4fdf426 6ae50ce962ff`), `packages/hub/tests/plan_site/test_build_start.py` line 220. Reported: function has no docstring; add one

````python
  195     monkeypatch.setattr(
  196         SiteRepository,
  197         "recorded_on",
  198         classmethod(lambda cls, branch: runners.append(branch.repository.git)),
  199     )
  200 
  201     recorded_site(*arguments)
  202 
  203     return runners[0]
  204 
  205 
  206 def test_a_hook_reads_the_recorded_site_with_the_network_timeout(monkeypatch, tmp_path):
  207     runner = read_recorded_site_through(monkeypatch, tmp_path)
  208 
  209     assert runner.network_timeout == NETWORK_TIMEOUT
  210 
  211 
  212 def test_a_build_started_by_a_save_reads_the_recorded_site_without_a_limit(
  213     monkeypatch, tmp_path
  214 ):
  215     runner = read_recorded_site_through(monkeypatch, tmp_path, None)
  216 
  217     assert runner.network_timeout is None
  218 
  219 
  220 def test_starting_the_recorded_build_reads_the_site_without_a_limit(monkeypatch):
  221     asked: list[object] = []
  222     monkeypatch.setattr(
  223         basstler.plan_site.build_start,
  224         "recorded_site",
  225         lambda **keywords: asked.append(keywords),
  226     )
  227 
  228     start_recorded_build()
  229 
  230     assert asked == [{"network_timeout": None}]
````

## Case 7

Rule: Every module, class, function and field has a docstring. A field's docstring goes directly below the field, not in the class docstring. A method implementing an abstract method is exempt: the abstract method's docstring is enough (checked by `basstler code-rules check`)

Pull request #505 (`git diff 7200a4fdf426 6ae50ce962ff`), `packages/git/tests/git/test_commands.py` line 117. Reported: function has no docstring; add one

````python
   92 
   93 
   94 def test_a_local_command_is_not_given_the_network_timeout(tmp_path: Path) -> None:
   95     git = GitCommandRunner(tmp_path, network_timeout=timedelta(0))
   96 
   97     assert git.attempt("init", "--quiet").succeeded
   98 
   99 
  100 @pytest.mark.parametrize("scheme", ["git", "http"])
  101 def test_a_remote_that_never_answers_ends_at_the_timeout_over_each_protocol(
  102     tmp_path: Path, scheme: str
  103 ) -> None:
  104     git = GitCommandRunner(tmp_path, network_timeout=timedelta(seconds=0.5))
  105     git.run("init", "--quiet")
  106 
  107     with silent_server() as port:
  108         result = git.attempt("fetch", f"{scheme}://127.0.0.1:{port}/repository")
  109 
  110     assert result.timed_out
  111 
  112 
  113 def test_a_runner_has_no_network_limit_unless_told_otherwise(tmp_path: Path) -> None:
  114     assert GitCommandRunner(tmp_path).network_timeout is None
  115 
  116 
  117 def test_a_runner_built_with_the_network_timeout_has_it(tmp_path: Path) -> None:
  118     assert (
  119         GitCommandRunner.with_network_timeout(tmp_path).network_timeout
  120         == NETWORK_TIMEOUT
  121     )
````

## Case 8

Rule: Every module, class, function and field has a docstring. A field's docstring goes directly below the field, not in the class docstring. A method implementing an abstract method is exempt: the abstract method's docstring is enough (checked by `basstler code-rules check`)

Pull request #505 (`git diff 7200a4fdf426 6ae50ce962ff`), `packages/reviews/tests/upstream_reviews/test_action.py` line 735. Reported: function has no docstring; add one

````python
  710 
  711     class RecordingInstallation:
  712         def __init__(self, branch_or_tag):
  713             return None
  714 
  715         def state(self, branch):
  716             return "current", None
  717 
  718     action = basstler.upstream_reviews.action.__main__
  719     monkeypatch.setattr(action, "ActionRun", RecordingRun)
  720     monkeypatch.setattr(action, "AbandonedRequests", RecordingAbandoned)
  721     monkeypatch.setattr(action, "RemoteBranch", RecordingBranch)
  722     monkeypatch.setattr(action, "ActionInstallation", RecordingInstallation)
  723 
  724     main(["--project-root", str(tmp_path), *arguments])
  725 
  726     return runners[0]
  727 
  728 
  729 def test_the_run_on_the_actions_runner_has_no_network_limit(monkeypatch, tmp_path):
  730     runner = runner_each_command_uses(monkeypatch, tmp_path, ActionCommand.RUN)
  731 
  732     assert runner.network_timeout is None
  733 
  734 
  735 def test_the_status_a_hook_prints_has_the_network_limit(monkeypatch, tmp_path):
  736     runner = runner_each_command_uses(
  737         monkeypatch, tmp_path, ActionCommand.STATUS, "--branch-or-tag", "v10.0.0"
  738     )
  739 
  740     assert runner.network_timeout == NETWORK_TIMEOUT
````

## Case 9

Rule: Every module, class, function and field has a docstring. A field's docstring goes directly below the field, not in the class docstring. A method implementing an abstract method is exempt: the abstract method's docstring is enough (checked by `basstler code-rules check`)

Pull request #530 (`git diff f9e9fa1b29ca b43c1e8df2c3`), `packages/basstler/tests/hooks/test_repository_names.py` line 78. Reported: function has no docstring; add one

````python
   53     """
   54     scratch_repository.install_hook_scripts(
   55         PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name
   56     )
   57     return scratch_repository
   58 
   59 
   60 def repository_name(repository: ScratchRepository, remote: str) -> str:
   61     """
   62     :param repository: The scratch repository.
   63     :param remote: A remote's name or URL.
   64     :return: The repository the shell configuration reads from it.
   65     """
   66     return repository.configuration_output(
   67         f"{ShellConfigurationFunction.REPOSITORY_NAME} '{remote}'"
   68     ).strip()
   69 
   70 
   71 @pytest.mark.parametrize("url", NAMING_URLS)
   72 def test_the_owner_and_name_are_read_whatever_the_url_s_form(
   73     configured_repository: ScratchRepository, url: str
   74 ):
   75     assert repository_name(configured_repository, url) == "owner/project"
   76 
   77 
   78 @pytest.mark.parametrize("url", UNNAMING_URLS)
   79 def test_a_url_naming_no_owner_and_name_is_never_printed(
   80     configured_repository: ScratchRepository, url: str
   81 ):
   82     assert repository_name(configured_repository, url) == (
   83         configured_repository.configuration_output(f'echo "{UNNAMED}"').strip()
   84     )
   85 
   86 
   87 @pytest.mark.parametrize(
   88     ("first", "second", "same"),
   89     [
   90         ("https://github.com/owner/project", "git@github.com:Owner/Project.git", True),
   91         ("https://github.com/owner/project", "https://github.com/owner/notes", False),
   92         ("git@notes.example:notes.git", "git@notes.example:project.git", False),
   93         ("git@notes.example:notes.git", "git@notes.example:notes.git", True),
   94     ],
   95 )
   96 def test_two_remotes_naming_no_repository_are_the_same_only_by_their_url(
   97     configured_repository: ScratchRepository, first: str, second: str, same: bool
   98 ):
   99     answer = configured_repository.configuration_output(
  100         f"are_the_same_repository '{first}' '{second}' && echo same || echo different"
  101     )
  102 
  103     assert (answer.strip() == "same") is same
  104 
  105 
  106 def test_a_notes_remote_naming_no_repository_has_no_page_on_the_plan_site(
  107     configured_repository: ScratchRepository,
  108 ):
  109     """
  110     No address is made up from the remote's URL.
  111     """
  112     hub = PlanHub(
  113         registry=Repository("owner", "registry").full_name,
  114         site_url=SiteSampleText.SITE_URL.value,
  115     )
  116     configured_repository.write("README.md", "scratch repo\n")
  117     configured_repository.commit_everything("initial commit")
  118     configured_repository.publish_notes_branch(
  119         {
  120             ProjectLocation.PERSONAL_NOTES / "placeholder.md": "notes\n",
  121             SiteProjectLocation.PLAN_HUB: hub.to_text(),
  122         }
  123     )
````

## Case 10

Rule: Every module, class, function and field has a docstring. A field's docstring goes directly below the field, not in the class docstring. A method implementing an abstract method is exempt: the abstract method's docstring is enough (checked by `basstler code-rules check`)

Pull request #518 (`git diff 048b74c4bfcb 02b561d96fa4`), `packages/core/tests/test_affected_tests.py` line 950. Reported: function has no docstring; add one

````python
  925     )
  926     calls = stub_calls(monkeypatch, failing=())
  927     selection = SuiteSelection(command_run, changed)
  928 
  929     run_suites(root=command_run.workspace.root, changed_since="HEAD^1")
  930 
  931     rows = [
  932         line for line in TextFile(summary).read().splitlines() if line.startswith("| `")
  933     ]
  934     assert (
  935         [words for words in calls.made if PytestWord.MODULE in words],
  936         len(rows),
  937     ) == (
  938         [command_run.pytest_call(suite).words for suite in selection.chosen_suites],
  939         len(command_run.suites),
  940     )
  941 
  942 
  943 def test_the_files_changed_since_a_revision_are_listed_by_git(tmp_path: Path):
  944     """
  945     On top of a commit holding ``old.md`` and ``gone.md``, a commit renaming ``old.md``
  946     to ``new.md``, deleting ``gone.md`` and adding ``docs/a.md`` and ``two words.md``
  947     lists every one of them, a rename as both its paths.
  948     """
  949 
  950     def git(*words: str) -> None:
  951         subprocess.run(
  952             ["git", "-c", "user.name=a", "-c", "user.email=a@b", *words],
  953             cwd=tmp_path,
  954             check=True,
  955             capture_output=True,
  956         )
  957 
  958     git("init", "--quiet")
  959     TextFile(tmp_path / "old.md").write("a text long enough to be found renamed\n")
  960     TextFile(tmp_path / "gone.md").write("removed\n")
  961     git("add", ".")
  962     git("commit", "--quiet", "-m", "first")
  963     git("mv", "old.md", "new.md")
  964     git("rm", "--quiet", "gone.md")
  965     (tmp_path / "docs").mkdir()
  966     TextFile(tmp_path / "docs" / "a.md").write("a\n")
  967     TextFile(tmp_path / "two words.md").write("b\n")
  968     git("add", ".")
  969     git("commit", "--quiet", "-m", "second")
  970 
  971     assert SuiteSelection.changed_files_since("HEAD^1", tmp_path) == (
  972         PurePosixPath("docs/a.md"),
  973         PurePosixPath("gone.md"),
  974         PurePosixPath("new.md"),
  975         PurePosixPath("old.md"),
  976         PurePosixPath("two words.md"),
  977     )
  978 
  979 
  980 def test_a_revision_git_cannot_read_lists_no_files(tmp_path: Path):
  981     """
  982     Outside a repository, the selection cannot tell what changed.
  983     """
  984     assert SuiteSelection.changed_files_since("HEAD^1", tmp_path) is None
````

## Case 11

Rule: Turn a path into text with `as_posix()`, never with `str()`, an f-string field or a bare `os.path.relpath`: Windows separates the parts with `\`, where git, the documents and every comparison expect `/` (checked by `basstler code-rules check`)

Pull request #533 (`git diff c1e4bd20a7d6 8a4c2d236816`), `packages/core/tests/playbook/test_session_start.py` line 294. Reported: turns a path into text that separates its parts with \ on Windows; call as_posix() on the path; `basstler code-rules fix` fixes it

````python
  269     )
  270     assert (result.returncode, result.stdout) == (
  271         0,
  272         "".join(f"{row.rendered}\n" for row in rows),
  273     ), result.stderr
  274 
  275 
  276 def test_the_command_separates_the_checks_rows_when_asked(tmp_path: Path):
  277     """
  278     The empty line says every step before the checks is done, even where there is none.
  279     """
  280     TextFile(tmp_path / ProjectLocation.PLAYBOOK).write(
  281         TextFile(PlaybookSnippet.SESSION_START_CHECK / ProjectLocation.PLAYBOOK).read()
  282     )
  283     printed = subprocess.check_output(
  284         (
  285             sys.executable,
  286             "-m",
  287             basstler.playbook.session_start.__name__,
  288             "--separate-checks",
  289         ),
  290         encoding="utf-8",
  291         env={
  292             **os.environ,
  293             ClaudeCodeVariable.PROJECT_DIRECTORY: str(tmp_path),
  294             PythonVariable.IMPORT_PATH: str(
  295                 Path(basstler_testing.__file__).parent.parent
  296             ),
  297         },
  298     )
  299     (check,) = PlaybookFile(tmp_path).read().components
  300     row = SummaryRow(check.summary_label, check.line)
  301     assert printed == f"\n{row.rendered}\n"
````

## Case 12

Rule: Every module, class, function and field has a docstring. A field's docstring goes directly below the field, not in the class docstring. A method implementing an abstract method is exempt: the abstract method's docstring is enough (checked by `basstler code-rules check`)

Pull request #505 (`git diff 7200a4fdf426 6ae50ce962ff`), `packages/git/tests/git/test_commands.py` line 100. Reported: function has no docstring; add one

````python
   75 
   76 
   77 def test_a_fetch_behind_a_configuration_option_ends_at_the_timeout(
   78     tmp_path: Path,
   79 ) -> None:
   80     git = GitCommandRunner(tmp_path, network_timeout=timedelta(seconds=0.5))
   81     git.run("init", "--quiet")
   82 
   83     with silent_server() as port:
   84         result = git.attempt(
   85             GitOption.CONFIGURATION,
   86             "fetch.negotiationAlgorithm=noop",
   87             "fetch",
   88             f"git://127.0.0.1:{port}/repository",
   89         )
   90 
   91     assert result.timed_out
   92 
   93 
   94 def test_a_local_command_is_not_given_the_network_timeout(tmp_path: Path) -> None:
   95     git = GitCommandRunner(tmp_path, network_timeout=timedelta(0))
   96 
   97     assert git.attempt("init", "--quiet").succeeded
   98 
   99 
  100 @pytest.mark.parametrize("scheme", ["git", "http"])
  101 def test_a_remote_that_never_answers_ends_at_the_timeout_over_each_protocol(
  102     tmp_path: Path, scheme: str
  103 ) -> None:
  104     git = GitCommandRunner(tmp_path, network_timeout=timedelta(seconds=0.5))
  105     git.run("init", "--quiet")
  106 
  107     with silent_server() as port:
  108         result = git.attempt("fetch", f"{scheme}://127.0.0.1:{port}/repository")
  109 
  110     assert result.timed_out
  111 
  112 
  113 def test_a_runner_has_no_network_limit_unless_told_otherwise(tmp_path: Path) -> None:
  114     assert GitCommandRunner(tmp_path).network_timeout is None
  115 
  116 
  117 def test_a_runner_built_with_the_network_timeout_has_it(tmp_path: Path) -> None:
  118     assert (
  119         GitCommandRunner.with_network_timeout(tmp_path).network_timeout
  120         == NETWORK_TIMEOUT
  121     )
````

## Case 13

Rule: A docstring holds at most 4 lines of prose, field lists and literal blocks aside, and a comment block at most 3 lines (checked by `basstler code-rules check`)

Pull request #517 (`git diff 535de74a4a2a 048b74c4bfcb`), `packages/core/tests/test_suite_reads.py` line 261. Reported: docstring has 13 lines of prose, more than 4; shorten it

````python
  236     )
  237 
  238 
  239 def test_the_reads_outside_are_folded_so_the_summary_stays_short(repository: Path):
  240     """
  241     A suite reading thousands of paths would bury the reports after it.
  242     """
  243     root = PurePosixPath(repository.as_posix())
  244     reads = SuiteReads(root, root)
  245     reads.paths |= under(root, "AGENTS.md")
  246 
  247     report = reads.record_of(
  248         PurePosixPath("packages/hub/tests"), ran_every_test=True
  249     ).report((), DeclaredReads())
  250 
  251     assert (
  252         report.splitlines()[4].startswith("<details>"),
  253         report.split()[-1],
  254     ) == (True, "</details>")
  255 
  256 
  257 # %% the lookups tools make whatever a suite reads
  258 
  259 
  260 def test_the_lookups_tools_make_are_told_apart_from_the_suites_reads():
  261     """
  262     Each line of the trace beside whether it is a tool's probe:
  263 
  264     - ``openat AGENTS.md``: no, it was opened, though the scan also looked it up
  265     - ``AGENTS.md/pyvenv.cfg``, ``docs/pyvenv.cfg``, ``docs/conda-meta/history``: yes,
  266       the environment scan
  267     - ``docs``: yes, an entry the scan looked up
  268     - ``packages/.pytest.ini``, ``packages/pyproject.toml``: yes, pytest's
  269       configuration search
  270     - ``packages``: yes, a directory that search looked in
  271     - ``auto``: yes, a word pytest was called with
  272     - ``2``: yes, a number a test gave a child process as an option's value
  273     - ``.pdbrc``: yes, the debugger's settings, which no call could open
  274     - ``HEAD..0123abcd``: yes, a revision range git checks is no path
  275     - ``pytest-cache-files-ab12cd34`` and a file in it: yes, pytest's cache
  276     - ``plugin/skills/a/SKILL.md``: no, a lookup of a file the suite needs
  277     - ``/workspace``: yes, the root itself
  278     """
  279     reads = reads_of(StraceTrace.TOOL_PROBES, frozenset({"auto"}))
  280 
  281     assert reads.tool_probes == under(
  282         TRACED_ROOT,
  283         "AGENTS.md/pyvenv.cfg",
  284         "docs",
  285         "docs/pyvenv.cfg",
  286         "docs/conda-meta/history",
  287         "packages",
  288         "packages/.pytest.ini",
  289         "packages/pyproject.toml",
  290         "auto",
  291         "2",
  292         ".pdbrc",
  293         "HEAD..0123abcd",
  294         "pytest-cache-files-ab12cd34",
  295         "pytest-cache-files-ab12cd34/README.md",
  296         ".",
  297     )
  298 
  299 
  300 def test_the_record_holds_no_probe(repository: Path):
  301     """
  302     The scan's lookups of ``docs`` and of git's records are no reads to declare;
  303     ``README.md``, which a test opened, is.
  304     """
  305     root = PurePosixPath(repository.as_posix())
  306     reads = SuiteReads(root, root)
````

## Case 14

Rule: Every module, class, function and field has a docstring. A field's docstring goes directly below the field, not in the class docstring. A method implementing an abstract method is exempt: the abstract method's docstring is enough (checked by `basstler code-rules check`)

Pull request #505 (`git diff 7200a4fdf426 6ae50ce962ff`), `packages/reviews/tests/upstream_reviews/test_action.py` line 711. Reported: class has no docstring; add one

````python
  686     monkeypatch, tmp_path, *arguments: str
  687 ) -> GitCommandRunner:
  688     """
  689     :return: The runner ``main`` hands to the action's classes for these arguments.
  690     """
  691     runners: list[GitCommandRunner] = []
  692 
  693     class RecordingRun:
  694         def __init__(self, request, git, remote):
  695             runners.append(git)
  696 
  697         def publish_answer(self) -> None:
  698             return None
  699 
  700     class RecordingAbandoned:
  701         def __init__(self, git, remote):
  702             return None
  703 
  704         def delete(self) -> None:
  705             return None
  706 
  707     class RecordingBranch:
  708         def __init__(self, remote, name):
  709             runners.append(remote.git)
  710 
  711     class RecordingInstallation:
  712         def __init__(self, branch_or_tag):
  713             return None
  714 
  715         def state(self, branch):
  716             return "current", None
  717 
  718     action = basstler.upstream_reviews.action.__main__
  719     monkeypatch.setattr(action, "ActionRun", RecordingRun)
  720     monkeypatch.setattr(action, "AbandonedRequests", RecordingAbandoned)
  721     monkeypatch.setattr(action, "RemoteBranch", RecordingBranch)
  722     monkeypatch.setattr(action, "ActionInstallation", RecordingInstallation)
  723 
  724     main(["--project-root", str(tmp_path), *arguments])
  725 
  726     return runners[0]
  727 
  728 
  729 def test_the_run_on_the_actions_runner_has_no_network_limit(monkeypatch, tmp_path):
  730     runner = runner_each_command_uses(monkeypatch, tmp_path, ActionCommand.RUN)
  731 
  732     assert runner.network_timeout is None
  733 
  734 
  735 def test_the_status_a_hook_prints_has_the_network_limit(monkeypatch, tmp_path):
  736     runner = runner_each_command_uses(
  737         monkeypatch, tmp_path, ActionCommand.STATUS, "--branch-or-tag", "v10.0.0"
  738     )
  739 
  740     assert runner.network_timeout == NETWORK_TIMEOUT
````

## Case 15

Rule: Every module, class, function and field has a docstring. A field's docstring goes directly below the field, not in the class docstring. A method implementing an abstract method is exempt: the abstract method's docstring is enough (checked by `basstler code-rules check`)

Pull request #530 (`git diff f9e9fa1b29ca b43c1e8df2c3`), `packages/basstler/tests/hooks/test_repository_names.py` line 87. Reported: function has no docstring; add one

````python
   62     :param repository: The scratch repository.
   63     :param remote: A remote's name or URL.
   64     :return: The repository the shell configuration reads from it.
   65     """
   66     return repository.configuration_output(
   67         f"{ShellConfigurationFunction.REPOSITORY_NAME} '{remote}'"
   68     ).strip()
   69 
   70 
   71 @pytest.mark.parametrize("url", NAMING_URLS)
   72 def test_the_owner_and_name_are_read_whatever_the_url_s_form(
   73     configured_repository: ScratchRepository, url: str
   74 ):
   75     assert repository_name(configured_repository, url) == "owner/project"
   76 
   77 
   78 @pytest.mark.parametrize("url", UNNAMING_URLS)
   79 def test_a_url_naming_no_owner_and_name_is_never_printed(
   80     configured_repository: ScratchRepository, url: str
   81 ):
   82     assert repository_name(configured_repository, url) == (
   83         configured_repository.configuration_output(f'echo "{UNNAMED}"').strip()
   84     )
   85 
   86 
   87 @pytest.mark.parametrize(
   88     ("first", "second", "same"),
   89     [
   90         ("https://github.com/owner/project", "git@github.com:Owner/Project.git", True),
   91         ("https://github.com/owner/project", "https://github.com/owner/notes", False),
   92         ("git@notes.example:notes.git", "git@notes.example:project.git", False),
   93         ("git@notes.example:notes.git", "git@notes.example:notes.git", True),
   94     ],
   95 )
   96 def test_two_remotes_naming_no_repository_are_the_same_only_by_their_url(
   97     configured_repository: ScratchRepository, first: str, second: str, same: bool
   98 ):
   99     answer = configured_repository.configuration_output(
  100         f"are_the_same_repository '{first}' '{second}' && echo same || echo different"
  101     )
  102 
  103     assert (answer.strip() == "same") is same
  104 
  105 
  106 def test_a_notes_remote_naming_no_repository_has_no_page_on_the_plan_site(
  107     configured_repository: ScratchRepository,
  108 ):
  109     """
  110     No address is made up from the remote's URL.
  111     """
  112     hub = PlanHub(
  113         registry=Repository("owner", "registry").full_name,
  114         site_url=SiteSampleText.SITE_URL.value,
  115     )
  116     configured_repository.write("README.md", "scratch repo\n")
  117     configured_repository.commit_everything("initial commit")
  118     configured_repository.publish_notes_branch(
  119         {
  120             ProjectLocation.PERSONAL_NOTES / "placeholder.md": "notes\n",
  121             SiteProjectLocation.PLAN_HUB: hub.to_text(),
  122         }
  123     )
  124     configured_repository.serve_notes_remote_as(
  125         "https://a-made-up-token@notes.example/notes"
  126     )
  127 
  128     answer = configured_repository.configuration_output(
  129         f"{ShellConfigurationFunction.FETCH_PERSONAL_NOTES_BRANCH} && "
  130         f"{ShellConfigurationFunction.PLAN_SITE_PAGE_URL} || echo none"
  131     )
  132 
````

## Case 16

Rule: A docstring holds at most 4 lines of prose, field lists and literal blocks aside, and a comment block at most 3 lines (checked by `basstler code-rules check`)

Pull request #517 (`git diff 535de74a4a2a 048b74c4bfcb`), `packages/core/tests/test_suite_reads.py` line 360. Reported: docstring has 6 lines of prose, more than 4; shorten it

````python
  335 def record_reading(*paths: str, git_record_paths: frozenset = frozenset()):
  336     """
  337     :return: A record of the hub suite having read *paths*.
  338     """
  339     return SuiteRecord(
  340         HUB_SUITE,
  341         frozenset(map(PurePosixPath, paths)),
  342         git_record_paths,
  343         0,
  344         True,
  345     )
  346 
  347 
  348 def test_a_directory_holding_an_own_area_is_no_undeclared_read():
  349     """
  350     ``packages`` holds ``packages/hub``, so the suite reaches its own files through it.
  351     """
  352     record = record_reading("packages", "packages/hub/tests/test_a.py")
  353 
  354     assert (
  355         DeclaredReads().undeclared_paths(record, (PurePosixPath("packages/hub"),)) == []
  356     )
  357 
  358 
  359 def test_a_read_outside_every_declared_path_and_own_area_is_undeclared():
  360     """
  361     With ``plugin/skills`` and ``AGENTS.md`` declared and ``packages/hub`` its own:
  362 
  363     - ``plugin/skills/a/SKILL.md``: declared, under a declared directory
  364     - ``AGENTS.md``: declared
  365     - ``packages/hub/tests/test_a.py``: its own
  366     - ``plugin/hooks/hooks.json``: undeclared
  367     - ``docs/index.md``: undeclared
  368     """
  369     declared = DeclaredReads(
  370         (PurePosixPath("plugin/skills"), PurePosixPath("AGENTS.md"))
  371     )
  372     record = record_reading(
  373         "plugin/skills/a/SKILL.md",
  374         "AGENTS.md",
  375         "packages/hub/tests/test_a.py",
  376         "plugin/hooks/hooks.json",
  377         "docs/index.md",
  378     )
  379 
  380     assert declared.undeclared_paths(record, (PurePosixPath("packages/hub"),)) == [
  381         PurePosixPath("docs/index.md"),
  382         PurePosixPath("plugin/hooks/hooks.json"),
  383     ]
  384 
  385 
  386 @pytest.mark.parametrize(("declares_git", "undeclared"), [(False, True), (True, False)])
  387 def test_a_read_through_git_is_undeclared_unless_the_suite_declares_it(
  388     declares_git, undeclared
  389 ):
  390     """
  391     ``.git/HEAD`` is how a suite reads the repository's history.
  392     """
  393     record = record_reading(git_record_paths=frozenset({PurePosixPath(".git/HEAD")}))
  394 
  395     assert DeclaredReads(git=declares_git).reads_git_undeclared(record) == undeclared
  396 
  397 
  398 def test_the_report_lists_each_undeclared_read(repository: Path):
  399     """
  400     ``docs/index.md`` is outside what the suite declares, ``AGENTS.md`` is not.
  401     """
  402     record = record_reading("docs/index.md", "AGENTS.md")
  403     declared = DeclaredReads((PurePosixPath("AGENTS.md"),))
  404 
  405     report = record.report((), declared)
````

## Case 17

Rule: Turn a path into text with `as_posix()`, never with `str()`, an f-string field or a bare `os.path.relpath`: Windows separates the parts with `\`, where git, the documents and every comparison expect `/` (checked by `basstler code-rules check`)

Pull request #508 (`git diff 6ae50ce962ff 11038acdf86b`), `packages/core/tests/playbook/test_session_start.py` line 197. Reported: turns a path into text that separates its parts with \ on Windows; call as_posix() on the path; `basstler code-rules fix` fixes it

````python
  172     tmp_path: Path,
  173 ):
  174     """
  175     What a step prints, or writes to standard output's descriptor itself or through a
  176     child process, stays out of the rows, and the command ends at the deadline though a
  177     check is still running.
  178     """
  179     TextFile(tmp_path / ProjectLocation.PLAYBOOK).write(
  180         TextFile(
  181             PlaybookSnippet.SESSION_START_MISBEHAVING / ProjectLocation.PLAYBOOK
  182         ).read()
  183     )
  184     result = subprocess.run(
  185         (
  186             sys.executable,
  187             "-m",
  188             basstler.playbook.session_start.__name__,
  189             "--deadline-seconds",
  190             str(DEADLINE_SECONDS),
  191         ),
  192         capture_output=True,
  193         encoding="utf-8",
  194         env={
  195             **os.environ,
  196             ClaudeCodeVariable.PROJECT_DIRECTORY: str(tmp_path),
  197             PythonVariable.IMPORT_PATH: str(
  198                 Path(basstler_testing.__file__).parent.parent
  199             ),
  200         },
  201     )
  202     printing_step, writing_step, hanging_check, check = (
  203         PlaybookFile(tmp_path).read().components
  204     )
  205     rows = (
  206         SummaryRow(printing_step.summary_label, printing_step.line),
  207         SummaryRow(writing_step.summary_label, writing_step.line),
  208         SummaryRow.from_lateness(hanging_check.summary_label, DEADLINE_SECONDS),
  209         SummaryRow(check.summary_label, check.line),
  210     )
  211     assert (result.returncode, result.stdout) == (
  212         0,
  213         "".join(f"{row.rendered}\n" for row in rows),
  214     ), result.stderr
````

## Case 18

Rule: Every module, class, function and field has a docstring. A field's docstring goes directly below the field, not in the class docstring. A method implementing an abstract method is exempt: the abstract method's docstring is enough (checked by `basstler code-rules check`)

Pull request #527 (`git diff 9e66eaac42cd f9e9fa1b29ca`), `packages/basstler/tests/hooks/test_refused_pushes.py` line 191. Reported: function has no docstring; add one

````python
  166     """
  167     :param script: A shell script.
  168     :return: Its lines, each joined with those it continues on, without comments.
  169     """
  170     text = script.read_text(encoding="utf-8").replace("\\\n", " ")
  171     return [line for line in text.splitlines() if not line.lstrip().startswith("#")]
  172 
  173 
  174 def shows_a_raw_remote(statement: str) -> bool:
  175     """
  176     :param statement: One statement of a script, or one line of a text it prints.
  177     :return: Whether it shows a remote without leaving its credential out: quoted in a
  178         message, or passed to what prints one.
  179     """
  180     if "remote_without_credentials" in statement or "> " in statement:
  181         return False
  182     printing = any(
  183         word in statement for word in ("echo ", "printf ", "report ", "_line_")
  184     )
  185     return any(
  186         f"'{remote}'" in statement or (printing and remote in statement)
  187         for remote in RAW_REMOTES
  188     )
  189 
  190 
  191 @pytest.mark.parametrize(
  192     ("statement", "shown"),
  193     [
  194         ("echo \"Saved to '${NOTES_REMOTE}'.\"", True),
  195         ("on remote '${ACTIVE_NOTES_REMOTE}' by session-start.sh.", True),
  196         ('LINE="$(notes_line_read "${NOTES_REPOSITORY_POINTED}")"', True),
  197         ('echo "$(remote_without_credentials "${NOTES_REMOTE}")"', False),
  198         ("echo \"Saved to '${SHOWN_NOTES_REMOTE}'.\"", False),
  199         ('git fetch --quiet "${NOTES_REMOTE}"', False),
  200     ],
  201 )
  202 def test_a_statement_showing_a_remote_as_configured_is_told(
  203     statement: str, shown: bool
  204 ):
  205     assert shows_a_raw_remote(statement) is shown
  206 
  207 
  208 @pytest.mark.parametrize(
  209     "script",
  210     sorted(RepositoryLocation.HOOKS.value.glob("*.sh")),
  211     ids=lambda script: script.name,
  212 )
  213 def test_no_script_shows_a_remote_as_configured(script: Path):
  214     """
  215     Every message names a remote through ``remote_without_credentials``, and every push
  216     goes through ``push_notes_branch``.
  217     """
  218     found = statements(script)
  219 
  220     assert [statement for statement in found if shows_a_raw_remote(statement)] == []
  221     assert [
  222         statement
  223         for statement in found
  224         if "git " in statement
  225         and " push " in statement
  226         and "text_without_credentials" not in statement
  227     ] == []
  228 
  229 
  230 def test_a_remote_is_shown_with_its_ssh_user_and_without_a_credential(
  231     pushing_repository: ScratchRepository,
  232 ):
  233     """
  234     Both on one line, each is told apart.
  235     """
  236     shown = pushing_repository.configuration_output(
````

## Case 19

Rule: Every module, class, function and field has a docstring. A field's docstring goes directly below the field, not in the class docstring. A method implementing an abstract method is exempt: the abstract method's docstring is enough (checked by `basstler code-rules check`)

Pull request #505 (`git diff 7200a4fdf426 6ae50ce962ff`), `packages/hub/tests/plan_site/test_build_start.py` line 212. Reported: function has no docstring; add one

````python
  187 
  188 
  189 def read_recorded_site_through(monkeypatch, tmp_path, *arguments) -> GitCommandRunner:
  190     """
  191     :return: The runner the recorded site's notes branch is read through.
  192     """
  193     runners: list[GitCommandRunner] = []
  194     monkeypatch.setenv(ClaudeCodeVariable.PROJECT_DIRECTORY, str(tmp_path))
  195     monkeypatch.setattr(
  196         SiteRepository,
  197         "recorded_on",
  198         classmethod(lambda cls, branch: runners.append(branch.repository.git)),
  199     )
  200 
  201     recorded_site(*arguments)
  202 
  203     return runners[0]
  204 
  205 
  206 def test_a_hook_reads_the_recorded_site_with_the_network_timeout(monkeypatch, tmp_path):
  207     runner = read_recorded_site_through(monkeypatch, tmp_path)
  208 
  209     assert runner.network_timeout == NETWORK_TIMEOUT
  210 
  211 
  212 def test_a_build_started_by_a_save_reads_the_recorded_site_without_a_limit(
  213     monkeypatch, tmp_path
  214 ):
  215     runner = read_recorded_site_through(monkeypatch, tmp_path, None)
  216 
  217     assert runner.network_timeout is None
  218 
  219 
  220 def test_starting_the_recorded_build_reads_the_site_without_a_limit(monkeypatch):
  221     asked: list[object] = []
  222     monkeypatch.setattr(
  223         basstler.plan_site.build_start,
  224         "recorded_site",
  225         lambda **keywords: asked.append(keywords),
  226     )
  227 
  228     start_recorded_build()
  229 
  230     assert asked == [{"network_timeout": None}]
````

## Case 20

Rule: Read and write text through `basstler.text_file.TextFile`, never with a path's `read_text` and `write_text`: it is always UTF-8, so no caller spells the encoding (checked by `basstler code-rules check`)

Pull request #520 (`git diff fd237cf144cd 4d8a7b91fb51`), `packages/github/tests/github/test_main_failure.py` line 285. Reported: reads or writes text through the path; use TextFile for encoding="utf-8"; `basstler code-rules fix` fixes it

````python
  260 class StepKey(StrEnum):
  261     """
  262     The keys of a workflow step these tests read.
  263     """
  264 
  265     RUN = "run"
  266     CONTINUE_ON_ERROR = "continue-on-error"
  267     USES = "uses"
  268     WITH = "with"
  269 
  270 
  271 def option_value(command: str, option: RecordOption) -> str:
  272     """
  273     :return: The word following *option* in *command*.
  274     """
  275     words = shlex.split(command)
  276     return words[words.index(option) + 1]
  277 
  278 
  279 def test_the_escapes_are_written_from_the_tested_commit_by_a_step_that_cannot_stop_the_record():
  280     """
  281     The checkout holds the tested commit and its parent; the escape step reads it and
  282     may fail without stopping the step filing the issue, which reads what it wrote.
  283     """
  284     workflow = yaml.safe_load(
  285         RepositoryLocation.MAIN_FAILURE_WORKFLOW.value.read_text(encoding="utf-8")
  286     )
  287     (steps,) = (job["steps"] for job in workflow["jobs"].values())
  288     (checkout,) = (
  289         step
  290         for step in steps
  291         if step.get(StepKey.USES, "").startswith("actions/checkout")
  292     )
  293     (escape_step,) = (
  294         step
  295         for step in steps
  296         if f"{main_failure.__name__} escapes" in step.get(StepKey.RUN, "")
  297     )
  298     (record_step,) = (
  299         step
  300         for step in steps
  301         if f"{main_failure.__name__} record" in step.get(StepKey.RUN, "")
  302     )
  303 
  304     assert (
  305         checkout[StepKey.WITH]["ref"],
  306         checkout[StepKey.WITH]["fetch-depth"],
  307         option_value(escape_step[StepKey.RUN], RecordOption.WORKSPACE),
  308         escape_step[StepKey.CONTINUE_ON_ERROR],
  309         option_value(escape_step[StepKey.RUN], RecordOption.OUTPUT),
  310         steps.index(escape_step) < steps.index(record_step),
  311     ) == (
  312         "${{ github.event.workflow_run.head_sha }}",
  313         2,
  314         checkout[StepKey.WITH]["path"],
  315         True,
  316         option_value(record_step[StepKey.RUN], RecordOption.ESCAPES),
  317         True,
  318     )
  319 
  320 
  321 # %% what the issue and its comments say
  322 
  323 
  324 def test_a_failed_run_is_described_with_its_failed_jobs():
  325     """
  326     A failed run's post names the run, its commit and the jobs that failed.
  327     """
  328     run = finished_run(CheckOutcome.FAILURE)
  329 
  330     assert run.describe() == MainTestsRunPost(
````

## Case 21

Rule: Every module, class, function and field has a docstring. A field's docstring goes directly below the field, not in the class docstring. A method implementing an abstract method is exempt: the abstract method's docstring is enough (checked by `basstler code-rules check`)

Pull request #505 (`git diff 7200a4fdf426 6ae50ce962ff`), `packages/reviews/tests/upstream_reviews/test_action.py` line 729. Reported: function has no docstring; add one

````python
  704         def delete(self) -> None:
  705             return None
  706 
  707     class RecordingBranch:
  708         def __init__(self, remote, name):
  709             runners.append(remote.git)
  710 
  711     class RecordingInstallation:
  712         def __init__(self, branch_or_tag):
  713             return None
  714 
  715         def state(self, branch):
  716             return "current", None
  717 
  718     action = basstler.upstream_reviews.action.__main__
  719     monkeypatch.setattr(action, "ActionRun", RecordingRun)
  720     monkeypatch.setattr(action, "AbandonedRequests", RecordingAbandoned)
  721     monkeypatch.setattr(action, "RemoteBranch", RecordingBranch)
  722     monkeypatch.setattr(action, "ActionInstallation", RecordingInstallation)
  723 
  724     main(["--project-root", str(tmp_path), *arguments])
  725 
  726     return runners[0]
  727 
  728 
  729 def test_the_run_on_the_actions_runner_has_no_network_limit(monkeypatch, tmp_path):
  730     runner = runner_each_command_uses(monkeypatch, tmp_path, ActionCommand.RUN)
  731 
  732     assert runner.network_timeout is None
  733 
  734 
  735 def test_the_status_a_hook_prints_has_the_network_limit(monkeypatch, tmp_path):
  736     runner = runner_each_command_uses(
  737         monkeypatch, tmp_path, ActionCommand.STATUS, "--branch-or-tag", "v10.0.0"
  738     )
  739 
  740     assert runner.network_timeout == NETWORK_TIMEOUT
````

## Case 22

Rule: Every module, class, function and field has a docstring. A field's docstring goes directly below the field, not in the class docstring. A method implementing an abstract method is exempt: the abstract method's docstring is enough (checked by `basstler code-rules check`)

Pull request #505 (`git diff 7200a4fdf426 6ae50ce962ff`), `packages/github/tests/github/test_client.py` line 746. Reported: function has no docstring; add one

````python
  721     """
  722     A refusal of an unauthenticated call names no token as what it used.
  723     """
  724     response = UnauthenticatedGitHubRestClient(api_root=api_server.root).attempt_get(
  725         MISSING_PULL_REQUEST_PATH
  726     )
  727 
  728     assert response.failure.credential_origin is CredentialProvider.NO_TOKEN
  729 
  730 
  731 # %% a request that gets no answer in time
  732 
  733 
  734 def test_a_read_that_hangs_ends_at_the_timeout():
  735     with silent_server() as port:
  736         client = GitHubRestClient(
  737             TOKEN,
  738             api_root=f"http://127.0.0.1:{port}",
  739             request_timeout=timedelta(seconds=0.2),
  740         )
  741 
  742         with pytest.raises(GitHubRequestTimedOut):
  743             client.get(USER.target)
  744 
  745 
  746 def test_a_read_that_times_out_is_not_asked_again():
  747     with silent_server() as port:
  748         client = GitHubRestClient(
  749             TOKEN,
  750             api_root=f"http://127.0.0.1:{port}",
  751             request_timeout=timedelta(seconds=0.2),
  752         )
  753 
  754         response = client.attempt_get(USER.target)
  755 
  756     assert type(response.failure) is GitHubRequestTimedOut
  757     assert response.waits == ()
  758 
  759 
  760 def test_a_request_has_the_network_timeout_unless_told_otherwise():
  761     assert GitHubRestClient(TOKEN).request_timeout == NETWORK_TIMEOUT
````

## Case 23

Rule: A docstring holds at most 4 lines of prose, field lists and literal blocks aside, and a comment block at most 3 lines (checked by `basstler code-rules check`)

Pull request #518 (`git diff 048b74c4bfcb 02b561d96fa4`), `packages/core/tests/test_affected_tests.py` line 847. Reported: docstring has 6 lines of prose, more than 4; shorten it

````python
  822 
  823 @pytest.mark.parametrize(
  824     ("suite", "changed", "rule"),
  825     [
  826         (
  827             "packages/hub/tests",
  828             "packages/hub/src/basstler/plan_site/page.py",
  829             ChoiceRule.OWN_AREA,
  830         ),
  831         ("packages/hub/tests", "packages/hub/tests/test_page.py", ChoiceRule.OWN_AREA),
  832         (
  833             "packages/notes/tests",
  834             "packages/core/tests/test_bash.py",
  835             ChoiceRule.OWN_AREA,
  836         ),
  837         ("packages/git/tests", "packages/hub/src/basstler/plan_site/page.py", None),
  838         ("packages/hub/tests", "plugin/skills/a/SKILL.md", ChoiceRule.DECLARED_READ),
  839         ("packages/hub/tests", "docs/index.md", None),
  840         ("test_support", "docs/index.md", ChoiceRule.DECLARED_READ),
  841         ("packages/rules/tests", "docs/index.md", ChoiceRule.READS_THROUGH_GIT),
  842     ],
  843 )
  844 def test_a_suite_runs_for_a_change_to_what_it_reads(
  845     suite_run: SuiteRun, suite: str, changed: str, rule
  846 ):
  847     """
  848     Each suite beside a changed file and why it runs, or ``None`` when it is skipped:
  849 
  850     - the hub suite for its own code and tests, and the notes suite, which installs the
  851       core, for the core's tests
  852     - not the git suite for the hub's code: its environment does not install the hub
  853     - the hub suite for a skill, which it declares reading, and not for a page of the
  854       documentation, which it does not
  855     - the shared helpers' suite for the documentation, which it declares reading
  856     - the rules suite for anything, as it reads the repository through git
  857     """
  858     choice = SuiteSelection(suite_run, (PurePosixPath(changed),)).choice_of(
  859         suite_of(suite_run, suite)
  860     )
  861 
  862     assert choice.rule == rule
  863 
  864 
  865 @pytest.mark.parametrize(
  866     ("unread_file", "runs_every_suite"),
  867     [(UnreadFile.RUNS_EVERY_SUITE, True), (UnreadFile.RUNS_NO_SUITE, False)],
  868 )
  869 def test_a_file_no_suite_reads_runs_every_suite_unless_told_otherwise(
  870     suite_run: SuiteRun, unread_file, runs_every_suite
  871 ):
  872     """
  873     No suite has ``never-read.md`` in its own areas or declared reads.
  874     """
  875     selection = SuiteSelection(
  876         suite_run, (PurePosixPath("never-read.md"),), unread_file
  877     )
  878 
  879     assert (selection.chosen_suites == suite_run.suites) == runs_every_suite
  880 
  881 
  882 def test_by_default_a_file_no_suite_reads_runs_every_suite(suite_run: SuiteRun):
  883     """
  884     Without a choice, a read the record missed cannot skip a suite.
  885     """
  886     selection = SuiteSelection(suite_run, (PurePosixPath("never-read.md"),))
  887 
  888     assert selection.chosen_suites == suite_run.suites
  889 
  890 
  891 def test_a_run_choosing_from_the_changes_by_default_runs_every_suite_for_an_unread_file(
  892     suite_run: SuiteRun, monkeypatch: pytest.MonkeyPatch, summary: Path
````

## Case 24

Rule: Every module, class, function and field has a docstring. A field's docstring goes directly below the field, not in the class docstring. A method implementing an abstract method is exempt: the abstract method's docstring is enough (checked by `basstler code-rules check`)

Pull request #505 (`git diff 7200a4fdf426 6ae50ce962ff`), `packages/github/tests/github/test_client.py` line 760. Reported: function has no docstring; add one

````python
  735     with silent_server() as port:
  736         client = GitHubRestClient(
  737             TOKEN,
  738             api_root=f"http://127.0.0.1:{port}",
  739             request_timeout=timedelta(seconds=0.2),
  740         )
  741 
  742         with pytest.raises(GitHubRequestTimedOut):
  743             client.get(USER.target)
  744 
  745 
  746 def test_a_read_that_times_out_is_not_asked_again():
  747     with silent_server() as port:
  748         client = GitHubRestClient(
  749             TOKEN,
  750             api_root=f"http://127.0.0.1:{port}",
  751             request_timeout=timedelta(seconds=0.2),
  752         )
  753 
  754         response = client.attempt_get(USER.target)
  755 
  756     assert type(response.failure) is GitHubRequestTimedOut
  757     assert response.waits == ()
  758 
  759 
  760 def test_a_request_has_the_network_timeout_unless_told_otherwise():
  761     assert GitHubRestClient(TOKEN).request_timeout == NETWORK_TIMEOUT
````

## Case 25

Rule: Every module, class, function and field has a docstring. A field's docstring goes directly below the field, not in the class docstring. A method implementing an abstract method is exempt: the abstract method's docstring is enough (checked by `basstler code-rules check`)

Pull request #505 (`git diff 7200a4fdf426 6ae50ce962ff`), `packages/git/tests/git/test_commands.py` line 94. Reported: function has no docstring; add one

````python
   69     with silent_server() as port:
   70         result = git.attempt("ls-remote", f"git://127.0.0.1:{port}/repository")
   71 
   72     assert result.timed_out
   73     with pytest.raises(GitCommandTimedOut):
   74         result.raise_if_failed()
   75 
   76 
   77 def test_a_fetch_behind_a_configuration_option_ends_at_the_timeout(
   78     tmp_path: Path,
   79 ) -> None:
   80     git = GitCommandRunner(tmp_path, network_timeout=timedelta(seconds=0.5))
   81     git.run("init", "--quiet")
   82 
   83     with silent_server() as port:
   84         result = git.attempt(
   85             GitOption.CONFIGURATION,
   86             "fetch.negotiationAlgorithm=noop",
   87             "fetch",
   88             f"git://127.0.0.1:{port}/repository",
   89         )
   90 
   91     assert result.timed_out
   92 
   93 
   94 def test_a_local_command_is_not_given_the_network_timeout(tmp_path: Path) -> None:
   95     git = GitCommandRunner(tmp_path, network_timeout=timedelta(0))
   96 
   97     assert git.attempt("init", "--quiet").succeeded
   98 
   99 
  100 @pytest.mark.parametrize("scheme", ["git", "http"])
  101 def test_a_remote_that_never_answers_ends_at_the_timeout_over_each_protocol(
  102     tmp_path: Path, scheme: str
  103 ) -> None:
  104     git = GitCommandRunner(tmp_path, network_timeout=timedelta(seconds=0.5))
  105     git.run("init", "--quiet")
  106 
  107     with silent_server() as port:
  108         result = git.attempt("fetch", f"{scheme}://127.0.0.1:{port}/repository")
  109 
  110     assert result.timed_out
  111 
  112 
  113 def test_a_runner_has_no_network_limit_unless_told_otherwise(tmp_path: Path) -> None:
  114     assert GitCommandRunner(tmp_path).network_timeout is None
  115 
  116 
  117 def test_a_runner_built_with_the_network_timeout_has_it(tmp_path: Path) -> None:
  118     assert (
  119         GitCommandRunner.with_network_timeout(tmp_path).network_timeout
  120         == NETWORK_TIMEOUT
  121     )
````

## Case 26

Rule: Every module, class, function and field has a docstring. A field's docstring goes directly below the field, not in the class docstring. A method implementing an abstract method is exempt: the abstract method's docstring is enough (checked by `basstler code-rules check`)

Pull request #505 (`git diff 7200a4fdf426 6ae50ce962ff`), `packages/git/tests/git/test_commands.py` line 65. Reported: function has no docstring; add one

````python
   40 
   41 
   42 def test_a_merge_commit_names_the_two_commits_it_merges(tmp_path: Path) -> None:
   43     """
   44     The merge commit records both merged commits, in order, as its parents.
   45     """
   46     git = GitCommandRunner(tmp_path)
   47     git.run("init", "--quiet")
   48     git.run("config", "user.name", "Test Author")
   49     git.run("config", "user.email", "author@example.com")
   50     start = git.commit_files(None, {"start.txt": "start"}, "Start")
   51     first = GitCommit(git.commit_files(start, {"first.txt": "first"}, "First"))
   52     second = GitCommit(git.commit_files(start, {"second.txt": "second"}, "Second"))
   53 
   54     merge = git.merge_commit(first, second, "Merge")
   55 
   56     assert (merge.first_parent, merge.second_parent) == (first, second)
   57     assert git.run("rev-list", "--parents", "--max-count=1", merge.object_hash) == (
   58         f"{merge.object_hash} {first.object_hash} {second.object_hash}"
   59     )
   60 
   61 
   62 # %% a network command that gets no answer in time
   63 
   64 
   65 def test_a_network_command_that_hangs_ends_at_the_timeout(tmp_path: Path) -> None:
   66     git = GitCommandRunner(tmp_path, network_timeout=timedelta(seconds=0.5))
   67     git.run("init", "--quiet")
   68 
   69     with silent_server() as port:
   70         result = git.attempt("ls-remote", f"git://127.0.0.1:{port}/repository")
   71 
   72     assert result.timed_out
   73     with pytest.raises(GitCommandTimedOut):
   74         result.raise_if_failed()
   75 
   76 
   77 def test_a_fetch_behind_a_configuration_option_ends_at_the_timeout(
   78     tmp_path: Path,
   79 ) -> None:
   80     git = GitCommandRunner(tmp_path, network_timeout=timedelta(seconds=0.5))
   81     git.run("init", "--quiet")
   82 
   83     with silent_server() as port:
   84         result = git.attempt(
   85             GitOption.CONFIGURATION,
   86             "fetch.negotiationAlgorithm=noop",
   87             "fetch",
   88             f"git://127.0.0.1:{port}/repository",
   89         )
   90 
   91     assert result.timed_out
   92 
   93 
   94 def test_a_local_command_is_not_given_the_network_timeout(tmp_path: Path) -> None:
   95     git = GitCommandRunner(tmp_path, network_timeout=timedelta(0))
   96 
   97     assert git.attempt("init", "--quiet").succeeded
   98 
   99 
  100 @pytest.mark.parametrize("scheme", ["git", "http"])
  101 def test_a_remote_that_never_answers_ends_at_the_timeout_over_each_protocol(
  102     tmp_path: Path, scheme: str
  103 ) -> None:
  104     git = GitCommandRunner(tmp_path, network_timeout=timedelta(seconds=0.5))
  105     git.run("init", "--quiet")
  106 
  107     with silent_server() as port:
  108         result = git.attempt("fetch", f"{scheme}://127.0.0.1:{port}/repository")
  109 
  110     assert result.timed_out
````
