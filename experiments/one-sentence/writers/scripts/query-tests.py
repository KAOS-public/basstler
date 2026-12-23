"""Writes tests.jsonl. Every expected table is written by hand; the helper only numbers the lines and joins the blocks."""
import json
TESTS = []

def table(name, *lines):
    return "\n".join([f"table {name}", *lines, "end"])

def c(*parts, args=()):
    """A string is input text; a pair is a query and its answer: a table, "!message" for an error, None for no output."""
    lines, blocks, code = [], [], 0
    for part in parts:
        if isinstance(part, str):
            lines += part.split("\n")
            continue
        query, answer = part
        lines.append(query)
        if answer is None:
            continue
        if answer.startswith("!"):
            answer, code = f"error line {len(lines)}: {answer[1:]}", 1
        blocks.append(answer + "\n\n")
    return ({"args": list(args), "stdin": "\n".join(lines) + "\n"}, {"code": code, "out": "".join(blocks).rstrip("\n")})

def bad(*args):
    return ({"args": list(args), "stdin": P + "\nfrom people\n"}, {"code": 2, "out": "error: bad arguments"})

def t(name, since, rule, *calls, until=None):
    row = {"name": name, "since": since, "rule": rule, "calls": [x[0] for x in calls], "expect": [x[1] for x in calls]}
    if until:
        row["until"] = until
    TESTS.append(row)

P = table("people", "name, age, city", "Ann, 31, Oslo", "Bo, 25, Rome", "Cy, 40, Oslo", "Dee, 25, Bergen")
M = table("people", "name, age, city", "Ann, 31, Oslo", "Bo, , Rome", "Cy, 40,", "Dee, 25, Oslo")
W = table("towns", "town, land", "Oslo, Norway", "Rome, Italy", "Paris, France")
ALL = "name,age,city\nAnn,31,Oslo\nBo,25,Rome\nCy,40,Oslo\nDee,25,Bergen"
B = "!bad query"

