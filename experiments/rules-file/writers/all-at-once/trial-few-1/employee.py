"""What is known about one employee."""

import months


class Employee:
    def __init__(self, name, wage):
        self.name = name
        self.wage = wage
        self.wage_changes = {}  # date -> wage
        self.work = {}  # month -> {date: minutes}
        self.leave = {}  # month -> {date: minutes}
        self.extras = {}  # month -> [(label, amount, taxfree)]
        self.deductions = {}  # month -> [(label, amount)]
        self.percents = {}  # label -> percent, in the order set
        self.pension = 0
        self.allowances = {}  # year -> minutes
        self.advances = []  # (month, amount, instalments), in call order
        self.bank_start = None
        self.last_day = None
        self.frozen = {}  # closed month -> slip
        self.time_pay_given = {}  # closed month -> cents

    def wage_on(self, date):
        earlier = [start for start in self.wage_changes if start <= date]
        return self.wage_changes[max(earlier)] if earlier else self.wage

    def is_banked(self, date):
        return self.bank_start is not None and date >= self.bank_start

    def minutes_on(self, records, date):
        """Minutes of self.work or self.leave on one date."""
        return records.get(date[:7], {}).get(date, 0)

    def add_minutes(self, records, date, minutes):
        days = records.setdefault(date[:7], {})
        days[date] = days.get(date, 0) + minutes

    def has_minutes_after(self, date):
        return any(
            day > date
            for records in (self.work, self.leave)
            for days in records.values()
            for day in days
        )

    def has_advance_after(self, month):
        return any(paid > month for paid, _, _ in self.advances)

    def advance_paid(self, month):
        return sum(amount for paid, amount, _ in self.advances if paid == month)

    def instalments_due(self, month):
        """The amount of each advance that is to be paid back in a month."""
        end = self.last_day and self.last_day[:7]
        if end and month > end:
            return []
        due = (self._due(advance, month, month == end) for advance in self.advances)
        return [amount for amount in due if amount]

    @staticmethod
    def _due(advance, month, all_remaining):
        paid, amount, count = advance
        passed = months.number(month) - months.number(paid)
        regular = amount // count
        if all_remaining:
            before = min(max(passed - 1, 0), count)
            return 0 if before == count else amount - before * regular
        if not 1 <= passed <= count:
            return 0
        return regular if passed < count else amount - (count - 1) * regular
