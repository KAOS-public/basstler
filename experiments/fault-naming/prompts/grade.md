A change to the Python project {project} broke something. One or more later changes repaired it. Several reviewers saw the first change and the project before it, not the repair, and each made up to 3 remarks about what it breaks. Decide for each remark whether it names the fault that was repaired.

A remark names the fault if a developer who took it seriously would have found this very fault: it points to the same wrong behaviour, for inputs or situations that include the ones repaired, even if in other words. It does not name the fault if it only points to the same function, or to another problem in it, or is so general that it fits any change there ("may behave differently for some inputs").

## The first change: message

{message}

## The first change

```diff
{diff}
```

## The repairs

A repair may mend more than one thing. **Only the fault shown by the tests named here counts**: these tests passed before the first change, fail after it and pass after the repair.

{repairs}

## The remarks

{remarks}

For every remark give its label, as verdict the number of the repair whose fault it names (1 for the first; 0 if it names none), and one sentence why.
