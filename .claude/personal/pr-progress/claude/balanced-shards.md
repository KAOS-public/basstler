## PR progress: #522 (shards balanced by recorded test durations, #497)

### Plan
- Plugin options --shard-durations / --record-test-durations, workflows record and upload, committed records per OS refreshed from artifacts.

### Done
- Green at 4d70cdc0 on Linux and Windows (50896783707); 5540 tests against 5514, no suite smaller. Work per shard is even within 1% by the record, but job times did not improve (Windows 18.0/13.9/11.8/17.5 min against 11.7/17.5/10.2/11.4): runner speed varies more.
- Added --dist worksteal to affected_tests run (local: 171/172 s to 123/103 s on one shard). Pushed 605e7d78, Windows run 50902604163.
- Green at 605e7d78 on Linux and Windows. worksteal cuts the idle time per Windows shard from 104-204 s to 12-31 s; balancing shows no measured gain. Reported.

### Next
- Orchestrator decides: worksteal alone (recommended) or with the duration balancing.
