"""Takes commands one by one: permission, carrying out, history."""
from . import values
from .commands import bulk  # noqa: F401  (loading the package registers all)
from .errors import Refused, refuse_if
from .model import Store
from .pipeline import COMMANDS


def author(request):
    by = request.get("by")
    return None if by is None else values.reference(by)


def check_permission(store, command, by):
    if not store.protected or command.reads_only:
        return
    user = store.users.get(by)
    allowed = user is not None and (user.role == "member"
                                    or command.open_to_guests)
    refuse_if(not allowed, "not_allowed")


class Tracker:
    def __init__(self):
        self.store = Store()

    def handle(self, request):
        try:
            return {"ok": True, **self._carry_out(request)}
        except Refused as refusal:
            return {"ok": False, "error": refusal.code, **refusal.extra}

    def _carry_out(self, request):
        command = COMMANDS.get(request.get("do"))
        refuse_if(command is None, "unknown_command")
        by = author(request)
        check_permission(self.store, command, by)
        after, answer = command.apply(self.store, request)
        if not command.reads_only:
            after.history.record(self.store, after, by)
            self.store = after
        return answer
