"""
Answers questions from the body facts of one repository: who uses a definition, and which
tests can reach it, each with the path of facts that shows it.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict, deque
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

ENTERED = ("calls", "constructs", "mentions")
"""
The kinds of facts after which the target's body may run.
"""

BUILT_BY = ("__new__", "__init__", "__post_init__")
"""
The methods building an instance runs.
"""


@dataclass(frozen=True)
class Step:
    """
    One way from a scope to a definition.
    """

    scope: str
    """
    The scope whose body states the fact.
    """

    reason: str
    """
    The fact, in words.
    """

    is_certain: bool
    """
    Whether the receiver's class was resolved.
    """


@dataclass(frozen=True)
class Facts:
    """
    The facts of one repository.
    """

    content: Mapping[str, Mapping]
    """
    What :mod:`body_facts` wrote.
    """

    @cached_property
    def subclasses(self) -> Mapping[str, set[str]]:
        """
        Every class below each class.
        """
        found = defaultdict(set)
        for name, info in self.content["classes"].items():
            for base in info["bases"]:
                found[base].add(name)
        return found

    def family(self, function: str) -> set[str]:
        """
        A method, those it overrides and those overriding it.
        """
        owner, _, name = function.rpartition(".")
        if owner not in self.content["classes"]:
            return {function}
        bases = self.content["classes"][owner]["bases"]
        related = [owner, *bases, *self.subclasses[owner]]
        classes = self.content["classes"]
        return {function} | {
            f"{related_class}.{name}"
            for related_class in related
            if name in classes.get(related_class, {"members": ()})["members"]
        }

    def declared_above(self, function: str) -> set[str]:
        """
        A method and those it overrides: a call through any of them may run it.
        """
        owner, _, name = function.rpartition(".")
        classes = self.content["classes"]
        bases = classes.get(owner, {"bases": ()})["bases"]
        return {function} | {
            f"{base}.{name}"
            for base in bases
            if name in classes.get(base, {"members": ()})["members"]
        }

    @cached_property
    def users(self) -> Mapping[str, list[tuple[str, dict]]]:
        """
        The scopes that call, build or name each definition.
        """
        found = defaultdict(list)
        for scope, facts in self.content["facts"].items():
            for fact in facts:
                if fact["kind"] in ENTERED or fact["kind"] == "unresolved":
                    kind = fact["kind"]
                    key = (
                        f"?.{fact['target']}"
                        if kind == "unresolved"
                        else fact["target"]
                    )
                    found[key].append((scope, fact))
        return found

    @cached_property
    def functions_by_parameter(self) -> Mapping[str, list[str]]:
        """
        The test functions and fixtures taking a parameter of each name.
        """
        found = defaultdict(list)
        for function, parameters in self.content["parameters"].items():
            for parameter in parameters:
                found[parameter].append(function)
        return found

    def is_test_scope(self, scope: str) -> bool:
        """
        Whether a scope belongs to the tests or their support.
        """
        return scope.startswith(("tests_", "test.", "basstler_testing"))

    def steps_into(self, target: str, guess: bool) -> Iterator[Step]:
        """
        Every scope whose body may enter a definition.

        :param guess: Whether to follow members of values of unknown type by name.
        """
        owner, _, name = target.rpartition(".")
        for declared in self.declared_above(target):
            for scope, fact in self.users.get(declared, ()):
                yield Step(
                    scope, f"{fact['kind']} {declared} at line {fact['line']}", True
                )
        if name in BUILT_BY:
            for built in {owner, *self.subclasses[owner]}:
                for scope, fact in self.users.get(built, ()):
                    yield Step(
                        scope, f"{fact['kind']} {built} at line {fact['line']}", True
                    )
        if self.is_test_scope(target):
            module = target.rpartition(".")[0]
            folder = module.rpartition(".")[0]
            for function in self.functions_by_parameter.get(name, ()):
                if function.startswith(
                    (f"{module}.", f"{folder}.")
                ) and self.is_test_scope(function):
                    yield Step(function, f"takes the fixture {name}", True)
        if guess and not name.startswith("__"):
            for scope, fact in self.users.get(f"?.{name}", ()):
                yield Step(
                    scope,
                    f"uses .{name} of an unknown value, line {fact['line']}",
                    False,
                )

    def reached_from(
        self, target: str, guess: bool
    ) -> dict[str, tuple[str, str] | None]:
        """
        Every scope from which a definition can be reached, with the next step towards it.
        """
        seen: dict[str, tuple[str, str] | None] = {target: None}
        queue = deque([target])
        while queue:
            current = queue.popleft()
            for step in self.steps_into(current, guess):
                if step.scope not in seen:
                    seen[step.scope] = (current, step.reason)
                    queue.append(step.scope)
        return seen

    def path(self, seen: Mapping[str, tuple[str, str] | None], scope: str) -> list[str]:
        """
        The steps from a scope to the definition.
        """
        lines = [scope]
        while (following := seen[scope]) is not None:
            scope, reason = following
            lines.append(f"  -> {scope}   [{reason}]")
        return lines


def group_of(scope: str) -> str:
    """
    The test group a scope of the tests belongs to.
    """
    parts = scope.split(".")
    return (
        parts[0].removeprefix("tests_").replace("_", "-")
        if parts[0] != "test"
        else parts[2]
    )


def main() -> None:
    """
    Answer one question.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("facts", type=Path)
    parser.add_argument("question", choices=("body", "users", "tests", "family"))
    parser.add_argument("name")
    parser.add_argument("--guess", action="store_true")
    options = parser.parse_args()
    facts = Facts(json.loads(options.facts.read_text(encoding="utf-8")))
    match options.question:
        case "body":
            for fact in facts.content["facts"].get(options.name, ()):
                print(fact["line"], fact["kind"], fact["target"], f"({fact['detail']})")
        case "family":
            print(*sorted(facts.family(options.name)), sep="\n")
        case "users":
            for step in facts.steps_into(options.name, options.guess):
                print(
                    "certain" if step.is_certain else "by name",
                    step.scope,
                    "|",
                    step.reason,
                )
        case "tests":
            seen = facts.reached_from(options.name, options.guess)
            tests = [
                scope
                for scope in seen
                if facts.is_test_scope(scope)
                and scope.rpartition(".")[2].startswith("test")
            ]
            by_group = Counter(map(group_of, tests))
            for group, count in sorted(by_group.items()):
                example = min(
                    (test for test in tests if group_of(test) == group),
                    key=lambda test: len(facts.path(seen, test)),
                )
                print(f"{group}: {count} tests, for example")
                print("   ", "\n    ".join(facts.path(seen, example)))


if __name__ == "__main__":
    main()
