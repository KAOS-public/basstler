"""What each command does."""

from kit import statement

create = statement(
    "create",
    "`create` with `title` makes an item in the state `open` with priority 3 and answers with `item`, its number: 1, 2, 3, ... White "
    "space around the title is dropped; a title that is then empty is refused with `bad_value`. A title has no "
    "length limit and need not be unique. It can carry `parent`, the number of the item that the new one is a part of, or "
    "null for none (the same as leaving it out); the value follows the rules of `set-parent`, and a refused `create` "
    "makes no item.")


@create.case()
def numbers_count_up(run):
    command = {"do": "create", "title": "Paint the door, then paint it once more"}
    assert run([command, command]) == [{"ok": True, "item": 1}, {"ok": True, "item": 2}]


@create.case()
def title_is_trimmed(run):
    answer = run([{"do": "create", "title": " \t Paint  the door\n "}, {"do": "list"}])[-1]
    assert answer["items"] == [{"item": 1, "title": "Paint  the door", "state": "open", "priority": 3}]


@create.case()
def empty_title_is_refused(run):
    answers = run([{"do": "create", "title": ""}, {"do": "create", "title": " \t\n"}])
    assert answers == [{"ok": False, "error": "bad_value"}] * 2


close_and_reopen = statement(
    "close-and-reopen",
    "`close` with `item` changes the state from `open` or `doing` to `done`, `reopen` with `item` from `done` to "
    "`open`. Closing an item that is already done, or reopening one that is not done, is refused with `wrong_state`. "
    "See `blocked` and `open-parts` for what else refuses `close`.")


@close_and_reopen.case()
def states_alternate(run):
    close, reopen = {"do": "close", "item": 1}, {"do": "reopen", "item": 1}
    answers = run([{"do": "create", "title": "a"}, reopen, close, close, reopen, reopen, close])
    wrong = {"ok": False, "error": "wrong_state"}
    assert answers[1:] == [wrong, {"ok": True}, wrong, {"ok": True}, wrong, {"ok": True}]


@close_and_reopen.case()
def started_items_can_be_closed_but_not_reopened(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "start", "item": 1}, {"do": "reopen", "item": 1},
                   {"do": "close", "item": 1}, {"do": "show", "item": 1}])
    assert answers[2:4] == [{"ok": False, "error": "wrong_state"}, {"ok": True}]
    assert answers[-1]["state"] == "done"


start = statement(
    "start",
    "An item is in one of the states `open`, `doing` and `done`. `start` with `item` changes the state from `open` "
    "to `doing` and answers with no further field; from any other state it is refused with `wrong_state`.")


@start.case()
def only_open_items_start(run):
    go, close, reopen = ({"do": do, "item": 1} for do in ("start", "close", "reopen"))
    answers = run([{"do": "create", "title": "a"}, go, go, close, go, reopen, go])
    wrong = {"ok": False, "error": "wrong_state"}
    assert answers[1:] == [{"ok": True}, wrong, {"ok": True}, wrong, {"ok": True}, {"ok": True}]


listing = statement(
    "list",
    "`list` answers with `items`: for all items that are not archived, sorted by priority (5 first) and then by number, an object with "
    "exactly `item`, `title`, `state` and `priority`. It can carry `state`, one of the strings `open`, `doing`, `done`, and then lists only the "
    "items in that state. Any other value of `state`, also null, is refused with `bad_value`.")


@listing.case()
def lists_all_items(run):
    answers = run([{"do": "list"}, {"do": "create", "title": "a"}, {"do": "create", "title": "b"},
                   {"do": "close", "item": 1}, {"do": "list"}])
    assert answers[0] == {"ok": True, "items": []}
    assert answers[-1]["items"] == [{"item": 1, "title": "a", "state": "done", "priority": 3},
                                    {"item": 2, "title": "b", "state": "open", "priority": 3}]


@listing.case()
def lists_only_the_wanted_state(run):
    commands = [{"do": "create", "title": title} for title in "abcd"]
    commands += [{"do": "start", "item": 2}, {"do": "close", "item": 3}]
    commands += [{"do": "list", "state": state} for state in ("open", "doing", "done")]
    answers = run(commands)[-3:]
    assert [[i["item"] for i in a["items"]] for a in answers] == [[1, 4], [2], [3]]


