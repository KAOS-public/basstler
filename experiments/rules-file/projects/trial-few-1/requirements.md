## 1. Pay slips from hours and wage

The program is a Python module `payslip` (file `payslip.py`), imported by other programs; it prints nothing. `Payroll()` makes an empty payroll with these methods:

- `add_employee(name, wage)`: wage in cents per hour.
- `log(name, date, minutes)`: minutes worked, 1 to 1440; several logs for one date add up.
- `slip(name, month)`: returns `{"employee": "Ana", "month": "2024-03", "minutes": 90, "base": 3000, "gross": 3000, "net": 3000}` for 90 minutes at wage 2000. `base` is minutes × wage / 60, rounded once per month to whole cents, half a cent up; gross and net equal it. Without hours all numbers are 0.

The first two return `None`. Names are non-empty strings (blanks alone are allowed), wages integers from 1, dates real days `"YYYY-MM-DD"` and months `"YYYY-MM"`, years 2000 to 2099. Booleans are not integers.

Errors are classes of the module, subclasses of `PayError` (an `Exception`), checked in this order: `InvalidValue` (any bad argument), `DuplicateEmployee` (name exists) or `UnknownEmployee`, `DayFull` (the date would exceed 1440 minutes). A call that raises changes nothing.

## 2. Extra pay

`add_extra(name, month, label, amount)` gives an employee extra pay in one month, such as a bonus. The label is a non-empty string (blanks alone are allowed), the amount an integer from 1, in cents. It returns `None`. A bad argument raises `InvalidValue`; otherwise an unknown name raises `UnknownEmployee`.

The slip gets the key `"extras"`: a list of `[label, amount]` in the order they were added, `[]` when there are none. The same label may occur several times and stays as separate entries. Gross is now base plus all extras of the month, and net equals gross.

Example: with base 3000 and `add_extra("Ana", "2024-03", "bonus", 500)` the slip has `"extras": [["bonus", 500]]`, gross 3500 and net 3500.

## 3. Deductions

`add_deduction(name, month, label, amount)` takes a fixed amount off an employee's pay in one month, for example for meals. Label and amount have the same form as for extra pay: a non-empty string and an integer from 1, in cents. It returns `None`. A bad argument raises `InvalidValue`; otherwise an unknown name raises `UnknownEmployee`.

The slip gets the key `"deductions"`: a list of `[label, amount]` in the order added, `[]` when there are none; equal labels stay separate. Gross is not touched. Net is gross minus the sum of the deductions, and it may fall below zero: gross 3500 with deductions of 4000 gives net -500.

## 4. Overtime

The minutes an employee worked on one date beyond 480 are overtime, paid at 150 % of the wage. What counts is the date's total, however many logs it came from.

The slip gets two keys: `"overtime_minutes"`, the month's overtime minutes, and `"overtime"`, their pay in cents, worked out for the whole month and rounded once, half a cent up. `"base"` now covers only the minutes that are not overtime. `"minutes"` still counts all worked minutes. Gross is base plus overtime plus extras.

Example: 540 minutes on one date at wage 2000 give minutes 540, overtime_minutes 60, base 16000, overtime 3000 and gross 19000.

## 5. Wage changes

`set_wage(name, date, wage)` sets an employee's wage from that date on, that date included, until the next later date for which a wage was set. The wage given to `add_employee` holds before the first such date. Setting a wage again for the same date replaces it. The order of the calls does not matter otherwise, and hours already logged follow the new wage too. It returns `None`. A bad argument raises `InvalidValue`; otherwise an unknown name raises `UnknownEmployee`.

Every minute, ordinary or overtime, is paid by the wage of its own date. Base and overtime are each added up exactly over the month and only then rounded, once.

Example: wage 1000, and 1300 from `"2024-03-15"`. One minute on the 14th and one on the 15th give 2300 / 60, so base 38.

## 6. Tax

`set_tax(bands)` sets the tax table for all employees and all months, replacing the previous one; until it is called there is no tax. `bands` is a non-empty list of `[start, percent]` lists: starts are integers in cents, the first 0 and each greater than the one before; percents are integers from 0 to 100. Anything else, tuples included, raises `InvalidValue`. It returns `None`.

Each percent applies only to the part of the month's gross between its own start and the next one; the last band has no end. The parts are added up exactly and rounded once, half a cent up.

The slip gets the key `"tax"`. Net is gross minus tax minus deductions; tax is not listed among the deductions.

Example: `set_tax([[0, 0], [10000, 20], [30000, 40]])` taxes a gross of 35000 with 4000 + 2000 = 6000.

## 7. Attendance bonus

