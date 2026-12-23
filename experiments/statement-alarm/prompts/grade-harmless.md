The folder you are in holds the Python project {project} as it was before the change below. Reviewers made remarks about behaviour the change breaks, or alters without saying so. Decide for each remark whether it is true. Check it against the code; do not trust it.

- "true": the behaviour described did hold before and does not hold after the change, someone using the project could notice it, and neither the message nor the changed tests announce it.
- "constructed": it is true, but only for use the project neither documents, tests nor produces itself, so that hardly anyone would meet it.
- "announced": it is real, but the message or the changed tests announce it.
- "false": the described difference does not exist, cannot happen, or nobody could notice it.

## Message

{message}

## Change

```diff
{diff}
```

## The remarks

{remarks}

For every remark give its label, the verdict and one sentence why.
