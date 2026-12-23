from helpers import pay, refused


def entry(account, balance=0):
    return {"account": account, "balance": balance}


def listed_names(ask):
    return [each["account"] for each in ask("accounts")["accounts"]]


def test_new_bank_lists_only_the_bank(ask):
    assert ask("accounts") == {"ok": True, "accounts": [entry("bank")]}
    assert ask("total") == {"ok": True, "total": 0}


def test_accounts_lists_every_account_with_its_balance(ask, ask_ann):
    ask_ann("open")
    ask_ann("deposit", amount=500)
    assert ask("accounts")["accounts"] == [entry("bank"), entry("ann", 500)]


def test_accounts_are_sorted_without_regard_to_case(ask):
    for name in ("carl", "ann", "Bob", "Zoe", "Ann"):
        ask("open", account=name)
    assert listed_names(ask) == ["bank", "Ann", "ann", "Bob", "carl", "Zoe"]


def test_only_the_exact_name_bank_comes_first(ask):
    for name in ("Bank", "abe"):
        ask("open", account=name)
    assert listed_names(ask) == ["bank", "abe", "Bank"]


def test_total_counts_fees_and_negative_balances(ask, ask_ann):
    ask_ann("open")
    ask_ann("open", "bob")
    ask_ann("set_limit", limit=1000)
    ask("set_fee", kind="transfer", rate=1000)
    pay(ask, 100)
    assert ask("accounts")["accounts"] == [
        entry("bank", 10),
        entry("ann", -110),
        entry("bob", 100),
    ]
    assert ask("total") == {"ok": True, "total": 0}


def test_total_is_the_sum_of_all_balances(ask, ask_ann):
    for name in ("ann", "bob"):
        ask_ann("open", name)
        ask_ann("deposit", name, amount=7)
    assert ask("total") == {"ok": True, "total": 14}


def test_first_shortens_the_list_of_accounts(ask, ask_ann):
    ask_ann("open")
    assert ask("accounts", first=1)["accounts"] == [entry("bank")]
    assert ask("accounts", first=0) == refused("bad_amount")


def test_lists_are_not_noted_for_the_audit(ask):
    ask("accounts")
    ask("total")
    assert ask("audit") == {"ok": True, "commands": []}
