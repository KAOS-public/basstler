"""
Tests for the rules and the ``AGENTS.md`` generated from them.
"""

from __future__ import annotations

import gc
import shutil
from collections.abc import Iterator
from pathlib import Path, PurePosixPath

import pytest
from krrood.exceptions import DataclassException

from basstler import locations
from basstler.code_rules import rules
from basstler.code_rules.commands import CodeRulesCommand
from basstler.code_rules.instructions import AgentsInstructions
from basstler.code_rules.rule import CodeReference, Section
from basstler.code_rules.rule_module import RuleModule
from basstler.code_rules.rules import code_quality
from basstler.code_rules.rules.code_quality import DocumentationRules
from basstler.code_rules.rules.project import (
    AgentInstructionsRules,
    PackageAndPluginRules,
    PortabilityRules,
    TemplatedPostsRules,
)
from basstler.code_rules.rules.security import SecurityRules
from basstler.code_rules.rules.size_limits import SizeLimitsRules
from basstler.text_file import TextFile
from basstler_testing.constants.paths import (
    PlaybookSnippet,
    RepositoryLocation,
    RuleSectionsFile,
)
from basstler_testing.dataset.code_rules import shared_section
from basstler_testing.dataset.code_rules.rule_sections import (
    DesignPrinciplesRules,
    ErrorsRules,
    ReleasesThroughCIRules,
    VerificationRules,
)

# %% sections


@pytest.fixture
def repository_sections() -> list[type[Section]]:
    """
    :return: The repository's top-level sections.
    """
    return RuleModule(module=rules).sections


def test_the_file_lists_the_rules_of_its_sections_under_their_headings(tmp_path):
    """
    Rules are listed under their sections' headings, details nested below their rule,
    and a checked rule names the command that checks it.
    """
    instructions = AgentsInstructions(
        repository_root=tmp_path, sections=[DesignPrinciplesRules, VerificationRules]
    )

    assert instructions.text == RuleSectionsFile.EXPECTED_TEXT.read_text(
        encoding="utf-8"
    ).format(
        source_path=DesignPrinciplesRules.source_path,
        generate_command=CodeRulesCommand.AGENTS_MD.invocation,
        check_command=CodeRulesCommand.CHECK.invocation,
    )


def test_a_section_s_source_path_is_written_the_same_on_every_platform():
    """
    The path is a pure POSIX path, so ``AGENTS.md`` names it with forward slashes on
    Windows too and stays what the committed file holds.
    """
    assert type(DesignPrinciplesRules.source_path) is PurePosixPath


def test_a_section_is_nested_in_the_section_its_parent_returns():
    """
    A section's parent is the section its :attr:`Section.parent` override returns.
    """
    assert ErrorsRules.parent is DesignPrinciplesRules


def test_the_subsections_of_a_section_are_the_sections_nested_in_it():
    """
    A section's subsections are the sections naming it as their parent.
    """
    assert DesignPrinciplesRules.subsections == [ErrorsRules]


def test_a_title_names_the_topic_keeping_acronyms_in_capitals():
    """
    A section's title is its name in words, without the ``Rules`` suffix.
    """
    assert ReleasesThroughCIRules.title == "Releases through CI"


def test_no_two_sibling_sections_share_a_title(repository_sections):
    """
    Every heading is unique among its siblings.
    """
    sibling_titles = [[section.title for section in repository_sections]]
    sibling_titles += [
        [subsection.title for subsection in section.subsections]
        for top_level_section in repository_sections
        for section in top_level_section.descendants
    ]

    assert all(len(titles) == len(set(titles)) for titles in sibling_titles)


