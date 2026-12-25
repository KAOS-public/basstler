"""The money stop and the machinery, tried with made-up sessions that cost nothing. usage: python3 -m pytest harness/tests"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
TOP = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))
from money import Purse, PurseEmpty  # noqa: E402


@pytest.fixture
def experiment(tmp_path):
    """A copy of the experiment with one small project."""
    for name in ("many-changes/harness", "one-sentence/harness", "one-sentence/writers", "rules-file/harness", "rules-file/arms"):
        shutil.copytree(TOP.parent / name, tmp_path / name)
    shutil.copytree(HERE / "small", tmp_path / "rules-file/projects/small")
    return tmp_path


def start(experiment, way, repeat="1", price="0.9", limit="30", **options):
    command = [sys.executable, str(experiment / "rules-file/harness/run_chain.py"), "small", way, repeat, str(experiment / "runs"), "--steps", "3",
               "--limit", limit, "--wrapper", str(HERE / "fake_agent.py"), "--pause", "0"]
    return subprocess.Popen(command, env=os.environ | {"FAKE_PRICE": price}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", **options)


def steps(experiment, run):
    return [json.loads(p.read_text()) for p in sorted((experiment / "runs" / run / "record").glob("step-??.json"))]


def test_a_chain_stops_before_a_call_that_could_pass_the_limit(experiment):
    done = start(experiment, "plain", limit="2.5")
    assert done.wait() == 3
    assert len(steps(experiment, "plain-small-1")) == 2
    assert Purse(experiment / "runs/money.jsonl").paid() == pytest.approx(1.8)


def test_chains_at_the_same_time_share_one_limit(experiment):
    chains = [start(experiment, "stored", repeat=str(n), limit="5") for n in range(1, 5)]
    assert 3 in [c.wait() for c in chains]
    assert Purse(experiment / "runs/money.jsonl").paid() == pytest.approx(4.5)


def test_an_unknown_price_counts_in_full(experiment):
    start(experiment, "plain", price="", limit="3").wait()
    assert Purse(experiment / "runs/money.jsonl").paid() == pytest.approx(2.4)


def test_an_empty_purse_gives_no_money(tmp_path):
    purse = Purse(tmp_path / "book", limit=1.0, call=0.6)
    purse.pay(purse.put_aside("one"), 0.5)
    with pytest.raises(PurseEmpty):
        purse.put_aside("two")


def test_the_store_holds_every_request_and_is_put_back(experiment):
    assert start(experiment, "stored").wait() == 0
    text = (experiment / "runs/stored-small-1/program/REQUESTS.md").read_text()
    assert text.endswith((experiment / "rules-file/projects/small/requirements.md").read_text().strip() + "\n")


def test_the_checks_are_put_back_and_refuse_three_times(experiment):
    assert start(experiment, "stored-checked").wait() == 0
    last = steps(experiment, "stored-checked-small-1")[-1]
    assert [[r["name"] for r in look["broken"]] for look in last["looks"]] == [["wrong"]] * 4
    assert last["writer"]["checks"] == 2 and len(last["writer"]["unreadable"]) == 1
    kept = (experiment / "runs/stored-checked-small-1/program/checks/checks.jsonl").read_text()
    assert [json.loads(line)["name"] for line in kept.splitlines()] == ["hello", "wrong"]


def test_a_broken_rule_is_found_by_the_hidden_tests(experiment):
    start(experiment, "plain").wait()
    assert [s["broken_rules"] for s in steps(experiment, "plain-small-1")] == [[], [], [3]]


def test_ended_runs_are_kept_and_counted(experiment, tmp_path):
    for way, limit in (("stored", "30"), ("stored-checked", "30")):
        start(experiment, way, limit=limit).wait()
    start(experiment, "stored", repeat="2", limit="9").wait()
    (tmp_path / "commit").write_text("a" * 40)
    (tmp_path / "first").mkdir()
    subprocess.run([sys.executable, str(experiment / "rules-file/harness/keep.py"), str(experiment / "runs"), str(tmp_path / "first"),
                    str(tmp_path / "commit"), "--no-push"], check=True)
    shutil.copy(HERE.parents[1] / "first-step/count.py", tmp_path / "first")
    found = json.loads(subprocess.run([sys.executable, "count.py"], cwd=tmp_path / "first", capture_output=True, check=True).stdout)
    assert found["counted_runs"] == ["stored-checked-small-1", "stored-small-1"]
    assert found["broken_rules"] == {"stored": 1, "stored-checked": 1}
    assert found["runs"]["stored-small-1"]["sorts"] == {"new request missed": 1}
    assert found["dollars"] == pytest.approx(9 * 0.9)