@listing.case()
def other_states_are_refused(run):
    values = ("closed", "", "Open", " done", None, 1, ["open"], {})
    answers = run([{"do": "list", "state": value} for value in values])
    assert answers == [{"ok": False, "error": "bad_value"}] * len(values)


unknown_command = statement("unknown-command", "Any `do` that names no command is refused with `unknown_command`.")


@unknown_command.case()
def other_names_are_refused(run):
    answers = run([{"do": name} for name in ("delete", "", "Create", " list")])
    assert answers == [{"ok": False, "error": "unknown_command"}] * 4


set_priority = statement(
    "set-priority",
    "Every item has a priority, a whole number from 1 (least urgent) to 5 (most urgent, listed first); a new item has 3. `set_priority` with `item` and "
    "`priority` sets it, in any state of the item, and answers with `before`. `priority` must be a JSON integer from "
    "1 to 5 (not 2.0, \"2\", true or null); anything else, also a missing `priority`, is refused with `bad_value`.")


@set_priority.case()
def every_state_takes_every_priority(run):
    go, close = ({"do": do, "item": 1} for do in ("start", "close"))
    sets = [{"do": "set_priority", "item": 1, "priority": value} for value in (1, 5, 2)]
    answers = run([{"do": "create", "title": "a"}, sets[0], go, sets[1], close, sets[2], {"do": "show", "item": 1}])
    assert [answers[i] for i in (1, 3, 5)] == [{"ok": True, "before": before} for before in (3, 1, 5)]
    assert (answers[-1]["priority"], answers[-1]["state"]) == (2, "done")


@set_priority.case()
def other_priorities_are_refused(run):
    values = (0, 6, -1, 2.0, 1.5, "2", True, None, [2])
    commands = [{"do": "set_priority", "item": 1, "priority": value} for value in values]
    commands.append({"do": "set_priority", "item": 1})
    answers = run([{"do": "create", "title": "a"}, *commands])[1:]
    assert answers == [{"ok": False, "error": "bad_value"}] * len(commands)


edit = statement(
    "edit",
    "`edit` with `item` and `title` sets the title of the item, in any state, and answers with no further field. The "
    "title follows the rule of `create`: white space around it is dropped; a title that is then empty is refused with "
    "`bad_value`, as is a missing `title` or one that is not a string. It has no length limit and need not be unique.")


@edit.case()
def changes_the_title_in_every_state(run):
    long = "Paint both doors, then paint them once more"
    answers = run([{"do": "create", "title": "a"}, {"do": "create", "title": "b"}, {"do": "close", "item": 1},
                   {"do": "edit", "item": 1, "title": " \t " + long + "\n "}, {"do": "edit", "item": 2, "title": long},
                   {"do": "list"}])
    assert answers[3:5] == [{"ok": True}] * 2
    assert [(i["title"], i["state"]) for i in answers[-1]["items"]] == [(long, "done"), (long, "open")]


@edit.case()
def empty_and_other_titles_are_refused(run):
    commands = [{"do": "edit", "item": 1, "title": value} for value in ("", " \t\n", None, 1)]
    commands.append({"do": "edit", "item": 1})
    answers = run([{"do": "create", "title": "a"}, *commands, {"do": "show", "item": 1}])
    assert answers[1:-1] == [{"ok": False, "error": "bad_value"}] * len(commands)
    assert answers[-1]["title"] == "a"


@create.case()
def a_missing_title_or_one_that_is_no_string_is_refused(run):
    answers = run([{"do": "create"}, {"do": "create", "title": None}, {"do": "create", "title": 1}])
    assert answers == [{"ok": False, "error": "bad_value"}] * 3


labels = statement(
    "labels",
    "Every item has `labels`, a list of different strings in alphabetical order (the order of their code points), "
    "empty for a new item. `add_label` with `item` and `label` puts the label in the list, `remove_label` with `item` "
    "and `label` takes it out, both in any state of the item and both answering with no further field. Adding a label "
    "that is there, or removing one that is not, is accepted and changes nothing. `remove_label` has no length limit: "
    "a label too long to be added is simply not there. `list` does not show `labels`.")