# 1
t("select keeps columns in the written order and ignores repetitions", 1, 1, c(P, ("from people | select age, name, age", "age,name\n31,Ann\n25,Bo\n40,Cy\n25,Dee"), ("from people", ALL)))
t("spaces mean nothing and blank lines are skipped but counted", 1, 1, c("", "  table   people  ", "name ,age", "", " Ann,31 ", "  end", "", ("  from   people|select   age ,name  ", "age,name\n31,Ann"), "", ("from people | select zz", "!unknown column zz")))
t("malformed queries of the first stage kinds", 1, 1, c(P, ("from", B), ("hello", B), ("from people |", B), ("from people | select", B), ("from people | select name,, age", B), ("from people select name", B), ("from people | | select name", B), ("from people | choose name", B)))
t("bad query goes before unknown names and the leftmost unknown name is reported", 1, 1, c(P, ("from nope | select", B), ("from nope | select zz", "!unknown table nope"), ("from people | select name, zz, yy", "!unknown column zz"), ("from people | select name", "name\nAnn\nBo\nCy\nDee")))
t("number cells print as written before rounding exists", 1, 1, c(table("t", "a, b", "007, 3.50", "1.005, -0.0"), ("from t", "a,b\n007,3.50\n1.005,-0.0")), until=6)
# 2
V = table("t", "k, v", "a, 10", "b, 9", "c, 9.0", "d, x", "e, -2")
t("six signs on numbers and texts", 2, 2, c(V, ("from t | where v = 9 | select k", "k\nb\nc"), ("from t | where v != 9 | select k", "k\na\nd\ne"), ("from t | where v < 10 | select k", "k\nb\nc\ne"), ("from t | where v <= 9 | select k", "k\nb\nc\ne"), ("from t | where v > 9 | select k", "k\na\nd"), ("from t | where v>=9 | select k", "k\na\nb\nc\nd")))
t("numbers are less than texts and never equal to a quoted number", 2, 2, c(V, ('from t | where v = "9" | select k', "k"), ('from t | where v < "x" | select k', "k\na\nb\nc\ne"), ('from t | where v < "!" | select k', "k\na\nb\nc\ne"), ('from t | where v != "9" | select k', "k\na\nb\nc\nd\ne")))
t("texts compare by character code", 2, 2, c(table("t", "n", "ann", "Zed", "Ann10", "Ann9"), ('from t | where n < "a"', "n\nZed\nAnn10\nAnn9"), ('from t | where n < "Ann9"', "n\nAnn10"), ('from t | where n > "Z"', "n\nann\nZed")))
t("quoted text may hold a bar and its spaces count", 2, 2, c(table("t", "n", "a|b", "x y"), ('from t | where n = "a|b" | select n', "n\na|b"), ('from t | where n = "x y"', "n\nx y"), ('from t | where n = "x y "', "n"), ('from t | where n != "a | b"', "n\na|b\nx y")))
t("only cells of the number form are numbers", 2, 2, c(table("t", "k, v", "a, 5.", "b, .5", "c, +5", "d, 1e3", "e, -7", "f, 0.50", "g, - 7", "h, 12"), ("from t | where v < 100000 | select k", "k\ne\nf\nh")))
t("where reports the leftmost unknown column", 2, 1, c(P, ("from people | where zz = yy", "!unknown column zz"), ("from people | where 3 < yy", "!unknown column yy"), ("from nope | where zz = 1", "!unknown table nope")))
t("malformed where", 2, 1, c(P, ("from people | where", B), ("from people | where age >", B), ("from people | where age == 3", B), ('from people | where name = "Bo', B), ("from people | where age > 3 4", B), ("from nope | where age", B)))
t("an empty quoted text is malformed before missing values exist", 2, 2, c(P, ('from people | where name = ""', B)), until=3)
# 3
t("names match in any case and headings keep the written form", 3, 3, c(table("People", "Name, age", "Ann, 31", "Bo, 25"), ("from pEOPLE | select AGE, NAME, age", "age,Name\n31,Ann\n25,Bo"), ("from people | where AGE > 30 | select name", "Name\nAnn")))
t("unknown names are shown as the query writes them", 3, 3, c(P, ("from people | select AGEE", "!unknown column AGEE"), ("from PeoPel", "!unknown table PeoPel"), ("from people | where Zz = 1", "!unknown column Zz")))
# 4
t("a comparison with a missing value is false for every sign", 4, 4, c(M, *[(f"from people | where age {s} 31 | select name", "name" + r) for s, r in (("=", "\nAnn"), ("!=", "\nCy\nDee"), ("<", "\nDee"), ("<=", "\nAnn\nDee"), (">", "\nCy"), (">=", "\nAnn\nCy"))], ("from people | where age = age | select name", "name\nAnn\nCy\nDee"), ('from people | where name != ""', "name,age,city"), ('from people | where "" = ""', "name,age,city")))
t("is missing and is not missing", 4, 4, c(M, ("from people | where age is missing", "name,age,city\nBo,,Rome"), ("from people | where city is not missing | select name", "name\nAnn\nBo\nDee"), ('from people | where "" is missing | select name', "name\nAnn\nBo\nCy\nDee"), ("from people | where 3 is missing | select name", "name")))
t("is missing in capitals is malformed and its column is checked", 4, 3, c(M, ("from people | where age IS missing", B), ("from people | where age is Missing", B), ("from people | where Agee is missing", "!unknown column Agee"), ("from people | where AGE is missing | select NAME", "name\nBo")))
# 5
t("sort by several columns with desc for one of them", 5, 5, c(P, ("from people | sort city desc, age", "name,age,city\nBo,25,Rome\nAnn,31,Oslo\nCy,40,Oslo\nDee,25,Bergen"), ("from people | sort age, name desc", "name,age,city\nDee,25,Bergen\nBo,25,Rome\nAnn,31,Oslo\nCy,40,Oslo")))
t("equal rows keep their order also with desc", 5, 5, c(P, ("from people | sort age desc | select name", "name\nCy\nAnn\nBo\nDee"), ("from people | sort city desc | select name", "name\nBo\nAnn\nCy\nDee"), ("from people | sort age | select name", "name\nBo\nDee\nAnn\nCy")))
t("a column named again in sort changes nothing", 5, 5, c(P, ("from people | sort age, age desc, name desc | select name", "name\nDee\nBo\nAnn\nCy")))
t("sort orders numbers by value and before texts", 5, 2, c(V, ("from t | sort v | select k", "k\ne\nb\nc\na\nd"), ("from t | sort v desc | select k", "k\nd\na\nb\nc\ne")))
t("missing values sort last in both directions", 5, 4, c(M, ("from people | sort age | select name", "name\nDee\nAnn\nCy\nBo"), ("from people | sort age desc | select name", "name\nCy\nAnn\nDee\nBo"), ("from people | sort city desc, age desc | select name", "name\nBo\nAnn\nDee\nCy")))
t("sort takes names in any case but not its words", 5, 3, c(P, ("from people | sort CITY, city desc, Age desc | select name", "name\nDee\nCy\nAnn\nBo"), ("from people | sort age DESC", B), ("from people | Sort age", B), ("from people | sort Agee", "!unknown column Agee")))
# 6
t("a malformed later stage wins over an earlier unknown name", 6, 6, c(P, ("from people | select zz | sort", B), ("from nope | where a = 1 | sort name down", B)))
t("the error of the earlier stage is reported", 6, 6, c(P, ("from people | where zz = 1 | select yy", "!unknown column zz"), ("from people | select name | sort yy, age", "!unknown column yy"), ("from people | select name | sort age | select yy", "!unknown column age")))
t("names are checked even when there are no rows", 6, 6, c(P, ("from people | where age > 100 | sort zz", "!unknown column zz"), ("from people | where age > 100 | where name = yy", "!unknown column yy"), ("from people | where age > 100 | sort age", "name,age,city")))
t("queries after an error run and the exit code remembers", 6, 6, c(P, ("from people | select zz", "!unknown column zz"), ("from people | select name", "name\nAnn\nBo\nCy\nDee")), c(P, ("from people | select name", "name\nAnn\nBo\nCy\nDee")))
# 7
t("copied numbers are shown rounded and trimmed", 7, 7, c(table("t", "v", "3.50", "1.005", "-1.005", "007", "12.00", "-0.001", "0.995", "100", "-0", "2.344", "1.50kg"), ("from t", "v\n3.5\n1.01\n-1.01\n7\n12\n0\n1\n100\n0\n2.34\n1.50kg")))
E = table("t", "k, v", "a, 1.002", "b, 1.001", "c, 1", "d, 1.00")
t("comparing uses the exact value", 7, 7, c(E, ("from t | where v = 1", "k,v\nc,1\nd,1"), ("from t | where v > 1", "k,v\na,1\nb,1"), ("from t | where v = 1.001", "k,v\nb,1")))
# 8
t("renaming happens all at once and columns keep their places", 8, 8, c(P, ("from people | where age > 30 | rename name as city, city as name", "city,age,name\nAnn,31,Oslo\nCy,40,Oslo"), ("from people | where age > 30 | rename name as age, age as years", "age,years,city\nAnn,31,Oslo\nCy,40,Oslo")))
t("rename that makes two equal names is a duplicate column", 8, 8, c(P, ("from people | rename city as name", "!duplicate column name"), ("from people | rename name as AGE", "!duplicate column age"), ("from people | rename age as NAME", "!duplicate column NAME"), ("from people | rename name as city, age as CITY", "!duplicate column CITY")))
t("renaming one old column twice is malformed", 8, 8, c(P, ("from people | rename age as a, age as b", B), ("from nope | rename age as a, AGE as b", B), ("from people | rename age", B)))
t("rename checks names before duplicates", 8, 6, c(P, ("from people | rename city as name, zz as q", "!unknown column zz"), ("from people | rename Yy as a, zz as b", "!unknown column Yy")))
t("rename takes old names in any case and shows the new one as written", 8, 3, c(P, ("from people | where age = 40 | rename AGE as Years, NAME as name", "name,Years,city\nCy,40,Oslo"), ("from people | where age = 40 | rename age as AGE | select age", "AGE\n40"), ("from people | rename age AS years", B)))
# 9
S = table("sales", "item, price, amount", "pen, 6, 3", "cap, 8, 2", "ink, 1.5, 4")
ONE = table("one", "a, w", "5, hi")
def lets(*pairs):
    return [(f"from one | let r = {q} | select r", a if a.startswith("!") else "r\n" + a) for q, a in pairs]
