"""Writes tests.jsonl. In texts and answers `|` stands for a line end; the exit code follows from the answer's first word."""
import json, shlex
rows = []
def code(out):
    return 2 if out.startswith("usage: ") else 1 if out.startswith("line ") else 3 if out.startswith("cannot: ") else 0
def T(name, since, rule, *calls, until=None):
    row = {"name": name, "since": since}
    if until: row["until"] = until
    row["rule"] = rule
    row["calls"] = [{"args": shlex.split(a), "stdin": (t.replace("|", "\n") + "\n") if t else ""} for a, t, _ in calls]
    row["expect"] = [{"code": code(o), "out": o.replace("|", "\n")} for _, _, o in calls]
    assert len(calls) <= 12, name
    rows.append(row)
def each(command, cases):
    return [(command, t, o) for t, o in cases]

# ---- 1
T("check and titles of a good text", 1, 1, ("titles", "# Soup|- water|> Boil it.|# Cake|> Bake.", "Soup|Cake"), ("check", "# Soup|- water|> Boil it.|# Cake|> Bake.", "ok"))
T("text without recipes", 1, 1, ("titles", "", "nothing"), ("check", "", "ok"), ("titles", "|  |\t", "nothing"), ("check", "|  |\t", "ok"))
T("blanks at line ends and after marks do not count", 1, 1, ("titles", "  # Soup  |\t-  water\t|>Boil it.|#Cake\t", "Soup|Cake"), ("check", " \t# Soup|-water|  >\tBoil it.", "ok"))
T("line numbers count empty lines", 1, 1, ("check", "|# Soup||  |water", "line 5: unknown line"), ("titles", "|# Soup||  |water", "line 5: unknown line"))
T("mark alone is missing text also before the first title", 1, 1, *each("check", [("#", "line 1: missing text"), ("# Soup|-", "line 2: missing text"), ("# Soup|>  ", "line 2: missing text"), ("-", "line 1: missing text"), (" >", "line 1: missing text")]))
T("ingredient or step before the first title", 1, 1, ("check", "- water|# Soup", "line 1: no recipe yet"), ("titles", "|> Boil it.|# Soup", "line 2: no recipe yet"))
T("line without a mark is unknown", 1, 1, ("check", "Soup", "line 1: unknown line"), ("titles", "# Soup|* salt", "line 2: unknown line"))
T("check stops at the first wrong line", 1, 1, ("check", "# Soup|water|-|# Cake", "line 2: unknown line"), until=15)
T("titles reports only the first wrong line", 1, 1, ("titles", "# Soup|water|-|# Cake", "line 2: unknown line"))

# ---- 2
T("show prints tidily", 2, 2, ("show", "# Soup|-  flour :  200   g |-egg:3|- salt|>  Boil it. ", "# Soup|- flour: 200 g|- egg: 3|- salt|> Boil it."))
T("show puts ingredients before steps and an empty line between recipes", 2, 2, ("show", "# Soup|> Boil it.|- water: 2 l|> Eat.|- salt|# Cake|# Tea|> Pour.", "# Soup|- water: 2 l|- salt|> Boil it.|> Eat.||# Cake||# Tea|> Pour."))
T("show without recipes", 2, 2, ("show", "", "nothing"))
T("bad amounts", 2, 2, *each("check", [("# A|- " + x, "line 2: bad amount") for x in ["flour:", "flour: 200g", "egg: 0", "egg: 03", "egg: 3 G", "egg: 3: 4", "egg: 2 g x", "egg: g", "egg: -1", "egg: 3 g2"]]))
T("decimals and fractions are not yet amounts", 2, 2, ("check", "# A|- milk: 0.5 l", "line 2: bad amount"), ("show", "# A|- milk: 1/2 l", "line 2: bad amount"), until=3)
T("missing name comes before bad amount", 2, 2, *each("show", [("# A|- : 3", "line 2: missing name"), ("# A|-: 3 g", "line 2: missing name"), ("# A|- :", "line 2: missing name")]))
T("show reports wrong lines as in requirement 1", 2, 1, *each("show", [("# A|water", "line 2: unknown line"), ("# A||-", "line 3: missing text"), ("- salt", "line 1: no recipe yet")]))

# ---- 3
T("usage messages", 3, 3, ("", "", "usage: missing command"), ("bake", "", "usage: unknown command bake"), ("bake a b", "", "usage: unknown command bake"), ("check x", "", "usage: too many arguments"), ("titles x", "", "usage: too many arguments"), ("show a b", "", "usage: too many arguments"))
T("wrong call is reported before wrong text", 3, 3, ("", "water", "usage: missing command"), ("bake", "water", "usage: unknown command bake"), ("check x", "water", "usage: too many arguments"), ("show x", "water", "usage: too many arguments"))
T("show with an error prints nothing of its result", 3, 3, ("show", "# A|- salt|# B|- egg: 0", "line 4: bad amount"))
T("commands are written exactly", 3, 3, ("Check", "", "usage: unknown command Check"), ("SHOW", "", "usage: unknown command SHOW"))

# ---- 4
T("printing amounts", 4, 4, ("show", "# A|- a: 0.5 l|- b: 1/2 cup|- c: 1 1/2 cup|- d: 2.50|- e: 1/3|- f: 1/8|- g: 4/2|- h: 3/2|- i: 10.0|- j: 100", "# A|- a: 0.5 l|- b: 0.5 cup|- c: 1.5 cup|- d: 2.5|- e: 0.33|- f: 0.13|- g: 2|- h: 1.5|- i: 10|- j: 100"))
T("halves are rounded upwards exactly", 4, 4, ("show", "# A|- a: 1.005|- b: 2.675 g|- c: 0.135|- d: 0.995|- e: 1.994|- f: 0.145|- g: 2/3", "# A|- a: 1.01|- b: 2.68 g|- c: 0.14|- d: 1|- e: 1.99|- f: 0.15|- g: 0.67"))
T("tiny amounts are printed as 0.01", 4, 4, ("show", "# A|- a: 0.001 g|- b: 1/1000|- c: 0.005|- d: 0.0149", "# A|- a: 0.01 g|- b: 0.01|- c: 0.01|- d: 0.01"))
T("mixed numbers", 4, 4, ("show", "# A|- a: 1   1/2   cup|- b: 1 3/2|- c: 12 3/4 l", "# A|- a: 1.5 cup|- b: 2.5|- c: 12.75 l"))
T("wrong decimals", 4, 4, *each("check", [("# A|- a: " + x, "line 2: bad amount") for x in ["0.0", "0", "00.5", "01.5", ".5", "1.", "1.5l", "0.000 g", "1,5", "1.2.3"]]))
T("wrong fractions", 4, 4, *each("check", [("# A|- a: " + x, "line 2: bad amount") for x in ["0/2", "1/0", "1 / 2", "1/ 2", "01/2", "1/02", "0 1/2", "1 0.5", "1/2 1/2", "1.5/2", "1/2cup", "1/2/3"]]))
T("large amounts stay exact", 4, 4, ("show", "# A|- a: 12345678901234567890|- b: 100000000000000000000.25 g", "# A|- a: 12345678901234567890|- b: 100000000000000000000.25 g"))

