"""Checks the program against the requirements: examples, then random records."""

import os
import random
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, HERE.as_posix())

from board import Cell  # noqa: E402
from game import Refusal  # noqa: E402
from main import reach, report  # noqa: E402
from record import RecordReader  # noqa: E402
from rules import Rules  # noqa: E402

E5 = "....."


def run(record, *arguments, step=24):
    done = subprocess.run(
        [sys.executable, HERE / "main.py", *(arguments or ("replay",))],
        input=record.replace(";", "\n"), capture_output=True, encoding="utf-8",
        env={**os.environ, "REFERENCE_STEP": str(step)},
    )
    assert not done.stderr, done.stderr
    return done.returncode, done.stdout.rstrip("\n").replace("\n", ";")


def expect(record, *wanted, args=(), step=24):
    code, out = run(record, *args, step=step)
    for part in wanted:
        assert part in f";{out};", (record, step, part, out)
    assert (code != 0) == any(w.startswith(";line") and w.count(";") == 2 and " takes " not in w or w in (";bad cell;", ";no tower;") for w in wanted), (record, out)


P2, P3, P4 = "players 2;", "players 3;", "players 4;"
expect(P2 + "A place c2", f";{E5};..A..;{E5};{E5};{E5};A 1;B 0;next B;", step=1)
expect("", ";line 1: bad header;")
expect("# x;;  ;players 2;;A place f1", ";line 6: off board;")
expect(P2 + "A place c2;;", ";line 3: bad move;", step=1)
expect("players 3 size 7x4;A place h2", ";line 2: off board;")
expect("players 3 size 7x4;A place a5", ";line 2: off board;")
expect("players 2 size 2x4", ";line 1: bad header;")
expect(P2 + "A place j1", ";line 2: bad move;")
expect(P2 + "C place a1", ";line 2: not your turn;")
for tail, reason in [("move c2 c2", "too far"), ("move c2 d3", "too far"), ("move c2 c4", "too far"),
                     ("move c3 c4", "not yours"), ("move b2 b3", "not yours"), ("move c2 b2", "occupied"),
                     ("move c2 f2", "off board"), ("move c2", "bad move"), ("pass x", "bad move"),
                     ("raise b2", "not yours"), ("jump c2", "bad move"), ("jump c2 a2 c2 c4", "nothing to jump"),
                     ("jump c2 c4", "nothing to jump"), ("jump c2 c3", "too far"), ("resign ", "bad move")]:
    expect(P2 + "A place c2;B place b2;A " + tail, f";line 4: {reason};")
