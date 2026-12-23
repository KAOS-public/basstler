"""An MCP server with one tool, ``which_functions``, answering from a statements file.

usage: statement_server.py STATEMENTS.json LOG.jsonl
"""

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from statement_answers import StatementProgram, describe

DESCRIPTION = (
    "Which existing functions of this project, in which order, achieve a goal? Answers from statements of what every "
    "public function is for, what it needs and what is true afterwards. Each need and outcome is marked: [checked] a "
    "program saw it hold in real calls; [contradicted] a program saw it fail, do not rely on it; [unchecked] nobody "
    "tested it. A language model wrote the statements; the types come from the source."
)
strings = {"type": "array", "items": {"type": "string"}}
TOOL = {"name": "which_functions", "description": DESCRIPTION, "inputSchema": {
    "type": "object", "required": ["goal"], "properties": {
        "goal": {"type": "string", "description": "What must be true afterwards, in plain words, with the conditions that matter."},
        "have": {**strings, "description": "Types of the values at hand, e.g. [\"PageObject\", \"str\"]."},
        "want": {**strings, "description": "Type of the value wanted."},
        "without_effects": {"type": "array", "items": {"enum": ["reads files", "writes files", "runs a program", "uses the network", "changes its object", "changes an argument", "writes output"]}, "description": "Effects the functions must not have."},
        "count": {"type": "integer", "description": "How many answers, 5 by default."}}}}


def reply(program, arguments):
    answers = program.answer(arguments["goal"], arguments.get("have") or (), arguments.get("want") or (), arguments.get("without_effects") or (), min(int(arguments.get("count") or 5), 15))
    if not answers:
        return "No stated function shares a word with this goal."
    parts = []
    for number, answer in enumerate(answers, 1):
        order = " then ".join(c.name for c in answer.calls)
        parts.append(f"{number}. {order}  (score {answer.score:.1f})\n" + "\n".join(describe(c) for c in answer.calls))
    return "\n\n".join(parts)


def main():
    program, log = StatementProgram(sys.argv[1]), open(sys.argv[2], "a", encoding="utf-8")
    for line in sys.stdin:
        message = json.loads(line)
        if "id" not in message:
            continue
        method = message["method"]
        if method == "initialize":
            result = {"protocolVersion": message["params"]["protocolVersion"], "capabilities": {"tools": {}}, "serverInfo": {"name": "statements", "version": "1"}}
        elif method == "tools/list":
            result = {"tools": [TOOL]}
        elif method == "tools/call":
            arguments = message["params"]["arguments"]
            text = reply(program, arguments)
            log.write(json.dumps({"asked": arguments, "answered": text}) + "\n")
            log.flush()
            result = {"content": [{"type": "text", "text": text}]}
        else:
            result = {}
        print(json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": result}), flush=True)


main()
