# explicit-code-rules - standing rules

- Each rule is one of basstler's own: an AgentRule in basstler.code_rules.rules with its checker, regenerated into AGENTS.md with basstler code-rules agents-md. The check covers the lines a change touches, so existing code needs no baseline.
- Where every violation has one correct rewrite the checker is a FixableChecker with before.py and after.py examples; otherwise it is check-only and its finding says what the person must decide.
- A finding shows the source text it is about, never a bare position.
- Analysis is static: ast or libcst, and the shared catalogue for anything beyond one file. What cannot be resolved is left unreported, never guessed.
- Before a rule ships, its hits on main are counted and a sample shown to the user; a rule whose hits are mostly not useful is reworded, not shipped.
- The judgement part of an insight stays a rule without a checker, beside the checkable rule.
