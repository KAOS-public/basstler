import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from items import Store  # noqa: E402
from main import execute  # noqa: E402


@pytest.fixture
def run():
    """Send commands to one fresh program state: run("close", item=1)."""
    store = Store()

    def send(do, **fields):
        return execute(store, {"do": do, **fields})

    return send