t("let adds a calculated column at the right end", 9, 9, c(S, ("from sales | let total = (price + 2) * amount", "item,price,amount,total\npen,6,3,24\ncap,8,2,20\nink,1.5,4,14")))
t("operators bind and associate as written", 9, 9, c(ONE, *lets(("2 + 3 * 4", "14"), ("10 - 4 - 3", "3"), ("12 / 4 * 3", "9"), ("10 - (4 - 3)", "9"), ("12 - 6 / 3", "10"), ("24 / 4 / 2", "3"))))
t("a minus subtracts after a value and is a sign elsewhere", 9, 9, c(ONE, *lets(("a -2", "3"), ("a-2", "3"), ("(a) -2", "3"), ("2 * -3", "-6"), ("a - -2", "7"), ("-2 + a", "3"), ("-a", B), ("-(2)", B), ("2 * -a", B))))
t("a text in a calculation is an error naming the left one first", 9, 9, c(ONE, *lets(("w * 2", "!not a number: hi"), ("2 - w", "!not a number: hi"), ('"yo" + w', "!not a number: yo"), ('"7" * 2', "!not a number: 7"), ("w / 0", "!not a number: hi"), ("1 + (w - \"yo\")", "!not a number: hi"))))
t("dividing by zero is an error", 9, 9, c(ONE, *lets(("a / 0", "!division by zero"), ("a / (a - 5)", "!division by zero"), ("1 / 0 + w", "!division by zero"), ("0 / a", "0"))), until=16)
t("calculated numbers are exact and shown rounded", 9, 7, c(ONE, *lets(("2 / 3", "0.67"), ("1 / 200", "0.01"), ("-1 / 200", "-0.01"), ("-1 / 300", "0"), ("1 / 3 * 3", "1"), ("1.005 + 1.005", "2.01")), ("from one | where 0.1 + 0.2 = 0.3 | select a", "a\n5"), ("from one | where 1 / 3 * 3 = 1 | select a", "a\n5")))
t("a later stage uses the exact calculated number", 9, 7, c(ONE, ("from one | let r = 1 / 3 | let s = r * 3 | let u = r * 100", "a,w,r,s,u\n5,hi,0.33,1,33.33"), ("from one | let r = 1 / 3 | where r = 0.33", "a,w,r")))
t("a calculation with a missing value is missing and no error", 9, 4, c(M, ("from people | let r = age + 1 | select name, r", "name,r\nAnn,32\nBo,\nCy,41\nDee,26"), ("from people | where age is missing | let r = age * name | let s = name - age | select r, s, name", "r,s,name\n,,Bo"), ("from people | where age is missing | let r = age / 0 | select r, name", "r,name\n,Bo"), ('from people | where age * 2 != 62 | let r = "" | select r, name', "r,name\n,Cy\n,Dee")))
t("is missing tests a calculation", 9, 4, c(M, ("from people | where age + 1 is missing | select name", "name\nBo"), ("from people | where age * 2 is not missing | select name", "name\nAnn\nCy\nDee")))
t("let on an existing name is a duplicate column", 9, 8, c(P, ("from people | let AGE = 3", "!duplicate column AGE"), ("from people | let age = zz", "!unknown column zz"), ("from people | let age = name + 1", "!duplicate column age"), ("from people | select name | let age = 1", "name,age\nAnn,1\nBo,1\nCy,1\nDee,1")))
t("let checks all names before any value", 9, 6, c(P, ("from people | let r = name + zz", "!unknown column zz"), ("from people | let r = r + 1", "!unknown column r"), ("from people | let r = yy * zz", "!unknown column yy")))
t("a value error in an earlier stage goes before a later unknown name", 9, 6, c(P, ("from people | let r = name + 1 | select zz", "!not a number: Ann"), ("from people | let r = name + 1 | select", B)))
X = table("t", "a, b", "1, x", "y, 2", "z, w")
t("value errors are found row by row and then left to right", 9, 6, c(X, ("from t | let r = a + b", "!not a number: x"), ("from t | where a != 1 | let r = b * 2 + a", "!not a number: y"), ("from t | where a != 1 | sort a desc | let r = b * 2 + a", "!not a number: w"), ("from t | where a > \"zz\" | let r = a + b", "a,b,r")))
t("names in let have any case", 9, 3, c(P, ("from people | let Twice = AGE * 2 | where TWICE > 60 | select name, twice", "name,Twice\nAnn,62\nCy,80"), ("from people | Let a = 1", B)))
# 10
J = table("jobs", "who, city, job, pay", "Ann, Rome, cook, 10", "Bo, Oslo, cook, 20", "Cy, Rome, cook, 13", "Dee, Rome, smith, 7", "Eve, Oslo, cook, 5")
t("group makes one row per combination in order of appearance", 10, 10, c(J, ("from jobs | group city, job: count() as n, average(pay) as mean", "city,job,n,mean\nRome,cook,2,11.5\nOslo,cook,2,12.5\nRome,smith,1,7"), ("from jobs | group job: sum(pay) as total, min(who) as low, max(who) as high", "job,total,low,high\ncook,48,Ann,Eve\nsmith,7,Dee,Dee")))
t("min and max use the order of numbers before texts", 10, 2, c(table("t", "g, v", "a, x", "a, 10", "a, 9", "b, B", "b, a"), ("from t | group g: min(v) as low, max(v) as high", "g,low,high\na,9,x\nb,B,a")))
t("missing is a group value and is left out of calculations", 10, 4, c(table("t", "g, v", "a, 4", ", 1", "a,", "b,", ", 2", "a, 6"), ("from t | group g: count() as n, sum(v) as s, average(v) as m, min(v) as low, max(v) as high", "g,n,s,m,low,high\na,3,10,5,4,6\n,2,3,1.5,1,2\nb,1,,,,")))
t("group shows columns as created and finds them in any case", 10, 3, c(J, ("from jobs | group CITY: sum(PAY) as Total | select total, City", "Total,city\n30,Rome\n25,Oslo"), ("from jobs | group city: Count() as n", B), ("from jobs | group city: count() AS n", B)))
t("group with two equal names is a duplicate column", 10, 8, c(J, ("from jobs | group city: count() as City", "!duplicate column City"), ("from jobs | group city: count() as n, sum(pay) as N", "!duplicate column N"), ("from jobs | group city: count() as n, sum(who) as n", "!duplicate column n"), ("from jobs | group city: count() as city, sum(zz) as s", "!unknown column zz")))
t("group sums and averages exactly", 10, 7, c(table("t", "g, v", "a, 0.004", "a, 0.004", "a, 0.004", "b, 1", "b, 2", "b, 2"), ("from t | group g: sum(v) as s, average(v) as m | let r = m * 3", "g,s,m,r\na,0.01,0,0.01\nb,5,1.67,5")))
t("group tells numbers apart by exact value", 10, 7, c(table("t", "v", "1.001", "3.50", "1.002", "3.5"), ("from t | group v: count() as n", "v,n\n1,1\n3.5,2\n1,1")))
t("group finds unknown names left to right and value errors row by row", 10, 6, c(table("t", "g, a, b", "p, 1, 2", "q, 3, x", "p, y, 4"), ("from t | group zz: sum(yy) as s", "!unknown column zz"), ("from t | group g: sum(a) as s, sum(yy) as r, sum(zz) as q", "!unknown column yy"), ("from t | group g: sum(a) as s, sum(b) as r", "!not a number: x")))
t("group of no rows has no rows but checks names", 10, 6, c(J, ("from jobs | where pay > 99 | group city: sum(who) as s", "city,s"), ("from jobs | where pay > 99 | group city: sum(zz) as s", "!unknown column zz")))
# 11
t("join adds the columns of the other table without its key", 11, 11, c(P, W, ("from people | join towns on city = town", "name,age,city,land\nAnn,31,Oslo,Norway\nBo,25,Rome,Italy\nCy,40,Oslo,Norway"), ("from people | join towns on city = town | select town", "!unknown column town")))
K = table("pets", "pet, owner", "rex, Bo", "tom, Ann", "kit, Bo")
t("join partners follow the order of the named table", 11, 11, c(P, K, ("from people | sort name desc | join pets on name = owner | select pet, name", "pet,name\nrex,Bo\nkit,Bo\ntom,Ann"), ("from pets | join people on owner = name", "pet,owner,age,city\nrex,Bo,25,Rome\ntom,Ann,31,Oslo\nkit,Bo,25,Rome")))
t("join looks names up in the order written", 11, 11, c(P, W, ("from people | join nope on zz = town", "!unknown table nope"), ("from people | join towns on zz = yy", "!unknown column zz"), ("from people | join towns on city = yy", "!unknown column yy"), ("from people | join towns on town = city", "!unknown column town"), ("from people | join towns on city", B), ("from people | join towns on city < town", B)))
t("a missing key has no partner", 11, 4, c(M, table("towns", "town, land", ", Nowhere", "Oslo, Norway", "Rome,"), ("from people | join towns on city = town", "name,age,city,land\nAnn,31,Oslo,Norway\nBo,,Rome,\nDee,25,Oslo,Norway")))
t("join compares numbers by exact value", 11, 7, c(table("a", "k, x", "3.50, p", "1.001, q", "2, r"), table("b", "m, y", "3.5, u", "1.002, v", "02, w"), ("from a | join b on k = m", "k,x,y\n3.5,p,u\n2,r,w")))
t("join that repeats a column name is a duplicate column", 11, 8, c(P, table("t", "town, AGE", "Oslo, 3"), ("from people | join t on city = town", "!duplicate column AGE"), ("from people | join people on name = name", "!duplicate column age"), ("from people | select name | join people on name = name | where age > 30", "name,age,city\nAnn,31,Oslo\nCy,40,Oslo"), ("from people | join t on city = zz", "!unknown column zz")))
t("join finds its names in any case", 11, 3, c(P, W, ("from people | where age = 40 | join TOWNS on CITY = Town | select LAND", "land\nNorway"), ("from people | join Nope on city = town", "!unknown table Nope"), ("from people | join towns ON city = town", B)))
t("join keys compare letters exactly", 11, 3, c(P, table("t", "town, land", "oslo, Norway", "Rome, Italy"), ("from people | join t on city = town | select name, land", "name,land\nBo,Italy")))
t("an unknown table in join waits for earlier value errors", 11, 6, c(P, ("from people | let r = name * 2 | join nope on a = b", "!not a number: Ann"), ("from people | where age > 99 | join nope on a = b", "!unknown table nope")))
# 12
t("first and last with by count per combination and keep the order", 12, 12, c(J, ("from jobs | last 1 by city | select who", "who\nDee\nEve"), ("from jobs | first 1 by city, job | select who", "who\nAnn\nBo\nDee"), ("from jobs | sort pay desc | first 2 by city", "who,city,job,pay\nBo,Oslo,cook,20\nCy,Rome,cook,13\nAnn,Rome,cook,10\nEve,Oslo,cook,5")))
t("missing values count together in first by", 12, 4, c(table("t", "k, g", "a,", "b, x", "c,", "d,", "e, x"), ("from t | first 1 by g", "k,g\na,\nb,x"), ("from t | last 2 by g", "k,g\nb,x\nc,\nd,\ne,x")))
t("first by tells values apart by exact number", 12, 7, c(table("t", "k, v", "a, 1.001", "b, 1.002", "c, 1.0010", "d, 2", "e, 2.0"), ("from t | first 1 by v", "k,v\na,1\nb,1\nd,2")))
t("first by checks names even when it keeps nothing", 12, 6, c(P, ("from people | first 0 by city, zz", "!unknown column zz"), ("from people | first 0 | let r = name * 2", "name,age,city,r"), ("from people | first 0 | let r = zz * 2", "!unknown column zz")))
t("first by finds names in any case", 12, 3, c(P, ("from people | first 1 by CITY, city | select name", "name\nAnn\nBo\nDee"), ("from people | first 1 BY city", B), ("from people | Last 1", B), ("from people | last 1 by Cityy", "!unknown column Cityy")))
# 13
t("texts with commas print bare before quoting exists", 9, 9, c(ONE, ('from one | let r = "x, y"', "a,w,r\n5,hi,x, y")), until=12)
t("results quote commas quotes and outer spaces only", 13, 13, c(ONE, ('from one | let r = "x, y" | let s = " z" | let u = "z " | let v = "a b" | let x = "a ""q"""', 'a,w,r,s,u,v,x\n5,hi,"x, y"," z","z ",a b,"a ""q"""'), ('from one | let r = """" | select r', 'r\n""""')))
Q = table("t", 'k, v', '"Oslo, ""old"" town", 1', '  " a"  , "12"', 'c, ""', '"plain", 12', '"x|y", " "')
t("quoted cells of input tables", 13, 13, c(Q, ("from t", 'k,v\n"Oslo, ""old"" town",1\n" a",12\nc,\nplain,12\nx|y," "'), ('from t | where k = "Oslo, ""old"" town" | select v', "v\n1"), ('from t | where k = " a" | select v', "v\n12")))
t("a quoted number cell is a text everywhere", 13, 2, c(Q, ("from t | where v = 12 | select k", "k\nplain"), ('from t | where v = "12" | select k', 'k\n" a"'), ("from t | sort v desc | select k", 'k\n" a"\nx|y\nplain\n"Oslo, ""old"" town"\nc')))
t("a quoted number cell cannot be calculated with", 13, 9, c(Q, ('from t | where k = " a" | let r = v + 1', "!not a number: 12"), ('from t | where k = " a" | group k: sum(v) as s', "!not a number: 12")))
t("a quoted empty cell is missing and a quoted space is not", 13, 4, c(Q, ("from t | where v is missing | select k", "k\nc"), ('from t | where k = "x|y" | where v is not missing | select k', "k\nx|y"), ('from t | where k = "c" | let r = v * k | select k, r', "k,r\nc,")))
t("group and first by separate a number from the same quoted text", 13, 2, c(table("t", "v", "12", '"12"', "12.0"), ("from t | group v: count() as n", "v,n\n12,2\n12,1"), ("from t | first 1 by v", "v\n12\n12")))
t("join never matches a number with a quoted number", 13, 2, c(table("a", "k, x", "7, p", '"7", q'), table("b", "m, y", '"7", u'), ("from a | join b on k = m", "k,x,y\n7,q,u")))
t("a quoted number cell is not reformatted", 13, 7, c(table("t", "a, b", '"3.50", 3.50', '"007", 007'), ("from t", "a,b\n3.50,3.5\n007,7")))
# 14
t("not binds before and which binds before or", 14, 14, c(P, ("from people | where age = 40 or age = 25 and city = \"Rome\" | select name", "name\nBo\nCy"), ("from people | where (age = 40 or age = 25) and city = \"Rome\" | select name", "name\nBo"), ("from people | where not age = 25 and city = \"Oslo\" | select name", "name\nAnn\nCy"), ("from people | where not (age = 25 and city = \"Rome\") | select name", "name\nAnn\nCy\nDee"), ("from people | where not not age = 25 | select name", "name\nBo\nDee")))
t("the right side is not worked out when the left decides", 14, 14, c(P, ("from people | where age > 0 or name * 2 > 1 | select name", "name\nAnn\nBo\nCy\nDee"), ("from people | where age > 99 and name * 2 > 1 | select name", "name"), ('from people | where age > 30 or name * 2 > 1', "!not a number: Bo"), ("from people | where name * 2 > 1 or age > 0", "!not a number: Ann")))
t("parentheses hold conditions or calculations", 14, 9, c(P, ("from people | where (age + 5) * 2 > 70 and (city = \"Oslo\") | select name", "name\nAnn\nCy"), ("from people | where ((age) > 30 and ((age - 1) < 35)) | select name", "name\nAnn"), ("from people | where not (age) = 25 | select name", "name\nAnn\nCy")))
t("not turns a comparison with a missing value into true", 14, 4, c(M, ("from people | where not age > 30 | select name", "name\nBo\nDee"), ("from people | where not age != 31 | select name", "name\nAnn\nBo"), ("from people | where age > 30 and not (city = \"Oslo\" or city is missing) | select name", "name"), ("from people | where not city is missing and not age is not missing | select name", "name\nBo")))
t("names on both sides of and and or are checked", 14, 6, c(P, ("from people | where age > 0 or zz = 1", "!unknown column zz"), ("from people | where age > 99 and (name = 1 or Yy is missing)", "!unknown column Yy"), ("from people | where name * 2 > 1 and zz = 1", "!unknown column zz")))
t("and or not in capitals are malformed", 14, 3, c(P, ("from people | where age > 3 AND age < 9", B), ("from people | where age > 3 Or age < 9", B), ("from people | where NOT age > 3", B), ("from people | where AGE > 30 and Age < 40 | select name", "name\nAnn")))
# 15
t("a saved result is a table for the queries below and prints nothing", 15, 15, c(P, ("from people | where age > 30 | save old", None), ("from old | select name", "name\nAnn\nCy")), c(P, ("from people | save old", None)), c(P, ("from old", "!unknown table old"), ("from people | save old", None)))
t("save anywhere but at the end is malformed", 15, 15, c(P, ("from people | save a | select name", B), ("from people | save", B), ("from nope | save a | save b", B), ("from people | save a b", B), ("from a", "!unknown table a")))
t("save may replace the table it reads and earlier copies stay", 15, 15, c(P, ("from people | save copy", None), ("from people | first 1 | save people", None), ("from people", "name,age,city\nAnn,31,Oslo"), ("from copy", ALL)))
t("an input table replaces the table of its name from there on", 15, 15, c(P, ("from people | select name | first 1 | save copy", None), table("people", "x", "1"), ("from people", "x\n1"), ("from people | select name", "!unknown column name"), ("from copy", "name\nAnn")))
t("a query with an error saves nothing", 15, 6, c(P, ("from people | let r = name * 2 | save extra", "!not a number: Ann"), ("from extra", "!unknown table extra"), ("from people | select zz | save people", "!unknown column zz"), ("from people", ALL)))
t("table names of save have any case", 15, 3, c(P, ("from people | first 1 | save PEOPLE", None), ("from people | select name", "name\nAnn"), table("People", "y", "2"), ("from people", "y\n2"), ("from people | Save q", B)))
t("a saved table keeps exact numbers", 15, 7, c(ONE, ("from one | let r = 1 / 3 | save s", None), ("from s | let u = r * 3 | select r, u", "r,u\n0.33,1"), ("from s | where r = 0.33 | select r", "r")))
t("a saved table keeps texts and missing values", 15, 4, c(M, ('from people | let k = "7" | select name, age, k | save s', None), ("from s | where age is missing", "name,age,k\nBo,,7"), ("from s | where k = 7 | select name", "name"), ("from s | group k: sum(age) as s", "k,s\n7,96")))
t("save keeps headings and the order of rows", 15, 5, c(P, ("from people | sort age desc | rename name as Who | select who | save s", None), ("from S", "Who\nCy\nAnn\nBo\nDee")))
# 16
t("the ampersand and the text functions", 16, 16, c(P, ('from people | first 2 | let r = name & " from " & city | let s = upper(name & city) | let u = lower(name) | let v = length(city & "!") | select r, s, u, v', "r,s,u,v\nAnn from Oslo,ANNOSLO,ann,5\nBo from Rome,BOROME,bo,5")))
t("the ampersand binds weaker than plus and stronger than comparisons", 16, 16, c(ONE, *lets(('"No. " & a + 1', "No. 6"), ("2 & 3 * 2", "26"), ("1 & 2 & 3", "123"), ("a - 1 & a", "45"), ("(1 & 2) + 1", "!not a number: 12")), ('from one | where w & 1 = "hi1" | select a', "a\n5"), ("from one | where 1 & 2 = 12 | select a", "a"), ('from one | where "12" = 1 & 2 | select a', "a\n5")))
t("numbers become the text a result would show", 16, 7, c(table("t", "p", "3.50", "007", "1.005", "-0.001"), ('from t | let r = p & "x" | let s = length(p) | let u = upper(p)', "p,r,s,u\n3.5,3.5x,3,3.5\n7,7x,1,7\n1.01,1.01x,4,1.01\n0,0x,1,0"), ('from t | first 1 | let r = length(2 / 3) | let s = 1 / 3 & "" & 1 | select r, s', "r,s\n4,")))
t("text functions of a missing value are missing", 16, 4, c(M, ('from people | let r = age & "y" | let s = length(age) | let u = upper(city) | let v = name & lower(city) | select r, s, u, v, name', "r,s,u,v,name\n31y,2,OSLO,Annoslo,Ann\n,,ROME,Borome,Bo\n40y,2,,,Cy\n25y,2,OSLO,Deeoslo,Dee"), ('from people | where length("") is missing | first 1 | select name', "name\nAnn")))
t("made texts sort as texts and lengths as numbers", 16, 5, c(table("t", "v", "9", "10", "100"), ("from t | let r = upper(v) | sort r | select r", "r\n10\n100\n9"), ("from t | let r = length(v) | sort r desc", "v,r\n100,3\n10,2\n9,1"), ("from t | let r = lower(v) | where r > 50 | select v", "v\n9\n10\n100")))
t("made texts are quoted when needed", 16, 13, c(P, ('from people | first 1 | let r = name & ", " & city | let s = name & " " | let u = upper("""x""") | select r, s, u', 'r,s,u\n"Ann, Oslo","Ann ","""X"""')))
t("text functions in calculations follow the rules for texts and signs", 16, 9, c(P, ("from people | first 1 | let r = length(name) -1 | select r", "r\n2"), ("from people | let r = upper(age) + 1", "!not a number: 31"), ("from people | let r = length(name) * lower(name)", "!not a number: ann"), ("from people | let r = upper(age) | group city: sum(r) as s", "!not a number: 31")))
t("text functions check all names first", 16, 6, c(P, ("from people | let r = upper(name * 2) & zz", "!unknown column zz"), ("from people | let r = lower(Yy) & zz", "!unknown column Yy"), ("from people | let r = upper(name * 2) & (city * 2)", "!not a number: Ann")))
t("function words in capitals are malformed", 16, 3, c(P, ("from people | let r = UPPER(name)", B), ("from people | let r = Length(name)", B), ("from people | first 1 | let r = upper(NAME) | select R", "r\nANN")))
# 17
Z = table("sales", "item, price, amount", "pen, 6, 3", "cap, 8, 0", "bag, 9, 3", "ink, , 0")
t("dividing by zero gives a missing value", 17, 17, c(Z, ("from sales | let each = price / amount", "item,price,amount,each\npen,6,3,2\ncap,8,0,\nbag,9,3,3\nink,,0,")), c(ONE, *[(f"from one | let r = {q} | select a, r", "a,r\n5,") for q in ("a / 0", "a / 0.00", "a / (a - a)", "0 / 0", "1 / 0 * 0")]))
t("a text beside a zero division is still an error", 17, 17, c(ONE, *lets(("w / 0", "!not a number: hi"), ("w / 0.00", "!not a number: hi"), ("0 / w", "!not a number: hi"), ("5 / w", "!not a number: hi"))))
t("the missing outcome of a division follows the rules for missing values", 17, 4, c(Z, ("from sales | let e = price / amount | where e != 2 | select item", "item\nbag"), ("from sales | where price / amount is missing | select item", "item\ncap\nink"), ("from sales | where not price / amount > 2 | select item", "item\npen\ncap\nink"), ('from sales | let e = price / amount | let r = e & "x" | let s = e + 1 | let u = length(e) | where e is missing | select r, s, u, item', "r,s,u,item\n,,,cap\n,,,ink"), ('from sales | let r = price / 0 * item | first 1 | select item, r', "item,r\npen,")))
t("the missing outcome of a division sorts last", 17, 4, c(Z, ("from sales | let e = price / amount | sort e | select item", "item\npen\nbag\ncap\nink"), ("from sales | let e = price / amount | sort e desc | select item", "item\nbag\npen\ncap\nink")))
t("the missing outcome of a division is left out over many rows", 17, 4, c(Z, ("from sales | let e = price / amount | let g = 1 | group g: count() as n, sum(e) as s, average(e) as m, min(e) as low", "g,n,s,m,low\n1,4,5,2.5,2"), ("from sales | let e = price / amount | group e: count() as n", "e,n\n2,1\n,2\n3,1"), ("from sales | let e = 1 / 0 | group amount: max(e) as m", "amount,m\n3,\n0,")))
# 18
t("values from the command line stand for texts and numbers", 18, 18, c(P, ("from people | where age > $limit and city = $town | select name", "name\nAnn\nCy"), ("from people | first 1 | let a = $limit + 1 | let b = $town | select a, b", "a,b\n31,Oslo"), args=["--set", "limit=30", "--set", "town=Oslo"]))
t("the value is everything after the first equals sign", 18, 18, c(ONE, *lets(("$v", "a=b = c"), ("length($v)", "7")), args=["--set", "v=a=b = c"]), c(ONE, *lets(("$v", "2")), args=["--set", "v=1", "--set", "v=2"]), c(ONE, *lets(('$v & "|"', "x|y|")), args=["--set", "v=x|y"]))
t("only a value of the number form is a number", 18, 2, *[c(ONE, ("from one | where $v < 1000 | select a", "a\n5" if number else "a"), args=["--set", "v=" + v]) for v, number in (("7", True), ("-2.50", True), (" 7", False), ('"7"', False), (".5", False), ("+3", False), ("1e2", False), ("5.", False))])
t("an unset value is an error in the order of names", 18, 18, c(P, ("from people | where age > $Limit", "!unknown value Limit"), ("from people | let r = $aa + zz", "!unknown value aa"), ("from people | let r = zz + $aa", "!unknown column zz"), ("from people | let r = $x", "name,age,city,r\nAnn,31,Oslo,1\nBo,25,Rome,1\nCy,40,Oslo,1\nDee,25,Bergen,1"), args=["--set", "x=1"]))
t("a dollar value stands only where a text may stand", 18, 18, c(P, ("from people | select $x", B), ("from $x", B), ("from people | first $x", B), ("from people | sort $x", B), ("from people | let r = -$x", B), ("from people | where age > $ x", B), args=["--set", "x=1"]))
t("wrong arguments end the program", 18, 18, bad("--set"), bad("x=1"), bad("--set", "x"), bad("--set", "=1"), bad("--set", "1x=1"), bad("--set", "a-b=1"), bad("--set", "x=1", "y=2"), bad("--set", "x=1", "--set"), bad("--get", "x=1"), bad("people"))
t("unset values are found without rows and on the side not worked out", 18, 6, c(P, ("from people | where age > 99 | where age > $aa", "!unknown value aa"), ("from people | where age > 0 or age > $aa", "!unknown value aa"), ("from people | let r = name * $aa", "!unknown value aa"), ("from people | let r = $aa | select", B), ("from people | let r = name * 2 | where age > $aa", "!not a number: Ann")))
t("value names have any case", 18, 3, c(P, ("from people | where age > $LIMIT | select name", "name\nCy"), ("from people | where age > $limit | select name", "name\nCy"), args=["--set", "Limit=30", "--set", "limiT=35"]))
t("an empty value is missing", 18, 4, c(P, ("from people | where age != $e | select name", "name"), ("from people | where $e is missing | first 1 | select name", "name\nAnn"), ("from people | first 1 | let r = name * $e | let s = $e & name | select r, s, name", "r,s,name\n,,Ann"), args=["--set", "e="]))
t("a number value is shown rounded and used exactly", 18, 7, c(ONE, *lets(("$v", "1.01"), ('$v & "x"', "1.01x"), ("$v * 1000", "1005")), args=["--set", "v=01.0050"]))
t("text values are quoted in results but not in errors", 18, 13, c(ONE, *lets(("$v", '"a ""b"", c "'), ("$v * 2", '!not a number: a "b", c ')), args=["--set", 'v=a "b", c ']))
t("a text value is not a column name and keeps its case", 18, 3, c(P, ("from people | first 1 | let r = $v | select r", "r\nAGE"), ("from people | where city = $w | select name", "name"), args=["--set", "v=AGE", "--set", "w=oslo"]))
# 19
Y = table("sales", "shop, quarter, amount", "A, Q2, 5", "B, Q1, 7", "A, Q1, 3", "A, Q2, 4", "D, , 9", "C, Q1,")
t("pivot makes a column of every value", 19, 19, c(Y, ("from sales | pivot quarter: sum(amount)", "shop,Q1,Q2\nA,3,9\nB,7,\nC,,"), ("from sales | pivot quarter: average(amount)", "shop,Q1,Q2\nA,3,4.5\nB,7,\nC,,"), ("from sales | pivot quarter: max(amount) | select shop, Q2", "shop,Q2\nA,5\nB,\nC,")))
t("pivot with count leaves cells without rows missing", 19, 19, c(Y, ("from sales | select quarter, shop | pivot quarter: count()", "shop,Q1,Q2\nA,1,2\nB,1,\nC,1,"), ("from sales | select shop, quarter | pivot shop: count()", "quarter,A,B,C,D\nQ2,2,,,\nQ1,1,1,1,\n,,,,1")))
t("pivot orders its columns by value with numbers before texts", 19, 2, c(table("t", "k, v", "a, 10", "b, x", "a, 9", "a, B", "b, -1"), ("from t | pivot v: count()", "k,-1,9,10,B,x\na,,1,1,1,\nb,1,,,,1")))
t("pivot names columns with the number as shown", 19, 7, c(table("t", "k, y, v", "a, 3.50, 1.004", "a, 3.5, 1.004", "a, 007, 2", "a, 0.125, 3"), ("from t | pivot y: sum(v)", "k,0.13,3.5,7\na,3,2.01,2")))
t("pivot columns that get the same name are a duplicate column", 19, 8, c(table("t", "k, v, n", "p, b, 1", "p, B, x"), ("from t | pivot v: sum(n)", "!duplicate column b"), ("from t | pivot v: sum(zz)", "!unknown column zz")), c(table("t", "v", "1.002", "1.001"), ("from t | pivot v: count()", "!duplicate column 1")), c(table("t", "v", "12", '"12"'), ("from t | pivot v: count()", "!duplicate column 12")), c(table("t", "shop, v", "a, Q1", "a, SHOP"), ("from t | pivot v: count()", "!duplicate column SHOP")))
t("pivot treats missing values by the general rules", 19, 4, c(table("t", "g, h, v", ", x, 1", "a, x,", ", y, 2", ", x, 3", "a, , 5", "b, , 6"), ("from t | pivot h: sum(v)", "g,x,y\n,4,2\na,,"), ("from t | pivot h: sum(v) | sort x desc | where g is missing", "g,x,y\n,4,2"), ("from t | select g, h | pivot h: count() | where y is missing", "g,x,y\na,1,")))
t("pivot finds names in any case and its columns too", 19, 3, c(Y, ("from sales | pivot QUARTER: sum(Amount) | select SHOP, q1", "shop,Q1\nA,3\nB,7\nC,"), ("from sales | pivot quarter: SUM(amount)", B), ("from sales | Pivot quarter: sum(amount)", B), ("from sales | pivot Quart: sum(zz)", "!unknown column Quart")))
t("pivot headings are quoted when needed", 19, 13, c(table("t", "k, v", 'p, "a, b"', 'p, " c"', 'p, "d ""e"""'), ("from t | pivot v: count()", 'k," c","a, b","d ""e"""\np,1,1,1')))
t("pivot finds value errors row by row among the rows that remain", 19, 6, c(table("t", "g, h, v", "a, , no", "a, y, 1", "b, x, late", "a, x, later"), ("from t | pivot h: sum(v)", "!not a number: late"), ("from t | where g = \"a\" | first 2 | pivot h: average(v)", "g,y\na,1"), ("from t | first 0 | pivot h: sum(zz)", "!unknown column zz"), ("from t | pivot yy: sum(zz)", "!unknown column yy")))
t("pivot results can be saved and calculated with exactly", 19, 7, c(table("t", "k, y, v", "a, p, 1", "a, p, 2", "a, p, 2"), ("from t | pivot y: average(v) | save s", None), ("from s | let r = p * 3", "k,p,r\na,1.67,5")))
t("pivot leaves out the missing outcomes of a division", 19, 17, c(table("t", "g, h, v, w", "a, x, 4, 0", "a, x, 6, 2", "a, y, 1, 0", "b, y, 8, 2"), ("from t | let e = v / w | select g, h, e | pivot h: sum(e)", "g,x,y\na,3,\nb,,4"), ("from t | let e = v / w | select g, e | pivot e: count()", "g,3,4\na,1,\nb,,1")))
# 20
A = table("a", "a, b", "1, 2")
D = table("d", "b, c", "3, 4")
t("append puts rows below and fills missing columns", 20, 20, c(A, D, ("from a | append d", "a,b,c\n1,2,\n,3,4"), ("from d | append a", "b,c,a\n3,4,\n2,,1")))
t("append never merges rows and takes the table itself", 20, 20, c(A, ("from a | append a | append a", "a,b\n1,2\n1,2\n1,2"), ("from a | append", B), ("from a | append a, a", B), ("from a | append a | select b", "b\n2\n2")))
t("append of an unknown table follows the order of errors", 20, 6, c(P, ("from people | append Nope | select zz", "!unknown table Nope"), ("from people | let r = name * 2 | append nope", "!not a number: Ann"), ("from people | first 0 | append nope", "!unknown table nope"), ("from people | append nope | sort", B)))
t("append matches names in any case and keeps the first heading", 20, 3, c(table("one", "Day, x", "1, p"), table("two", "X, DAY, Extra", "q, 2, r"), ("from one | append TWO", "Day,x,Extra\n1,p,\n2,q,r"), ("from two | append one | select extra, day", "Extra,DAY\nr,2\n,1"), ("from one | Append two", B)))
t("cells that append leaves open are missing values", 20, 4, c(A, D, ("from a | append d | where c is missing", "a,b,c\n1,2,"), ("from a | append d | where not a = 1 | select b", "b\n3"), ("from a | append d | sort a desc, c | let r = a + c | let g = 1 | group g: count() as n, sum(a) as s, max(c) as m, sum(r) as t", "g,n,s,m,t\n1,2,1,4,"), ("from a | append d | append d | sort c", "a,b,c\n,3,4\n,3,4\n1,2,")))
t("append uses saved and replaced tables as they are now", 20, 15, c(A, D, ("from a | append d | save a", None), ("from a | append a | select b", "b\n2\n3\n2\n3"), table("d", "b", "x"), ("from d | append a | select b, c", "b,c\nx,\n2,\n3,4")))
t("append keeps exact numbers and texts apart", 20, 7, c(table("p", "v", "1.002", '"3.50"'), table("q", "v", "1.001", "3.50"), ("from p | append q | sort v", "v\n1\n1\n3.5\n3.50"), ("from p | append q | where v < 1.002", "v\n1")))
t("append then join and last by work on the added rows", 20, 11, c(P, W, table("more", "city, name", "Paris, Eve", ", Flo"), ("from people | append more | join towns on city = town | select name, land", "name,land\nAnn,Norway\nBo,Italy\nCy,Norway\nEve,France"), ("from people | append more | last 1 by age | select name", "name\nAnn\nCy\nDee\nFlo")))

with open("tests.jsonl", "w", encoding="utf-8") as file:
    for test in TESTS:
        file.write(json.dumps(test, ensure_ascii=False) + "\n")
print(len(TESTS), sum(x["rule"] == x["since"] for x in TESTS))
