"""Labels of items."""
from .. import values
from ..pipeline import command


@command("add_label", items=("item",), values={"label": values.new_label})
def add_label(store, args):
    args["item"].labels.add(args["label"])
    return {}


@command("remove_label", items=("item",), values={"label": values.label})
def remove_label(store, args):
    args["item"].labels.discard(args["label"])
    return {}


@command("rename_label",
         values={"label": values.label, "name": values.new_label})
def rename_label(store, args):
    for item in store.active_items():
        if args["label"] in item.labels:
            item.labels.remove(args["label"])
            item.labels.add(args["name"])
    return {}
