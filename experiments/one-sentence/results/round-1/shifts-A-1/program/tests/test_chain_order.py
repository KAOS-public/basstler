import random
import subprocess
import sys
from pathlib import Path

import pytest

from chains import remaining_chains
from jobs import Job
from schedule import plan
from workers import Worker

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def outcome(text, *arguments):
    done = subprocess.run([sys.executable, str(MAIN), *arguments],
                          input=text, capture_output=True, text=True, timeout=60)
    return done.returncode, done.stdout, done.stderr


@pytest.mark.parametrize("text, expected", [
    ("sweep 25\nbuild 10\npaint 20 build\n",
     "0 10 build\n10 35 sweep\n35 55 paint\n"),
    # Only the longest chain of followers counts, not all of them together.
    ("a 1\nb 1 a\nc 1 a\nd 1 a\ne 3\n",
     "0 3 e\n3 4 a\n4 5 b\n5 6 c\n6 7 d\n"),
    # The whole chain counts, not only the direct followers.
    ("a 5\nb 1\nc 1 b\nd 9 c\n",
     "0 1 b\n1 2 c\n2 11 d\n11 16 a\n"),
    # Equal chains: the order of the text, not the length of the job itself.
    ("a 1\nb 3\nc 2 a\n", "0 1 a\n1 4 b\n4 6 c\n"),
    # A higher priority goes before a longer chain.
    ("a 50\nb 1 prio=6\n", "0 1 b\n1 51 a\n"),
    # Settings of the followers do not change the number.
    ("a 5\nb 1\nc 9 b prio=0 after=1 due=1\n",
     "0 1 b\n1 6 a\n6 15 c late 14\n"),
    # A follower that must wait still counts.
    ("a 5\nb 1\nc 9 b after=100\n", "0 1 b\n1 6 a\n100 109 c\n"),
])
def test_plan_order(text, expected):
    assert outcome(text, "plan") == (0, expected, "")


def test_longest_chain_goes_to_the_first_worker():
    assert outcome("a 1\nb 2\nc 3\n", "plan", "--workers", "2") == (
        0, "0 3 c 1\n0 2 b 2\n2 3 a 2\n", "")


def test_chain_counts_followers_that_need_other_skills():
    text = "@worker x\n@worker y s\na 5\nb 1\nc 9 b needs=s\n"
    assert outcome(text, "plan") == (0, "0 1 b x\n0 5 a y\n5 14 c y\n", "")


def test_summary_follows_the_order():
    assert outcome("a 5 due=5\nb 1\nc 9 b\n", "summary") == (
        0, "jobs 3\nend 15\nwork 15\nworker 1 busy 15 idle 0\nlate 1\n", "")


def longest_from(job, jobs):
    """The remaining chain as the requirement words it, by trying all chains."""
    followers = [other for other in jobs if job.name in other.dependencies]
    return job.length + max((longest_from(f, jobs) for f in followers), default=0)


def test_one_worker_agrees_with_the_rule():
    random.seed(15)
    for _ in range(500):
        names = [f"j{i}" for i in range(random.randint(1, 7))]
        jobs = [Job(name, random.randint(1, 3),
                    tuple(n for n in names[:i] if random.random() < 0.3),
                    priority=random.randint(4, 5))
                for i, name in enumerate(names)]
        random.shuffle(jobs)
        assert remaining_chains(jobs) == {
            job.name: longest_from(job, jobs) for job in jobs}
        done = set()
        for _, _, job, _ in plan(jobs, [Worker("1")]):
            ready = [other for other in jobs if other.name not in done
                     and done.issuperset(other.dependencies)]
            assert job == min(ready, key=lambda other: (
                -other.priority, -longest_from(other, jobs)))
            done.add(job.name)
        assert len(done) == len(jobs)
