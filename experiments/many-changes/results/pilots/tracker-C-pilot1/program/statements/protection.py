"""Roles of users and protection against changes by those who may not make them."""

from kit import standing, statement

CREATE = {"do": "create", "title": "Paint the door"}
SHOW = {"do": "show", "item": 1}
JOURNAL = {"do": "journal", "item": 1}
ADD_ANN = {"do": "add_user", "user": "ann"}
ADD_GUS = {"do": "add_user", "user": "gus"}
OK = {"ok": True}
BAD = {"ok": False, "error": "bad_value"}
UNKNOWN_USER = {"ok": False, "error": "unknown_user"}
NOT_ALLOWED = {"ok": False, "error": "not_allowed"}


def role(value, user="gus"):
    return {"do": "set_role", "user": user, "role": value}


def protect(on):
    return {"do": "protect", "on": on}


# ann is a member, gus a guest, and protection is on.
PROTECTED = [ADD_ANN, ADD_GUS, role("guest"), protect(True)]


def by(name, command):
    return {**command, "by": name}


def refused_unless_member(run, setup, commands):
    """With protection on, each command is refused to a guest, to nobody and to a stranger; a member may give it."""
    for command in commands:
        others = [command, by("gus", command), by("zed", command), by(None, command)]
        answers = run([*setup, *PROTECTED, *others, by("ann", command)])[len(setup) + len(PROTECTED):]
        assert answers[:-1] == [NOT_ALLOWED] * len(others)
        assert answers[-1]["ok"] is True


roles = statement(
    "set_role",
    "Each user has a role, `guest` or `member`; a new user is a `member`. `set_role` with `user` (read by "
    "`user_name_value`) and `role` gives that user the role, also the one they already have, and answers nothing more. A "
    "`role` other than exactly the string `guest` or `member`, or a missing one, is refused with `bad_value`; a name "
    "without a user with `unknown_user`.",
)


@roles.case()
def a_new_user_is_a_member_and_roles_change(run):
    make = by("gus", {"do": "edit", "item": 1, "title": "x"})
    answers = run([CREATE, ADD_ANN, ADD_GUS, protect(True), make, by("ann", role("guest")), make,
                   by("ann", role("guest")), by("ann", role("member")), make])
    assert answers[4:] == [OK, OK, NOT_ALLOWED, OK, OK, OK]


@roles.case()
def other_roles_are_bad_and_unknown_users_unknown(run):
    bad = [role(v) for v in ("admin", "Guest", " guest", "", None, 1, ["guest"], {})]
    answers = run([ADD_GUS, *bad, {"do": "set_role", "user": "gus"}, role("x", "zed"), role("guest", "zed")])
    assert answers[1:-1] == [BAD] * (len(bad) + 2)
    assert answers[-1] == UNKNOWN_USER


switching = statement(
    "protect",
    "Protection is on or off, off at the start. `protect` with `on`, `true` or `false`, switches it on or off, also when "
    "it already is, and answers nothing more. Any other value, or a missing `on`, is refused with `bad_value`. While "
    "protection is on, `protect` itself needs a member like every command that changes something.",
)


@switching.case()
def is_off_at_first_and_switches(run):
    answers = run([CREATE, ADD_ANN, protect(False), protect(True), CREATE, by("ann", protect(True)),
                   by("ann", protect(False)), CREATE])
    assert answers[2:4] == [OK, OK]
    assert answers[4] == NOT_ALLOWED
    assert answers[5:] == [OK, OK, {"ok": True, "item": 2}]


@switching.case()
def other_values_are_bad(run):
    bad = [protect(v) for v in (1, 0, "true", None, [], {})] + [{"do": "protect"}]
    answers = run([*bad, CREATE])
    assert answers[:-1] == [BAD] * len(bad)
    assert answers[-1]["ok"] is True


guarded = standing(
    "protected_commands_need_a_member",
    "Every command can carry `by`, the name of the user who gives it. While protection is on, every command that is not "
    "only for reading, also one added later, must have a `by` that names a user with the role `member`; otherwise it is "
    "refused with `not_allowed`, before anything else about it is checked but `unknown_command`. The one exception is "
    "`create`, which a `guest` may give too (but not nobody). The commands only for reading are `show`, `list`, "
    "`search`, `journal` and `load`. `by` names a user when it is a string that, after `str.strip`, is that user's name; "
    "every other value and a missing `by` name nobody. While protection is off `by` is not checked at all. Design: "
    "`execute` in `commands.py` checks this for every command not in `READING`.",
)


@guarded.case("start", "close", "reopen", "set_priority", "edit", "add_label", "remove_label", "set_estimate", "assign",
              "set_parent", "block", "unblock", "archive", "unarchive")
def changes_of_items_need_a_member(run):
    def on(do, **fields):
        return {"do": do, "item": 1, **fields}

    items = [CREATE, CREATE]
    refused_unless_member(run, items, [
        on("start"), on("close"), on("set_priority", priority=1), on("edit", title="x"), on("add_label", label="a"),
        on("remove_label", label="a"), on("set_estimate", hours=1), on("assign", user=None),
        on("set_parent", parent=2), on("block", blocker=2), on("unblock", blocker=2),
    ])
    done = [*items, on("close")]
    refused_unless_member(run, done, [on("reopen"), on("archive")])
    refused_unless_member(run, [*done, on("archive")], [on("unarchive")])


@guarded.case("add_user", "set_role", "protect")
def changes_of_users_and_protection_need_a_member(run):
    refused_unless_member(run, [], [{"do": "add_user", "user": "bob"}, role("member"), protect(False)])


