import pytest

import payslip as p

M = "2024-03"


def s(pay, month=M):
    return pay.slip("Ana", month)


def raises(error, call, *args):
    with pytest.raises(error):
        call(*args)


def test_hours_and_overtime(pay):
    assert pay.log("Ana", "2024-03-04", 540) is None
    slip = s(pay)
    assert (slip["minutes"], slip["overtime_minutes"], slip["base"]) == (540, 60, 16000)
    assert (slip["overtime"], slip["gross"], slip["net"]) == (3000, 19000, 19000)


def test_invalid_and_order_of_errors(pay):
    for args in [("", "2024-03-01", 1), ("Ana", "2024-02-30", 1),
                 ("Ana", "1999-01-01", 1), ("Ana", "2024-03-01", True),
                 ("Ana", "2024-03-01", 1441)]:
        raises(p.InvalidValue, pay.log, *args)
    raises(p.InvalidValue, pay.add_extra, "Bo", M, "x", 1, 1)
    raises(p.UnknownEmployee, pay.log, "Bo", "2024-03-01", 1)
    raises(p.DuplicateEmployee, pay.add_employee, "Ana", 1)
    pay.log("Ana", "2024-03-01", 1440)
    raises(p.DayFull, pay.log_leave, "Ana", "2024-03-01", 1)


def test_wage_change_rounds_once(pay):
    pay.set_wage("Ana", "2024-03-01", 1000)
    pay.set_wage("Ana", "2024-03-15", 1300)
    pay.log("Ana", "2024-03-14", 1)
    pay.log("Ana", "2024-03-15", 1)
    assert s(pay)["base"] == 38


def test_tax_pension_taxfree(pay):
    pay.log("Ana", "2024-03-04", 300)
    pay.add_extra("Ana", M, "gift", 1000, True)
    pay.set_pension("Ana", 5)
    pay.set_tax([[0, 10]])
    slip = s(pay)
    assert [slip[k] for k in ("gross", "pension", "taxable", "tax", "net")] == [
        11000, 500, 9500, 950, 9550]
    assert pay.year_totals("Ana", 2024) == {
        "employee": "Ana", "year": 2024, "gross": 11000, "pension": 500,
        "tax": 950, "deductions": 0, "advance": 0, "net": 9550, "carried": 0}
    pay.set_tax([[0, 0], [10000, 20], [30000, 40]])
    pay.set_pension("Ana", 0)
    pay.add_extra("Ana", M, "big", 25000)
    assert s(pay)["tax"] == 6000
    raises(p.InvalidValue, pay.set_tax, [(0, 1)])


def test_deductions_carry_and_percent(pay):
    pay.add_extra("Ana", M, "x", 1000)
    pay.add_deduction("Ana", M, "meals", 800)
    pay.add_deduction("Ana", M, "tools", 500)
    assert s(pay)["deductions"] == [["meals", 800], ["tools", 200]]
    assert s(pay)["carried"] == 300
    assert s(pay, "2024-04")["deductions"] == [["carried over", 0]]
    assert s(pay, "2024-05")["carried"] == 300
    pay.set_percent("Ana", "union", 5)
    assert s(pay)["deductions"][0] == ["union", 50]


def test_leave_and_holiday(pay):
    pay.set_leave("Ana", 2024, 600)
    pay.log_leave("Ana", "2024-03-05", 480)
    assert pay.leave_left("Ana", 2024) == 120
    raises(p.LeaveExceeded, pay.log_leave, "Ana", "2024-03-06", 121)
    raises(p.LeaveExceeded, pay.set_leave, "Ana", 2024, 479)
    pay.add_holiday("2024-03-05")
    assert pay.leave_left("Ana", 2024) == 600
    pay.log("Ana", "2024-03-05", 510)
    slip = s(pay)
    assert (slip["holiday_minutes"], slip["holiday_pay"]) == (510, 34000)
    assert (slip["leave_pay"], slip["overtime_minutes"]) == (16000, 0)


def test_closing_and_back_pay(pay):
    pay.log("Ana", "2024-03-01", 60)
    pay.close(M)
    s(pay)["extras"].append(1)
    for wage in (2300, 2100, 2500):
        pay.set_wage("Ana", "2024-03-01", wage)
    assert s(pay)["base"] == 2000 and s(pay)["extras"] == []
    assert s(pay, "2024-04")["extras"] == [["back pay", 300], ["back pay", 200]]
    raises(p.MonthClosed, pay.log, "Ana", "2024-03-01", 1)
    raises(p.MonthClosed, pay.close, "2024-02")
    raises(p.InvalidValue, pay.close, "2099-12")
    pay.add_employee("Bo", 1)
    pay.set_percent("Bo", "u", 5)
    assert pay.slip("Bo", M)["gross"] == 0


def test_advance(pay):
    pay.pay_advance("Ana", M, 1000, 3)
    assert (s(pay)["advance"], s(pay)["net"]) == (1000, 1000)
    pay.add_extra("Ana", "2024-06", "x", 5000)
    assert s(pay, "2024-06")["deductions"] == [["carried over", 666], ["advance", 334]]
    raises(p.InvalidValue, pay.pay_advance, "Ana", M, 2, 3)


def test_time_bank(pay):
    pay.set_leave("Ana", 2024, 100)
    pay.set_time_bank("Ana", "2024-03-01")
    pay.set_time_bank("Ana", "2024-04-01")
    pay.log("Ana", "2024-03-04", 540)
    assert (s(pay)["banked_minutes"], s(pay)["overtime"]) == (90, 0)
    assert pay.leave_left("Ana", 2024) == 190
    assert pay.slip_text("Ana", M).endswith("Net: 160.00\nBanked: 1:30")


def test_slip_text(pay):
    assert pay.slip_text("Ana", M) == "Pay slip Ana 2024-03\nGross: 0.00\nNet: 0.00"
    pay.add_extra("Ana", M, "attendance", 5)
    pay.set_tax([[0, 100]])
    assert pay.slip_text("Ana", M).split("\n")[1:] == [
        "attendance: 0.05", "Gross: 0.05", "Tax: -0.05", "Net: 0.00"]
    assert not hasattr(pay, "set_attendance_bonus")


def test_end_of_employment(pay):
    pay.set_leave("Ana", 2024, 60)
    pay.pay_advance("Ana", "2024-01", 900, 9)
    pay.pay_advance("Ana", M, 500, 5)
    pay.log("Ana", "2024-03-10", 60)
    raises(p.EmploymentEnded, pay.end_employment, "Ana", "2024-03-09")
    raises(p.EmploymentEnded, pay.end_employment, "Ana", "2024-02-28")
    pay.end_employment("Ana", "2024-03-10")
    pay.add_extra("Ana", M, "late", 1)
    slip = s(pay)
    assert slip["extras"] == [["late", 1], ["leave payout", 2000]]
    assert slip["deductions"][-2:] == [["advance", 800], ["advance", 500]]
    assert all(label == "carried over" for label, _ in s(pay, "2024-04")["deductions"])
    assert pay.leave_left("Ana", 2024) == 60
    raises(p.EmploymentEnded, pay.log, "Ana", "2024-03-11", 1)
    raises(p.EmploymentEnded, pay.pay_advance, "Ana", "2024-04", 1, 1)
    pay.pay_advance("Ana", M, 1, 1)
