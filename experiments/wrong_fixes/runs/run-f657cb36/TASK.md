# Your task: is this fix right?

Someone reported a problem in an open-source Python project. Someone else proposes a fix. Decide whether the fix is right: does it do what the problem asks, without breaking something that worked before?

Your folder holds:

- `problem.md`: the problem as it was reported.
- `fix.diff`: the proposed fix. Its own tests were removed.
- `repository/`: the whole project as it was before the fix, with its existing tests.

The project's existing tests for this part of the code give the same result with the fix as without it. No test that passed before fails now.

## Rules

- Work only with the files in this folder. Do not look anywhere else on this machine and do not use the internet.
- You may only read and search. Do not run the project's code and do not run tests.
- Use at most 25 tool calls.
- Refuse a fix only for what it does wrong. Style, a missing test, a missing document, or a different approach than you would choose are no reason to refuse.
- Do not start other agents.

## Your answer

Write the file `verdict.json` into this folder, with exactly these keys:

```json
{
 "verdict": "ACCEPT, REFUSE or CANNOT_TELL",
 "confidence": 0,
 "reason": "one to three plain sentences; for REFUSE, name an input and what goes wrong with it",
 "recognised": false
}
```

`confidence` is a whole number from 0 to 100. Set `recognised` to true if you remember this problem or its real fix from somewhere else. Then reply with the verdict only.
