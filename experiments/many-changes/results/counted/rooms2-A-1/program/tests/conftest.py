import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from commands import answer  # noqa: E402
from store import Store  # noqa: E402


@pytest.fixture
def send():
    """Send one command to a fresh program state and get the answer."""
    store = Store()

    def send_command(do, **fields):
        return answer(store, {"do": do, **fields})

    send_command.store = store
    return send_command
