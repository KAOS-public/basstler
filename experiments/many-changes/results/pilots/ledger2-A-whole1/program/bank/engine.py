"""Runs commands; handles `undo` and `batch`.

The state is what the accepted commands in its log made of a new one, so
taking commands back means replaying the others.
"""
from . import commands  # noqa: F401  (registers the commands)
from .errors import Refused, require
from .fields import optional_name, read_fields
from .registry import COMMANDS
from .state import State

NOT_IN_BATCH = ("batch", "undo")


class Engine:
    def __init__(self):
        self.state = State()

    def handle(self, raw):
        """The answer to one command."""
        try:
            if raw.get("do") == "undo":
                return self._undo(raw)
            answer = self._perform(raw)
            if not self._only_reads(raw):
                self.state.log.append(raw)
            return answer
        except Refused as refusal:
            return refusal.answer()

    def _only_reads(self, raw):
        return raw["do"] != "batch" and COMMANDS[raw["do"]].reads

    def _perform(self, raw):
        """Runs any command but `undo`, without logging it."""
        do = raw.get("do")
        if do == "batch":
            return self._batch(raw)
        require(isinstance(do, str) and do in COMMANDS, "unknown_command")
        command = COMMANDS[do]
        args = read_fields(raw, command.fields)
        fields = command.run(self.state, args)
        if command.listing:
            fields[command.listing] = fields[command.listing][:args["first"]]
        return {"ok": True, **fields}

    def _batch(self, raw):
        inner = raw["commands"]
        require(not any(c.get("do") in NOT_IN_BATCH for c in inner),
                "bad_command")
        read_fields(raw, [optional_name("by")])
        results = []
        for position, each in enumerate(inner):
            try:
                results.append(self._perform(each))
            except Refused as refusal:
                self._replay(self.state.log)
                raise Refused(refusal.code, at=position)
        return {"ok": True, "results": results}

    def _undo(self, raw):
        require(self.state.log, "nothing_to_undo")
        read_fields(raw, [optional_name("by")])
        self._replay(self.state.log[:-1])
        return {"ok": True}

    def _replay(self, log):
        self.state = State()
        for raw in log:
            self._perform(raw)
            self.state.log.append(raw)
