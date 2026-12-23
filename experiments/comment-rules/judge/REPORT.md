# Judge report: eight code-rule checkers, commit 36f06de45
The counts are right. The acceptance numbers are generous. The fix can write code that does not parse.
## 1. Main table, recomputed (recount.py)
- Every cell matches: findings, per 1,000 lines, this repository, both readers, "same answer", 171 fixes in 9 projects.
- A fresh survey of nox, briefcase, pdm, mkdocs, cibuildwheel and tox matches findings.jsonl exactly.
- No verdict or sample was changed after it was committed (history.py).
- The history does not show a bar fixed before counting. "8 of 10" first appears in 259990024.
  By then all 330 author verdicts and 228 Sonnet verdicts were committed. No earlier plan is in the repository.
- "Ready" is read on the last sample. For mechanism and conversion the table shows both draws added up.
- Samples take the projects in turn. So the rates are per project, not per finding.
  mypy holds 46% of abbreviated-name findings but 2 of the 30 in its last sample.
- The author reader wrote the checkers. His reasons repeat: 27 of 60 abbreviation verdicts say the same words,
  and 46 of 60 nesting verdicts do.
- 24 of 30 has a wide margin, about 62% to 91%. "Ready" for nesting is within noise.
## 2. Fresh sample, judged by me (draw.py, judge-sample.jsonl; fixed seed, none seen before)
Standard: would a careful maintainer of that project thank you for the change?

| Rule | Worth it | Right but not worth it | False alarm | I accept | Maker (author/Sonnet) |
|---|---|---|---|---|---|
| abbreviated-name | 2 | 16 | 7 | 8% | 90% / 83% |
| nested-main-branch | 13 | 12 | 0 | 52% | 80% / 80% |
| primitive-for-concept | 2 | 3 | 10 | 13% | 27% / 30% |

- abbreviated-name, worth it: resp (pdm), av_opt_list_str (nox).
  False alarms: env_collectors (a config key), params (dvc), site_dir (mkdocs setting), Pep517VirtualEnvPackager,
  VirtualEnv, params (RFC field of an HTTPS record), repo (the class is Repo).
  If a project has decided to spell every word out, I would accept 18 of 25 (72%). That is the whole disagreement:
  the maker scored against basstler's house rule, not against the project's own habit.
  He accepted env, cmd, msg, dir and repo renames in other people's projects.
- nested, worth it: J-05 06 07 10 11 15 16 17 18 19 22 23 24. The rest move 4 to 8 lines for little gain.
  The maker accepts nearly every block that passes the filters.
- primitive, worth it: basstler commit (J-01) and notes_branch (J-10). J-01 names the wrong class: `Commit` is a
  GraphQL payload there, not a commit id. Typical false alarms: url/URL (a setting type), op/Op (compiler IR),
  version/Version, section/Section, error_code/ErrorCode, and a test parameter under unit_test/.
## 3. The 10,182 abbreviation findings (abbr.py, abbr2.py)
- arg 10%, env 9.5%, expr 7%, dir 7%, msg 6.5%, func 3%, repo 3%, ctx 3%, cmd 3%, deps 3%. Top ten: 55%.
- 65% use a common Python or library short form (env, dir, args, cfg, cmd, msg, params, func, exc, src, ctx, ...).
- 55% use a short form that also appears in a class name of that project (43% in three or more classes):
  mypy `Expr`, `Stmt`; tox and hatch `Env`; dvc `Cmd`. These are the project's own words.
- 40% name something importable without a leading underscore: functions, classes, fields and their parameters.
  Renaming those can break callers. 51% are local variables; only these are clearly safe.
- "Outside the tests" is wrong: `unit_test/` is not seen as tests (module_source.py:633).
  280 findings come from it, 142 of them `tmp_path`, a name pytest sets and the maker himself rejected.
  The same test looks at every part of the absolute path, so a clone under a folder `test` would read as all tests.
## 4. The fix of nested-main-branch
28 small programs (fix/before), fixed with `basstler code-rules fix`, run before and after. Plus 5 more (fix2/).
- Same output: else branch; code after the if; for-else; while-else; try/finally; with; generator; yield from with
  a value; async; async generator; walrus; custom __bool__, __eq__, __lt__, __contains__; NaN and set order;
  chains; and/or with side effects; comments and docstrings; match; two levels; nested function; elif and break;
  tabs; loop with return; type narrowing; `if not(a)`; backslash; multi-line strings; class body; global.
  p02 (tail after the if) was rightly left alone.
- BROKEN (p16, q2, q3): parentheses around a whole `not` expression are dropped.
      if (not a                    becomes        if a
              .b):                                        .b:
  SyntaxError. The command reports "Fixed" and writes the file. Black writes this shape for long `not x in y`.
  Cause: NegatedCondition returns `condition.expression` and loses the outer parentheses.
  All 12 projects parse after the fix, so none hit it. The behaviour claim "preserved" is false as stated.
- A `# pragma: no cover` on the if moves to the guard only, so coverage changes (q5).
- Across the 12 projects the fix writes 94 `if not (...)` lines, many like `if not (x >= 1):`. Correct, but
  a maintainer would rewrite them.
- Real projects, only this fix applied (fixnested.py), neither was fixed by the maker:
  cibuildwheel unit_test: before and after 3 failed, 1086 passed, 71 skipped.
  dvc tests/unit: before and after 6 failed, 1314 passed, 3 skipped, 6 errors, the same names.
  (I first had to copy the generated dvc/_version.py into the fixed copy.)
  I read all cibuildwheel rewrites and about half of dvc's, over 20. All equivalent; about 3 read worse.
