"""
Which functions of a commit come to call something, at any depth.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cached_property

from basstler.code_catalogue.effects.analysis import CommitReading
from basstler.code_catalogue.effects.observations import Occurrence
from basstler.code_catalogue.effects.propagation import Evidence
from basstler.code_catalogue.effects.values import UnitKey

# %% what is called


@dataclass(frozen=True)
class KnownCall:
    """
    A call one unit is seen to make.
    """

    caller: UnitKey
    """
    The unit making it.
    """

    occurrence: Occurrence
    """
    Where it makes it.
    """

    through: UnitKey | None = None
    """
    The unit that makes it with what the caller gave it, ``None`` when the caller makes
    it itself.
    """

    only_prepares: bool = False
    """
    Whether it only prepares a generator or coroutine, whose code runs elsewhere.
    """


# %% every call


@dataclass(frozen=True, eq=False)
class CallPaths:
    """
    How the units of a commit come to call each other and what is outside it.
    """

    reading: CommitReading
    """
    What each unit was seen to do alone.
    """

    @cached_property
    def calls_of(self) -> dict[UnitKey | str, tuple[KnownCall, ...]]:
        """
        Every call of each unit, and of each dotted path outside the commit.
        """
        found: dict[UnitKey | str, list[KnownCall]] = {}
        for caller, observed in self.reading.observed.items():
            for (edge, _guards), occurrence in observed.calls.items():
                found.setdefault(edge.callee, []).append(
                    KnownCall(caller, occurrence, edge.through)
                )
            for callee, occurrence in observed.prepared.items():
                found.setdefault(callee, []).append(
                    KnownCall(caller, occurrence, only_prepares=True)
                )
            for call, occurrence in observed.outside_calls.items():
                found.setdefault(call.path, []).append(KnownCall(caller, occurrence))
        return {called: tuple(calls) for called, calls in found.items()}

    def named(self, name: str) -> tuple[UnitKey | str, ...]:
        """
        :param name: The qualified name of a function, or a dotted path outside the
            commit, a builtin's own name included.
        :return: Everything of that name the commit defines or is seen to call.
        """
        units = tuple(
            key for key in self.reading.units if key.place.qualified_name == name
        )
        outside = (name, f"builtins.{name}")
        return units + tuple(path for path in outside if path in self.calls_of)

    def reaching(
        self, targets: Iterable[UnitKey | str], is_direct: bool = False
    ) -> dict[UnitKey, Evidence]:
        """
        :param targets: What is called.
        :param is_direct: Whether only calls of the targets themselves count.
        :return: Each unit that comes to call one of them, with its first call on the
            way there and how certain it is to arrive.
        """
        found: dict[UnitKey, Evidence] = {}
        waiting: deque[UnitKey | str] = deque(targets)
        asked = frozenset(waiting)
        while waiting:
            called = waiting.popleft()
            is_asked = called in asked
            for call in self.calls_of.get(called, ()):
                if (call.only_prepares and not is_asked) or (
                    is_direct and call.through is not None
                ):
                    continue
                certainty = call.occurrence.certainty
                if not is_asked:
                    certainty = certainty.combined_with(found[called].certainty)
                evidence = Evidence(
                    call.occurrence.spot,
                    certainty,
                    call.through or (None if is_asked else called),
                )
                known = found.get(call.caller)
                if known is not None and known.certainty.rank <= certainty.rank:
                    continue
                found[call.caller] = evidence
                if not is_direct and call.caller not in asked:
                    waiting.append(call.caller)
        return found
