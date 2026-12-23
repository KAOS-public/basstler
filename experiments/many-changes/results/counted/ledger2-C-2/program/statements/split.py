from kit import statement

OPEN = [{"do": "open", "account": name} for name in ["ann", "bob", "cid", "dee"]]
FUND = {"do": "deposit", "account": "ann", "amount": 1000}


def split(amount, *weights):
    """A split from ann to bob, cid and dee, as many of them as there are weights."""
    to = [{"account": name, "weight": weight} for name, weight in zip(["bob", "cid", "dee"], weights)]
    return {"do": "split", "from": "ann", "to": to, "amount": amount}


splitting = statement(
    "split",
    "`split` moves `amount` (see `amounts`) from the account `from` to one or more accounts, divided by weight. `to` is "
    "a list of objects, each with `account`, the name of a receiving account, and `weight`; a `to` that is an empty list "
    "or no list is refused with `bad_command`. A `weight` is a JSON whole number of at least 1, written as an `amount` "
    "is (see `amounts`), otherwise `bad_amount`; there is no upper limit. The share of an account is first `amount` "
    "times its weight divided by the sum of all weights, rounded down to whole cents; the cents then left over go, one "
    "each, to the shares that lost the most by that rounding, among those that lost the same to the earlier one in "
    "`to`. So the shares add up to `amount`; a share can be 0. It answers `shares`, the list of the shares as numbers "
    "in the order of `to`, and `left` (see `money_left`), that of `from`. All accounts must exist (`unknown_account`). "
    "An account that stands twice in `to`, or is also `from`, is refused with `same_account`. There is one fee, that "
    "of a `transfer` of the whole `amount` (see `fees`), and `from` needs enough for `amount` and fee. The entries have "
    "the kind `split`: first one for `from` with minus the whole `amount`, then one for each receiving account in the "
    "order of `to` (none for a share of 0), then those of the fee.",
)


@splitting.case()
def left_over_cents_go_to_those_that_lost_most_then_to_the_earlier(run):
    got = run([*OPEN, FUND, split(100, 2, 1), split(100, 1, 1, 1), split(5, 1, 1), split(11, 1, 2, 3), split(7, 5)])
    assert [a["shares"] for a in got[5:]] == [[67, 33], [34, 33, 33], [3, 2], [2, 4, 5], [7]]
    assert got[5] == {"ok": True, "shares": [67, 33], "left": 900}


@splitting.case()
def shares_are_exact_for_huge_numbers(run):
    huge = 10**30
    got = run([*OPEN, {**FUND, "amount": huge}, split(huge, huge, huge, huge)])
    assert got[-1]["shares"] == [huge // 3 + 1, huge // 3, huge // 3]


@splitting.case()
def entries_follow_the_order_of_to_and_there_is_one_fee(run):
    fee = {"do": "set_fee", "kind": "transfer", "rate": 50}
    command = {**split(100), "to": [{"account": "cid", "weight": 1}, {"account": "bob", "weight": 1}]}
    got = run([*OPEN, FUND, fee, command,
               *({"do": "history", "account": name} for name in ["ann", "cid", "bob", "bank"])])
    assert got[6] == {"ok": True, "shares": [50, 50], "left": 899}
    entries = [[(e["number"], e["kind"], e["amount"]) for e in a["entries"]] for a in got[7:]]
    assert entries == [[(1, "deposit", 1000), (2, "split", -100), (5, "fee", -1)], [(3, "split", 50)],
                       [(4, "split", 50)], [(6, "fee", 1)]]


@splitting.case()
def bad_weights_and_bad_lists_are_refused(run):
    bad = [0, -1, 1.5, 1.0, True, "1", None, [1]]
    got = run([*OPEN, FUND, *(split(10, 1, weight) for weight in bad),
               *({**split(10), "to": to} for to in [[], None, {}, "bob"])])
    assert got[5:5 + len(bad)] == [{"ok": False, "error": "bad_amount"}] * len(bad)
    assert got[5 + len(bad):] == [{"ok": False, "error": "bad_command"}] * 4


@splitting.case()
def an_account_named_twice_is_refused(run):
    twice = {**split(10), "to": [{"account": "bob", "weight": 1}] * 2}
    own = {**split(10), "to": [{"account": "ann", "weight": 1}]}
    got = run([*OPEN, FUND, twice, own, {"do": "balance", "account": "ann"}])
    assert got[5:] == [{"ok": False, "error": "same_account"}] * 2 + [{"ok": True, "balance": 1000}]