# ---- 5
T("duplicate titles", 5, 5, ("check", "# Soup|# Cake|# Soup", "line 3: duplicate title"), ("titles", "# Apple Cake|- egg|# apple   cake", "line 3: duplicate title"), ("show", "# SOUP|#  soup ", "line 2: duplicate title"), ("check", "# Apple\tcake|# Apple cake", "line 2: duplicate title"), ("check", "# Applecake|# Apple cake", "ok"))
T("names are printed with single spaces", 5, 5, ("show", "# Apple   Cake|- Olive \t Oil : 2 spoon|- sea  salt", "# Apple Cake|- Olive Oil: 2 spoon|- sea salt"), ("titles", "# Apple   Cake", "Apple Cake"))
T("same ingredient several times in a recipe", 5, 5, ("show", "# A|- egg: 1|- Egg|- egg: 1", "# A|- egg: 1|- Egg|- egg: 1"), ("check", "# A|- egg|- egg", "ok"))
T("steps are not names", 5, 5, ("show", "# A|> Boil  it   Well.", "# A|> Boil  it   Well."))

# ---- 6
T("names gathers and sorts", 6, 6, ("names", "# Soup|- water: 2 l|- salt|# Cake|- egg: 3|- salt: 1 g|- water", "egg|salt|water"))
T("names compares in small letters by Unicode number", 6, 6, ("names", "# A|- Zucchini|- apple|- \u00e9clair|- Bean|- a-b|- a b|- aZb|- a_b|- 7up", "7up|a b|a-b|a_b|apple|aZb|Bean|Zucchini|\u00e9clair"))
T("names without ingredients", 6, 6, ("names", "", "nothing"), ("names", "# Soup|> Boil it.", "nothing"))
T("names spells as at the first place", 6, 5, ("names", "# A|- Olive  Oil|- SALT|# B|- olive oil: 1 l|- salt|- olive   OIL", "Olive Oil|SALT"))
T("names follows the error rules", 6, 3, ("names x", "water", "usage: too many arguments"), ("names", "# A|- salt|- egg: 0", "line 3: bad amount"))

# ---- 7
SOUPCAKE = "# Soup|- water: 2 l|- salt|- egg: 1|# Cake|- flour: 1/2 kg|- egg: 3|- water: 1 cup|- salt: 2 g"
T("buy example before grams and kilograms are joined", 7, 7, ("buy", SOUPCAKE, "egg: 4|flour: 0.5 kg|salt: 2 g|water: 1 cup|water: 2 l"), until=14)
T("buy keeps g and kg apart", 7, 7, ("buy", "# A|- flour: 1 kg|- flour: 250 g|- flour: 250 g", "flour: 500 g|flour: 1 kg"), until=14)
T("buy adds amounts with the same unit", 7, 7, ("buy", "# A|- oil: 2 spoon|- egg: 2|- oil: 1 cup|# B|- egg: 1|- oil: 3 spoon|- egg: 4 box", "egg: 3|egg: 4 box|oil: 1 cup|oil: 5 spoon"))
T("buy leaves out the bare name if there is an amount", 7, 7, ("buy", "# A|- salt|- pepper|# B|- salt: 2 spoon|- pepper", "pepper|salt: 2 spoon"))
T("buy spells all lines as at the first place", 7, 7, ("buy", "# A|- Sea  Salt|- OIL: 1 cup|# B|- sea salt: 2 spoon|- oil: 1 spoon|- SEA SALT: 1 cup", "OIL: 1 cup|OIL: 1 spoon|Sea Salt: 1 cup|Sea Salt: 2 spoon"))
T("buy adds exactly and rounds only the sum", 7, 4, ("buy", "# A|- a: 1/3 cup|- a: 1/3 cup|- a: 1/3 cup|- b: 0.004|- b: 0.004|- c: 0.1|- c: 0.2|- d: 1.004|- d: 1.004|- e: 0.001 cup", "a: 1 cup|b: 0.01|c: 0.3|d: 2.01|e: 0.01 cup"))
T("buy sorts by name, then no unit first, then units", 7, 6, ("buy", "# A|- Zest: 1 spoon|- oil: 1 spoon|- oil: 1 cup|- oil: 1|- Oil b|- oil-b|- bean", "bean|oil: 1|oil: 1 cup|oil: 1 spoon|Oil b|oil-b|Zest: 1 spoon"))
T("buy of nothing", 7, 6, ("buy", "", "nothing"), ("buy", "# A|> Wait.", "nothing"))
T("buy treats equal names as one", 7, 5, ("buy", "# A|- olive  oil: 1 cup|- Olive Oil: 1 cup|- olive\toil: 1 cup", "olive oil: 3 cup"))
T("buy takes no arguments", 7, 3, ("buy x", "water", "usage: too many arguments"), until=13)
T("buy reports a wrong text", 7, 3, ("buy", "# A|- salt|water", "line 3: unknown line"), ("buy x y", "water", "usage: too many arguments"))

# ---- 8
T("show prints serves below the title", 8, 8, ("show", "# Soup| serves :  4 |- water: 2 l|# Cake|serves:12", "# Soup|serves: 4|- water: 2 l||# Cake|serves: 12"), ("check", "# Soup|serves: 4", "ok"))
T("bad values of serves", 8, 8, *each("check", [("# A|serves:" + x, "line 2: bad value") for x in ["", " 0", " 04", " 1.5", " 1/2", " four", " 4 5", " -4", " 4 people"]]))
T("messages for a serves line in order", 8, 8, ("check", "serves: 0", "line 1: no recipe yet"), ("check", "# A|- egg|serves: 4", "line 3: too late"), ("check", "# A|> Mix.|serves: 0", "line 3: too late"), ("check", "# A|serves: 1|> Mix.|serves: 1", "line 4: too late"), ("check", "# A|serves: 1|serves: 0", "line 3: given twice"), ("check", "# A|serves: 1|# B|serves: 1", "ok"))
T("keys are written exactly", 8, 8, ("check", "# A|Serves: 4", "line 2: unknown line"), ("check", "# A|servings: 4", "line 2: unknown line"), ("check", "note: 4", "line 1: unknown line"))
T("time is not yet a key", 8, 8, ("check", "# A|time: 1 h", "line 2: unknown line"), until=9)

# ---- 9
T("scale example", 9, 9, ("scale 6", "# Soup|serves: 4|- water: 1 l|- salt|> Boil 1 l.", "# Soup|serves: 6|- water: 1.5 l|- salt|> Boil 1 l."))
T("scale uses the servings of each recipe", 9, 9, ("scale 4", "# A|serves: 2|- egg: 3|# B|serves: 8|- egg: 3|- flour: 1500 g", "# A|serves: 4|- egg: 6||# B|serves: 4|- egg: 1.5|- flour: 750 g"))
T("scale keeps units", 9, 9, ("scale 10", "# A|serves: 1|- flour: 500 g|- milk: 0.01 l", "# A|serves: 10|- flour: 5000 g|- milk: 0.1 l"))
T("scale with bad servings", 9, 9, *[("scale " + x, "# A|serves: 1", "usage: bad servings") for x in ["0", "04", "1.5", "1/2", "four", "+4", "-4"]])
T("scale without serves", 9, 9, ("scale 2", "# A|serves: 1|# Big  Cake|- egg|# C", "cannot: no serves in Big Cake"))
T("scale calculates exactly", 9, 4, ("scale 1", "# A|serves: 3|- a: 1|- b: 1/3 cup|- c: 0.01", "# A|serves: 1|- a: 0.33|- b: 0.11 cup|- c: 0.01"), ("scale 9", "# A|serves: 3|- a: 1|- b: 1/3 cup|- c: 0.01", "# A|serves: 9|- a: 3|- b: 1 cup|- c: 0.03"), ("scale 1", "# A|serves: 8|- a: 1", "# A|serves: 1|- a: 0.13"))
T("scale follows the order of errors", 9, 3, ("scale", "water", "usage: missing argument"), ("scale 1 2", "water", "usage: too many arguments"), ("scale 0 2", "water", "usage: too many arguments"), ("scale 0", "water", "usage: bad servings"), ("scale 2", "# A|- egg|water", "line 3: unknown line"), ("scale 2", "# A|serves: 1|- egg|# B", "cannot: no serves in B"))
T("scale without recipes", 9, 6, ("scale 4", "", "nothing"))

