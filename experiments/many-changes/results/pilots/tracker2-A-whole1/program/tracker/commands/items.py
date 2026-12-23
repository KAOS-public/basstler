"""Creating items, their states and their own simple fields."""
from .. import values
from ..errors import refuse_if
from ..model import Item
from ..pipeline import command


@command("create", values={"title": values.title}, items=("parent",),
         open_to_guests=True)
def create(store, args):
    number = len(store.items) + 1
    parent = args.get("parent")
    store.items[number] = Item(number, args["title"],
                               parent=parent and parent.number)
    return {"item": number}


def only_from(*states):
    def check(store, args):
        refuse_if(args["item"].state not in states, "wrong_state")
    return check


@command("start", items=("item",), check=only_from("open"))
def start(store, args):
    args["item"].state = "doing"
    return {}


@command("close", items=("item",), check=only_from("open", "doing"))
def close(store, args):
    args["item"].state = "done"
    return {}


@command("reopen", items=("item",), check=only_from("done"))
def reopen(store, args):
    args["item"].state = "open"
    return {}


@command("edit", items=("item",), values={"title": values.title})
def edit(store, args):
    args["item"].title = args["title"]
    return {}


def replace(thing, name, value):
    """Sets an attribute and answers with the value valid until then."""
    before = getattr(thing, name)
    setattr(thing, name, value)
    return {"before": before}


@command("set_priority", items=("item",),
         values={"priority": values.whole(1, 5)})
def set_priority(store, args):
    return replace(args["item"], "priority", args["priority"])


@command("set_estimate", items=("item",), values={"hours": values.whole(0)})
def set_estimate(store, args):
    return replace(args["item"], "estimate", args["hours"])
