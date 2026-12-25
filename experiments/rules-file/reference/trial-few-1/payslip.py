"""Pay slips from worked hours, wages, extra pay and deductions.

All money is in whole cents and all time in whole minutes. The environment
variable ``REFERENCE_STEP`` (default 24) selects after which requirement the
module behaves.
"""

import copy
import datetime
import os
import re
from dataclasses import dataclass, field
from fractions import Fraction

STEP = int(os.environ.get("REFERENCE_STEP", "24"))

FIRST_YEAR = 2000
LAST_YEAR = 2099
DAY_MINUTES = 1440
ORDINARY_DAY_MINUTES = 480
LEAVE_DAY_MINUTES = 480
BREAK_AFTER_MINUTES = 360
BREAK_MINUTES = 30
MAXIMUM_INSTALMENTS = 24

# The requirement from which on each later key is part of the slip.
SLIP_KEY_STEPS = {
    "extras": 2,
    "deductions": 3,
    "overtime_minutes": 4,
    "overtime": 4,
    "tax": 6,
    "holiday_minutes": 9,
    "holiday_pay": 9,
    "carried": 10,
    "taxable": 12,
    "leave_minutes": 13,
    "leave_pay": 13,
    "advance": 17,
    "pension": 19,
    "banked_minutes": 22,
}


# %% errors


class PayError(Exception):
    """Base of all errors of this module."""


class InvalidValue(PayError):
    """An argument has the wrong type, form or range."""


class DuplicateEmployee(PayError):
    """The employee's name is already taken."""


class UnknownEmployee(PayError):
    """No employee has this name."""


class DayFull(PayError):
    """A date would get more minutes than it may have."""


class MonthClosed(PayError):
    """The month can no longer be changed."""


class LeaveExceeded(PayError):
    """More leave than the year's allowance."""


class EmploymentEnded(PayError):
    """The employee's last day conflicts with the call."""


# %% checks of arguments


def check_integer(value, lowest, highest=None):
    """Raise unless the value is an integer within the limits."""
    if not isinstance(value, int) or isinstance(value, bool):
        raise InvalidValue(f"not an integer: {value!r}")
    if value < lowest or (highest is not None and value > highest):
        raise InvalidValue(f"out of range: {value}")


def check_text(value):
    """Raise unless the value is a non-empty string."""
    if not isinstance(value, str) or not value:
        raise InvalidValue(f"not a non-empty text: {value!r}")


def check_year(value):
    """Raise unless the value is a supported calendar year."""
    check_integer(value, FIRST_YEAR, LAST_YEAR)


def check_month(value):
    """Raise unless the value is a month ``YYYY-MM``."""
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}", value):
        raise InvalidValue(f"not a month: {value!r}")
    check_year(int(value[:4]))
    check_integer(int(value[5:]), 1, 12)


def check_date(value):
    """Raise unless the value is a real day ``YYYY-MM-DD``."""
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value
    ):
        raise InvalidValue(f"not a date: {value!r}")
    check_month(value[:7])
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        raise InvalidValue(f"not a real date: {value!r}") from None


def check_bands(bands):
    """Raise unless the value is a complete tax table."""
    if not isinstance(bands, list) or not bands:
        raise InvalidValue("the tax bands must be a non-empty list")
    previous = None
    for band in bands:
        if not isinstance(band, list) or len(band) != 2:
            raise InvalidValue(f"not a tax band: {band!r}")
        start, percent = band
        check_integer(start, 0)
        check_integer(percent, 0, 100)
        if previous is None and start != 0:
            raise InvalidValue("the first tax band must start at 0")
        if previous is not None and start <= previous:
            raise InvalidValue("the tax bands must ascend")
        previous = start


# %% arithmetic


def round_half_up(value):
    """Round a non-negative exact amount to whole cents."""
    return int(value + Fraction(1, 2))


def percent_of(amount, percent):
    """Percentage of an amount in whole cents."""
    return round_half_up(Fraction(amount * percent, 100))


