import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tracker.commands import HANDLERS  # noqa: E402
from tracker.commands import answer  # noqa: E402
from tracker.store import Store  # noqa: E402

OK = {"ok": True}


def refused(error):
    return {"ok": False, "error": error}


@pytest.fixture
def run():
    store = Store()

    def run_command(do, **fields):
        return answer(store, {"do": do, **fields})

    return run_command


@pytest.fixture
def three_items(run):
    for title in "abc":
        run("create", title=title)


@pytest.fixture
def add_command(monkeypatch):
    """Stands in for commands added later, which may change anything."""
    def add(name, change):
        def handler(store, command):
            for item in store.with_archived():
                change(item)
            return {}

        monkeypatch.setitem(HANDLERS, name, handler)

    return add
