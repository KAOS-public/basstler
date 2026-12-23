"""Closing sprints."""

from kit import STATEMENTS, statement

CREATE = {"do": "create", "title": "a"}
SHOW = {"do": "show", "item": 1}
SHOW_2 = {"do": "show", "item": 2}
JOURNAL = {"do": "journal", "item": 1}
ADD_MAY = {"do": "add_sprint", "sprint": "may", "capacity": 10}
ADD_JUNE = {"do": "add_sprint", "sprint": "june", "capacity": 10}
PLAN = {"do": "plan", "item": 1, "sprint": "may"}
PLAN_2 = {**PLAN, "item": 2}
MAY = {"do": "sprint", "sprint": "may"}
JUNE = {"do": "sprint", "sprint": "june"}
END = {"do": "close_sprint", "sprint": "may", "into": "june"}
DROP = {**END, "into": None}
DONE = {"do": "close", "item": 1}
REOPEN = {"do": "reopen", "item": 1}
OK = {"ok": True}


def rejected(code):
    return {"ok": False, "error": code}


BAD = rejected("bad_value")
UNKNOWN = rejected("unknown_sprint")


def hours(item, value):
    return {"do": "set_estimate", "item": item, "hours": value}


def numbers(answer):
    return [item["item"] for item in answer["items"]]


close_sprint = statement(
    "close-sprint",
    "`close_sprint` with `sprint` and `into` ends the sprint `sprint` (it is then closed, for good) and answers with no "
    "further field. Its items that are not done (`open` or `doing`) go to the sprint `into`, or to no sprint when "
    "`into` is null; its done items, also archived ones, keep it. Nothing else of any item changes. `sprint` is the "
    "name of a sprint and `into` the name of another one or null; a missing value, a null `sprint` or the same name "
    "twice (after white space is dropped) is `bad_value`, checked before whether the sprints exist. Then either name "
    "that no sprint has, or that of a closed sprint, is `unknown_sprint` (see `unknown-sprint`), so a sprint cannot be "
    "closed twice. When the items moved would raise the hours of `into` above its capacity, it is `sprint_full` and "
    "nothing changes: no item moves and the sprint stays open (see `sprint-full`). A closed sprint still answers "
    "`sprint` with the items it has, and its name stays taken. A done item of a closed sprint can be reopened; it "
    "stays in that sprint until `plan` moves it.")


@close_sprint.case()
def items_that_are_not_done_move_on(run):
    setup = [ADD_MAY, ADD_JUNE, CREATE, CREATE, CREATE, PLAN, PLAN_2, {**PLAN, "item": 3},
             {"do": "start", "item": 2}, {"do": "close", "item": 3}]
    answers = run([*setup, END, MAY, JUNE])
    assert answers[-3] == OK
    assert numbers(answers[-2]) == [3] and answers[-2]["progress"] == 100
    assert [(i["item"], i["state"]) for i in answers[-1]["items"]] == [(1, "open"), (2, "doing")]


@close_sprint.case()
def with_null_they_go_to_no_sprint(run):
    answers = run([ADD_MAY, CREATE, CREATE, PLAN, PLAN_2, DONE, DROP, SHOW, SHOW_2])
    assert [answer["sprint"] for answer in answers[-2:]] == ["may", None]


@close_sprint.case()
def the_same_sprint_twice_and_other_values_are_refused(run):
    wrong = [{**END, "into": value} for value in ("may", " may ", "", " ", 1, ["june"])]
    wrong += [{**END, "sprint": value} for value in (None, "", 1)]
    wrong += [{"do": "close_sprint", "sprint": "may"}, {"do": "close_sprint", "into": None},
              {**END, "sprint": "july", "into": "july"}]
    assert run([ADD_MAY, ADD_JUNE, *wrong])[2:] == [BAD] * len(wrong)


@close_sprint.case()
def a_reopened_item_stays_until_it_is_planned_away(run):
    answers = run([ADD_MAY, ADD_JUNE, CREATE, PLAN, DONE, END, REOPEN, SHOW, {**PLAN, "sprint": "june"}, SHOW])
    assert answers[6] == OK and answers[7]["sprint"] == "may"
    assert answers[8] == OK and answers[9]["sprint"] == "june"


@STATEMENTS["unknown-sprint"].case("close_sprint", "plan", "sprint", "add_sprint", "bulk")
def a_closed_sprint_is_unknown(run):
    bulk = {"do": "bulk", "items": [1], "change": {"do": "plan", "sprint": "may"}}
    setup = [ADD_MAY, ADD_JUNE, CREATE, PLAN, DONE, END]
    commands = [PLAN, bulk, END, DROP, {**END, "sprint": "june", "into": "may"}, ADD_MAY, MAY]
    answers = run([*setup, *commands])[len(setup):]
    assert answers[:-1] == [UNKNOWN, {**UNKNOWN, "item": 1}, UNKNOWN, UNKNOWN, UNKNOWN, rejected("exists")]
    assert numbers(answers[-1]) == [1]


@STATEMENTS["unknown-sprint"].case("close_sprint")
def both_sprints_of_a_close_must_exist(run):
    wrong = [{**END, "sprint": "July"}, {**END, "into": "July"}, {**END, "into": "a" * 13}]
    answers = run([ADD_MAY, ADD_JUNE, *wrong, {**END, "sprint": " may ", "into": " june "}])
    assert answers[2:] == [UNKNOWN] * 3 + [OK]


@STATEMENTS["sprint-full"].case("close_sprint")
def moving_on_needs_room(run):
    june = {**ADD_JUNE, "capacity": 5}
    setup = [ADD_MAY, june, CREATE, CREATE, hours(1, 3), hours(2, 3), PLAN, PLAN_2]
    looks = [MAY, JUNE, JOURNAL]
    answers = run([*setup, *looks, END, *looks, PLAN, DROP])
    assert answers[-6] == rejected("sprint_full")
    assert answers[-5:-2] == answers[len(setup):len(setup) + 3]
    assert answers[-2:] == [OK, OK]


