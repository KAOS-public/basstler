from kit import standing, statement


def do(name, item, **fields):
    return {"do": name, "item": item, **fields}


def created(count):
    return [{"do": "create", "title": "a"} for _ in range(count)]


def archived(count=1):
    """Commands that create `count` items and close and archive item 1."""
    return [*created(count), do("close", 1), do("archive", 1)]


def errors(answers):
    return [answer.get("error") for answer in answers]


REFUSED = {"ok": False, "error": "archived"}


archiving = statement(
    "archiving",
    "Every item has the field `archived`, `true` or `false`; a new item has `false`. `archive` with `item` sets it to "
    "`true`; the item must be `done`, otherwise `wrong_state` (on an archived item the error is `archived`). "
    "`unarchive` with `item` sets it back to `false`; on an item that is not archived it is "
    "refused with `wrong_state`. It changes nothing else, except that an item whose assignee has been removed becomes "
    "assigned to nobody (see `removed_users`). Both answer only `ok`. Each item is archived on its own: its parts, the item it is a "
    "part of and its blockers stay as they are.")


@archiving.case()
def only_a_done_item_is_archived_and_brought_back(run):
    answers = run([*created(1), do("archive", 1), do("unarchive", 1), do("start", 1), do("archive", 1), do("close", 1),
                   do("archive", 1), do("show", 1), do("unarchive", 1), do("unarchive", 1), do("show", 1),
                   do("reopen", 1)])
    assert errors(answers) == [None, "wrong_state", "wrong_state", None, "wrong_state", None, None, None, None,
                               "wrong_state", None, None]
    assert (answers[7]["archived"], answers[7]["state"]) == (True, "done")
    assert (answers[10]["archived"], answers[10]["state"]) == (False, "done")


@archiving.case()
def parts_are_not_archived_with_their_whole(run):
    answers = run([*created(2), do("set_parent", 2, parent=1), do("close", 2), do("close", 1), do("archive", 1),
                   do("show", 2), do("archive", 2), do("unarchive", 1), do("show", 2)])
    assert [answers[6]["archived"], answers[9]["archived"]] == [False, True]


archived_hidden = standing(
    "archived_hidden",
    "An archived item appears in no list of items, no search, no count and no sum of any answer, also of commands "
    "added later; only `show` and `journal` still give it. Its number stays taken. The fields and journal entries of "
    "other items may still name it (as in `blocked_by` or `parent`), and so may the notices of `inbox` (see "
    "`notices`), which tell what happened and keep those of an archived item. After `unarchive` it appears again.")


@archived_hidden.case("list", "search", "archive", "unarchive")
def an_archived_item_is_neither_listed_nor_found(run):
    look = [{"do": "list"}, {"do": "list", "state": "done", "first": 1}, {"do": "search"},
            {"do": "search", "state": "done", "text": "a"}]
    answers = run([*archived(2), do("close", 2), *look, do("unarchive", 1), *look])
    found = [[item["item"] for item in answer["items"]] for answer in answers if "items" in answer]
    assert found == [[2], [2], [2], [2], [1, 2], [1], [1, 2], [1, 2]]


@archived_hidden.case("show", "journal", "create")
def show_and_journal_still_give_it(run):
    answers = run([*archived(), do("show", 1), do("journal", 1), *created(1)])
    assert answers[-3]["archived"] is True
    assert answers[-2]["entries"][0] == {"field": "archived", "from": False, "to": True, "by": None}
    assert answers[-1]["item"] == 2


for name, reason in (("start", "answers no list, count or sum"), ("close", "answers no list, count or sum"),
                     ("reopen", "answers no list, count or sum"), ("set_priority", "answers no list, count or sum"),
                     ("edit", "answers no list, count or sum"), ("add_label", "answers no list, count or sum"),
                     ("remove_label", "answers no list, count or sum"), ("add_user", "it names no item"),
                     ("assign", "answers no list, count or sum"), ("block", "answers no list, count or sum"),
                     ("unblock", "answers no list, count or sum"), ("set_parent", "answers no list, count or sum")):
    archived_hidden.exempt_command(name, reason)


