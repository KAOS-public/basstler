"""Roles, protection and who gave a command."""

from kit import standing, statement

ADD_ANN = {"do": "add_user", "user": "ann"}
ADD_GUS = {"do": "add_user", "user": "gus"}
GUEST = {"do": "set_role", "user": "gus", "role": "guest"}
ON = {"do": "protect", "on": True}
OFF = {"do": "protect", "on": False}
CREATE = {"do": "create", "title": "a"}
SHOW = {"do": "show", "item": 1}
JOURNAL = {"do": "journal", "item": 1}
SETUP = [ADD_ANN, ADD_GUS, GUEST, CREATE, CREATE, ON]
OK = {"ok": True}
BAD = {"ok": False, "error": "bad_value"}
NOT_ALLOWED = {"ok": False, "error": "not_allowed"}
NO_USER = {"ok": False, "error": "unknown_user"}

# Every command that changes something, except `create` and `merge` (they have cases of their own), in an order in which a member gets each one accepted.
CHANGING = [
    {"do": "edit", "item": 1, "title": "b"},
    {"do": "add_label", "item": 1, "label": "x"},
    {"do": "remove_label", "item": 1, "label": "x"},
    {"do": "set_priority", "item": 1, "priority": 1},
    {"do": "set_estimate", "item": 1, "hours": 2},
    {"do": "set_parent", "item": 2, "parent": None},
    {"do": "add_user", "user": "bob"},
    {"do": "set_role", "user": "bob", "role": "guest"},
    {"do": "set_limit", "user": "bob", "limit": 1},
    {"do": "assign", "item": 1, "user": "ann"},
    {"do": "block", "item": 1, "blocker": 2},
    {"do": "unblock", "item": 1, "blocker": 2},
    {"do": "start", "item": 1},
    {"do": "close", "item": 1},
    {"do": "reopen", "item": 1},
    {"do": "close", "item": 1},
    {"do": "archive", "item": 1},
    {"do": "unarchive", "item": 1},
    {"do": "protect", "on": True},
]
CHANGING_NAMES = tuple(sorted({command["do"] for command in CHANGING}))
READING = [SHOW, JOURNAL, {"do": "list"}, {"do": "search"}, {"do": "load", "user": "ann"}]


def by(giver, commands):
    return [{**command, "by": giver} for command in commands]


roles = statement(
    "set-role",
    "Every user has a role, `guest` or `member`; a new user is a `member`. `set_role` with `user`, the name of an "
    "existing user (see `unknown-user`), and `role` sets it and answers with `before`, the role until then. `role` must "
    "be exactly the string `guest` or `member`; anything else, also a missing `role` or null, is refused with "
    "`bad_value`. Both values are checked before the user is looked up. A user can change their own role, and the last "
    "`member` can be made a guest. The role matters only for `protection`.")


@roles.case()
def a_new_user_is_a_member(run):
    member = {**GUEST, "role": "member"}
    answers = run([ADD_GUS, GUEST, GUEST, member, member])
    assert [a["before"] for a in answers[1:]] == ["member", "guest", "guest", "member"]


@roles.case()
def other_roles_and_users_are_refused(run):
    values = ("admin", "", "Guest", " member", None, 1, True, ["guest"], {})
    commands = [{**GUEST, "role": value} for value in values]
    commands += [{"do": "set_role", "user": "gus"}, {"do": "set_role", "role": "guest"}, {**GUEST, "user": None},
                 {**GUEST, "user": "bob", "role": "admin"}]
    assert run([ADD_GUS, *commands])[1:] == [BAD] * len(commands)
    assert run([GUEST]) == [NO_USER]


protect = statement(
    "protect",
    "`protect` with `on`, a JSON boolean, switches protection on (true) or off (false) and answers with no further "
    "field; switching to what it already is, is accepted. Anything else, also a missing `on`, 0, 1 or \"true\", is "
    "refused with `bad_value`. At the start protection is off. See `protection`.")


@protect.case()
def it_is_off_at_the_start_and_can_be_switched(run):
    answers = run([CREATE, ADD_ANN, ON, *by("ann", [ON]), CREATE, *by("ann", [OFF]), CREATE])
    assert answers[2:4] == [OK] * 2 and answers[4] == NOT_ALLOWED
    assert answers[5] == OK and answers[6] == {"ok": True, "item": 2}


