from kit import standing, statement

ANN = {"do": "add_user", "user": "ann"}
GUS = {"do": "add_user", "user": "gus"}
GUEST = {"do": "set_role", "user": "gus", "role": "guest"}
ON = {"do": "protect", "on": True}
CREATE = {"do": "create", "title": "a"}
NOT_ALLOWED = {"ok": False, "error": "not_allowed"}
# `ann` is a member, `gus` a guest, items 1 and 2 exist, 3 is done and 4 is archived; then protection is on.
SETUP = [ANN, GUS, GUEST, CREATE, CREATE, CREATE, CREATE, {"do": "close", "item": 3}, {"do": "close", "item": 4},
         {"do": "archive", "item": 4}, ON]


def refused_for_all_but_members(run, *commands):
    """Each command is refused without a member in `by` and accepted, in this order, with one."""
    others = [{}, {"by": "gus"}, {"by": "bob"}, {"by": "Ann"}, {"by": None}, {"by": 1}, {"by": ""}]
    refused = [{**command, **other} for command in commands for other in others]
    assert run([*SETUP, *refused])[len(SETUP):] == [NOT_ALLOWED] * len(refused)
    answers = run([*SETUP, *[{**command, "by": " ann\t"} for command in commands]])
    assert all(answer["ok"] for answer in answers[len(SETUP):])


roles = statement(
    "roles",
    "Every user has a role, `guest` or `member`; a new user is a `member`. `set_role` with `user` (see `unknown_user`; "
    "`null` is refused with `bad_value`) and `role` gives the user that role and answers with `before`, the role the "
    "user had. A `role` that is missing or is not exactly the string `guest` or `member` is refused with `bad_value`. "
    "A role matters only while protection is on (see `protected`).")


@roles.case()
def a_new_user_is_a_member_until_told_otherwise(run):
    role = {"do": "set_role", "user": " ann "}
    answers = run([ANN, {**role, "role": "member"}, {**role, "role": "guest"}, {**role, "role": "guest"},
                   {**role, "role": "member"}])
    assert [a["before"] for a in answers[1:]] == ["member", "member", "guest", "guest"]


@roles.case()
def other_roles_are_refused(run):
    values = ["admin", "Guest", " member", "", None, 1, True, ["guest"], {}]
    given = [{"do": "set_role", "user": "ann", "role": value} for value in values]
    answers = run([ANN, *given, {"do": "set_role", "user": "ann"}])
    assert answers[1:] == [{"ok": False, "error": "bad_value"}] * (len(values) + 1)


protection_switch = statement(
    "protection_switch",
    "`protect` with `on` switches protection on (`true`) or off (`false`) and answers only `ok`; switching to what it "
    "already is is accepted. At each start protection is off. An `on` that is missing or is not a JSON boolean is "
    "refused with `bad_value`. While protection is on, `protect` is itself protected (see `protected`).")


@protection_switch.case()
def protection_is_switched_on_and_off(run):
    off = {"do": "protect", "on": False, "by": "ann"}
    answers = run([CREATE, ANN, ON, CREATE, {**ON, "by": "ann"}, {**off, "by": "bob"}, off, CREATE, off])
    assert [a.get("error") for a in answers] == [None, None, None, "not_allowed", None, "not_allowed", None, None, None]


@protection_switch.case()
def other_values_of_on_are_refused(run):
    values = [1, 0, "true", None, [True]]
    answers = run([*[{"do": "protect", "on": value} for value in values], {"do": "protect"}, CREATE])
    assert answers[:-1] == [{"ok": False, "error": "bad_value"}] * (len(values) + 1)
    assert answers[-1]["ok"] is True


protected = standing(
    "protected",
    "While protection is on, every command that is not only for reading, also those added later, needs a `by` that "
    "names (white space around it dropped, upper and lower case differ) a user with the role `member`; a missing `by`, "
    "one of any other value or one naming a guest or no user is refused with `not_allowed`, before any other error but "
    "`unknown_command`. The exceptions are `create`, `watch` and `unwatch`, which need a `by` naming a user of either role. The commands "
    "only for reading (`show`, `load`, `list`, `search`, `journal`, `sprint`, `inbox`) are never refused with `not_allowed`.")


@protected.case("create")
def guests_create_too(run):
    answers = run([*SETUP, CREATE, {**CREATE, "by": "bob"}, {**CREATE, "by": None}, {"do": "create", "title": " "},
                   {**CREATE, "by": "gus"}, {**CREATE, "by": "ann"}])
    assert [a.get("error") for a in answers[len(SETUP):]] == ["not_allowed"] * 4 + [None, None]


