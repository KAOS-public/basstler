from __future__ import annotations

import pytest
from program import some_numbers


@pytest.fixture
def numbers():
    return some_numbers()


@pytest.fixture
def one_number():
    return [1]
