import pytest

from faults import Fault
from jobs import parse_text
from plan import format_plan, plan_jobs


def planned(text):
    parsed = parse_text(text)
    names = [worker.name for worker in parsed.workers]
    return format_plan(plan_jobs(parsed.jobs, parsed.workers), names)


def fault_of(text, workers_option=None):
    with pytest.raises(Fault) as caught:
        parse_text(text, workers_option)
    return str(caught.value)


def test_example_of_the_requirement():
    text = "@worker Anna\n@worker Bob weld\nframe 30 needs=weld\nsweep 10\n"
    assert planned(text) == "0 10 sweep Anna\n0 30 frame Bob\n"


def test_worker_needs_all_skills_in_any_case_and_repeats_count_once():
    text = (
        "@worker a weld\n@worker b Paint WELD paint\n"
        "x 5 needs=weld,PAINT,Weld"
    )
    assert planned(text) == "0 5 x b\n"


def test_first_free_able_worker_gets_the_job():
    text = "@worker a\n@worker b s\n@worker c s\nx 5 needs=s\ny 5 needs=s"
    assert planned(text) == "0 5 x b\n0 5 y c\n"


def test_waiting_job_lets_the_next_one_in_turn_go():
    text = (
        "@worker a s\n@worker b\n"
        "x 5 needs=s prio=9\ny 5 needs=s prio=8\nz 2 prio=0"
    )
    assert planned(text) == "0 5 x a\n0 2 z b\n5 10 y a\n"


def test_waiting_job_keeps_its_turn():
    text = "@worker a s\nx 5\ny 1 needs=s prio=1\nz 1 prio=0"
    assert planned(text) == "0 5 x a\n5 6 y a\n6 7 z a\n"


def test_jobs_starting_together_are_in_worker_order():
    text = "@worker a\n@worker b s\nx 5 needs=s prio=9\ny 2"
    assert planned(text) == "0 2 y a\n0 5 x b\n"


@pytest.mark.parametrize(
    "text, fault",
    [
        ("@worker a s t!", "line 1: bad name t!"),
        ("@worker a _s t!", "line 1: bad name _s"),
        ("@worker a s,t", "line 1: bad name s,t"),
        ("@worker a needs=s", "line 1: bad name needs=s"),
        ("@worker a\n@worker A t!", "line 2: duplicate worker A"),
        ("x 1 needs=", "line 1: bad setting needs="),
        ("x 1 needs=s,", "line 1: bad setting needs=s,"),
        ("x 1 needs=s,,t", "line 1: bad setting needs=s,,t"),
        ("x 1 needs=s!", "line 1: bad setting needs=s!"),
        ("x 1 needs=s needs=t", "line 1: repeated setting needs=t"),
        ("x 1 Needs=s", "line 1: unknown setting Needs=s"),
    ],
)
def test_faults_of_a_line(text, fault):
    assert fault_of(text) == fault


@pytest.mark.parametrize(
    "text",
    [
        "Big 1 needs=s\ny 1 needs=s",
        "@worker a s\n@worker b t\nok 1 needs=s\nBig 1 needs=s,t",
    ],
)
def test_first_job_nobody_can_do_is_reported(text):
    assert fault_of(text) == "no worker can do Big"


def test_numbered_workers_have_no_skills():
    assert fault_of("x 1 needs=1", 1) == "no worker can do x"


def test_order_of_faults_belonging_to_no_line():
    text = "x 1 x needs=s\n@worker a"
    assert fault_of(text) == "no worker can do x"
    assert fault_of(text, 1) == "no worker can do x"
    assert fault_of(text + "\ny") == "line 3: no length"
