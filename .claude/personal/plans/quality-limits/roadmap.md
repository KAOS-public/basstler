# quality-limits - standing rules

- Asked for by the owner on 2 January 2027: limits and checks for function and module length, parameter count, repository organisation, linting, typing, security and privacy, and general git and GitHub code in basstler.
- A new limit holds only for what a change touches; code nobody touches stays as it is and is counted, not hidden.
- One check runs the same locally and in CI, through `basstler code-rules check` where it reads source code.
- A rule that ruff already has is ruff's, read through the existing ruff rules; a checker of our own is only for what it lacks.
- Every rule states its limit once, and AGENTS.md is generated from it.
- Before a limit lands, its findings on main are counted and a sample is read: a rule whose findings are mostly wrong is not added.
- A new dependency, an exception for a file or function, and a changed limit need the owner's word.
- Code taken from another project is read for names, hosts, account data and comments about that project before its first push, and arrives in new commits without the old history.
- Each item is its own release, and the projects that use basstler then take the released version.
- The owner allowed pyright, coverage, shellcheck, actionlint and pip-audit on 2 January 2027, as development tools only, never installed with basstler.
