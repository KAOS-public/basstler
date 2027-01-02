Pull request #824 (ready), plan item `plan-site-ui/unpublished-names-allowed`.

**Plan**
- A published site names no repository not known to be public in what basstler writes: pages, day list and log. Those not read are only counted. A plan's own text and links stay.

**Done**
- Listed repositories and those a public plan refers to; then the judge's findings at 92f95880a: log names replaced by a fixed wording, docs, new module `site_publication.py`.
- Promotion change taken out again, as the judge asked. Pushed head 300be6677; patch release (no label). Ruff, types, code rules and the tests of the changed parts pass on it.

**Next**
- Judged fit at 300be6677 and marked ready. The orchestrating session waits for the runs 53346266509 (Linux) and 53346266503 (Windows) and merges; push nothing more unless it asks. Tell it if the local affected suites fail.
- `claude/put-off-answers` uses `PublicationScope.exclusion_of`, which this replaces by `select`.
