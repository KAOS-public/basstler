# Hidden scenarios written by someone else

One separate session per project (another, larger model than the one under test) got `requirements.md`, `commands.json` and `prompt.md`, nothing else: not the reference program, not my scenarios. It wrote `projects/<project>/scenarios-independent.txt`. The expected answers come from my reference program.

Cross-check: the program that one agent wrote from all 20 requirements at once must give the same answers as the reference.

| project | scenarios | same answers |
|---|---|---|
| ledger | 152 | 152 |
| rooms | 153 | 153 |
| tracker | 151 | 151 |

One repair by hand: the five rooms scenarios of step 1 had `add_room` without `seats`, a field that requirement 2 makes necessary. I added `seats` 10; the harness leaves it out at step 1.