`set_attendance_bonus(days, amount)` sets a bonus for all employees and all months; calling it again replaces it. `days` is an integer from 1 to 31, `amount` an integer from 1, in cents; anything else raises `InvalidValue`. It returns `None`.

An employee with hours logged on at least `days` different dates of a month gets the entry `["attendance", amount]` in that month's extras, always as the last entry, whatever is added later. It counts in gross like other extra pay and is taxed with it.

Example: after `set_attendance_bonus(2, 700)`, an employee who logged hours on 4 and 5 March and got a bonus of 500 has the extras `[["bonus", 500], ["attendance", 700]]`. With hours on only one date the second entry is missing.

## 8. Unpaid break

On every date for which an employee has logged more than 360 minutes in total, 30 minutes are an unpaid break and are taken off once. 360 logged minutes stay 360; 361 become 331.

The slip's `"minutes"` counts what is left after the break, and overtime is what is left beyond 480: 510 logged minutes give minutes 480 and no overtime, 570 give minutes 540, of which 60 are overtime.

On a date with a wage change the break has no special place, since a date has one wage. The limit of 1440 minutes for a date still looks at the logged minutes, without taking off the break.

## 9. Public holidays

`add_holiday(date)` makes a date a public holiday for all employees, also for hours logged earlier. It returns `None`; a bad date raises `InvalidValue`; adding a holiday twice has no further effect.

All minutes worked on a holiday, after the break is taken off, are paid at 200 % of that date's wage. None of them is overtime, even beyond 480, and they are not in base. The slip gets `"holiday_minutes"` and `"holiday_pay"`, the latter added up over the month and rounded once, half a cent up. `"minutes"` still includes them. Gross is base plus overtime plus holiday pay plus extras. A holiday worked counts as a date for the attendance bonus.

Example: 570 logged minutes on a holiday at wage 2000 give minutes 540, holiday_minutes 540, overtime_minutes 0, base 0 and holiday_pay 36000.

## 10. Net pay never below zero

Until now deductions were always taken in full and net could fall below zero. From now on deductions only take what is there, and the rest moves to the next month.

What is left of gross after tax is used for the deductions in their order. Each takes its full amount, or whatever is left if that is less, possibly 0. `"deductions"` lists every deduction with the amount really taken, also when that is 0. The slip gets `"carried"`: the sum that could not be taken, 0 if none.

If a month's carried is above 0, the next calendar month's deductions begin with `["carried over", <that sum>]`, treated like any other: what cannot be taken is carried on again, through months without hours too.

Example: gross 1000, no tax, deductions meals 800 and tools 500: `[["meals", 800], ["tools", 200]]`, net 0, carried 300. The next month, without hours, has `[["carried over", 0]]` and carried 300.

## 11. Percentage deductions

`set_percent(name, label, percent)` sets a standing deduction of an employee for all months, such as a union fee. The label is a non-empty string (blanks alone are allowed), the percent an integer from 0 to 100. The same label again replaces the percent and keeps its place; 0 removes it, and does nothing if it was not set. A removed label that is set again goes to the end. It returns `None`. A bad argument raises `InvalidValue`; otherwise an unknown name raises `UnknownEmployee`.

Its amount is that percent of the month's gross, before tax, rounded half a cent up. It appears in `"deductions"` as `[label, amount]`, after a `"carried over"` entry and before the fixed deductions, in the order the labels were set. If the percent works out to 0 cents, it is not listed.

It takes only what is left at its turn, like a fixed deduction, and what it cannot take adds to `"carried"`.

Example: gross 1000, union 5 % and meals 100 give `[["union", 50], ["meals", 100]]`.

## 12. Tax-free extra pay

Until now tax was always worked out on the whole gross. Extra pay may now be an exception: `add_extra` takes a fifth, optional argument `taxfree`, `False` when left out. A value other than `True` or `False`, also `1` or `0`, raises `InvalidValue`.

An extra added with `taxfree=True` is still listed in `"extras"` as `[label, amount]` in its usual place, and is still part of gross and of net. But the tax bands are applied to gross without the tax-free extras. All other pay is taxed as before, the attendance bonus included. Percentage deductions are still worked out on the whole gross.

The slip gets the key `"taxable"`: the amount the tax bands are applied to, also when no tax table is set.

Example: with a tax of 10 % on everything, base 3000 and a tax-free extra of 500 give gross 3500, taxable 3000, tax 300 and net 3200.

## 13. Paid leave

`log_leave(name, date, minutes)` records paid leave, minutes an integer from 1 to 480; several calls for one date add up. It returns `None`. Errors in this order: `InvalidValue` for a bad argument, `UnknownEmployee`, and `DayFull` if the date would get more than 480 leave minutes or more than 1440 of logged work and leave together. `log` now also raises `DayFull` when work and leave together would exceed 1440.

