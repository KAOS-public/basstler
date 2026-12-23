"""Where the gold functions of pilot goals rank in the program's answers. usage: tune_program.py GOALS.json ..."""

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from goal_query import question_of
from statement_answers import StatementProgram

programs = {}
for path in sys.argv[1:]:
    for goal in json.load(open(path)):
        project = goal["project"]
        programs.setdefault(project, StatementProgram(pathlib.Path(__file__).parent.parent / "statements" / f"{project}.json"))
        asked = question_of(goal)
        answers = programs[project].answer(asked["text"], asked["have"], asked["want"], count=15)
        ranks = {g.split("::")[-1]: next((n for n, a in enumerate(answers, 1) if any(c.place == g for c in a.calls)), None) for g in goal["reused"]}
        print(goal["key"], ranks, "| top", [(" > ".join(c.name for c in a.calls), round(a.score, 1)) for a in answers[:3]])
