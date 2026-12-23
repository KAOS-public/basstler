from kit import standing, statement

ANN = {"do": "add_user", "user": "ann"}
CREATE = {"do": "create", "title": "a"}
FULL = {"ok": False, "error": "sprint_full"}
BAD = {"ok": False, "error": "bad_value"}
UNKNOWN = {"ok": False, "error": "unknown_sprint"}


def add(capacity, sprint="may"):
    return {"do": "add_sprint", "sprint": sprint, "capacity": capacity}


def do(name, item, **fields):
    return {"do": name, "item": item, **fields}


def plan(item, sprint="may"):
    return do("plan", item, sprint=sprint)


def hours(item, number):
    return do("set_estimate", item, hours=number)


def look(sprint="may", **fields):
    return {"do": "sprint", "sprint": sprint, **fields}


def close_sprint(sprint="may", **fields):
    return {"do": "close_sprint", "sprint": sprint, **fields}


def bulk(items, name, **fields):
    return {"do": "bulk", "items": items, "change": {"do": name, **fields}}


def errors(answers):
    return [answer.get("error") for answer in answers]


adding_sprints = statement(
    "adding_sprints",
    "A sprint is a period of work with room for so many hours, its capacity; each start of the program has none. "
    "`add_sprint` with `sprint`, a name (see `names`), and `capacity` adds one and answers only `ok`. `capacity` is a "
    "JSON integer of at least 0, with no largest value. A `sprint` that is missing or is not a string, or a `capacity` "
    "that is missing or is not such an integer (-1, 2.0, a string, a boolean, `null`), is refused with `bad_value`. A "
    "name that a sprint already has is refused with `exists`; upper and lower case differ. Sprints and users have "
    "names of their own: a sprint may be named like a user.")


@adding_sprints.case()
def a_sprint_name_is_added_once(run):
    answers = run([ANN, add(40), add(1, " may "), add(0, "May"), add(10 ** 20, "ann")])
    assert errors(answers) == [None, None, "exists", None, None]


@adding_sprints.case()
def other_values_are_refused(run):
    given = [add(value) for value in (-1, 2.0, "2", True, None, [2])]
    given += [add(1, value) for value in (None, 1, True, ["may"])]
    given += [{"do": "add_sprint", "sprint": "may"}, {"do": "add_sprint", "capacity": 1}]
    answers = run([*given, add(1)])
    assert answers == [BAD] * len(given) + [{"ok": True}]


planning = statement(
    "planning",
    "Every item has the field `sprint`, the name of the sprint it is in or `null` for none; a new item has `null`. "
    "`plan` with `item` and `sprint` sets it, in every state, replacing the old one, and answers only `ok`; `null` "
    "means none (see `unknown_sprint`). Planning an item into the sprint it is in is accepted, unless that sprint is closed (see `unknown_sprint`). On archived items see "
    "`archived_refused`, on the room in a sprint see `sprint_full`. `merge` leaves the `sprint` of both items.")


@planning.case()
def the_sprint_is_set_replaced_and_removed_in_every_state(run):
    given = [CREATE, add(1), add(1, "june")]
    for change in ("start", "close"):
        given += [do(change, 1)]
        for sprint in ("may", "may", "june", None):
            given += [plan(1, sprint), do("show", 1)]
    answers = run(given)
    assert all(a["ok"] for a in answers)
    assert [a["sprint"] for a in answers if "title" in a] == ["may", "may", "june", None] * 2


@planning.case()
def a_merge_leaves_the_sprints(run):
    answers = run([CREATE, CREATE, add(1), plan(1), do("merge", 1, into=2), do("show", 1), do("show", 2)])
    assert [a["sprint"] for a in answers[-2:]] == ["may", None]


sprint_report = statement(
    "sprint_report",
    "`sprint` with `sprint` (see `unknown_sprint`; `null` is refused with `bad_value`) only reads and answers with "
    "`items`, `hours` and `progress`. `items` is the list (in the form of `item_lists`) of the items that are in that "
    "sprint and not archived, done ones too. `hours` is the sum of the estimates of those of them that are not done "
    "(see `done_hours`). `progress` is the percentage (see `percentages`) of those items that are done, counted by "
    "number of items, not by hours. It can carry `first`, which cuts only `items`.")


@sprint_report.case()
def the_items_hours_and_progress_of_a_sprint(run):
    given = [CREATE, CREATE, CREATE, CREATE, add(40), add(40, "june")]
    given += [hours(1, 3), hours(2, 4), hours(3, 5), hours(4, 9), plan(1), plan(2), plan(3), plan(4, "june"),
              do("close", 2), do("set_priority", 3, priority=5)]
    answers = run([*given, look(), look(first=1), look(" june ")])
    items = [{"item": 3, "title": "a", "state": "open", "priority": 5},
             {"item": 1, "title": "a", "state": "open", "priority": 3},
             {"item": 2, "title": "a", "state": "done", "priority": 3}]
    assert answers[-3] == {"ok": True, "items": items, "hours": 8, "progress": 33}
    assert answers[-2] == {"ok": True, "items": items[:1], "hours": 8, "progress": 33}
    assert [answers[-1]["hours"], answers[-1]["progress"]] == [9, 0]


