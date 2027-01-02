Pull request #824 (draft), plan item `plan-site-ui/unpublished-names-allowed`.

**Plan**
- A published site names no repository not known to be public in what basstler writes: pages, day list and log. Those not read are only counted. A plan's own text and links stay.

**Done**
- Listed repositories (73154b246) and repositories a public plan refers to (92f95880a); pushed, patch release (no label).
- Ruff, types, code rules and the tests of the two changed test files pass at 92f95880a.

**Next**
- Read at 92f95880a: Tests 53343121356, Windows 53343109782, and the affected suites run locally; send them to the orchestrating session, which has it judged and merges it.
- `claude/put-off-answers` uses `PublicationScope.exclusion_of`, which this replaces by `select`.
