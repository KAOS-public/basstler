Pull request #824 (draft), plan item `plan-site-ui/unpublished-names-allowed`.

**Plan**
- A published site names no repository not known to be public in what basstler writes: pages, day list and log. Those not read are only counted. A plan's own text and links stay.

**Done**
- Listed repositories and those a public plan refers to; then the judge's findings at 92f95880a: log names replaced by a fixed wording, docs, new module `site_publication.py`.
- Promotion change taken out again, as the judge asked. Pushed head 300be6677; patch release (no label). Ruff, types, code rules and the tests of the changed parts pass on it.

**Next**
- Read at 300be6677: Tests 53345915794, Windows 53345907948, and the affected suites run locally; send them to the orchestrating session, which has it judged again and merges it.
- `claude/put-off-answers` uses `PublicationScope.exclusion_of`, which this replaces by `select`.
