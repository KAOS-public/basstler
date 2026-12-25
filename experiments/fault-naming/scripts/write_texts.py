"""Let a fresh helper write the texts. It sees the protocol, the pilot changes and the base text, and no case, result or repair.

usage: write_texts.py PILOT.json WORK LIST_EXAMPLE [NOTES] (model from HELPER_MODEL; NOTES: a file saying what the pilot showed)
"""

import json
import os
import pathlib
import shutil
import sys

here = pathlib.Path(__file__).parent.resolve()
sys.path.insert(0, str(here))
from headless_agent import answered, run
from money import paid
from run_readers import git

TEXTS = ("reader", "effects", "examples", "join")
cases, work, example, *notes = sys.argv[1:]
work, prompts = pathlib.Path(work).resolve(), here.parent / "prompts"
folder = work / "texts"
shutil.rmtree(folder, ignore_errors=True)
(folder / "pilot").mkdir(parents=True)
shutil.copy(here.parent / "protocol.md", folder)
shutil.copy(here.parent / "../statement-alarm/prompts/reader.md", folder / "last-reader.md")
shutil.copy(example, folder / "list-example.md")
tool = (here / "example_tool.py").read_text()
(folder / "tool.txt").write_text(tool[tool.index("DESCRIPTION") : tool.index("def command")])
for case in json.load(open(cases)):
    diff = git(work / "clones" / case["project"], "diff", f"{case['change']}^1", case["change"], encoding="utf-8", errors="replace")
    (folder / "pilot" / f"{case['key']}.md").write_text(f"{case['message']}\n\n{diff}")
prompt = (prompts / "write-texts.md").read_text()
if notes:
    for name in TEXTS:
        shutil.copy(prompts / f"{name}.md", folder / f"now-{name}.md")
    prompt += f"\n\nThe files `now-*.md` are the texts as they are. The pilot showed this; change only what it asks for:\n\n{pathlib.Path(notes[0]).read_text()}"
schema = {"type": "object", "required": [*TEXTS], "properties": {name: {"type": "string"} for name in TEXTS}}
outcome = paid("pilot/texts", 1.5, lambda: run(prompt, folder, os.environ["HELPER_MODEL"], schema=schema, extra=["--restricted"], most=1.4))
assert answered(outcome), outcome
for name in TEXTS:
    (prompts / f"{name}.md").write_text(outcome["result"]["structured_output"][name].strip() + "\n")
print(outcome["result"]["total_cost_usd"], outcome["seconds"])
