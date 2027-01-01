"""
Tests for :mod:`basstler.code_rules.posix_path_text`: reporting paths turned into text
that separates their parts with ``\\`` on Windows.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import libcst

from basstler import locations, text_file
from basstler.code_rules.checker import CheckerSuite, CodeRuleViolation
from basstler.code_rules.posix_path_text import PosixPathTextChecker
from basstler.text_file import TextFile

from basstler_testing.constants.paths import PosixPathTextSnippet, RepositoryLocation

# %% text that is no path


def test_text_that_is_no_known_path_is_not_reported():
    """
    Text of no path, of a path whose type the module does not show, and POSIX text are
    left alone.
    """
    assert (
        list(PosixPathTextChecker().violations(path=PosixPathTextSnippet.OTHER_TEXT))
        == []
    )


# %% the modules read


def test_only_the_modules_an_asked_name_leads_to_are_parsed(monkeypatch):
    """
    Telling whether a converted name is a path enumeration parses the module it comes
    from, and no other module the checked file imports.
    """
    parsed_sources = []
    parse_module = libcst.parse_module

    def record_parse(source: str) -> libcst.Module:
        """
        Parse *source* and remember it.
        """
        parsed_sources.append(source)
        return parse_module(source)

    snippet, enumerations, unasked = (
        TextFile(path=Path(path)).read()
        for path in (
            PosixPathTextSnippet.IMPORTED_PATH,
            locations.__file__,
            text_file.__file__,
        )
    )
    checker = PosixPathTextChecker()
    assert parsed_sources == []

    with monkeypatch.context() as patched:
        patched.setattr(libcst, "parse_module", record_parse)
        violations = list(checker.violations(path=PosixPathTextSnippet.IMPORTED_PATH))

    assert len(violations) == 1
    assert unasked not in parsed_sources
    assert parsed_sources == [snippet, enumerations]


# %% this repository


@dataclass(frozen=True, kw_only=True, order=True)
class PathTextInSource:
    """
    Code of this repository that turns a path into text.
    """

    file: PurePosixPath
    """
    The file holding it, relative to the repository's root.
    """

    source: str
    """
    The lines it stands on, joined without their indentation.
    """

    @classmethod
    def from_violation(cls, *, violation: CodeRuleViolation) -> PathTextInSource:
        """
        :param violation: What :class:`PosixPathTextChecker` reports.
        :return: The code it is about.
        """
        lines = TextFile(path=violation.path).read().splitlines()
        return cls(
            file=PurePosixPath(violation.path.relative_to(RepositoryLocation.ROOT)),
            source="".join(
                line.strip()
                for line in lines[violation.first_line - 1 : violation.last_line]
            ),
        )


LOGON_TASK = PurePosixPath("packages/hub/src/basstler/plan_site/logon_task.py")
"""
The module that writes the task Windows starts at logon.
"""

LOGON_TASK_TESTS = PurePosixPath("packages/hub/tests/plan_site/test_logon_task.py")
"""
The tests of that module.
"""

HANDED_TO_WINDOWS = (
    PathTextInSource(
        file=LOGON_TASK,
        source="program=str(Path(self.command.program)"
        ".with_name(WindowlessInterpreterWord.PROGRAM)),",
    ),
    PathTextInSource(file=LOGON_TASK, source="str(SiteTemplate.END_LOGON_TASK),"),
    PathTextInSource(
        file=LOGON_TASK_TESTS,
        source="str(Path(service.command.program)"
        ".with_name(WindowlessInterpreterWord.PROGRAM)),",
    ),
    PathTextInSource(
        file=LOGON_TASK_TESTS,
        source="assert arguments[arguments.index(PowerShellWord.FILE) + 1] == str("
        "SiteTemplate.END_LOGON_TASK)",
    ),
    PathTextInSource(
        file=PurePosixPath("test_support/basstler_testing/fixtures.py"),
        source="search_path = [str(Path(sys.executable).parent)]",
    ),
)
"""
The places that hand a path to Windows in its own spelling, which the rule does not let
through yet; pull request 543 decides how it does.
"""


def test_only_paths_handed_to_windows_are_turned_into_other_text(repository_sources):
    """
    Every path the packages, the scripts and the suite turn into text is POSIX text,
    which reads the same on Windows, except where Windows itself takes the path.
    """
    violations = CheckerSuite(checkers=(PosixPathTextChecker(),)).violations(
        paths=repository_sources
    )
    assert sorted(
        PathTextInSource.from_violation(violation=violation) for violation in violations
    ) == sorted(HANDED_TO_WINDOWS)