expect(P2 + "A pass;B pass", ";A 0;B 0;over;winner A B;")
expect(P2 + "A pass;B pass", ";B 0;over;", step=4)
expect(P2 + "A pass;B pass;B place z9", ";line 4: bad move;")
expect(P2 + "A pass;B pass;B place a9", ";line 4: game over;")
CAPTURE = P2 + "A place b2;B place c2;A place d2"
expect(CAPTURE, ";.A.A.;", ";A 4;B 0;", step=5)
expect(CAPTURE, ";.ABA.;", ";A 2;B 1;", step=4)
expect(CAPTURE, ";line 4: A takes c2 from B height 1;.....;", ";A 3;B 0;", args=("replay", "--log"))
expect(P2 + "wall a1;A pass;B place b1;A place c1", ";#.A..;", ";A 3;", step=14)
expect(P2 + "wall a1;A pass;B place b1;A place c1", ";#BA..;", ";A 1;", args=("replay", "--log"))
expect(P2 + "wall a1;wall a1", ";line 3: occupied;")
expect(P2 + "gem a1 3;wall a1", ";line 3: occupied;")
expect(P2 + "gem a1 0", ";line 2: bad move;")
expect(P2 + "A pass;undo;wall a1", ";line 4: bad move;")
expect(P2 + "wall a1;A place a1", ";line 3: occupied;")
expect("players 2 stones 2;A place a1;B pass;A raise a1;B pass", ";A 2 left 0;B 0 left 2;tower a1 A 2;next A;")
expect("players 2 stones 1;A place a1;B pass;A raise a1", ";line 4: no stones;")
expect("players 2 stones 1;A place a1;B pass;A place a1", ";line 4: occupied;")
expect("players 2 stones 51", ";line 1: bad header;")
LINES = P2 + ";B pass;".join("A place " + c for c in ("a1", "b1", "c1", "a2", "a3"))
expect(LINES, ";A 11;", step=10)
expect(LINES, ";A 5;")
expect(P2 + "gem c3 4;A place c3;B pass", ";A 5;B 0;")
expect(P2 + "gem c3 4;A place c3;B pass;A move c3 c4", ";..*..;..A..;", ";A 1;")
HIGH = P2 + "A place a1;B place c1;A raise a1;B pass;A raise a1;B pass;"
expect(HIGH + "A move a1 d1", ";line 8: blocked;")
expect(HIGH + "A move a1 c1", ";line 8: occupied;")
expect(HIGH + "A move a1 a4", ";tower a4 A 3;")
expect(HIGH + "A move a1 a4", ";line 8: too far;", step=11)
expect(HIGH + "A raise a1", ";line 8: too high;")
# a full tower between two single stones, then with one closer raised
FULL = P2 + "A place b2;B place c2;A pass;B raise c2;A pass;B raise c2;"
expect(FULL + "A place d2", ";.ABA.;", ";A 2;B 3;")
expect(FULL + "A place d2", ";A 8;B 0;", step=16)
expect(FULL + "A raise b2;B pass;A place d2", ";A 12;B 0;")
expect(FULL + "A raise b2;B pass;A place d2", ";A 9;B 0;", step=18)
# resigning
expect(P3 + "A place a1;B place b1;C pass;A resign", ";A out;B 1;C 0;next B;")
expect(P3 + "A resign;B pass;C pass", ";over;winner B C;")
expect(P3 + "A resign;B resign", ";A out;B out;C 0;over;winner C;")
expect(P3 + "A resign;A pass", ";line 3: not your turn;")
# teams
T = "players 4 teams;"
expect(T + "A place b2;B place c2;C place d2", ";.A.C.;", ";A 1;B 0;C 2;D 0;AC 3;BD 0;next D;")
expect(P4 + "A place b2;B place c2;C place d2", ";.ABC.;")
expect(T + "A resign;B pass;C resign", ";A out;B 0;C out;D 0;AC out;BD 0;over;winner BD;")
expect("players 3 teams", ";line 1: bad header;")
expect(T + "A place a1;B pass;C move a1 a2", ";line 4: not yours;")
expect(T + "A place a1;B pass;C place c3;D pass;A pass;B pass;C pass", ";A 1;", ";C 1;", ";AC 25;", ";winner AC;")
# undo
expect(CAPTURE + ";undo;undo;undo", ";A 0;B 0;next A;", args=("replay", "--log"))
expect(P2 + "undo", ";line 2: nothing to undo;")
expect(P2 + "A pass;undo x", ";line 3: bad move;")
expect(P2 + "A place a1;B pass;A pass", ";A 25;B 0;over;winner A;")
expect(P2 + "A place a1;B pass;A pass;undo", ";A 1;B 0;next A;")
# joining
J = P2 + "A place a1;B pass;A place a2;B pass;"
expect(J + "A move a1 a2", ";A 2;B 0;tower a2 A 2;")
expect(J + "A move a1 a2", ";line 6: occupied;", step=22)
expect(J + "A raise a1;B pass;A raise a2;B pass;A move a1 a2", ";line 10: too high;")
expect(FULL + "A place d3;B pass;A place d2;B pass;A move d3 d2", ";.A.A.;", ";A 12;")
# reach and jumps, returning to the start
R = P2 + "A place c2;B place d2;A pass;B place e3;A pass;B place d4;A pass;B place c3;A pass"
expect(R, ";move c1 b2;jump e2 c4 e4;", args=("reach", "c2"))
expect(R + ";B pass", ";over;")
expect(R + ";B pass;undo;B move d4 d5", ";move c1 b2;jump e2 c4 e4;", args=("reach", "c2"))
expect(R + ";B place a5;A jump c2 e2 e4 c4 c2", ";..AB.;")
expect(R + ";B place a5;A jump c2 e2 c2 c4", ";...B.;..B.B;..AB.;")
expect(R + ";B place a5;A jump c2 b2", ";line 12: too far;")
expect(P2 + "A pass", ";no tower;", args=("reach", "c2"))
expect(P2 + "A pass", ";bad cell;", args=("reach", "f2"))

# older rules meeting newer ones
expect(T + "A pass;B place c2;C place d2;D pass;A pass;B raise c2;C raise d2;D pass;A pass;B raise c2;C pass;D pass;A place b2",
       ";line 14: A takes c2 from B height 3;", ";A 10;B 0;C 2;D 0;AC 12;BD 0;", args=("replay", "--log"))
