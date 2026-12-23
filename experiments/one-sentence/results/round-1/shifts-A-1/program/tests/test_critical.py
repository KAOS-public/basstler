import itertools
import random
import subprocess
import sys
from pathlib import Path

import pytest

from chains import critical_chain
from jobs import Job

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def run(text, *arguments):
    done = subprocess.run([sys.executable, str(MAIN), "critical", *arguments],
                          input=text, capture_output=True, text=True)
    return done.returncode, done.stdout, done.stderr


def test_example():
    text = "paint 20 build\nbuild 30\nwire 20 build\ntest 5 wire\n"
    assert run(text) == (0, "build 30\nwire 20\ntest 5\ntotal 55\n", "")


@pytest.mark.parametrize("text", ["", "\n# nothing\n", "@worker ann\n"])
def test_no_jobs(text):
    assert run(text) == (0, "total 0\n", "")


@pytest.mark.parametrize("text, output", [
    # the first job decides, wherever the later ones stand
    ("c 1 b\nd 1 a\na 1\nb 1\n", "a 1\nd 1\ntotal 2\n"),
    # then the second, not the order on the line of a dependency
    ("a 1\nc 2 a\nb 2 a\n", "a 1\nc 2\ntotal 3\n"),
    # then the third
    ("a 1\nb 1 a\ny 1 b\nx 1 b\n", "a 1\nb 1\ny 1\ntotal 3\n"),
    # chains of different numbers of jobs
    ("long 3\na 1\nb 2 a\n", "long 3\ntotal 3\n"),
])
def test_ties(text, output):
    assert run(text) == (0, output, "")


@pytest.mark.parametrize("arguments", [(), ("--workers", "3"), ("--clock", "08:00")])
def test_settings_and_options_have_no_influence(arguments):
    text = "a 1h prio=0 after=500 due=1\nb 90 A prio=9\nc 100\n"
    assert run(text, *arguments) == (0, "a 60\nb 90\ntotal 150\n", "")


def test_named_workers_have_no_influence():
    text = "@worker ann x\n@worker bob\na 5 needs=x\nb 5 a\n"
    assert run(text) == (0, "a 5\nb 5\ntotal 10\n", "")


@pytest.mark.parametrize("text, fault", [
    ("a 1 b\nb 1 a\n", "cycle a b a"),
    ("a 1 needs=x\n", "no worker can do a"),
    ("a 0\n", "line 1: bad length 0"),
])
def test_faults(text, fault):
    assert run(text) == (1, "", f"error: {fault}\n")


def test_long_chain():
    jobs = [Job(f"j{i}", 1, (f"j{i - 1}",) if i else ()) for i in range(20000)]
    assert critical_chain(jobs) == jobs


def all_chains(jobs, chain):
    yield chain
    for job in jobs:
        if chain[-1].name in job.dependencies:
            yield from all_chains(jobs, [*chain, job])


def test_agrees_with_trying_all_chains():
    random.seed(14)
    for _ in range(500):
        names = [f"j{i}" for i in range(random.randint(1, 7))]
        jobs = [Job(name, random.randint(1, 3),
                    tuple(other for other in names[:i] if random.random() < 0.4))
                for i, name in enumerate(names)]
        random.shuffle(jobs)
        chains = itertools.chain.from_iterable(all_chains(jobs, [j]) for j in jobs)
        best = min(chains, key=lambda c: (-sum(j.length for j in c),
                                          [jobs.index(j) for j in c]))
        assert critical_chain(jobs) == best
