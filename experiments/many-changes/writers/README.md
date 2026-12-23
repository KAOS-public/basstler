# Hidden scenarios written by someone else

One separate session per project (another, larger model than the one under test) got `requirements.md`, `commands.json` and `prompt.md`, nothing else: not the reference program. It wrote the scenarios. The expected answers come from the reference program, which the writer of the chain wrote.

Cross-check: a program that one agent wrote from all requirements at once must give the same answers as the reference.

| project | scenarios | same answers |
|---|---|---|
| ledger | 152 | 152 |
| rooms | 153 | 153 |
| tracker | 151 | 151 |
| ledger2 | 195 | 194 |
| rooms2 | 204 | 204 (before the change to requirement 8 below) |
| tracker2 | 197 | 197 |

For the first three projects these are the files `scenarios-independent.txt`; `scenarios.txt` there are my own. For the last three they are `scenarios.txt`.

Repairs, all from the requirement texts:
- `rooms`, `rooms2`: the scenarios of step 1 had `add_room` without `seats`, a field that requirement 2 makes necessary. `seats` 10 was added; the harness leaves it out at step 1.
- `ledger2`: my reference left out the field `left` in the answer of `interest`. The writer of the scenarios and the one-shot program both read the text as asking for it (`interest` takes money out of `bank`). They are right; the reference was changed.
- `rooms2`: the writer left out series of several bookings, because the order of the booking numbers in the answer could be read in two ways. Requirement 8 now says "in the order of time", and I added 7 scenarios with such series.
- `ledger2`, one difference left: the one-shot program refuses a name that is too long also when a command only looks up an account. The text speaks of commands that give a name, so the scenario stays.
