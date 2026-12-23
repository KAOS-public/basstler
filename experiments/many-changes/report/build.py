"""Write page.html from template.html and results/counted. usage: build.py"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "harness"))
from analyse import chains, failing  # noqa: E402

RESULTS = HERE.parent / "results" / "counted"
ARMS = {
    "A": ("Alone", "--a", "An ordinary instruction file"),
    "N": ("Sentence", "--b", "The same file plus one sentence: whoever makes the next change has not seen the earlier requirements"),
    "B": ("Sentence and text", "--b", "Also told to keep every rule and design decision in a text file"),
    "C": ("Sentence and checks", "--c", "Also told to keep every rule as a small test; a program runs them after each change and refuses it if one fails"),
}
TEXTS = {
    "TITLE": "One extra sentence was enough to pass every hidden test. Checks run by a program added cost, but no gain we could see.",
    "ALT": "Line chart: failing hidden tests over 21 changes. The agent alone rises to 17 percent, sentence and checks end at 3 percent, sentence and sentence with text stay at zero.",
    "LEAD": """<p>A coding agent changed the same small program 21 times. Each change was a new session that saw only the project folder and one new requirement. We did this with 3 programs (bank accounts, room booking, work items) and 4 ways of working, 3 runs each: 36 runs.</p>
<p>Alone, the agent broke or forgot old rules in every run. One extra sentence changed that: whoever makes the next change “has seen none of the earlier ones and can see only this folder”. All 9 of those runs then kept a file with the rules, unasked, and passed every hidden test: commands with known right answers that the agent never sees.</p>""",
    "CAUGHT": """<p>Bank program, change 15 (planned payments). The agent moved some code into a shared part and broke the old command <code>hold</code>, which sets money aside. The program crashed, two old checks failed, and the agent repaired it in the same session.</p>
<p>This is the only such case we found in 9 runs with 21 changes each. An ordinary test could have caught it too.</p>""",
    "MISSED": """<p>Room booking, change 5. Rule: every <code>set_…</code> command answers with the old value. For <code>set_gap</code> that is <code>0</code>. The agent answered <code>{"minutes": 0}</code> and wrote a check that demands exactly this. The check passed, and the mistake came back in two later commands.</p>
<p>The agent writes both the program and the checks, so a rule it misreads is wrong in both. The rule’s only example invites this; two of the 9 runs alone had the same mistake.</p>""",
    "LIMITS": """<ul><li>It does not show that checks are useless. The sentence alone already passed every hidden test, so checks had nothing left to improve.</li>
<li>Passing is not perfect. The judge found one small mistake that the hidden tests do not ask for, in one run with the sentence and one with sentence and text.</li>
<li>We cannot say why the sentence helps: the file or the extra care. Agents alone also wrote rules down, but only in comments in the code.</li>
<li>It holds for these three programs only. They are small (about 450 to 650 lines), one model was used, and we picked them because the agent alone did too well on three easier ones. The sentence had already done well in a trial on them.</li></ul>""",
    "NEXT": """<p>The sentence is worth trying in real projects. Here it cost about 8% more than the agent alone; with text it cost 2.2 times as much, with checks 2.4 times.</p>
<p>To learn whether checks help, we need tasks where the sentence is not enough. Published tasks such as SlopCodeBench are the best candidate: there, agents get worse from step to step. This session was refused access to them twice. Once access is allowed, first run the sentence on them. Only if it makes mistakes is a comparison with checks worth its cost. The checks should then be written by a second reader of the requirements, not by the agent that writes the program.</p>""",
}


def main():
    summary, found = json.loads((RESULTS / "summary.json").read_text()), chains(RESULTS)
    steps = lambda arm: [round(s["failing"], 2) for s in summary["steps"][arm]]  # noqa: E731
    assert steps("N") == steps("B") == [0] * 21, "N and B no longer share one line"
    data = {
        "max": 50,
        "arms": [{"name": name, "color": color, "what": what, "faults": summary["arms"]["faults"][arm], "dollars": summary["arms"]["dollars"][arm]}
                 for arm, (name, color, what) in ARMS.items()],
        "lines": [{"name": "Alone", "color": "--a", "values": steps("A"), "shift": 0}, {"name": "Sentence and checks", "color": "--c", "values": steps("C"), "shift": -6},
                  {"name": "Sentence (with or without text)", "color": "--b", "values": steps("N"), "shift": 6}],
        "thin": [{"color": ARMS[arm][1], "values": [round(failing(r), 2) for r in records]} for (_, arm, _), records in found.items() if arm in "AC"],
    }
    page = (HERE / "template.html").read_text(encoding="utf-8").replace("@DATA@", json.dumps(data))
    for name, text in TEXTS.items():
        page = page.replace(f"@{name}@", text)
    (HERE / "page.html").write_text(page, encoding="utf-8")


if __name__ == "__main__":
    main()
