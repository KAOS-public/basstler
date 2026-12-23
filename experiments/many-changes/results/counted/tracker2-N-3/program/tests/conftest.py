import pytest

from commands import execute
from items import Items


@pytest.fixture
def run():
    """Carry out commands on a store that is empty at first."""
    items = Items()
    return lambda do, **fields: execute(items, {"do": do, **fields})