@protect.case()
def only_booleans_switch(run):
    commands = [{"do": "protect", "on": value} for value in (0, 1, "true", None, [True])] + [{"do": "protect"}]
    assert run([*commands, CREATE]) == [BAD] * len(commands) + [{"ok": True, "item": 1}]


protection = standing(
    "protection",
    'Every command can carry `by`, the name of the user who gives it. While protection is on (see `protect`), '
    'every command that is not only for reading, also those added later, must have a `by` that names a user with '
    'the role `member`; otherwise it is refused with `not_allowed`, which stands in the error order directly after '
    '`unknown_command`. The exceptions are `create`, `watch` and `unwatch`, which guests may use too (their `by` '
    'must still name a user). '
    "A name in `by` is read like other users' names: white space around it is dropped, and upper and lower case "
    'differ. A missing `by`, null, a value that is not a string or a name that no user has is `not_allowed`, never '
    '`bad_value` or `unknown_user`. The commands that only read are `show`, `list`, `search`, `journal`, `load`, '
    '`sprint` and `inbox`; they need no `by` and pay no attention to it. While protection is off, `by` refuses nothing, '
    'whatever it is. In the program `check_allowed` in protection.py does this before the command runs.')


@protection.case(*CHANGING_NAMES)
def only_members_change_something(run):
    for giver in (None, "gus", "bob", "Ann", "", 1, ["ann"]):
        answers = run([*SETUP, *by(giver, CHANGING)])
        assert answers[len(SETUP):] == [NOT_ALLOWED] * len(CHANGING), giver
    without = run([*SETUP, *CHANGING])
    assert without[len(SETUP):] == [NOT_ALLOWED] * len(CHANGING)
    accepted = run([*SETUP, *by(" ann ", CHANGING)])
    assert all(answer["ok"] for answer in accepted), accepted


@protection.case("create")
def guests_may_create(run):
    commands = [*by("gus", [CREATE]), *by("ann", [CREATE]), CREATE, *by(None, [CREATE]), *by("bob", [CREATE])]
    answers = run([*SETUP, *commands])[len(SETUP):]
    assert answers == [{"ok": True, "item": 3}, {"ok": True, "item": 4}] + [NOT_ALLOWED] * 3


@protection.case("show", "journal", "list", "search", "load")
def everybody_may_read(run):
    for giver in (None, "gus", "bob", 1):
        answers = run([*SETUP, *by(giver, READING)])
        assert all(answer["ok"] for answer in answers[len(SETUP):]), giver
    assert all(answer["ok"] for answer in run([*SETUP, *READING])[len(SETUP):])


@protection.case("close", "protect", "set_role")
def nothing_is_refused_while_it_is_off(run):
    answers = run([ADD_GUS, GUEST, CREATE, ON, OFF])
    assert answers[-1] == NOT_ALLOWED
    answers = run([CREATE, *by(["x"], [{"do": "close", "item": 1}]), *by("nobody", [OFF])])
    assert answers[1:] == [OK] * 2


@protection.case("set_role")
def the_role_of_the_moment_counts(run):
    edit = {"do": "edit", "item": 1, "title": "b"}
    answers = run([*SETUP, *by("ann", [{**GUEST, "role": "member"}]), *by("gus", [edit, GUEST, edit])])
    assert [a["ok"] for a in answers[len(SETUP):]] == [True, True, True, False]


@protection.case("edit", "set_role", "protect", "close")
def not_allowed_comes_before_every_other_error(run):
    commands = [{"do": "edit", "item": 9, "title": ""}, {"do": "set_role", "user": "bob", "role": "x"},
                {"do": "protect"}, {"do": "close", "item": 9}]
    assert run([*SETUP, *commands])[len(SETUP):] == [NOT_ALLOWED] * 4
    unknown = run([*SETUP, {"do": "fly"}])[-1]
    assert unknown == {"ok": False, "error": "unknown_command"}


journal_by = standing(
    "journal-by",
    "Each entry of a journal has `by`: the `by` of the command that caused it, or null when that command had none "
    "(or had null). This also holds for what a command changes on other items, such as reopening them. White space "
    "around a name is dropped. While protection is off, `by` need not name a user, and what it carries is written as "
    "it is.")


def givers(run, commands, item=1):
    """The `by` of every entry of an item's journal, the newest first."""
    return [entry["by"] for entry in run([*commands, {**JOURNAL, "item": item}])[-1]["entries"]]


