"""Checks of the reference program against the requirements."""

import os
import subprocess
import sys
import unittest

MAIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "main.py")
PEOPLE = """table people
Name, age, City
Ann, 31, Oslo
Bo, 25, Rome

Cy, , Oslo
Di, 3.50,
Ed, x,
end
table towns
town, land
Rome, IT
Oslo, NO
Oslo, "N,O"
end
table sales
shop, quarter, amount
A, q2, 1.005
B, 10, 4
A, Q1, 2
A, q2, 1
B, , bad
, 10,
end
table end2
a
"end"
""
end
"""


def run(query, step=20, args=(), text=PEOPLE):
    done = subprocess.run(
        [sys.executable, MAIN, *args],
        input=text + query,
        capture_output=True,
        encoding="utf-8",
        env={**os.environ, "REFERENCE_STEP": str(step)},
    )
    assert not done.stderr, done.stderr
    return done.returncode, done.stdout.rstrip("\n")


class Reference(unittest.TestCase):
    def ok(self, query, expected, **options):
        self.assertEqual(run(query, **options), (0, expected), query)

    def fails(self, query, message, **options):
        line = PEOPLE.count("\n") + 1 + query.count("\n")
        self.assertEqual(
            run(query, **options), (1, f"error line {line}: {message}"), query
        )

    def test_basics(self):
        self.ok("from people|select AGE , name,age|where name<=\"Bo\"", "age,Name\n31,Ann\n25,Bo")
        self.ok("from people | where age >= 0 | select age", "age\n31\n25\n3.50\nx", step=6)
        self.ok("from people | where age >= 0 | select age", "age\n31\n25\n3.5\nx")
        self.ok("from people | where age != 25 | select name", "Name\nAnn\nDi\nEd")
        self.ok("from people | where city is missing | select name", "Name\nDi\nEd")
        self.ok('from people | where "" is missing and not "" = "" | first 1', "Name,age,City\nAnn,31,Oslo")
        self.ok("from end2", 'a\nend')
        self.ok('from people | where "|" = "|" | first 0', "Name,age,City")
        code, out = run("from no\nfrom people | first 0")
        self.assertEqual((code, out.split("\n")[1:]), (1, ["", "Name,age,City"]))

    def test_bad_queries(self):
        for query in ("From people", "from people |", "from people | select", "from people | selec a",
                      "from nope | first -1", "from people | first 1.5", "from people | let a = -age",
                      "from people | let a = - 5", "from people | where age", 'from people | where name = "a',
                      "from people | save a | first 1", "from people | rename age as a, AGE as b",
                      "from people | pivot city: count() as n", "from people | where not", "people",
                      "from people | group : count() as n", "from people | let a = 1 = 2"):
            self.fails(query, "bad query")

    def test_names(self):
        self.fails("from Nope | select x", "unknown table Nope")
        self.fails("from people | join nope on zz = yy", "unknown table nope")
        self.fails("from people | join towns on zz = yy", "unknown column zz")
        self.fails("from people | join towns on city = Name", "unknown column Name")
        self.fails("from people | first 0 | let a = $Q + zz", "unknown value Q")
        self.fails("from people | first 0 | where 1 = 1 or zz = 1", "unknown column zz")

    def test_sort(self):
        self.ok("from people | sort age desc | select name", "Name\nEd\nAnn\nBo\nDi\nCy")
        self.ok("from people | sort city desc, name desc, city | select name", "Name\nBo\nCy\nAnn\nEd\nDi")

    def test_duplicates(self):
        self.fails("from people | let NAME = 1 / name", "duplicate column NAME")
        self.fails("from people | rename age as city", "duplicate column City")
        self.fails("from people | rename age as city, zz as b", "unknown column zz")
        self.fails("from people | group city: sum(age) as CITY", "duplicate column CITY")
        self.ok("from people | rename name as age, age as name | first 1", "age,name,City\nAnn,31,Oslo")
        self.fails("from towns | join towns on town = town", "duplicate column land")
        self.fails('from sales | let k = 1 | rename k as q1 | pivot quarter: count()', "duplicate column Q1")

    def test_let(self):
        self.ok("from people | first 1 | let a = 10-2-3*2 | let b = age -2 | let c = 1/3*3 | let d = -2 - -3 | select a,b,c,d", "a,b,c,d\n2,29,1,1")
        self.fails("from people | let a = age * 2", "not a number: x")
        self.fails("from people | let a = 1/0", "division by zero", step=16)
        self.ok('from people | first 1 | let a = 1/(age-31) | select a,name', "a,Name\n,Ann")
        self.fails("from people | let a = name / 0", "not a number: Ann")
        self.ok('from people | first 1 | let a = "" * name | select a,name', "a,Name\n,Ann")
        self.ok('from people | first 1 | let a = 0-1.005 | let b = 0-0.001 | select a,b', "a,b\n-1.01,0")

    def test_group(self):
        self.ok('from people | where age is missing or age < "" or age < 100 | group city: count() as n, average(age) as m, max(name) as x',
                "City,n,m,x\nOslo,2,31,Cy\nRome,1,25,Bo\n,1,3.5,Di")
        self.fails("from people | group city: min(age) as n, sum(age) as s, sum(name) as t", "not a number: Ann")

    def test_join(self):
        self.ok("from people | join towns on city = town | select name, land", 'Name,land\nAnn,NO\nAnn,"N,O"\nBo,IT\nCy,NO\nCy,"N,O"')
        self.ok("from people | join towns on city = town | select land | last 1", "land\nN,O", step=12)

    def test_edges(self):
        self.ok("from people | last 1 by CITY | select name", "Name\nBo\nCy\nEd")
        self.ok("from people | first 1 by city | select name", "Name\nAnn\nBo\nDi")

    def test_conditions(self):
        self.ok("from people | where not age > 30 and (name = \"Cy\" or ((age) * 2 = 7)) | select name", "Name\nCy\nDi")
        self.ok('from people | where age is missing or name = "Ed" or age * 2 > 0 | select name', "Name\nAnn\nBo\nCy\nDi\nEd")

    def test_save(self):
        self.ok("from people | first 1 | save People\nfrom people\nfrom PEOPLE | let t = 1/3 | save t\nfrom t | where t < 0.333333333333333333334 and t != 0.33 | select t", "Name,age,City\nAnn,31,Oslo\n\nt\n0.33")
        code, out = run("from people | let z = age*2 | save towns\nfrom towns | first 1")
        self.assertEqual(code, 1)
        self.assertTrue(out.endswith("not a number: x\n\ntown,land\nRome,IT"))
        self.ok("table people\nq\n1\nend\nfrom people", "q\n1")

    def test_texts(self):
        self.ok('from people | first 1 | let a = "No. " & 1 + 1/3 & "," | let b = length(3.50) | let c = upper(name & "o") | select a,b,c', 'a,b,c\n"No. 1.33,",3,ANNO')
        self.fails("from people | let a = (1 & 2) + 1", "not a number: 12")
        self.ok('from people | where length(city) is missing and name & city is missing and 1 & 2 > 99 | select name', "Name\nDi\nEd")
        self.ok('from people | first 1 | let a = " ""x" | select a', 'a\n" ""x"')

    def test_settings(self):
        args = ["--set", "Lim=1", "--set", "lim=30", "--set", "t= a=\"b", "--set", "e="]
        self.ok("from people | where age > $LIM and age < 99 and $e is missing | let v = $t | select name, v", 'Name,v\nAnn," a=""b"', args=args)
        for bad in (["x"], ["--set"], ["--set", "a"], ["--set", "1=2"], ["--set", "a=1", "b"]):
            self.assertEqual(run("", args=bad), (2, "error: bad arguments"))

    def test_pivot(self):
        self.fails("from sales | pivot quarter: sum(shop)", "not a number: A")
        self.ok('from sales | pivot quarter: sum(amount)', "shop,10,Q1,q2\nA,,2,2.01\nB,4,,\n,,,")
        self.ok('from towns | pivot land: count()', 'town,IT,"N,O",NO\nRome,1,,\nOslo,,1,1')

    def test_pivot_case(self):
        text = "table t\nk,v\nq1,1\nQ1,2\nend\n"
        self.assertEqual(run("from t | pivot k: sum(v)", text=text), (1, "error line 6: duplicate column q1"))
        text = "table t\nk,v\n1.001,1\n1,2\nend\n"
        self.assertEqual(run("from t | pivot k: sum(v)", text=text), (1, "error line 6: duplicate column 1"))
        text = "table t\nk,v\n2,1\n1,2\n2,6\nend\n"
        self.assertEqual(run("from t | pivot k: max(v)", text=text), (0, "1,2\n2,6"))

    def test_second_reading(self):
        self.fails('from people | where name = "Cy" | let a = (name * 2) + age', "not a number: Cy")
        self.fails('from people | where name = "Cy" | let a = age + (name * 2)', "not a number: Cy")
        for sides in ("age / name", "name / age"):
            self.ok(f'from people | where name = "Cy" | let a = {sides} | select a, name', "a,Name\n,Cy")
        for value in ("age - - 2", "- 2"):
            self.fails(f"from people | let a = {value}", "bad query")
        self.ok("from people | first 1 | let a = age - -2 | select a", "a\n33")
        self.ok("from t", 'a\nx\n"5"" pipe"\nß', text='table t\na\nx\n\n5" pipe\nß\nend\n')
        self.ok("from t | let b = upper(a)", "a,b\nß,SS", text="table t\na\nß\nend\n")
        self.ok("from t | pivot a: count()", "", text='table t\na\n""\nend\n')
        self.ok("from people | where age = $first | select name", "Name\nAnn", args=["--set", "first=31"])
        for step in (2, 3):
            self.fails('from people | where name = ""', "bad query", step=step)
        self.ok('from people | where name = ""', "Name,age,City", step=4)

    def test_append(self):
        text = "table x\na,b\n1,2\nend\ntable y\nB,c\n3,4\nend\n"
        self.assertEqual(run("from x | append y | append x", text=text), (0, "a,b,c\n1,2,\n,3,4\n1,2,"))
        self.assertEqual(run("from x | append z", text=text), (1, "error line 9: unknown table z"))


if __name__ == "__main__":
    unittest.main()
