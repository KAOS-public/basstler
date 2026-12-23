"""Splitting an amount over several accounts."""

from kit import statement

from helpers import (ANN, BOB, CAT, balance, deposit, entry, history, refused, set_fee, set_limit, split, split_done)


splitting = statement("split", '`{"do": "split", "from": name, "to": [{"account": name, "weight": w}, ...], "amount": n}` '
                               "divides n cents of the account `from` over the accounts in `to`, by weight "
                               '(`split_shares`), and answers `{"ok": true, "shares": [cents, ...], "left": as `left` says}`: '
                               "`shares` holds the share of each account of `to`, in the order of `to`, and `left` is that "
                               "of `from`. `amount` and every `weight` must be a JSON integer (5.0 and `true` are not) of at "
                               "least 1, otherwise `bad_amount`; an empty `to` is refused with `bad_amount` too. All "
                               "accounts are only looked up (`unknown_account`); an account that stands twice in `to`, or "
                               "is also `from`, is refused with `same_account`. It takes the whole amount out of `from` and "
                               "so is checked like a `transfer` of that amount (`closed` for any of the accounts, "
                               "`not_allowed`, `frozen`, `over_daily_limit`, `insufficient`), and costs the fee of one "
                               "`transfer` of the whole amount (`fee`). The entries, of kind `split`, are first one of "
                               "`from` with minus the amount, then one for each account of `to` in the order of `to`, none "
                               "for a share of 0; the entries of the fee follow.")


@splitting.case()
def divides_and_records_in_the_order_of_to(run):
    given = run([ANN, BOB, CAT, deposit(100), split(100, ("cat", 1), ("bob", 2)), history(), history("cat"), history("bob")])
    assert given[4] == split_done([33, 67], 0)
    assert given[5]["entries"][-1] == entry(2, "split", -100, 0)
    assert given[6]["entries"] == [entry(3, "split", 33, 33)]
    assert given[7]["entries"] == [entry(4, "split", 67, 67)]


@splitting.case()
def one_fee_on_the_whole_amount_with_the_rate_of_transfer(run):
    given = run([ANN, BOB, CAT, deposit(100), set_fee(5000), set_fee(100, "transfer"),
                 split(50, ("bob", 1), ("cat", 1)), history(), history("bank")])
    assert given[6] == split_done([25, 25], 49)
    assert given[7]["entries"][1:] == [entry(2, "split", -50, 50), entry(5, "fee", -1, 49)]
    assert given[8]["entries"] == [entry(6, "fee", 1, 1)]


@splitting.case()
def a_share_of_zero_is_no_entry(run):
    given = run([ANN, BOB, CAT, deposit(1), split(1, ("bob", 1), ("cat", 1)), history("cat")])
    assert given[-2:] == [split_done([1, 0], 0), {"ok": True, "entries": []}]


@splitting.case()
def every_account_must_be_named_once(run):
    given = run([ANN, BOB, deposit(9), split(1, ("bob", 1), ("bob", 1)), split(1, ("bob", 1), ("ann", 1)),
                 split(1, ("bob", 1), ("bob", 1), ("cat", 1)), split(1)])
    assert given[3:] == [refused("same_account"), refused("same_account"), refused("unknown_account"), refused("bad_amount")]


@splitting.case()
def the_whole_amount_and_the_fee_must_be_there(run):
    given = run([ANN, BOB, CAT, deposit(10), set_fee(1000, "transfer"), split(10, ("bob", 1), ("cat", 1)), balance("bob"),
                 set_limit(1), split(10, ("bob", 1), ("cat", 1))])
    assert given[5:7] == [refused("insufficient"), {"ok": True, "balance": 0}]
    assert given[-1] == split_done([5, 5], 0)


sharing = statement("split_shares", "The share of each account of a `split` is first amount * weight / (sum of all weights "
                                    "in `to`), rounded down to whole cents. The cents then left over go, one each, to the "
                                    "shares that lost the most by that rounding (the largest remainder), and to the one "
                                    "earlier in `to` when they lost the same. So the shares add up to the amount.")


@sharing.case()
def left_over_cents_go_to_the_largest_losses(run):
    # of 10: 10/7, 20/7, 40/7 lose 3/7, 6/7, 5/7
    given = run([ANN, BOB, CAT, deposit(10), split(10, ("bob", 1), ("cat", 2), ("bank", 4))])
    assert given[-1] == split_done([1, 3, 6], 0)


@sharing.case()
def equal_losses_go_to_the_earlier_one(run):
    given = run([ANN, BOB, CAT, deposit(5), split(5, ("cat", 1), ("bob", 1), ("bank", 1))])
    assert given[-1] == split_done([2, 2, 1], 0)
