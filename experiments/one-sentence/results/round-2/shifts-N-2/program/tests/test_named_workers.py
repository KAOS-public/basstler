import pytest

from running import assert_fault, assert_output, run_command


def assert_command(command, text, *lines, arguments=()):
    assert_output(run_command(text, [command, *arguments]), lines)


def test_first_free_worker_gets_the_job_and_is_shown_by_name():
    assert_command(
        "plan",
        "@worker Zed\na 3\nb 1\n  @worker   anna  # second\nc 1\n@worker Bo",
        "0 3 a Zed", "0 1 b anna", "0 1 c Bo",
    )


def test_one_named_worker_is_shown_before_late():
    assert_command(
        "plan", "a 5 due=1\n@worker A",
        "00:00 00:05 a A late 4", arguments=["--clock", "00:00"],
    )


def test_worker_may_share_its_name_with_a_job():
    assert_command("plan", "@worker a\na 1\nb 1 A", "0 1 a a", "1 2 b a")


def test_summary_shows_names_also_of_idle_workers():
    assert_command(
        "summary", "@worker Anna\nbuild 60\n@worker Bo",
        "jobs 1", "end 60", "work 60",
        "worker Anna busy 60 idle 0", "worker Bo busy 0 idle 60", "late 0",
    )


def test_workers_without_jobs():
    assert_command("plan", "@worker A")
    assert_command(
        "summary", "@worker A",
        "jobs 0", "end 0", "work 0", "worker A busy 0 idle 0", "late 0",
    )


def test_more_than_99_workers():
    text = "".join(f"@worker w{i}\n" for i in range(100))
    text += "".join(f"j{i} 1\n" for i in range(100))
    assert_command("plan", text, *[f"0 1 j{i} w{i}" for i in range(100)])


@pytest.mark.parametrize(
    "text, fault",
    [
        ("@", "line 1: unknown directive @"),
        ("@Worker a", "line 1: unknown directive @Worker"),
        ("@workers", "line 1: unknown directive @workers"),
        ("@worker\ta", "line 1: unknown directive @worker\ta"),
        ("@worker", "line 1: no name"),
        ("@worker # a", "line 1: no name"),
        ("@worker a!", "line 1: bad name a!"),
        ("@worker a! b", "line 1: bad name a!"),
        ("@worker " + "a" * 21, "line 1: bad name " + "a" * 21),
        ("@worker a\n@worker A", "line 2: duplicate worker A"),
        ("@worker a\n@worker a b", "line 2: duplicate worker a"),
        ("@worker a b c!", "line 1: bad name c!"),
        ("a 1 @worker", "line 1: bad name @worker"),
        ("@worker a\nb 1 a", "line 2: unknown job a"),
        ("a\n@x", "line 1: no length"),
        ("@x\na", "line 1: unknown directive @x"),
    ],
)
def test_worker_line_faults(text, fault):
    assert_fault(run_command(text, ["plan"]), 1, fault.encode())


def test_only_the_first_named_workers_are_there():
    assert_command(
        "plan", "@worker Anna\n@worker Bob\nbuild 30\nsweep 10",
        "0 30 build Anna", "30 40 sweep Anna", arguments=["--workers", "1"],
    )


def test_first_means_first_introduced_wherever_the_lines_stand():
    assert_command(
        "plan", "a 5\n@worker Zed\nb 5\nc 5\n@worker Amy\n@worker Bo",
        "0 5 a Zed", "0 5 b Amy", "5 10 c Zed", arguments=["--workers", "2"],
    )


@pytest.mark.parametrize("number", ["2", "3", "99"])
def test_no_numbered_workers_are_added(number):
    assert_command(
        "summary", "@worker A\n@worker B\nj 4",
        "jobs 1", "end 4", "work 4",
        "worker A busy 4 idle 0", "worker B busy 0 idle 4", "late 0",
        arguments=["--workers", number],
    )


def test_summary_leaves_out_the_missing_workers():
    assert_command(
        "summary", "@worker A\n@worker B\nj 4",
        "jobs 1", "end 4", "work 4", "worker A busy 4 idle 0", "late 0",
        arguments=["--workers", "1"],
    )


def test_why_follows_the_workers_who_are_there():
    assert_command(
        "why", "@worker A\n@worker B\na 10\nb 10",
        "start 10", "ready 0", "delay 10",
        arguments=["b", "--workers", "1"],
    )


@pytest.mark.parametrize(
    "command", [["plan"], ["summary"], ["critical"], ["why", "j"]]
)
@pytest.mark.parametrize(
    "text, fault",
    [
        ("@worker a\n@worker b\nj 1 on=B", "unknown worker B"),
        ("@worker a\n@worker b x\nj 1 needs=x", "no worker can do j"),
        ("@worker a\n@worker b!\nj 1", "line 2: bad name b!"),
        ("@worker a\n@worker b c!\nj 1", "line 2: bad name c!"),
        ("@worker a\n@worker b\n@worker B\nj 1", "line 3: duplicate worker B"),
        ("@worker a\nj 1 j", "cycle j j"),
    ],
)
def test_faults_with_missing_workers(command, text, fault):
    result = run_command(text, [*command, "--workers", "1"])
    assert_fault(result, 1, fault.encode())


def test_argument_faults_go_before_text_faults():
    result = run_command("@worker", ["plan", "--workers", "0"])
    assert_fault(result, 2, b"bad value for --workers")