@labels.case()
def labels_are_sorted_and_stand_once(run):
    def label(do, name):
        return {"do": do, "item": 1, "label": name}

    show = {"do": "show", "item": 1}
    commands = [{"do": "create", "title": "a"}, show, {"do": "close", "item": 1}]
    commands += [label("add_label", name) for name in ("wood", "attic", "Wood", "door")] + [show]
    commands += [label("remove_label", name) for name in ("door", "door", "a" * 13)] + [show]
    answers = run(commands)
    assert answers[1]["labels"] == []
    assert all(answer == {"ok": True} for answer in answers[3:7] + answers[8:11])
    assert [answers[7]["labels"], answers[11]["labels"]] == [["attic", "door", "wood"], ["attic", "wood"]]


add_user = statement(
    "add-user",
    "`add_user` with `user`, a name, adds a user with that name and answers with no further field. The name follows "
    "the rule of `names` (blanks around it dropped, 1 to 12 characters, else `bad_value`, as is a missing `user` or "
    "one that is not a string). Upper and lower case differ: `ann` and `Ann` are two users. A name that a user "
    "already has is refused with `exists`.")


@add_user.case()
def a_name_is_taken_only_once(run):
    names = ("ann", "ann", " ann ", "Ann", "bob")
    answers = run([{"do": "add_user", "user": name} for name in names])
    ok, taken = {"ok": True}, {"ok": False, "error": "exists"}
    assert answers == [ok, taken, taken, ok, ok]


@add_user.case()
def a_missing_name_or_one_that_is_no_string_is_refused(run):
    answers = run([{"do": "add_user"}, {"do": "add_user", "user": None}, {"do": "add_user", "user": 1}])
    assert answers == [{"ok": False, "error": "bad_value"}] * 3


assign = statement(
    "assign",
    "Every item has `assignee`, the name of a user or null for nobody; a new item has null. `assign` with `item` and "
    "`user` sets it, in any state of the item, and answers with no further field. `user` is the name of an existing "
    "user (see `unknown-user`) or null; a missing `user` is refused with `bad_value`. A user can be the assignee of "
    "any number of items. An item that was archived when its user was removed keeps that name (see `removed-user-leaves-nothing`). `list` does not show `assignee`.")


@assign.case()
def every_state_takes_an_assignee(run):
    ann = {"do": "assign", "item": 1, "user": "ann"}
    show = {"do": "show", "item": 1}
    answers = run([{"do": "add_user", "user": "ann"}, {"do": "create", "title": "a"}, {"do": "create", "title": "b"},
                   show, ann, {**ann, "item": 2}, {"do": "start", "item": 1}, {**ann, "user": None}, ann,
                   {"do": "close", "item": 1}, {**ann, "user": None}, ann, show, {"do": "list"}])
    assert answers[3]["assignee"] is None and answers[-2]["assignee"] == "ann"
    assert all(answers[i] == {"ok": True} for i in (4, 5, 7, 8, 10, 11))
    assert all("assignee" not in item for item in answers[-1]["items"])


blocking = statement(
    "block",
    "Every item has `blocked_by`, the list of the numbers of the items it waits for, smallest first, each once; empty "
    "for a new item. `block` with `item` and `blocker`, the numbers of two items, says that `item` waits for `blocker`; "
    "`unblock` with the same fields takes that back. Both answer with no further field. Blocking what already blocks, "
    "or unblocking what does not, is accepted and changes nothing. `blocker` can be in any state. `blocker` must be a JSON "
    "integer, else (also when missing) `bad_value`; an `item` or `blocker` that no item has is `unknown_item`. `unblock` "
    "works in any state of `item`; for `block` see `done-takes-no-blocker` and `no-cycles`. `list` does not show "
    "`blocked_by`.")


@blocking.case()
def blockers_are_sorted_and_stand_once(run):
    def change(do, blocker):
        return {"do": do, "item": 1, "blocker": blocker}

    create, show = {"do": "create", "title": "a"}, {"do": "show", "item": 1}
    commands = [create, create, create, show, {"do": "close", "item": 2}]
    commands += [change("block", 3), change("block", 2), change("block", 3), show]
    commands += [change("unblock", 3), change("unblock", 3), show, {"do": "list"}]
    answers = run(commands)
    assert all(answers[i] == {"ok": True} for i in (5, 6, 7, 9, 10))
    assert [answers[i]["blocked_by"] for i in (3, 8, 11)] == [[], [2, 3], [2]]
    assert all("blocked_by" not in item for item in answers[-1]["items"])


