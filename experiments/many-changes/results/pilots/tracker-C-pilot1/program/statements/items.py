"""What the commands do with items."""

from kit import standing, statement

CREATE = {"do": "create", "title": "Paint the door"}
SHOW = {"do": "show", "item": 1}
START = {"do": "start", "item": 1}
CLOSE = {"do": "close", "item": 1}
REOPEN = {"do": "reopen", "item": 1}
LIST = {"do": "list"}

create = statement(
    "create_item",
    "`create` with `title` makes an item in the state `open` and answers `item`, its number: 1, 2, 3, ... in the order "
    "of creation.",
)


@create.case()
def numbers_count_up_and_items_are_open(run):
    answers = run([CREATE, CREATE, CREATE, {"do": "show", "item": 3}])
    assert [a["item"] for a in answers[:3]] == [1, 2, 3]
    assert answers[3]["state"] == "open"


title = statement(
    "title_trimmed_and_not_empty",
    "White space around a title (what Python's `str.strip` drops) is removed, white space inside stays. A title that is "
    "then empty is refused with `bad_value`.",
)


@title.case()
def surrounding_white_space_is_dropped(run):
    answers = run([{"do": "create", "title": " \t\n Paint  the door \u00a0"}, SHOW])
    assert answers[1]["title"] == "Paint  the door"


@title.case()
def empty_and_blank_are_refused(run):
    answers = run([{"do": "create", "title": t} for t in ("", "   ", "\t\n")])
    assert answers == [{"ok": False, "error": "bad_value"}] * 3


show = statement(
    "show_every_field",
    "`show` with `item` answers the fields of that item: `item`, `title`, `state`, and every field that later "
    "requirements add to items, under the names given there. Design: it answers all fields of the `Item` dataclass.",
)


@show.case()
def shows_the_item_asked_for(run):
    answers = run([CREATE, {"do": "create", "title": "Sweep"}, {"do": "show", "item": 2}])
    assert answers[-1] == {"ok": True, "item": 2, "title": "Sweep", "state": "open", "priority": 3, "labels": [],
                           "assignee": None, "blocked_by": [], "parent": None, "archived": False, "estimate": 0}


states = statement(
    "close_and_reopen",
    "`close` with `item` changes the state from `open` or `doing` to `done`, `reopen` from `done` to `open`. `close` on "
    "a done item and `reopen` on an item that is not done are refused with `wrong_state`.",
)


@states.case()
def closes_and_reopens(run):
    answers = run([CREATE, CLOSE, SHOW, CLOSE, REOPEN, SHOW, REOPEN, CLOSE])
    assert [answers[2]["state"], answers[5]["state"]] == ["done", "open"]
    assert answers[3] == answers[6] == {"ok": False, "error": "wrong_state"}
    assert answers[7] == {"ok": True}


@states.case()
def closes_a_started_item_but_does_not_reopen_it(run):
    answers = run([CREATE, START, REOPEN, SHOW, CLOSE, SHOW])
    assert answers[2] == {"ok": False, "error": "wrong_state"}
    assert [answers[3]["state"], answers[5]["state"]] == ["doing", "done"]
    assert answers[4] == {"ok": True}


starting = statement(
    "start_work",
    "`start` with `item` changes the state from `open` to `doing`. On an item in any other state it is refused with "
    "`wrong_state`.",
)


@starting.case()
def only_open_items_can_be_started(run):
    answers = run([CREATE, START, SHOW, START, CLOSE, START, SHOW, REOPEN, START])
    assert answers[1] == answers[8] == {"ok": True}
    assert answers[3] == answers[5] == {"ok": False, "error": "wrong_state"}
    assert [answers[2]["state"], answers[6]["state"]] == ["doing", "done"]


listing = statement(
    "list_items",
    "`list` answers `items`, a list of items (see `item_lists`) with one object for each item that is not "
    "archived. When the command carries "
    "`state`, only the items in that state are listed.",
)


@listing.case()
def lists_all_items_whatever_their_state(run):
    answers = run([CREATE, {"do": "create", "title": "Sweep"}, CLOSE, LIST])
    assert answers[-1]["items"] == [
        {"item": 1, "title": "Paint the door", "state": "done", "priority": 3},
        {"item": 2, "title": "Sweep", "state": "open", "priority": 3},
    ]