@guarded.case("create")
def guests_may_create(run):
    commands = [CREATE, by("zed", CREATE), by(1, CREATE), by("gus", CREATE), by("ann", CREATE)]
    answers = run([*PROTECTED, *commands])[len(PROTECTED):]
    assert answers == [NOT_ALLOWED] * 3 + [{"ok": True, "item": 1}, {"ok": True, "item": 2}]


@guarded.case("show", "list", "search", "journal", "load")
def anyone_may_read(run):
    reads = [SHOW, {"do": "list"}, {"do": "search"}, JOURNAL, {"do": "load", "user": "ann"}]
    commands = [c for read in reads for c in (read, by("gus", read), by("zed", read))]
    answers = run([CREATE, *PROTECTED, *commands])[1 + len(PROTECTED):]
    assert [a["ok"] for a in answers] == [True] * len(commands)


@guarded.case("edit", "create")
def the_name_is_trimmed_and_other_values_name_nobody(run):
    edit = {"do": "edit", "item": 1, "title": "x"}
    others = ["Ann", "", " ", 1, True, ["ann"], {}]
    answers = run([CREATE, *PROTECTED, by(" ann\n", edit), *(by(v, edit) for v in others)])[1 + len(PROTECTED):]
    assert answers == [OK] + [NOT_ALLOWED] * len(others)


@guarded.case("create", "edit", "set_role", "protect")
def not_allowed_comes_first_and_changes_nothing(run):
    bad = [{"do": "create", "title": ""}, {"do": "create", "title": "x", "parent": 9},
           {"do": "edit", "item": 9, "title": ""}, role("x", "zed"), protect("x")]
    answers = run([CREATE, *PROTECTED, SHOW, *bad[2:], by("gus", bad[2]), by("gus", bad[3]), SHOW, by("ann", CREATE)])
    answers = answers[1 + len(PROTECTED):]
    assert answers[1:-2] == [NOT_ALLOWED] * 5
    assert answers[-2] == answers[0]
    assert answers[-1] == {"ok": True, "item": 2}
    assert run([*PROTECTED, *bad[:2], {"do": "destroy"}])[len(PROTECTED):] == [
        NOT_ALLOWED, NOT_ALLOWED, {"ok": False, "error": "unknown_command"}]


@guarded.case("add_user", "start")
def while_off_by_is_not_checked(run):
    commands = [by("zed", ADD_ANN), by(5, CREATE), by([], {"do": "start", "item": 1})]
    assert [a["ok"] for a in run(commands)] == [True] * 3


giver = standing(
    "journal_names_the_giver",
    "Each journal entry has the field `by`: the value of `by` of the command that caused it, exactly as the command "
    "carried it (not trimmed, and whatever it is while protection is off), or `null` when it had none. This holds for "
    "every change, also those the command brings about in other items, and for commands added later. Design: `execute` "
    "hands `by` to `Items.record_changes`.",
)


def givers(run, setup, command, items=(1,)):
    """The `by` of the entries that the command, given by " ann ", adds to the journals of the items."""
    looks = [{"do": "journal", "item": n} for n in items]
    answers = run([*setup, *looks, by(" ann ", command), *looks])
    old, new = answers[len(setup):len(setup) + len(items)], answers[-len(items):]
    return [[e["by"] for e in after["entries"][len(before["entries"]):]] for before, after in zip(old, new)]


@giver.case("start", "close", "set_priority", "edit", "add_label", "set_estimate", "assign", "set_parent", "block")
def changes_name_who_gave_the_command(run):
    def on(do, **fields):
        return {"do": do, "item": 1, **fields}

    for command in (on("start"), on("close"), on("set_priority", priority=1), on("edit", title="x"),
                    on("add_label", label="a"), on("set_estimate", hours=1), on("assign", user="ann"),
                    on("set_parent", parent=2), on("block", blocker=2)):
        assert givers(run, [CREATE, CREATE, ADD_ANN], command) == [[" ann "]]


@giver.case("reopen", "remove_label", "unblock", "archive", "unarchive")
def undoing_and_archiving_name_who_gave_the_command(run):
    def on(do, **fields):
        return {"do": do, "item": 1, **fields}

    done = [CREATE, CREATE, on("add_label", label="a"), on("block", blocker=2), {"do": "close", "item": 2}, on("close")]
    for command in (on("reopen"), on("remove_label", label="a"), on("unblock", blocker=2), on("archive")):
        assert givers(run, done, command) == [[" ann "]]
    assert givers(run, [*done, on("archive")], on("unarchive")) == [[" ann "]]


@giver.case("create")
def what_a_command_changes_elsewhere_names_its_giver(run):
    setup = [CREATE, {"do": "close", "item": 1}]
    assert givers(run, setup, {**CREATE, "parent": 1}) == [[" ann "]]


@giver.case("create", "edit")
def without_by_it_is_null_and_any_value_is_kept(run):
    edit = {"do": "edit", "item": 1}
    commands = [{**edit, "title": "a"}, by(None, {**edit, "title": "b"}), by(5, {**edit, "title": "c"}),
                by("zed", {**edit, "title": "d"})]
    answers = run([CREATE, *commands, JOURNAL])
    assert [e["by"] for e in answers[-1]["entries"]] == [None, None, 5, "zed"]


for command in ("show", "list", "search", "journal", "load"):
    giver.exempt_command(command, "it only reads, so it causes no entry")
for command in ("add_user", "set_role", "protect"):
    giver.exempt_command(command, "it changes no item")
