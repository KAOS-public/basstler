"""The arithmetic of pay: rounding, time pay, tax and deductions."""

DAY_MINUTES = 480
TIME_PAY_KEYS = ("base", "overtime", "holiday_pay", "leave_pay")


def half_up(numerator, denominator):
    return (2 * numerator + denominator) // (2 * denominator)


def percent_of(amount, percent):
    return half_up(amount * percent, 100)


def _split_day(employee, date, minutes, holidays):
    """(ordinary, paid overtime, banked overtime, holiday) minutes of a date."""
    if date in holidays:
        return 0, 0, 0, minutes
    ordinary = min(minutes, DAY_MINUTES)
    over = minutes - ordinary
    if employee.is_banked(date):
        return ordinary, 0, over, 0
    return ordinary, over, 0, 0


def time_pay(employee, month, holidays):
    """The slip values that follow from worked and leave minutes."""
    minutes = [0, 0, 0, 0]
    cents = [0, 0, 0, 0]  # not yet divided or rounded
    for date, worked in employee.work.get(month, {}).items():
        wage = employee.wage_on(date)
        for kind, part in enumerate(_split_day(employee, date, worked, holidays)):
            minutes[kind] += part
            cents[kind] += part * wage
    ordinary, paid_over, banked, holiday = minutes
    leave = employee.leave.get(month, {})
    leave_cents = sum(m * employee.wage_on(date) for date, m in leave.items())
    return {
        "minutes": sum(minutes),
        "base": half_up(cents[0], 60),
        "overtime_minutes": paid_over + banked,
        "overtime": half_up(cents[1] * 3, 120),
        "banked_minutes": banked * 3 // 2,
        "holiday_minutes": holiday,
        "holiday_pay": half_up(cents[3] * 2, 60),
        "leave_minutes": sum(leave.values()),
        "leave_pay": half_up(leave_cents, 60),
    }


def total_time_pay(values):
    return sum(values[key] for key in TIME_PAY_KEYS)


def tax(amount, bands):
    ends = [start for start, _ in bands[1:]] + [amount]
    parts = (
        max(min(amount, end) - start, 0) * percent
        for (start, percent), end in zip(bands, ends)
    )
    return half_up(sum(parts), 100)


def take(wanted, available):
    """Takes (label, amount) deductions in order; returns them and the rest."""
    taken, carried = [], 0
    for label, amount in wanted:
        part = min(amount, available)
        available -= part
        carried += amount - part
        taken.append([label, part])
    return taken, carried
