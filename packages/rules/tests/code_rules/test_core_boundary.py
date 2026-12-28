"""
Tests for :mod:`basstler.code_rules.core_boundary`: the imports it reports.
"""

from __future__ import annotations

import pytest

from basstler.code_rules.core_boundary import CoreBoundary, CoreBoundaryChecker
from basstler_testing.constants.paths import CoreBoundarySnippet

from .marked_snippet import MarkedSnippet

# %% imports a core module runs when it is loaded


@pytest.mark.parametrize(
    "path",
    [
        CoreBoundarySnippet.CROSSING_THE_BOUNDARY,
        CoreBoundarySnippet.CORE_WITHOUT_DEPENDENCIES,
        CoreBoundarySnippet.CORE_IN_SHARED_NAMESPACE,
    ],
)
def test_every_import_crossing_the_boundary_is_reported(path: CoreBoundarySnippet):
    """
    Each import that loads a module outside core or an undeclared library.
    """
    snippet = MarkedSnippet(path=path)

    assert snippet.reported_lines(checker=CoreBoundaryChecker()) == (
        snippet.marked_lines
    )


@pytest.mark.parametrize(
    "path",
    [
        CoreBoundarySnippet.INSIDE_THE_BOUNDARY,
        CoreBoundarySnippet.MODULE_OUTSIDE_CORE,
        CoreBoundarySnippet.MODULE_OF_UNDECLARED_CORE,
    ],
)
def test_imports_inside_the_boundary_are_not_reported(path: CoreBoundarySnippet):
    """
    What a declared library requires in turn is allowed, and so is every import outside
    core or where no core is declared.
    """
    snippet = MarkedSnippet(path=path)

    assert snippet.reported_code(checker=CoreBoundaryChecker()) == []


def test_a_module_outside_core_reports_what_it_loads_through_its_imports():
    """
    The module draws with matplotlib, which core does not declare.
    """
    boundary = CoreBoundary.from_directory(directory=CoreBoundarySnippet.DECLARED_CORE)

    assert boundary.distributions_loaded_beyond_core(
        module="mimic_package.drawing"
    ) == {"matplotlib"}
