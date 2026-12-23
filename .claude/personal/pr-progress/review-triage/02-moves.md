## Review triage moves - PR #486 (branch review-triage/02-moves)

Plan
- git changes split into #622 (branch review-triage/02a-git); #486 stacked on it; wait on CI for both

Done
- main (ddc3c9f3) merged at f64433fb; krrood check --since main clean apart from typing imports
- Split leftovers fixed with tests: AnnotatedType fields/single_class_name, RenameSource.finds_moves, recorded_in join_value, UnknownRecordedPlanError fields
- Review: dataclass rename sources/judgments, RecordedPlan as DataclassInstanceEnum, DeclaredDistributions/TestHomes methods, Definition base, DottedPath, Author/RestReview in test reader, GitCommit for CommitRange/StartCommit/merge_base
- Pushed 4891a0f3; local suites green there (review-triage 195, core 491, git 60, github 511, reviews 238, rules 290, stack 455, basstler 1702); 6 threads resolved, description updated

Next
- CI green at 259561f1; pushed fb37dbe7 (merged 02a-git, all suites green locally); CI green at fb37dbe7, #622 CI green at 08d5f881
- Open threads awaiting user: krrood-core dedupe of definitions.py, LineSpan/krrood Bounds (frozen), Annotated on RestReview.commit, typing the other dict payloads
- Ask user: remove unused RenameDetection.file_candidates? recorded_plans.py/workspace_packages.py/review_samples.py are unused in this piece (belong to #492/#495)
