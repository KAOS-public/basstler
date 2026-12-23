"""Runs the reference program on the examples of the requirements and on their meetings."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

MAIN = Path(__file__).with_name("main.py")
SOUP = "# Soup\nserves: 4\ntime: 90 min\ntags: quick,  for   guests\n- water: 1.5 l\n- salt\n> Boil it.\n"
HOME = "+ flour: 1 kg\n+ salt\n"
PIZZA = "# Pizza\nserves: 1\n- @dough: 2\n- Cheese: 1/3 cup ?\n> Roll {DOUGH}, {cheese}.\n# Dough\nserves: 4\n- Flour: 1 kg\n- salt\n- egg: 1?\n"
KITCHEN = "# Soup\n- water: 2 l\n- salt\n- egg: 1\n# Cake\n- flour: 1/2 kg\n- egg: 3\n- water: 1 cup\n- salt: 2 g\n"
CASES = [
    # step, arguments, text, code, output
    (1, ["check"], "# Soup\n- water\n> Boil it.", 0, "ok"),
    (1, ["titles"], "", 0, "nothing"),
    (1, ["titles"], "\n #A \n\t#  B", 0, "A\nB"),
    (1, ["check"], "\n- x\nhello", 1, "line 2: no recipe yet"),
    (1, ["check"], "-", 1, "line 1: missing text"),
    (1, ["check"], "hello", 1, "line 1: unknown line"),
    (2, ["show"], "# Soup\n> Boil it.\n-water :  2   l\n- salt\n#B", 0, "# Soup\n- water: 2 l\n- salt\n> Boil it.\n\n# B"),
    (2, ["check"], "# A\n- : 0", 1, "line 2: missing name"),
    (2, ["check"], "# A\n- a:", 1, "line 2: bad amount"),
    (2, ["check"], "# A\n- a: 200g", 1, "line 2: bad amount"),
    (2, ["check"], "# A\n- a: 0", 1, "line 2: bad amount"),
    (2, ["check"], "# A\n- a: 2 G", 1, "line 2: bad amount"),
    (3, ["bake"], "zzz", 2, "usage: unknown command bake"),
    (3, [], "", 2, "usage: missing command"),
    (3, ["check", "x"], "", 2, "usage: too many arguments"),
    (4, ["show"], "# A\n- a: 1  1/2 cup\n- b: 2.50\n- c: 1/3\n- d: 1/8\n- e: 4/2\n- f: 1/1000\n- g: 100\n- h: 1.005", 0,
     "# A\n- a: 1.5 cup\n- b: 2.5\n- c: 0.33\n- d: 0.13\n- e: 2\n- f: 0.01\n- g: 100\n- h: 1.01"),
    (4, ["check"], "# A\n- a: 0.0", 1, "line 2: bad amount"),
    (4, ["check"], "# A\n- a: 00.5", 1, "line 2: bad amount"),
    (4, ["check"], "# A\n- a: 1/0", 1, "line 2: bad amount"),
    (5, ["check"], "# Olive  Oil\n# olive oil", 1, "line 2: duplicate title"),
    (6, ["names"], "# A\n- pea\n- Olive  Oil\n# B\n- olive oil\n- PEA\n- egg", 0, "egg\nOlive Oil\npea"),
    (6, ["names"], "# A", 0, "nothing"),
    (7, ["buy"], KITCHEN, 0, "egg: 4\nflour: 0.5 kg\nsalt: 2 g\nwater: 1 cup\nwater: 2 l"),
    (7, ["buy"], "# A\n- a: 1/3\n- a: 1/3\n- A: 1/3\n- a: 1 g\n- a: 1 kg", 0, "a: 1\na: 1 g\na: 1 kg"),
    (7, ["buy"], "# A\n- Egg\n- egg: 1 g\n- EGG: 1", 0, "Egg: 1\nEgg: 1 g"),
    (7, ["buy", "x"], KITCHEN, 2, "usage: too many arguments"),
    (8, ["check"], "serves: x", 1, "line 1: no recipe yet"),
    (8, ["check"], "# A\nserves: 04", 1, "line 2: bad value"),
    (8, ["check"], "# A\nserves: 4\nserves: x", 1, "line 3: given twice"),
    (8, ["check"], "# A\n> x\nserves: 4", 1, "line 3: too late"),
    (8, ["check"], "# A\nServes: 4", 1, "line 2: unknown line"),
    (9, ["scale", "6"], "# Soup\nserves: 4\n- water: 1 l\n- salt", 0, "# Soup\nserves: 6\n- water: 1.5 l\n- salt"),
    (9, ["scale", "0"], "zz", 2, "usage: bad servings"),
    (9, ["scale"], "", 2, "usage: missing argument"),
    (9, ["scale", "3"], "# A\nserves: 1\n# B  c", 3, "cannot: no serves in B c"),
    (10, ["time"], "# Soup\ntime: 90 min\n# X\n# Cake\ntime: 45 min", 0, "Soup: 1 h 30 min\nCake: 45 min\ntotal: 2 h 15 min"),
    (10, ["time"], "# X", 0, "nothing"),
    (10, ["show"], "# X\ntime: 1 h  60 min", 0, "# X\ntime: 2 h"),
    (10, ["check"], "# X\ntime: 1h", 1, "line 2: bad value"),
    (10, ["check"], "# X\ntime: 5 min 1 h", 1, "line 2: bad value"),
    (10, ["check"], "# X\ntime: 1 h5 min", 1, "line 2: bad value"),
    (10, ["check"], "# X\ntime:", 1, "line 2: bad value"),
    (11, ["json"], "", 0, "[]"),
    (11, ["json"], '# é "a"\\\ntime: 1 h\nserves: 2\n- a: 1/3 g\n> x\ty', 0,
     '[{"title":"é \\"a\\"\\\\","serves":2,"time":60,"ingredients":[{"name":"a","amount":0.33,"unit":"g"}],"steps":["x\\ty"]}]'),
    (12, ["--only", " soup ", "scale", "2"], "# Soup\nserves: 1\n- a: 1\n# B", 0, "# Soup\nserves: 2\n- a: 2"),
    (12, ["check", "--only", "x  y"], "# Soup", 3, "cannot: no recipe x y"),
    (12, ["check", "--only", "x"], "zz", 1, "line 1: unknown line"),
    (12, ["bake", "--only"], "", 2, "usage: missing title"),
    (12, ["--only", "a", "--only", ""], "", 2, "usage: missing title"),
    (12, ["--only", "a", "--only", "a"], "", 2, "usage: --only given twice"),
    (12, ["--only", "a"], "", 2, "usage: missing command"),
    (13, ["tags"], "# A\ntags: quick, for guests\n# B\ntags: Quick", 0, "for guests: 1\nquick: 2"),
    (13, ["tagged", " FOR  guests"], SOUP, 0, "Soup"),
    (13, ["tagged", "x"], SOUP, 0, "nothing"),
    (13, ["show"], SOUP, 0, "# Soup\nserves: 4\ntime: 1 h 30 min\ntags: quick, for guests\n- water: 1.5 l\n- salt\n> Boil it."),
    (13, ["check"], "# A\ntags: a,,b", 1, "line 2: bad value"),
    (13, ["check"], "# A\ntags: a b,A  b", 1, "line 2: bad value"),
    (14, ["show"], "# A\n- p: 5 g?\n- pepper?", 0, "# A\n- p: 5 g ?\n- pepper ?"),
    (14, ["check"], "# A\n- ?", 1, "line 2: missing name"),
    (14, ["check"], "# A\n- egg: ?", 1, "line 2: bad amount"),
    (14, ["buy"], "# A\n- Egg: 1 ?\n- egg", 0, "egg"),
    (14, ["buy", "--all"], "# A\n- Egg: 1 ?\n- egg", 0, "Egg: 1"),
    (14, ["buy", "all"], "", 2, "usage: bad argument"),
    (14, ["json"], "# A\n- p?", 0, '[{"title":"A","ingredients":[{"name":"p","optional":true}],"steps":[]}]'),
    (14, ["buy"], "# A\n- a: 1500 g", 0, "a: 1500 g"),
    (15, ["buy"], "# Bread\n- flour: 1 kg\n- flour: 250 g\n- milk: 1/4 l\n- oil: 2 spoon", 0, "flour: 1.25 kg\nmilk: 250 ml\noil: 2 spoon"),
    (15, ["buy"], "# A\n- a: 999.999 g\n- b: 1000 ml\n- c: 1.5 kg\n- c: 2 l\n- c: 3 h", 0, "a: 1000 g\nb: 1 l\nc: 3 h\nc: 1.5 kg\nc: 2 l"),
    (15, ["check"], "x\ny", 1, "line 1: unknown line"),
    (16, ["check"], "x\n#\n- a: x\nserves: 1\n# B\nserves: x\nserves: 2\n# B\n- c", 1,
     "line 1: unknown line\nline 2: missing text\nline 3: bad amount\nline 4: too late\nline 6: bad value\nline 7: given twice\nline 8: duplicate title"),
    (16, ["titles"], "x\ny", 1, "line 1: unknown line"),
    (16, ["check", "--only", "Q"], "x\ny", 1, "line 1: unknown line\nline 2: unknown line"),
    (17, ["buy"], PIZZA, 0, "Flour: 1.5 kg\nsalt"),
    (17, ["buy", "--all", "--only", "pizza"], PIZZA, 0, "Cheese: 0.33 cup\negg: 0.5\nFlour: 500 g\nsalt"),
    (17, ["names", "--only", "pizza"], PIZZA, 0, "Cheese\negg\nFlour\nsalt"),
    (17, ["check"], "# A\nserves: 1\n- @B: 1\n# B\nserves: 1\n- @C: 1\n# C\nserves: 1\n- @ b: 1\n- @X: 1\n- @D: 1\n- @\n- @B\n- @B: 1 g\n# D", 1,
     "line 6: circular recipe\nline 9: circular recipe\nline 10: unknown recipe\nline 11: no serves\nline 12: missing name\nline 13: bad amount\nline 14: bad amount"),
    (17, ["check"], "# A\nserves: 1\n- @a: 1", 1, "line 3: circular recipe"),
    (17, ["check"], "# A\n- @B: 1\n# B\nserves: x", 1, "line 2: no serves\nline 4: bad value"),
    (17, ["json"], "# A\n- @B: 2?\n# B\nserves: 1", 0,
     '[{"title":"A","ingredients":[{"recipe":"B","amount":2,"optional":true}],"steps":[]},{"title":"B","serves":1,"ingredients":[],"steps":[]}]'),
    (18, ["buy"], HOME + "# A\n- Flour: 1.2 kg\n- salt: 5 g\n- egg", 0, "egg\nFlour: 200 g"),
    (18, ["buy"], "+ a: 1 l\n+ b: 1\n# A\n- a: 1 cup\n- a: 1000 ml\n- b", 0, "a: 1 cup"),
    (18, ["buy"], HOME + "# A\n- flour: 1000 g", 0, "nothing"),
    (18, ["stock"], "+ a: 1 kg\n+ A: 500 g\n+ salt: 1 g\n+ salt\n+ b?", 0, "a: 1.5 kg\nb?\nsalt"),
    (18, ["stock"], "# A", 0, "nothing"),
    (18, ["check"], "+\n# A\n+ : 1\n+", 1, "line 1: missing text\nline 3: too late\nline 4: missing text"),
    (18, ["buy"], "# A\n+ a", 1, "line 2: too late"),
    (19, ["plan", "pizza=2", "PIZZA=2"], PIZZA, 0, "Flour: 2 kg\nsalt"),
    (19, ["plan", "Pizza=2", "Dough=4", "--only", "Dough"], PIZZA, 0, "Flour: 1 kg\nsalt"),
    (19, ["plan", "Pizza=1", "Q=1", "--only", "Dough"], PIZZA, 3, "cannot: no recipe Q"),
    (19, ["plan", "a=b=2"], HOME + "# A=B\nserves: 1\n- flour: 600 g", 0, "flour: 200 g"),
    (19, ["plan", "X=1", "a=0"], "zz", 2, "usage: bad servings"),
    (19, ["plan", " =0"], "", 2, "usage: bad argument"),
    (19, ["plan", "--all"], "", 2, "usage: bad argument"),
    (19, ["plan", "a= 1"], "", 2, "usage: bad servings"),
    (19, ["plan"], "", 2, "usage: missing argument"),
    (19, ["plan", "a=1", "b  c=1"], "# A\n", 3, "cannot: no serves in A"),
    (19, ["show"], "# A\n> {x}", 0, "# A\n> {x}"),
    (20, ["scale", "4"], "# Bread\nserves: 2\n- flour: 500 g\n- salt\n> Mix {flour} and {salt}.", 0,
     "# Bread\nserves: 4\n- flour: 1000 g\n- salt\n> Mix 1000 g flour and salt."),
    (20, ["show", "--only", "Pizza"], PIZZA, 0, "# Pizza\nserves: 1\n- @dough: 2\n- Cheese: 0.33 cup ?\n> Roll 2 dough, 0.33 cup Cheese."),
    (20, ["check"], "# A\n> {}\n> {a\n> a}\n> {b}{b\n- b: x\nserves: 1", 1,
     "line 2: unknown ingredient\nline 5: unknown ingredient\nline 6: bad amount\nline 7: too late"),
    (20, ["json"], "# A\n> } { b }{\n- b", 0, '[{"title":"A","ingredients":[{"name":"b"}],"steps":["} b{"]}]'),
    (20, ["check"], "# A\n- @B: 1\n> {B}", 1, "line 2: unknown recipe\nline 3: unknown ingredient"),
    # places the requirements once left open
    (2, ["check"], "- egg: 0", 1, "line 1: no recipe yet"),
    (2, ["check"], "- : 3", 1, "line 1: no recipe yet"),
    (20, ["check"], "> {x}", 1, "line 1: no recipe yet"),
    (17, ["check"], "- @X: 1", 1, "line 1: no recipe yet"),
    (5, ["titles"], "# Soße\n# SOSSE", 0, "Soße\nSOSSE"),
    (8, ["check"], "# A\nserves", 1, "line 2: unknown line"),
    (9, ["scale", " 4"], "", 2, "usage: bad servings"),
    (18, ["stock", "--only", "A"], HOME + "# A\n# B", 0, "flour: 1 kg\nsalt"),
    (19, ["plan", "Pizza=4", "--only", "Dough"], PIZZA, 0, "nothing"),
    (13, ["tagged", ""], SOUP, 0, "nothing"),
    (13, ["tagged", " "], SOUP, 0, "nothing"),
    (14, ["show"], "# A\n- pepper??", 0, "# A\n- pepper? ?"),
    (17, ["check"], "# A\nserves: 1\n- @B: 1\n# B\n- @A: 1", 1, "line 3: no serves"),
    (20, ["check"], "# A\n- @B: 1\n> {B}\n# B", 1, "line 2: no serves\nline 3: unknown ingredient"),
    (20, ["check"], "# A\nserves: 1\n> {A}\n- @A: 1", 1, "line 3: unknown ingredient\nline 4: circular recipe"),
    (20, ["check"], "# A\n- @B: 1\n> {@B}\n# B\nserves: 1", 1, "line 3: unknown ingredient"),
]


def answer(step, arguments, text):
    """The exit code and output of one call."""
    done = subprocess.run(
        [sys.executable, MAIN, *arguments],
        input=text,
        capture_output=True,
        encoding="utf-8",
        env={**os.environ, "REFERENCE_STEP": str(step)},
    )
    assert not done.stderr
    return done.returncode, done.stdout.rstrip("\n")


@pytest.mark.parametrize("step, arguments, text, code, output", CASES)
def test_answer_at_its_requirement(step, arguments, text, code, output):
    assert answer(step, arguments, text) == (code, output)


CHANGED_LATER = [["buy"], ["buy", "x"], ["check"]]


@pytest.mark.parametrize("step, arguments, text, code, output", CASES)
def test_answer_stays_the_same_at_the_end(step, arguments, text, code, output):
    if step < 16 and arguments in CHANGED_LATER or text == "# A\n> {x}":
        pytest.skip("a later requirement changes this answer")
    assert answer(20, arguments, text) == (code, output)
