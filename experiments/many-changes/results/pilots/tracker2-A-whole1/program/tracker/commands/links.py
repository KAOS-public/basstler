"""Ties between items: waiting, parts and merging."""
from ..errors import refuse_if
from ..pipeline import command
from .items import only_from, replace


def may_block(store, args):
    item = args["item"]
    is_new = args["blocker"].number not in item.blocked_by
    refuse_if(item.done and is_new, "wrong_state")


@command("block", items=("item", "blocker"), check=may_block)
def block(store, args):
    args["item"].blocked_by.add(args["blocker"].number)
    return {}


@command("unblock", items=("item", "blocker"))
def unblock(store, args):
    args["item"].blocked_by.discard(args["blocker"].number)
    return {}


@command("set_parent", items=("item", "parent"))
def set_parent(store, args):
    parent = args["parent"]
    return replace(args["item"], "parent", parent and parent.number)


def both_unfinished(store, args):
    for name in ("item", "into"):
        only_from("open", "doing")(store, {"item": args[name]})


def tied_to_merged(store, args):
    number = args["item"].number
    return store.parts_of(number) + store.waiting_for(number)


@command("merge", items=("item", "into"), differ=("item", "into"),
         check=both_unfinished, also_changes=tied_to_merged)
def merge(store, args):
    old, new = args["item"], args["into"]
    new.labels |= old.labels
    for part in store.parts_of(old.number):
        part.parent = new.number
    old.blocked_by.clear()
    for waiter in store.waiting_for(old.number):
        waiter.blocked_by.remove(old.number)
        waiter.blocked_by.add(new.number)
    old.state = "done"
    return {}