@listing.case()
def lists_only_the_state_asked_for(run):
    creates = [{"do": "create", "title": t} for t in "abcdef"]
    moves = [{"do": do, "item": n} for do, n in (("start", 2), ("close", 3), ("start", 5), ("close", 6))]
    lists = [{"do": "list", "state": state} for state in ("open", "doing", "done")]
    answers = run([*creates, *moves, *lists])[-3:]
    assert [[i["item"] for i in a["items"]] for a in answers] == [[1, 4], [2, 5], [3, 6]]
    assert answers[1]["items"][0] == {"item": 2, "title": "b", "state": "doing", "priority": 3}


@listing.case()
def a_state_without_items_lists_nothing(run):
    assert run([CREATE, {"do": "list", "state": "done"}])[-1] == {"ok": True, "items": []}


list_state = statement(
    "list_state_value",
    "The `state` of `list` is optional. When the command carries it, it must be exactly the string `open`, `doing` or "
    "`done`; any other value, `null` included, is refused with `bad_value`.",
)


@list_state.case()
def other_values_are_refused(run):
    values = ["closed", "Open", " open", "", None, 1, True, ["open"], {}]
    answers = run([CREATE, *({"do": "list", "state": v} for v in values)])
    assert answers[1:] == [{"ok": False, "error": "bad_value"}] * len(values)


missing = statement("unknown_item", "A command that names an item that does not exist is refused with `unknown_item`.")


@missing.case()
def starting_a_number_without_an_item_is_unknown(run):
    commands = [{"do": "start", "item": n} for n in (0, -1, 2)]
    assert run([CREATE, *commands])[1:] == [{"ok": False, "error": "unknown_item"}] * len(commands)


@missing.case()
def numbers_without_an_item_are_unknown(run):
    commands = [{"do": do, "item": n} for do in ("show", "close", "reopen") for n in (0, -1, 2)]
    assert run([CREATE, *commands])[1:] == [{"ok": False, "error": "unknown_item"}] * len(commands)


def prioritize(item, priority):
    return {"do": "set_priority", "item": item, "priority": priority}


priorities = statement(
    "set_priority",
    "`set_priority` with `item` and `priority` sets the priority of that item, a whole number from 1 to 5, whatever its "
    "state. A new item has priority 3. A change of state keeps the priority.",
)


@priorities.case()
def new_items_have_priority_three(run):
    assert run([CREATE, SHOW])[-1]["priority"] == 3


@priorities.case()
def sets_each_priority_in_every_state_and_keeps_it(run):
    answers = run([CREATE, *(c for p in (1, 2, 3, 4, 5) for c in (prioritize(1, p), SHOW))])
    assert answers[1::2] == [{"ok": True}] * 5
    assert [a["priority"] for a in answers[2::2]] == [1, 2, 3, 4, 5]
    moved = run([CREATE, prioritize(1, 5), START, prioritize(1, 2), SHOW, CLOSE, SHOW, prioritize(1, 4), REOPEN, SHOW])
    assert [moved[i]["priority"] for i in (4, 6, 9)] == [2, 2, 4]
    assert moved[7] == {"ok": True}


priority_value = statement(
    "priority_value",
    "The `priority` of `set_priority` must be a JSON number written without fraction or exponent, from 1 to 5. Any other "
    "value (such as 0, 6, 2.0, `\"2\"`, `true`, `null`) and a missing `priority` are refused with `bad_value`.",
)


@priority_value.case()
def other_priorities_are_refused(run):
    values = [0, 6, -1, 2.0, 2.5, "2", True, False, None, [2], {}]
    answers = run([CREATE, *(prioritize(1, v) for v in values), {"do": "set_priority", "item": 1}, SHOW])
    assert answers[1:-1] == [{"ok": False, "error": "bad_value"}] * (len(values) + 1)
    assert answers[-1]["priority"] == 3


item_lists = standing(
    "item_lists",
    "Every list of items in any answer shows for each item exactly the fields `item`, `title`, `state` and `priority`, "
    "and is sorted by priority, 1 first, and within the same priority by number. Design: `_summaries` in `commands.py` "
    "makes every such list.",
)


@item_lists.case("list")
def list_is_sorted_by_priority_then_number(run):
    creates = [{"do": "create", "title": t} for t in "abcde"]
    changes = [prioritize(4, 1), prioritize(5, 5), prioritize(3, 1), prioritize(1, 4)]
    answers = run([*creates, *changes, LIST, {"do": "list", "state": "open"}])
    expected = [
        {"item": n, "title": t, "state": "open", "priority": p}
        for n, t, p in ((3, "c", 1), (4, "d", 1), (2, "b", 3), (1, "a", 4), (5, "e", 5))
    ]
    assert answers[-2]["items"] == answers[-1]["items"] == expected


