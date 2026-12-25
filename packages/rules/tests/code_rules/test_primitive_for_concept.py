"""
Tests for :mod:`basstler.code_rules.primitive_for_concept`: the values it reports.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.code_rules.locations import CodeRulesProjectLocation
from basstler.code_rules.primitive_for_concept import PrimitiveForConceptChecker
from basstler.git.commit import GitCommit
from basstler.locations import WorkspaceLocation
from basstler.text_file import TextFile

from basstler_testing.constants.paths import PrimitiveForConceptSnippet

from .marked_snippet import MarkedSnippet

# %% a project


def project_file(*, root: Path, path: Path, content: Path) -> Path:
    """
    :return: A copy of *content* at *path* in the repository at *root*.
    """
    file = root / path
    file.parent.mkdir(parents=True, exist_ok=True)
    TextFile(path=file).write(text=TextFile(path=content).read())
    return file


@pytest.fixture
def repository_root(tmp_path: Path) -> Path:
    """
    :return: A directory that is a repository's root.
    """
    (tmp_path / WorkspaceLocation.GIT_DIRECTORY).mkdir()
    return tmp_path


def listing_project_file(
    *, root: Path, path: Path, content: Path, listed: Path
) -> Path:
    """
    :return: A copy of *content* in a repository whose list of concepts is *listed*.
    """
    project_file(root=root, path=CodeRulesProjectLocation.CONCEPTS, content=listed)
    return project_file(root=root, path=path, content=content)


# %% what is reported


@pytest.mark.parametrize(
    "path",
    [
        PrimitiveForConceptSnippet.REPORTED,
        PrimitiveForConceptSnippet.REPORTED_AS_WRITTEN,
        PrimitiveForConceptSnippet.LEFT_ALONE,
        PrimitiveForConceptSnippet.UNIMPORTABLE,
    ],
)
def test_the_marked_values_alone_are_reported(repository_root: Path, path: Path):
    """
    Each snippet marks the plain text to report, among values to leave alone.
    """
    file = listing_project_file(
        root=repository_root,
        path=Path(path.name.removesuffix(".txt")),
        content=path,
        listed=PrimitiveForConceptSnippet.CONCEPTS,
    )
    snippet = MarkedSnippet(path=file)
    assert snippet.reported_code(checker=PrimitiveForConceptChecker()) == (
        snippet.marked_code
    )


def test_a_class_of_the_same_name_elsewhere_is_not_the_listed_one(
    repository_root: Path,
):
    """
    Both the class and its module are named as the listed ones.
    """
    file = listing_project_file(
        root=repository_root,
        path=Path("tree/branch.py"),
        content=PrimitiveForConceptSnippet.LOOKALIKE,
        listed=PrimitiveForConceptSnippet.CONCEPTS,
    )
    snippet = MarkedSnippet(path=file)
    assert snippet.reported_code(checker=PrimitiveForConceptChecker()) == (
        snippet.marked_code
    )


@pytest.mark.parametrize(
    ("path", "is_the_listed_one"),
    [(Path("shop/use.py"), False), (Path("basstler/git/use.py"), True)],
)
def test_a_relative_import_is_read_from_the_file_holding_it(
    repository_root: Path, path: Path, is_the_listed_one: bool
):
    """
    ``.branch`` names the listed module only beside it.
    """
    file = listing_project_file(
        root=repository_root,
        path=path,
        content=PrimitiveForConceptSnippet.RELATIVE_IMPORT,
        listed=PrimitiveForConceptSnippet.CONCEPTS,
    )
    snippet = MarkedSnippet(path=file)
    assert snippet.reported_code(checker=PrimitiveForConceptChecker()) == (
        [] if is_the_listed_one else snippet.marked_code
    )


def test_a_module_inside_another_package_is_not_the_listed_one(repository_root: Path):
    """
    ``vendor.basstler.git.branch`` only ends in the listed module's name.
    """
    file = listing_project_file(
        root=repository_root,
        path=Path("vendor/basstler/git/branch.py"),
        content=PrimitiveForConceptSnippet.LOOKALIKE,
        listed=PrimitiveForConceptSnippet.CONCEPTS,
    )
    for package in ("vendor", "vendor/basstler", "vendor/basstler/git"):
        TextFile(path=repository_root / package / "__init__.py").write(text="")
    snippet = MarkedSnippet(path=file)
    assert snippet.reported_code(checker=PrimitiveForConceptChecker()) == (
        snippet.marked_code
    )


def test_the_message_names_the_class_the_project_lists(repository_root: Path):
    """
    Another class of basstler is named ``Commit``, which holds a commit's checks.
    """
    file = listing_project_file(
        root=repository_root,
        path=Path("values.py"),
        content=PrimitiveForConceptSnippet.REPORTED,
        listed=PrimitiveForConceptSnippet.CONCEPTS,
    )
    description = next(
        violation.description
        for violation in PrimitiveForConceptChecker().violations(path=file)
        if violation.description.startswith("`commit`")
    )
    assert f"`{GitCommit.__name__}` of `{GitCommit.__module__}`" in description


# %% what a project asks for


@pytest.mark.parametrize(
    ("path", "is_reported"),
    [
        (Path("shop/send.py"), True),
        (Path("shop/affected_tests.py"), True),
        (Path("tests/send.py"), False),
        (Path("shop_testing/send.py"), False),
        (Path("shop/test_send.py"), False),
        (Path("shop/send_test.py"), False),
        (Path("conftest.py"), False),
    ],
)
def test_a_project_is_held_to_its_own_list_outside_its_tests(
    repository_root: Path, path: Path, is_reported: bool
):
    """
    The list names ``order`` alone, so the ``branch`` beside it stays.
    """
    file = listing_project_file(
        root=repository_root,
        path=path,
        content=PrimitiveForConceptSnippet.PROJECT_VALUES,
        listed=PrimitiveForConceptSnippet.PROJECT_LIST,
    )
    violations = list(PrimitiveForConceptChecker().violations(path=file))
    assert [violation.description.split("`")[1] for violation in violations] == (
        ["order"] if is_reported else []
    )


def test_a_project_without_a_list_is_told_nothing(repository_root: Path):
    """
    The names alone promise nothing until the project says which classes it has.
    """
    file = project_file(
        root=repository_root,
        path=Path("values.py"),
        content=PrimitiveForConceptSnippet.REPORTED,
    )
    assert list(PrimitiveForConceptChecker().violations(path=file)) == []
