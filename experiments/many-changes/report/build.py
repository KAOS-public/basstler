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
    "N": ("One sentence", "--b", "Also told that whoever makes the next change has not seen the earlier requirements"),
    "B": ("Text", "--b", "Also told to keep every rule and design decision in a text file"),
    "C": ("Checked", "--c", "The same rules as small tests; a program runs them after each change and refuses it if one fails"),
}
TEXTS = {
    "TITLE": "Writing the rules down kept the program correct. Checking them by program added cost, but no gain we could see.",
    "ALT": "Line chart: failing hidden tests over 21 changes. The agent alone rises to 17 percent, checked rules end at 3 percent, one sentence and text stay at zero.",
    "LEAD": """<p>A coding agent changed the same small program 21 times. Each change was a new session that saw only the project folder and one new requirement. We did this with 3 programs and 4 ways of working, 3 runs each: 36 runs.</p>
<p>Alone, the agent left 2 to 10 different mistakes in every run. The surprise: one sentence, saying that whoever makes the next change has not seen the earlier requirements, was enough. All 9 of those agents then wrote the rules down on their own and ended without a mistake. None of the 9 agents alone did so.</p>""",
    "CAUGHT": """<p>Bank program, change 15 (planned payments). The agent moved some code into a shared part and broke the old command <code>hold</code>, which sets money aside. The program crashed, two old checks failed, and the agent repaired it in the same session.</p>
<p>This was the only such case we found in 9 runs with 21 changes each. An ordinary test could have caught it too.</p>""",
    "MISSED": """<p>Room booking, change 5. Rule: every <code>set_…</code> command answers with the old value. For <code>set_gap</code> that is <code>0</code>. The agent answered <code>{"minutes": 0}</code> and wrote a check that demands exactly this. The check passed, and the mistake came back in two later commands.</p>
<p>The agent writes both the program and the checks, so a rule it misreads is wrong in both. The rule’s only example invites this; two of the 9 agents alone made the same mistake.</p>""",
    "LIMITS": """<ul><li>It does not show that checks are useless. Text alone already gave zero mistakes, so checks had nothing left to improve.</li>
<li>The programs are small (about 450 to 650 lines) and one model was used. The same assistant wrote the requirements and the checker, which should favour written rules. Other sessions wrote nearly all hidden tests.</li>
<li>We chose these programs because the agent alone did too well on three easier ones.</li>
<li>With 3 runs per program, a small difference would be missed. If all ways were equally good, a gap as large as that between “alone” and any other way would appear less than once in 1,000 tries. The gap between “checked” and “text” would appear in half of them, so it says nothing.</li></ul>""",
    "NEXT": """<p>The one sentence is worth trying in real projects: here it cost about 8% more than the agent alone. Text cost 2.2 times as much, checks 2.4 times.</p>
<p>To learn whether checks help, we need tasks where written rules alone still fail. Published tasks such as SlopCodeBench are the best candidate: there, agents do get worse from step to step. This session was refused access to them twice. Once access is allowed, first run “one sentence” on them. Only if it makes mistakes is a comparison with checks worth its cost.</p>""",
}


def main():
    summary, found = json.loads((RESULTS / "summary.json").read_text()), chains(RESULTS)
    steps = lambda arm: [round(s["failing"], 2) for s in summary["steps"][arm]]  # noqa: E731
    assert steps("N") == steps("B") == [0] * 21, "N and B no longer share one line"
    data = {
        "max": 50,
        "arms": [{"name": name, "color": color, "what": what, "faults": summary["arms"]["faults"][arm], "dollars": summary["arms"]["dollars"][arm]}
                 for arm, (name, color, what) in ARMS.items()],
        "lines": [{"name": "Alone", "color": "--a", "values": steps("A"), "shift": 0}, {"name": "Checked", "color": "--c", "values": steps("C"), "shift": -6},
                  {"name": "One sentence, text", "color": "--b", "values": steps("N"), "shift": 6}],
        "thin": [{"color": ARMS[arm][1], "values": [round(failing(r), 2) for r in records]} for (_, arm, _), records in found.items() if arm in "AC"],
    }
    page = (HERE / "template.html").read_text(encoding="utf-8").replace("@DATA@", json.dumps(data))
    for name, text in TEXTS.items():
        page = page.replace(f"@{name}@", text)
    (HERE / "page.html").write_text(page, encoding="utf-8")


if __name__ == "__main__":
    main()
