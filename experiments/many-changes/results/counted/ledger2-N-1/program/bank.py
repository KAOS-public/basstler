"""The accounts, kept in memory, and the commands that act on them.

Each command checks in the order of the error list in REQUIREMENTS.md,
changes nothing until all checks passed, and returns the answer's fields.
"""

from collections import Counter
from copy import deepcopy

from checks import (
    Refused,
    fee_kind,
    given_name,
    valid_amount,
    valid_daily_limit,
    valid_day,
    valid_interest_rate,
    valid_limit,
    valid_minimum,
    valid_owner,
    valid_past_day,
    valid_rate,
    valid_weights,
)
from fees import FEE_ENTRY, Fees, interest
from holds import Holds
from ledger import Ledger, leaves
from payments import Payments
from shares import shares_by_weight
from summary import day_summary

# The account that gets the fees. It always exists and never runs out of money.
BANK = "bank"


def in_list_order(accounts):
    """Put account names in the order every answered list of accounts has.

    `bank` comes first, the others follow by name: upper and lower case do not
    matter, except between otherwise equal names.
    """
    return sorted(accounts, key=lambda name: (name != BANK, name.casefold(), name))


class Bank:
    def __init__(self):
        self._start_over()
        # A command that only reads belongs in `_reads`, any other in
        # `_changes`: only the latter are listed by the audit and can be undone.
        # `undo` is neither, so it is in neither.
        self._reads = {
            "balance": self._balance,
            "history": self._listing(self._history),
            "audit": self._listing(self._audit),
            "accounts": self._listing(self._accounts),
            "total": self._total,
            "holds": self._listing(self._list_holds),
            "available": self._read_available,
            "payments": self._listing(self._list_payments),
            "summary": self._listing(self._summary),
        }
        self._changes = {
            "open": self._open,
            "rename": self._rename,
            "deposit": self._deposit,
            "withdraw": self._withdraw,
            "transfer": self._transfer,
            "split": self._split,
            "freeze": self._freeze,
            "unfreeze": self._unfreeze,
            "set_limit": self._set_limit,
            "set_owner": self._set_owner,
            "set_minimum": self._set_minimum,
            "set_fee": self._set_fee,
            "close": self._close,
            "hold": self._hold,
            "release": self._release,
            "capture": self._capture,
            "interest": self._pay_interest,
            "batch": self._batch,
            "next_day": self._next_day,
            "set_daily_limit": self._set_daily_limit,
            "schedule": self._schedule,
            "cancel_payment": self._cancel_payment,
        }

    def _start_over(self):
        """Set everything as it is before the first command.

        All that commands can change has to be set here, or `_replay` misses it.
        """
        self._ledger = Ledger()
        self._ledger.open(BANK)
        self._fees = Fees()
        self._holds = Holds()
        self._payments = Payments()
        self._accepted_changes = []

    def handle(self, command):
        """Carry out one command and return the whole answer."""
        try:
            answer = self._answer(command)
        except Refused as refusal:
            return {"ok": False, "error": str(refusal), **refusal.details}
        if command["do"] in self._changes:
            # A copy, so that the caller cannot alter what is replayed.
            self._accepted_changes.append(deepcopy(command))
        return answer

    def _answer(self, command):
        """Carry out a command without listing it among the accepted ones.

        A refusal is raised, not answered.
        """
        action = self._action_for(command["do"])
        return {"ok": True, **action(command)}

    def _action_for(self, do):
        # A list or object as "do" cannot be used as a dictionary key.
        if isinstance(do, str):
            if do == "undo":
                return self._undo
            action = self._reads.get(do) or self._changes.get(do)
            if action:
                return action
        raise Refused("unknown_command")

    def _listing(self, action):
        """Let a command that only reads and answers a list carry `first`.

        Wrap every such command in this.
        """

        def limited(command):
            first = valid_amount(command["first"]) if "first" in command else None
            return {
                name: value[:first] if isinstance(value, list) else value
                for name, value in action(command).items()
            }

        return limited

    def _existing(self, account):
        """Look up an account that may be closed.

        Enough only for reading its balance or history. Any other command also
        needs `_usable` if it only reads or brings money in, and `_owned` if it
        takes money out, sets money aside or changes anything about the account.
        """
        if account not in self._ledger:
            raise Refused("unknown_account")
        return account

    def _refuse_closed(self, *accounts):
        if any(map(self._ledger.is_closed, accounts)):
            raise Refused("closed")

    def _usable(self, account):
        """Look up an account that must not be closed."""
        self._refuse_closed(self._existing(account))
        return account

    def _refuse_strangers(self, command, account):
        """Only the owner of an account that has one may give the command."""
        owner = self._ledger.owner(account)
        if owner is not None and command.get("by") != owner:
            raise Refused("not_allowed")

    def _owned(self, command, account):
        """Look up an account that must not be closed, for its owner only."""
        self._usable(account)
        self._refuse_strangers(command, account)
        return account

    def _customer(self, command, account):
        """Look up an account for what cannot be done to `bank`."""
        if self._existing(account) == BANK:
            raise Refused("reserved")
        return self._owned(command, account)

    def _active_hold(self, command):
        """Look up the hold that the command is to end."""
        hold = self._holds.find(command["hold"])
        if hold is None:
            raise Refused("unknown_hold")
        self._refuse_strangers(command, hold.account)
        return hold

    def _pending_payment(self, command):
        """Look up the planned payment that the command is to change."""
        payment = self._payments.find(command["payment"])
        if payment is None:
            raise Refused("unknown_payment")
        self._refuse_strangers(command, payment.source)
        return payment

    def _transfer_parties(self, command):
        """Look up the two accounts that money is to move between."""
        source, (target,) = self._parties(command, [command["to"]])
        return source, target

    def _parties(self, command, target_names):
        """Look up the account money is to leave and those it is to reach."""
        source = self._existing(command["from"])
        targets = [self._existing(name) for name in target_names]
        if len({source, *targets}) <= len(targets):
            raise Refused("same_account")
        self._refuse_closed(source, *targets)
        self._refuse_strangers(command, source)
        return source, targets

    def _available(self, account):
        """How much money can be taken out of the account; answered as `left`.

        None means there is no end to it.
        Rules about credit, or money set aside or kept, belong here.
        """
        if account == BANK:
            return None
        minimum = self._ledger.minimum(account)
        if minimum > 0:
            return self._unheld(account) - minimum
        return self._unheld(account) + self._ledger.limit(account)

    def _unheld(self, account):
        """The balance without the money on hold."""
        return self._ledger.balance(account) - self._holds.total(account)

    def _covers(self, account, amount):
        available = self._available(account)
        return available is None or amount <= available

    def _fee_changes(self, kind, payer, amount):
        """The changes that pay the fee of a command, to go after its own."""
        if payer == BANK:
            return ()
        fee = self._fees.fee(kind, amount)
        return ((payer, -fee, FEE_ENTRY), (BANK, fee, FEE_ENTRY))

    def _post(self, *changes, captured=None):
        """Change balances, as the last step of a command.

        Every command changes balances through this, all of them in one call:
        each change is an (account, amount, kind of entry) triple, the amount
        negative when money leaves, the account the money leaves first.
        `captured` is a hold whose money these changes take out; it ends.
        All are checked before any is made.
        """
        self._refuse_frozen(changes)
        self._refuse_over_daily_limit(changes)
        self._refuse_uncovered(changes, captured)
        if captured:
            self._holds.end(captured)
        for name, amount, kind in changes:
            self._ledger.change(name, amount, kind)

    def _refuse_frozen(self, changes):
        """Money may reach a frozen account, but none may leave it."""
        if any(
            amount < 0 and self._ledger.is_frozen(name) for name, amount, _ in changes
        ):
            raise Refused("frozen")

    def _refuse_over_daily_limit(self, changes):
        leaving = Counter()
        for name, amount, kind in changes:
            if leaves(amount, kind):
                leaving[name] -= amount
        if not all(
            self._ledger.within_daily_limit(name, total)
            for name, total in leaving.items()
        ):
            raise Refused("over_daily_limit")

    def _refuse_uncovered(self, changes, captured):
        """An account must cover everything it pays in one command together."""
        totals = Counter()
        for name, amount, _ in changes:
            totals[name] += amount
        # The money of the captured hold was set aside for these changes.
        if captured:
            totals[captured.account] += captured.amount
        if any(
            total < 0 and not self._covers(name, -total)
            for name, total in totals.items()
        ):
            raise Refused("insufficient")

    def _open(self, command):
        name = given_name(command["account"])
        if name in self._ledger:
            raise Refused("exists")
        self._ledger.open(name)
        return {}

    def _rename(self, command):
        new_name = given_name(command["name"])
        account = self._existing(command["account"])
        # Before `_customer`: `exists` wins over `reserved` and `closed`.
        if new_name in self._ledger:
            raise Refused("exists")
        self._customer(command, account)
        # Whatever refers to an account by its name has to be renamed here.
        self._ledger.rename(account, new_name)
        self._holds.rename(account, new_name)
        self._payments.rename(account, new_name)
        return {}

    def _deposit(self, command):
        amount = valid_amount(command["amount"])
        account = self._usable(command["account"])
        self._post((account, amount, command["do"]))
        return self._balance(command)

    def _withdraw(self, command):
        amount = valid_amount(command["amount"])
        account = self._owned(command, command["account"])
        kind = command["do"]
        fee_changes = self._fee_changes(kind, account, amount)
        self._post((account, -amount, kind), *fee_changes)
        return {**self._balance(command), "left": self._available(account)}

    def _transfer(self, command):
        amount = valid_amount(command["amount"])
        source, target = self._transfer_parties(command)
        kind = command["do"]
        fee_changes = self._fee_changes(kind, source, amount)
        self._post((source, -amount, kind), (target, amount, kind), *fee_changes)
        return {"left": self._available(source)}

    def _split(self, command):
        """Divide an amount over several accounts by their weights."""
        amount = valid_amount(command["amount"])
        weights = valid_weights(command["to"])
        names = [receiver["account"] for receiver in command["to"]]
        source, targets = self._parties(command, names)
        kind = command["do"]
        shares = shares_by_weight(amount, weights)
        received = [(target, share, kind) for target, share in zip(targets, shares)]
        # The fee is that of one transfer of the whole amount.
        fee_changes = self._fee_changes("transfer", source, amount)
        self._post((source, -amount, kind), *received, *fee_changes)
        return {"shares": shares, "left": self._available(source)}

    def _freeze(self, command):
        self._ledger.freeze(self._owned(command, command["account"]))
        return {}

    def _unfreeze(self, command):
        self._ledger.unfreeze(self._owned(command, command["account"]))
        return {}

    def _set_limit(self, command):
        limit = valid_limit(command["limit"])
        account = self._owned(command, command["account"])
        if account != BANK and self._unheld(account) < -limit:
            raise Refused("insufficient")
        before = self._ledger.limit(account)
        self._ledger.set_limit(account, limit)
        return {"before": before}

    def _set_minimum(self, command):
        minimum = valid_minimum(command["amount"])
        account = self._customer(command, command["account"])
        # A minimum of 0 keeps nothing, so even a balance below 0 allows it.
        if minimum > 0 and self._unheld(account) < minimum:
            raise Refused("insufficient")
        before = self._ledger.minimum(account)
        self._ledger.set_minimum(account, minimum)
        return {"before": before}

    def _set_daily_limit(self, command):
        limit = valid_daily_limit(command["amount"])
        account = self._customer(command, command["account"])
        before = self._ledger.daily_limit(account)
        self._ledger.set_daily_limit(account, limit)
        return {"before": before}

    def _set_owner(self, command):
        owner = valid_owner(command["owner"])
        account = self._owned(command, command["account"])
        before = self._ledger.owner(account)
        self._ledger.set_owner(account, owner)
        return {"before": before}

    def _next_day(self, command):
        day = self._ledger.next_day()
        return {"day": day, "failed": self._run_payments(day)}

    def _run_payments(self, day):
        """Make the payments of the day and return those that were refused."""
        failed = []
        for payment in self._payments.due(day):
            self._payments.end(payment)
            transfer = {
                "do": "transfer",
                "from": payment.source,
                "to": payment.target,
                "amount": payment.amount,
                # A planned payment needs no permission when its day comes.
                "by": self._ledger.owner(payment.source),
            }
            try:
                # Not listed among the accepted commands: it is part of next_day.
                self._answer(transfer)
            except Refused as refusal:
                failed.append({"payment": payment.number, "error": str(refusal)})
        return failed

    def _schedule(self, command):
        amount = valid_amount(command["amount"])
        day = valid_day(command["day"], self._ledger.today())
        source, target = self._transfer_parties(command)
        return {"payment": self._payments.add(source, target, amount, day)}

    def _cancel_payment(self, command):
        self._payments.end(self._pending_payment(command))
        return {}

    def _set_fee(self, command):
        kind = fee_kind(command["kind"])
        rate = valid_rate(command["rate"])
        return {"before": self._fees.set_rate(kind, rate)}

    def _close(self, command):
        account = self._customer(command, command["account"])
        if (
            self._ledger.balance(account) != 0
            or self._holds.of(account)
            or self._ledger.minimum(account) > 0
        ):
            raise Refused("not_empty")
        # Whatever is planned for a later time with this account, on either
        # side, has to be dropped here, without having happened.
        self._payments.drop(account)
        self._ledger.close(account)
        return {}

    def _hold(self, command):
        amount = valid_amount(command["amount"])
        account = self._owned(command, command["account"])
        if not self._covers(account, amount):
            raise Refused("insufficient")
        return {"hold": self._holds.add(account, amount)}

    def _release(self, command):
        self._holds.end(self._active_hold(command))
        return {}

    def _capture(self, command):
        hold = self._active_hold(command)
        self._post((hold.account, -hold.amount, command["do"]), captured=hold)
        return {"left": self._available(hold.account)}

    def _pay_interest(self, command):
        rate = valid_interest_rate(command["rate"])
        kind = command["do"]
        shares = [
            (name, interest(self._ledger.balance(name), rate), kind)
            for name in self._interest_receivers()
        ]
        paid = sum(amount for _, amount, _ in shares)
        self._post((BANK, -paid, kind), *shares)
        return {"paid": paid, "left": self._available(BANK)}

    def _interest_receivers(self):
        """The accounts that interest is paid to, in the order of lists."""
        return [
            name
            for name in in_list_order(self._ledger.names())
            if name != BANK and self._ledger.balance(name) > 0
        ]

    def _list_holds(self, command):
        account = self._usable(command["account"])
        return {
            "holds": [
                {"hold": hold.number, "amount": hold.amount}
                for hold in self._holds.of(account)
            ]
        }

    def _read_available(self, command):
        account = self._usable(command["account"])
        return {"available": self._available(account)}

    def _list_payments(self, command):
        return {
            "payments": [
                {
                    "payment": payment.number,
                    "from": payment.source,
                    "to": payment.target,
                    "amount": payment.amount,
                    "day": payment.day,
                }
                for payment in self._payments.newest_first()
            ]
        }

    def _batch(self, command):
        """Carry out several commands, all of them or none."""
        commands = command["commands"]
        # Checked before any runs: neither can be part of a batch.
        if any(inner["do"] in ("batch", "undo") for inner in commands):
            raise Refused("bad_command")
        results = []
        for position, inner in enumerate(commands):
            try:
                results.append(self._answer(inner))
            except Refused as refusal:
                # The batch is not listed yet, so this drops all it has done.
                self._replay(self._accepted_changes)
                raise Refused(str(refusal), at=position)
        return {"results": results}

    def _undo(self, command):
        """Take back the last change."""
        if not self._accepted_changes:
            raise Refused("nothing_to_undo")
        self._replay(self._accepted_changes[:-1])
        return {}

    def _replay(self, changes):
        """Set everything as it is after just these changes, from the start.

        So no command needs a reverse of its own. This relies on a command
        doing the same whenever it is given after the same earlier changes.
        """
        self._start_over()
        for change in changes:
            self.handle(change)

    def _balance(self, command):
        account = self._existing(command["account"])
        return {"balance": self._ledger.balance(account)}

    def _accounts(self, command):
        return {
            "accounts": [
                {"account": name, "balance": self._ledger.balance(name)}
                for name in in_list_order(self._ledger.names())
            ]
        }

    def _summary(self, command):
        day = valid_past_day(command["day"], self._ledger.today())
        return {
            "accounts": [
                {"account": name, **day_summary(self._ledger.history(name), day)}
                for name in in_list_order(self._ledger.names())
            ]
        }

    def _total(self, command):
        return {"total": sum(map(self._ledger.balance, self._ledger.names()))}

    def _history(self, command):
        account = self._existing(command["account"])
        return {"entries": self._ledger.history(account)}

    def _audit(self, command):
        return {"commands": [accepted["do"] for accepted in self._accepted_changes]}
