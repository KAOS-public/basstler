## Case 13

Rule: Divide every file, source and test, into sections with `# %% <short description>` headers (e.g. `# %% same-noun disambiguation`), never decorative box-drawing dividers

Pull request #536 (`git diff 732881a2a450 de82ea2520fa`), `test_support/basstler_testing/installed_release.py` line 1. Reported: has no `# %%` section header; divide the file into sections

````python
    1 """
    2 Telling a test's interpreters which release of a distribution they run, which a source
    3 checkout has none of.
    4 """
    5 
    6 from __future__ import annotations
    7 
    8 from enum import StrEnum
    9 from importlib import metadata
   10 from pathlib import Path
   11 
   12 from basstler.github.release_version import ReleaseVersion
   13 from basstler.package_map import Distribution
   14 from basstler.text_file import TextFile
   15 
   16 
   17 class InstalledMetadataFile(StrEnum):
   18     """
   19     The files of an installed distribution's metadata directory that are read here.
   20     """
   21 
   22     METADATA = "METADATA"
   23     """
   24     Its name and version.
   25     """
   26 
   27     ENTRY_POINTS = "entry_points.txt"
   28     """
   29     What it contributes to other distributions.
   30     """
   31 
   32 
   33 def write_installed_release(
   34     import_directory: Path, distribution: Distribution, release: ReleaseVersion
   35 ) -> None:
   36     """
   37     Write the metadata of an installed release, without the package itself.
   38 
   39     :param import_directory: A directory interpreters look for packages in, ahead of the
   40         one the distribution is installed in, whose entry points are kept.
   41     :param distribution: The distribution.
   42     :param release: The release its metadata names.
   43     """
   44     # A distribution's directory spells its name with underscores.
   45     directory = import_directory / (
   46         f"{distribution.replace('-', '_')}-{release}.dist-info"
````

## Case 11

Rule: Divide every file, source and test, into sections with `# %% <short description>` headers (e.g. `# %% same-noun disambiguation`), never decorative box-drawing dividers

Pull request #530 (`git diff f9e9fa1b29ca b43c1e8df2c3`), `packages/basstler/tests/hooks/test_repository_names.py` line 1. Reported: has no `# %%` section header; divide the file into sections

````python
    1 """
    2 Tests of the repository the shell configuration reads from a remote.
    3 """
    4 
    5 from __future__ import annotations
    6 
    7 import pytest
    8 
    9 from basstler.github.repository import Repository
   10 from basstler.locations import PluginLocation, ProjectLocation
   11 from basstler.plan_site.hub import PlanHub
   12 from basstler.plan_site.locations import SiteProjectLocation
   13 from basstler.shell_configuration import ShellConfigurationFunction
   14 from basstler_testing.constants.site import SiteSampleText
   15 from basstler_testing.scratch_repository import ScratchRepository
   16 
   17 UNNAMED = "${UNNAMED_REPOSITORY}"
   18 """
   19 The variable holding what stands for a remote naming no repository.
   20 """
   21 
   22 NAMING_URLS = (
   23     "https://github.com/owner/project",
   24     "https://github.com/owner/project.git",
   25     "https://github.com/owner/project/",
   26     "https://github.com/owner/project.git/",
   27     "https://user:a-made-up-token@github.com/owner/project/",
   28     "http://local_proxy@127.0.0.1:40000/git/owner/project",
   29     "ssh://git@github.com/owner/project.git",
   30     "git@github.com:owner/project.git",
   31 )
   32 """
   33 Every form of a remote naming ``owner/project``.
   34 """
   35 
   36 UNNAMING_URLS = (
   37     "https://github.com/project",
   38     "https://github.com/project/",
   39     "https://user:a-made-up-token@github.com/project",
   40     "https://a-made-up-token@github.com/project.git",
   41     "https://a-made-up-token@github.com",
   42     "git@notes.example:project.git",
   43 )
   44 """
   45 Remotes naming no ``owner/repo``.
   46 """
````

## Case 1

Rule: Divide every file, source and test, into sections with `# %% <short description>` headers (e.g. `# %% same-noun disambiguation`), never decorative box-drawing dividers

Pull request #525 (`git diff 1ebde3173e1f 3bd828f66d1b`), `packages/core/tests/test_credential_redaction.py` line 1. Reported: has no `# %%` section header; divide the file into sections

````python
    1 """
    2 Tests for :mod:`basstler.credential_redaction`: text shown to a user holds no
    3 credential.
    4 """
    5 
    6 from __future__ import annotations
    7 
    8 import pytest
    9 
   10 from basstler.credential_redaction import CredentialRedaction, GitHubTokenPrefix
   11 from basstler.environment import GitHubCredentialVariable
   12 
   13 SECRET = "a-secret-of-no-known-shape"
   14 """
   15 A credential only the environment, or its place in a URL, tells apart from other text.
   16 """
   17 
   18 
   19 @pytest.mark.parametrize(
   20     "url",
   21     [
   22         f"https://{SECRET}@github.com/owner/project",
   23         f"https://user:{SECRET}@github.com/owner/project",
   24         f"https://user:{SECRET}@with-an-at-sign@github.com/owner/project",
   25     ],
   26 )
   27 def test_the_credential_of_a_url_is_left_out_and_its_address_stays(url: str):
   28     """
   29     Whatever stands between a URL's scheme and its host is replaced.
   30     """
   31     redaction = CredentialRedaction(())
   32     assert redaction.redacted(f"cannot read {url}") == (
   33         f"cannot read https://{redaction.replacement}@github.com/owner/project"
   34     )
   35 
   36 
   37 @pytest.mark.parametrize("prefix", GitHubTokenPrefix)
   38 def test_a_github_token_is_left_out_wherever_it_stands(prefix: GitHubTokenPrefix):
   39     """
   40     A token GitHub issued is told by its prefix, whoever holds it.
   41     """
   42     redaction = CredentialRedaction(())
   43     assert redaction.redacted(f"Bearer {prefix}0aZ_9.b-C refused") == (
   44         f"Bearer {redaction.replacement} refused"
   45     )
   46 
````

## Case 8

Rule: Divide every file, source and test, into sections with `# %% <short description>` headers (e.g. `# %% same-noun disambiguation`), never decorative box-drawing dividers

Pull request #527 (`git diff 9e66eaac42cd f9e9fa1b29ca`), `packages/basstler/tests/test_messages_without_credentials.py` line 1. Reported: has no `# %%` section header; divide the file into sections

````python
    1 """
    2 Every message naming the notes remote or a fork's remote as configured shows a URL
    3 without the credential it holds.
    4 """
    5 
    6 from __future__ import annotations
    7 
    8 import importlib
    9 import inspect
   10 from dataclasses import fields, is_dataclass
   11 from pathlib import Path
   12 
   13 import pytest
   14 from krrood.exceptions import DataclassException
   15 
   16 from basstler.credential_redaction import CredentialRedaction
   17 from basstler.exit_codes import SetupCheckExitCode
   18 from basstler.git.commands import GitCommandRunner
   19 from basstler.github.repository import Repository
   20 from basstler.personal_notes.exceptions import NotesBranchMissingError
   21 from basstler.personal_notes.progress_notes import UnreadableRemoteError
   22 from basstler.plan.exceptions import OriginNamesNoRepository
   23 from basstler.plan.item_bootstrap.exceptions import BranchAlreadyPublishedError
   24 from basstler.plan_site.exceptions import (
   25     NotesRepositoryUnresolvedError,
   26     PublicationPushRefusedError,
   27 )
   28 from basstler.plugin_root import PluginRoot
   29 from basstler.setup.personal_notes import (
   30     PersonalNotesSetup,
   31     SetupOption,
   32     SetupRequest,
   33 )
   34 from basstler.setup.report import SetupReport
   35 from basstler.upstream_reviews.exceptions import ActionNotInstalled, MirrorNotInstalled
   36 from basstler_testing.constants.paths import RepositoryLocation
   37 
   38 from .whole_package import whole_package_modules
   39 
   40 TOKEN = "a-token-of-no-known-shape"
   41 """
   42 A credential only its place in a URL tells apart from other text.
   43 """
   44 
   45 ADDRESS = "github.com/owner/notes"
   46 """
````

## Case 14

Rule: A magic number becomes an enum member, a field default or a named constant; a bare literal that carries meaning is unreadable where it is used and unsearchable everywhere else

Pull request #544 (`git diff d243c9b75955 51f7974c262b`), `packages/plan/src/basstler/plan/manifest_tools.py` line 288. Reported: Magic value used in comparison, consider replacing `2` with a constant variable

````python
  263             for branch in manifest.item_branches:
  264                 if branch in seen_branches:
  265                     logger.error(
  266                         f"plan/manifest_tools.py: duplicate branch {branch!r} in "
  267                         f"{manifest.path} - keeping the first plan it was seen "
  268                         "under, dropping this one."
  269                     )
  270                     continue
  271                 seen_branches.add(branch)
  272                 lines.append(f"{branch}\t{plan_id}")
  273         return "\n".join(lines) + ("\n" if lines else "")
  274 
  275     @staticmethod
  276     def plan_identifiers_by_branch(*, text: str) -> dict[str, str]:
  277         """
  278         :param text: An index as :meth:`render` writes it, in which blank lines name no
  279             branch.
  280         :return: The plan's id for each branch the index names.
  281         :raises MalformedBranchIndexError: If another line is not a branch and a plan.
  282         """
  283         identifiers = {}
  284         for line in text.splitlines():
  285             if not line.strip():
  286                 continue
  287             fields = line.split("\t")
  288             if len(fields) != 2:
  289                 raise MalformedBranchIndexError(
  290                     index_path=ProjectLocation.PLAN_BRANCH_INDEX, line=line
  291                 )
  292             branch, plan_identifier = fields
  293             identifiers[branch] = plan_identifier
  294         return identifiers
  295 
  296 
  297 # %% command line
  298 
  299 
  300 manifest_tools_app = App(
  301     name="basstler.plan.manifest_tools",
  302     help="The plan.yaml manifest utilities the hooks call.",
  303 )
  304 """
  305 This module's command line: one command per :class:`ManifestToolsCommand`.
  306 """
  307 
  308 
  309 @manifest_tools_app.command(name=ManifestToolsCommand.READ_ID)
  310 def read_id(manifest_path: Path, /) -> ManifestToolsExitCode:
  311     """
  312     Print a manifest's ``id`` field.
  313 
  314     :param manifest_path: The manifest to read.
  315     """
  316     logger.info(PlanManifest(path=manifest_path).identifier)
  317     return ManifestToolsExitCode.SUCCESS
  318 
  319 
  320 @manifest_tools_app.command(name=ManifestToolsCommand.UNMODELLED_ITEMS)
  321 def unmodelled_items(manifest_path: Path, /) -> ManifestToolsExitCode:
  322     """
  323     Print the items whose difficulty was never judged, comma separated.
  324 
  325     :param manifest_path: The manifest to read.
  326     """
  327     manifest = model.PlanManifest.from_file(path=manifest_path)
  328     logger.info(
  329         ", ".join(item.identifier for item in manifest.items_without_difficulty)
  330     )
  331     return ManifestToolsExitCode.SUCCESS
  332 
  333 
````

## Case 12

Rule: A field, parameter or return value takes the most specific type that is correct for its meaning and every one of its uses - a `Branch`, not the `str` of its name; a `Path`, not a `str` - and a payload converts it to and from its wire form at the boundary

Pull request #513 (`git diff d0183a4a7cac 54fd7fddaa6f`), `packages/core/src/basstler/suite_reads.py` line 466. Reported: `open()` should be replaced by `Path.open()`

````python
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

## Case 7

Rule: Make interfaces hard to misuse

Pull request #533 (`git diff c1e4bd20a7d6 8a4c2d236816`), `packages/core/src/basstler/playbook/session_start.py` line 311. Reported: Boolean-typed positional argument in function definition

````python
  286         if not all(run.answer.done() for run in runs):
  287             unstarted += checks
  288             checks = []
  289         yield tuple(run.row(deadline_seconds) for run in runs) + tuple(
  290             SummaryRow.from_lateness(step.summary_label, deadline_seconds)
  291             for step in unstarted
  292         )
  293         runs = [
  294             StepRun(step, executor.submit(step.run, project_root)) for step in checks
  295         ]
  296         wait([run.answer for run in runs], timeout=max(0.0, end - monotonic()))
  297         executor.shutdown(wait=False, cancel_futures=True)
  298         yield tuple(run.row(deadline_seconds) for run in runs)
  299 
  300 
  301 # %% the command line
  302 
  303 app = App(help=__doc__)
  304 """
  305 The command, which prints the summary rows of the project's session-start steps.
  306 """
  307 
  308 
  309 @app.default
  310 def start_session(
  311     deadline_seconds: float = 20.0, separate_checks: bool = False
  312 ) -> NoReturn:
  313     """
  314     Run the project's session-start steps and print their rows; whatever a step or a
  315     process it starts writes to standard output goes to standard error, and a step still
  316     running at the deadline is not waited for.
  317 
  318     :param deadline_seconds: How long the whole run is waited for.
  319     :param separate_checks: Whether to print an empty line between the rows of the steps
  320         before the checks, as soon as those are done, and the rows of the checks.
  321     """
  322     project_root = Path(
  323         os.environ.get(ClaudeCodeVariable.PROJECT_DIRECTORY, Path.cwd())
  324     )
  325     sys.stdout.flush()
  326     summary = os.fdopen(
  327         os.dup(sys.stdout.fileno()), "w", encoding="utf-8", newline="\n"
  328     )
  329     os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
  330     session_start = SessionStart(PlaybookFile(project_root).read())
  331     endings = ("\n" if separate_checks else "", "")
  332     answered = session_start.answered_rows(project_root, deadline_seconds)
  333     for rows, ending in zip(answered, endings, strict=True):
  334         summary.write("".join(f"{row.rendered}\n" for row in rows) + ending)
  335         summary.flush()
  336     sys.stdout.flush()
  337     sys.stderr.flush()
  338     os._exit(StackExitCode.SUCCESS)
  339 
  340 
  341 if __name__ == "__main__":
  342     # Under ``python -m`` this file runs as ``__main__``, a second copy of the module;
  343     # the playbook's steps subclass the classes of the module itself, so run its app.
  344     importlib.import_module(__spec__.name).app()
````

## Case 10

Rule: A dataclass is `frozen=True` by default: a value that is built once and then only read - a request, a parsed payload, a setting, a result, a button on a page - is frozen, so it can be hashed, used as a key, shared and cached, and no reader sees it change after reading it

Pull request #544 (`git diff d243c9b75955 51f7974c262b`), `test_support/basstler_testing/scratch_repository.py` line 251. Reported: is a dataclass that is not frozen though its file never changes it; freeze it

````python
  226 SCRATCH_IDENTITY = GitIdentity(name="Scratch Repo", email="scratch-repo@example.com")
  227 """
  228 The repository-local identity every scratch repository is created with.
  229 
  230 A CI runner has no ambient git identity configured, so committing in the scratch layout
  231 has to depend on this rather than on the environment already having one.
  232 """
  233 
  234 
  235 def initialize_bare_repository(path: Path) -> Path:
  236     """
  237     Create an empty bare repository, usable as a git remote.
  238 
  239     :param path: Where to create it.
  240     :return: The same path, for passing to git as a remote.
  241     """
  242     subprocess.run(
  243         ["git", "init", "--quiet", "--bare", str(path)],
  244         check=True,
  245         capture_output=True,
  246     )
  247     return path
  248 
  249 
  250 @dataclass(kw_only=True)
  251 class ScratchClone:
  252     """
  253     A clone a test works in.
  254     """
  255 
  256     project_root: Path
  257     """
  258     The clone's own directory.
  259     """
  260 
  261     def lock_reference(self, *, reference: str) -> None:
  262         """
  263         Hold the lock git takes on a reference while it updates it, as another git
  264         process doing so at the same moment does, so updating it fails.
  265 
  266         :param reference: The full reference, such as ``refs/heads/main``.
  267         """
  268         lock = self.project_root / ".git" / f"{reference}.lock"
  269         lock.parent.mkdir(parents=True, exist_ok=True)
  270         TextFile(path=lock).write(text="")
  271 
  272 
  273 @dataclass(kw_only=True)
  274 class ScratchRepository(ScratchClone):
  275     """
  276     A scratch project root, a bare repository standing in for its notes remote, and the
  277     git operations the hook tests perform on the pair.
  278     """
  279 
  280     notes_remote_path: Path
  281     """
  282     The bare repository the notes branch is pushed to and fetched from.
  283     """
  284 
  285     work_remote_path: Path | None = None
  286     """
  287     The bare repository standing in for the project's own remote, created only by
  288     :meth:`serve_origin_as`, so a test that names no ``origin`` has none.
  289     """
  290 
  291     @property
  292     def checkout_root(self) -> Path:
  293         """
  294         The scratch basstler checkout the plugin under test sits in, beside the project.
  295         """
  296         return self.project_root.parent / "basstler-checkout"
````

## Case 3

Rule: Divide every file, source and test, into sections with `# %% <short description>` headers (e.g. `# %% same-noun disambiguation`), never decorative box-drawing dividers

Pull request #533 (`git diff c1e4bd20a7d6 8a4c2d236816`), `packages/github/tests/github/test_branch_or_tag.py` line 1. Reported: has no `# %%` section header; divide the file into sections

````python
    1 """
    2 Tests for
    3 :meth:`basstler.github.basstler_project.BasstlerProject.branch_or_tag_matching`:
    4 
    5 what a workflow runs to match the plugin a session runs.
    6 """
    7 
    8 from __future__ import annotations
    9 
   10 import json
   11 from pathlib import Path
   12 
   13 from basstler.github.basstler_project import BasstlerProject
   14 from basstler.github.locations import ReleaseRepositoryLocation
   15 from basstler.github.release_version import ReleaseVersion
   16 from basstler.plugin_root import PluginRoot
   17 from basstler.text_file import TextFile
   18 from basstler_testing.constants.paths import RepositoryLocation
   19 
   20 
   21 def plugin_with_manifest(directory: Path, **manifest: str) -> PluginRoot:
   22     """
   23     :param directory: Where to put the plugin, outside any checkout.
   24     :param manifest: What its manifest says.
   25     :return: The plugin.
   26     """
   27     path = directory / ReleaseRepositoryLocation.PLUGIN_MANIFEST.path_in_plugin
   28     path.parent.mkdir(parents=True)
   29     TextFile(path).write(json.dumps(manifest))
   30     return PluginRoot(directory)
   31 
   32 
   33 def test_a_released_plugin_is_matched_by_its_release_s_tag(tmp_path: Path):
   34     """
   35     A workflow replaying for the session has to run the same package.
   36     """
   37     release = ReleaseVersion(1, 2, 3)
   38     plugin = plugin_with_manifest(tmp_path, name="basstler", version=str(release))
   39 
   40     assert BasstlerProject.branch_or_tag_matching(plugin) == release.tag
   41 
   42 
   43 def test_a_checkout_s_plugin_is_matched_by_the_default_branch():
   44     """
   45     The source tree's manifest names no release.
   46     """
````

## Case 2

Rule: Divide every file, source and test, into sections with `# %% <short description>` headers (e.g. `# %% same-noun disambiguation`), never decorative box-drawing dividers

Pull request #521 (`git diff 4d8a7b91fb51 e59fc87a6dda`), `packages/basstler/tests/whole_package.py` line 1. Reported: has no `# %%` section header; divide the file into sections

````python
    1 """
    2 The modules of every distribution of the workspace, for checks that cover the whole
    3 package and so must not run where only some distributions are installed.
    4 """
    5 
    6 from __future__ import annotations
    7 
    8 from basstler.locations import PackageLocation
    9 from basstler.package_layout import PackageModule, package_modules
   10 from basstler.package_map import Distribution, PackageMap, Workspace
   11 
   12 
   13 def distributions_not_installed(
   14     package_map: PackageMap, modules: tuple[PackageModule, ...]
   15 ) -> set[Distribution]:
   16     """
   17     :param package_map: The workspace's declared distributions.
   18     :param modules: The installed modules.
   19     :return: The distributions that ship modules none of which is installed.
   20     """
   21     installed = {
   22         claimed.distribution
   23         for claimed in (package_map.claiming(module.name) for module in modules)
   24         if claimed is not None
   25     }
   26     return {
   27         declaration.distribution
   28         for declaration in package_map.declarations
   29         if declaration.modules and declaration.distribution not in installed
   30     }
   31 
   32 
   33 def whole_package_modules() -> tuple[PackageModule, ...]:
   34     """
   35     :return: Every installed module of the package.
   36     :raises AssertionError: If a distribution of the workspace is not installed, so a
   37         check over these modules would silently cover less than the whole package.
   38     """
   39     modules = package_modules()
   40     missing = distributions_not_installed(
   41         Workspace(PackageLocation.SOURCE_TREE.value).package_map, modules
   42     )
   43     assert missing == set(), (
   44         f"not installed here, so a whole-package check would skip them: {missing}"
   45     )
   46     return modules
````
