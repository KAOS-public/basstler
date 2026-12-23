"""Sprints."""
from .. import values
from ..model import Sprint
from ..pipeline import command


def sprint_exists(store, args):
    return args["sprint"] in store.sprints


@command("add_sprint", taken=sprint_exists,
         values={"sprint": values.new_name, "capacity": values.whole(0)})
def add_sprint(store, args):
    store.sprints[args["sprint"]] = Sprint(args["capacity"])
    return {}


@command("plan", items=("item",), sprints=("sprint",))
def plan(store, args):
    args["item"].sprint = args["sprint"]
    return {}


@command("close_sprint", sprints=("sprint", "into"),
         differ=("sprint", "into"))
def close_sprint(store, args):
    store.sprints[args["sprint"]].closed = True
    for item in store.unfinished_items():
        if item.sprint == args["sprint"]:
            item.sprint = args["into"]
    return {}
