"""Checks of the reference against the requirements, one process per step."""

import os
import subprocess
import sys

A = "Ana"
M = "2024-03"
CASES = []


def case(*steps):
    def add(function):
        CASES.append((function, steps or (24,)))
        return function

    return add


def ana(wage=2000):
    p = payslip.Payroll()
    p.add_employee(A, wage)
    return p


def raises(name, function, *arguments):
    try:
        function(*arguments)
    except Exception as error:
        assert type(error).__name__ == name, (name, repr(error))
    else:
        raise AssertionError(f"{name} not raised")


def has(p, month=M, **wanted):
    slip = p.slip(A, month)
    got = {key: slip[key] for key in wanted}
    assert got == wanted, (got, wanted)


@case(1)
def first():
    p = ana()
    p.log(A, "2024-03-01", 60)
    p.log(A, "2024-03-01", 30)
    assert p.slip(A, M) == {
        "employee": A, "month": M, "minutes": 90,
        "base": 3000, "gross": 3000, "net": 3000,
    }


@case(1, 24)
def first_errors():
    p = ana()
    raises("DuplicateEmployee", p.add_employee, A, 5)
    raises("InvalidValue", p.add_employee, A, 0)
    raises("InvalidValue", p.log, "Bo", "2024-02-30", 5)
    raises("InvalidValue", p.log, A, "2024-02-01", True)
    raises("UnknownEmployee", p.log, "Bo", "2024-02-01", 5)
    raises("InvalidValue", p.slip, "Bo", "2024-13")
    p.log(A, "2024-03-01", 1440)
    raises("DayFull", p.log, A, "2024-03-01", 1)


@case(3, 9)
def negative_net():
    p = ana()
    p.add_extra(A, M, "x", 3500)
    p.add_deduction(A, M, "d", 4000)
    has(p, net=-500, deductions=[["d", 4000]])
    assert "carried" not in p.slip(A, M)


@case(4, 24)
def overtime():
    p = ana()
    p.log(A, "2024-03-01", 540)
    if payslip.STEP == 4:
        has(p, minutes=540, overtime_minutes=60, base=16000, overtime=3000, gross=19000)


@case(5, 24)
def wages():
    p = ana(1000)
    p.set_wage(A, "2024-03-15", 1300)
    p.log(A, "2024-03-14", 1)
    p.log(A, "2024-03-15", 1)
    has(p, base=38)


@case(6, 24)
def tax():
    p = ana()
    p.set_tax([[0, 0], [10000, 20], [30000, 40]])
    p.add_extra(A, M, "x", 35000)
    has(p, tax=6000, net=29000)
    for bad in ([], [[1, 5]], [[0, 5], [0, 6]], [[0, 101]], [[0]], 5):
        raises("InvalidValue", p.set_tax, bad)


@case(7, 17)
def attendance():
    p = ana()
    p.set_attendance_bonus(2, 700)
    p.log(A, "2024-03-04", 60)
    has(p, extras=[])
    p.log(A, "2024-03-05", 60)
    p.add_extra(A, M, "bonus", 500)
    has(p, extras=[["bonus", 500], ["attendance", 700]])


@case(18, 24)
def attendance_gone():
    p = ana()
    raises("AttributeError", lambda: p.set_attendance_bonus(2, 700))


@case(9, 14)
def breaks():
    for logged, minutes, over in ((360, 360, 0), (361, 331, 0), (510, 480, 0), (570, 540, 60)):
        p = ana()
        p.log(A, "2024-03-01", logged)
        has(p, minutes=minutes, overtime_minutes=over)
    p.add_holiday("2024-03-01")
    has(p, minutes=540, holiday_minutes=540, overtime_minutes=0, base=0, holiday_pay=36000)


@case(15, 24)
def no_breaks():
    p = ana()
    p.log(A, "2024-03-01", 510)
    has(p, minutes=510, overtime_minutes=30, base=16000, overtime=1500)
    p.add_holiday("2024-03-01")
    has(p, holiday_minutes=510, holiday_pay=34000, overtime=0)