@blocking.case()
def other_values_of_blocker_are_refused(run):
    create = {"do": "create", "title": "a"}
    commands = [{"do": do, "item": 1, "blocker": value} for do in ("block", "unblock")
                for value in (None, "2", 2.0, True, [2])]
    commands += [{"do": "block", "item": 1}, {"do": "unblock", "item": 1}]
    assert run([create, create, *commands])[2:] == [{"ok": False, "error": "bad_value"}] * len(commands)


set_parent = statement(
    "set-parent",
    "Every item has `parent`, the number of the item it is a part of, or null for none; a new item has null unless "
    "`create` carries `parent`. An item has at most one parent and any number of parts. `set_parent` with `item` and "
    "`parent` sets it, in any state of both items, and answers with `before`. `parent` must be a JSON integer or "
    "null; anything else, also a missing `parent`, is refused with `bad_value`; an `item` or `parent` that no item has "
    "is `unknown_item`. Setting the parent it already has is accepted and changes nothing. `list` does not show "
    "`parent`. See `no-part-cycles`, `open-parts` and `reopen-over-open-parts`.")


@set_parent.case()
def parts_can_be_moved_in_every_state(run):
    def move(parent):
        return {"do": "set_parent", "item": 3, "parent": parent}

    create = {"do": "create", "title": "a"}
    closes = [{"do": "close", "item": number} for number in (1, 2, 3)]
    answers = run([create, create, create, *closes, move(1), move(2), {"do": "show", "item": 3}, {"do": "list"}])
    assert answers[6:8] == [{"ok": True, "before": None}, {"ok": True, "before": 1}]
    assert answers[8]["parent"] == 2
    assert all("parent" not in item for item in answers[9]["items"])


@set_parent.case()
def other_values_of_parent_are_refused(run):
    create = {"do": "create", "title": "a"}
    commands = [{"do": "set_parent", "item": 2, "parent": value} for value in ("1", 1.0, True, [1])]
    commands.append({"do": "set_parent", "item": 2})
    commands += [{**create, "parent": value} for value in ("1", 1.0, True, [1])]
    assert run([create, create, *commands])[2:] == [{"ok": False, "error": "bad_value"}] * len(commands)


@create.case()
def a_parent_can_be_given_or_be_null(run):
    create = {"do": "create", "title": "a"}
    answers = run([{**create, "parent": None}, {**create, "parent": 1}, {"do": "show", "item": 1},
                   {"do": "show", "item": 2}])
    assert [a["parent"] for a in answers[2:]] == [None, 1]


search = statement(
    "search",
    "`search` answers with `items`, a list like that of `list` (see `item-lists`), of all items that are not archived and meet all the "
    "conditions given; an empty list when none does. Each of `text`, `label`, `state` and `assignee` can be left out; "
    "without any, all items that are not archived are listed. `text` is a string; white space around it is dropped, and a text that is then "
    "empty, or a value that is not a string (also null), is `bad_value`. An item meets it when its title contains it "
    "anywhere, both compared after Unicode case folding (Python `str.casefold`), taken literally (no wildcards). "
    "`label` follows `label-form`, has no length limit, and is met by an item that has exactly this label in its "
    "`labels` (not a part of one). `state` follows the rule of `list`. `assignee` is a user's name (see "
    "`unknown-user`), met by the items assigned to that user, or null, met by the items without an assignee. "
    "All values are checked (`bad_value`) before the user is looked up (`unknown_user`).")


def found(run, commands, *searches):
    """The numbers of the items that each search finds after the commands."""
    answers = run([*commands, *({"do": "search", **conditions} for conditions in searches)])
    return [[item["item"] for item in answer["items"]] for answer in answers[-len(searches):]]


def titled(*titles):
    return [{"do": "create", "title": title} for title in titles]


@search.case()
def text_is_found_anywhere_in_the_title_in_any_case(run):
    commands = titled("Paint the DOOR", "Doorbell", "Window", "Stra\u00dfe fegen", "a.c")
    searches = [{"text": text} for text in ("door", " \tDoOr\n", "STRASSE", "a.c", ".", "the  door", "roof")]
    assert found(run, commands, *searches) == [[1, 2], [1, 2], [4], [5], [5], [], []]


