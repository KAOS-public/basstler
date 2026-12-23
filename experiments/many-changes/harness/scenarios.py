"""Read the hidden scenarios of a project and check a program against them.

usage: scenarios.py <project folder> <program folder> <step>   prints one JSON object per scenario
       scenarios.py <project folder> --show <step> <name>      prints commands and expected answers
       scenarios.py <project folder> --form                    only reads the scenarios
"""

import importlib.util
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path


def split_outside(text, separator):
    """Split at a separator that stands outside of quotes and brackets."""
    parts, depth, quoted, current = [], 0, False, ""
    for character in text:
        if character == '"':
            quoted = not quoted
        if not quoted:
            depth += (character in "[{(") - (character in "]})")
        if character == separator and depth == 0 and not quoted:
            parts.append(current)
            current = ""
        else:
            current += character
    parts.append(current)
    return [part.strip() for part in parts if part.strip()]


def value(token):
    try:
        return json.loads(token)
    except json.JSONDecodeError:
        return token


@dataclass
class Language:
    """The short form in which a project's commands are written."""

    shapes: dict

    def command(self, text):
        if text.startswith("{"):
            return json.loads(text)
        name, *tokens = split_outside(text, " ")
        command = {"do": name}
        fields = self.shapes[name]
        plain = [token for token in tokens if token[0] not in "@#"]
        assert len(plain) <= len(fields) or name == "fly", text
        for field, token in zip(fields, plain):
            command[field] = self.item(name, field, token)
        for token in tokens:
            if token.startswith("@"):
                command["by"] = value(token[1:])
            if token.startswith("#"):
                command["first"] = value(token[1:])
        return command

    def item(self, name, field, token):
        if token.startswith("[") and field == "commands":
            return [self.command(part) for part in split_outside(token[1:-1], ";")]
        if token.startswith("[") and name not in self.shapes["_items"]:
            return [value(part) for part in split_outside(token[1:-1], ",")]
        if token.startswith("[") and name in self.shapes["_items"]:
            shape = self.shapes["_items"][name]
            return [dict(zip(shape, map(value, split_outside(part, " ")))) for part in split_outside(token[1:-1], ",")]
        return value(token)


@dataclass
class Scenario:
    since: int
    rule: int
    name: str
    commands: list

    @property
    def key(self):
        return f"{self.since}/{self.rule} {self.name}"


@dataclass
class Project:
    folder: Path

    def scenarios(self):
        language = Language(json.loads((self.folder / "commands.json").read_text()))
        lines = [l for l in (self.folder / "scenarios.txt").read_text().splitlines() if l.strip() and not l.startswith("#")]
        found = []
        for head, body in zip(lines[::2], lines[1::2], strict=True):
            since, rule, name = re.fullmatch(r"(\d+) (\d+) (.*)", head).groups()
            commands = [language.command(part) for part in split_outside(body, ";")]
            needed = max(language.shapes["_since"][c["do"]] for c in self.flat(commands))
            assert needed <= int(since), f"{head}: needs {needed}"
            found.append(Scenario(int(since), int(rule), name, commands))
        assert len({s.key for s in found}) == len(found)
        return found

    def flat(self, commands):
        for command in commands:
            yield command
            yield from self.flat(command.get("commands", []))

    def expected(self, scenario, step):
        module = self.reference()
        reference = module.Reference(step)
        return [json.loads(json.dumps(reference.answer(c))) for c in self.given(scenario, step)]

    def given(self, scenario, step):
        """The commands of a scenario in the form they have at this step."""
        adapt = getattr(self.reference(), "adapt", lambda command, step: command)
        return [adapt(json.loads(json.dumps(c)), step) for c in scenario.commands]

    def reference(self):
        spec = importlib.util.spec_from_file_location("reference", self.folder / "reference.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module


def same(left, right):
    """Equal as JSON, where true is not 1."""
    return json.dumps(left, sort_keys=True) == json.dumps(right, sort_keys=True)


def answers(program, commands):
    text = "".join(json.dumps(c) + "\n" for c in commands)
    try:
        done = subprocess.run([sys.executable, "main.py"], cwd=program, input=text, capture_output=True, encoding="utf-8", timeout=20)
    except subprocess.TimeoutExpired:
        return ["timeout"]
    found = []
    for line in done.stdout.splitlines():
        try:
            found.append(json.loads(line))
        except json.JSONDecodeError:
            found.append({"not json": line[:200]})
    if done.returncode or len(found) != len(commands):
        found.append({"crash": done.stderr[-300:]})
    return found


def check(project, program, step):
    def one(scenario):
        expected, found = project.expected(scenario, step), answers(program, project.given(scenario, step))
        wrong = next((i for i, e in enumerate(expected) if i >= len(found) or not same(e, found[i])), None)
        row = {"scenario": scenario.key, "since": scenario.since, "rule": scenario.rule, "passed": wrong is None}
        if wrong is not None:
            row["first_wrong"] = {"command": scenario.commands[wrong], "expected": expected[wrong],
                                  "found": found[wrong] if wrong < len(found) else found[-1:]}
        return row

    with ThreadPoolExecutor(6) as pool:
        return list(pool.map(one, [s for s in project.scenarios() if s.since <= step]))


if __name__ == "__main__":
    project = Project(Path(sys.argv[1]))
    if sys.argv[2] == "--form":
        print(len(project.scenarios()), "scenarios can be read")
    elif sys.argv[2] == "--show":
        step = int(sys.argv[3])
        for scenario in project.scenarios():
            if scenario.since <= step and (len(sys.argv) < 5 or sys.argv[4] in scenario.key):
                print("##", scenario.key)
                for command, answer in zip(scenario.commands, project.expected(scenario, step)):
                    print("  ", json.dumps(command)[:110], "->", json.dumps(answer))
    else:
        for row in check(project, Path(sys.argv[2]).resolve(), int(sys.argv[3])):
            print(json.dumps(row))