expect(CAPTURE + ";B resign;undo;B pass", ";A 3;B 0;next A;")
expect(P3 + "A place b2;B place c2;C pass;A place d2;B pass;C pass;A resign", ";line 5: A takes c2 from B height 1;", ";A out;B 0;C 0;next B;", args=("replay", "--log"))
expect(P2 + "gem a1 4;A place a1;B place a2;A resign", ";*....;B....;", ";A out;B 25;over;winner B;")
expect("players 4 teams size 3x3 stones 5;A place a1;B place c3;C resign;D pass;A pass;B pass", ";A 1 left 4;B 1 left 4;C out;D 0 left 5;AC 1;BD 1;over;winner AC BD;")
# equal scores: B has captured one tower of height 1, which decides
expect("players 2 size 3x3;gem c3 1;A place b1;B place a1;A place c3;B place c1;A pass;B pass",
       ";A 2;B 3;over;winner B;")
expect("players 2 size 3x3;gem c3 2;A place b1;B place a1;A place c3;B place c1;A pass;B pass",
       ";A 3;B 3;over;winner B;")

# places a second reader found unclear, at each step where they exist
for step in range(1, 25):
    for header in ("players 02", "players  2", " players 2", "players 2 ") + (
        ("players 2 size 07x4", "players 2 size 7x04", "players 2  size 7x4") if step >= 2 else ()
    ):
        expect(header, ";line 1: bad header;", step=step)
    for line in ("A  place a1", " A place a1", "A place a1 ") + ((" # note",) if step >= 2 else ()):
        expect(P2 + line, ";line 2: bad move;", step=step)
    if step >= 18:
        expect(T + "A place a1;B pass;C pass;D pass;A raise a1",
               ";A 2;B 0;C 0;D 0;AC 2;BD 0;tower a1 A 2;next B;", step=step)

# %% random records: undo restores, reach agrees with trying, scores as defined
random.seed(4)


def replay(lines):
    return RecordReader(Rules()).replay("\n".join(lines) + "\n")


counts = {"captures": 0, "over": 0, "reach": 0, "joins": 0, "jumps": 0, "area teams": 0}
for trial in range(30):
    count = random.choice((2, 3, 4))
    header = f"players {count}" + (" teams" if count == 4 and trial % 2 else "")
    columns, rows = random.randint(3, 6), random.randint(3, 6)
    header += f" size {columns}x{rows}" + (" stones 9" if trial % 3 == 0 else "")
    cells = [Cell(c, r) for r in range(rows) for c in range(columns)]
    lines = [header]
    setup = random.sample(cells, 4)
    lines += [f"wall {setup[0]}", f"wall {setup[1]}", f"gem {setup[2]} 3", f"gem {setup[3]} 5"]
    game = replay(lines)
    for _ in range(30):
        if game.position.over:
            counts["over"] += 1
            break
        player = game.position.current.letter
        candidates = [f"{player} pass"] + [f"{player} resign"] * (random.random() < 0.05)
        for cell in cells:
            candidates += [f"{player} place {cell}", f"{player} raise {cell}"]
        for start, tower in game.position.board.towers.items():
            if tower.owner == player:
                candidates += [f"{player} move {start} {c}" for c in cells] * 2
                candidates += [f"{player} jump {start} {c}" for c in cells] * 2
        random.shuffle(candidates)
        for candidate in candidates:
            try:
                following = replay(lines + [candidate])
                break
            except Refusal:
                continue
        assert report(replay(lines + [candidate, "undo"]), True) == report(game, True)
        before = len(game.position.board.towers)
        counts["jumps"] += " jump " in candidate
        counts["captures"] += len(following.position.log) > len(game.position.log)
        counts["joins"] += " move " in candidate and len(following.position.board.towers) < before and len(following.position.log) == len(game.position.log)
        lines.append(candidate)
        game = following
    for start, tower in game.position.board.towers.items():
        if game.position.over or tower.owner != game.position.current.letter:
            continue
        found = []
        for cell in cells:
            try:
                replay(lines + [f"{tower.owner} move {start} {cell}"])
                found.append(str(cell))
            except Refusal:
                pass
        ends, frontier = set(), [[start]]
        for _ in range(4 if len(cells) < 17 else 3):
            longer = []
            for path in frontier:
                for d in ((0, 2), (0, -2), (2, 0), (-2, 0)):
                    new = path[-1].shifted(d)
                    if not game.position.board.contains(new):
                        continue
                    try:
                        replay(lines + [f"{tower.owner} jump " + " ".join(map(str, path + [new]))])
                    except Refusal:
                        continue
                    longer.append(path + [new])
                    ends.add(str(new))
            frontier = longer[:60]
        answer = reach(game, str(start))
        assert answer[0] == "move " + (" ".join(found) or "-"), (lines, answer, found)
        assert ends - {str(start)} <= set(answer[1].split()), (lines, answer, ends)
        counts["reach"] += answer[1] != "jump -"
print("all checks passed", counts)
