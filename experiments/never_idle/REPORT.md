# Never idle: can a loop find its own next useful work?

**Short answer.** Yes, but not the way we planned. The search programs we built run by
themselves and know when to stop, but only 6 of their 33 pieces of work were worth a pull
request. A simpler loop did better: ask a fresh agent for one improvement, tell it what was
already found, and accept only an answer with **a test that fails today**.

Open [`loop.html`](loop.html) to see every round: the proof, the change, the judge's words.

## The problem and the idea

An orchestrator (a session that starts other sessions on planned work) runs out of work it
may do, because the rest waits for an answer. It then stops, or starts something nobody
wanted. The idea: one command finds the next work by proof. Each **finder** is a small
program that looks for one kind of defect and gives the place, the evidence, and a check
that fails until it is fixed.

## How to try it

```bash
basstler find-work next docs packages      # the next piece of work and its proof
python experiments/never_idle/measure.py   # recomputes every number below
```

## What was measured

The numbers needed were committed first ([`HYPOTHESIS.md`](HYPOTHESIS.md)). **Readers** are
fresh agents who judged mixed lists without knowing where a line came from. In brackets: the
range that holds the true share with 95% certainty.

| Claim | Needed | Measured | |
|---|---|---|---|
| Findings are true | 70% | 19 of 30, 63% (46-78%) | refuted |
| Worth a pull request | 50%, and close to plan items | 3 of 20, 15% (5-36%); plan items 7 of 20 | refuted |
| 10 rounds alone, results pass a judge | 7 | 4 | refuted |
| No drift into trivia | no fall by over a third | first five rounds 0, last five 3 | held, only because the weakest finders came first |
| Does not feed on its own changes | at most 10% | 0 of 28 | held |
| Knows when to stop | on a small clean project | yes | held, but it missed three problems there |

**The simple rivals.** Ten agents asked only "find something worth improving" were right and
wanted 10 of 10 times, but named only 4 different problems. Told what was already found and
made to bring a failing test, 6 of 6 brought a new, wanted problem (61-100%). The existing
rules check gave 0 of 10 violations worth a pull request.

**Stopping.** On the small project, these agents kept naming a real problem while one was
left, and answered "nothing" 3 of 3 times once all were repaired. One small project is a good
sign, not a proof.

**Cost.** Finders use no tokens; such an agent used 113,000 to 188,000 for each finding.

## Where the loop went wrong

- **Not a defect (5 of 14 rounds).** Finders cannot see code that Python itself or a base
  class uses, nor tests that start another process or run only in CI.
- **True but not wanted.** Proof shows that a finding is true, not that it matters.
- **Fixed in the letter only (2 rounds).** The check passed, but the judge threw the change
  away. A check does not replace a judge.

## What this does not show

- Readers and judges are agents, not the user, and may share the finding agents' taste. One
  session wrote the finders and built the rounds.
- The simpler loop was measured on finding only; what it found was not built and judged.
- Four finders were not built, among them "a plan goal without an item" and "an item called
  done that is not".

## Recommendation: drop the finders, go on with the simpler loop

Do not land this branch. Build three small pull requests instead:

1. **A record of findings** (found, set aside, done), so nothing is proposed twice.
2. **A command that accepts a finding only with its test**, and refuses one that passes today.
3. **The skill that runs the loop**: ask, accept, build, let a fresh agent judge, and end when
   two agents in a row answer "nothing". It never merges.

Before the third, run 10 full rounds of it on basstler, with the user judging some results.

**Useful whatever is decided:** 11 likely bugs found on the way, each its own pull request:
six [with a failing test](data/follow_up_tests.patch) ([described
here](data/follow_up_agents.jsonl)), four [named by the plain agents](data/plain_agents.jsonl),
and one [already fixed](data/rounds/13.patch): `basstler stack check` reports a conflict for a
branch that does not exist.

No command was refused during the experiment.