closing_sprints = statement(
    "closing_sprints",
    "`close_sprint` with `sprint` and `into` ends the sprint `sprint` for good and answers only `ok`. `into` is the "
    "name of another sprint or `null` for none; both are references to sprints (see `unknown_sprint`, so a sprint that "
    "is already closed can be neither). A missing `into`, a `null` `sprint`, or the same name (after trimming) in both "
    "is refused with `bad_value`, the latter also when no sprint has that name. Every item of `sprint` that is not done "
    "gets `into` as its `sprint` (`null` for none); done items, archived ones too, keep the closed one. The move is "
    "held to `sprint_full` for `into`. A closed sprint stays a sprint in all else: `sprint` answers it as before (see "
    "`sprint_report`), `add_sprint` refuses its name with `exists`, and it keeps its capacity. An item that kept it "
    "stays in it when it is no longer done; its hours then count there, under `sprint_full`, and `plan` can take it "
    "out.")


@closing_sprints.case("close_sprint", "sprint")
def open_items_move_and_done_items_stay(run):
    given = [CREATE, CREATE, CREATE, CREATE, add(40), add(40, "june")]
    given += [plan(1), plan(2), plan(3), plan(4), do("start", 2), do("close", 3), do("close", 4), do("archive", 4)]
    for into, expected in (("june", ["june", "june", "may", "may"]), (None, [None, None, "may", "may"])):
        answers = run([*given, close_sprint(into=into), *[do("show", item) for item in (1, 2, 3, 4)], look()])
        assert answers[len(given)] == {"ok": True}
        assert [a["sprint"] for a in answers[-5:-1]] == expected
        assert [item["item"] for item in answers[-1]["items"]] == [3]
        assert [answers[-1]["hours"], answers[-1]["progress"]] == [0, 100]


@closing_sprints.case("close_sprint", "add_sprint")
def a_closed_name_stays_taken(run):
    answers = run([add(1), close_sprint(into=None), add(2)])
    assert errors(answers) == [None, None, "exists"]


@closing_sprints.case("close_sprint")
def other_values_of_close_sprint_are_refused(run):
    given = [close_sprint(into=value) for value in ("may", " may ", "", 1, False, ["june"])]
    given += [close_sprint(sprint=None, into=None), {"do": "close_sprint", "sprint": "may"},
              {"do": "close_sprint", "into": None}, close_sprint("july", into="july")]
    answers = run([CREATE, add(1), plan(1), *given, do("show", 1), plan(1)])
    assert answers[3:-2] == [BAD] * len(given)
    assert answers[-2]["sprint"] == "may"
    assert answers[-1] == {"ok": True}


@closing_sprints.case("close_sprint", "reopen", "plan")
def a_reopened_item_stays_in_its_closed_sprint(run):
    given = [CREATE, CREATE, add(5), hours(1, 5), plan(1), do("close", 1), close_sprint(into=None)]
    answers = run([*given, do("reopen", 1), look(), plan(1, None), do("show", 1)])
    assert answers[-3]["hours"] == 5
    assert answers[-2] == {"ok": True}
    assert answers[-1]["sprint"] is None


unknown_sprint = standing(
    "unknown_sprint",
    "Wherever a command refers to a sprint, also in commands added later, white space around the name is dropped, "
    "upper and lower case differ, and a name that no sprint has, however long, is refused with `unknown_sprint`. A "
    "value that is empty after trimming or is not a string is refused with `bad_value`, and so is a missing one; "
    "`null` is accepted only where it means no sprint, as in `plan` and in the `into` of `close_sprint`. A closed sprint "
    "(see `closing_sprints`) counts as a name that no sprint has for every command, also those added later, except "
    "`sprint`, which still answers it, and `add_sprint`, to which its name is still taken.")


@unknown_sprint.case("plan", "sprint")
def only_an_existing_sprint_is_referred_to(run):
    values = ["", " \t ", 1, False, ["may"], {}]
    for command in (plan(1), look()):
        given = [{**command, "sprint": value} for value in values]
        given += [{key: value for key, value in command.items() if key != "sprint"}]
        unknown = [{**command, "sprint": value} for value in ("May", "june", "a" * 13)]
        answers = run([CREATE, add(1), *given, *unknown, {**command, "sprint": " may\t"}])
        assert answers[2:-1] == [BAD] * len(given) + [UNKNOWN] * len(unknown), command
        assert answers[-1]["ok"] is True


@unknown_sprint.case("sprint")
def no_sprint_has_no_report(run):
    assert run([look(None)]) == [BAD]


@unknown_sprint.case("bulk")
def a_sprint_in_a_bulk_must_exist(run):
    assert run([CREATE, bulk([1], "plan", sprint="may")])[-1] == {**UNKNOWN, "item": 1}


sprint_full = standing(
    "sprint_full",
    "No command, also none added later, may raise the sum of the estimates in a sprint (the `hours` of `sprint`: of "
    "its items that are neither done nor archived) when that sum is then above the capacity of the sprint: it is "
    "refused with `sprint_full`. What counts is the sum before and after the whole command, with all that follows from "
    "it (as by `done_parts`); in a `bulk`, before and after each single command. A command that does not raise the sum "
    "of a sprint is not refused for this, also while that sum is above the capacity. A sum equal to the capacity is "
    "allowed. Items in no sprint have no capacity.")