archived_refused = standing(
    "archived_refused",
    "Except for `unarchive` (and `show` and `journal`, which only give it), every command, also those added later, "
    "that names an archived item in any field (`item`, `blocker`, `parent`, ...) or would change it in any way (also "
    "indirectly, as by `done_parts`) is refused with `archived`. This holds also where another statement says that a "
    "command is accepted in every state or changes nothing. So an archived item stays `done`, and for the items that "
    "wait for it, it counts as done. Naming or changing other items that are a part of it is allowed as long as the "
    "archived item would not change.")


@archived_refused.case("start", "close", "reopen", "set_priority", "edit", "add_label", "remove_label", "assign",
                       "archive")
def commands_on_an_archived_item_are_refused(run):
    given = [do("start", 1), do("close", 1), do("reopen", 1), do("set_priority", 1, priority=3),
             do("edit", 1, title="a"), do("add_label", 1, label="x"), do("remove_label", 1, label="x"),
             do("assign", 1, user=None), do("archive", 1)]
    answers = run([*archived(), *given])
    assert answers[3:] == [REFUSED] * len(given)


@archived_refused.case("block", "unblock", "set_parent", "create")
def naming_an_archived_item_in_another_field_is_refused(run):
    given = [do("block", 1, blocker=2), do("block", 2, blocker=1), do("unblock", 1, blocker=2), do("unblock", 2, blocker=1),
             do("set_parent", 1, parent=None), do("set_parent", 2, parent=1),
             {"do": "create", "title": "a", "parent": 1}]
    answers = run([*archived(2), *given, *created(1)])
    assert answers[4:-1] == [REFUSED] * len(given)
    assert answers[-1]["item"] == 3


@archived_refused.case("start", "close", "block")
def an_archived_blocker_counts_as_done(run):
    answers = run([*created(2), do("block", 2, blocker=1), do("close", 1), do("archive", 1), do("start", 2),
                   do("close", 2)])
    assert errors(answers[-2:]) == [None, None]


@archived_refused.case("reopen", "set_parent", "create")
def nothing_opens_an_archived_item_over_others(run):
    # 3 is a part of 2, which is a part of the archived 1; 4 is open
    answers = run([*created(4), do("set_parent", 2, parent=1), do("set_parent", 3, parent=2), do("close", 3),
                   do("close", 2), do("close", 1), do("archive", 1), do("reopen", 3), do("reopen", 2),
                   do("set_parent", 4, parent=3), {"do": "create", "title": "a", "parent": 3},
                   do("set_parent", 2, parent=4), do("reopen", 3), do("show", 1)])
    assert answers[10:14] == [REFUSED] * 4
    assert errors(answers[14:16]) == [None, None]
    assert answers[-1]["state"] == "done"


@archived_refused.case("set_parent", "reopen")
def a_part_of_an_archived_item_can_be_changed_if_that_item_stays(run):
    answers = run([*created(3), do("set_parent", 2, parent=1), do("close", 2), do("close", 1), do("archive", 1),
                   do("edit", 2, title="b"), do("close", 3), do("set_parent", 3, parent=2),
                   do("set_parent", 2, parent=None), do("reopen", 2)])
    assert errors(answers[-5:]) == [None] * 5


archived_refused.exempt_command("unarchive", "it is the one command that changes an archived item")
for name in ("show", "journal"):
    archived_refused.exempt_command(name, "it still gives an archived item and changes nothing")
for name in ("list", "search"):
    archived_refused.exempt_command(name, "it names no item and leaves archived ones out")
archived_refused.exempt_command("add_user", "it names no item")


@archived_hidden.case("load")
def an_archived_item_is_in_no_load(run):
    answers = run([{"do": "add_user", "user": "ann"}, *created(1), do("set_estimate", 1, hours=5),
                   do("assign", 1, user="ann"), do("close", 1), do("archive", 1), {"do": "load", "user": "ann"}])
    assert answers[-1] == {"ok": True, "hours": 0, "count": 0, "share": 100}


