"""Workers, and the lines that introduce them: @worker <name> [<skill> ...].
"""

from dataclasses import dataclass

from names import TextFault, check_name, name_key


@dataclass(frozen=True)
class Demand:
    """What a job asks of the worker who does it."""

    # The keys of the skills that the worker must all have.
    needs: frozenset[str] = frozenset()
    # The key of the name of the only worker who may; None: any may.
    on: str | None = None


@dataclass(frozen=True)
class Worker:
    # A numbered worker's name is the number.
    name: str | int
    # The keys of the skill names, so upper and lower case are the same.
    skills: frozenset[str] = frozenset()

    @property
    def key(self):
        """Return what the worker's name is compared by."""
        return name_key(str(self.name))

    def can_do(self, demand):
        """Tell whether the worker may do what is asked, and has the skills."""
        return demand.on in (None, self.key) and demand.needs <= self.skills


def make_team(named, count):
    """Return the workers in their order.

    These are those named in the text, of them only the first ones if the
    count is less than their number. If none is named, they are numbered
    ones from 1, as many as the count says. The count is None if not given:
    then all those named are there, or else one numbered worker.
    """
    return named[:count] or [Worker(number) for number in range(1, (count or 1) + 1)]


def parse_worker(words, earlier_keys):
    """Return the worker, raising the leftmost fault."""
    if len(words) == 1:
        raise TextFault("no name")
    name = check_name(words[1])
    if name_key(name) in earlier_keys:
        raise TextFault(f"duplicate worker {name}")
    skills = frozenset(name_key(check_name(word)) for word in words[2:])
    return Worker(name, skills)
