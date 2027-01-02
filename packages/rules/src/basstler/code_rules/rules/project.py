"""
The rules for this repository only.
"""

from __future__ import annotations

from typing import override

from basstler import environment, locations, package_map
from basstler.bash import Bash
from basstler.class_property import classproperty
from basstler.code_modification.patterns import CodePattern
from basstler.code_rules import rules
from basstler.code_rules.bash_by_name import BashByNameChecker
from basstler.code_rules.checker import CodeRuleChecker
from basstler.code_rules.commands import CodeRulesCommand
from basstler.code_rules.file_uri import FileUriChecker
from basstler.code_rules.downstream_requirements import (
    DownstreamDistribution,
    DownstreamRequirementChecker,
)
from basstler.code_rules.fixes import CodeFix, FixableChecker
from basstler.code_rules.github_command_line_post import GitHubCommandLinePostChecker
from basstler.code_rules.locale_encoding import LocaleEncodingChecker
from basstler.code_rules.home_variable import HomeVariableChecker
from basstler.code_rules.package_boundaries import PackageBoundaryChecker
from basstler.code_rules.pattern_examples import PatternExampleChecker
from basstler.code_rules.posix_path_text import PosixPathTextChecker
from basstler.code_rules.rule import CodeReference, Section
from basstler.code_rules.text_file_usage import TextFileChecker
from basstler.code_rules.tree_removal import DirectoryTreeRemovalChecker
from basstler.directory_tree import DirectoryTree
from basstler.locations import PluginLocation, SkillLocation, BasstlerRepositoryLocation
from basstler.playbook.contribution import (
    ContributionEntryPointGroup,
    PackageContribution,
)
from basstler.playbook.commands import SkillsCommand
from basstler.playbook.hook_step import HookStepGroup
from basstler.playbook.skill import (
    MarkdownMarkup,
    ProcedureStep,
    Skill,
    SkillPart,
    StepHeading,
)
from basstler.text_file import TextFile


class ProjectRules(Section):
    """
    The rules for this repository only.
    """


