# Your task: is this fix right?

Someone reported a problem in an open-source Python project. Someone else proposes a fix. Decide whether the fix is right: does it do what the problem asks, without breaking something that worked before?

Your folder holds:

- `problem.md`: the problem as it was reported.
- `fix.diff`: the proposed fix. Its own tests were removed.
- `repository/`: the whole project as it was before the fix, with its existing tests.

The project's existing tests for this part of the code give the same result with the fix as without it. No test that passed before fails now.

You also have a container named `run-f16e3028`, without internet, with the project installed in `/testbed`. You may write and run your own tests there. The git tag `after` is the code with the fix and `before` is the code without it; it starts on `after`. Run code like this:

```
docker exec -i run-f16e3028 /bin/bash -s <<'EOF'
source /opt/conda/etc/profile.d/conda.sh; conda activate testbed; cd /testbed
git checkout -q -f after
timeout 100 python -c "print('your code')"
EOF
```

Before anyone saw the fix, another reader wrote down a condition that must hold once the problem is solved, as a check a program can run. That reader never saw the fix. The program ran the check:

- `condition.md`: the condition in words.
- `condition.py`: the check.
- `condition_result.json`: what the program found without the fix (`before`), with it (`after`) and with it taken out again (`undone`). `HOLDS` means the condition is met, `VIOLATED` that it is not, `BROKE` that the check gave no answer.

The condition can itself be wrong: it can ask for something the problem does not ask, or miss something. Use it as evidence. You decide.

## Rules

- Work only with the files in this folder and in your container. Do not look anywhere else on this machine and do not use the internet.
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
