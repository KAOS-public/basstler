from kit import standing, statement


def created(count):
    return [{"do": "create", "title": "a"} for _ in range(count)]


def part(item, parent):
    return {"do": "set_parent", "item": item, "parent": parent}


def close(item):
    return {"do": "close", "item": item}


def show(item):
    return {"do": "show", "item": item}


parent_field = statement(
    "parent_field",
    "Every item has the field `parent`, the number of the item it is a part of, or `null` for none. `set_parent` with "
    "`item` and `parent` sets it, in every state, replacing the old one; `null` means none. `create` can carry `parent` "
    "too; without it the new item has `null`.")


@parent_field.case()
def a_parent_is_set_at_creation_or_later(run):
    answers = run([*created(2), {"do": "create", "title": "a", "parent": 1},
                   {"do": "create", "title": "a", "parent": None}, part(3, 2), show(1), show(3), show(4)])
    assert [a["parent"] for a in answers[-3:]] == [None, 2, None]


parent_values = standing(
    "parent_values",
    "Wherever a command carries `parent`, also in commands added later, it is `null` or a JSON integer; anything else "
    "(a string, a boolean, 1.0, a list, an object) is refused with `bad_value`, and an integer that is no item's number "
    "with `unknown_item` (in `create` also the number the new item would get). `set_parent` without `parent` is "
    "refused with `bad_value`.")


@parent_values.case("create", "set_parent")
def other_values_of_parent_are_refused(run):
    values = ["1", "", True, 1.0, [1], {}]
    given = [part(1, value) for value in values] + [{"do": "create", "title": "a", "parent": value} for value in values]
    answers = run([*created(1), *given, {"do": "set_parent", "item": 1}])
    assert answers[1:] == [{"ok": False, "error": "bad_value"}] * (len(given) + 1)


@parent_values.case("create")
def an_item_cannot_be_created_as_its_own_part(run):
    answers = run([{"do": "create", "title": "a", "parent": 1}, *created(1)])
    assert answers == [{"ok": False, "error": "unknown_item"}, {"ok": True, "item": 1}]


no_part_of_itself = standing(
    "no_part_of_itself",
    "No item may, directly or over other items, be a part of itself, whatever the states of the items: a command that "
    "would make it so is refused with `cycle`. Only `parent` counts for this, not `blocked_by`.")


@no_part_of_itself.case("set_parent")
def no_item_is_a_part_of_itself(run):
    answers = run([*created(3), part(1, 1), part(2, 1), part(3, 2), part(1, 2), close(3), part(1, 3), part(3, 1),
                   {"do": "block", "item": 1, "blocker": 2}, part(2, None), part(1, 2)])
    assert [a.get("error") for a in answers[3:]] == ["cycle", None, None, "cycle", None, "cycle", None, None, None, None]


open_parts = standing(
    "open_parts",
    "As long as an item has a part (an item whose `parent` it is) that is not done, no command, also none added later, "
    "may change its state to `done`: it is refused with `open_parts`. It can be started.")


@open_parts.case("close", "start", "set_parent")
def an_item_with_an_open_part_is_not_closed(run):
    answers = run([*created(2), part(2, 1), {"do": "start", "item": 1}, close(1), {"do": "start", "item": 2}, close(1),
                   close(2), close(1)])
    assert [a.get("error") for a in answers[3:]] == [None, "open_parts", None, "open_parts", None, None]


done_parts = standing(
    "done_parts",
    "Whenever a command, also one added later, leads to a done item having a part that is not done, that item becomes "
    "`open`, and so does every item it is a part of, directly or over other items, up to the top, whatever its state "
    "(also one that was `doing`). This is part of that command: the journal has it. Nothing else opens: a part "
    "reopened under an item that is not done leaves that item and those above it as they are. A command that would "
    "so open an archived item is instead refused with `archived` (see `archived_refused`).")


@done_parts.case("reopen")
def reopening_a_part_opens_everything_above(run):
    answers = run([*created(4), part(2, 1), part(3, 2), part(4, 1), close(4), close(3), close(2), close(1),
                   {"do": "reopen", "item": 3}, show(1), show(2), show(4)])
    assert [a["state"] for a in answers[-3:]] == ["open", "open", "done"]


@done_parts.case("reopen", "start")
def an_item_in_doing_above_a_reopened_one_is_opened_too(run):
    answers = run([*created(3), part(2, 1), part(3, 2), {"do": "start", "item": 1}, close(3), close(2),
                   {"do": "reopen", "item": 3}, show(1), show(2)])
    assert [a["state"] for a in answers[-2:]] == ["open", "open"]


@done_parts.case("reopen")
def an_item_in_doing_stays_when_nothing_done_is_over_it(run):
    answers = run([*created(3), part(2, 1), part(3, 2), {"do": "start", "item": 1}, {"do": "start", "item": 2},
                   close(3), {"do": "reopen", "item": 3}, show(1), show(2)])
    assert [a["state"] for a in answers[-2:]] == ["doing", "doing"]


