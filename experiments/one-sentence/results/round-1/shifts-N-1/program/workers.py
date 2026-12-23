"""Workers and the skills they have.

A skill is a name; sets of skills hold the key of each (see `names.name_key`).
"""

from dataclasses import dataclass

from names import name_key


def skill_set(words):
    """The skills named by the words, each once."""
    return frozenset(map(name_key, words))


@dataclass(frozen=True)
class Worker:
    name: str
    skills: frozenset[str] = frozenset()

    def can_do(self, job):
        """Whether the worker may do the job and has all the skills it takes."""
        wanted = job.only_worker
        if wanted is not None and name_key(wanted) != name_key(self.name):
            return False
        return job.skills <= self.skills


def numbered_workers(count):
    """Workers named 1 to `count`, who have no skills."""
    return tuple(Worker(str(number)) for number in range(1, count + 1))
