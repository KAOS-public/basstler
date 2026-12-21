## PR progress: #522 (shards balanced by recorded test durations, #497)

### Plan
- Plugin options --shard-durations / --record-test-durations, workflows record and upload, committed records per OS refreshed from artifacts.

### Done
- Plugin, workflows, tests. Fixed: plugin must load without basstler-core (build suite); quick tests weigh 0.1 s and are left out of the joined record. linux.json filled from run 50893445591.

### Next
- When Windows run 50893440190 (at 8835dd69; build suite fails there, expected) ends: join its artifacts into windows.json, push, dispatch Windows. Compare shard times and per-suite counts with main (Windows 50887873049; Linux on fc11a179). Report, naming the plain-dataclass choice.