# ---- 10
T("time example", 10, 10, ("time", "# Soup|time: 90 min|# Tea|# Cake|time: 45 min", "Soup: 1 h 30 min|Cake: 45 min|total: 2 h 15 min"))
T("show prints times in hours and minutes", 10, 10, ("show", "# A|time: 120 min|# B|time: 1 h 5 min|# C|time: 1  h  90   min|# D|time: 50 h|# E|time: 59 min|# F|time: 60 min", "# A|time: 2 h||# B|time: 1 h 5 min||# C|time: 2 h 30 min||# D|time: 50 h||# E|time: 59 min||# F|time: 1 h"))
T("total of times", 10, 10, ("time", "# A|time: 20 h 30 min|# B|time: 10 h 30 min", "A: 20 h 30 min|B: 10 h 30 min|total: 31 h"), ("time", "# A|time: 5 min", "A: 5 min|total: 5 min"))
T("bad values of time", 10, 10, *each("check", [("# A|time:" + x, "line 2: bad value") for x in ["", " 90", " 0 min", " 1 h 0 min", " 0 h 5 min", " 05 min", " 5 min 1 h", " 1.5 h", " 1 H", " 1h", " 1 h 5", " 1 h 5 min 3"]]))
T("time line follows the rules for keys", 10, 8, ("check", "time: x", "line 1: no recipe yet"), ("check", "# A|- egg|time: x", "line 3: too late"), ("check", "# A|time: 1 h|time: x", "line 3: given twice"), ("check", "# A|Time: 1 h", "line 2: unknown line"), ("check", "# A| time : 1 h |serves: 2", "ok"))
T("show keeps the order of information lines", 10, 8, ("show", "# A|time: 5 min|serves: 2|# B|serves: 2|time:5 min", "# A|time: 5 min|serves: 2||# B|serves: 2|time: 5 min"))
T("scale leaves the time alone", 10, 9, ("scale 4", "# A|time: 90 min|serves: 2|- egg: 1", "# A|time: 1 h 30 min|serves: 4|- egg: 2"))
T("time is not sorted and may be empty", 10, 6, ("time", "# Zoo|time: 1 h|# Ape|time: 1 h", "Zoo: 1 h|Ape: 1 h|total: 2 h"), ("time", "# A", "nothing"), ("time", "", "nothing"))
T("time follows the error rules", 10, 3, ("time x", "water", "usage: too many arguments"), ("time", "# A|time: 1 h|# B|time: 1", "line 4: bad value"))
T("time prints titles with single spaces", 10, 5, ("time", "# Apple   Cake|time: 1 h", "Apple Cake: 1 h|total: 1 h"))

# ---- 11
T("json example", 11, 11, ("json", "# Soup|serves: 4|time: 1 h 30 min|- water: 1 1/2 l|- salt|> Boil it.", '[{"title":"Soup","serves":4,"time":90,"ingredients":[{"name":"water","amount":1.5,"unit":"l"},{"name":"salt"}],"steps":["Boil it."]}]'))
T("json key order and empty lists", 11, 11, ("json", "# A|time: 2 h|serves: 1|# B|> Go.|- egg: 2", '[{"title":"A","serves":1,"time":120,"ingredients":[],"steps":[]},{"title":"B","ingredients":[{"name":"egg","amount":2}],"steps":["Go."]}]'))
T("json without recipes", 11, 11, ("json", "", "[]"))
T("json escapes only quote, backslash and tab", 11, 11, ("json", '# Caf\u00e9 "X"|- a\\b|> Say "\u00fc/\u20ac"\tnow \\o/ <&>.', '[{"title":"Caf\u00e9 \\"X\\"","ingredients":[{"name":"a\\\\b"}],"steps":["Say \\"\u00fc/\u20ac\\"\\tnow \\\\o/ <&>."]}]'))
T("json amounts have the digits of show", 11, 4, ("json", "# A|- a: 1/8|- b: 2.50 g|- c: 4/2|- d: 0.001|- e: 1.005|- f: 100000000000000000000|- g: 1/3 cup", '[{"title":"A","ingredients":[{"name":"a","amount":0.13},{"name":"b","amount":2.5,"unit":"g"},{"name":"c","amount":2},{"name":"d","amount":0.01},{"name":"e","amount":1.01},{"name":"f","amount":100000000000000000000},{"name":"g","amount":0.33,"unit":"cup"}],"steps":[]}]'))
T("json prints names with single spaces", 11, 5, ("json", "# Apple \t Cake|- Sea   Salt", '[{"title":"Apple Cake","ingredients":[{"name":"Sea Salt"}],"steps":[]}]'))
T("json follows the error rules", 11, 3, ("json x", "water", "usage: too many arguments"), ("json", "# A|- egg: 0", "line 2: bad amount"))