@case(10, 24)
def carrying():
    p = ana()
    p.add_extra(A, M, "x", 1000)
    p.add_deduction(A, M, "meals", 800)
    p.add_deduction(A, M, "tools", 500)
    has(p, deductions=[["meals", 800], ["tools", 200]], net=0, carried=300)
    has(p, "2024-04", deductions=[["carried over", 0]], carried=300)
    p.add_extra(A, "2025-02", "x", 1000)
    has(p, "2025-02", deductions=[["carried over", 300]], carried=0, net=700)
    has(p, "2025-03", deductions=[], net=0)
    has(p, "2024-02", deductions=[], carried=0)


@case(11, 24)
def percents():
    p = ana()
    p.add_extra(A, M, "x", 1000)
    p.add_deduction(A, M, "meals", 100)
    p.set_percent(A, "union", 5)
    p.set_percent(A, "club", 1)
    p.set_percent(A, "union", 6)
    has(p, deductions=[["union", 60], ["club", 10], ["meals", 100]])
    p.set_percent(A, "club", 0)
    p.set_percent(A, "none", 0)
    has(p, deductions=[["union", 60], ["meals", 100]])
    has(p, "2024-04", deductions=[])


@case(12, 24)
def taxfree():
    p = ana()
    p.set_tax([[0, 10]])
    p.log(A, "2024-03-01", 90)
    p.add_extra(A, M, "x", 500, True)
    has(p, gross=3500, taxable=3000, tax=300, net=3200)
    raises("InvalidValue", p.add_extra, A, M, "x", 5, 1)


@case(13, 24)
def leave():
    p = ana()
    p.log(A, "2024-03-01", 480)
    p.log_leave(A, "2024-03-01", 60)
    has(p, leave_minutes=60, leave_pay=2000, overtime_minutes=0)
    raises("DayFull", p.log_leave, A, "2024-03-01", 421)
    raises("DayFull", p.log, A, "2024-03-01", 901)
    p.add_holiday("2024-03-01")
    has(p, leave_pay=2000)


@case(14, 24)
def closing():
    p = ana()
    p.set_percent(A, "u", 10)
    p.log(A, "2024-03-01", 60)
    p.add_deduction(A, M, "d", 5000)
    before = p.slip(A, M)
    p.close(M)
    p.set_tax([[0, 50]])
    p.set_percent(A, "u", 50)
    assert p.slip(A, M) == before
    raises("MonthClosed", p.close, "2024-02")
    raises("MonthClosed", p.log, A, "2024-03-01", 1440)
    raises("MonthClosed", p.add_extra, A, "2020-01", "x", 5)
    raises("MonthClosed", p.add_holiday, "2024-03-31")
    raises("UnknownEmployee", p.log, "Bo", "2024-03-01", 1)
    raises("InvalidValue", p.close, "2099-12")
    has(p, "2024-04", deductions=[["carried over", 0]], carried=3200)
    p.close("2024-05")
    has(p, "2024-06", carried=3200)
    p.add_employee("Bo", 5)
    assert p.slip("Bo", M)["gross"] == 0


@case(14, 19)
def no_back_pay():
    p = ana()
    p.close(M)
    raises("MonthClosed", p.set_wage, A, "2024-03-01", 5)


@case(16, 24)
def allowance():
    p = ana()
    assert p.leave_left(A, 2024) is None
    p.set_leave(A, 2024, 600)
    p.log_leave(A, "2024-03-01", 480)
    assert p.leave_left(A, 2024) == 120
    raises("LeaveExceeded", p.log_leave, A, "2024-03-04", 121)
    raises("LeaveExceeded", p.set_leave, A, 2024, 479)
    p.add_holiday("2024-03-01")
    assert p.leave_left(A, 2024) == 600


