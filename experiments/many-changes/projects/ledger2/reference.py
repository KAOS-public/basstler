"""The intended behaviour of the project `ledger2`; it supplies the expected answers of the hidden scenarios."""

import copy

ORDER = [
    "unknown_command", "nothing_to_undo", "bad_command", "bad_name", "bad_amount", "bad_day", "unknown_account", "unknown_hold",
    "unknown_payment", "exists", "reserved", "same_account", "closed", "not_allowed", "frozen", "not_empty",
    "over_daily_limit", "insufficient",
]
READING = {"balance", "history", "audit", "accounts", "total", "available", "payments", "summary", "holds"}
LISTS = {"history": "entries", "audit": "commands", "accounts": "accounts", "payments": "payments", "holds": "holds", "summary": "accounts"}


class Refused(Exception):
    def __init__(self, code, at=None):
        self.code, self.at = code, at


def refuse(errors):
    if errors:
        raise Refused(min(errors, key=ORDER.index))


def whole(value, minimum):
    return isinstance(value, int) and not isinstance(value, bool) and value >= minimum


def named(name):
    """A name as a command gives it to something."""
    name = name.strip()
    refuse(set() if 1 <= len(name) <= 12 else {"bad_name"})
    return name


class Account:
    def __init__(self):
        self.balance = 0
        self.frozen = self.closed = False
        self.limit = self.minimum = 0
        self.daily = self.owner = None
        self.entries = []


