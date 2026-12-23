"""What several test files share."""

OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


def transfer(run, source, target, amount):
    return run("transfer", **{"from": source, "to": target, "amount": amount})


def entries(run, account):
    return [
        (e["number"], e["kind"], e["amount"], e["balance"])
        for e in run("history", account=account)["entries"]
    ]


def balance(run, account="ann"):
    return run("balance", account=account)["balance"]
