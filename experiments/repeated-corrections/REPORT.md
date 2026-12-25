# Do small code corrections repeat from one pull request to later ones?

**Hardly. All three limits fixed beforehand are missed, so the idea of fixers learned from corrections is
closed for this repository.** The second number decides it clearly. The first is missed too, but less surely.

## Question and count

A *fixer* is a program that makes one kind of correction by itself. An earlier experiment learned fixers from
one correction. A fixer is worth having only if the same correction is needed again in a *later* pull request.

All 356 merged pull requests were read in the order of merging (`PROTOCOL.md`, pushed before the count):

- A *correction* is a small expression replaced inside one Python statement, found by comparing syntax trees.
  **Kind S** changes a line that the same pull request added; kind M changes code that was already on main.
- Its *shape* is the old and new expression with holes (`_0`) for what may vary. *Strict*: only variable
  names and literal values may vary. *Loose*: also what stands before a dot, and the names of called functions.
- A correction *repeats* when a pull request merged earlier holds the same shape.
- 22 *mass rewrites*, commits with one shape in more than 20 places (up to 688), are left out. That leaves
  11,407 of 23,953 corrections, 6,058 of them of kind S.

## Result

| | Limit | Found | 95% interval | |
|---|---|---|---|---|
| 1. Corrections of kind S in the last 100 pull requests seen earlier | 10% | 89 of 1,468, 6.1% | 2.5 to 10.2% | refuted, but the interval just holds 10% |
| 2. Of the 30 most repeated shapes, those a rule would be right to make | 10 | 2 of 30 | 1.8 to 21% (0.5 to 6 shapes) | refuted |
| 3. Of those, not covered by a check that existed then | 5 | 2 of 2 | 34 to 100% | refuted: only 2 were left |

Number 1 stays under 10% with loose shapes (7.6%), and when mass rewrites count as seen earlier (6.6%).
Two pull requests, #407 and #408, hold 47 of the 89. In number 2 the two judges, fresh runs of a language
model, agreed on all 30 shapes (interval 89 to 100%).

**The ceiling.** A perfect set of learned rules would have saved at most **89 corrections in 100 pull requests;
the middle pull request saves 0**. Only 19 of the 100 had any (loose: 111 in total, middle value 0). The two
shapes the judges accepted would have saved none: they last occurred in #18, before the last 100.

## The ten most telling shapes

"Back" is the number of pull requests that made the opposite change.

| Shape | Pull requests | Back | Judges | One real example |
|---|---|---|---|---|
| `_0` to `_0 \| None` | 14 | 8 | no | #157: `upstream_repository: Repository` to `Repository \| None` |
| `Path(_0)` to `_0` | 5 | 3 | no | #655: `Path(location).joinpath(...)` to `location.joinpath(...)` |
| `_0.name` to `_0` | 4 | 0 | no | #408: `self.local_before[head.name]` to `self.local_before[head]` |
| `dataclass(frozen=True)` to `dataclass` | 4 | 3 | no | #11: on `class SizeViolation` |
| `float` to `timedelta` | 4 | 0 | no | #407: `poll_interval: float = 4.0` to `timedelta = timedelta(seconds=4)` |
| `str(_0)` to `_0` | 4 | 1 | no | #48: `return str(value)` to `return value` |
| `_0.read_text(encoding='utf-8')` to `TextFile(_0).read()` | 3 | 0 | no | #222: `ast.parse(path.read_text(encoding='utf-8'))` to `ast.parse(TextFile(path).read())` |
| `'plan.yaml'` to `PlanDocument.MANIFEST` | 3 | 0 | **yes** | #2: `tmp_path / 'plan.yaml'` to `tmp_path / PlanDocument.MANIFEST` |
| `'roadmap.md'` to `PlanDocument.ROADMAP` | 3 | 0 | **yes** | #18: `ROADMAP_FILENAME = 'roadmap.md'` to `= PlanDocument.ROADMAP` |
| `int` to `PullRequestReference` | 2 | 0 | no | #407: `fork_pull_request: int` to `fork_pull_request: PullRequestReference` |

What repeats is mostly a decision about one place: may this be missing, is this a path or a text. 12 of the 30
shapes were also made the other way round. `TextFile` is right under this project's own rules, which the
judges did not see, and already has a hand-written fixer. Counting both forms of it as yes gives 4 of 30.

## Can the count be trusted?

- **Planted corrections:** the script reported the one that repeats, not the one that looks alike, and left
  out the mass commit (`results/control`).
- **Kind S or M:** in 200 random corrections of each kind, the old line stood somewhere on main before the
  merge in 195 of kind M and in 11 of kind S. The 11 seen are mostly common lines such as `@dataclass`.
- **30 read by eye, by the author of the count:** only 6 (20%, interval 10 to 37%) are really corrections, the
  same job in a better form. The other 24 follow from another change, such as a rename. None is an accident
  of the matching. So most of what is counted is not a mistake repaired, and the ceiling is generous.

## Not checked

- Corrections that add, remove or move whole statements, change several places together, or are larger than
  30 syntax nodes; files that are not Python; corrections made before the first commit of a branch.
- Shapes outside the 30 were not judged, and no person judged any. The judges were two runs of one model,
  so their agreement says little about whether both are wrong.
- The judges were started from the command line, because the tool the protocol meant was not available.
- The result is about this repository, whose own checkers may already have removed the repeating mistakes.

## Recommendation

Do not build fixers learned from corrections here, neither by a program nor by a language model. Write a
checker by hand when a rule is decided, as today: the same change is made many times
in mass rewrites, and few of those come back: counting them as seen earlier adds 8 repeats.

## Recompute

With this checkout's Python, in this folder: `collect.py ../.. 91e7c74b5 corrections.jsonl` (6 minutes), then
`count.py ../.. 91e7c74b5 corrections.jsonl results`; `control.sh` for the planted corrections. Test:
`pytest -o pythonpath="test_support experiments/repeated-corrections" test_support/test_repeated_correction_shapes.py`.