class Reference:
    def __init__(self, level):
        self.level = level
        self.accounts = {}
        if level >= 7:
            self.accounts["bank"] = Account()
        self.fees = {"withdraw": 0, "transfer": 0}
        self.audit, self.holds, self.payments = [], {}, {}
        self.number = self.hold_number = self.payment_number = 0
        self.day = 1
        self.undo_states = []

    # state helpers
    def held(self, account):
        return sum(amount for name, amount in self.holds.values() if self.accounts[name] is account)

    def available(self, account):
        floor = account.minimum if account.minimum else -account.limit
        return account.balance - self.held(account) - floor

    def left_today(self, account):
        return -sum(e["amount"] for e in account.entries if e["day"] == self.day and e["amount"] < 0 and e["kind"] != "fee")

    def record(self, name, kind, amount):
        if amount == 0:
            return
        account = self.accounts[name]
        account.balance += amount
        self.number += 1
        account.entries.append({"number": self.number, "kind": kind, "amount": amount, "balance": account.balance, "day": self.day})

    def check_names(self, names):
        refuse({"unknown_account"} if any(n not in self.accounts for n in names) else set())

    def closed_errors(self, names):
        return {"closed"} if any(self.accounts[n].closed for n in names) else set()

    def owner_errors(self, name, command):
        account = self.accounts[name]
        if command.get("scheduled") or account.owner is None or command.get("by") == account.owner:
            return set()
        return {"not_allowed"}

    def leaving_errors(self, name, amount, fee, freed=0):
        account, errors = self.accounts[name], set()
        if account.daily is not None and self.left_today(account) + amount > account.daily:
            errors.add("over_daily_limit")
        if name != "bank" and amount + fee > self.available(account) + freed:
            errors.add("insufficient")
        return errors

    def frozen_errors(self, sources, targets=()):
        """From requirement 16 on a frozen account can receive money."""
        names = [*sources, *(targets if self.level < 16 else [])]
        return {"frozen"} if any(self.accounts[n].frozen for n in names) else set()

    def left(self, name):
        return None if name == "bank" else self.available(self.accounts[name])

    def fee(self, kind, name, amount):
        """A fee is rounded up."""
        return 0 if name == "bank" else -(-amount * self.fees[kind] // 10000)

    # running
    def answer(self, command):
        if command["do"] == "undo" and self.level >= 11:
            if not self.undo_states:
                return {"ok": False, "error": "nothing_to_undo"}
            stack = self.undo_states
            self.__dict__.update(stack.pop())
            self.undo_states = stack
            return {"ok": True}
        stack, self.undo_states = self.undo_states, []
        before = copy.deepcopy(self.__dict__)
        self.undo_states = stack
        try:
            result = self.run(command)
        except Refused as refusal:
            before.pop("undo_states")
            self.__dict__.update(before)
            answer = {"ok": False, "error": refusal.code}
            if refusal.at is not None:
                answer["at"] = refusal.at
            return answer
        if command["do"] not in READING:
            self.audit.append(command["do"])
            before.pop("undo_states")
            self.undo_states.append(before)
        return {"ok": True, **(result or {})}

    def run(self, command):
        method = getattr(self, "do_" + command["do"], None)
        if method is None:
            raise Refused("unknown_command")
        short = command["do"] in LISTS and "first" in command
        refuse(set() if not short or whole(command["first"], 1) else {"bad_amount"})
        result = method(command)
        if short:
            result[LISTS[command["do"]]] = result[LISTS[command["do"]]][: command["first"]]
        return result

    def do_open(self, c):
        name = named(c["account"])
        refuse({"exists"} if name in self.accounts else set())
        self.accounts[name] = Account()

    def do_deposit(self, c):
        refuse(set() if whole(c["amount"], 1) else {"bad_amount"})
        name = c["account"]
        self.check_names([name])
        refuse(self.closed_errors([name]) | self.frozen_errors([], [name]))
        self.record(name, "deposit", c["amount"])
        return {"balance": self.accounts[name].balance}

    def do_withdraw(self, c):
        refuse(set() if whole(c["amount"], 1) else {"bad_amount"})
        name = c["account"]
        self.check_names([name])
        fee = self.fee("withdraw", name, c["amount"])
        refuse(self.closed_errors([name]) | self.owner_errors(name, c) | self.leaving_errors(name, c["amount"], fee)
               | self.frozen_errors([name], ["bank"] if fee else []))
        self.record(name, "withdraw", -c["amount"])
        self.charge(name, fee)
        return {"balance": self.accounts[name].balance, **self.left_field(name)}

    def left_field(self, name):
        return {"left": self.left(name)} if self.level >= 2 else {}

    def charge(self, name, fee):
        if fee:
            self.record(name, "fee", -fee)
            self.record("bank", "fee", fee)

    def do_balance(self, c):
        self.check_names([c["account"]])
        return {"balance": self.accounts[c["account"]].balance}

    def do_transfer(self, c):
        refuse(set() if whole(c["amount"], 1) else {"bad_amount"})
        source, target = c["from"], c["to"]
        self.check_names([source, target])
        fee = self.fee("transfer", source, c["amount"])
        refuse(({"same_account"} if source == target else set()) | self.closed_errors([source, target])
               | self.owner_errors(source, c) | self.leaving_errors(source, c["amount"], fee)
               | self.frozen_errors([source], [target] + (["bank"] if fee else [])))
        self.record(source, "transfer", -c["amount"])
        self.record(target, "transfer", c["amount"])
        self.charge(source, fee)
        return {"left": self.left(source)}

    def do_history(self, c):
        self.check_names([c["account"]])
        entries = [dict(e) for e in self.accounts[c["account"]].entries]
        if self.level < 14:
            for entry in entries:
                del entry["day"]
        return {"entries": entries}

    def setting(self, c):
        self.check_names([c["account"]])
        refuse(self.closed_errors([c["account"]]) | self.owner_errors(c["account"], c))
        return self.accounts[c["account"]]

    def do_freeze(self, c):
        self.setting(c).frozen = True

    def do_unfreeze(self, c):
        self.setting(c).frozen = False

    def do_set_limit(self, c):
        refuse(set() if whole(c["limit"], 0) else {"bad_amount"})
        account = self.setting(c)
        refuse({"insufficient"} if account.balance - self.held(account) < -c["limit"] else set())
        before, account.limit = account.limit, c["limit"]
        return {"before": before}

    def do_audit(self, c):
        return {"commands": list(self.audit)}

    def do_set_fee(self, c):
        refuse(set() if whole(c["rate"], 0) else {"bad_amount"})
        before, self.fees[c["kind"]] = self.fees[c["kind"]], c["rate"]
        return {"before": before}

    def listed(self):
        return sorted((n for n, a in self.accounts.items() if not a.closed), key=lambda n: (self.level >= 16 and n != "bank", n.lower(), n))

    def do_accounts(self, c):
        return {"accounts": [{"account": n, "balance": self.accounts[n].balance} for n in self.listed()]}

    def do_total(self, c):
        return {"total": sum(a.balance for a in self.accounts.values())}

    def do_close(self, c):
        name = c["account"]
        self.check_names([name])
        refuse({"reserved"} if name == "bank" else set())
        account = self.setting(c)
        refuse({"not_empty"} if account.balance or self.held(account) or account.minimum else set())
        account.closed = True
        self.payments = {n: p for n, p in self.payments.items() if name not in (p["from"], p["to"])}

    def do_hold(self, c):
        refuse(set() if whole(c["amount"], 1) else {"bad_amount"})
        account = self.setting(c)
        refuse({"insufficient"} if c["account"] != "bank" and c["amount"] > self.available(account) else set())
        self.hold_number += 1
        self.holds[self.hold_number] = (c["account"], c["amount"])
        return {"hold": self.hold_number}

    def do_release(self, c):
        refuse(set() if c["hold"] in self.holds else {"unknown_hold"})
        refuse(self.owner_errors(self.holds[c["hold"]][0], c))
        del self.holds[c["hold"]]

    def do_capture(self, c):
        refuse(set() if c["hold"] in self.holds else {"unknown_hold"})
        name, amount = self.holds[c["hold"]]
        refuse(self.owner_errors(name, c) | self.frozen_errors([name]) | self.leaving_errors(name, amount, 0, freed=amount))
        del self.holds[c["hold"]]
        self.record(name, "capture", -amount)
        return {"left": self.left(name)}

    def do_holds(self, c):
        self.check_names([c["account"]])
        refuse(self.closed_errors([c["account"]]))
        return {"holds": [{"hold": n, "amount": m} for n, (a, m) in sorted(self.holds.items(), reverse=True) if a == c["account"]]}

    def do_available(self, c):
        self.check_names([c["account"]])
        refuse(self.closed_errors([c["account"]]))
        return {"available": self.left(c["account"])}

    def do_batch(self, c):
        refuse({"bad_command"} if any(i["do"] in ("batch", "undo") for i in c["commands"]) else set())
        results = []
        for position, inner in enumerate(c["commands"]):
            try:
                results.append({"ok": True, **(self.run(inner) or {})})
            except Refused as refusal:
                raise Refused(refusal.code, position)
        return {"results": results}

    def do_interest(self, c):
        refuse(set() if whole(c["rate"], 1) else {"bad_amount"})
        paid = []
        for name in self.listed():
            account = self.accounts[name]
            if name != "bank" and account.balance > 0 and (self.level >= 16 or not account.frozen):
                paid.append((name, account.balance * c["rate"] // 10000))
        total = sum(amount for _, amount in paid)
        if total:
            refuse(self.frozen_errors(["bank"]))
        self.record("bank", "interest", -total)
        for name, amount in paid:
            self.record(name, "interest", amount)
        return {"paid": total, "left": None}

    def do_next_day(self, c):
        self.day += 1
        failed = []
        for number in sorted(n for n, p in self.payments.items() if p["day"] == self.day):
            payment = self.payments.pop(number)
            try:
                self.do_transfer({**payment, "scheduled": True})
            except Refused as refusal:
                failed.append({"payment": number, "error": refusal.code})
        return {"day": self.day, **({"failed": failed} if self.level >= 15 else {})}

    def do_set_daily_limit(self, c):
        refuse(set() if c["amount"] is None or whole(c["amount"], 0) else {"bad_amount"})
        self.check_names([c["account"]])
        refuse({"reserved"} if c["account"] == "bank" else set())
        account = self.setting(c)
        before, account.daily = account.daily, c["amount"]
        return {"before": before}

    def do_schedule(self, c):
        refuse((set() if whole(c["amount"], 1) else {"bad_amount"}) | (set() if c["day"] > self.day else {"bad_day"}))
        self.check_names([c["from"], c["to"]])
        refuse(({"same_account"} if c["from"] == c["to"] else set()) | self.closed_errors([c["from"], c["to"]])
               | self.owner_errors(c["from"], c))
        self.payment_number += 1
        self.payments[self.payment_number] = {k: c[k] for k in ("from", "to", "amount", "day")}
        return {"payment": self.payment_number}

    def do_cancel_payment(self, c):
        refuse(set() if c["payment"] in self.payments else {"unknown_payment"})
        source = self.payments[c["payment"]]["from"]
        refuse(self.closed_errors([source]) | self.owner_errors(source, c))
        del self.payments[c["payment"]]

    def do_payments(self, c):
        ordered = sorted(self.payments.items(), reverse=True)
        return {"payments": [{"payment": number, **payment} for number, payment in ordered]}

    def do_rename(self, c):
        old, new = c["account"], named(c["name"])
        self.check_names([old])
        refuse(({"exists"} if new in self.accounts else set()) | ({"reserved"} if old == "bank" else set())
               | self.closed_errors([old]) | self.owner_errors(old, c))
        self.accounts[new] = self.accounts.pop(old)
        self.holds = {n: (new if a == old else a, m) for n, (a, m) in self.holds.items()}
        for payment in self.payments.values():
            for side in ("from", "to"):
                if payment[side] == old:
                    payment[side] = new

    def do_set_owner(self, c):
        owner = None if c["owner"] is None else named(c["owner"])
        account = self.setting(c)
        before, account.owner = account.owner, owner
        return {"before": before}

    def do_set_minimum(self, c):
        refuse(set() if whole(c["amount"], 0) else {"bad_amount"})
        self.check_names([c["account"]])
        refuse({"reserved"} if c["account"] == "bank" else set())
        account = self.setting(c)
        refuse({"insufficient"} if c["amount"] and account.balance - self.held(account) < c["amount"] else set())
        before, account.minimum = account.minimum, c["amount"]
        return {"before": before}

    def do_split(self, c):
        weights = [t["weight"] for t in c["to"]]
        refuse(set() if whole(c["amount"], 1) and all(whole(w, 1) for w in weights) else {"bad_amount"})
        source, targets, amount = c["from"], [t["account"] for t in c["to"]], c["amount"]
        self.check_names([source, *targets])
        fee = self.fee("transfer", source, amount)
        shares = [amount * w // sum(weights) for w in weights]
        by_loss = sorted(range(len(weights)), key=lambda i: (-(amount * weights[i] % sum(weights)), i))
        for i in by_loss[: amount - sum(shares)]:
            shares[i] += 1
        refuse(({"same_account"} if len({source, *targets}) <= len(targets) else set())
               | self.closed_errors([source, *targets]) | self.owner_errors(source, c)
               | self.leaving_errors(source, amount, fee) | self.frozen_errors([source], [*targets] + (["bank"] if fee else [])))
        self.record(source, "split", -amount)
        for target, share in zip(targets, shares):
            self.record(target, "split", share)
        self.charge(source, fee)
        return {"shares": shares, "left": self.left(source)}

    def do_summary(self, c):
        refuse(set() if 1 <= c["day"] <= self.day else {"bad_day"})
        rows = []
        for name in self.listed():
            entries = self.accounts[name].entries
            today = [e for e in entries if e["day"] == c["day"]]
            before = [e["balance"] for e in entries if e["day"] < c["day"]]
            start = before[-1] if before else 0
            fees = -sum(e["amount"] for e in today if e["kind"] == "fee" and e["amount"] < 0)
            rows.append({"account": name, "start": start, "in": sum(e["amount"] for e in today if e["amount"] > 0),
                         "out": -sum(e["amount"] for e in today if e["amount"] < 0) - fees, "fees": fees,
                         "end": today[-1]["balance"] if today else start})
        return {"accounts": rows}
