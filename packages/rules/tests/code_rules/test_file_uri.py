"""
Tests for :mod:`basstler.code_rules.file_uri`: reporting file URLs built by putting a
path after ``file://``.
"""

from __future__ import annotations

from basstler.code_modification.source_file import EditablePythonSourceFile
from basstler.code_rules.checker import CheckerSuite
from basstler.code_rules.file_uri import FileUriChecker
from basstler.code_rules.fixes import SourceFixer

from basstler_testing.constants.paths import FileUriSnippet

from .marked_snippet import MarkedSnippet

# %% file URLs


def test_a_path_put_after_the_file_scheme_is_reported():
    """
    Each formatted string that is ``file://`` followed by one path is reported.
    """
    snippet = MarkedSnippet(path=FileUriSnippet.PATH_AFTER_SCHEME)
    assert snippet.reported_code(checker=FileUriChecker()) == [
        'url = f"file://{repository}"',
        'nested_url = str(f"file://{repository.parent}")',
    ]


def test_a_path_put_after_the_file_scheme_in_another_way_is_reported():
    """
    How the string is put together makes no difference to the URL it gives.
    """
    snippet = MarkedSnippet(path=FileUriSnippet.BUILT_IN_OTHER_WAYS)
    assert snippet.reported_code(checker=FileUriChecker()) == [
        'added = "file://" + str(repository)',
        'page_added = "file://" + repository.as_posix() + "/page.html"',
        'with_root = f"file:///{repository}"',
    ]


def test_what_has_no_url_of_its_own_is_reported_without_a_fix():
    """
    Text has no :meth:`pathlib.PurePath.as_uri`, and that of a relative path raises, so
    the fix leaves the string as it is.
    """
    snippet = MarkedSnippet(path=FileUriSnippet.CHANGED_AS_TEXT)
    source_file = EditablePythonSourceFile(path=snippet.path)

    assert snippet.reported_code(checker=FileUriChecker()) == [
        'quoted = "file://" + quote(page.as_posix())',
        'interpolated = f"file://{quote(page.as_posix())}"',
        'stripped = "file:///" + page.as_posix().lstrip("/")',
        'replaced = "file:///" + str(page).replace("\\\\", "/")',
        'optional = "file://" + (str(page) if page else "")',
        'sliced = "file:///" + str(page)[1:]',
        'sliced_posix = "file:///" + page.as_posix()[1:]',
        'sliced_in_place = f"file:///{str(page)[1:]}"',
        'sliced_posix_in_place = f"file:///{page.as_posix()[1:]}"',
        'relative = "file:///" + page.relative_to("/").as_posix()',
        """relative_in_place = f"file:///{page.relative_to('/')}\"""",
        """relative_page = f"file://{Path('page.html')}\"""",
        'converted = "file://" + str(quote("page.html"))',
        'name = "file:///" + str(page.name)',
        'added_as_it_is = "file://" + quoted',
        'own_file = f"file://{__file__}"',
        """from_environment = f"file://{os.environ['HOME']}\"""",
        'from_arguments = f"file://{sys.argv[1]}"',
        'interpreter = f"file://{sys.executable}"',
    ]
    fixed = SourceFixer(checkers=(FileUriChecker(),)).fix_module(
        source_file=source_file
    )
    assert fixed.result.code == source_file.read()


def test_other_urls_are_not_reported():
    """
    URLs that are anything but ``file://`` and one unconverted path are left alone.
    """
    assert list(FileUriChecker().violations(path=FileUriSnippet.OTHER_URLS)) == []


# %% this repository


def test_no_code_in_the_repository_puts_a_path_after_the_file_scheme(
    repository_sources,
):
    """
    Every file URL the package, its scripts and its suite build comes from
    :meth:`pathlib.PurePath.as_uri`, which Windows paths need.
    """
    violations = CheckerSuite(checkers=(FileUriChecker(),)).violations(
        paths=repository_sources
    )
    assert [violation.render() for violation in violations] == []
