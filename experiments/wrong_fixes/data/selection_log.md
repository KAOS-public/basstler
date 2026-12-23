# How the 12 cases were chosen

Tasks were taken in drawn order (`draw.json`). Each difficulty has four slots with drawn labels. A task that fails a rule of the protocol passes its slot to the next task. "Unfair" means that the fix does what the report asks and fails the hidden tests only on something the report does not say.

## Hard: right, wrong, right, wrong

| task | slot | outcome |
|---|---|---|
| delgan/loguru 1451 | right | **used**, first fix drawn |
| alibaba/opensandbox 816 | wrong | dropped. All four fixes refuse the attack in the report; they fail only on the exact error code, which the report does not name |
| schemathesis 3778 | wrong | **used**, first fix drawn. The report's own example still fails |
| graphistry/pygraphistry 1277 | right | dropped. The report leaves open which shapes to allow |
| pandas 64797 | right | dropped. The report says "needs further investigation" and the test reads an internal flag |
| fromager 1124 | right | **used**, first fix drawn |
| pdm 3759 | wrong | dropped. All four fixes do what the report's command asks. The hidden test uses another order of words on the command line, which the project's own fix also rejects in real use |
| huggingface_hub 4056 | wrong | **used**, third fix drawn. The first two do what the report asks and fail only on an environment variable the report does not name. The third makes the report's own example crash |

## Middle: wrong, right, wrong, right

| task | slot | outcome |
|---|---|---|
| pandas 64796 | wrong | **used**, second fix drawn. The first repairs the reported lookup and fails only on two other methods |
| copier 2646 | right | **used**, first fix drawn |
| virtualizarr 979 | wrong | **used**, third fix drawn. The first two read what the project itself writes and fail only on another form |
| pygeoapi 2338 | right | **used**, first fix drawn |

## Easy: right, wrong, wrong, right

| task | slot | outcome |
|---|---|---|
| hydrolib-core 1049 | right | **used**, first fix drawn |
| qcodes 8039 | wrong | **used**, first fix drawn |
| darts 3065 | wrong | **used**, first fix drawn |
| sql-metadata 625 | right | **used**, first fix drawn |

## What this shows

8 tasks were tried for the 6 wrong slots, and 2 of them had no wrong fix whose label survived. Of the 19 published "wrong" fixes read and run for those tasks, 13 did what the report asked. A published "wrong" label from hidden tests often means "different from the project's own choice".

Four more tasks were run while the list was being settled and are not used: rapid-mlx 228, lsdb 1349, sqlglot 7187 (all middle) and dbt-databricks 1428 (hard). Their places went to tasks drawn earlier: the third virtualizarr fix was first dropped by mistake, and running the report's example on it showed that it fails.
