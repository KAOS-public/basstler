"""Turns one command into its answer."""
from roombook.commands import COMMANDS
from roombook.commands.waiting import admit_waiting
from roombook.errors import Refused
from roombook.state import State


class App:
    def __init__(self):
        self.state = State()

    def handle(self, command):
        try:
            answer = {"ok": True, **self._run(command)}
        except Refused as refusal:
            return {"ok": False, "error": refusal.code}
        admit_waiting(self.state)
        return answer

    def _run(self, command):
        name = command.get("do")
        if not isinstance(name, str) or name not in COMMANDS:
            raise Refused("unknown_command")
        return COMMANDS[name](self.state, command) or {}