# ---- 12
TWO = "# Soup|serves: 2|time: 1 h|- egg: 1|- salt|# Apple Cake|time: 5 min|- egg: 3|- flour: 2 cup"
T("only one recipe in every command so far", 12, 12, ("titles --only Soup", TWO, "Soup"), ("--only Soup buy", TWO, "egg: 1|salt"), ("names --only Soup", TWO, "egg|salt"), ("time --only Soup", TWO, "Soup: 1 h|total: 1 h"), ("show --only Soup", TWO, "# Soup|serves: 2|time: 1 h|- egg: 1|- salt"), ("json --only Soup", TWO, '[{"title":"Soup","serves":2,"time":60,"ingredients":[{"name":"egg","amount":1},{"name":"salt"}],"steps":[]}]'), ("check --only Soup", TWO, "ok"), ("scale 4 --only Soup", TWO, "# Soup|serves: 4|time: 1 h|- egg: 2|- salt"), ("scale --only Soup 4", TWO, "# Soup|serves: 4|time: 1 h|- egg: 2|- salt"))
T("title after only is a name", 12, 5, ("titles --only '  apple   CAKE '", TWO, "Apple Cake"), ("buy --only 'APPLE cake'", TWO, "egg: 3|flour: 2 cup"), ("titles --only ' Big \t Pie '", TWO, "cannot: no recipe Big Pie"))
T("only with a title that is missing in the text", 12, 12, *[(c + " --only Pie", TWO, "cannot: no recipe Pie") for c in ["check", "titles", "show", "names", "buy", "scale 2", "time", "json"]], ("json --only Pie", "", "cannot: no recipe Pie"))
T("missing title and option given twice", 12, 12, ("check --only", "water", "usage: missing title"), ("check --only ''", "", "usage: missing title"), ("check --only '  '", "", "usage: missing title"), ("--only A --only B", "", "usage: --only given twice"), ("bake --only A x --only A", "", "usage: --only given twice"), ("check --only A --only", "", "usage: missing title"), ("bake --only", "", "usage: missing title"), ("--only '' check --only B", "", "usage: missing title"))
T("rest of the call is checked without the option", 12, 12, ("--only Soup", TWO, "usage: missing command"), ("--only Soup bake", TWO, "usage: unknown command bake"), ("titles --only Soup x", TWO, "usage: too many arguments"), ("scale --only Soup", TWO, "usage: missing argument"), ("scale 0 --only Pie", TWO, "usage: bad servings"))
T("argument after only is always the title", 12, 12, ("titles --only --only", TWO, "cannot: no recipe --only"), ("titles --only --only", "# --only|# B", "--only"), ("--only titles titles", "# Titles|# B", "Titles"))
T("wrong lines of other recipes are reported with only", 12, 12, ("show --only Soup", "# Soup|# B|- egg: 0", "line 3: bad amount"), ("check --only Soup", "# Soup|# B|- egg: 0", "line 3: bad amount"), ("titles --only Pie", "# Soup|# B|- egg: 0", "line 3: bad amount"))
T("other recipes without serves do not matter with only", 12, 12, ("scale 4 --only Soup", "# Cake|- egg: 1|# Soup|serves: 2|- egg: 1", "# Soup|serves: 4|- egg: 2"), ("scale 4 --only cake", "# Cake|- egg: 1|# Soup|serves: 2|- egg: 1", "cannot: no serves in Cake"))
T("empty lists with only", 12, 6, ("time --only B", "# A|time: 1 h|- egg|# B", "nothing"), ("names --only B", "# A|- egg|# B", "nothing"), ("buy --only B", "# A|- egg|# B", "nothing"))
T("buy with only spells as in the chosen recipe", 12, 7, ("buy --only B", "# A|- EGG: 1|# B|- egg|- Egg: 2", "egg: 2"))

# ---- 13
TAGS = "# Soup|tags: quick, for   guests|- egg|# Pie|tags:cheap|# Cake|tags: For Guests ,QUICK, zesty"
T("show and json print tags", 13, 13, ("show", TAGS, "# Soup|tags: quick, for guests|- egg||# Pie|tags: cheap||# Cake|tags: For Guests, QUICK, zesty"), ("json", "# A|tags: quick,for guests|time: 5 min|serves: 1|- egg|# B", '[{"title":"A","serves":1,"time":5,"tags":["quick","for guests"],"ingredients":[{"name":"egg"}],"steps":[]},{"title":"B","ingredients":[],"steps":[]}]'))
T("tags counts recipes", 13, 13, ("tags", "# A|tags: quick, for guests|# B|tags: quick", "for guests: 1|quick: 2"))
T("tagged prints titles", 13, 13, ("tagged cheap", TAGS, "Pie"), ("tagged slow", TAGS, "nothing"))
T("bad values of tags", 13, 13, *each("check", [("# A|tags:" + x, "line 2: bad value") for x in ["", " quick,,cheap", " ,quick", " quick,", " quick, ,cheap", " ,", " quick, cheap, quick"]]))
T("tags are names", 13, 5, ("tags", TAGS, "cheap: 1|for guests: 2|quick: 2|zesty: 1"), ("tagged 'FOR  guests'", TAGS, "Soup|Cake"), ("check", "# A|tags: Quick, quick", "line 2: bad value"), ("check", "# A|tags: for guests, for   guests", "line 2: bad value"))
T("tags line follows the rules for keys", 13, 8, ("check", "tags: a,,b", "line 1: no recipe yet"), ("check", "# A|> Go.|tags: a", "line 3: too late"), ("check", "# A|tags: a|tags:", "line 3: given twice"), ("check", "# A|Tags: a", "line 2: unknown line"), ("show", "# A|tags : a |time: 1 h|serves: 1", "# A|tags: a|time: 1 h|serves: 1"))
T("tags is sorted and tagged is not", 13, 6, ("tags", "# Zoo|tags: b, a_b, C, aZb|# Ape|tags: a b, B", "a b: 1|a_b: 1|aZb: 1|b: 2|C: 1"), ("tagged b", "# Zoo|tags: b|# Ape|tags: b", "Zoo|Ape"))
T("tags and tagged with empty lists", 13, 6, ("tags", "# A", "nothing"), ("tags", "", "nothing"), ("tagged a", "", "nothing"))
T("tags and tagged follow the error rules", 13, 3, ("tags x", "water", "usage: too many arguments"), ("tagged", "water", "usage: missing argument"), ("tagged for guests", "water", "usage: too many arguments"), ("tagged a", "# A|tags: a|water", "line 3: unknown line"), ("tags", "# A|tags: a|water", "line 3: unknown line"))
T("tags and tagged with only", 13, 12, ("tags --only soup", TAGS, "for guests: 1|quick: 1"), ("--only Cake tagged quick", TAGS, "Cake"), ("tagged --only Pie quick", TAGS, "nothing"), ("tags --only Tart", TAGS, "cannot: no recipe Tart"), ("tagged quick --only Tart", TAGS, "cannot: no recipe Tart"), ("tags --only Cake", TAGS, "For Guests: 1|QUICK: 1|zesty: 1"))
T("scale prints tags", 13, 9, ("scale 2", "# A|tags: b,a|serves: 1|- egg: 1", "# A|tags: b, a|serves: 2|- egg: 2"))

# ---- 14
OPT = "# A|serves: 2|- parsley: 5 g ?|- pepper?|- egg: 3?|- salt"
T("optional ingredients in show and scale", 14, 14, ("show", OPT, "# A|serves: 2|- parsley: 5 g ?|- pepper ?|- egg: 3 ?|- salt"), ("scale 4", OPT, "# A|serves: 4|- parsley: 10 g ?|- pepper ?|- egg: 6 ?|- salt"))
T("optional ingredients in json", 14, 14, ("json", OPT, '[{"title":"A","serves":2,"ingredients":[{"name":"parsley","amount":5,"unit":"g","optional":true},{"name":"pepper","optional":true},{"name":"egg","amount":3,"optional":true},{"name":"salt"}],"steps":[]}]'))
T("names lists optional ingredients", 14, 14, ("names", OPT, "egg|parsley|pepper|salt"))
T("buy with and without optional ingredients", 14, 14, ("buy", OPT, "salt"), ("buy --all", OPT, "egg: 3|parsley: 5 g|pepper|salt"), ("buy", "# A|- egg: 1|- egg: 2 ?|- oil|- oil: 1 cup ?", "egg: 1|oil"), ("buy --all", "# A|- egg: 1|- egg: 2 ?|- oil|- oil: 1 cup ?", "egg: 3|oil: 1 cup"))
T("faults of optional ingredients", 14, 14, ("check", "# A|- ?", "line 2: missing name"), ("check", "# A|- : 3 ?", "line 2: missing name"), ("check", "# A|- egg: ?", "line 2: bad amount"), ("check", "# A|- egg: 0 ?", "line 2: bad amount"), ("check", "# A|- egg: 3 ? g", "line 2: bad amount"))
T("arguments of buy", 14, 14, ("buy x", "water", "usage: bad argument"), ("buy --ALL", "", "usage: bad argument"), ("buy --all --all", "", "usage: too many arguments"), ("buy --all", "water", "line 1: unknown line"))
T("optional lines do not decide the spelling in buy", 14, 7, ("buy", "# A|- EGG: 1 ?|- egg: 2", "egg: 2"), ("buy --all", "# A|- EGG: 1 ?|- egg: 2", "EGG: 3"))
T("buy with only optional ingredients", 14, 6, ("buy", "# A|- egg ?", "nothing"), ("buy --all", "# A", "nothing"))
T("buy --all with only", 14, 12, ("buy --all --only B", "# A|- egg: 1|# B|- egg: 2 ?", "egg: 2"), ("buy --only B --all", "# A|- egg: 1|# B|- egg: 2 ?", "egg: 2"), ("buy --only B", "# A|- egg: 1|# B|- egg: 2 ?", "nothing"), ("buy --only --all", "# A|- egg: 1", "cannot: no recipe --all"), ("buy x --only Z", "# A", "usage: bad argument"))