for command in ("create", "show", "start", "close", "reopen", "set_priority", "journal", "edit", "add_label",
                "remove_label", "add_user", "assign", "block", "unblock", "set_parent", "archive", "unarchive"):
    item_lists.exempt_command(command, "its answer holds no list of items")


@missing.case()
def setting_the_priority_of_a_number_without_an_item_is_unknown(run):
    commands = [prioritize(n, 1) for n in (0, -1, 2)]
    assert run([CREATE, *commands])[1:] == [{"ok": False, "error": "unknown_item"}] * len(commands)


def edit(title, item=1):
    return {"do": "edit", "item": item, "title": title}


def add(label, item=1):
    return {"do": "add_label", "item": item, "label": label}


def remove(label, item=1):
    return {"do": "remove_label", "item": item, "label": label}


BAD = {"ok": False, "error": "bad_value"}

editing = statement(
    "edit_title",
    "`edit` with `item` and `title` sets the title of that item, whatever its state, under the rule "
    "`title_trimmed_and_not_empty`. It changes nothing else.",
)


@editing.case()
def changes_only_the_title_in_every_state(run):
    answers = run([CREATE, edit("a"), SHOW, START, edit("b"), SHOW, CLOSE, edit("Paint both doors"), SHOW])
    assert [answers[i] for i in (1, 4, 7)] == [{"ok": True}] * 3
    assert [answers[i]["title"] for i in (2, 5, 8)] == ["a", "b", "Paint both doors"]
    assert answers[8] == {**answers[2], "title": "Paint both doors", "state": "done"}


@title.case()
def edit_follows_the_same_rule(run):
    answers = run([CREATE, edit(" \t Paint  both \u00a0"), SHOW, edit(""), edit(" \n"), SHOW])
    assert answers[3] == answers[4] == BAD
    assert answers[2]["title"] == answers[5]["title"] == "Paint  both"


texts = statement(
    "text_must_be_a_string",
    "A `title` or `label` that a command needs and that is missing or is not a JSON string is refused with `bad_value`.",
)


@texts.case()
def missing_and_other_types_are_refused(run):
    commands = [{"do": "create"}, {"do": "edit", "item": 1}, {"do": "add_label", "item": 1},
                {"do": "remove_label", "item": 1}]
    for value in (None, 1, True, ["a"], {}):
        commands += [{"do": "create", "title": value}, edit(value), add(value), remove(value)]
    answers = run([CREATE, SHOW, *commands, SHOW, CREATE])
    assert answers[2:-2] == [BAD] * len(commands)
    assert answers[-2] == answers[1]
    assert answers[-1] == {"ok": True, "item": 2}


labelling = statement(
    "add_and_remove_label",
    "Each item has the field `labels`, a list of different labels in alphabetical order (the order of Python's "
    "`sorted`), at first empty. `add_label` with `item` and `label` puts the label into the list of that item, "
    "`remove_label` takes it out, whatever its state. Adding a label that is there, or removing one that is not, is "
    "accepted and changes nothing.",
)


@labelling.case()
def labels_are_sorted_and_each_stands_once(run):
    answers = run([CREATE, SHOW, add("outside"), add("door"), add("urgent"), add("door"), SHOW,
                   remove("outside"), remove("outside"), remove("never"), SHOW])
    assert answers[1]["labels"] == []
    assert answers[6]["labels"] == ["door", "outside", "urgent"]
    assert answers[10]["labels"] == ["door", "urgent"]
    assert [answers[i] for i in (5, 8, 9)] == [{"ok": True}] * 3


@labelling.case()
def each_item_has_its_own_labels_in_every_state(run):
    answers = run([CREATE, CREATE, START, add("a"), CLOSE, add("b"), remove("a"), SHOW, {"do": "show", "item": 2}])
    assert [a["labels"] for a in answers[-2:]] == [["b"], []]


label_value = standing(
    "label_value",
    "Wherever a command carries a label, also in commands added later, white space around it (what Python's "
    "`str.strip` drops) is removed, white space inside stays, and it is changed to lower case (`str.lower`). A label "
    "that is then empty is refused with `bad_value`. Design: `_label` in `commands.py` reads every label.",
)