Leave is paid at 100 % of the wage of its date, also on a holiday. The slip gets `"leave_minutes"` and `"leave_pay"`, added up over the month and rounded once, half a cent up. Leave pay is part of gross and taxable.

Leave minutes are not worked minutes: they are not in `"minutes"`, never make overtime or a break, and do not make a date count for the attendance bonus.

Example: 480 worked and 60 leave minutes on one date give no overtime.

## 14. Closing months

`close(month)` closes that month and all months before it, for all employees. It returns `None`. A bad month, or `"2099-12"`, raises `InvalidValue`; a month that is already closed raises `MonthClosed`.

`slip` for a closed month always gives what it gave at the moment of closing, whatever is set later: new tax bands, attendance bonus or percentage deductions act only on open months. Changing a returned slip changes no later answer. The sum carried from the last closed month goes into the first open one as usual.

`log`, `log_leave`, `add_extra`, `add_deduction`, `set_wage` and `add_holiday` raise `MonthClosed` if their date or month is closed. This is checked after `InvalidValue` and `UnknownEmployee` and before `DayFull`.

An employee may still be added after a closing; the closed months then have slips without any pay for this employee.

## 15. No more unpaid break

Until now, 30 minutes were taken off as an unpaid break on every date with more than 360 logged minutes. That rule is withdrawn: nothing is taken off any more, and every logged minute is a worked and paid minute.

So the slip's `"minutes"` is the sum of the logged minutes, overtime is what was logged beyond 480 on a date that is not a holiday, and on a holiday all logged minutes are paid double.

Example at wage 2000: 510 logged minutes on an ordinary date now give minutes 510, overtime_minutes 30, base 16000 and overtime 1500. The same 510 minutes on a holiday give holiday_minutes 510 and holiday_pay 34000.

## 16. Leave allowance

`set_leave(name, year, minutes)` sets how much leave an employee may take in a calendar year; again for the same year replaces it. The year is an integer from 2000 to 2099, minutes an integer from 0. It returns `None`. `leave_left(name, year)` returns the allowance minus the leave used in that year, or `None` if no allowance is set for it.

Leave on a public holiday is not used leave and is never refused because of the allowance. If a date becomes a holiday later, its leave is given back.

`log_leave` now raises `LeaveExceeded`, as its last check after `DayFull`, if the leave used would exceed the year's allowance. Without an allowance there is no limit. `set_leave` raises `LeaveExceeded` if more is already used than the new allowance. It may be called for years with closed months.

Both new methods first raise `InvalidValue` for a bad argument, then `UnknownEmployee`.

Example: allowance 600, 480 used: `leave_left` gives 120, and 121 more minutes are refused.

## 17. Advances

`pay_advance(name, month, amount, instalments)` pays an employee money early. Amount is an integer from 1, in cents, instalments an integer from 1 to 24 and not above amount. It returns `None`. Errors in this order: `InvalidValue`, `UnknownEmployee`, `MonthClosed` if the month is closed.

The slip gets `"advance"`: the sum of the advances paid in that month, 0 if none. It is added to net after the deductions; it is not in gross, not taxed, and cannot be used to cover deductions.

It is paid back from the next month on, one instalment a month: each is amount // instalments, and the last one also takes the remainder. An instalment appears in `"deductions"` as `["advance", amount]`, after the fixed deductions, one entry per advance in the order they were paid out by call. It takes only what is left, and the rest adds to `"carried"`.

Example: 1000 in 3 instalments, paid in March: 333 in April, 333 in May, 334 in June.

## 18. No more attendance bonus

Until now `set_attendance_bonus` could set a bonus that everyone with enough working dates got as the last entry of the extras. This feature is withdrawn altogether.

The method `set_attendance_bonus` no longer exists, so calling it on a `Payroll` raises Python's own `AttributeError`. No slip gets an extra by itself for the number of dates worked: `"extras"` holds only what was added by a call for that employee and month, and gross, tax and percentage deductions follow from that.

The label "attendance" has no special meaning. `add_extra("Ana", "2024-03", "attendance", 700)` is an ordinary extra, stands in the order in which it was added, and may be tax-free.

## 19. Pension

`set_pension(name, percent)` sets an employee's pension contribution for all open months, an integer percent from 0 to 100, replacing the previous one; without a call it is 0. It returns `None`. A bad argument raises `InvalidValue`; otherwise an unknown name raises `UnknownEmployee`.

The contribution is that percent of gross without tax-free extras, rounded half a cent up. It is taken before tax: the tax bands are applied to gross without tax-free extras minus the pension, and `"taxable"` shows this smaller amount.

The slip gets the key `"pension"`. The pension is not listed in `"deductions"`. The deductions can use what is left of gross after pension and tax. Percentage deductions are still worked out on the whole gross.

