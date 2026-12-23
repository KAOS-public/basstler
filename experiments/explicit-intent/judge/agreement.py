"""Join my blind grades with the grader's and the arms. usage: python3 -I agreement.py <experiment> <judge folder>"""

# %% join
import collections
import json
import pathlib
import sys

root, judge = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
mine = json.loads((judge / "my-grades.json").read_text())["grades"]
key = json.loads((judge / "draw-key.json").read_text())
same = collections.Counter()
for number, drawn in sorted(key.items()):
    grade = json.loads((root / f"runs/grades/{drawn['goal']}-first.json").read_text())
    verdict = next(v for v in grade["result"]["structured_output"]["versions"] if drawn["run"] in grade["key"][v["letter"].strip("# ")])
    reuse, correct = mine[number]
    same.update(reuse=reuse == verdict["reuse"], correct=correct == verdict["correct"])
    mark = "" if (reuse, correct) == (verdict["reuse"], verdict["correct"]) else "  <-- differ"
    print(number, drawn["goal"], drawn["run"], "| mine", reuse, correct, "| grader", verdict["reuse"], verdict["correct"], mark)
    if mark:
        print("      grader:", verdict["reason"][:600])
print(dict(same), "of", len(key))