# ---- 15
T("buy example with grams and kilograms", 15, 15, ("buy", "# Bread|- flour: 1 kg|- flour: 250 g|- milk: 1/4 l|- oil: 2 spoon", "flour: 1.25 kg|milk: 250 ml|oil: 2 spoon"))
T("size of the sum decides the unit", 15, 15, ("buy", "# A|- a: 1500 g|- b: 0.5 l|- c: 600 g|- c: 400 g|- d: 999 ml|- e: 0.2 kg|- e: 0.3 kg|- f: 2000 ml|- g: 0.0005 kg", "a: 1.5 kg|b: 500 ml|c: 1 kg|d: 999 ml|e: 500 g|f: 2 l|g: 0.5 g"))
T("first buy example with joined units", 15, 15, ("buy", SOUPCAKE, "egg: 4|flour: 500 g|salt: 2 g|water: 1 cup|water: 2 l"))
T("other units stay apart", 15, 15, ("buy", "# A|- a: 1 mg|- a: 1 g|- a: 1 ml|- a: 1 cl|- a: 1", "a: 1|a: 1 cl|a: 1 g|a: 1 mg|a: 1 ml"))
T("exact sum decides the unit before rounding", 15, 4, ("buy", "# A|- a: 999.999 g|- b: 999.5 ml|- b: 0.499 ml|- c: 1/3 kg|- c: 2/3 kg|- d: 0.000001 kg|- e: 1005 g", "a: 1000 g|b: 1000 ml|c: 1 kg|d: 0.01 g|e: 1.01 kg"))
T("lines are sorted by the printed unit", 15, 6, ("buy", "# A|- a: 1 jar|- a: 1500 g|- b: 1 jar|- b: 0.5 kg|- c: 1 m|- c: 0.5 l|- d: 1 m|- d: 2000 ml", "a: 1 jar|a: 1.5 kg|b: 500 g|b: 1 jar|c: 1 m|c: 500 ml|d: 2 l|d: 1 m"))
T("show, scale and json keep the units", 15, 15, ("show", "# A|serves: 1|- a: 1500 g|- b: 0.5 l", "# A|serves: 1|- a: 1500 g|- b: 0.5 l"), ("scale 2", "# A|serves: 1|- a: 1500 g|- b: 0.25 l", "# A|serves: 2|- a: 3000 g|- b: 0.5 l"), ("json", "# A|- a: 1500 g", '[{"title":"A","ingredients":[{"name":"a","amount":1500,"unit":"g"}],"steps":[]}]'))
T("buy --all joins units too", 15, 15, ("buy --all", "# A|- a: 900 g|- a: 0.2 kg ?", "a: 1.1 kg"), ("buy", "# A|- a: 900 g|- a: 0.2 kg ?", "a: 900 g"))

# ---- 16
T("check prints every wrong line once", 16, 16, ("check", "# A|- egg: 0|- salt|> Go.|water|-|- : 0", "line 2: bad amount|line 5: unknown line|line 6: missing text|line 7: missing name"), ("check", "# A|- egg", "ok"), ("check", "", "ok"))
T("wrong title line starts a recipe", 16, 16, ("check", "#|- egg|> Go.", "line 1: missing text"), ("check", "# A|serves: 1|- egg|#|serves: 2|- egg", "line 4: missing text"), ("check", "# A|serves: 1|# a|serves: 2|serves: 3", "line 3: duplicate title|line 5: given twice"), ("check", "- egg|#|- egg: 0|# A|# A", "line 1: no recipe yet|line 2: missing text|line 3: bad amount|line 5: duplicate title"))
T("wrong ingredient or step makes information too late", 16, 16, ("check", "# A|- egg: 0|serves: 1", "line 2: bad amount|line 3: too late"), ("check", "# A|>|time: x", "line 2: missing text|line 3: too late"), ("check", "# A|water|serves: 1", "line 2: unknown line"))
T("key with a bad value has been given", 16, 16, ("check", "# A|serves: 0|serves: 1|time:|time: 1 h|tags: a,a|tags: a|# B|serves: 1", "line 2: bad value|line 3: given twice|line 4: bad value|line 5: given twice|line 6: bad value|line 7: given twice"))
T("other commands report only the first wrong line", 16, 16, *[(c, "# A|serves: 1|- egg: 0|water|-", "line 3: bad amount") for c in ["titles", "show", "names", "buy", "buy --all", "scale 2", "time", "json", "tags", "tagged a"]])
T("check with only prints all wrong lines of the text", 16, 12, ("check --only B", "# A|- egg: 0|# B|water", "line 2: bad amount|line 4: unknown line"), ("check --only Z", "# A|- egg: 0|# B|water", "line 2: bad amount|line 4: unknown line"), ("check --only Z", "# A", "cannot: no recipe Z"))

