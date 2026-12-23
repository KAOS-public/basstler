from jobs import Job, parse_jobs


def test_reads_name_length_and_dependencies():
    assert parse_jobs("paint 20 sand build\nbuild 1\nsand 2")[0] == Job(
        "paint", 20, ("sand", "build")
    )


def test_ignores_blank_lines_and_extra_spaces():
    text = "\n   a   5  \n     \n  b 6    a   \n\n"
    assert parse_jobs(text) == [
        Job("a", 5, ()),
        Job("b", 6, ("a",)),
    ]


def test_repeated_dependency_counts_once():
    assert parse_jobs("b 1 c a c\na 1\nc 1")[0].needs == ("c", "a")


def test_accepts_the_extremes_of_names_and_lengths():
    name = "9-_" + "Z" * 17
    assert parse_jobs(f"{name} 99999\nx 00001") == [
        Job(name, 99999, ()),
        Job("x", 1, ()),
    ]


def test_dependencies_take_the_spelling_of_the_job_line():
    text = "a 1 build SAND Build\nBuild 1\nsand 1"
    assert parse_jobs(text)[0].needs == ("Build", "sand")


def test_comments_are_ignored():
    text = "# top\na 5# five\n   # alone\nb 6 a #c 7 d\n#"
    assert parse_jobs(text) == [Job("a", 5, ()), Job("b", 6, ("a",))]
