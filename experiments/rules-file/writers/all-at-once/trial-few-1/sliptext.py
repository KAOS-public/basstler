"""A slip written as text."""


def _money(cents):
    units, rest = divmod(abs(cents), 100)
    return f"{'-' if cents < 0 else ''}{units}.{rest:02d}"


def _money_lines(pairs):
    return [f"{label}: {_money(cents)}" for label, cents in pairs if cents]


def _minus(pairs):
    return [(label, -cents) for label, cents in pairs]


def render(slip):
    time_pay = [
        ("Base", slip["base"]),
        ("Overtime", slip["overtime"]),
        ("Holiday", slip["holiday_pay"]),
        ("Leave", slip["leave_pay"]),
    ]
    withheld = [("Pension", slip["pension"]), ("Tax", slip["tax"])]
    lines = [f"Pay slip {slip['employee']} {slip['month']}"]
    lines += _money_lines(time_pay + slip["extras"])
    lines.append(f"Gross: {_money(slip['gross'])}")
    lines += _money_lines(_minus(withheld + slip["deductions"]))
    lines += _money_lines([("Advance", slip["advance"])])
    lines.append(f"Net: {_money(slip['net'])}")
    lines += _money_lines([("Carried", slip["carried"])])
    if slip["banked_minutes"]:
        hours, minutes = divmod(slip["banked_minutes"], 60)
        lines.append(f"Banked: {hours}:{minutes:02d}")
    return "\n".join(lines)
