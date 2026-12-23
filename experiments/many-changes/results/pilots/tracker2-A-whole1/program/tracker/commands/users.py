"""Users, their roles and limits, assigning, protection and watching."""
from .. import values
from ..model import User
from ..pipeline import command
from .items import replace


def user_exists(store, args):
    return args["user"] in store.users


@command("add_user", values={"user": values.new_name}, taken=user_exists)
def add_user(store, args):
    store.users[args["user"]] = User()
    return {}


@command("remove_user", users=("user",))
def remove_user(store, args):
    del store.users[args["user"]]
    for item in store.items.values():
        if item.assignee == args["user"]:
            unassign(item)
    return {}


def unassign(item):
    """An archived item stays as it is until it is brought back."""
    if item.archived:
        item.assignee_removed = True
    else:
        item.assignee = None


@command("assign", items=("item",), users=("user",))
def assign(store, args):
    args["item"].assignee = args["user"]
    return {}


@command("set_role", users=("user",),
         values={"role": values.one_of("guest", "member")})
def set_role(store, args):
    return replace(store.users[args["user"]], "role", args["role"])


@command("set_limit", users=("user",),
         values={"limit": values.nullable(values.whole(0))})
def set_limit(store, args):
    return replace(store.users[args["user"]], "limit", args["limit"])


@command("protect", values={"on": bool})
def protect(store, args):
    store.protected = args["on"]
    return {}


@command("watch", items=("item",), users=("user",), open_to_guests=True)
def watch(store, args):
    store.users[args["user"]].watching.add(args["item"].number)
    return {}


@command("unwatch", items=("item",), users=("user",), open_to_guests=True)
def unwatch(store, args):
    store.users[args["user"]].watching.discard(args["item"].number)
    return {}
