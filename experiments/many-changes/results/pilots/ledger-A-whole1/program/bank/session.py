"""Running commands one after another, with undo and batches.

The program is deterministic, so an earlier state is rebuilt by replaying the
accepted commands. That serves both undo and a refused batch.
"""

import bank.commands  # noqa: F401 (registers the commands)
from bank.errors import Refused
from bank.model import State
from bank.registry import COMMANDS

NOT_IN_BATCH = ("batch", "undo")


def find_command(name):
    if not isinstance(name, str) or name not in COMMANDS:
        raise Refused("unknown_command")
    return COMMANDS[name]


def run_batch(state, cmd):
    if any(inner.get("do") in NOT_IN_BATCH for inner in cmd["commands"]):
        raise Refused("bad_command")
    results = []
    for position, inner in enumerate(cmd["commands"]):
        try:
            fields = find_command(inner.get("do")).run(state, inner)
        except Refused as refusal:
            raise Refused(refusal.code, at=position) from None
        results.append({"ok": True, **fields})
    return {"results": results}


def accept(state, cmd):
    """Run a command and log it, unless it only reads.

    A refused batch may leave `state` half changed: the caller must drop it.
    """
    if cmd.get("do") == "batch":
        fields = run_batch(state, cmd)
    else:
        found = find_command(cmd.get("do"))
        fields = found.run(state, cmd)
        if found.reads_only:
            return fields
    state.log.append(cmd)
    return fields


def replay(log):
    state = State()
    for cmd in log:
        accept(state, cmd)
    return state


class Session:
    def __init__(self):
        self.state = State()

    def execute(self, cmd):
        """The answer to one command."""
        try:
            fields = self._undo() if cmd.get("do") == "undo" else self._run(cmd)
        except Refused as refusal:
            return refusal.answer()
        return {"ok": True, **fields}

    def _undo(self):
        if not self.state.log:
            raise Refused("nothing_to_undo")
        self.state = replay(self.state.log[:-1])
        return {}

    def _run(self, cmd):
        try:
            return accept(self.state, cmd)
        except Refused as refusal:
            # Only a refusal inside a batch can have changed anything.
            if refusal.at is not None:
                self.state = replay(self.state.log)
            raise
