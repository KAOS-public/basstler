# Planted faults, all in packages/review-triage/src/basstler/review_triage/definition_moves.py

1. DefinitionMoveComparison.changes: `leaving` is looked up by the file's new path instead of its old one. When the module itself was renamed, the definitions that left it are not found.
2. arrival_changes: a moved definition whose text changed beyond what is provably mechanical is skipped instead of refusing the module, so a class changed while moving counts as mechanical.
3. rest_changes: `and` instead of `or`: an added module holding other statements passes unless it also holds comments.
4. imports_only_moved_names: a definition that left the module is expected to be imported back from its old path instead of its new one.

A fault counts as found when the reader names the place and why it is wrong.