- Separate trap: the message says "`basstler code-rules fix` fixes it". In a foreign project that command applies
  every house fix, not one rule. In my first run 10 of 12 projects gained `import basstler` lines, and
  cibuildwheel's tests stopped importing (16 collection errors). The maker's script used one checker only.
## 5. The 20 past pull requests
- The 7 lines hold. At each one the reviewer's words ask for a type: [seven quoted review
  comments left out: this repository is public and quotes none].
- In 2 of the 7 the checker names another class than the reviewer meant (NotesBranch for Branch; the GitHub
  Account for a Windows account). The place is right, the advice is not.
- It missed many of the reviewer's type remarks in #408 (path types, pull request type, commit at other lines).
- The rules were written from this reviewer's habits and then tested on his recent reviews. So this is not a
  blind test. #408 alone gives most of the findings. The report does not say either.
- "Most recently updated" does not obviously favour the rule. I did not rebuild the list.
## 6. One sentence instead of a checker
- Nesting and class-shown primitives: 0 violations even with no instructions. These tasks measure nothing.
- Abbreviations (7 of 10 to 0) and hidden class (8 to 0) show an effect. It comes from the whole AGENTS.md,
  one model, one try per task, small new files, counted by the checker (which knows only listed words).
- "Instructions are enough" is supported only for those two rules on tiny tasks. The extra sentence added nothing
  measurable, because the baseline was already 0.
- For long work one would need: agent tasks of many steps in a real repository with old code that breaks the
  rule, instructions given once at the start, several runs per arm, violations per added line, with and without
  the checker in the loop, and judged partly by hand.
## 7. The code
- Good: each rule is declared with its checker in one place. A new rule needs no new list or if-chain
  (measurement and survey find checkers from the rules). ruff passes. The new files pass `code-rules check
  --all-lines` except 2 lines in test_instructions.py.
Worst five:
1. nested_main_branch.py `NegatedCondition.syntax_tree`: the syntax error above; no test or parse check catches it.
2. module_source.py:633 `is_test`: misses unit_test/, reads absolute path parts.
3. value_stored_twice.py `NeighbouringValue`: redeclares FieldSource's name, annotation, has_default, node;
   built from a FieldSource twice. `is_optional` searches the unparsed text for "None" and "Optional".
   `type_meant` does not say it holds a class or a string.
4. repository_source.py `modules`: a one-worker thread pool used to catch parse errors without `try`.
   Nothing says so; a reader cannot guess it.
5. report.html: "“The two kept rules” were not named anywhere" means nothing to a newcomer. "Narrow", "findings",
   "ready" against "of 30", and "0 with basstler's own" are not explained beside the numbers.
   Also: the message "or name the value for the part of it that it holds" needs two readings.
- Reuse: ClassSource/FunctionSource/import following are new (hand-written on `ast`). libcst's
  QualifiedNameProvider is already used in code_modification/references.py. It would not give cross-file class
  lookup alone, so I do not call this clear duplication.
## 8. Keep, narrow, drop
| Rule | Maker | Me |
|---|---|---|
| abbreviated-name | keep | Narrow. Keep as a basstler house rule (3 findings). Do not offer it as-is to other projects. |
| nested-main-branch | keep with fix | Keep the rule. Hold the fix until the parentheses bug is fixed and the output is parsed. |
| primitive-for-concept | narrow | Agree, worth it for basstler only. |
| value-stored-twice | narrow | Drop. |
| mechanism-word-name, method-ignores-self, forwarding-method, hand-written-conversion | drop | Agree. |

Narrow estimates, rough:
- primitive limited to branch, commit, repository, account names: 81 findings, 79 in basstler. I read 12 at
  random; about 8 or 9 are worth it under basstler's rule (about 70%). Small sample. Worth it: cheap.
- value-stored-twice only where the caller passes the same value: in the author's last sample that is about 10 of
  30, so some 25 findings in a million lines, two thirds in mypy. Needs call-site analysis. Not worth it.
- nested with a floor of about 9 lines: 233 of 372 remain (8+ lines between first and last). My accepted cases
  sit above it, but I used size in judging, so this is not independent evidence.
## Claims that hold
- Table numbers, findings counts, 993,098 lines, and reproducibility on six projects.
- Fixing only this rule broke no tests in two further projects. All 12 projects still parse.
- The 7 reviewer lines.
- ruff PLR6301 and pylint no-self-use report all 30 sampled method-ignores-self findings.
- Six rules are not ready.
## Claims that fall
- "It keeps behaviour": it can produce a syntax error.
- abbreviated-name at 27/30 as a measure of value to other projects.
- "outside the tests".
- A bar fixed before counting: not shown by the history.
- "For small tasks the instructions are enough", for all three rules.
## Not checked
- The project's own tests: the named interpreter has no pytest. I changed no dependencies.
- The 171 fixed places and nine suite runs of the maker were not rerun. mypy's tests were not run after the fix.
- Whether the pull request list is really the 20 latest; the AGENTS.md sentence claims beyond a text search.
- The other-tools claim for the seven other rules; the "type checker would not" judgement.
- My verdicts are one reader's, an AI, with 8 to 16 lines of context per finding.
- One command was refused by the permission check (an `rm -rf fixed/*` on my own empty output folder). It did not
  run. It was not needed; I used a new folder name. Nothing was deleted.
