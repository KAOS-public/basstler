from kit import standing, statement

ANN = {"do": "add_user", "user": "ann"}
BOB = {"do": "add_user", "user": "bob"}
CREATE = {"do": "create", "title": "a"}
TOO_MUCH = {"ok": False, "error": "too_much_work"}


def limit(number, user="ann"):
    return {"do": "set_limit", "user": user, "limit": number}


def do(name, item, **fields):
    return {"do": name, "item": item, **fields}


def assign(item, user="ann"):
    return do("assign", item, user=user)


work_limits = statement(
    "work_limits",
    "Every user has a limit on how many items assigned to them can be `doing` at the same time (see `too_much_work`), "
    "or none; a new user has none. `set_limit` with `user` (see `unknown_user`; `null` is refused with `bad_value`) "
    "and `limit` sets it and answers with `before`, the limit until then (`null` for none). `limit` is a JSON integer "
    "of at least 0, with no largest value, or `null` for no limit; a missing one or any other value (-1, 2.0, a "
    "string, a boolean) is refused with `bad_value`. A limit can be set below the present number of items in `doing`: "
    "that is accepted and changes nothing for the items.")


@work_limits.case()
def other_limits_are_refused(run):
    values = [-1, 2.0, 2.5, "2", True, False, [2], {}]
    answers = run([ANN, *[limit(value) for value in values], {"do": "set_limit", "user": "ann"}, limit(10 ** 20),
                   limit(None)])
    assert answers[1:-2] == [{"ok": False, "error": "bad_value"}] * (len(values) + 1)
    assert [a["before"] for a in answers[-2:]] == [None, 10 ** 20]


@work_limits.case()
def a_limit_counts_only_the_items_of_that_user_in_doing(run):
    answers = run([ANN, BOB, CREATE, CREATE, CREATE, CREATE, CREATE, limit(2), assign(1), assign(2), assign(3),
                   assign(4, "bob"), do("start", 1), do("start", 2), do("start", 3), do("start", 4), do("start", 5),
                   do("close", 1), do("start", 3)])
    assert [a.get("error") for a in answers[12:]] == [None, None, "too_much_work", None, None, None, None]


@work_limits.case()
def a_lower_limit_leaves_the_items_as_they_are(run):
    answers = run([ANN, CREATE, assign(1), do("start", 1), limit(0), do("show", 1), do("journal", 1)])
    assert answers[4] == {"ok": True, "before": None}
    assert (answers[5]["state"], answers[5]["assignee"]) == ("doing", "ann")
    assert len(answers[6]["entries"]) == 2


too_much_work = standing(
    "too_much_work",
    "No command, also none added later, may raise the number of items assigned to a user that are `doing` when that "
    "number is then above the limit of that user (see `work_limits`): it is refused with `too_much_work`. What counts "
    "is the number before and after the whole command, with all that follows from it. A command that does not raise "
    "it is not refused for this, also while the number is above the limit. Items assigned to nobody have no limit.")


@too_much_work.case("start")
def a_start_above_the_limit_is_refused_and_changes_nothing(run):
    answers = run([ANN, CREATE, CREATE, assign(1), limit(0), do("start", 1), do("show", 1), do("journal", 1),
                   do("start", 2), limit(1), do("start", 1)])
    assert answers[5] == TOO_MUCH
    assert answers[6]["state"] == "open"
    assert [entry["field"] for entry in answers[7]["entries"]] == ["assignee"]
    assert [a["ok"] for a in answers[8:]] == [True, True, True]


@too_much_work.case("assign")
def an_item_in_doing_is_not_assigned_above_the_limit(run):
    answers = run([ANN, BOB, CREATE, CREATE, CREATE, do("start", 1), do("start", 2), assign(1), limit(1), assign(2),
                   do("show", 2), assign(3), assign(1), assign(2, "bob"), assign(1, None), assign(2)])
    assert answers[9] == TOO_MUCH
    assert answers[10]["assignee"] is None
    assert all(a["ok"] for a in answers[11:])


@too_much_work.case("set_limit", "assign", "close")
def above_the_limit_only_a_higher_number_is_refused(run):
    answers = run([ANN, CREATE, CREATE, CREATE, assign(1), assign(2), do("start", 1), do("start", 2),
                   do("start", 3), limit(0), assign(1), do("close", 1), assign(3), do("show", 2)])
    assert answers[9]["ok"] is True
    assert answers[10:12] == [{"ok": True}] * 2
    assert answers[12] == TOO_MUCH
    assert answers[13]["state"] == "doing"


@too_much_work.case("reopen", "create", "set_parent")
def an_item_opened_by_an_open_part_makes_room(run):
    # 1 is in doing over the done 2, and 3 is a part of 2 or about to become one
    base = [ANN, CREATE, CREATE, CREATE, do("set_parent", 2, parent=1)]
    started = [do("close", 2), assign(1), limit(1), do("start", 1)]
    for before, command in (([do("set_parent", 3, parent=2), do("close", 3)], do("reopen", 3)),
                            ([], {**CREATE, "parent": 2}), ([], do("set_parent", 3, parent=2))):
        answers = run([*base, *before, *started, command, do("show", 1), CREATE, assign(4), do("start", 4)])
        assert answers[-5]["ok"] is True
        assert answers[-4]["state"] == "open"
        assert answers[-1]["ok"] is True


for name, reason in (("show", "it only reads"), ("load", "it only reads"), ("list", "it only reads"),
                     ("search", "it only reads"), ("journal", "it only reads"),
                     *((other, "it changes no state and no assignee")
                       for other in ("set_priority", "set_estimate", "edit", "add_label", "remove_label", "add_user",
                                     "set_role", "protect", "block", "unblock")),
                     ("archive", "it takes only done items"), ("unarchive", "an archived item stays done")):
    too_much_work.exempt_command(name, reason)


too_much_work.exempt_command("merge", "it puts no item into doing and changes no assignee")


def bulk(items, name, **fields):
    return {"do": "bulk", "items": items, "change": {"do": name, **fields}}


@too_much_work.case("bulk")
def a_bulk_above_the_limit_is_refused_whole(run):
    answers = run([ANN, CREATE, CREATE, assign(1), assign(2), limit(1), bulk([1, 2], "start"), do("show", 1)])
    assert answers[-2] == {**TOO_MUCH, "item": 2}
    assert answers[-1]["state"] == "open"