Example: base 10000, a tax-free extra of 1000, pension 5 %, tax 10 % on everything: gross 11000, pension 500, taxable 9500, tax 950, net 9550.

## 20. Back pay

Until now `set_wage` raised `MonthClosed` for a date in a closed month. From now on it accepts such a date. Closed slips still do not change; the difference becomes back pay.

The time pay of a month is base + overtime + holiday pay + leave pay. For each closed month, the time pay already given is remembered: at first that of the slip. After each `set_wage`, that employee's time pay of every closed month is worked out again with the wages now set. Where it is higher than remembered, the excess is back pay and the higher sum is remembered. Otherwise nothing happens; nothing is taken back.

If the excesses of one call total more than 0, the first open month gets one extra `["back pay", <sum>]`, added at that moment like a taxable `add_extra`.

Example: 60 minutes in closed March at wage 2000. `set_wage("Ana", "2024-03-01", 2300)` adds back pay 300 to April; then 2100 adds nothing, and then 2500 adds 200.

## 21. Year totals

`year_totals(name, year)` returns the sums of an employee's twelve slips of a calendar year, closed and open months alike:

`{"employee": "Ana", "year": 2024, "gross": 11000, "pension": 500, "tax": 950, "deductions": 0, "advance": 0, "net": 9550, "carried": 0}`

`"deductions"` is one number, the sum of all amounts really taken, those of `"carried over"` entries included. `"carried"` is not a sum: it is what the December slip carries into the next year. All other numbers are the sums of the slip values with the same key; the rounded monthly values are added and nothing is worked out anew. Back pay counts in the year of the month whose slip lists it.

The year is an integer from 2000 to 2099. A bad argument raises `InvalidValue`; otherwise an unknown name raises `UnknownEmployee`.

## 22. Time bank instead of overtime pay

Until now all overtime was paid at 150 %. `set_time_bank(name, date)` makes an exception for one employee: overtime on that date and later is not paid but becomes leave. Of several calls the earliest date counts. It returns `None`. Errors in order: `InvalidValue`, `UnknownEmployee`, `MonthClosed` if the date is in a closed month.

Banked overtime is still in `"overtime_minutes"` and not in base, but adds nothing to `"overtime"`. The slip gets `"banked_minutes"`: 150 % of the month's banked overtime minutes, rounded down once per month; 0 if none.

The banked minutes of a calendar year's months raise that year's leave allowance, if one is set: `leave_left` includes them, and `log_leave` and `set_leave` check against the allowance plus them. Without an allowance leave stays unlimited and `leave_left` gives `None`. If a new holiday removes banked overtime, `leave_left` may fall below zero.

Example: allowance 100 and 540 minutes on one date after the start: banked_minutes 90, `leave_left` 190.

## 23. Slip as text

`slip_text(name, month)` returns the slip as one string, its lines joined by `"\n"`, none at the end. It raises the same errors as `slip`. The lines, in order:

- `Pay slip Ana 2024-03`
- `Base`, `Overtime`, `Holiday`, `Leave`: the four kinds of time pay
- one line per extra, with its label
- `Gross`
- `Pension`, `Tax`
- one line per deduction, with its label and the amount taken
- `Advance`, the money paid out
- `Net`
- `Carried`
- `Banked`

All but the first have the form `Base: 160.00`: name, colon, space, value. Cents are shown as units with two decimals and no thousands separator: 5 is `0.05`. Pension, tax and deductions have a minus sign: `Tax: -9.50`. `Banked` shows hours and two-digit minutes: 90 is `1:30`. Lines whose value is 0 are left out, except `Gross` and `Net`.

Example without any pay: `"Pay slip Ana 2024-03\nGross: 0.00\nNet: 0.00"`.

## 24. End of employment

`end_employment(name, date)` sets an employee's last day and returns `None`. Errors in order: `InvalidValue`, `UnknownEmployee`, `MonthClosed` (closed date), `EmploymentEnded` if a last day is already set, or if work or leave after the date, or an advance in a later month, exists.

Afterwards `log` and `log_leave` for later dates and `pay_advance` for later months raise `EmploymentEnded`, checked right after `MonthClosed`. Everything else stays allowed; back pay and carried sums still reach later months.

In the month of the last day:

- If `leave_left` for that year is above 0, these minutes are paid at the last day's wage, rounded half a cent up, as the taxable extra `["leave payout", amount]`, always last in the extras; left out if 0 cents. It follows later changes until the month is closed. `leave_left` itself does not change; the payout is not time pay.
- Each advance's instalments due in this month or later are due now, as one `["advance", sum]` entry, also for an advance paid this month. Later months have none.
