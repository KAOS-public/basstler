"""
What each source of renames says about the renames it accepts.
"""

from __future__ import annotations

import pytest

from basstler.review_triage.attribute_moves import AttributeMoveDetection
from basstler.review_triage.definition_moves import DefinitionMoveDetection
from basstler.review_triage.detection import RenameDetection
from basstler.review_triage.file_moves import FileMoveDetection
from basstler.review_triage.module_moves import ModuleMoveDetection
from basstler.review_triage.rename_sources import RenameSource

# %% moves


@pytest.mark.parametrize(
    ("source", "finds_moves"),
    [
        (RenameDetection, False),
        (ModuleMoveDetection, True),
        (DefinitionMoveDetection, True),
        (AttributeMoveDetection, True),
        (FileMoveDetection, True),
    ],
)
def test_only_the_move_detections_find_moves(
    source: type[RenameSource], finds_moves: bool
) -> None:
    """
    Only the move detections find moves.
    """
    assert source.finds_moves is finds_moves