@label_value.case("add_label")
def added_labels_are_trimmed_and_lower_case(run):
    answers = run([CREATE, add(" \t Front  DOOR \u00a0"), add("front  door"), add("\u00c4PFEL"), add(""), add(" \n"), SHOW])
    assert answers[-1]["labels"] == ["front  door", "\u00e4pfel"]
    assert answers[4] == answers[5] == BAD


@label_value.case("remove_label")
def removed_labels_are_trimmed_and_lower_case(run):
    answers = run([CREATE, add("outside"), remove(""), remove("  "), SHOW, remove(" OutSide\n"), SHOW])
    assert answers[2] == answers[3] == BAD
    assert [answers[4]["labels"], answers[6]["labels"]] == [["outside"], []]


for command in ("create", "show", "start", "close", "reopen", "list", "set_priority", "journal", "edit",
                "add_user", "assign", "block", "unblock", "set_parent", "archive", "unarchive"):
    label_value.exempt_command(command, "it carries no label")


@missing.case()
def changing_a_number_without_an_item_is_unknown(run):
    commands = [c for n in (0, -1, 2) for c in (edit("x", n), add("x", n), remove("x", n))]
    assert run([CREATE, *commands])[1:] == [{"ok": False, "error": "unknown_item"}] * len(commands)


def add_user(user):
    return {"do": "add_user", "user": user}


def assign(user, item=1):
    return {"do": "assign", "item": item, "user": user}


UNKNOWN_USER = {"ok": False, "error": "unknown_user"}
EXISTS = {"ok": False, "error": "exists"}

users = statement(
    "add_user",
    "`add_user` with `user` adds a user of that name. There are no users at the start. A name in use is refused with "
    "`exists`. Names are compared exactly after the rule `user_name_value`, so names that differ in case are different "
    "users. Users and items are independent: a user may be added at any time.",
)


@users.case()
def a_name_can_be_added_once(run):
    answers = run([add_user("ann"), add_user("ann"), add_user("Ann"), add_user("bob"), add_user("bob")])
    assert answers == [{"ok": True}, EXISTS, {"ok": True}, {"ok": True}, EXISTS]


assigning = statement(
    "assign_item",
    "Each item has the field `assignee`, the name of a user or `null` for nobody, `null` at first. `assign` with `item` "
    "and `user` sets it to that user, whatever the state of the item and whoever had it before; `user` `null` sets it "
    "to nobody. A missing `user` is refused with `bad_value`. A change of state keeps the assignee. A user may have "
    "several items.",
)


@assigning.case()
def assigns_reassigns_and_clears(run):
    answers = run([CREATE, SHOW, add_user("ann"), add_user("bob"), assign("ann"), SHOW, assign("bob"), SHOW,
                   assign(None), SHOW, assign(None)])
    assert [answers[i]["assignee"] for i in (1, 5, 7, 9)] == [None, "ann", "bob", None]
    assert [answers[i] for i in (4, 6, 8, 10)] == [{"ok": True}] * 4


@assigning.case()
def works_in_every_state_and_is_kept(run):
    answers = run([CREATE, CREATE, add_user("ann"), assign("ann"), START, SHOW, CLOSE, assign("ann", 2), SHOW,
                   assign(None), assign("ann"), REOPEN, SHOW, {"do": "show", "item": 2}])
    assert [answers[i]["assignee"] for i in (5, 8, 12, 13)] == ["ann"] * 4
    assert answers[9] == answers[10] == {"ok": True}


@assigning.case()
def a_missing_user_is_a_bad_value(run):
    answers = run([CREATE, add_user("ann"), assign("ann"), {"do": "assign", "item": 1}, SHOW])
    assert answers[3] == BAD
    assert answers[4]["assignee"] == "ann"


known_users = standing(
    "unknown_user",
    "A command that names a user who does not exist, also a command added later, is refused with `unknown_user`. "
    "`add_user` names the user it is to make, so this does not apply to it. Nor does it apply to the field `by`, which every "
    "command can carry (see `protected_commands_need_a_member`).",
)


@known_users.case("assign")
def assigning_to_a_user_who_does_not_exist_is_refused(run):
    answers = run([CREATE, assign("ann"), add_user("ann"), assign("Ann"), assign("bob"), SHOW])
    assert answers[1] == answers[3] == answers[4] == UNKNOWN_USER
    assert answers[5]["assignee"] is None