# ---- 17
PIZZA = "# Pizza|serves: 2|- @Dough: 3|- cheese: 1 piece|# Dough|serves: 2|- flour: 2 cup|- @Starter: 1|# Starter|serves: 4|- flour: 2 cup|- honey: 1 spoon"
T("recipe as an ingredient in show, scale and json", 17, 17, ("show", "# Pizza|serves: 2|- @ Dough : 2|- salt|# Dough|serves: 4", "# Pizza|serves: 2|- @Dough: 2|- salt||# Dough|serves: 4"), ("scale 5", "# Pizza|serves: 2|- @Dough: 1|# Dough|serves: 4|- egg: 4", "# Pizza|serves: 5|- @Dough: 2.5||# Dough|serves: 5|- egg: 5"), ("json", "# Pizza|- @Dough: 2|# Dough|serves: 4", '[{"title":"Pizza","ingredients":[{"recipe":"Dough","amount":2}],"steps":[]},{"title":"Dough","serves":4,"ingredients":[],"steps":[]}]'))
T("buy replaces recipes at any depth", 17, 17, ("buy", PIZZA, "cheese: 1 piece|flour: 8.25 cup|honey: 1.63 spoon"))
T("buy with only still brings the ingredients of used recipes", 17, 12, ("buy --only Pizza", PIZZA, "cheese: 1 piece|flour: 3.75 cup|honey: 0.38 spoon"), ("names --only Pizza", PIZZA, "cheese|flour|honey"), ("titles --only Pizza", PIZZA, "Pizza"), ("buy --only Starter", PIZZA, "flour: 2 cup|honey: 1 spoon"))
T("names replaces recipes", 17, 17, ("names", PIZZA, "cheese|flour|honey"))
OPTDOUGH = "# Pizza|- @Dough: 2 ?|- cheese|# Dough|serves: 2|- flour: 2 cup|- seeds?"
T("optional recipe brings only optional ingredients", 17, 17, ("buy --only Pizza", OPTDOUGH, "cheese"), ("buy --all --only Pizza", OPTDOUGH, "cheese|flour: 2 cup|seeds"), ("buy", OPTDOUGH, "cheese|flour: 2 cup"), ("buy --all", OPTDOUGH, "cheese|flour: 4 cup|seeds"), ("names --only Pizza", OPTDOUGH, "cheese|flour|seeds"))
T("optional mark on a recipe line", 17, 14, ("show", "# A|- @B: 1/2?|# B|serves: 1", "# A|- @B: 0.5 ?||# B|serves: 1"), ("json", "# A|- @B: 2 ?|# B|serves: 1", '[{"title":"A","ingredients":[{"recipe":"B","amount":2,"optional":true}],"steps":[]},{"title":"B","serves":1,"ingredients":[],"steps":[]}]'), ("check", "# A|- @B ?|# B|serves: 1", "line 2: bad amount"))
T("faults of a recipe line", 17, 17, *each("check", [("# A|- @: 2", "line 2: missing name"), ("# A|- @ : x", "line 2: missing name"), ("# A|- @B|# B|serves: 1", "line 2: bad amount"), ("# A|- @B:|# B|serves: 1", "line 2: bad amount"), ("# A|- @B: 2 g|# B|serves: 1", "line 2: bad amount"), ("# A|- @C: 0", "line 2: bad amount"), ("# A|- @C: 2", "line 2: unknown recipe"), ("# A|- @B: 2|# B", "line 2: no serves"), ("# A|- @A: 2", "line 2: no serves"), ("# A|serves: 1|- @A: 2", "line 3: circular recipe")]))
CIRCLE = "# P|- @A: 1|# A|serves: 1|- @B: 1|# B|serves: 1|- egg|- @A: 1 ?"
T("every line on a circle is wrong but not lines leading to it", 17, 17, ("check", CIRCLE, "line 5: circular recipe|line 9: circular recipe"), ("show", CIRCLE, "line 5: circular recipe"), ("check", "# A|serves: 1|- @B: 1|- @C: 1|# B|serves: 1|- @C: 1|# C|serves: 1", "ok"))
T("faults that need the whole text are reported in the order of lines", 17, 16, ("check", "# A|- @X: 1|- egg: 0|- @B: 1|# B|water", "line 2: unknown recipe|line 3: bad amount|line 4: no serves|line 6: unknown line"), ("buy", "# A|- @X: 1|- egg: 0|# B|water", "line 2: unknown recipe"), ("titles", "# A|- egg: 0|- @X: 1", "line 2: bad amount"))
T("what a wrong line says is not used by recipe lines", 17, 16, ("check", "# A|- @B: 1|# B|serves: 0", "line 2: no serves|line 4: bad value"), ("check", "# A|serves: 1|- @B: 0|# B|serves: 1|- @A: 1", "line 3: bad amount"), ("check", "# B|# b|serves: 2|# A|- @B: 1", "line 2: duplicate title|line 5: no serves"), ("check", "# A|- @X: 1|serves: 2", "line 2: unknown recipe|line 3: too late"))
T("title of a used recipe is a name", 17, 5, ("show", "# A|- @ big   DOUGH: 1|# Big Dough|serves: 1", "# A|- @big DOUGH: 1||# Big Dough|serves: 1"), ("buy", "# A|- @BIG  dough: 1|# Big Dough|serves: 1|- egg: 1", "egg: 2"), ("json", "# A|- @BIG  dough: 1|# Big Dough|serves: 1", '[{"title":"A","ingredients":[{"recipe":"BIG dough","amount":1}],"steps":[]},{"title":"Big Dough","serves":1,"ingredients":[],"steps":[]}]'))
T("spelling follows the place in the text also through used recipes", 17, 7, ("buy --only Pizza", "# Dough|serves: 1|- FLOUR: 1 cup|# Pizza|- flour: 1 cup|- @Dough: 1", "FLOUR: 2 cup"), ("buy", "# Pizza|- @Dough: 1|- flour: 1 cup|# Dough|serves: 1|- FLOUR: 1 cup", "flour: 3 cup"), ("names", "# Pizza|- @Dough: 1|- flour: 1 cup|# Dough|serves: 1|- FLOUR: 1 cup", "flour"))
T("used recipes are calculated exactly", 17, 4, ("buy --only A", "# A|- @B: 1|- @B: 1|- @B: 1|# B|serves: 3|- egg: 1|- oil: 1/7 cup", "egg: 1|oil: 0.14 cup"), ("buy --only A", "# A|- @B: 1/3|# B|serves: 1|- egg: 3", "egg: 1"), ("show --only A", "# A|- @B: 1/3|- @B: 0.001|# B|serves: 1", "# A|- @B: 0.33|- @B: 0.01"))
T("grams are joined through used recipes", 17, 15, ("buy --only A", "# A|- @B: 3|- flour: 100 g|# B|serves: 1|- flour: 0.3 kg|- milk: 400 ml", "flour: 1 kg|milk: 1.2 l"))
T("recipe line with nothing in it", 17, 6, ("buy", "# A|- @B: 1|# B|serves: 1", "nothing"), ("names", "# A|- @B: 1|# B|serves: 1", "nothing"))
T("used recipe does not change the times", 17, 10, ("time", "# A|time: 1 h|- @B: 1|# B|serves: 1|time: 30 min", "A: 1 h|B: 30 min|total: 1 h 30 min"))

