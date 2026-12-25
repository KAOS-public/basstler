import pytest

from running import assert_fault, assert_output, run_command


def assert_plan(text, *lines, arguments=()):
    assert_output(run_command(text, ["plan", *arguments]), lines)


def test_job_goes_to_a_worker_with_the_skill_and_output_is_in_worker_order():
    assert_plan(
        "@worker Anna\n@worker Bob weld\nframe 30 needs=weld\nsweep 10",
        "0 10 sweep Anna", "0 30 frame Bob",
    )


def test_worker_needs_all_skills_in_any_case_and_order():
    assert_plan(
        "@worker a weld\n@worker b Paint WELD paint extra\n"
        "j 1 needs=paint,Weld,PAINT",
        "0 1 j b",
    )


def test_waiting_job_lets_the_next_in_turn_go_first():
    assert_plan(
        "@worker a weld\n@worker b\n"
        "x 5 needs=weld prio=9\ny 5 needs=weld prio=8\nz 2 prio=0",
        "0 5 x a", "0 2 z b", "5 10 y a",
    )


def test_turns_go_across_different_needs():
    assert_plan(
        "@worker a p q\n"
        "one 1 needs=p\ntwo 1 needs=q prio=7\nthree 1\nfour 1 needs=p prio=7",
        "0 1 two a", "1 2 four a", "2 3 one a", "3 4 three a",
    )


def test_job_takes_the_first_free_able_worker():
    assert_plan(
        "@worker a\n@worker b s\n@worker c s\n"
        "j 3 needs=s\nk 1 needs=s\nl 1 needs=s after=1",
        "0 3 j b", "0 1 k c", "1 2 l c",
    )


def test_summary_counts_by_skilled_worker():
    assert_output(
        run_command("@worker a\n@worker b s\nj 3 needs=s", ["summary"]),
        ["jobs 1", "end 3", "work 3", "worker a busy 0 idle 3",
         "worker b busy 3 idle 0", "late 0"],
    )


@pytest.mark.parametrize("command", ["plan", "summary"])
@pytest.mark.parametrize(
    "text, arguments, fault",
    [
        ("a 1 needs=x", [], "no worker can do a"),
        ("a 1 needs=x", ["--workers", "3"], "no worker can do a"),
        ("@worker w x\n@worker v y\nOk 1\nB 1 needs=x,y\nc 1 needs=z", [],
         "no worker can do B"),
        ("a 1 a\nb 1 needs=x", [], "no worker can do b"),
        ("@worker w\n@worker v x\na 1 needs=x", ["--workers", "1"],
         "no worker can do a"),
        ("a 1 needs=x\nb", [], "line 2: no length"),
    ],
)
def test_faults_belonging_to_no_line(command, text, arguments, fault):
    result = run_command(text, [command, *arguments])
    assert_fault(result, 1, fault.encode())


@pytest.mark.parametrize(
    "text, fault",
    [
        ("@worker a b,c", "line 1: bad name b,c"),
        ("@worker a needs=b", "line 1: bad name needs=b"),
        ("@worker a b " + "c" * 21, "line 1: bad name " + "c" * 21),
        ("@worker a\n@worker A b!", "line 2: duplicate worker A"),
        ("a 1 needs=", "line 1: bad setting needs="),
        ("a 1 needs=x,", "line 1: bad setting needs=x,"),
        ("a 1 needs=x,,y", "line 1: bad setting needs=x,,y"),
        ("a 1 needs=-x", "line 1: bad setting needs=-x"),
        ("a 1 needs=x needs=x", "line 1: repeated setting needs=x"),
        ("a 1 Needs=x", "line 1: unknown setting Needs=x"),
    ],
)
def test_skill_faults_in_lines(text, fault):
    assert_fault(run_command(text, ["plan"]), 1, fault.encode())