@search.case()
def a_label_must_match_as_a_whole(run):
    commands = titled("a", "b") + [{"do": "add_label", "item": 2, "label": "outside"}]
    searches = [{"label": label} for label in (" OutSide ", "out", "outside-and-more-than-12")]
    assert found(run, commands, *searches) == [[2], [], []]


@search.case()
def assignee_is_a_user_or_nobody(run):
    commands = [{"do": "add_user", "user": "ann"}, {"do": "add_user", "user": "Ann"}, *titled("a", "b", "c"),
                {"do": "assign", "item": 2, "user": "ann"}]
    searches = [{"assignee": user} for user in (" ann ", "Ann", None)]
    assert found(run, commands, *searches) == [[2], [], [1, 3]]


@search.case()
def all_given_conditions_must_be_met(run):
    door = {"text": "door", "label": "outside", "state": "open", "assignee": "ann"}
    commands = [{"do": "add_user", "user": "ann"}, *titled("door", "window", "door", "door", "door")]
    for number in range(1, 6):
        commands += [{"do": "add_label", "item": number, "label": "outside"},
                     {"do": "assign", "item": number, "user": "ann"}]
    commands += [{"do": "remove_label", "item": 3, "label": "outside"}, {"do": "close", "item": 4},
                 {"do": "assign", "item": 5, "user": None}]
    assert found(run, commands, door, {}, {"state": "done"}) == [[1], [1, 2, 3, 4, 5], [4]]


@search.case()
def nothing_to_find_is_an_empty_list(run):
    assert run([{"do": "search"}]) == [{"ok": True, "items": []}]


@search.case()
def other_values_are_refused(run):
    wrong = {"text": ("", " \t", None, 1, ["a"]), "label": ("", " ", None, 1), "state": ("lost", "Open", None, 1),
             "assignee": ("", " ", 1, False, ["ann"])}
    commands = [{"do": "search", key: value} for key, values in wrong.items() for value in values]
    assert run(commands) == [{"ok": False, "error": "bad_value"}] * len(commands)


archive = statement(
    "archive",
    "Every item has `archived`, true or false; a new item has false. `archive` with `item` puts a `done` item away "
    "(sets true); an item that is not done is refused with `wrong_state`, one that is archived already with "
    "`archived`. `unarchive` with `item` brings it back (sets false), its state still `done`; when the item is not "
    "archived, that is `wrong_state`. Both answer with no further field. Neither looks at blockers or parts. `list` "
    "does not show `archived`. See `archived-is-hidden`, `archived-is-refused` and `archived-counts-as-done`.")


@archive.case()
def only_done_items_are_put_away_and_brought_back(run):
    go, close, away, back, show = ({"do": do, "item": 1} for do in ("start", "close", "archive", "unarchive", "show"))
    answers = run([{"do": "create", "title": "a"}, away, back, go, away, close, back, away, away, show, back, back,
                   show])
    wrong, ok = {"ok": False, "error": "wrong_state"}, {"ok": True}
    assert [answers[i] for i in (1, 2, 4, 6)] == [wrong] * 4
    assert answers[7:9] == [ok, {"ok": False, "error": "archived"}]
    assert answers[10:12] == [ok, wrong]
    assert [(answers[i]["archived"], answers[i]["state"]) for i in (9, 12)] == [(True, "done"), (False, "done")]


set_estimate = statement(
    "set-estimate",
    "Every item has `estimate`, its hours: a whole number of at least 0 with no upper limit; a new item has 0. "
    "`set_estimate` with `item` and `hours` sets it, in any state of the item, and answers with `before`. `hours` must "
    "be a JSON integer of at least 0 (not 2.0, \"2\", true or null); anything else, also a missing `hours`, is refused "
    "with `bad_value`. `list` does not show `estimate`. See `done-hours-count-nowhere`.")


def estimate_of(item, hours):
    return {"do": "set_estimate", "item": item, "hours": hours}