def test_the_checkers_are_those_of_the_checked_rules():
    """
    The checkers the repository's rules declare, in the order the rules are listed.
    """
    assert RuleModule(module=rules).checkers == (
        code_quality.CodeStyleRules.DECLARED_CLASS_KINDS.checker,
        code_quality.CodeStyleRules.KEYWORD_ONLY_DATACLASS_FIELDS.checker,
        code_quality.CodeStyleRules.KEYWORD_ONLY_METHOD_PARAMETERS.checker,
        code_quality.CodeStyleRules.NO_HAND_WRITTEN_FIELD_ACCESSORS.checker,
        code_quality.CodeStyleRules.NO_RUNTIME_IMPORTS_UNDER_TYPE_CHECKING.checker,
        code_quality.NamingRules.NO_LEADING_PREPOSITIONS.checker,
        code_quality.NamingRules.NO_REBOUND_NAMES.checker,
        code_quality.DesignPrinciplesRules.NO_PROTOCOLS.checker,
        code_quality.DesignPrinciplesRules.CORE_LOADS_ONLY_CORE.checker,
        code_quality.DesignPrinciplesRules.ADDRESSES_ON_THEIR_SUBJECT.checker,
        code_quality.MethodsRules.NO_SUPERFLUOUS_NESTING.checker,
        code_quality.MethodsRules.NO_MAIN_WORK_IN_A_CONDITION.checker,
        code_quality.ErrorsRules.WORD_MESSAGES_IN_THE_EXCEPTION.checker,
        code_quality.ConstantsAndClassLevelValuesRules.NO_CAPITALS_AT_MODULE_LEVEL.checker,
        code_quality.MutabilityRules.NO_MUTABLE_DATACLASS_DEFAULTS.checker,
        code_quality.StructuredDataRules.NO_PATTERN_TEXT.checker,
        SizeLimitsRules.FEW_INPUTS.checker,
        SizeLimitsRules.FEW_PATHS.checker,
        SizeLimitsRules.SHORT_FUNCTIONS.checker,
        SizeLimitsRules.SHORT_MODULES.checker,
        DocumentationRules.DOCUMENT_EVERY_CONSTRUCT.checker,
        DocumentationRules.NO_COMMENTED_OUT_CODE.checker,
        DocumentationRules.SHORT_DOCSTRINGS.checker,
        SecurityRules.NO_KNOWN_WEAKNESSES.checker,
        PackageAndPluginRules.NEVER_REQUIRE_A_DOWNSTREAM_DISTRIBUTION.checker,
        PackageAndPluginRules.IMPORT_ONLY_LISTED_PACKAGES.checker,
        PortabilityRules.START_BASH_THROUGH_ITS_LOCATOR.checker,
        PortabilityRules.READ_AND_WRITE_TEXT_THROUGH_TEXT_FILE.checker,
        PortabilityRules.READ_AND_WRITE_TEXT_AS_UTF_8.checker,
        PortabilityRules.BUILD_FILE_URLS_WITH_AS_URI.checker,
        PortabilityRules.WRITE_PATHS_AS_POSIX_TEXT.checker,
        PortabilityRules.REMOVE_TREES_THROUGH_DIRECTORY_TREE.checker,
        PortabilityRules.MOVE_THE_HOME_DIRECTORY_BY_PATCHING_PATH_HOME.checker,
        TemplatedPostsRules.NEVER_POST_THROUGH_THE_COMMAND_LINE.checker,
        AgentInstructionsRules.SHOW_WHAT_A_PATTERN_MATCHES.checker,
    )


def test_the_repository_agents_file_is_generated_from_its_rules():
    """
    The committed ``AGENTS.md`` is what the rules generate.
    """
    assert AgentsInstructions.from_repository(
        repository_root=RepositoryLocation.ROOT
    ).is_current()


# %% code named by rules


def test_a_class_is_named_by_its_import_path():
    """
    A class is named by the module defining it and its qualified name.
    """
    assert CodeReference(target=DataclassException).path == (
        f"`{DataclassException.__module__}.{DataclassException.__qualname__}`"
    )


def test_a_module_is_named_by_its_import_path():
    """
    A module is named by its own name.
    """
    assert CodeReference(target=locations).path == f"`{locations.__name__}`"


def test_an_object_is_named_by_the_module_it_is_imported_from():
    """
    An object re-exported by another module is named by that module.
    """
    assert CodeReference(target=pytest.raises, public_module=pytest).path == (
        f"`{pytest.__name__}.{pytest.raises.__qualname__}`"
    )


# %% writing the file


def test_writing_replaces_the_file_with_the_rules(tmp_path: Path):
    """
    Writing makes a stale ``AGENTS.md`` current.
    """
    instructions = AgentsInstructions.from_repository(repository_root=tmp_path)
    instructions.path.write_text("stale", encoding="utf-8")

    instructions.write()

    assert instructions.is_current()


# %% a project's own rules


@pytest.fixture(scope="module")
def nesting_project(tmp_path_factory) -> Path:
    """
    :return: A project whose playbook reads its own rules module by path, one for all
        tests, as each project read adds its sections to the shared one.
    """
    return shutil.copytree(
        PlaybookSnippet.NESTED_RULE_SECTIONS,
        tmp_path_factory.mktemp("nesting") / "project",
    )


@pytest.fixture
def no_garbage_collection() -> Iterator[None]:
    """
    Keep every class alive that nothing refers to any more.
    """
    gc.disable()
    yield
    gc.enable()


def nested_sections_text() -> str:
    """
    :return: The ``AGENTS.md`` the nesting project must have.
    """
    return (
        TextFile(path=RuleSectionsFile.EXPECTED_NESTED_TEXT)
        .read()
        .format(
            shared_source_path=shared_section.SharedRules.source_path,
            generate_command=CodeRulesCommand.AGENTS_MD.invocation,
            check_command=CodeRulesCommand.CHECK.invocation,
        )
    )


def test_nested_sections_of_a_project_are_written_after_a_garbage_collection(
    nesting_project,
):
    """
    Nothing but the nesting refers to them once the playbook is read.
    """
    instructions = AgentsInstructions.from_repository(repository_root=nesting_project)
    gc.collect()
    instructions.write()

    assert TextFile(path=instructions.path).read() == nested_sections_text()


def test_nested_sections_of_a_project_are_written_once_when_its_playbook_is_read_twice(
    nesting_project, no_garbage_collection
):
    """
    A second read does not nest a second copy under the shared section.
    """
    AgentsInstructions.from_repository(repository_root=nesting_project)
    instructions = AgentsInstructions.from_repository(repository_root=nesting_project)
    instructions.write()

    assert TextFile(path=instructions.path).read() == nested_sections_text()
