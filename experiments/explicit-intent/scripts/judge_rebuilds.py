"""Have one agent look for rebuilt code in each sampled pull request, and another try to refute it.

usage: judge_rebuilds.py WORK STEP2_FOLDER PARALLEL JUDGE_MODEL REFUTER_MODEL [PASS_NAME]
"""

import concurrent.futures
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from headless_agent import run

work, step2, parallel = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), int(sys.argv[3])
judge_model = sys.argv[4]
pass_name = sys.argv[6] if len(sys.argv) > 6 else ""
prompts = pathlib.Path(__file__).parent.parent / "prompts"
text = {"type": "string"}
FINDINGS = {
    "type": "object", "required": ["findings"],
    "properties": {"findings": {"type": "array", "items": {
        "type": "object", "required": ["added", "existing", "rating", "reason", "question"],
        "properties": {"added": text, "existing": text, "rating": {"enum": ["same", "nearly", "moved"]}, "reason": text, "question": text},
    }}},
}
VERDICT = {
    "type": "object", "required": ["claim_holds", "reason"],
    "properties": {"claim_holds": {"type": "boolean"}, "reason": text},
}


def judge(pull):
    target = step2 / f"judgements{pass_name}" / f"{pull['key']}.json"
    if not target.exists():
        added = "\n\n".join(f"### {a['function']}\n{a['source'][:6000]}" for a in pull["added"])[:90000]
        prompt = (prompts / "step2-judge.md").read_text().format(project=pull["project"], title=pull["title"], added=added)
        target.write_text(json.dumps(run(prompt, work / pull["key"], model=judge_model, schema=FINDINGS, extra=["--restricted"]), indent=1))
    answer = json.loads(target.read_text())["result"]["structured_output"]["findings"]
    for number, finding in enumerate(f for f in answer if f["rating"] != "moved"):
        target = step2 / f"refutations{pass_name}" / f"{pull['key']}-{number}.json"
        if target.exists():
            continue
        source = next((a["source"] for a in pull["added"] if a["function"].split("::")[-1] == finding["added"].split("::")[-1]), "(see the pull request)")
        prompt = (prompts / "step2-refute.md").read_text().format(title=pull["title"], new=finding["added"], source=source[:12000], **{k: finding[k] for k in ("existing", "rating", "reason")})
        outcome = run(prompt, work / pull["key"], model=sys.argv[5], schema=VERDICT, extra=["--restricted"])
        target.write_text(json.dumps({"finding": finding, **outcome}, indent=1))
    return pull["key"], len(answer)


pulls = json.loads((step2 / "sample.json").read_text())["pull_requests"]
with concurrent.futures.ThreadPoolExecutor(parallel) as pool:
    for future in concurrent.futures.as_completed([pool.submit(judge, p) for p in pulls]):
        print(*future.result(), flush=True) if not future.exception() else print("FAILED", repr(future.exception()), flush=True)