@set_estimate.case()
def every_state_takes_an_estimate(run):
    go, close = ({"do": do, "item": 1} for do in ("start", "close"))
    answers = run([{"do": "create", "title": "a"}, {"do": "show", "item": 1}, estimate_of(1, 5), go,
                   estimate_of(1, 0), close, estimate_of(1, 10 ** 20), {"do": "show", "item": 1}, {"do": "list"}])
    assert answers[1]["estimate"] == 0
    assert [answers[i] for i in (2, 4, 6)] == [{"ok": True, "before": before} for before in (0, 5, 0)]
    assert answers[7]["estimate"] == 10 ** 20
    assert "estimate" not in answers[8]["items"][0]


@set_estimate.case()
def other_hours_are_refused(run):
    values = (-1, 2.0, 1.5, "2", True, False, None, [2])
    commands = [estimate_of(1, value) for value in values] + [{"do": "set_estimate", "item": 1}]
    answers = run([{"do": "create", "title": "a"}, *commands])[1:]
    assert answers == [{"ok": False, "error": "bad_value"}] * len(commands)


load = statement(
    "load",
    "`load` with `user`, the name of an existing user (see `unknown-user`; null and a missing `user` are `bad_value`), "
    "answers with exactly `hours`, `count` and `share`. `hours` is the sum of the estimates of the items assigned to "
    "that user that are not done (see `done-hours-count-nowhere`). `count` is the number of the items assigned to the "
    "user that are not done, also those with estimate 0. `share` is the percentage (see `percentages`) that `hours` is "
    "of the sum of the estimates of all items that are not done, also those assigned to others or to nobody; 100 when "
    "that sum is 0, also for a user with no items. Items in state `doing` are not done. `load` changes nothing.")


@load.case()
def sums_the_items_of_the_user(run):
    ann = {"do": "load", "user": " ann "}
    commands = [{"do": "add_user", "user": "ann"}, {"do": "add_user", "user": "bob"}, ann]
    commands += [{"do": "create", "title": "a"}] * 5
    commands += [estimate_of(n, hours) for n, hours in ((1, 1), (2, 1), (3, 1), (4, 50))]
    commands += [{"do": "assign", "item": n, "user": user} for n, user in ((1, "ann"), (2, "ann"), (4, "ann"),
                                                                        (5, "ann"), (3, "bob"))]
    commands += [{"do": "start", "item": 2}, {"do": "close", "item": 4}, ann, {"do": "load", "user": "bob"},
                 {"do": "assign", "item": 3, "user": None}, {"do": "load", "user": "bob"}]
    answers = run(commands)
    assert answers[2] == {"ok": True, "hours": 0, "count": 0, "share": 100}
    assert answers[-4] == {"ok": True, "hours": 2, "count": 3, "share": 66}
    assert answers[-3] == {"ok": True, "hours": 1, "count": 1, "share": 33}
    assert answers[-1] == {"ok": True, "hours": 0, "count": 0, "share": 0}


set_limit = statement(
    "set-limit",
    "Every user has a limit on how many of the items assigned to them can be `doing` at the same time: a whole number "
    "of at least 0 with no upper bound, or null for no limit; a new user has null. `set_limit` with `user`, the name of "
    "an existing user (see `unknown-user`), and `limit` sets it and answers with `before`, the limit until then. "
    "`limit` must be null or a JSON integer of at least 0 (not 2.0, \"2\" or true); anything else, also a missing "
    "`limit`, is refused with `bad_value`. Both values are checked before the user is looked up. A limit below the "
    "present number of `doing` items is accepted and changes nothing for the items. See `too-much-work`.")


def limit_of(user, limit):
    return {"do": "set_limit", "user": user, "limit": limit}


@set_limit.case()
def the_limit_is_null_at_the_start_and_answers_the_old_one(run):
    add = {"do": "add_user", "user": "ann"}
    commands = [limit_of(" ann ", value) for value in (2, 0, 10 ** 20, None, None)]
    assert [a["before"] for a in run([add, *commands])[1:]] == [None, 2, 0, 10 ** 20, None]


@set_limit.case()
def other_limits_are_refused(run):
    values = (-1, 2.0, 1.5, "2", "", True, False, [2], {})
    commands = [limit_of("ann", value) for value in values] + [{"do": "set_limit", "user": "ann"}]
    answers = run([{"do": "add_user", "user": "ann"}, *commands, limit_of("ann", None)])
    assert answers[1:-1] == [{"ok": False, "error": "bad_value"}] * len(commands)
    assert answers[-1] == {"ok": True, "before": None}


