"""One headless Claude Code run, isolated from every setting, memory and server of the machine."""

import json
import os
import subprocess
import time


KEPT = (
    "subtype", "is_error", "num_turns", "duration_ms", "duration_api_ms", "total_cost_usd", "usage",
    "result", "structured_output", "permission_denials",
)
"""What is kept of the result: everything measured, nothing naming the account, session or model."""


def answered(outcome):
    """Whether a run ended well and gave the structured answer asked for."""
    result = outcome["result"] or {}
    return result.get("subtype") == "success" and not result.get("is_error") and bool(result.get("structured_output"))


def run(prompt, folder, model, tools="Read,Grep,Glob", schema=None, extra=(), timeout=900, allowed=None, most=1.0):
    """Run the agent in a folder and return what the command printed, as parsed JSON."""
    command = [
        "claude", "-p", *(() if "--restricted" in extra else ("--safe-mode",)), "--strict-mcp-config", "--no-session-persistence",
        "--model", model, "--effort", "medium", "--tools", tools, "--max-budget-usd", str(most),
        "--output-format", "stream-json", "--verbose", *extra,
    ]
    if tools or allowed:
        command += ["--allowedTools", allowed or tools]
    if schema:
        command += ["--json-schema", json.dumps(schema)]
    environment = {k: v for k, v in os.environ.items() if not k.startswith(("BASSTLER_", "CLAUDE_CODE_ADDITIONAL"))}
    environment |= {"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "MCP_TOOL_TIMEOUT": "200000"}
    started = time.time()
    try:
        done = subprocess.run(
            command, input=prompt, cwd=folder, env=environment, capture_output=True,
            encoding="utf-8", timeout=timeout,
        )
        output = done.stdout
    except subprocess.TimeoutExpired as expired:
        output = (expired.stdout or b"").decode("utf-8", "replace")
    events = [json.loads(line) for line in output.splitlines() if line.startswith("{")]
    result = next((e for e in events if e.get("type") == "result"), None)
    if result:
        result = {key: result.get(key) for key in KEPT}
    steps = [
        {"tool": block["name"], "input": block["input"]}
        for e in events if e.get("type") == "assistant"
        for block in e["message"]["content"] if block["type"] == "tool_use" and block["name"] != "StructuredOutput"
    ]
    models = sorted({e["message"]["model"] for e in events if e.get("type") == "assistant"})
    if log := os.environ.get("MODEL_LOG"):
        with open(log, "a") as file:
            file.write(f"{folder} {models}\n")
    return {"result": result, "steps": steps, "seconds": round(time.time() - started, 1)}
