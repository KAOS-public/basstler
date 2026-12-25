"""Pay slips from hours and wage. All money is in cents."""

import copy

import calc
import checks
import months
import sliptext
from employee import Employee
from payerrors import (
    DayFull,
    DuplicateEmployee,
    EmploymentEnded,
    InvalidValue,
    LeaveExceeded,
    MonthClosed,
    PayError,
    UnknownEmployee,
)

MAX_DATE_MINUTES = 1440
MAX_LEAVE_MINUTES = 480
TOTAL_KEYS = ("gross", "pension", "tax", "advance", "net")


class Payroll:
    def __init__(self):
        self._employees = {}
        self._holidays = set()
        self._bands = [[0, 0]]
        self._closed = None  # the last closed month

    # Employees and their settings

    def add_employee(self, name, wage):
        checks.text(name)
        checks.integer(wage, 1)
        if name in self._employees:
            raise DuplicateEmployee(name)
        self._employees[name] = Employee(name, wage)

    def set_wage(self, name, date, wage):
        checks.text(name)
        checks.date(date)
        checks.integer(wage, 1)
        employee = self._employee(name)
        employee.wage_changes[date] = wage
        self._add_back_pay(employee)

    def set_percent(self, name, label, percent):
        checks.text(name)
        checks.text(label)
        checks.integer(percent, 0, 100)
        percents = self._employee(name).percents
        if percent:
            percents[label] = percent
        else:
            percents.pop(label, None)

    def set_pension(self, name, percent):
        checks.text(name)
        checks.integer(percent, 0, 100)
        self._employee(name).pension = percent

    def set_time_bank(self, name, date):
        checks.text(name)
        checks.date(date)
        employee = self._employee(name)
        self._require_open(date[:7])
        employee.bank_start = min(date, employee.bank_start or date)

    def end_employment(self, name, date):
        checks.text(name)
        checks.date(date)
        employee = self._employee(name)
        self._require_open(date[:7])
        if (
            employee.last_day
            or employee.has_minutes_after(date)
            or employee.has_advance_after(date[:7])
        ):
            raise EmploymentEnded(name)
        employee.last_day = date

    # Settings for all employees

    def set_tax(self, bands):
        checks.tax_bands(bands)
        self._bands = copy.deepcopy(bands)

    def add_holiday(self, date):
        checks.date(date)
        self._require_open(date[:7])
        self._holidays.add(date)

    # Hours and leave

    def log(self, name, date, minutes):
        employee = self._check_minutes(name, date, minutes, MAX_DATE_MINUTES)
        self._require_room(employee, date, minutes)
        employee.add_minutes(employee.work, date, minutes)

    def log_leave(self, name, date, minutes):
        employee = self._check_minutes(name, date, minutes, MAX_LEAVE_MINUTES)
        if employee.minutes_on(employee.leave, date) + minutes > MAX_LEAVE_MINUTES:
            raise DayFull(date)
        self._require_room(employee, date, minutes)
        self._require_allowance(employee, date, minutes)
        employee.add_minutes(employee.leave, date, minutes)

    def set_leave(self, name, year, minutes):
        checks.text(name)
        checks.year(year)
        checks.integer(minutes, 0)
        employee = self._employee(name)
        if self._leave_used(employee, year) > minutes + self._banked(employee, year):
            raise LeaveExceeded(name)
        employee.allowances[year] = minutes

    def leave_left(self, name, year):
        checks.text(name)
        checks.year(year)
        return self._left(self._employee(name), year)

    # Money in one month

    def add_extra(self, name, month, label, amount, taxfree=False):
        self._check_entry(name, month, label, amount)
        checks.boolean(taxfree)
        employee = self._open_employee(name, month)
        employee.extras.setdefault(month, []).append((label, amount, taxfree))

    def add_deduction(self, name, month, label, amount):
        self._check_entry(name, month, label, amount)
        employee = self._open_employee(name, month)
        employee.deductions.setdefault(month, []).append((label, amount))

    def pay_advance(self, name, month, amount, instalments):
        checks.text(name)
        checks.month(month)
        checks.integer(amount, 1)
        checks.integer(instalments, 1, min(24, amount))
        employee = self._open_employee(name, month)
        self._require_employed(employee, month)
        employee.advances.append((month, amount, instalments))

    # Slips

    def close(self, month):
        checks.month(month)
        checks.require(month != "2099-12")
        self._require_open(month)
        for employee in self._employees.values():
            self._freeze(employee, month)
        self._closed = month

    def slip(self, name, month):
        checks.text(name)
        checks.month(month)
        return self._slip(self._employee(name), month)

    def slip_text(self, name, month):
        return sliptext.render(self.slip(name, month))

    def year_totals(self, name, year):
        checks.text(name)
        checks.year(year)
        employee = self._employee(name)
        slips = [self._slip(employee, month) for month in months.of_year(year)]
        totals = {key: sum(slip[key] for slip in slips) for key in TOTAL_KEYS}
        totals["deductions"] = sum(
            amount for slip in slips for _, amount in slip["deductions"]
        )
        totals["carried"] = slips[-1]["carried"]
        return {"employee": name, "year": year, **totals}

    # Checks

    def _employee(self, name):
        if name not in self._employees:
            raise UnknownEmployee(name)
        return self._employees[name]

    def _is_closed(self, month):
        return self._closed is not None and month <= self._closed

    def _require_open(self, month):
        if self._is_closed(month):
            raise MonthClosed(month)

    def _open_employee(self, name, month):
        employee = self._employee(name)
        self._require_open(month)
        return employee

    def _check_entry(self, name, month, label, amount):
        checks.text(name)
        checks.month(month)
        checks.text(label)
        checks.integer(amount, 1)

    def _check_minutes(self, name, date, minutes, most):
        """The checks that log and log_leave share; returns the employee."""
        checks.text(name)
        checks.date(date)
        checks.integer(minutes, 1, most)
        employee = self._open_employee(name, date[:7])
        self._require_employed(employee, date)
        return employee

    def _require_employed(self, employee, when):
        """Refuses a date or month after that of the last day."""
        if employee.last_day and when > employee.last_day[: len(when)]:
            raise EmploymentEnded(employee.name)

    def _require_room(self, employee, date, minutes):
        logged = sum(
            employee.minutes_on(records, date)
            for records in (employee.work, employee.leave)
        )
        if logged + minutes > MAX_DATE_MINUTES:
            raise DayFull(date)

    def _require_allowance(self, employee, date, minutes):
        left = self._left(employee, int(date[:4]))
        if date not in self._holidays and left is not None and minutes > left:
            raise LeaveExceeded(employee.name)

    # Leave account

    def _leave_used(self, employee, year):
        return sum(
            minutes
            for month in months.of_year(year)
            for date, minutes in employee.leave.get(month, {}).items()
            if date not in self._holidays
        )

    def _banked(self, employee, year):
        return sum(
            calc.time_pay(employee, month, self._holidays)["banked_minutes"]
            for month in months.of_year(year)
        )

    def _left(self, employee, year):
        if year not in employee.allowances:
            return None
        allowance = employee.allowances[year] + self._banked(employee, year)
        return allowance - self._leave_used(employee, year)

    # Building slips

    def _first_open(self):
        return months.following(self._closed) if self._closed else months.FIRST_MONTH

    def _open_slips(self, employee, last):
        """The slips of the open months up to last, each carrying to the next."""
        carried = employee.frozen.get(self._closed, {}).get("carried", 0)
        for month in months.span(self._first_open(), last):
            slip = self._build_slip(employee, month, carried)
            carried = slip["carried"]
            yield slip

    def _slip(self, employee, month):
        if not self._is_closed(month):
            *_, slip = self._open_slips(employee, month)
            return slip
        if month in employee.frozen:
            return copy.deepcopy(employee.frozen[month])
        # added after the closing: a slip without any pay
        return Payroll._empty_slip(employee.name, month)

    @staticmethod
    def _empty_slip(name, month):
        blank = Payroll()
        blank.add_employee(name, 1)
        return blank.slip(name, month)

    def _build_slip(self, employee, month, carried_in):
        values = calc.time_pay(employee, month, self._holidays)
        extras = employee.extras.get(month, []) + self._leave_payout(employee, month)
        gross = calc.total_time_pay(values) + sum(amount for _, amount, _ in extras)
        with_tax = gross - sum(amount for _, amount, free in extras if free)
        pension = calc.percent_of(with_tax, employee.pension)
        taxable = with_tax - pension
        tax = calc.tax(taxable, self._bands)
        wanted = self._wanted_deductions(employee, month, gross, carried_in)
        taken, carried = calc.take(wanted, gross - pension - tax)
        advance = employee.advance_paid(month)
        net = gross - pension - tax - sum(amount for _, amount in taken) + advance
        return {
            "employee": employee.name,
            "month": month,
            **values,
            "extras": [[label, amount] for label, amount, _ in extras],
            "gross": gross,
            "pension": pension,
            "taxable": taxable,
            "tax": tax,
            "deductions": taken,
            "carried": carried,
            "advance": advance,
            "net": net,
        }

    def _wanted_deductions(self, employee, month, gross, carried_in):
        carried = [("carried over", carried_in)] if carried_in else []
        percents = [
            (label, calc.percent_of(gross, percent))
            for label, percent in employee.percents.items()
        ]
        advances = [("advance", due) for due in employee.instalments_due(month)]
        return (
            carried
            + [entry for entry in percents if entry[1]]
            + employee.deductions.get(month, [])
            + advances
        )

    def _leave_payout(self, employee, month):
        """The extra for unused leave, as a list with at most one entry."""
        last_day = employee.last_day
        if not last_day or last_day[:7] != month:
            return []
        left = self._left(employee, int(month[:4])) or 0
        cents = calc.half_up(max(left, 0) * employee.wage_on(last_day), 60)
        return [("leave payout", cents, False)] if cents else []

    # Closing and back pay

    def _freeze(self, employee, last):
        for slip in self._open_slips(employee, last):
            month = slip["month"]
            employee.frozen[month] = slip
            if month in employee.work or month in employee.leave:
                employee.time_pay_given[month] = calc.total_time_pay(slip)

    def _add_back_pay(self, employee):
        total = 0
        for month, given in employee.time_pay_given.items():
            values = calc.time_pay(employee, month, self._holidays)
            now = calc.total_time_pay(values)
            if now > given:
                total += now - given
                employee.time_pay_given[month] = now
        if total:
            extras = employee.extras.setdefault(self._first_open(), [])
            extras.append(("back pay", total, False))