@journal_by.case(*(name for name in CHANGING_NAMES if name not in ("add_user", "set_role", "set_limit", "protect")))
def every_entry_names_its_giver(run):
    commands = [command for command in CHANGING if command["do"] not in ("set_parent", "protect")]
    entries = givers(run, [*SETUP, *by(" ann ", commands)])
    assert entries and set(entries) == {"ann"}
    moved = [*SETUP, *by("ann", [{"do": "set_parent", "item": 2, "parent": 1}])]
    assert givers(run, moved, 2) == ["ann"]


@journal_by.case("close", "create")
def without_by_it_is_null_and_each_entry_keeps_its_own(run):
    close = {"do": "close", "item": 1}
    reopening = {**CREATE, "parent": 1, "by": "gus"}
    assert givers(run, [CREATE, close, reopening]) == ["gus", None]
    assert givers(run, [CREATE, {**close, "by": None}]) == [None]


@journal_by.case("close", "reopen")
def while_protection_is_off_anything_is_written(run):
    close, reopen = {"do": "close", "item": 1}, {"do": "reopen", "item": 1}
    assert givers(run, [CREATE, {**close, "by": " nobody "}, {**reopen, "by": 7}]) == [7, "nobody"]


for name in ("show", "list", "search", "journal", "load"):
    journal_by.exempt_command(name, "it only reads, so it causes no entry")
for name in ("add_user", "set_role", "set_limit", "protect"):
    journal_by.exempt_command(name, "it changes no item, so it causes no entry")


MERGE = {"do": "merge", "item": 1, "into": 2}


@protection.case("merge")
def only_members_merge(run):
    for giver in (None, "gus", "bob", 1):
        assert run([*SETUP, *by(giver, [MERGE])])[-1] == NOT_ALLOWED, giver
    assert run([*SETUP, *by(" ann ", [MERGE])])[-1] == OK


@journal_by.case("merge")
def a_merge_names_its_giver_on_every_item(run):
    setup = [CREATE, CREATE, CREATE, {"do": "block", "item": 3, "blocker": 1}]
    merged = [*setup, *by(" ann ", [MERGE])]
    assert givers(run, merged) == ["ann"]
    assert givers(run, merged, 3) == ["ann", None]


def bulk_of(numbers, do, **fields):
    return {"do": "bulk", "items": numbers, "change": {"do": do, **fields}}


@protection.case("bulk")
def only_members_give_a_bulk(run):
    for giver in (None, "gus", "bob", 1):
        inside = bulk_of([1, 2], "close", by="ann")
        assert run([*SETUP, *by(giver, [inside])])[-1] == NOT_ALLOWED, giver
    assert run([*SETUP, *by(" ann ", [bulk_of([1, 2], "close", by="gus")])])[-1] == OK


@journal_by.case("bulk")
def the_by_of_the_bulk_counts_for_all(run):
    commands = [CREATE, CREATE, *by(" ann ", [bulk_of([1, 2], "close", by="gus")]), bulk_of([1], "reopen", by="gus"), JOURNAL,
                {**JOURNAL, "item": 2}]
    first, second = run(commands)[-2:]
    assert [e["by"] for e in first["entries"]] == [None, "ann"]
    assert [e["by"] for e in second["entries"]] == ["ann"]


ADD_MAY = {"do": "add_sprint", "sprint": "may", "capacity": 40}
PLAN = {"do": "plan", "item": 1, "sprint": "may"}
MAY = {"do": "sprint", "sprint": "may"}


@protection.case("add_sprint", "plan", "sprint")
def only_members_add_and_plan_sprints(run):
    for giver in (None, "gus", "bob", 1):
        answers = run([*SETUP, *by(giver, [ADD_MAY, PLAN])])
        assert answers[len(SETUP):] == [NOT_ALLOWED] * 2, giver
    answers = run([*SETUP, *by(" ann ", [ADD_MAY, PLAN]), MAY, *by("gus", [MAY])])[len(SETUP):]
    assert [answer["ok"] for answer in answers] == [True] * 4


@journal_by.case("plan")
def a_plan_names_its_giver(run):
    assert givers(run, [ADD_MAY, CREATE, *by(" ann ", [PLAN])]) == ["ann"]


journal_by.exempt_command("add_sprint", "it changes no item, so it causes no entry")
journal_by.exempt_command("sprint", "it only reads, so it causes no entry")
