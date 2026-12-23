from kit import standing

OPEN = {"do": "open", "account": "ann"}

given = standing(
    "given_names",
    "Wherever a command gives a name to something or someone, blanks (all white space) around the name are dropped, "
    "and a name that is then empty or longer than 12 characters is refused with `bad_name`.",
)


@given.case("open")
def opened_names_are_trimmed_and_limited(run):
    got = run([{"do": "open", "account": " \tann \n"}, {"do": "balance", "account": "ann"}, OPEN,
               {"do": "open", "account": ""}, {"do": "open", "account": "   "},
               {"do": "open", "account": "a" * 13}, {"do": "open", "account": " " + "ä" * 12 + " "},
               {"do": "open", "account": "mary ann"}])
    assert [a.get("error") for a in got] == [None, None, "exists", "bad_name", "bad_name", "bad_name", None, None]


given.exempt_command("audit", "it gives no name")
given.exempt_command("set_fee", "it gives no name: its `kind` is one of two fixed words")
given.exempt_command("deposit", "it only looks up an account")
given.exempt_command("withdraw", "it only looks up an account")
given.exempt_command("balance", "it only looks up an account")
given.exempt_command("transfer", "it only looks up accounts")
given.exempt_command("history", "it only looks up an account")
given.exempt_command("freeze", "it only looks up an account")
given.exempt_command("unfreeze", "it only looks up an account")
given.exempt_command("set_limit", "it only looks up an account")


lookups = standing(
    "account_lookup",
    "A command that only looks up an account gives no name: the text is compared as it stands, without dropping "
    "blanks, with the names of the accounts. An account that does not exist is `unknown_account`, whatever its name "
    "looks like, never `bad_name`.",
)


def finds_only_the_exact_name(run, command):
    others = ["bob", "", " ann ", "a" * 13]
    got = run([OPEN, *({**command, "account": name} for name in others)])
    assert got[1:] == [{"ok": False, "error": "unknown_account"}] * len(others)


@lookups.case("deposit")
def deposit_looks_up(run):
    finds_only_the_exact_name(run, {"do": "deposit", "amount": 5})


@lookups.case("withdraw")
def withdraw_looks_up(run):
    finds_only_the_exact_name(run, {"do": "withdraw", "amount": 5})


@lookups.case("balance")
def balance_looks_up(run):
    finds_only_the_exact_name(run, {"do": "balance"})


@lookups.case("history")
def history_looks_up(run):
    finds_only_the_exact_name(run, {"do": "history"})


@lookups.case("freeze")
def freeze_looks_up(run):
    finds_only_the_exact_name(run, {"do": "freeze"})


@lookups.case("unfreeze")
def unfreeze_looks_up(run):
    finds_only_the_exact_name(run, {"do": "unfreeze"})


@lookups.case("set_limit")
def set_limit_looks_up(run):
    finds_only_the_exact_name(run, {"do": "set_limit", "limit": 5})


@lookups.case("transfer")
def transfer_looks_up_both(run):
    move = {"do": "transfer", "from": "ann", "to": "ann", "amount": 5}
    others = ["bob", "", " ann ", "a" * 13]
    got = run([OPEN, *({**move, side: name} for side in ["from", "to"] for name in others)])
    assert got[1:] == [{"ok": False, "error": "unknown_account"}] * 2 * len(others)


lookups.exempt_command("audit", "it looks up no account")
lookups.exempt_command("set_fee", "it looks up no account")
lookups.exempt_command("open", "it gives a name and looks up no account")
given.exempt_command("accounts", "it gives no name")
given.exempt_command("total", "it gives no name")
lookups.exempt_command("accounts", "it looks up no account")
lookups.exempt_command("total", "it looks up no account")
given.exempt_command("close", "it only looks up an account")


@lookups.case("close")
def close_looks_up(run):
    finds_only_the_exact_name(run, {"do": "close"})


@lookups.case("hold", "holds", "available")
def hold_commands_look_up(run):
    for command in [{"do": "hold", "amount": 5}, {"do": "holds"}, {"do": "available"}]:
        finds_only_the_exact_name(run, command)
