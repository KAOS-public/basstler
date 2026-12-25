from club.cli import run

CLUB = """\
group choir "The Choir"
group band "Brass Band"
member zoe "Zoe Adler"
member anna "Anna, Berg"
member bob "bob Lind"
join anna choir
join zoe choir 2022 2024
join anna band 2023
leader zoe choir
fee choir 2020 30
fee choir 2025 0
fee band 2023 0.25
discount anna 50
paid anna 2024 5
paid zoe 2024 100
"""


def out(command, text=CLUB, code=0):
    lines, actual = run(command.split(), lambda: text)
    assert actual == code, lines
    return lines


def errors(text):
    return out("check", text, code=1)