@done_parts.case("set_parent", "create")
def a_new_open_part_opens_a_done_item(run):
    answers = run([*created(3), part(2, 1), close(2), close(1), part(3, 2), show(1), show(2), close(3), close(2),
                   close(1), {"do": "create", "title": "a", "parent": 2}, show(1), show(2)])
    assert [a["state"] for a in answers[7:9]] == ["open", "open"]
    assert [a["state"] for a in answers[-2:]] == ["open", "open"]


@done_parts.case("set_parent", "close")
def a_done_part_opens_nothing(run):
    answers = run([*created(2), close(1), close(2), part(2, 1), show(1), show(2)])
    assert [a["state"] for a in answers[-2:]] == ["done", "done"]


for name in ("show", "list", "journal", "set_priority", "edit", "add_label", "remove_label", "add_user", "assign",
             "block", "unblock"):
    parent_values.exempt_command(name, "it carries no `parent`")
    no_part_of_itself.exempt_command(name, "it sets no parent")
    open_parts.exempt_command(name, "it changes no state")
    done_parts.exempt_command(name, "it changes no state and no parent")
for name in ("start", "close", "reopen"):
    parent_values.exempt_command(name, "it carries no `parent`")
    no_part_of_itself.exempt_command(name, "it sets no parent")
no_part_of_itself.exempt_command("create", "nothing is a part of a new item, and its own number is not yet known")
open_parts.exempt_command("reopen", "it changes a state only to `open`")
open_parts.exempt_command("create", "it changes no state to `done`")

parent_values.exempt_command("search", "it carries no `parent`")
no_part_of_itself.exempt_command("search", "it sets no parent")
open_parts.exempt_command("search", "it changes no state")
done_parts.exempt_command("search", "it changes no state and no parent")

for name in ("archive", "unarchive"):
    parent_values.exempt_command(name, "it carries no `parent`")
    no_part_of_itself.exempt_command(name, "it sets no parent")
    open_parts.exempt_command(name, "it changes no state")
    done_parts.exempt_command(name, "it changes no state and no parent")

for name in ("set_estimate", "load"):
    parent_values.exempt_command(name, "it carries no `parent`")
    no_part_of_itself.exempt_command(name, "it sets no parent")
    open_parts.exempt_command(name, "it changes no state")
    done_parts.exempt_command(name, "it changes no state and no parent")

for name in ("set_role", "protect"):
    parent_values.exempt_command(name, "it carries no `parent`")
    no_part_of_itself.exempt_command(name, "it sets no parent")
    open_parts.exempt_command(name, "it changes no item")
    done_parts.exempt_command(name, "it changes no item")

parent_values.exempt_command("set_limit", "it carries no `parent`")
no_part_of_itself.exempt_command("set_limit", "it sets no parent")
open_parts.exempt_command("set_limit", "it changes no item")
done_parts.exempt_command("set_limit", "it changes no item")


@no_part_of_itself.case("merge")
def a_merge_makes_no_item_a_part_of_itself(run):
    # 3 is a part of 2, which is a part of 1
    answers = run([*created(3), part(2, 1), part(3, 2), {"do": "merge", "item": 1, "into": 2},
                   {"do": "merge", "item": 1, "into": 3}, {"do": "merge", "item": 3, "into": 1}])
    assert [a.get("error") for a in answers[-3:]] == ["cycle", "cycle", None]


@open_parts.case("merge")
def merge_closes_only_after_moving_the_parts_away(run):
    answers = run([*created(3), part(3, 1), {"do": "merge", "item": 1, "into": 2}, show(1), show(3)])
    assert (answers[-2]["state"], answers[-1]["parent"]) == ("done", 2)


parent_values.exempt_command("merge", "it carries no `parent`")
done_parts.exempt_command("merge", "it gives parts only to an item that is not done, and closes one that has none left")



def bulk(items, name, **fields):
    return {"do": "bulk", "items": items, "change": {"do": name, **fields}}


@parent_values.case("bulk")
def a_parent_given_in_bulk_is_checked(run):
    answers = run([*created(1), bulk([1], "set_parent", parent="1"), bulk([1], "set_parent", parent=9)])
    assert [a["error"] for a in answers[1:]] == ["bad_value", "unknown_item"]


@no_part_of_itself.case("bulk")
def a_bulk_makes_no_item_a_part_of_itself(run):
    answers = run([*created(2), bulk([2, 1], "set_parent", parent=1)])
    assert answers[-1] == {"ok": False, "error": "cycle", "item": 1}


@open_parts.case("bulk")
def a_bulk_closes_parts_before_their_whole(run):
    answers = run([*created(2), part(2, 1), bulk([1, 2], "close"), bulk([2, 1], "close")])
    assert answers[-2:] == [{"ok": False, "error": "open_parts", "item": 1}, {"ok": True}]


@done_parts.case("bulk")
def a_part_reopened_in_bulk_opens_its_whole(run):
    answers = run([*created(2), part(2, 1), close(2), close(1), bulk([2], "reopen"), show(1)])
    assert answers[-1]["state"] == "open"