@case(17, 24)
def advances():
    p = ana()
    p.pay_advance(A, M, 1000, 3)
    has(p, advance=1000, net=1000, gross=0, deductions=[])
    p.add_extra(A, "2024-04", "x", 400)
    p.add_extra(A, "2024-06", "x", 1000)
    p.add_deduction(A, "2024-04", "d", 100)
    has(p, "2024-04", deductions=[["d", 100], ["advance", 300]], carried=33)
    has(p, "2024-05", deductions=[["carried over", 0], ["advance", 0]], carried=366)
    has(p, "2024-06", deductions=[["carried over", 366], ["advance", 334]], net=300)
    raises("InvalidValue", p.pay_advance, A, M, 2, 3)


@case(19, 24)
def pension():
    p = ana(10000)
    p.log(A, "2024-03-01", 60)
    p.add_extra(A, M, "x", 1000, True)
    p.set_pension(A, 5)
    p.set_tax([[0, 10]])
    has(p, gross=11000, pension=500, taxable=9500, tax=950, net=9550)
    if payslip.STEP > 20:
        assert p.year_totals(A, 2024) == {
            "employee": A, "year": 2024, "gross": 11000, "pension": 500, "tax": 950,
            "deductions": 0, "advance": 0, "net": 9550, "carried": 0,
        }


@case(20, 24)
def back_pay():
    p = ana()
    p.log(A, "2024-03-01", 60)
    p.close(M)
    for wage in (2300, 2100, 2500):
        p.set_wage(A, "2024-03-01", wage)
    has(p, "2024-04", extras=[["back pay", 300], ["back pay", 200]], taxable=500)
    has(p, base=2000)
    p.log(A, "2024-04-02", 60)
    p.close("2024-04")
    p.set_wage(A, "2024-03-01", 2600)
    has(p, "2024-05", extras=[["back pay", 200]])


@case(22, 24)
def bank():
    p = ana()
    p.set_leave(A, 2024, 100)
    p.set_time_bank(A, "2024-03-05")
    p.set_time_bank(A, "2024-04-05")
    p.log(A, "2024-03-04", 540)
    p.log(A, "2024-03-05", 540)
    has(p, overtime_minutes=120, overtime=3000, banked_minutes=90, base=32000)
    assert p.leave_left(A, 2024) == 190
    p.log_leave(A, "2024-01-01", 190)
    raises("LeaveExceeded", p.log_leave, A, "2024-01-02", 1)
    p.set_leave(A, 2024, 100)
    raises("LeaveExceeded", p.set_leave, A, 2024, 99)
    p.add_holiday("2024-03-05")
    assert p.leave_left(A, 2024) == -90
    p.log_leave(A, "2024-03-05", 10)
    p.close(M)
    raises("MonthClosed", p.set_time_bank, A, "2024-03-31")


@case()
def text():
    p = ana()
    assert p.slip_text(A, M) == "Pay slip Ana 2024-03\nGross: 0.00\nNet: 0.00"
    p.set_time_bank(A, "2024-03-01")
    p.log(A, "2024-03-01", 540)
    p.log_leave(A, "2024-03-02", 60)
    p.add_extra(A, M, "gift", 5)
    p.set_pension(A, 10)
    p.set_tax([[0, 10]])
    p.pay_advance(A, M, 700, 1)
    p.add_deduction(A, M, "car", 20000)
    p.add_deduction(A, M, "tv", 5)
    # gross 18005, pension 1801, taxable 16204, tax 1620, left 14584
    assert p.slip_text(A, M).split("\n") == [
        "Pay slip Ana 2024-03", "Base: 160.00", "Leave: 20.00", "gift: 0.05",
        "Gross: 180.05", "Pension: -18.01", "Tax: -16.20", "car: -145.84",
        "Advance: 7.00", "Net: 7.00", "Carried: 54.21", "Banked: 1:30",
    ]


