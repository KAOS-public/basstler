"""Set up the folders of the writers. usage: prepare.py <work folder> chain|tests [project...]   writes <work>/<stage>/<project>/PROMPT.md"""

import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
work, stage = Path(sys.argv[1]), sys.argv[2]
uses = json.loads((HERE.parent.parent / "one-sentence/writers/use.json").read_text())
rules = json.loads((HERE / "rules.json").read_text())
for project, (sort, form, kind) in json.loads((HERE / "kinds.json").read_text()).items():
    if sys.argv[3:] and project not in sys.argv[3:]:
        continue
    folder = work / stage / project
    folder.mkdir(parents=True)
    if stage == "tests":
        shutil.copy(work / "chain" / project / "requirements.md", folder)
        (folder / "project.json").write_text(json.dumps({"kind": form}))
        shutil.copy(HERE.parent.parent / "one-sentence/harness/hidden_tests.py", folder / "check_form.py")
        text = (folder / "check_form.py").read_text()
        (folder / "check_form.py").write_text(text.replace("STEPS = 20\n", "STEPS = 24\n"))
    prompt = (HERE / f"{stage}-prompt.md").read_text()
    for name, text in (("KIND", kind), ("FORM", form), ("USE", uses[form]), ("RULES", rules[sort])):
        prompt = prompt.replace("{{" + name + "}}", text)
    (folder / "PROMPT.md").write_text(prompt)
