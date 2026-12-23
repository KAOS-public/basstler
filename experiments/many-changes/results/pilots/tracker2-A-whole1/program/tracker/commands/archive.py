"""Putting items away and bringing them back."""
from ..errors import refuse_if
from ..pipeline import command


def must_be_done(store, args):
    refuse_if(not args["item"].done, "wrong_state")


def must_be_archived(store, args):
    refuse_if(not args["item"].archived, "wrong_state")


@command("archive", items=("item",), check=must_be_done)
def archive(store, args):
    args["item"].archived = True
    return {}


@command("unarchive", items=("item",), check=must_be_archived,
         takes_archived=True)
def unarchive(store, args):
    item = args["item"]
    item.archived = False
    if item.assignee_removed:
        item.assignee, item.assignee_removed = None, False
    return {}
