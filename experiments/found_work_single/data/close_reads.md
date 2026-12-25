# The five close reads

Drawn with `random.Random(20261225).sample(range(1, 11), 5)`: changes 2, 5, 7, 9, 10. Shortened from
the readers' answers; every reader ran the new tests with the parent's sources (they fail) and
with the change (they pass), and found no existing test weakened.

- **2 - FIT.** Removing a plan another one needs is still refused; the counts (56 plans, 30
  depending on another, none handed over) hold. Remarks: one of the two tests deletes no branch,
  though its name says so; `remove` never checks that a plan was handed over, and the old refusal
  happened to stop a mistyped id for dependent plans.
- **5 - FIT.** Private repositories get the local site's row, on the parent the publish advice.
  Remarks: when GitHub refuses the visibility read, the row does not say so; the check now waits
  for one GitHub request.
- **7 - FIT.** The counts hold (4 of 18 issues; 32 of 49 without a label). Remarks: a real issue
  whose title starts with `[plan-tracking]` would drop out silently (none exists). Not checked:
  that the four plans finished or moved, since their repository was not attached (403).
- **9 - FIT.** Install, remove and remove again work with a stand-in; the real `systemctl`
  without a user bus is refused cleanly and leaves the unit. Remarks: **no test notices when the
  Windows server is not stopped** - with `self.ending_call()` taken out of
  `LogonTaskService.ending_steps`, `pytest packages/hub/tests/plan_site/test_l*.py
  packages/hub/tests/plan_site/test_user_service.py` still gives 142 passed (run again by the
  session that led this); and "a service the system refuses to stop stays as it is" is not so on
  Windows, where the task is ended before its removal can be refused.
- **10 - FIT.** `open` follows the installed port, `--port` still wins, 8765 without a service.
  Remarks: a unit edited by hand can now end in a traceback; no Windows test.
