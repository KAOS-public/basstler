"""Accounts with money: the commands."""

from kit import statement

from helpers import ANN, BALANCE, BOB, OK, balance, deposit, freeze, refused, transfer, unfreeze, withdraw

opening = statement("open", '`{"do": "open", "account": name}` opens an account with balance 0 and answers `{"ok": true}`. '
                            "If an account of that name (blanks around it dropped) exists, it is refused with `exists`. "
                            "Names are compared exactly, so upper and lower case differ.")


@opening.case()
def new_account_is_empty(run):
    assert run([ANN, BALANCE]) == [OK, {"ok": True, "balance": 0}]


@opening.case()
def name_in_use_is_refused(run):
    assert run([ANN, ANN])[-1] == refused("exists")


@opening.case()
def upper_case_is_another_name(run):
    assert run([ANN, {"do": "open", "account": "Ann"}])[-1] == OK


depositing = statement("deposit", '`{"do": "deposit", "account": name, "amount": n}` adds n cents to the account and '
                                  'answers `{"ok": true, "balance": new balance}`.')


@depositing.case()
def deposits_add_up(run):
    assert run([ANN, deposit(500), deposit(1)])[1:] == [{"ok": True, "balance": 500}, {"ok": True, "balance": 501}]


withdrawing = statement("withdraw", 
    '`{"do": "withdraw", "account": name, "amount": n}` takes n cents from the account and answers `{"ok": true, '
    '"balance": new balance, "left": as `left` says}`. While the minimum of the account is above 0, '
    '`minimum_stays` says how much it has enough money for. Otherwise: a balance cannot go below minus the credit '
    'limit of the account (`credit_limit`; 0 unless set): amount plus fee (`fee`) of more than balance plus limit '
    'minus all holds (`holds_count_as_gone`) is refused with `insufficient`; exactly that much is accepted. `bank` '
    'has no such bound (`bank_is_unlimited`).')


@withdrawing.case()
def takes_money_down_to_zero(run):
    assert run([ANN, deposit(500), withdraw(200), withdraw(300)])[2:] == [{"ok": True, "balance": 300, "left": 300}, {"ok": True, "balance": 0, "left": 0}]


@withdrawing.case()
def cannot_go_below_zero(run):
    assert run([ANN, deposit(5), withdraw(6)])[-1] == refused("insufficient")


asking = statement("balance", '`{"do": "balance", "account": name}` answers `{"ok": true, "balance": cents}`.')


@asking.case()
def balances_are_per_account(run):
    bob = [{"do": "open", "account": "bob"}, deposit(7, "bob")]
    assert run([ANN, *bob, BALANCE])[-1] == {"ok": True, "balance": 0}


transferring = statement("transfer", 
    '`{"do": "transfer", "from": name, "to": name, "amount": n}` moves n cents from the account `from` to the '
    'account `to` and answers `{"ok": true, "left": as `left` says}`, `left` being that of the account `from`. '
    'Both only look up an account; if either does not exist, it is `unknown_account`. If both are the same '
    'account, it is refused with `same_account`. While the minimum of the account is above 0, `minimum_stays` says '
    'how much it has enough money for. Otherwise: the balance of `from` cannot go below minus its credit limit '
    '(`credit_limit`; 0 unless set): amount plus fee (`fee`) of more than its balance plus limit minus all its '
    'holds (`holds_count_as_gone`) is refused with `insufficient`; exactly that much is accepted. `bank` has no '
    'such bound (`bank_is_unlimited`).')


@transferring.case()
def moves_money_from_one_to_the_other(run):
    given = run([ANN, BOB, deposit(500), transfer(200), BALANCE, balance("bob")])
    assert given[3:] == [{"ok": True, "left": 300}, {"ok": True, "balance": 300}, {"ok": True, "balance": 200}]


@transferring.case()
def moves_at_most_the_balance(run):
    given = run([ANN, BOB, deposit(5), transfer(6), transfer(5)])
    assert given[3:] == [refused("insufficient"), {"ok": True, "left": 0}]


@transferring.case()
def same_account_is_refused(run):
    assert run([ANN, deposit(5), transfer(1, "ann", "ann")])[-1] == refused("same_account")


freezing = statement("freeze", '`{"do": "freeze", "account": name}` makes the account frozen and `{"do": "unfreeze", '
                               '"account": name}` makes it not frozen; both answer `{"ok": true}`, also when the account '
                               "already is in that state. Freezing is no count: one `unfreeze` ends it, however often it "
                               "was frozen. Each only looks up the account and concerns only that one. A newly opened "
                               "account is not frozen. What being frozen forbids is under `frozen`.")


@freezing.case()
def freezing_and_unfreezing_may_be_repeated(run):
    given = run([ANN, unfreeze(), freeze(), freeze(), unfreeze(), deposit(1), unfreeze()])
    assert given[1:] == [OK, OK, OK, OK, {"ok": True, "balance": 1}, OK]


@freezing.case()
def only_that_account_is_frozen(run):
    given = run([ANN, freeze(), BOB, deposit(2, "bob"), withdraw(1, "bob")])
    assert given[-2:] == [{"ok": True, "balance": 2}, {"ok": True, "balance": 1, "left": 1}]