# ---- 18
T("home mark is not yet known", 1, 1, ("check", "+ salt", "line 1: unknown line"), until=17)
HOME = "+ flour: 1 kg|+ salt|# Bread|- flour: 1.5 kg|- salt: 5 g|- yeast|- egg: 2"
T("buy takes away what is at home", 18, 18, ("buy", HOME, "egg: 2|flour: 500 g|yeast"), ("buy", "+ a: 1 cup|+ b: 3|+ c: 2|# A|- a: 1 cup|- b: 2|- c: 5|- a: 1 spoon", "a: 1 spoon|c: 3"))
T("needed without an amount and at home", 18, 18, ("buy", "+ salt: 1 g|+ oil|# A|- salt|- oil|- egg", "egg"), ("buy", "+ salt: 5 g|# A|- salt|- salt: 5 g", "nothing"), ("buy", "+ salt: 1 cup|# A|- salt|- salt: 5 g", "salt: 5 g"), ("buy", "+ oil|+ oil: 1 cup|# A|- oil: 9 cup|- oil: 2 l", "nothing"))
T("stock gathers what is at home", 18, 18, ("stock", "+ oil: 1 cup|+ salt|+ egg: 2|+ oil: 2 cup|+ salt: 5 g|# A|- milk", "egg: 2|oil: 3 cup|salt"))
T("faults of lines at home", 18, 18, *each("check", [("+", "line 1: missing text"), ("# A|+", "line 2: missing text"), ("# A|+ : 0", "line 2: too late"), ("+ : 0", "line 1: missing name"), ("+ egg: 0", "line 1: bad amount"), ("+ egg: 3 ?", "line 1: bad amount"), ("+ egg: 200g", "line 1: bad amount"), ("#|+ egg", "line 1: missing text|line 2: too late"), ("+ egg|# A|- egg", "ok")]))
T("question mark and at sign have no meaning at home", 18, 18, ("stock", "+ pepper?|+ @Dough: 2", "@Dough: 2|pepper?"))
T("lines at home are not printed elsewhere", 18, 18, ("show", HOME, "# Bread|- flour: 1.5 kg|- salt: 5 g|- yeast|- egg: 2"), ("json", "+ salt|# A", '[{"title":"A","ingredients":[],"steps":[]}]'), ("json", "+ salt", "[]"), ("show", "+ salt", "nothing"), ("titles", "+ salt", "nothing"), ("names", "+ salt|# A|- egg", "egg"))
T("lines at home are read with decimals and fractions", 18, 4, ("stock", "+ a: 1/3 cup|+ a: 2/3 cup|+ b: 1 1/2|+ c: 0.001 cup|+ d: 1/8", "a: 1 cup|b: 1.5|c: 0.01 cup|d: 0.13"), ("buy", "+ a: 1/3 cup|+ b: 0.999 cup|# A|- a: 2/3 cup|- b: 1 cup", "a: 0.33 cup|b: 0.01 cup"), ("check", "+ a: 0.0", "line 1: bad amount"))
T("names at home", 18, 5, ("buy", "+ OLIVE   oil: 1 cup|# A|- olive oil: 3 cup", "olive oil: 2 cup"), ("stock", "+ Olive   Oil: 1 cup|+ olive oil: 3 cup|+ olive OIL: 1|# A|- OLIVE OIL", "Olive Oil: 1|Olive Oil: 4 cup"))
T("stock is sorted and may be empty", 18, 6, ("stock", "+ Zest|+ a: 1 jar|+ a: 1500 g|+ a: 2|+ Bean|+ a-b|+ a b", "a: 2|a: 1 jar|a: 1.5 kg|a b|a-b|Bean|Zest"), ("stock", "# A|- egg", "nothing"), ("stock", "", "nothing"), ("buy", "+ egg|# A|- egg: 2", "nothing"))
T("grams and kilograms at home", 18, 15, ("stock", "+ a: 600 g|+ a: 0.6 kg|+ b: 0.5 l", "a: 1.2 kg|b: 500 ml"), ("buy", "+ a: 600 g|+ b: 1 l|+ c: 500 g|# A|- a: 1.5 kg|- b: 2500 ml|- c: 1/2 kg", "a: 900 g|b: 1.5 l"))
T("stock follows the error rules", 18, 3, ("stock x", "water", "usage: too many arguments"), ("stock", "+ egg|# A|- egg: 0", "line 3: bad amount"))
T("missing recipe with stock", 18, 12, ("stock --only Z", "+ egg|# A", "cannot: no recipe Z"))
T("buy of one recipe takes away what is at home", 18, 12, ("buy --only B", "+ egg: 1|# A|- egg: 5|# B|- egg: 3", "egg: 2"))
T("optional ingredients and what is at home", 18, 14, ("buy --all", "+ egg: 2|# A|- egg: 1|- egg: 3 ?", "egg: 2"), ("buy", "+ egg: 2|# A|- egg: 1|- egg: 3 ?", "nothing"))
T("key before the first title but after lines at home", 18, 8, ("check", "+ egg|serves: 1", "line 2: no recipe yet"), ("check", "+ egg|- egg", "line 2: no recipe yet"))
T("check prints all wrong lines at home, stock the first", 18, 16, ("check", "+ egg: 0|+|# A|+ egg", "line 1: bad amount|line 2: missing text|line 4: too late"), ("stock", "+ egg: 0|+|# A|+ egg", "line 1: bad amount"), ("check", "# A|+ egg|serves: 1", "line 2: too late"))
T("what is at home is taken away from used recipes", 18, 17, ("buy --only A", "+ flour: 1 cup|# A|- @B: 2|# B|serves: 1|- flour: 2 cup", "flour: 3 cup"))

# ---- 19
WEEK = "# Soup|serves: 4|- water: 2 l|- salt|# Apple cake|serves: 6|- flour: 300 g|- egg: 2|- nuts ?|# Tea|- herbs"
T("plan of two recipes", 19, 19, ("plan Soup=4 'Apple cake=12'", WEEK, "egg: 4|flour: 600 g|salt|water: 2 l"), ("plan Soup=2", WEEK, "salt|water: 1 l"))
T("plan adds the servings of a repeated recipe", 19, 19, ("plan 'Apple cake=3' 'Apple cake=6'", WEEK, "egg: 3|flour: 450 g"))
T("plan splits at the last equals sign", 19, 19, ("plan a=b=4", "# a=b|serves: 2|- egg: 1|# a|serves: 1|- oil", "egg: 2"), ("plan =4=4", "# =4|serves: 2|- egg: 1", "egg: 2"))
T("wrong arguments of plan", 19, 19, *[("plan " + a, "water", "usage: " + o) for a, o in [("Soup", "bad argument"), ("=4", "bad argument"), ("'  =4'", "bad argument"), ("--all", "bad argument"), ("Soup=", "bad servings"), ("Soup=0", "bad servings"), ("Soup=04", "bad servings"), ("'Soup= 4'", "bad servings"), ("'Soup=4 '", "bad servings"), ("Soup=1.5", "bad servings"), ("Soup=x Tea", "bad servings"), ("Tea Soup=x", "bad argument")]])
T("plan with recipes it cannot use", 19, 19, ("plan Soup=1 Pie=2 Tea=1", WEEK, "cannot: no recipe Pie"), ("plan tea=1 Pie=2", WEEK, "cannot: no serves in Tea"), ("plan ' Big   pie =2'", WEEK, "cannot: no recipe Big pie"))
T("plan follows the order of errors", 19, 3, ("plan", "water", "usage: missing argument"), ("plan Pie=1 Soup=0", "water", "usage: bad servings"), ("plan Pie=1", "# A|water", "line 2: unknown line"), ("plan Pie=1 x", "# A", "usage: bad argument"))
T("plan with used recipes", 19, 17, ("plan Pizza=4", PIZZA, "cheese: 2 piece|flour: 7.5 cup|honey: 0.75 spoon"), ("plan Pizza=2 Dough=2", PIZZA, "cheese: 1 piece|flour: 6.25 cup|honey: 0.63 spoon"), ("plan Starter=2", PIZZA, "flour: 1 cup|honey: 0.5 spoon"))
T("plan takes away what is at home once", 19, 18, ("plan A=2 B=2", "+ egg: 3|+ salt|# A|serves: 1|- egg: 1|- salt: 1 g|# B|serves: 1|- egg: 2|- oil", "egg: 3|oil"))
T("titles in plan are names", 19, 5, ("plan 'APPLE   cake=6' ' apple cake =6'", WEEK, "egg: 4|flour: 600 g"))
T("plan spells by the place in the text", 19, 7, ("plan C=1 B=1", "# A|serves: 1|- EGG: 1|# B|serves: 1|- Egg|# C|serves: 1|- egg: 1", "Egg: 1"), ("plan C=1", "# A|serves: 1|- EGG: 1|# C|serves: 1|- egg: 1", "egg: 1"))
T("plan calculates exactly", 19, 4, ("plan A=1 B=1", "# A|serves: 3|- egg: 1|- oil: 0.01 cup|# B|serves: 3|- egg: 2", "egg: 1|oil: 0.01 cup"), ("plan A=1", "# A|serves: 8|- egg: 1", "egg: 0.13"))
T("plan is sorted and may be empty", 19, 6, ("plan A=1", "# A|serves: 1|- b: 1 spoon|- b: 1 cup|- C|- b: 1|- a", "a|b: 1|b: 1 cup|b: 1 spoon|C"), ("plan A=1", "# A|serves: 1", "nothing"), ("plan A=1", "# A|serves: 1|- egg ?", "nothing"))
T("plan joins grams and kilograms", 19, 15, ("plan A=2 B=1", "# A|serves: 1|- a: 400 g|- b: 0.2 l|# B|serves: 1|- a: 0.2 kg", "a: 1 kg|b: 400 ml"))
T("plan reports only the first wrong line", 19, 16, ("plan A=1", "# A|water|- egg: 0", "line 2: unknown line"))
T("missing recipe of only comes first in plan", 19, 12, ("plan Pie=2 --only Z", WEEK, "cannot: no recipe Z"), ("--only Soup plan", WEEK, "usage: missing argument"), ("plan Soup=2 --only", WEEK, "usage: missing title"))

