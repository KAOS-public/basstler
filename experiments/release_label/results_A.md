# Decisions on set A

Agreement: 27 of 33. Slowest: 10.9 s.

| label | program: patch | minor | major |
| --- | --- | --- | --- |
| patch | 27 | 4 | 1 |
| minor | 0 | 0 | 0 |
| major | 1 | 0 | 0 |

- #521: label patch, program major, DISAGREES
  - removes or renames the reusable workflow input `windows-tests.yml directories` (.github/workflows/windows-tests.yml:11 in the base)
- #522: label patch, program patch, agrees
- #523: label major, program patch, DISAGREES
- #524: label patch, program patch, agrees
- #525: label patch, program patch, agrees
- #526: label patch, program patch, agrees
- #527: label patch, program patch, agrees
- #528: label patch, program patch, agrees
- #529: label patch, program patch, agrees
- #530: label patch, program patch, agrees
- #531: label patch, program patch, agrees
- #532: label patch, program patch, agrees
- #533: label patch, program patch, agrees
- #534: label patch, program minor, DISAGREES
  - adds the environment variable `BASSTLER_REPOSITORY_URL` (packages/notes/src/basstler/setup/environment.py:20 in the head)
- #536: label patch, program patch, agrees
- #537: label patch, program patch, agrees
- #538: label patch, program patch, agrees
- #539: label patch, program patch, agrees
- #540: label patch, program patch, agrees
- #541: label patch, program patch, agrees
- #542: label patch, program patch, agrees
- #544: label patch, program patch, agrees
- #545: label patch, program patch, agrees
- #546: label patch, program patch, agrees
- #547: label patch, program patch, agrees
- #548: label patch, program patch, agrees
- #549: label patch, program patch, agrees
- #550: label patch, program patch, agrees
- #551: label patch, program minor, DISAGREES
  - adds the playbook component `SetupCheck` (packages/notes/src/basstler/setup/checks.py:38 in the head)
  - adds the setup step `ToolingFilesCheck` (packages/notes/src/basstler/setup/checks.py:71 in the head)
  - adds the setup step `SessionStartHookCheck` (packages/notes/src/basstler/setup/checks.py:104 in the head)
  - adds the setup step `IgnoredLocalInstructionsCheck` (packages/notes/src/basstler/setup/checks.py:139 in the head)
  - adds the setup step `WrittenLocalInstructionsCheck` (packages/notes/src/basstler/setup/checks.py:167 in the head)
  - adds the setup step `PackageDependenciesCheck` (packages/notes/src/basstler/setup/checks.py:193 in the head)
  - adds the setup step `FeatureTipsCheck` (packages/notes/src/basstler/setup/checks.py:222 in the head)
- #552: label patch, program minor, DISAGREES
  - adds the command group `basstler setup` (packages/notes/src/basstler/setup/inspection.py:209 in the head)
- #553: label patch, program patch, agrees
- #554: label patch, program minor, DISAGREES
  - adds the setup step `NotesSettingCheck` (packages/notes/src/basstler/setup/notes_location_checks.py:34 in the head)
  - adds the setup step `NotesRemoteCheck` (packages/notes/src/basstler/setup/notes_location_checks.py:82 in the head)
  - adds the setup step `NotesBranchNameCheck` (packages/notes/src/basstler/setup/notes_location_checks.py:97 in the head)
  - adds the setup step `NotesPathCheck` (packages/notes/src/basstler/setup/notes_location_checks.py:112 in the head)
  - adds the setup step `NotesRemoteUrlCheck` (packages/notes/src/basstler/setup/notes_location_checks.py:127 in the head)
- #560: label patch, program patch, agrees