@case()
def ending():
    p = ana()
    p.set_leave(A, 2024, 30)
    p.set_time_bank(A, "2024-01-01")
    p.log(A, "2024-04-02", 500)
    p.pay_advance(A, M, 1000, 3)
    p.pay_advance(A, "2024-04", 500, 5)
    raises("EmploymentEnded", p.end_employment, A, "2024-04-01")
    raises("EmploymentEnded", p.end_employment, A, "2024-03-31")
    p.close(M)
    raises("MonthClosed", p.end_employment, A, "2024-03-31")
    p.end_employment(A, "2024-04-10")
    raises("EmploymentEnded", p.end_employment, A, "2024-04-20")
    raises("EmploymentEnded", p.log, A, "2024-04-11", 5)
    raises("EmploymentEnded", p.log_leave, A, "2024-04-11", 5)
    raises("EmploymentEnded", p.pay_advance, A, "2024-05", 5, 1)
    p.add_extra(A, "2024-04", "x", 5)
    has(p, "2024-04", extras=[["x", 5], ["leave payout", 2000]],
        deductions=[["advance", 1000], ["advance", 500]], advance=500)
    p.set_wage(A, "2024-04-10", 2600)
    has(p, "2024-04", extras=[["x", 5], ["leave payout", 2600]])
    assert p.leave_left(A, 2024) == 60
    has(p, "2024-05", deductions=[], extras=[])
    p.close("2024-04")
    p.set_leave(A, 2024, 5000)
    has(p, "2024-04", extras=[["x", 5], ["leave payout", 2600]])
    p.set_wage(A, "2024-04-02", 2300)
    has(p, "2024-05", extras=[["back pay", 2400]])


@case()
def ending_midway():
    p = ana()
    p.pay_advance(A, "2024-01", 1000, 3)
    p.end_employment(A, "2024-03-01")
    has(p, "2024-02", carried=333)
    has(p, "2024-03", deductions=[["carried over", 0], ["advance", 0]], carried=1000)
    has(p, "2024-04", deductions=[["carried over", 0]], carried=1000)


@case(1, 24)
def blank_name():
    p = payslip.Payroll()
    p.add_employee(" ", 60)
    assert p.slip(" ", M)["employee"] == " "


@case(2, 24)
def blank_label():
    p = ana()
    p.add_extra(A, M, " ", 5)
    has(p, extras=[[" ", 5]])
    if payslip.STEP >= 3:
        p.add_deduction(A, M, " ", 5)
        has(p, deductions=[[" ", 5]])


@case(6, 24)
def tuple_bands():
    p = ana()
    for bad in (((0, 5),), [(0, 5)], ([0, 5],)):
        raises("InvalidValue", p.set_tax, bad)


@case(11, 24)
def percent_set_again():
    p = ana()
    p.add_extra(A, M, "x", 100)
    for label, percent in ((" ", 1), ("b", 2), (" ", 0), (" ", 3)):
        p.set_percent(A, label, percent)
    has(p, deductions=[["b", 2], [" ", 3]])


@case(12, 24)
def taxfree_integers():
    p = ana()
    for bad in (0, 1):
        raises("InvalidValue", p.add_extra, A, M, "x", 5, bad)


@case(14, 24)
def returned_slip_changed():
    p = ana()
    p.add_extra(A, M, "x", 100)
    p.add_deduction(A, M, "d", 10)
    for _ in range(2):
        before = p.slip(A, M)
        changed = p.slip(A, M)
        changed["extras"][0][1] = 9
        changed["deductions"].clear()
        changed["net"] = 0
        assert p.slip(A, M) == before
        if M not in p._employees[A].closed_slips:
            p.close(M)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        for step in range(1, 25):
            subprocess.run(
                [sys.executable, __file__, "run"], check=True,
                env={**os.environ, "REFERENCE_STEP": str(step)},
            )
    else:
        import payslip

        count = 0
        for function, steps in CASES:
            # Two steps are the first and last at which the texts agree.
            if steps[0] <= payslip.STEP <= steps[-1]:
                function()
                count += 1
        print("step", payslip.STEP, "passed", count)