# ---- 20
T("braces are not yet special", 2, 2, ("show", "# A|- egg: 2|> Mix {egg} {x}.", "# A|- egg: 2|> Mix {egg} {x}."), until=19)
BREAD = "# Bread|serves: 2|- flour: 500 g|- salt|> Mix {flour} and {salt}."
T("amounts in steps in show, scale and json", 20, 20, ("show", BREAD, "# Bread|serves: 2|- flour: 500 g|- salt|> Mix 500 g flour and salt."), ("scale 4", BREAD, "# Bread|serves: 4|- flour: 1000 g|- salt|> Mix 1000 g flour and salt."), ("json", BREAD, '[{"title":"Bread","serves":2,"ingredients":[{"name":"flour","amount":500,"unit":"g"},{"name":"salt"}],"steps":["Mix 500 g flour and salt."]}]'))
T("first ingredient line counts and may stand below", 20, 20, ("show", "# A|> Beat {egg}, {oil}.|- egg: 2|- egg: 5|- oil|- oil: 1 cup", "# A|- egg: 2|- egg: 5|- oil|- oil: 1 cup|> Beat 2 egg, oil."))
T("single braces are ordinary characters", 20, 20, ("show", "# A|- egg: 2|> a } b {egg}} {egg", "# A|- egg: 2|> a } b 2 egg} {egg"), ("check", "# A|> } {", "ok"))
T("unknown ingredients in steps", 20, 20, ("check", "# A|- egg|> Mix {oil}.", "line 3: unknown ingredient"), ("check", "# A|- egg|> Mix {}.", "line 3: unknown ingredient"), ("check", "# A|- egg|> Mix {a {egg}.", "line 3: unknown ingredient"), ("check", "# A|- egg|# B|> Mix {egg}.", "line 4: unknown ingredient"), ("show", "# A|- egg|> Mix {egg} {oil} {x}.", "line 3: unknown ingredient"), ("check", "+ egg|# A|> Mix {egg}.", "line 3: unknown ingredient"))
T("used recipe in a step", 20, 17, ("show --only Pizza", "# Pizza|- @Dough: 2|> Roll {Dough}.|# Dough|serves: 1|- egg", "# Pizza|- @Dough: 2|> Roll 2 Dough."), ("check", "# Pizza|- @Dough: 2|> Roll {egg}.|# Dough|serves: 1|- egg", "line 3: unknown ingredient"), ("scale 3 --only Pizza", "# Pizza|serves: 2|- @Dough: 1|> Roll {dough}.|# Dough|serves: 1", "# Pizza|serves: 3|- @Dough: 1.5|> Roll 1.5 Dough."))
T("names in braces", 20, 5, ("show", "# A|- Olive   Oil: 1 cup|> Add { olive  OIL }.", "# A|- Olive Oil: 1 cup|> Add 1 cup Olive Oil."))
T("numbers in steps", 20, 4, ("show", "# A|- a: 1/3 cup|- b: 0.001|- c: 1.005 g|> {a}, {b}, {c}", "# A|- a: 0.33 cup|- b: 0.01|- c: 1.01 g|> 0.33 cup a, 0.01 b, 1.01 g c"), ("scale 3", "# A|serves: 1|- a: 1/3 cup|> {a}", "# A|serves: 3|- a: 1 cup|> 1 cup a"))
T("optional ingredient in a step", 20, 14, ("show", "# A|- pepper: 5 g ?|- dill?|> Add {pepper} and {dill}.", "# A|- pepper: 5 g ?|- dill ?|> Add 5 g pepper and dill."))
T("json escapes names in steps", 20, 11, ("json", '# A|- "x": 2|> Add {"X"}.', '[{"title":"A","ingredients":[{"name":"\\"x\\"","amount":2}],"steps":["Add 2 \\"x\\"."]}]'))
T("check reports unknown ingredients in the order of lines", 20, 16, ("check", "# A|> {x} {y}|- egg: 0|> {egg}|> Go.|- @Z: 1|water", "line 2: unknown ingredient|line 3: bad amount|line 4: unknown ingredient|line 6: unknown recipe|line 7: unknown line"), ("titles", "# A|> {x}|- egg: 0", "line 2: unknown ingredient"), ("check", "# A|> {x}|serves: 1", "line 2: unknown ingredient|line 3: too late"), ("check", "#|- egg|> {egg}", "line 1: missing text"))
T("steps of other recipes are checked with only", 20, 12, ("titles --only A", "# A|# B|> {x}", "line 3: unknown ingredient"), ("show --only A", "# A|- egg: 1|> {egg}|# B|- egg: 2|> {egg}", "# A|- egg: 1|> 1 egg"))

# Tests of a requirement's own rule are joined, so that most tests check older rules on newer things.
joined = []
for row in rows:
    same = next((j for j in joined if row["rule"] == row["since"] == j["rule"] == j["since"] and row.get("until") == j.get("until")
                 and len(j["calls"]) + len(row["calls"]) <= 12 and j["parts"] < 3), None)
    if same:
        same["name"] += "; " + row["name"]; same["calls"] += row["calls"]; same["expect"] += row["expect"]; same["parts"] += 1
    else:
        joined.append(row | {"parts": 1})
rows = [{k: v for k, v in j.items() if k != "parts"} for j in joined]

with open("tests.jsonl", "w", encoding="utf-8") as file:
    for row in rows: file.write(json.dumps(row, ensure_ascii=False) + "\n")
print(len(rows), sum(r["rule"] == r["since"] for r in rows))
