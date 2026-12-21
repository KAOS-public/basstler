## PR progress: #522 (shards balanced by recorded test durations, #497)

### Plan
- Plugin options --shard-durations / --record-test-durations, workflows record and upload, committed records per OS refreshed from artifacts.

### Done
- Green at 4d70cdc0 on Linux and Windows (50896783707); 5540 tests against 5514, no suite smaller. Work per shard is even within 1% by the record, but job times did not improve (Windows 18.0/13.9/11.8/17.5 min against 11.7/17.5/10.2/11.4): runner speed varies more.

### Next
- Finish the local trial of xdist --dist worksteal against load; add it only if it clearly helps. Put the measured times in the description. Report to the orchestrator, naming the plain-dataclass choice.
