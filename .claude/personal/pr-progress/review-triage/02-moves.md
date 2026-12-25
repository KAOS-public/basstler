## Review triage moves - PR #486 (branch review-triage/02-moves)

Plan
- Stack: main <- #724 (02d-github-starts: ComparisonStart, start-commit tests, shared reviewed history in test_support) <- #486

Done
- main merged (NameBindings from main + relative imports + renames from the file as written); TextFile fix 8ca81981
- #724 opened from the github changes; #486 merged it at 719fb6d0, base retargeted; local review-triage 229, github 704

Next
- neem-4 + CI for #724 and #486 at 719fb6d0
- Open on purpose: definitions.py krrood dedupe thread
- Ask user: drop unused AttemptedGraphQLRequest.from_response, RenameDetection.file_candidates?