@STATEMENTS["sprint-full"].case("close_sprint", "reopen")
def a_closed_sprint_keeps_its_capacity(run):
    may = {**ADD_MAY, "capacity": 5}
    setup = [may, CREATE, CREATE, hours(1, 5), hours(2, 5), PLAN, DONE, PLAN_2, {"do": "close", "item": 2}, DROP]
    answers = run([*setup, REOPEN, {"do": "reopen", "item": 2}])
    assert answers[-2:] == [OK, rejected("sprint_full")]


@STATEMENTS["done-hours-count-nowhere"].case("close_sprint")
def done_hours_do_not_move(run):
    june = {**ADD_JUNE, "capacity": 0}
    assert run([ADD_MAY, june, CREATE, hours(1, 5), PLAN, DONE, END])[-1] == OK


@STATEMENTS["answer-shape"].case("close_sprint")
def close_sprint_answers_only_ok_or_an_error(run):
    assert run([END, ADD_MAY, ADD_JUNE, END]) == [UNKNOWN, OK, OK, OK]


@STATEMENTS["one-line-each"].case("close_sprint")
def close_sprint_gets_one_answer(run):
    assert [a["ok"] for a in run([DROP, ADD_MAY, DROP, MAY])] == [False, True, True, True]


@STATEMENTS["in-memory"].case("close_sprint")
def a_closed_sprint_is_forgotten(run):
    run([ADD_MAY, DROP])
    assert run([ADD_MAY, CREATE, PLAN])[-1] == OK


@STATEMENTS["refused-changes-nothing"].case("close_sprint")
def a_refused_close_leaves_the_sprint_open(run):
    setup = [ADD_MAY, CREATE, PLAN]
    looks = [MAY, SHOW, JOURNAL]
    answers = run([*setup, *looks, END, {**DROP, "into": "may"}, *looks, PLAN])
    assert answers[-4:-1] == answers[3:6] and answers[-1] == OK


@STATEMENTS["error-order"].case("close_sprint")
def close_sprint_checks_values_before_the_sprints(run):
    assert run([{**END, "into": "may"}, {**END, "into": 1}, END]) == [BAD, BAD, UNKNOWN]


@STATEMENTS["show-every-field"].case("close_sprint")
def show_follows_a_closed_sprint(run):
    assert run([ADD_MAY, ADD_JUNE, CREATE, PLAN, END, SHOW])[-1]["sprint"] == "june"


@STATEMENTS["journalled"].case("close_sprint")
def moved_items_are_journalled(run):
    answers = run([ADD_MAY, ADD_JUNE, CREATE, CREATE, PLAN, PLAN_2, DONE, END, JOURNAL, {**JOURNAL, "item": 2}])
    assert [entry["field"] for entry in answers[-2]["entries"]] == ["state", "sprint"]
    assert answers[-1]["entries"][0] == {"field": "sprint", "from": "may", "to": "june", "by": None}


@STATEMENTS["journal-by"].case("close_sprint")
def closing_a_sprint_names_its_giver(run):
    answers = run([ADD_MAY, CREATE, PLAN, {**DROP, "by": " ann "}, JOURNAL])
    assert answers[-1]["entries"][0]["by"] == "ann"


@STATEMENTS["protection"].case("close_sprint")
def only_members_close_a_sprint(run):
    setup = [{"do": "add_user", "user": "ann"}, {"do": "add_user", "user": "gus"},
             {"do": "set_role", "user": "gus", "role": "guest"}, ADD_MAY, {"do": "protect", "on": True}]
    answers = run([*setup, DROP, {**DROP, "by": "gus"}, {**DROP, "by": "ann"}])
    assert answers[len(setup):] == [rejected("not_allowed")] * 2 + [OK]


@STATEMENTS["archived-is-refused"].case("close_sprint")
def closing_a_sprint_leaves_archived_items_alone(run):
    setup = [ADD_MAY, ADD_JUNE, CREATE, PLAN, DONE, {"do": "archive", "item": 1}]
    answers = run([*setup, SHOW, END, SHOW])
    assert answers[-2] == OK and answers[-1] == answers[-3] and answers[-1]["sprint"] == "may"


@STATEMENTS["bulk-takes-item-commands"].case("close_sprint", "bulk")
def bulk_does_not_close_sprints(run):
    bulk = {"do": "bulk", "items": [1], "change": {"do": "close_sprint", "sprint": "may", "into": None}}
    assert run([ADD_MAY, CREATE, bulk])[-1] == BAD


for name, reason in {
        "unknown-item": "it names no item",
        "names": "it adds nothing",
        "first": "it changes something",
        "set-answers-before": "its name does not begin with set_",
        "percentages": "its answer has no percentage",
        "item-lists": "its answer has no list of items",
        "newest-first": "its answer has no list of things that happened",
        "label-form": "it carries no label",
        "unknown-user": "it names no user",
        "blocked": "it changes no state",
        "no-cycles": "it makes no item wait",
        "done-takes-no-blocker": "it gives no item a blocker",
        "no-part-cycles": "it sets no parent",
        "open-parts": "it changes no state to done",
        "reopen-over-open-parts": "it cannot leave a done item with a part that is not done",
        "archived-is-hidden": "its answer has no list of items, count or sum",
        "archived-counts-as-done": "it does not ask whether a blocker or part is done",
        "too-much-work": "it makes no item doing and gives no user a doing item",
}.items():
    STATEMENTS[name].exempt_command("close_sprint", reason)