user_names = standing(
    "user_name_value",
    "Wherever a command carries a user name, also in commands added later, it must be a JSON string. White space around "
    "it (what Python's `str.strip` drops) is removed, white space inside stays, case is kept. A name that is then empty, "
    "or a value of another type, is refused with `bad_value`, except that `assign` takes `null` for nobody and the "
    "`assignee` of `search` takes `null` for items without one. A missing "
    "name that a command needs is refused with `bad_value`. The field `by` is read with the same trimming but is never "
    "refused with `bad_value` (see `protected_commands_need_a_member`). Design: `_user` in `commands.py` reads every user name.",
)

NO_NAMES = ["", "  \t\n", 1, True, ["ann"], {}]


@user_names.case("add_user")
def added_names_are_trimmed_texts(run):
    commands = [{"do": "add_user"}, add_user(None), *(add_user(v) for v in NO_NAMES)]
    answers = run([*commands, add_user(" \t Ann  Lee \u00a0"), add_user("Ann  Lee"), add_user("Ann Lee")])
    assert answers[:-3] == [BAD] * len(commands)
    assert answers[-3:] == [{"ok": True}, EXISTS, {"ok": True}]


@user_names.case("assign")
def assigned_names_are_trimmed_texts(run):
    answers = run([CREATE, add_user("Ann"), assign(" Ann\n"), *(assign(v) for v in NO_NAMES), SHOW])
    assert answers[2] == {"ok": True}
    assert answers[3:-1] == [BAD] * len(NO_NAMES)
    assert answers[-1]["assignee"] == "Ann"


for command in ("create", "show", "start", "close", "reopen", "list", "set_priority", "journal", "edit", "add_label",
                "remove_label", "block", "unblock", "set_parent", "archive", "unarchive"):
    known_users.exempt_command(command, "it names no user")
    user_names.exempt_command(command, "it carries no user name")
known_users.exempt_command("add_user", "it names the user it is to make")


@missing.case()
def assigning_a_number_without_an_item_is_unknown(run):
    commands = [assign(user, n) for n in (0, -1, 2) for user in ("ann", None)]
    answers = run([CREATE, add_user("ann"), *commands])
    assert answers[2:] == [{"ok": False, "error": "unknown_item"}] * len(commands)


def search(**conditions):
    return {"do": "search", **conditions}


def numbers(answer):
    return [i["item"] for i in answer["items"]]


searching = statement(
    "search_items",
    "`search` answers `items`, a list of items (see `item_lists`) with all items that are not archived and meet every "
    "condition the command carries among `text`, `label`, `state` and `assignee`. Each of the four can be left out; with none of them, all "
    "items that are not archived are listed. `label` (read by `label_value`) is met by items that have exactly that label, `state` by items "
    "in that state.",
)

# 1 to 3 differ from 4 in one condition each.
FOUR = [
    *({"do": "create", "title": t} for t in ("Paint the door", "Paint the DOOR", "Door bell", "Sweep")),
    add_user("ann"), add_user("bob"),
    add("outside", 1), add("outside", 2), add("outside", 4), add("out", 3),
    assign("ann", 1), assign("bob", 2), assign("ann", 3), {"do": "start", "item": 3},
]


@searching.case()
def every_condition_given_must_be_met(run):
    searches = [
        search(), search(text="door"), search(label="outside"), search(state="open"), search(assignee="ann"),
        search(assignee=None), search(text="door", label="outside", state="open", assignee="ann"),
        search(label="outside", assignee="ann"), search(label="door"), search(state="done"),
    ]
    answers = run([*FOUR, *searches])[-len(searches):]
    assert [numbers(a) for a in answers] == [[1, 2, 3, 4], [1, 2, 3], [1, 2, 4], [1, 2, 4], [1, 3], [4], [1], [1], [], []]


search_text = statement(
    "search_text",
    "The `text` of `search` is met by items whose title holds it anywhere, both compared after Python's "
    "`str.casefold`, so without regard to case. It is taken as it is: white space in it is not removed, and the empty "
    "string is held by every title. A `text` that is not a JSON string, `null` included, is refused with `bad_value`.",
)


@search_text.case()
def text_is_found_anywhere_without_regard_to_case(run):
    titles = ("Front DOOR", "Doormat", "Stra\u00dfe kehren", "Floor")
    texts = ["door", "OoR", "STRASSE", " door", "door ", "", "window"]
    answers = run([*({"do": "create", "title": t} for t in titles), *(search(text=t) for t in texts)])[4:]
    assert [numbers(a) for a in answers] == [[1, 2], [1, 2, 4], [3], [1], [], [1, 2, 3, 4], []]


