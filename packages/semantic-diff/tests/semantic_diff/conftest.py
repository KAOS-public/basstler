"""
Fixtures of the comparisons these tests look at.
"""

from __future__ import annotations

import pytest

from basstler.semantic_diff.document import SemanticDiffDocument
from basstler.semantic_diff.document_builder import (
    ChangeDescription,
    DocumentBuilder,
)
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.semantic_diff.planted_cases import CaseRun, PlantedCase

# %% a change to a function, its helper and its tests


@pytest.fixture(scope="session")
def chain_of_changes(tmp_path_factory: pytest.TempPathFactory) -> CaseRun:
    """
    :return: The change, written out as two commits.
    """
    case = PlantedCase.read(DatasetLocation.CHAIN_OF_CHANGES.value)
    directory = tmp_path_factory.mktemp("chain") / "project"
    return CaseRun(case, directory, declares_import_root=True)


@pytest.fixture(scope="session")
def chain_document(chain_of_changes: CaseRun) -> SemanticDiffDocument:
    """
    :return: Its document.
    """
    description = ChangeDescription("A tax on prices")
    return DocumentBuilder(chain_of_changes.comparison, description).document()
