## PR progress: #522 (shards balanced by recorded test durations, #497)

### Plan
- Plugin options --shard-durations / --record-test-durations, workflows record and upload, committed records per OS refreshed from artifacts.

### Done
- Plugin, workflows, tests. Fixed: plugin must load without basstler-core (build suite); quick tests weigh 0.1 s and are left out of the joined record. linux.json filled from run 50893445591. windows.json filled from run 50893440190. Linux Tests green at 0e0eb417.

### Next
- Read Windows run 50896783707 and Linux Tests on the new head. Compare shard times and per-suite counts with main (Windows 50887873049; Linux on fc11a179). Report, naming the plain-dataclass choice.
