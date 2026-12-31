Plan: pull request 762, issue 756: show a module's usage lines as written in its help.

Done: literal blocks in the docstrings, raw argparse descriptions, one test over every such module; two lines rewrapped that failed on Windows, whose console is one column narrower; main merged in. Affected suites pass locally at d71e705c, before the merge.

Next: full checks on 78ea1e21, then the orchestrator merges it.
