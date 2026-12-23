"""Own recomputation from record/ files. usage: recompute.py <results/counted>"""
import itertools, json, sys
from pathlib import Path
from statistics import mean
R = Path(sys.argv[1]); P = ["ledger2", "rooms2", "tracker2"]
def rows(run, s): return [json.loads(l) for l in (run / f"record/step-{s:02d}-scenarios.jsonl").read_text().splitlines()]
def fault(r):
    w = r["first_wrong"]; e, f = w["expected"], w["found"]
    if not isinstance(f, dict) or "ok" not in f: return (w["command"]["do"], "no answer")
    if not (e["ok"] and f["ok"]): return (w["command"]["do"], e.get("error", "accepted"), f.get("error", "accepted"))
    return (w["command"]["do"], *sorted(k for k in {*e, *f} if e.get(k, "missing") != f.get(k, "missing")))
def before_shape(r):  # own reading: only differs by before wrapped in an object
    w = r["first_wrong"]; e, f = w["expected"], w["found"]
    if not (isinstance(f, dict) and "before" in f and "before" in e and isinstance(f["before"], dict) and not isinstance(e["before"], dict)): return False
    return {**f, "before": None} == {**e, "before": None} and list(f["before"].values()) == [e["before"]]
T = {}
for p in P:
  for a in "ANBC":
    for k in "123":
        run = R / f"{p}-{a}-{k}"; last = rows(run, 21); bad = [r for r in last if not r["passed"]]
        rec = [json.loads((run / f"record/step-{s:02d}.json").read_text()) for s in range(1, 22)]
        d = [x["dollars"] + x.get("dollars_of_lost_attempts", 0) for x in rec]
        T[p, a, k] = dict(faults=len({fault(r) for r in bad}), nobefore=len({fault(r) for r in bad if not before_shape(r)}),
            fail=100 * len(bad) / len(last), dollars=sum(d), growth=mean(d[-5:]) / mean(d[:5]), touched=mean(x["code_lines_touched"] for x in rec[1:]),
            lines=rec[-1]["lines"], test_lines=rec[-1]["test_lines"], dup=100 * rec[-1]["duplicated_share"], cx=rec[-1]["largest_complexity"],
            lost=sum(x.get("dollars_of_lost_attempts", 0) for x in rec), attempts=sum(x.get("attempts", 1) > 1 for x in rec), turns=sum(x.get("turns", 0) for x in rec),
            minutes=sum(x["seconds"] for x in rec) / 60, n=len(last))
for m in T["ledger2", "A", "1"]:
    print(f"{m:10}", " | ".join(f"{a} {mean(v:=[T[p,a,k][m] for p in P for k in '123']):8.2f} ({min(v):.2f}-{max(v):.2f})" for a in "ANBC"))
print()
def exact(m, a, b):
    obs, ch = 0, []
    for p in P:
        v = [T[p, a, k][m] for k in "123"] + [T[p, b, k][m] for k in "123"]
        obs += sum(v[:3]) - sum(v[3:])
        ch.append([2 * sum(v[i] for i in c) - sum(v) for c in itertools.combinations(range(6), 3)])
    tot = [sum(x) for x in itertools.product(*ch)]
    return sum(abs(t) >= abs(obs) - 1e-9 for t in tot) / len(tot)
def program_unit(m, a, b):
    d = [mean(T[p, a, k][m] for k in "123") - mean(T[p, b, k][m] for k in "123") for p in P]
    flips = [sum(s * x for s, x in zip(sg, d)) for sg in itertools.product((1, -1), repeat=3)]
    pflip = sum(abs(f) >= abs(sum(d)) - 1e-9 for f in flips) / 8
    md = mean(d); sd = (sum((x - md) ** 2 for x in d) / 2) ** .5
    t = md / (sd / 3 ** .5) if sd else float("inf")
    pt = 1 - abs(t) / (2 + t * t) ** .5 if sd else 0.0   # two-sided t, 2 df, closed form
    return [round(x, 2) for x in d], pflip, pt, (round(md - 4.303 * sd / 3 ** .5, 2), round(md + 4.303 * sd / 3 ** .5, 2))
for m in ("faults", "nobefore", "fail", "dollars", "touched", "lines"):
    for a, b in ("CB", "BA", "CA", "NA", "BN", "CN"):
        d, pf, pt, ci = program_unit(m, a, b)
        print(f"{m:8} {a}-{b} run-exact p={exact(m,a,b):.4f} | per program {d} signflip p={pf} paired-t p={pt:.3f} 95% {ci}")
print()
for k, v in T.items():
    if k[1] in "AC": print("-".join(k), v["faults"], v["nobefore"], round(v["fail"], 1))