@set_limit.case()
def a_lower_limit_leaves_the_items_alone(run):
    commands = [{"do": "add_user", "user": "ann"}, *titled("a", "b")]
    for number in (1, 2):
        commands += [{"do": "assign", "item": number, "user": "ann"}, {"do": "start", "item": number}]
    looks = [{"do": do, "item": number} for do in ("show", "journal") for number in (1, 2)]
    answers = run([*commands, *looks, limit_of("ann", 0), *looks])
    assert answers[-5] == {"ok": True, "before": None}
    assert answers[-4:] == answers[-9:-5]


merge = statement(
    "merge",
    "`merge` with `item` and `into`, the numbers of two items that turned out to be the same, merges `item` into "
    "`into` and answers with no further field. Item `into` gets the labels of `item` in addition to its own. All "
    "parts of `item` become parts of `into`. Every item that waits for `item` waits for `into` instead (once, if it "
    "did already). `item` then waits for nothing and is `done`. Nothing else changes: `item` keeps its title, labels, "
    "priority, assignee, estimate and `parent`, and `into` keeps all but its labels; it does not get the blockers or "
    "the parent of `item`. `into` must be a JSON integer, else (also when missing) `bad_value`, as is the same number "
    "as `item` and `into`. Then: a number that no item has is `unknown_item`; `archived` when `item`, `into`, a part "
    "of `item` or an item that waits for `item` is archived; `wrong_state` when `item` or `into` is `done`, or a done "
    "item would get `into` as a new blocker (see `done-takes-no-blocker`); `cycle` when an item would wait for itself "
    "(`into` waits for `item`, directly or over others) or be a part of itself (`into` is a part of `item`, directly "
    "or over others). A refused `merge` changes nothing.")


def merge_of(item, into):
    return {"do": "merge", "item": item, "into": into}


def shows(*numbers):
    return [{"do": "show", "item": number} for number in numbers]


@merge.case()
def labels_parts_and_waiting_items_move(run):
    commands = titled("a", "b", "c", "d", "e", "f")
    commands += [{"do": "add_label", "item": item, "label": label}
                 for item, label in ((1, "x"), (1, "y"), (2, "y"), (2, "a"))]
    commands += [{"do": "set_parent", "item": 3, "parent": 1}, {"do": "set_parent", "item": 1, "parent": 6},
                 {"do": "block", "item": 4, "blocker": 1}, {"do": "block", "item": 5, "blocker": 1},
                 {"do": "block", "item": 5, "blocker": 2}, {"do": "block", "item": 1, "blocker": 6}]
    answers = run([*commands, merge_of(1, 2), *shows(1, 2, 3, 4, 5)])
    assert answers[-6] == {"ok": True}
    one, two, three, four, five = answers[-5:]
    assert (one["state"], one["blocked_by"], one["parent"], one["labels"]) == ("done", [], 6, ["x", "y"])
    assert (two["state"], two["blocked_by"], two["parent"], two["labels"]) == ("open", [], None, ["a", "x", "y"])
    assert (three["parent"], four["blocked_by"], five["blocked_by"]) == (2, [2], [2])


@merge.case()
def neither_may_be_done_and_the_numbers_must_differ(run):
    wrong, bad = {"ok": False, "error": "wrong_state"}, {"ok": False, "error": "bad_value"}
    answers = run([*titled("a", "b", "c"), {"do": "close", "item": 3}, merge_of(3, 1), merge_of(1, 3),
                   merge_of(1, 1), merge_of(9, 9), {"do": "merge", "item": 1},
                   *({"do": "merge", "item": 1, "into": value} for value in (None, "2", 2.0, True))])
    assert answers[4:] == [wrong] * 2 + [bad] * 7


@merge.case()
def an_item_can_go_into_the_one_it_waits_for_or_is_a_part_of(run):
    commands = [*titled("a", "b"), {"do": "block", "item": 1, "blocker": 2},
                {"do": "set_parent", "item": 1, "parent": 2}, merge_of(1, 2), *shows(1)]
    one = run(commands)[-1]
    assert (one["state"], one["blocked_by"], one["parent"]) == ("done", [], 2)