@search_text.case()
def other_values_are_refused(run):
    values = [None, 1, True, ["door"], {}]
    assert run([CREATE, *(search(text=v) for v in values)])[1:] == [BAD] * len(values)


search_values = statement(
    "search_state_and_assignee_values",
    "The `state` of `search` follows `list_state_value`: when carried, any value but the strings `open`, `doing` and "
    "`done`, `null` included, is refused with `bad_value`. The `assignee` is `null`, for the items without an assignee, "
    "or a user name read by `user_name_value`.",
)


@search_values.case()
def other_states_are_refused(run):
    values = ["closed", "Open", " open", "", None, 1, ["open"]]
    assert run([CREATE, *(search(state=v) for v in values)])[1:] == [BAD] * len(values)


@item_lists.case("search")
def search_is_sorted_by_priority_then_number(run):
    creates = [{"do": "create", "title": t} for t in "abc"]
    answers = run([*creates, prioritize(3, 1), prioritize(1, 4), search()])
    assert answers[-1]["items"] == [
        {"item": n, "title": t, "state": "open", "priority": p} for n, t, p in ((3, "c", 1), (2, "b", 3), (1, "a", 4))
    ]


@label_value.case("search")
def searched_labels_are_trimmed_and_lower_case(run):
    answers = run([CREATE, add("front door"), search(label=" Front DOOR\n"), search(label=" "), search(label=None)])
    assert numbers(answers[2]) == [1]
    assert answers[3:] == [BAD] * 2


@known_users.case("search")
def searching_for_a_user_who_does_not_exist_is_refused(run):
    answers = run([search(assignee="ann"), add_user("ann"), search(assignee="Ann"), search(assignee="ann")])
    assert answers[0] == answers[2] == UNKNOWN_USER
    assert answers[3] == {"ok": True, "items": []}


@user_names.case("search")
def searched_names_are_trimmed_texts(run):
    answers = run([CREATE, add_user("Ann"), assign("Ann"), search(assignee=" Ann\n"),
                   *(search(assignee=v) for v in NO_NAMES)])
    assert numbers(answers[3]) == [1]
    assert answers[4:] == [BAD] * len(NO_NAMES)


@known_users.case("load")
def the_load_of_a_user_who_does_not_exist_is_refused(run):
    answers = run([{"do": "load", "user": "ann"}, add_user("ann"), {"do": "load", "user": "Ann"}])
    assert answers[0] == answers[2] == UNKNOWN_USER


@user_names.case("load")
def load_names_are_trimmed_texts(run):
    load = {"do": "load", "user": " Ann\n"}
    commands = [{"do": "load"}, *({**load, "user": v} for v in [None, *NO_NAMES])]
    answers = run([add_user("Ann"), load, *commands])
    assert answers[1] == {"ok": True, "hours": 0, "count": 0}
    assert answers[2:] == [BAD] * len(commands)


known_users.exempt_command("set_estimate", "it names no user")
user_names.exempt_command("set_estimate", "it carries no user name")
for command in ("set_estimate", "load"):
    item_lists.exempt_command(command, "its answer holds no list of items")
    label_value.exempt_command(command, "it carries no label")


@known_users.case("set_role")
def giving_a_role_to_a_user_who_does_not_exist_is_refused(run):
    command = {"do": "set_role", "user": "ann", "role": "guest"}
    assert run([command, add_user("Ann"), command])[::2] == [UNKNOWN_USER] * 2


@user_names.case("set_role")
def names_given_a_role_are_trimmed_texts(run):
    def guest(name):
        return {"do": "set_role", "user": name, "role": "guest"}

    commands = [{"do": "set_role", "role": "guest"}, guest(None), *(guest(v) for v in NO_NAMES)]
    answers = run([add_user("Ann"), guest(" Ann\n"), *commands])
    assert answers[1] == {"ok": True}
    assert answers[2:] == [BAD] * len(commands)


known_users.exempt_command("protect", "it names no user")
user_names.exempt_command("protect", "it carries no user name")

for command in ("set_role", "protect"):
    item_lists.exempt_command(command, "its answer holds no list of items")
    label_value.exempt_command(command, "it carries no label")
