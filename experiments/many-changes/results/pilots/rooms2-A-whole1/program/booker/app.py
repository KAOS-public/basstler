"""Turns one command into one answer."""

from booker import changes, fields
from booker.commands import COMMANDS
from booker.errors import Refused
from booker.model import State


class App:
    def __init__(self):
        self.state = State()

    def handle(self, command):
        try:
            answer = self._run(command)
        except Refused as refusal:
            return {"ok": False, "error": refusal.code}
        changes.retry_waiting(self.state)
        return {"ok": True, **answer}

    def _run(self, command):
        name = command.get("do")
        if not isinstance(name, str) or name not in COMMANDS:
            raise Refused("unknown_command")
        run, listed = COMMANDS[name]
        limit = None
        if listed and "first" in command:
            limit = fields.whole(command["first"], 1)
        answer = run(self.state, command)
        if limit:
            answer[listed] = answer[listed][:limit]
        return answer
