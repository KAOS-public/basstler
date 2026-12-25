"""The errors of the payroll; payslip offers them to its users."""


class PayError(Exception):
    pass


class InvalidValue(PayError):
    pass


class DuplicateEmployee(PayError):
    pass


class UnknownEmployee(PayError):
    pass


class MonthClosed(PayError):
    pass


class EmploymentEnded(PayError):
    pass


class DayFull(PayError):
    pass


class LeaveExceeded(PayError):
    pass