@protected.case("start", "close", "reopen", "set_priority", "set_estimate", "edit", "add_label", "remove_label")
def only_members_change_items(run):
    one = {"item": 1}
    refused_for_all_but_members(
        run, {"do": "start", **one}, {"do": "close", **one}, {"do": "reopen", **one},
        {"do": "set_priority", **one, "priority": 1}, {"do": "set_estimate", **one, "hours": 1},
        {"do": "edit", **one, "title": "b"}, {"do": "add_label", **one, "label": "c"},
        {"do": "remove_label", **one, "label": "c"})


@protected.case("add_user", "set_role", "protect", "assign", "block", "unblock", "set_parent", "archive", "unarchive")
def only_members_change_everything_else(run):
    refused_for_all_but_members(
        run, {"do": "add_user", "user": "cy"}, {"do": "set_role", "user": "cy", "role": "guest"},
        {"do": "assign", "item": 1, "user": "cy"}, {"do": "block", "item": 1, "blocker": 2},
        {"do": "unblock", "item": 1, "blocker": 2}, {"do": "set_parent", "item": 2, "parent": 1},
        {"do": "archive", "item": 3}, {"do": "unarchive", "item": 3}, {"do": "protect", "on": False})


@protected.case("show", "load", "list", "search", "journal")
def anyone_reads(run):
    reading = [{"do": "show", "item": 1}, {"do": "load", "user": "ann"}, {"do": "list"}, {"do": "search"},
               {"do": "journal", "item": 1}]
    given = [{**command, **by} for command in reading for by in ({}, {"by": "gus"}, {"by": "ann"})]
    assert all(a["ok"] for a in run([*SETUP, *given]))


@protected.case("set_role")
def a_member_made_a_guest_is_no_longer_allowed(run):
    demote = {"do": "set_role", "user": "ann", "role": "guest", "by": "ann"}
    answers = run([ANN, ON, demote, demote])
    assert answers[-2:] == [{"ok": True, "before": "member"}, NOT_ALLOWED]


by_field = standing(
    "by_field",
    "Every command, also those added later, can carry `by`, the name of the user who gives it. It is a reference to a "
    "user as in `unknown_user`, whether protection is on or off: `null` or any value that is not a string with something "
    "left after trimming is refused with `bad_value`, and a name no user has with `unknown_user` (where `protected` "
    "applies, `not_allowed` comes first). Without `by` a command is accepted while protection is off. In `block` and "
    "`unblock` the item that blocks is named by `blocker`; `by` is the user there too.")


def checks_by(run, *commands):
    """While protection is off, each command refuses a bad or unknown `by`."""
    values = [(None, "bad_value"), (1, "bad_value"), (" ", "bad_value"), ("bob", "unknown_user"),
              ("Ann", "unknown_user")]
    setup = [ANN, CREATE, CREATE]
    for command in commands:
        answers = run([*setup, *[{**command, "by": value} for value, _ in values]])
        assert [a.get("error") for a in answers[len(setup):]] == [error for _, error in values], command


@by_field.case("show", "load", "list", "search", "journal")
def reading_commands_check_by(run):
    checks_by(run, {"do": "show", "item": 1}, {"do": "load", "user": "ann"}, {"do": "list"}, {"do": "search"},
              {"do": "journal", "item": 1})


@by_field.case("create", "start", "close", "set_priority", "set_estimate", "edit", "add_label", "remove_label")
def commands_on_items_check_by(run):
    one = {"item": 1}
    checks_by(run, CREATE, {"do": "start", **one}, {"do": "close", **one}, {"do": "set_priority", **one, "priority": 1},
              {"do": "set_estimate", **one, "hours": 1}, {"do": "edit", **one, "title": "b"},
              {"do": "add_label", **one, "label": "c"}, {"do": "remove_label", **one, "label": "c"})


@by_field.case("add_user", "set_role", "protect", "assign", "block", "unblock", "set_parent")
def the_other_commands_check_by(run):
    checks_by(run, {"do": "add_user", "user": "cy"}, {"do": "set_role", "user": "ann", "role": "guest"}, ON,
              {"do": "assign", "item": 1, "user": "ann"}, {"do": "block", "item": 1, "blocker": 2},
              {"do": "unblock", "item": 1, "blocker": 2}, {"do": "set_parent", "item": 2, "parent": 1})


@by_field.case("reopen", "archive", "unarchive")
def reopening_and_archiving_check_by(run):
    close = {"do": "close", "item": 1}
    archive = {"do": "archive", "item": 1}
    answers = run([CREATE, close, {"do": "reopen", "item": 1, "by": "bob"}, {**archive, "by": "bob"}, archive,
                   {"do": "unarchive", "item": 1, "by": "bob"}, {"do": "show", "item": 1}])
    assert [a.get("error") for a in answers[2:6]] == ["unknown_user", "unknown_user", None, "unknown_user"]
    assert (answers[-1]["state"], answers[-1]["archived"]) == ("done", True)


