"""Set up the folders of the writers. usage: prepare.py <work folder> chain|tests [project...]   writes <work>/<stage>/<project>/PROMPT.md"""

import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
work, stage = Path(sys.argv[1]), sys.argv[2]
uses = json.loads((HERE / "use.json").read_text())
for project, (form, kind) in json.loads((HERE / "kinds.json").read_text()).items():
    if sys.argv[3:] and project not in sys.argv[3:]:
        continue
    folder = work / stage / project
    folder.mkdir(parents=True)
    if stage == "tests":
        for name in ("requirements.md", "project.json"):
            shutil.copy(work / "chain" / project / name, folder)
        shutil.copy(HERE.parent / "harness/hidden_tests.py", folder / "check_form.py")
    prompt = (HERE / f"{stage}-prompt.md").read_text()
    for name, text in (("KIND", kind), ("FORM", form), ("USE", uses[form])):
        prompt = prompt.replace("{{" + name + "}}", text)
    (folder / "PROMPT.md").write_text(prompt)