@archived_refused.case("set_estimate")
def an_archived_item_gets_no_estimate(run):
    answers = run([*archived(), do("set_estimate", 1, hours=0)])
    assert answers[-1] == REFUSED


archived_hidden.exempt_command("set_estimate", "answers no list, count or sum")
archived_refused.exempt_command("load", "it names no item and leaves archived ones out")


done_hours = standing(
    "done_hours",
    "The hours (`estimate`) of an item that is done count nowhere: not in any sum and not towards any limit of any "
    "command, also of those added later. This holds too for a sum over all items, such as the one a share is taken "
    "of. The item keeps its `estimate`, and when it is no longer done its hours count again.")


@done_hours.case("load", "close", "reopen", "set_estimate")
def the_hours_of_a_done_item_count_in_no_load(run):
    load = {"do": "load", "user": "ann"}
    given = [{"do": "add_user", "user": "ann"}, *created(2)]
    for item, hours in ((1, 6), (2, 2)):
        given += [do("set_estimate", item, hours=hours), do("assign", item, user="ann")]
    answers = run([*given, *created(1), do("set_estimate", 3, hours=2), do("close", 1), load, do("show", 1),
                   do("reopen", 1), load])
    assert answers[-4] == {"ok": True, "hours": 2, "count": 1, "share": 50}
    assert answers[-3]["estimate"] == 6
    assert answers[-1] == {"ok": True, "hours": 8, "count": 2, "share": 80}


for name, reason in (("create", "a new item has no hours"), ("show", "it gives the field itself, no sum and no limit"),
                     ("journal", "it gives old values of the field, no sum and no limit"),
                     *((other, "it answers no sum of hours and has no limit on them")
                       for other in ("start", "set_priority", "edit", "add_label", "remove_label", "add_user",
                                     "assign", "block", "unblock", "set_parent", "archive", "unarchive", "list",
                                     "search"))):
    done_hours.exempt_command(name, reason)

for name in ("set_role", "protect"):
    archived_hidden.exempt_command(name, "answers no list, count or sum")
    archived_refused.exempt_command(name, "it names no item")
    done_hours.exempt_command(name, "it answers no sum of hours and has no limit on them")

archived_hidden.exempt_command("set_limit", "answers no list, count or sum")
archived_refused.exempt_command("set_limit", "it names no item")
done_hours.exempt_command("set_limit", "its limit is on the number of items in doing, not on hours")


@archived_refused.case("merge")
def a_merge_that_names_or_would_change_an_archived_item_is_refused(run):
    merge = {"do": "merge", "item": 2, "into": 3}
    named = run([*archived(2), {"do": "merge", "item": 1, "into": 2}, {"do": "merge", "item": 2, "into": 1}])
    assert named[-2:] == [REFUSED] * 2
    # the archived 1 is a part of 2
    part = run([*created(3), do("set_parent", 1, parent=2), do("close", 1), do("archive", 1), merge])
    assert part[-1] == REFUSED
    # the archived 1 waits for 2, which was reopened
    waiter = run([*created(3), do("block", 1, blocker=2), do("close", 2), do("close", 1), do("archive", 1),
                  do("reopen", 2), merge])
    assert waiter[-1] == REFUSED


archived_hidden.exempt_command("merge", "answers no list, count or sum")
done_hours.exempt_command("merge", "it answers no sum of hours and has no limit on them")



def bulk(items, name, **fields):
    return {"do": "bulk", "items": items, "change": {"do": name, **fields}}


@archived_refused.case("bulk")
def an_archived_item_in_a_bulk_is_refused(run):
    answers = run([*archived(2), bulk([2, 1], "set_priority", priority=1), do("show", 2)])
    assert answers[-2] == {**REFUSED, "item": 1}
    assert answers[-1]["priority"] == 3


archived_hidden.exempt_command("bulk", "answers no list, count or sum")
done_hours.exempt_command("bulk", "it answers no sum of hours and has no limit on them")