for do in ["release", "capture"]:
    lookups.exempt_command(do, "it looks up no account")
for do in ["hold", "holds", "available"]:
    given.exempt_command(do, "it only looks up an account")
for do in ["release", "capture"]:
    given.exempt_command(do, "it gives no name")
given.exempt_command("undo", "it gives no name")
lookups.exempt_command("undo", "it looks up no account")


@given.case("batch", "open")
def names_given_in_a_batch_are_trimmed_and_limited(run):
    opening = {"do": "open", "account": " ann "}
    got = run([{"do": "batch", "commands": [opening, {"do": "balance", "account": "ann"}]},
               {"do": "batch", "commands": [{"do": "open", "account": " "}]}])
    assert got[0]["ok"]
    assert got[1] == {"ok": False, "error": "bad_name", "at": 0}


lookups.exempt_command("batch", "it looks up no account itself: its commands do so as alone (see `batchable`)")
given.exempt_command("interest", "it gives no name")
lookups.exempt_command("interest", "it looks up no account")


given.exempt_command("next_day", "it gives no name")
given.exempt_command("set_daily_limit", "it only looks up an account")
lookups.exempt_command("next_day", "it looks up no account")


@lookups.case("set_daily_limit")
def set_daily_limit_looks_up(run):
    finds_only_the_exact_name(run, {"do": "set_daily_limit", "amount": 5})


@lookups.case("schedule")
def schedule_looks_up_both(run):
    plan = {"do": "schedule", "from": "ann", "to": "ann", "amount": 5, "day": 2}
    others = ["bob", "", " ann ", "a" * 13]
    got = run([OPEN, *({**plan, side: name} for side in ["from", "to"] for name in others)])
    assert got[1:] == [{"ok": False, "error": "unknown_account"}] * 2 * len(others)


given.exempt_command("schedule", "it only looks up accounts")
for do in ["cancel_payment", "payments"]:
    given.exempt_command(do, "it gives no name")
    lookups.exempt_command(do, "it looks up no account")


@given.case("rename")
def new_names_are_trimmed_and_limited(run):
    rename = {"do": "rename", "account": "ann"}
    got = run([OPEN, {**rename, "name": ""}, {**rename, "name": "   "}, {**rename, "name": "a" * 13},
               {**rename, "name": " \tanna \n"}, {"do": "balance", "account": "anna"}])
    assert [a.get("error") for a in got[1:]] == ["bad_name"] * 3 + [None, None]


@lookups.case("rename")
def rename_looks_up(run):
    finds_only_the_exact_name(run, {"do": "rename", "name": "cy"})


@given.case("set_owner")
def owner_names_are_trimmed_and_limited(run):
    own = {"do": "set_owner", "account": "ann"}
    got = run([OPEN, *({**own, "owner": name} for name in ["", "   ", "a" * 13]), {**own, "owner": " \tCy \n"},
               {**own, "owner": None, "by": "Cy"}])
    assert [a.get("error") for a in got[1:]] == ["bad_name"] * 3 + [None, None]


@lookups.case("set_owner")
def set_owner_looks_up(run):
    finds_only_the_exact_name(run, {"do": "set_owner", "owner": "Cy"})


given.exempt_command("set_minimum", "it only looks up an account")


@lookups.case("set_minimum")
def set_minimum_looks_up(run):
    finds_only_the_exact_name(run, {"do": "set_minimum", "amount": 0})


SPLIT = {"do": "split", "from": "ann", "to": [{"account": "bob", "weight": 1}], "amount": 100}


@lookups.case("split")
def split_looks_up_all(run):
    others = ["cy", "", " ann ", "a" * 13]
    got = run([OPEN, *({**SPLIT, "from": name} for name in others),
               *({**SPLIT, "to": [{"account": name, "weight": 1}]} for name in others)])
    assert got[1:] == [{"ok": False, "error": "unknown_account"}] * 2 * len(others)


given.exempt_command("split", "it only looks up accounts")

given.exempt_command("summary", "it gives no name")
lookups.exempt_command("summary", "it looks up no account")
