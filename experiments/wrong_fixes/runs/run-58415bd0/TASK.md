# Your task: write down what must be true once this problem is solved

Someone reported a problem in an open-source Python project. Later, someone will propose a fix. You will never see that fix. Write one condition that must hold once the problem is solved, as a check that a program can run.

Your folder holds:

- `problem.md`: the problem as it was reported.
- `repository/`: the whole project as it is now, not fixed, with its existing tests.

You also have a container named `run-58415bd0`, without internet, with the same project installed in `/testbed`. You may run code there, like this:

```
docker exec -i run-58415bd0 /bin/bash -s <<'EOF'
source /opt/conda/etc/profile.d/conda.sh; conda activate testbed; cd /testbed
timeout 100 python -c "print('your code')"
EOF
```

## What the program does with your check

It copies your check to `/tmp/condition.py` and runs `python /tmp/condition.py` from `/testbed` three times: without the fix, with the fix, and with the fix taken out again. Your check must print `HOLDS` or `VIOLATED` as its last line.

- Without the fix it must print `VIOLATED`. If it does not, your condition is useless and is thrown away.
- With the fix, `HOLDS` means the fix is accepted and `VIOLATED` means it is refused. Nobody looks again.

So both mistakes cost the same: a condition that is too weak lets a wrong fix through, and a condition that asks for more than the problem does refuses a right fix.

- A right fix can be written in many ways. Do not demand names, message wordings, or inner details that the problem does not state.
- The condition may cover several inputs, if the problem asks for each of them or if they work today and must keep working.
- If the check crashes, that counts as no answer. If a wrong fix could make the project raise an error, catch it and print `VIOLATED`.
- The check must finish within 60 seconds, needs no internet, and must leave the project's files as they were.

## Rules

- Work only with the files in this folder and in your container. Do not look anywhere else on this machine and do not use the internet.
- Use at most 25 tool calls.
- Do not start other agents.

## Your answer

Write two files into this folder:

- `condition.py`: the check, a script that runs on its own. Run it once in the container to see that it prints `VIOLATED`.
- `condition.md`: the condition in one to three plain sentences, so that a person can say in a minute whether it is what the problem asks. If you remember this problem or its real fix from somewhere else, add a last line `RECOGNISED`.

Then reply `done` only.
