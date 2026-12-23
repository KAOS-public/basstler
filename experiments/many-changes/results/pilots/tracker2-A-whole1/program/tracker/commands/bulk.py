"""One command for several items."""
from ..errors import Refused, refuse_if
from ..pipeline import COMMANDS


class Bulk:
    reads_only = False
    open_to_guests = False
    items = ()

    def apply(self, store, request):
        command = changing_item_command(request["change"].get("do"))
        by = request.get("by")
        refuse_if(by is not None and by.strip() not in store.users,
                  "unknown_user")
        for number in request["items"]:
            step = {**request["change"], "item": number, "by": by}
            store = apply_to_one(command, store, step)
        return store, {}


def changing_item_command(name):
    command = COMMANDS.get(name)
    fits = (command is not None and not command.reads_only
            and "item" in command.items)
    refuse_if(not fits, "bad_value")
    return command


def apply_to_one(command, store, step):
    try:
        return command.apply(store, step)[0]
    except Refused as refusal:
        raise Refused(refusal.code, item=step["item"]) from None


COMMANDS["bulk"] = Bulk()
