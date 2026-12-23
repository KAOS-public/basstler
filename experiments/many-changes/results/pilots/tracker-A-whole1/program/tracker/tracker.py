"""Takes commands one by one and keeps what the accepted ones did."""

from tracker import commands  # noqa: F401  (fills the table of commands)
from tracker import history, registry
from tracker.errors import Refused, require
from tracker.model import Workspace


class Tracker:
    def __init__(self):
        self.workspace = Workspace()

    def handle(self, command):
        try:
            return {"ok": True, **self._run(command)}
        except Refused as refusal:
            return refusal.answer()

    def _run(self, command):
        found = registry.find(command.get("do"))
        if found.reads_only:
            return found.run(self.workspace, command)
        self._check_permission(found, command.get("by"))
        draft, answer = registry.apply(self.workspace, command)
        history.record(self.workspace, draft, command.get("by"))
        self.workspace = draft
        return answer

    def _check_permission(self, found, name):
        if self.workspace.protected:
            user = self.workspace.users.get(name)
            require(user is not None, "not_allowed")
            require(user.role == "member" or found.open_to_guests, "not_allowed")