@unknown_sprint.case("close_sprint", "plan", "sprint")
def a_closed_sprint_is_unknown_to_all_but_its_report(run):
    given = [CREATE, add(1), add(1, "june"), plan(1), do("close", 1), close_sprint(into=None)]
    refused = [plan(1), plan(1, " may "), close_sprint(into=None), close_sprint(into="june"),
               close_sprint("june", into="may")]
    answers = run([*given, *refused, look()])
    assert answers[len(given):-1] == [UNKNOWN] * len(refused)
    assert answers[-1]["ok"] is True


@unknown_sprint.case("close_sprint")
def only_existing_sprints_are_closed_or_moved_into(run):
    answers = run([add(1), close_sprint("june", into=None), close_sprint(into="june"), close_sprint("May", into="may"),
                   close_sprint(" may\t", into=None)])
    assert answers[1:] == [UNKNOWN] * 3 + [{"ok": True}]


@sprint_full.case("close_sprint")
def closing_into_a_sprint_needs_room(run):
    answers = run([CREATE, CREATE, add(9), add(5, "june"), hours(1, 3), hours(2, 3), plan(1), plan(2),
                   close_sprint(into="june"), do("show", 1), look(), close_sprint(into=None)])
    assert answers[8] == FULL
    assert answers[9]["sprint"] == "may"
    assert answers[10]["hours"] == 6
    assert answers[11] == {"ok": True}


@sprint_full.case("add_sprint", "plan", "set_estimate", "sprint")
def a_sum_above_the_capacity_is_not_raised(run):
    answers = run([CREATE, CREATE, CREATE, add(5), hours(1, 5), hours(2, 1), plan(1), plan(2), do("show", 2),
                   do("journal", 2), hours(1, 6), hours(1, 4), plan(2), hours(2, 2), look()])
    assert answers[7] == FULL
    assert answers[8]["sprint"] is None
    assert [entry["field"] for entry in answers[9]["entries"]] == ["estimate"]
    assert errors(answers[10:14]) == ["sprint_full", None, None, "sprint_full"]
    assert answers[-1]["hours"] == 5


@sprint_full.case("plan", "close")
def moving_between_sprints_needs_room(run):
    answers = run([CREATE, add(5), add(4, "june"), add(0, "july"), hours(1, 5), plan(1), plan(1, "june"), plan(1),
                   plan(1, None), do("close", 1), plan(1, "july")])
    assert answers[6] == FULL
    assert errors(answers[7:]) == [None] * 4


@sprint_full.case("reopen", "create", "set_parent")
def opening_a_done_item_needs_room(run):
    # 1 is done, with 5 hours in a sprint that 3 has filled; 2 is a done part of 1
    base = [CREATE, CREATE, CREATE, add(5), do("set_parent", 2, parent=1), do("close", 2), hours(1, 5), plan(1),
            do("close", 1), hours(3, 5), plan(3), CREATE]
    for command in (do("reopen", 1), do("reopen", 2), {**CREATE, "parent": 1}, do("set_parent", 4, parent=1)):
        answers = run([*base, command, do("show", 1)])
        assert answers[-2] == FULL, command
        assert answers[-1]["state"] == "done"


@sprint_full.case("unarchive", "archive")
def an_archived_item_takes_no_room(run):
    answers = run([CREATE, CREATE, add(5), hours(1, 5), plan(1), do("close", 1), do("archive", 1), hours(2, 5),
                   plan(2), do("unarchive", 1), look()])
    assert all(a["ok"] for a in answers)
    assert answers[-1]["hours"] == 5


@sprint_full.case("bulk")
def a_bulk_above_the_capacity_is_refused_whole(run):
    answers = run([CREATE, CREATE, add(5), hours(1, 3), hours(2, 3), bulk([1, 2], "plan", sprint="may"), look()])
    assert answers[-2] == {**FULL, "item": 2}
    assert answers[-1]["items"] == []


for name, reason in (("show", "it only reads"), ("load", "it only reads"), ("list", "it only reads"),
                     ("search", "it only reads"), ("journal", "it only reads"),
                     ("merge", "it closes an item and changes no estimate, sprint or other state"),
                     *((other, "it changes no estimate, sprint or done state")
                       for other in ("start", "set_priority", "edit", "add_label", "remove_label", "add_user",
                                     "set_role", "set_limit", "protect", "assign", "block", "unblock"))):
    sprint_full.exempt_command(name, reason)

for name in ("create", "show", "start", "close", "reopen", "set_priority", "set_estimate", "load", "edit", "add_label",
             "remove_label", "add_user", "set_role", "set_limit", "protect", "assign", "block", "unblock",
             "set_parent", "merge", "archive", "unarchive", "list", "search", "journal"):
    unknown_sprint.exempt_command(name, "it refers to no sprint")
unknown_sprint.exempt_command("add_sprint", "it names a new sprint, not an existing one")