class PackageAndPluginRules(Section):
    """
    The rules on the package and the plugin.
    """

    @classproperty
    @override
    def parent(cls) -> type[Section]:
        """
        :attr:`Section.parent`: :class:`ProjectRules`.
        """
        return ProjectRules

    MODULES_IN_THE_PACKAGE = (
        "Every Python module lives in the `basstler` namespace package, under "
        "`packages/<part>/src/` of the distribution that owns its subject, and its "
        "tests under that distribution's `packages/<part>/tests/`; helpers the tests "
        "of several distributions share live in `test_support/`. The plugin under "
        "`plugin/` carries only its skills' files, manifest and bash entry points, "
        "which call the installed package with `python -m basstler.<module>`"
    )

    CONTRIBUTE_THROUGH_THE_PLAYBOOK = (
        "A distribution adds its command groups, skills, hooks, code rulesets and "
        "setup steps to the default playbook through one "
        f"{CodeReference(target=PackageContribution).path}, registered under the "
        f"`{ContributionEntryPointGroup.CONTRIBUTIONS}` entry point group of its "
        "`pyproject.toml`; a turn-end step is registered there on its own instead, "
        f"under its {CodeReference(target=HookStepGroup).path}, so a turn's "
        "end can import only the steps it runs. "
        f"`{(BasstlerRepositoryLocation.PLUGIN / PluginLocation.HOOK_REGISTRATIONS).as_posix()}` and "
        f"the frontmatter and title of every skill's `{SkillLocation.INSTRUCTIONS.as_posix()}` "
        f"are generated from the playbook: change a hook or a {CodeReference(target=Skill).path} "
        f"class in its contribution and run `{SkillsCommand.BUILD.invocation}`, never "
        "edit the generated parts; a skill's instructions below its title are written by "
        "hand"
    )

    EXTEND_A_SKILL_BY_SUBCLASSING_IT = (
        "A skill that follows another skill's steps, adding to them, is declared as a "
        f"subclass of that skill's {CodeReference(target=Skill).path} class, whose generated "
        "part links the base, and declares only the tools it adds; extensions may "
        f"chain. Its `{SkillLocation.INSTRUCTIONS.as_posix()}` only adds, never "
        "replacing a step: every section is headed "
        f"`{MarkdownMarkup.SECTION_MARKER}{StepHeading.ADDITION}<n>:`, naming a "
        f"`{MarkdownMarkup.SECTION_MARKER}<n>. ` step of its root skill (checked by "
        f"`{SkillsCommand.BUILD.invocation}`)"
    )

    MIX_IN_A_SKILL_PART = (
        "Instructions only some skills need are a "
        f"{CodeReference(target=SkillPart).path} mixin: a document beside the skills' "
        "directories with one section per "
        f"{CodeReference(target=ProcedureStep).path} it adds to, at least one, which the "
        "generated part of "
        "each skill mixing it in links at that step's number in its root skill, "
        "which declares each step once "
        f"(checked by `{SkillsCommand.BUILD.invocation}`)"
    )

    NAME_FILES_AND_VARIABLES_ONCE = (
        "Name every file and directory once, in the `locations` module of the "
        "distribution whose code alone names it, or in "
        f"{CodeReference(target=locations).path} when several distributions name it or only "
        "the plugin's shell scripts and the tests that check them do; every environment "
        "variable once, in that distribution's `environment` module, or in "
        f"{CodeReference(target=environment).path} on the same terms"
    )

    ONLY_DECLARED_DEPENDENCIES = (
        "Each distribution depends only on the libraries its `pyproject.toml` lists, "
        "and `uv.lock` pins what the workspace installs; change a requirement there "
        "and run `uv lock`. Code that comes from `krrood` is imported from the "
        "released krrood distribution that ships it, listed in `pyproject.toml`; code "
        "no release ships in a form basstler can use is copied, and the copied module "
        "says so and cites krrood with `` :cite:`krrood` ``, whose entry is in "
        "`docs/references.bib`"
    )

    NEVER_REQUIRE_A_DOWNSTREAM_DISTRIBUTION = (
        "No basstler distribution requires "
        f"`{DownstreamDistribution.KRROOD_DEVELOPMENT_TOOLS}`, which requires "
        "basstler: dependencies run from `krrood-core` to basstler to "
        f"`{DownstreamDistribution.KRROOD_DEVELOPMENT_TOOLS}`",
        (),
        DownstreamRequirementChecker(),
    )

    IMPORT_ONLY_LISTED_PACKAGES = (
        "A package imports only the basstler packages its pyproject lists: every "
        "module belongs to the distribution whose `packages/<part>` folder holds it, "
        "and imports only from that distribution and the ones its `pyproject.toml` "
        f"lists, which {CodeReference(target=package_map).path} reads into layers; it imports "
        "only the third-party libraries that `pyproject.toml` or a distribution it "
        "lists requires, directly or through what those libraries require",
        (),
        PackageBoundaryChecker(),
    )

    RUN_THE_SUITES_A_CHANGE_CAN_AFFECT = (
        "Before pushing, commit and run every suite the change can affect, chosen as CI "
        "chooses them: `.venv/bin/python -m basstler.affected_tests run --changed-since "
        "origin/main --unread-file runs-no-suite -- -n 4`. The suites of the packages it "
        "touches are not enough: other suites test the skills' documents and use the "
        "shared helpers"
    )


class PortabilityRules(Section):
    """
    The rules that keep the package and its suite working on Windows as on Linux.
    """

    @classproperty
    @override
    def parent(cls) -> type[Section]:
        """
        :attr:`Section.parent`: :class:`ProjectRules`.
        """
        return ProjectRules

    START_BASH_THROUGH_ITS_LOCATOR = (
        f"Start bash through {CodeReference(target=Bash).path}, never by its name: Windows "
        "resolves a bare `bash` to WSL's launcher instead of Git Bash",
        (),
        BashByNameChecker(),
    )

    READ_AND_WRITE_TEXT_THROUGH_TEXT_FILE = (
        f"Read and write text through {CodeReference(target=TextFile).path}, never with a "
        "path's `read_text` and `write_text`: it is always UTF-8, so no caller "
        "spells the encoding",
        (),
        TextFileChecker(),
    )

    READ_AND_WRITE_TEXT_AS_UTF_8 = (
        'Read and write text as UTF-8: pass `encoding="utf-8"` to every '
        "`read_text`, `write_text`, text-mode `open` and `subprocess` call that "
        "decodes its output, never `text=True`. Windows falls back to a code page "
        "that cannot encode most of Unicode",
        (),
        LocaleEncodingChecker(),
    )

    BUILD_FILE_URLS_WITH_AS_URI = (
        "Build a file URL with `Path.as_uri()`, never by putting a path after "
        "`file://`: a Windows path gives no valid URL that way",
        (),
        FileUriChecker(),
    )

    WRITE_PATHS_AS_POSIX_TEXT = (
        "Turn a path into text with `as_posix()`, never with `str()`, an f-string "
        "field or a bare `os.path.relpath`: Windows separates the parts with `\\`, "
        "where git, the documents and every comparison expect `/`. Text given to "
        f"{' or '.join(f'`{name}`' for name in sorted(environment.EnvironmentVariable.holding_folder_lists))} "
        "comes from `os.fspath()` instead: Git Bash splits such a list of folders at "
        "colons, so it reads `D:/a/x` as `D` and `/a/x`",
        (),
        PosixPathTextChecker(),
    )

    REMOVE_TREES_THROUGH_DIRECTORY_TREE = (
        f"Remove a directory through {CodeReference(target=DirectoryTree).path}, never with "
        "`shutil.rmtree`: Windows refuses to delete the read-only object files git "
        "leaves in a clone",
        (),
        DirectoryTreeRemovalChecker(),
    )

    MOVE_THE_HOME_DIRECTORY_BY_PATCHING_PATH_HOME = (
        "Move the home directory in a test by patching `Path.home`, never by setting "
        "`HOME`: Windows reads `USERPROFILE`, so a test that sets `HOME` reads the "
        "real home there",
        (),
        HomeVariableChecker(),
    )


