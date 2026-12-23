import json, re
from pathlib import Path
from collections import Counter
R = Path("runs")
for d in sorted(R.glob("*2-[BCN]-[123]")) + sorted(R.glob("*2-A-[123]")):
    arm = d.name.split("-")[1]
    manual = stopfed = 0; readst = steps_read = 0
    for t in sorted((d / "record").glob("step-??-transcript.jsonl")):
        first = False
        for line in t.read_text().splitlines():
            if not line.startswith("{"): continue
            e = json.loads(line)
            if e.get("type") == "assistant":
                for b in e["message"]["content"]:
                    if b.get("type") == "tool_use":
                        s = json.dumps(b["input"])
                        manual += "check.py" in s
                        first |= "statements" in s
            if e.get("type") == "user" and isinstance(e["message"]["content"], (str, list)):
                s = json.dumps(e["message"]["content"])
                if "Stop hook" in s: stopfed += 1
        steps_read += first
    line = f"{d.name} steps_touching_statements={steps_read} check.py_calls={manual} hook_msgs={stopfed}"
    if arm == "C":
        ck = [json.loads(p.read_text()) for p in sorted((d / "record").glob("step-??-check.json"))]
        rec = [json.loads((d / f"record/step-{s:02d}.json").read_text()) for s in range(1, 22)]
        line += f" finally_refused_steps={[r['step'] for r in rec if r.get('accepted') is False]} statements={rec[-1]['statements']} standing={rec[-1]['standing']} cases={rec[-1]['cases']}"
    print(line)
