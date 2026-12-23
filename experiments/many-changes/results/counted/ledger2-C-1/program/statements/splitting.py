from kit import statement


def on(do, account="ann", **more):
    return {"do": do, "account": account, **more}


def split(amount, *parts, source="ann", **more):
    to = [{"account": name, "weight": weight} for name, weight in parts]
    return {"do": "split", "from": source, "to": to, "amount": amount, **more}


def refused(code):
    return {"ok": False, "error": code}


RICH = [on("open"), on("open", "bob"), on("open", "cid"), on("deposit", amount=1000)]


def shares(run, amount, *weights):
    """The shares of a split of amount from ann over as many accounts as there are weights."""
    names = [f"r{i}" for i in range(len(weights))]
    commands = [on("open"), on("deposit", amount=amount)] + [on("open", name) for name in names]
    answers = run(commands + [split(amount, *zip(names, weights))] + [on("balance", name) for name in names])
    answered = answers[len(commands)]["shares"]
    assert [each["balance"] for each in answers[len(commands) + 1 :]] == answered
    return answered


splitting = statement(
    "split",
    '`{"do": "split", "from": name, "to": [{"account": name, "weight": w}, ...], "amount": n}` takes n cents from the '
    "account `from` and divides them over the accounts of `to` by weight. It answers with `shares`, the list of the "
    "cents each got, in the order of `to`, and with `left` for `from` (see `left-after-taking-out`), and no other fields. "
    "`to` lists one or more accounts; an empty list is refused with `bad_command`. All accounts are looked up as in "
    "`lookups`. `amount` is as in `amounts`, and each `weight` must be a JSON integer of at least 1, of any size, else "
    "`bad_amount`. An account that appears twice in `to`, or is also `from`, is refused with `same_account`. Money, "
    "limits, holds, frozen and closed state, owners and the daily limit count as for a `transfer` of n from `from` "
    "(the owner of `from` is asked, none of a receiver). It costs the fee of one `transfer` of n (see `fees`). The "
    "history entries have the kind `split`, that of `from` first, then those of the receivers in the order of `to`; "
    "a share of 0 makes none (see `no-entry-for-zero`).",
)


@splitting.case()
def divides_by_weight_in_the_order_given(run):
    commands = RICH + [split(100, ("bob", 2), ("cid", 1)), split(100, ("cid", 1), ("bob", 2))]
    assert run(commands)[-2:] == [{"ok": True, "shares": [67, 33], "left": 900}, {"ok": True, "shares": [33, 67], "left": 800}]


@splitting.case()
def one_account_gets_all(run):
    assert run(RICH + [split(7, ("bank", 5))])[-1] == {"ok": True, "shares": [7], "left": 993}


@splitting.case()
def weights_are_whole_numbers_of_at_least_one(run):
    bad = [0, -1, 1.5, 1.0, True, False, None, "1", [1], {}]
    commands = RICH + [split(5, ("bob", 1), ("cid", weight)) for weight in bad] + [split(5, ("bob", 10**30), ("cid", 10**30))]
    assert run(commands)[4:] == [refused("bad_amount")] * len(bad) + [{"ok": True, "shares": [3, 2], "left": 995}]


@splitting.case()
def nobody_appears_twice(run):
    commands = RICH + [split(5, ("bob", 1), ("bob", 2)), split(5, ("bob", 1), ("ann", 1)), split(5, ("ann", 1))]
    assert run(commands)[4:] == [refused("same_account")] * 3


@splitting.case()
def nobody_to_pay_is_refused(run):
    assert run(RICH + [split(5)])[-1] == refused("bad_command")


rounding_of_shares = statement(
    "split-shares",
    "The share of each account of a `split` is amount times its weight divided by the sum of the weights, first rounded "
    "down. The cents then left over go, one each, to the shares that lost the most by rounding, and to the one earlier "
    "in `to` when they lost the same. So the shares add up to the amount. It is computed exactly, for numbers of any size.",
)


@rounding_of_shares.case()
def cents_left_over_go_to_the_largest_losses(run):
    assert shares(run, 10, 1, 2, 4) == [1, 3, 6]


@rounding_of_shares.case()
def the_earlier_wins_a_tie(run):
    assert shares(run, 100, 1, 1, 1) == [34, 33, 33]
    assert shares(run, 2, 1, 1, 1) == [1, 1, 0]


@rounding_of_shares.case()
def huge_numbers_are_exact(run):
    assert shares(run, 10**30 + 1, 1, 1) == [5 * 10**29 + 1, 5 * 10**29]
