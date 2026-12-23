"""One run of the agent on the command line, apart from the settings, memory and servers of the machine."""

from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path

HERE = Path(__file__).parent.resolve()
"""The folder of the scripts."""

KEPT = (
    "subtype",
    "is_error",
    "num_turns",
    "duration_ms",
    "total_cost_usd",
    "usage",
    "result",
    "structured_output",
    "permission_denials",
)
"""What is kept of the answer: what is measured, nothing that names an account, a session or a model."""


def run(
    prompt: str,
    folder: Path,
    model: str,
    tools: str = "",
    schema: dict | None = None,
    timeout: int = 1500,
    prefix: tuple[str, ...] = (),
    most_dollars: float = 1.5,
) -> dict:
    """:return: The answer, the steps taken and the seconds of one run in a folder.

    :param prefix: A command that starts the agent apart from the rest of the machine.
    """
    command = [
        *prefix,
        "claude",
        "-p",
        "--restricted",
        "--strict-mcp-config",
        "--no-session-persistence",
        "--model",
        model,
        "--effort",
        "medium",
        "--tools",
        tools,
        "--max-budget-usd",
        str(most_dollars),
        "--output-format",
        "stream-json",
        "--verbose",
    ]
    if tools:
        command += ["--allowedTools", tools]
    if schema:
        command += ["--json-schema", json.dumps(schema)]
    environment = {
        name: value
        for name, value in os.environ.items()
        if not name.startswith("BASSTLER_")
    }
    environment["CLAUDE_CODE_DISABLE_AUTO_MEMORY"] = "1"
    if prefix:
        environment["CLAUDE_CODE_SHELL_PREFIX"] = "/work/without_network.sh"
        environment["LIBRARIES_READ_ONLY"] = "1"
        environment["VIRTUAL_ENV"] = "/work/libraries"
        environment["PATH"] = f"/work/libraries/bin:{environment['PATH']}"
    started = time.time()
    process = subprocess.Popen(
        command,
        cwd=folder,
        env=environment,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        encoding="utf-8",
        start_new_session=True,
    )
    timer = subprocess.Popen(
        ["bash", "-c", f"sleep {timeout}; kill -TERM -{process.pid}"],
        start_new_session=True,
    )
    output, errors = process.communicate(prompt)
    os.killpg(timer.pid, 9)
    timer.wait()
    events = [json.loads(line) for line in output.splitlines() if line.startswith("{")]
    answer = next((one for one in events if one.get("type") == "result"), None)
    steps = [
        {"tool": block["name"], "input": block["input"]}
        for one in events
        if one.get("type") == "assistant"
        for block in one["message"]["content"]
        if block["type"] == "tool_use"
    ]
    return {
        "answer": {key: answer.get(key) for key in KEPT} if answer else None,
        "errors": errors[-2000:],
        "steps": steps,
        "seconds": round(time.time() - started, 1),
    }
