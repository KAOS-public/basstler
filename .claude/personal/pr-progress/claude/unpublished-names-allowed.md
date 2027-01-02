Pull request #824 (draft), plan item `plan-site-ui/unpublished-names-allowed`.

**Plan**
- A published site leaves repositories not known to be public out without naming them, in pages, day list and log; those whose visibility was not read are only counted.

**Done**
- Code, tests and docs at 73154b246; pushed; draft opened, patch release (no label).
- Ruff, types and code rules pass at that commit.

**Next**
- Read the runs at 73154b246: Tests 53339268458, Windows 53339265840.
- The orchestrating session has it judged and merges it. `claude/put-off-answers` uses `PublicationScope.exclusion_of`, which this replaces by `select`.