def month_of(date):
    """Month a date lies in."""
    return date[:7]


def month_number(month):
    """Count of months since year 0, for arithmetic on months."""
    return int(month[:4]) * 12 + int(month[5:]) - 1


def month_from_number(number):
    """Inverse of :func:`month_number`."""
    return f"{number // 12:04d}-{number % 12 + 1:02d}"


def next_month(month):
    """The calendar month after this one."""
    return month_from_number(month_number(month) + 1)


def money_text(cents):
    """Non-negative cents as units with two decimals."""
    return f"{cents // 100}.{cents % 100:02d}"


# %% records


@dataclass
class Extra:
    """Extra pay in one month."""

    month: str
    label: str
    amount: int
    taxfree: bool = False


@dataclass
class Deduction:
    """A fixed deduction in one month."""

    month: str
    label: str
    amount: int


@dataclass
class Advance:
    """Money paid early and paid back in instalments."""

    month: str
    amount: int
    instalments: int

    def due_in(self, month):
        """Instalment planned for a month, 0 if there is none."""
        position = month_number(month) - month_number(self.month)
        if position < 1 or position > self.instalments:
            return 0
        share = self.amount // self.instalments
        if position == self.instalments:
            return share + self.amount % self.instalments
        return share

    def due_from(self, month):
        """Sum of the instalments planned for a month and all later ones."""
        position = month_number(month) - month_number(self.month)
        if position > self.instalments:
            return 0
        already_due = max(position - 1, 0) * (self.amount // self.instalments)
        return self.amount - already_due


@dataclass
class Employee:
    """Everything recorded for one employee."""

    name: str
    first_wage: int
    wages: dict = field(default_factory=dict)
    worked: dict = field(default_factory=dict)
    leave: dict = field(default_factory=dict)
    extras: list = field(default_factory=list)
    deductions: list = field(default_factory=list)
    percents: dict = field(default_factory=dict)
    advances: list = field(default_factory=list)
    allowances: dict = field(default_factory=dict)
    pension: int = 0
    bank_start: str | None = None
    last_day: str | None = None
    closed_slips: dict = field(default_factory=dict)
    given_time_pay: dict = field(default_factory=dict)

    def wage_on(self, date):
        """Wage in cents per hour that holds on a date."""
        starts = [start for start in self.wages if start <= date]
        return self.wages[max(starts)] if starts else self.first_wage

    def first_month(self):
        """Earliest month with any record, or None."""
        months = [month_of(date) for date in (*self.worked, *self.leave)]
        for records in (self.extras, self.deductions, self.advances):
            months.extend(record.month for record in records)
        if self.last_day is not None:
            months.append(month_of(self.last_day))
        return min(months, default=None)

    def banks_on(self, date):
        """Whether overtime on a date becomes leave instead of pay."""
        return self.bank_start is not None and date >= self.bank_start

    def is_last_month(self, month):
        """Whether the last day lies in this month."""
        return self.last_day is not None and month_of(self.last_day) == month

    def advance_due(self, advance, month):
        """What of an advance is to be paid back in a month."""
        if self.last_day is None or month < month_of(self.last_day):
            return advance.due_in(month)
        if self.is_last_month(month):
            return advance.due_from(month)
        return 0

    def check_not_after_last_day(self, date):
        """Raise if the date lies after the last day."""
        if self.last_day is not None and date > self.last_day:
            raise EmploymentEnded(f"{self.name} left on {self.last_day}")


@dataclass
class TimePay:
    """Minutes of one month and what they are paid."""

    minutes: int = 0
    base: int = 0
    overtime_minutes: int = 0
    overtime: int = 0
    holiday_minutes: int = 0
    holiday_pay: int = 0
    leave_minutes: int = 0
    leave_pay: int = 0
    banked_minutes: int = 0

    @property
    def total(self):
        """All pay for time in cents."""
        return self.base + self.overtime + self.holiday_pay + self.leave_pay


# %% payroll


class Payroll:
    """Employees of one company and their pay."""

    def __init__(self):
        self._employees = {}
        self._holidays = set()
        self._bands = [[0, 0]]
        self._attendance = None
        self._last_closed = ""

    # %% employees and time

    def add_employee(self, name, wage):
        """Add an employee with a wage in cents per hour."""
        check_text(name)
        check_integer(wage, 1)
        if name in self._employees:
            raise DuplicateEmployee(name)
        self._employees[name] = Employee(name, wage)

    def set_wage(self, name, date, wage):
        """Set the wage from a date on; closed months lead to back pay."""
        check_text(name)
        check_date(date)
        check_integer(wage, 1)
        employee = self._employee(name)
        if STEP < 20:
            self._check_open(month_of(date))
        employee.wages[date] = wage
        self._add_back_pay(employee)

    def log(self, name, date, minutes):
        """Record worked minutes."""
        check_text(name)
        check_date(date)
        check_integer(minutes, 1, DAY_MINUTES)
        employee = self._employee(name)
        self._check_open(month_of(date))
        employee.check_not_after_last_day(date)
        total = employee.worked.get(date, 0) + minutes
        if total + employee.leave.get(date, 0) > DAY_MINUTES:
            raise DayFull(date)
        employee.worked[date] = total

    def add_holiday(self, date):
        """Make a date a public holiday for everyone."""
        check_date(date)
        self._check_open(month_of(date))
        self._holidays.add(date)

    def set_time_bank(self, name, date):
        """Turn overtime from a date on into leave."""
        check_text(name)
        check_date(date)
        employee = self._employee(name)
        self._check_open(month_of(date))
        employee.bank_start = min(date, employee.bank_start or date)

    def end_employment(self, name, date):
        """Set the last day of an employee."""
        check_text(name)
        check_date(date)
        employee = self._employee(name)
        self._check_open(month_of(date))
        employee.check_not_after_last_day("9999")
        later_time = any(day > date for day in (*employee.worked, *employee.leave))
        later_advance = any(
            advance.month > month_of(date) for advance in employee.advances
        )
        if later_time or later_advance:
            raise EmploymentEnded(f"{name} has records after {date}")
        employee.last_day = date

    # %% leave

    def log_leave(self, name, date, minutes):
        """Record paid leave."""
        check_text(name)
        check_date(date)
        check_integer(minutes, 1, LEAVE_DAY_MINUTES)
        employee = self._employee(name)
        self._check_open(month_of(date))
        employee.check_not_after_last_day(date)
        total = employee.leave.get(date, 0) + minutes
        if (
            total > LEAVE_DAY_MINUTES
            or total + employee.worked.get(date, 0) > DAY_MINUTES
        ):
            raise DayFull(date)
        left = self._leave_left(employee, int(date[:4]))
        if left is not None and date not in self._holidays and minutes > left:
            raise LeaveExceeded(date)
        employee.leave[date] = total

    def set_leave(self, name, year, minutes):
        """Set the leave allowance of a calendar year."""
        check_text(name)
        check_year(year)
        check_integer(minutes, 0)
        employee = self._employee(name)
        used = self._leave_used(employee, year)
        if used > minutes + self._banked_in_year(employee, year):
            raise LeaveExceeded(f"{used} minutes are already used")
        employee.allowances[year] = minutes

    def leave_left(self, name, year):
        """Minutes of leave left in a year, None without an allowance."""
        check_text(name)
        check_year(year)
        return self._leave_left(self._employee(name), year)

    def _leave_left(self, employee, year):
        if year not in employee.allowances:
            return None
        return (
            employee.allowances[year]
            + self._banked_in_year(employee, year)
            - self._leave_used(employee, year)
        )

    def _leave_used(self, employee, year):
        return sum(
            minutes
            for date, minutes in employee.leave.items()
            if int(date[:4]) == year and date not in self._holidays
        )

    def _banked_in_year(self, employee, year):
        if employee.bank_start is None:
            return 0
        return sum(
            self._time_pay(employee, f"{year}-{number:02d}").banked_minutes
            for number in range(1, 13)
        )

    # %% extra pay and deductions

    def add_extra(self, name, month, label, amount, taxfree=False):
        """Give extra pay in one month."""
        check_text(name)
        check_month(month)
        check_text(label)
        check_integer(amount, 1)
        if not isinstance(taxfree, bool):
            raise InvalidValue(f"not True or False: {taxfree!r}")
        employee = self._employee(name)
        self._check_open(month)
        employee.extras.append(Extra(month, label, amount, taxfree))

    def add_deduction(self, name, month, label, amount):
        """Take a fixed amount off the pay of one month."""
        check_text(name)
        check_month(month)
        check_text(label)
        check_integer(amount, 1)
        employee = self._employee(name)
        self._check_open(month)
        employee.deductions.append(Deduction(month, label, amount))

    def set_percent(self, name, label, percent):
        """Set a standing deduction in percent of gross; 0 removes it."""
        check_text(name)
        check_text(label)
        check_integer(percent, 0, 100)
        employee = self._employee(name)
        if percent == 0:
            employee.percents.pop(label, None)
        else:
            employee.percents[label] = percent

    def pay_advance(self, name, month, amount, instalments):
        """Pay money early, to be paid back from the next month on."""
        check_text(name)
        check_month(month)
        check_integer(amount, 1)
        check_integer(instalments, 1, MAXIMUM_INSTALMENTS)
        if instalments > amount:
            raise InvalidValue("more instalments than cents")
        employee = self._employee(name)
        self._check_open(month)
        if employee.last_day is not None and month > month_of(employee.last_day):
            raise EmploymentEnded(f"{name} left on {employee.last_day}")
        employee.advances.append(Advance(month, amount, instalments))

    # %% settings

    def set_tax(self, bands):
        """Replace the tax table."""
        check_bands(bands)
        self._bands = copy.deepcopy(bands)

    def set_pension(self, name, percent):
        """Set the pension contribution, taken before tax."""
        check_text(name)
        check_integer(percent, 0, 100)
        self._employee(name).pension = percent

    def set_attendance_bonus(self, days, amount):
        """Set the bonus for working on enough dates of a month."""
        check_integer(days, 1, 31)
        check_integer(amount, 1)
        self._attendance = (days, amount)

    # %% closing

    def close(self, month):
        """Close a month and all before it."""
        check_month(month)
        if month == f"{LAST_YEAR}-12":
            raise InvalidValue("the last month cannot be closed")
        self._check_open(month)
        for employee in self._employees.values():
            for slip in self._open_slips(employee, month):
                employee.closed_slips[slip["month"]] = slip
                time_pay = self._time_pay(employee, slip["month"])
                employee.given_time_pay[slip["month"]] = time_pay.total
        self._last_closed = month

    def _add_back_pay(self, employee):
        total = 0
        for month, given in employee.given_time_pay.items():
            time_pay = self._time_pay(employee, month).total
            if time_pay > given:
                total += time_pay - given
                employee.given_time_pay[month] = time_pay
        if total:
            month = next_month(self._last_closed)
            employee.extras.append(Extra(month, "back pay", total))

    # %% results

    def slip(self, name, month):
        """The pay slip of one employee for one month."""
        slip = self._full_slip(name, month)
        return {
            key: value
            for key, value in slip.items()
            if SLIP_KEY_STEPS.get(key, 1) <= STEP
        }

    def year_totals(self, name, year):
        """Sums of the twelve slips of a calendar year."""
        check_text(name)
        check_year(year)
        self._employee(name)
        slips = [
            self._full_slip(name, f"{year}-{number:02d}") for number in range(1, 13)
        ]
        totals = {"employee": name, "year": year}
        for key in ("gross", "pension", "tax", "advance", "net"):
            totals[key] = sum(slip[key] for slip in slips)
        totals["deductions"] = sum(
            taken for slip in slips for _, taken in slip["deductions"]
        )
        totals["carried"] = slips[-1]["carried"]
        return totals

    def slip_text(self, name, month):
        """The pay slip as text, one value a line."""
        slip = self._full_slip(name, month)
        lines = [
            ("Base", "", slip["base"]),
            ("Overtime", "", slip["overtime"]),
            ("Holiday", "", slip["holiday_pay"]),
            ("Leave", "", slip["leave_pay"]),
        ]
        lines += [(label, "", amount) for label, amount in slip["extras"]]
        gross_position = len(lines)
        lines.append(("Gross", "", slip["gross"]))
        lines.append(("Pension", "-", slip["pension"]))
        lines.append(("Tax", "-", slip["tax"]))
        lines += [(label, "-", taken) for label, taken in slip["deductions"]]
        lines.append(("Advance", "", slip["advance"]))
        net_position = len(lines)
        lines.append(("Net", "", slip["net"]))
        lines.append(("Carried", "", slip["carried"]))
        text = [f"Pay slip {name} {month}"]
        for position, (label, sign, cents) in enumerate(lines):
            if cents or position in (gross_position, net_position):
                text.append(f"{label}: {sign}{money_text(cents)}")
        banked = slip["banked_minutes"]
        if banked:
            text.append(f"Banked: {banked // 60}:{banked % 60:02d}")
        return "\n".join(text)

    # %% calculation

    def _full_slip(self, name, month):
        check_text(name)
        check_month(month)
        employee = self._employee(name)
        if month in employee.closed_slips:
            return copy.deepcopy(employee.closed_slips[month])
        slips = self._open_slips(employee, month)
        # Without any record up to this month there is nothing to carry.
        return slips[-1] if slips else self._work_out(employee, month, 0)

    def _open_slips(self, employee, last):
        """Slips from the first open month with records up to a month."""
        first = employee.first_month()
        if first is None:
            return []
        carried = 0
        if self._last_closed:
            closed = employee.closed_slips.get(self._last_closed)
            carried = closed["carried"] if closed else 0
            first = max(first, next_month(self._last_closed))
        slips = []
        for number in range(month_number(first), month_number(last) + 1):
            slip = self._work_out(employee, month_from_number(number), carried)
            carried = slip["carried"]
            slips.append(slip)
        return slips

    def _work_out(self, employee, month, carried_in):
        """The slip of one month, given what the month before carried."""
        time_pay = self._time_pay(employee, month)
        extras = self._extras(employee, month)
        gross = time_pay.total + sum(extra.amount for extra in extras)
        taxfree = sum(extra.amount for extra in extras if extra.taxfree)
        pension = percent_of(gross - taxfree, employee.pension)
        taxable = gross - taxfree - pension
        tax = self._tax(taxable)
        due = self._deductions_due(employee, month, gross, carried_in)
        available = gross - pension - tax
        if STEP < 10:
            taken = due
        else:
            taken = self._take(due, available)
        taken_sum = sum(amount for _, amount in taken)
        advance = sum(
            advance.amount for advance in employee.advances if advance.month == month
        )
        return {
            "employee": employee.name,
            "month": month,
            "minutes": time_pay.minutes,
            "base": time_pay.base,
            "overtime_minutes": time_pay.overtime_minutes,
            "overtime": time_pay.overtime,
            "banked_minutes": time_pay.banked_minutes,
            "holiday_minutes": time_pay.holiday_minutes,
            "holiday_pay": time_pay.holiday_pay,
            "leave_minutes": time_pay.leave_minutes,
            "leave_pay": time_pay.leave_pay,
            "extras": [[extra.label, extra.amount] for extra in extras],
            "gross": gross,
            "pension": pension,
            "taxable": taxable,
            "tax": tax,
            "deductions": taken,
            "advance": advance,
            "net": available - taken_sum + advance,
            "carried": sum(amount for _, amount in due) - taken_sum,
        }

    def _time_pay(self, employee, month):
        """Minutes and pay for time of a month, with the wages now set."""
        result = TimePay()
        base = overtime = holiday = leave = Fraction(0)
        banked = 0
        for date, logged in employee.worked.items():
            if month_of(date) != month:
                continue
            minutes = self._paid_minutes(logged)
            wage = Fraction(employee.wage_on(date), 60)
            result.minutes += minutes
            if date in self._holidays:
                result.holiday_minutes += minutes
                holiday += minutes * wage * 2
                continue
            above = max(minutes - ORDINARY_DAY_MINUTES, 0) if STEP >= 4 else 0
            result.overtime_minutes += above
            base += (minutes - above) * wage
            if employee.banks_on(date):
                banked += above
            else:
                overtime += above * wage * Fraction(3, 2)
        for date, minutes in employee.leave.items():
            if month_of(date) == month:
                result.leave_minutes += minutes
                leave += minutes * Fraction(employee.wage_on(date), 60)
        result.base = round_half_up(base)
        result.overtime = round_half_up(overtime)
        result.holiday_pay = round_half_up(holiday)
        result.leave_pay = round_half_up(leave)
        result.banked_minutes = banked * 3 // 2
        return result

    @staticmethod
    def _paid_minutes(logged):
        """Minutes that count of a date's logged minutes."""
        if 8 <= STEP < 15 and logged > BREAK_AFTER_MINUTES:
            return logged - BREAK_MINUTES
        return logged

    def _extras(self, employee, month):
        """Extra pay of a month, automatic entries last."""
        extras = [extra for extra in employee.extras if extra.month == month]
        if self._attendance is not None:
            days, amount = self._attendance
            if sum(month_of(date) == month for date in employee.worked) >= days:
                extras.append(Extra(month, "attendance", amount))
        if employee.is_last_month(month):
            payout = self._leave_payout(employee)
            if payout:
                extras.append(Extra(month, "leave payout", payout))
        return extras

    def _leave_payout(self, employee):
        """Pay for the leave left on the last day."""
        left = self._leave_left(employee, int(employee.last_day[:4]))
        if left is None or left <= 0:
            return 0
        return round_half_up(Fraction(left * employee.wage_on(employee.last_day), 60))

    def _tax(self, taxable):
        """Tax by the bands on the taxable amount."""
        hundredths = 0
        for position, (start, percent) in enumerate(self._bands):
            end = taxable
            if position + 1 < len(self._bands):
                end = min(end, self._bands[position + 1][0])
            hundredths += max(end - start, 0) * percent
        return round_half_up(Fraction(hundredths, 100))

    def _deductions_due(self, employee, month, gross, carried_in):
        """All deductions of a month in the order they are taken."""
        due = []
        if carried_in:
            due.append(["carried over", carried_in])
        for label, percent in employee.percents.items():
            amount = percent_of(gross, percent)
            if amount:
                due.append([label, amount])
        for deduction in employee.deductions:
            if deduction.month == month:
                due.append([deduction.label, deduction.amount])
        for advance in employee.advances:
            amount = employee.advance_due(advance, month)
            if amount:
                due.append(["advance", amount])
        return due

    @staticmethod
    def _take(due, available):
        """What each deduction gets when only the available sum can be taken."""
        taken = []
        for label, amount in due:
            part = min(amount, available)
            available -= part
            taken.append([label, part])
        return taken

    # %% state checks

    def _employee(self, name):
        if name not in self._employees:
            raise UnknownEmployee(name)
        return self._employees[name]

    def _check_open(self, month):
        if month <= self._last_closed:
            raise MonthClosed(month)


if STEP >= 18:
    del Payroll.set_attendance_bonus
