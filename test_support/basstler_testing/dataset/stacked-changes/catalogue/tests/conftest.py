from __future__ import annotations

import pytest

from library.catalogue import Catalogue


@pytest.fixture
def full_catalogue() -> Catalogue:
    return Catalogue()
