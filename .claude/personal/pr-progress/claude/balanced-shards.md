## PR progress: #522 (shards balanced by recorded test durations, #497)

### Plan
- Plugin options --shard-durations / --record-test-durations, workflows record and upload, committed records per OS refreshed from artifacts.

### Done
- Tests first, plugin, workflows, empty records. Pushed 8835dd69, draft #522, Windows run 50893440190.

### Next
- When runs finish: download test-durations artifacts (Linux 3.13+3.12, Windows), join into .github/test-durations/*.json, commit, rerun, compare shard times and per-suite counts with main (Windows 50887873049; Linux on fc11a179). Report.