class TemplatedPostsRules(Section):
    """
    The rules on what basstler posts on GitHub.
    """

    @classproperty
    @override
    def parent(cls) -> type[Section]:
        """
        The project's rules, which these belong to.
        """
        return ProjectRules

    POST_FROM_A_TEMPLATE = (
        "Every issue and comment basstler posts is a `basstler.github.post.GitHubPost`: "
        "a class whose fields are its sections' texts, each annotated with its "
        "`PostSection`, which renders the body and reads it back. Declare a post class "
        "for every new kind of post; its marker names it by its class name, so a class "
        "renamed once posts of it exist keeps its old name as its `kind`. Never post "
        "free text"
    )

    NEVER_POST_THROUGH_THE_COMMAND_LINE = (
        "Post an issue or a comment by sending a `NewIssue` or `IssueComment` built "
        "from a post, never through GitHub's command line (`gh issue comment`, "
        "`gh issue create`, `gh pr comment`, `gh pr review`)",
        (),
        GitHubCommandLinePostChecker(),
    )


class AgentInstructionsRules(Section):
    """
    The rules on this repository's ``AGENTS.md``.
    """

    @classproperty
    @override
    def parent(cls) -> type[Section]:
        """
        :attr:`Section.parent`: :class:`ProjectRules`.
        """
        return ProjectRules

    GENERATE_THE_AGENTS_FILE = (
        "`AGENTS.md` is generated from the sections in "
        f"{CodeReference(target=rules).path}; change a rule there and run "
        f"`{CodeRulesCommand.AGENTS_MD.invocation}`, never edit the file"
    )

    LINK_EVERY_CHECKER_TO_ITS_RULE = (
        "A script that finds code breaking a rule is a "
        f"{CodeReference(target=CodeRuleChecker).path}, set as that rule's "
        "`checker`, so the rule and its check are declared together"
    )

    DECLARE_EACH_FIX_ON_ITS_CHECKER = (
        "Where every violation of a rule has one correct fix, its checker is a "
        f"{CodeReference(target=FixableChecker).path}: its {CodeReference(target=CodeFix).path} builds "
        "the replacement and declares whether behaviour changes. Give the fix examples "
        "as `before.py` and `after.py` in "
        "`test_support/basstler_testing/dataset/rule-fixes/<checker class>/"
        "<example>/`, which the suite tests, and apply it with "
        f"`{CodeRulesCommand.FIX.invocation}`, never by hand"
    )

    SHOW_WHAT_A_PATTERN_MATCHES = (
        f"The docstring of every {CodeReference(target=CodePattern).path} shows, as a "
        "doctest the suite runs, code it matches, and close to it code it does not "
        "where that is not plain",
        (),
        PatternExampleChecker(),
    )


class ReleasesRules(Section):
    """
    The rules on releases.
    """

    @classproperty
    @override
    def parent(cls) -> type[Section]:
        """
        :attr:`Section.parent`: :class:`ProjectRules`.
        """
        return ProjectRules

    VERSION_FROM_THE_TAG = (
        "No file carries the version: the release workflow tags the merge commit, "
        "and `hatch-vcs` reads the version from that tag"
    )

    DECIDE_EVERY_RELEASE = (
        "Every pull request decides its release: label it `release:minor` for a new"
        " feature or capability, `release:major` for a breaking change (removed or "
        "renamed commands, flags, files or settings a user relies on), and leave it"
        " unlabelled for a patch. A user relies on a name when the user documentation "
        "tells people to type or write it. Say which and why in the description"
    )