journal_by = standing(
    "journal_by",
    "Every journal entry has the field `by`: the name (trimmed) in the `by` of the command that caused it, also when it "
    "changed the item only indirectly (as by `done_parts`), or `null` when that command had none. This holds for every "
    "command that changes an item, also those added later.")


def last_entries(run, command, item=1, before=()):
    """The `by` of every entry that `command`, given by `ann`, writes in the journal of the item."""
    look = {"do": "journal", "item": item}
    answers = run([ANN, CREATE, CREATE, *before, look, {**command, "by": " ann "}, look])
    old, new = answers[-3]["entries"], answers[-1]["entries"]
    assert len(new) > len(old), command
    return {entry["by"] for entry in new[:len(new) - len(old)]}


@journal_by.case("start", "close", "set_priority", "set_estimate", "edit", "add_label", "assign", "block",
                 "set_parent")
def changes_name_who_made_them(run):
    one = {"item": 1}
    for command in ({"do": "start", **one}, {"do": "close", **one}, {"do": "set_priority", **one, "priority": 1},
                    {"do": "set_estimate", **one, "hours": 1}, {"do": "edit", **one, "title": "b"},
                    {"do": "add_label", **one, "label": "c"}, {"do": "assign", **one, "user": "ann"},
                    {"do": "block", **one, "blocker": 2}, {"do": "set_parent", **one, "parent": 2}):
        assert last_entries(run, command) == {"ann"}, command


@journal_by.case("reopen", "remove_label", "unblock", "archive", "unarchive")
def undoing_changes_names_who_did_it(run):
    close = {"do": "close", "item": 1}
    for command, before in (
            ({"do": "reopen", "item": 1}, [close]),
            ({"do": "remove_label", "item": 1, "label": "c"}, [{"do": "add_label", "item": 1, "label": "c"}]),
            ({"do": "unblock", "item": 1, "blocker": 2}, [{"do": "block", "item": 1, "blocker": 2}]),
            ({"do": "archive", "item": 1}, [close]),
            ({"do": "unarchive", "item": 1}, [close, {"do": "archive", "item": 1}])):
        assert last_entries(run, command, before=before) == {"ann"}, command


@journal_by.case("create")
def an_item_opened_by_a_new_part_names_who_created_it(run):
    command = {"do": "create", "title": "a", "parent": 1}
    assert last_entries(run, command, before=[{"do": "close", "item": 1}]) == {"ann"}


@journal_by.case("journal")
def each_entry_keeps_its_own_by(run):
    answers = run([ANN, CREATE, {"do": "start", "item": 1}, {"do": "close", "item": 1, "by": "ann"},
                   {"do": "journal", "item": 1, "by": "ann"}])
    assert [entry["by"] for entry in answers[-1]["entries"]] == ["ann", None]


for name in ("show", "load", "list", "search"):
    journal_by.exempt_command(name, "it changes no item")
for name in ("add_user", "set_role", "protect"):
    journal_by.exempt_command(name, "it changes no item")

journal_by.exempt_command("set_limit", "it changes no item")


@protected.case("set_limit")
def only_members_set_limits(run):
    refused_for_all_but_members(run, {"do": "set_limit", "user": "ann", "limit": 1})


@by_field.case("set_limit")
def setting_a_limit_checks_by(run):
    checks_by(run, {"do": "set_limit", "user": "ann", "limit": 1})


@protected.case("merge")
def only_members_merge(run):
    refused_for_all_but_members(run, {"do": "merge", "item": 1, "into": 2})


@by_field.case("merge")
def merging_checks_by(run):
    checks_by(run, {"do": "merge", "item": 1, "into": 2})


@journal_by.case("merge")
def a_merge_names_who_did_it(run):
    command = {"do": "merge", "item": 1, "into": 2}
    assert last_entries(run, command) == {"ann"}



def bulk(items, name, **fields):
    return {"do": "bulk", "items": items, "change": {"do": name, **fields}}


@protected.case("bulk")
def only_members_give_commands_in_bulk(run):
    refused_for_all_but_members(run, bulk([1, 2], "set_priority", priority=1))


@by_field.case("bulk")
def bulk_checks_by(run):
    checks_by(run, bulk([1], "close"))


@journal_by.case("bulk")
def a_bulk_names_who_gave_it_for_every_item(run):
    for item in (1, 2):
        assert last_entries(run, bulk([1, 2], "close"), item=item) == {"ann"}
