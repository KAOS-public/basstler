"""Commands that only read."""
from .. import values
from ..model import STATES, percentage, summaries
from ..pipeline import command

STATE = values.one_of(*STATES)


@command("show", items=("item",), reads_only=True)
def show(store, args):
    return args["item"].shown()


@command("journal", items=("item",), reads_only=True)
def journal(store, args):
    return {"entries": store.history.journal(args["item"].number)}


@command("list", values={"state": STATE}, reads_only=True)
def list_items(store, args):
    return search(store, args)


def meets(item, args):
    """Whether the item meets all conditions that are given."""
    conditions = {
        "text": lambda text: text.casefold() in item.title.casefold(),
        "label": lambda label: label in item.labels,
        "state": lambda state: item.state == state,
        "assignee": lambda name: item.assignee == name,
    }
    return all(met(args[name]) for name, met in conditions.items()
               if name in args)


@command("search", users=("assignee",), reads_only=True,
         values={"text": str, "label": values.label, "state": STATE})
def search(store, args):
    return {"items": summaries(item for item in store.active_items()
                               if meets(item, args))}


@command("load", users=("user",), reads_only=True)
def load(store, args):
    unfinished = store.unfinished_items()
    own = [item for item in unfinished if item.assignee == args["user"]]
    hours = sum(item.estimate for item in own)
    total = sum(item.estimate for item in unfinished)
    return {"hours": hours, "count": len(own),
            "share": percentage(hours, total)}


@command("sprint", sprints=("sprint",), reads_only=True,
         sees_closed_sprints=True)
def sprint(store, args):
    name = args["sprint"]
    items = [item for item in store.active_items() if item.sprint == name]
    done = sum(item.done for item in items)
    return {"items": summaries(items),
            "hours": store.hours_by_sprint()[name],
            "progress": percentage(done, len(items))}


@command("inbox", users=("user",), reads_only=True)
def inbox(store, args):
    notices = store.history.inbox(args["user"])
    return {"notices": [notice for notice in notices
                        if not store.items[notice["item"]].archived]}
