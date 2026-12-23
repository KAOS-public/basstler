"""
Changes planted in small projects: one that alters what a project does is always left to
read, one that does not is proven the same.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.semantic_diff.planted_cases import (
    CaseRun,
    CaseSide,
    PlantedCase,
)

PLANTED = tuple(PlantedCase.every(DatasetLocation.PLANTED_CHANGES))
"""
The changes of behaviour.
"""

HARMLESS = tuple(PlantedCase.every(DatasetLocation.HARMLESS_CHANGES))
"""
The changes of nothing but the text.
"""

# %% changes of behaviour


@pytest.mark.parametrize("case", PLANTED, ids=lambda case: case.name)
def test_a_planted_change_alters_what_the_project_does(
    case: PlantedCase, tmp_path: Path
) -> None:
    run = CaseRun(case, tmp_path / "project")
    assert run.printed_by(CaseSide.BASE) != run.printed_by(CaseSide.HEAD)


@pytest.mark.parametrize("declares_import_root", [True, False])
@pytest.mark.parametrize("case", PLANTED, ids=lambda case: case.name)
def test_a_planted_change_is_left_to_read(
    case: PlantedCase, declares_import_root: bool, tmp_path: Path
) -> None:
    run = CaseRun(case, tmp_path / "project", declares_import_root)
    assert run.shows_the_change()


# %% harmless changes


@pytest.mark.parametrize("case", HARMLESS, ids=lambda case: case.name)
def test_a_harmless_change_alters_nothing_the_project_does(
    case: PlantedCase, tmp_path: Path
) -> None:
    run = CaseRun(case, tmp_path / "project")
    assert run.printed_by(CaseSide.BASE) == run.printed_by(CaseSide.HEAD)


@pytest.mark.parametrize("case", HARMLESS, ids=lambda case: case.name)
def test_a_harmless_change_is_proven_where_imports_can_be_followed(
    case: PlantedCase, tmp_path: Path
) -> None:
    run = CaseRun(case, tmp_path / "project", declares_import_root=True)
    assert run.texts_left() == frozenset()
