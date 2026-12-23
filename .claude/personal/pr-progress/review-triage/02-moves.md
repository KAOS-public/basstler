## Review triage moves - PR #486 (branch review-triage/02-moves)

Plan
- Split pieces git #622, core #635, github #636 all merged; #486 now on main

Done
- main e5965cc4 merged at 9a0e7fa1; uv.lock = main's + basstler-rules
- neem-4 at 9a0e7fa1: every suite green (jq installed in container); ruff, krrood check --since main, uv lock --check pass
- Review: 9 of 10 threads resolved

Next
- CI at 9a0e7fa1
- Open on purpose: definitions.py krrood dedupe thread (needs krrood-core change)
- Ask user: krrood CI step stop continue-on-error? remove unused AttemptedGraphQLRequest.from_response, RenameDetection.file_candidates?
