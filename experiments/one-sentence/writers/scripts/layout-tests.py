"""Writes tests.jsonl; every expected answer is written by hand, helpers only repeat characters and frame boxes."""
import json
T = []
def t(name, since, rule, *calls, until=None):
    row = {"name": name, "since": since}
    if until: row["until"] = until
    row |= {"rule": rule, "calls": [{"args": a, "stdin": i} for a, i, c, o in calls],
            "expect": [{"code": c, "out": o} for a, i, c, o in calls]}
    T.append(row)
def L(*lines): return "\n".join(lines)
def r(width, text, out, code=0, command="render"):
    text = text if text == "" or text.endswith("\n") else text + "\n"
    return ([command] + (["--width", str(width)] if width else []), text, code, out)
def e(text, out, width=None): return r(width, text, out, 1)
def a(args, out, text="hello\n"): return (args.split(), text, 2, out)
def o(width, text, out, code=0): return r(width, text, out, code, "outline")
def box(width, *lines, top=None):
    assert all(len(l) <= width - 4 for l in lines) and len(top or "x" * width) == width, lines
    plain = "+" + "-" * (width - 2) + "+"
    return [top or plain] + ["| " + l.ljust(width - 4) + " |" for l in lines] + [plain]
AZ = "abcdefghijklmnopqrstuvwxyz"
N = "aaaaaaaaa "

# %% 1
t("paragraph line of exactly 60 characters, 61 wraps", 1, 1,
  r(0, N*5 + "b"*10 + " c", N*5 + "b"*10 + "\nc"),
  r(0, N*5 + "b"*11 + " c", (N*5).strip() + "\n" + "b"*11 + " c"))
t("blanks between words and blank lines between paragraphs collapse", 1, 1,
  r(0, "\n \t\n  one\t two  \n\tthree\n\n  \n\nfour   \n\n", "one two three\n\nfour"))
t("input without words prints nothing", 1, 1, r(0, "", ""), r(0, "\n  \n\t\n", ""))
t("missing or unknown command", 1, 1, a("", "error: usage"), a("print", "error: usage"), a("Render", "error: usage"))
t("long word is cut into full lines", 1, 1,
  r(0, "see " + "x"*130 + " now", L("see", "x"*60, "x"*60, "x"*10 + " now")),
  r(0, "x"*120 + " now", L("x"*60, "x"*60, "now")), until=13)
t("word exactly as long as the line is not cut", 1, 1, r(0, "see " + "x"*60 + " now", L("see", "x"*60, "now")))
t("outline is no command yet", 1, 1, a("outline", "error: usage"), until=19)

# %% 2
t("width sets the line length", 2, 2,
  r(20, "one two three four five six seven", "one two three four\nfive six seven"),
  r(200, N*20 + "b", (N*20).strip() + "\nb"),
  r(0, N*7, (N*6).strip() + "\n" + N.strip()))
t("bad values of width", 2, 2, *[a(f"render --width {v}", f"error: bad value: --width: {v}")
  for v in ("19", "201", "020", "+30", "-30", "30.0", "wide")])
t("unknown options", 2, 2, a("render --foo", "error: unknown option: --foo"), a("render foo", "error: unknown option: foo"),
  a("render --width=30", "error: unknown option: --width=30"), a("render --width 30 40", "error: unknown option: 40"))
t("option given twice comes before missing and bad value", 2, 2,
  a("render --width 30 --width", "error: option given twice: --width"),
  a("render --width 30 --width 5", "error: option given twice: --width"),
  a("render --width 5 --width 30", "error: bad value: --width: 5"))
t("missing value and values that look like options", 2, 2,
  a("render --width", "error: missing value: --width"),
  a("render --width --foo", "error: bad value: --width: --foo"),
  a("render --width --width 30", "error: bad value: --width: --width"))
t("arguments are checked from left to right", 2, 2,
  a("render --width 5 --foo", "error: bad value: --width: 5"), a("render --foo --width 5", "error: unknown option: --foo"))
t("usage error comes before option errors", 2, 2, a("print --width 5", "error: usage"), a("--width 30", "error: usage"),
  a("--foo render", "error: usage"))
t("page is no option yet", 2, 2, a("render --page 10", "error: unknown option: --page"), until=18)

# %% 3
t("three heading levels", 3, 3, r(20, "# One   big\n## Two\n###\tThree\ntext",
  "One big\n=======\n\nTwo\n---\n\nThree\n\ntext"))
t("lines that are no headings", 3, 3, r(0, "#one\n#### four x\n # indented\n#\n## ", "#one #### four x # indented # ##"))
t("heading ends the paragraph before it", 3, 3, r(0, "one\ntwo\n# Head\nthree\nfour", "one two\n\nHead\n====\n\nthree four"))
t("long title is shortened", 3, 3,
  r(20, "# abcdefghij klmnopqrstu", "abcdefghij klmnop...\n" + "="*20),
  r(20, "## abcdefghij klmnopqrs", "abcdefghij klmnopqrs\n" + "-"*20),
  r(20, "### abcdefghij klmnopqrst", "abcdefghij klmnop..."))

# %% 4
t("rule is a full line and ends the paragraph", 4, 4, r(20, "one\n.rule\ntwo\n.rule  \n.rule",
  L("one", "", "-"*20, "", "two", "", "-"*20, "", "-"*20)), r(0, ".rule", "-"*60))
t("unknown directives print only the error", 4, 4, e("text\n\n.foo bar", "line 3: unknown directive: .foo"),
  e(".Rule", "line 1: unknown directive: .Rule"), e(".rule, x", "line 1: unknown directive: .rule,"))
t("lines that are no directives", 4, 4, r(0, ". x\n.5 is half\n  .rule\n..rule", ". x .5 is half .rule ..rule"))
t("rule takes no argument and the first error counts", 4, 4, e(".rule x\n.foo", "line 1: bad argument: .rule"),
  e(".foo\n.rule x", "line 1: unknown directive: .foo"))
t("wrong options are reported before errors in the text", 4, 2,
  a("render --width 5", "error: bad value: --width: 5", ".foo\n"), a("render --foo", "error: unknown option: --foo", ".foo\n"))
t("heading and rule are separated by one empty line", 4, 4, r(20, "# A\n\n\n.rule\n### B", L("A", "=", "", "-"*20, "", "B")))

# %% 5
t("bullet list example", 5, 5, r(0, "- one\ngoes on\n  - two", "- one goes on\n  - two"))
t("wrong indentation or missing blank is ordinary text", 5, 5, r(0, " - a\n   - b\n-c\n-", "- a - b -c -"),
  r(0, "- x\n   - b\n      - c", "- x - b - c"))
t("blank line, heading and directive end the list", 5, 5,
  r(20, "- a\n- b\n\n- c\n### H\n- d\n.rule\n- e", L("- a", "- b", "", "- c", "", "H", "", "- d", "", "-"*20, "", "- e")))
t("items are filled into the room that is left", 5, 5,
  r(20, "    - alpha beta gamma delta\n- alpha beta gamma delta",
    "    - alpha beta\n      gamma delta\n- alpha beta gamma\n  delta"))
t("any level may follow any other", 5, 5, r(0, "    - a\n- b\n    -\tc\n  - d", "    - a\n- b\n    - c\n  - d"))
t("long word in an item is cut", 5, 1, r(20, "- " + AZ + " now", "- abcdefghijklmnopqr\n  stuvwxyz now"), until=13)
t("item and paragraph are separated", 5, 5, r(0, "text\n- a\n\n  more", "text\n\n- a\n\nmore"))
t("plus is ordinary text before numbered lists", 5, 5, r(0, "+ a\n+ b", "+ a + b"), until=7)

# %% 6
t("align right until the next align", 6, 6, r(20, ".align right\none two three four five six\n\nab\n.align left\ncd",
  L("  one two three four", " "*12 + "five six", "", " "*18 + "ab", "", "cd")))
t("align center gives the smaller half to the left", 6, 6,
  r(20, ".align center\nabcde\n\nabcdef", " "*7 + "abcde\n\n" + " "*7 + "abcdef"))
t("align justify example, last line stays", 6, 6,
  r(20, ".align justify\naa bb cc dd ee ffffffff gg", "aa   bb   cc  dd  ee\nffffffff gg"))
t("justify leaves a line with a single word", 6, 6,
  r(20, ".align justify\nabcdefghijklmnop qrstuvwx yz", "abcdefghijklmnop\nqrstuvwx yz"))
t("alignment does not affect headings, items and rules", 6, 6,
  r(20, ".align right\n# Head\n- alpha beta gamma delta\n.rule\nx",
    L("Head", "====", "", "- alpha beta gamma", "  delta", "", "-"*20, "", " "*19 + "x")),
  r(20, ".align justify\n- alpha beta gamma delta", "- alpha beta gamma\n  delta"))
t("bad arguments of align", 6, 4, *[e("x\n.align" + v, "line 2: bad argument: .align") for v in ("", " middle", " left right", " Left")])
t("align prints nothing but ends the paragraph", 6, 4, r(0, ".align left\na\n.align left\n\n.align left\nb\n.align right", "a\n\nb"))
t("align ends the list", 6, 5, r(0, "- a\n.align right\n- b", "- a\n\n- b"))

# %% 7
t("box with and without title", 7, 7,
  r(20, ".box Title\ntext\n.end", L("+- Title ----------+", "| text             |", "+------------------+")),
  r(20, ".box\ntext\n.end", L("+------------------+", "| text             |", "+------------------+")))
t("empty box is two lines", 7, 7, r(20, "a\n.box\n.end\n.box T\n\n.end\nb",
  L("a", "", "+------------------+", "+------------------+", "", "+- T --------------+", "+------------------+", "", "b")))
t("box title is shortened to the box less five", 7, 3,
  r(20, ".box abcdefghijklmnopqrst\n.end", "+- abcdefghijkl... +\n+------------------+"),
  r(20, ".box abcdefghijklmno\n.end", "+- abcdefghijklmno +\n+------------------+"))
t("box in a box", 7, 7, r(24, ".box\n.box in\nalpha beta gamma delta\n.end\nz\n.end",
  L(*box(24, *box(20, "alpha beta gamma", "delta", top="+- in -------------+"), "", "z"))))
t("end without open block", 7, 7, e("a\n.end", "line 2: nothing to end"), e(".box\n.end\n.end", "line 3: nothing to end"))
t("end takes no argument", 7, 4, e(".box\n.end x", "line 2: bad argument: .end"), e(".end x", "line 1: bad argument: .end"))
t("open box at the end of the text", 7, 7, e("a\n.box Title\nb\n.box\nc", "line 2: not closed: .box"),
  e("a\n.box\n.box\n.end", "line 2: not closed: .box"))
t("error met while reading comes before an open block", 7, 4, e(".box\n.foo", "line 2: unknown directive: .foo"))
t("alignment goes into a box and is undone at its end", 7, 7,
  r(20, ".align right\n.box\na\n.align center\nb\n.end\nc", L(*box(20, " "*15 + "a", "", " "*7 + "b"), "", " "*19 + "c")))
t("box or item without room is too narrow", 7, 7,
  e(".box\n.box\n.box\n.box\n.foo", "line 4: too narrow", 20), e(".box\n.box\n.box\n- a", "line 4: too narrow", 20),
  e(".box\n.box\n\n    - a", "line 4: too narrow", 20),
  r(20, ".box\n.box\n  - abcdefgh\n.end\n.end", L(*box(20, *box(16, "  - abcdefgh")))))
t("heading and rule in a box use its room", 7, 3,
  r(20, ".box\n# abcdefghijklmnopqr\n.rule\n.end", L(*box(20, "abcdefghijklm...", "="*16, "", "-"*16))))
t("box ends the list", 7, 5, r(20, "- a\n.box\n- b\n.end\n- c", L("- a", "", *box(20, "- b"), "", "- c")))

# %% 8
t("numbered list example", 8, 8, r(0, "+ wash\n  + hands\n  - face\n  + feet\n+ eat\n  + bread",
  "1. wash\n  1. hands\n  - face\n  2. feet\n2. eat\n  1. bread"))
t("further lines start under the first word with two digits", 8, 8,
  r(20, "+ a\n"*8 + "+ nine alpha beta gamma\n+ ten alpha beta gamma",
    L(*[f"{i}. a" for i in range(1, 9)], "9. nine alpha beta", "   gamma", "10. ten alpha beta", "    gamma")))
t("bullet of a higher level starts the count again", 8, 8, r(0, "+ a\n  + b\n- c\n  + d\n+ e", "1. a\n  1. b\n- c\n  1. d\n2. e"))
t("count over three levels", 8, 8,
  r(0, "    + a\n  - b\n    + c\n    + d\n+ e\n  + f", "    1. a\n  - b\n    1. c\n    2. d\n1. e\n  1. f"),
  r(0, "  + a\n    + b\n  + c\n    + d", "  1. a\n    1. b\n  2. c\n    1. d"))
t("new list starts at one", 8, 5,
  r(0, "+ a\n+ b\n\n+ c\n### H\n+ d\n.align left\n+ e", "1. a\n2. b\n\n1. c\n\nH\n\n1. d\n\n1. e"))
t("plus with wrong indentation is ordinary text", 8, 5, r(0, " + a\n+b\n+", "+ a +b +"), r(0, "+ x\n   + b\nmore", "1. x + b more"))
t("alignment does not affect numbered items", 8, 6, r(20, ".align right\n+ alpha beta gammas delta\n\nx",
  "1. alpha beta gammas\n   delta\n\n" + " "*19 + "x"))
t("numbered item without room is too narrow", 8, 7,
  e(".box\n.box\n.box\n- a\n+ b", "line 5: too narrow", 22),
  e(".box\n.box\n.box\n" + "+ a\n"*10, "line 13: too narrow", 23))

# %% 9
t("verbatim example", 9, 9, r(0, ".verbatim\nif x:\n    .rule\n.end", "if x:\n    .rule"))
t("verbatim keeps spaces, turns tabs into four spaces, drops blanks at the end", 9, 9,
  r(0, "x\n.verbatim\n  a   b  \n\tc\td \t\n.end \t\ny", "x\n\n  a   b\n    c    d\n\ny"))
t("nothing inside verbatim has a meaning", 9, 9,
  r(0, ".verbatim\n# h\n- i\n+ j\n.foo\n.box\n .end\n.end x\n.verbatim\n.end", "# h\n- i\n+ j\n.foo\n.box\n .end\n.end x\n.verbatim"))
t("long verbatim line is shortened", 9, 3,
  r(20, ".verbatim\n" + AZ[:21] + "\n" + AZ[:20] + "\n  ab cd ef gh ij kl mn\n.end",
    "abcdefghijklmnopq...\nabcdefghijklmnopqrst\n  ab cd ef gh ij ..."),
  r(20, ".box\n.verbatim\n" + AZ + "\n.end\n.end", L(*box(20, "abcdefghijklm..."))))
t("blank lines in verbatim are kept, also first and last", 9, 9,
  r(20, "a\n.verbatim\n\nx\n\n\n.end\nb", "a\n\n\nx\n\n\n\nb"), r(20, ".box\n.verbatim\n  \n.end\n.end", L(*box(20, ""))))
t("empty verbatim leaves no empty line", 9, 4, r(0, "a\n.verbatim\n.end\nb", "a\n\nb"))
t("verbatim takes no argument", 9, 4, e(".verbatim x\n.end", "line 1: bad argument: .verbatim"))
t("open verbatim block at the end of the text", 9, 7, e("a\n.verbatim\n.box\n .end", "line 2: not closed: .verbatim"),
  e(".box\n.verbatim\n.end", "line 1: not closed: .box"))
t("alignment does not affect verbatim", 9, 6, r(20, ".align right\n.verbatim\na b\n.end\nc", "a b\n\n" + " "*19 + "c"))
t("verbatim ends the list", 9, 5, r(0, "+ a\n.verbatim\nx\n.end\n+ b", "1. a\n\nx\n\n1. b"))

# %% 10
t("values are replaced, can be set again, case does not matter", 10, 10,
  r(0, ".set product Super \t Tool\n{product}, {Product}!\n.set PRODUCT Hammer\n{product}{product}", "Super Tool, Super Tool!\n\nHammerHammer"))
t("name without value stays as written", 10, 10,
  r(0, "{tea} and\n.set tea Green\n{tea}", "{tea} and\n\nGreen"),
  r(0, ".set a {b}\n.set b X\n{a} {b}", "{b} X"), until=17)
t("braces around anything but a name stay as written", 10, 10,
  r(0, "{ } {2nd} {} {a_b} {a b} {" + AZ[:21] + "}", "{ } {2nd} {} {a_b} {a b} {" + AZ[:21] + "}"),
  r(0, ".set " + AZ[:20] + " ok\n{" + AZ[:20] + "}\n.set a-1 yes\n{A-1}", "ok\n\nyes"))
t("values are put in before the line is read", 10, 10,
  r(20, ".set r .rule\n.set h # Big\n.set i - item\na\n{r}\n{h}\n{i}", L("a", "", "-"*20, "", "Big", "===", "", "- item")),
  e(".set d .foo\n{d} x", "line 2: unknown directive: .foo"))
t("values in directives", 10, 10,
  r(20, ".set w right\n.align {w}\nab\n.box {w} {W}\n.end", L(" "*18 + "ab", "", "+- right right ----+", "+------------------+")),
  r(0, ".set n product\n.set {n} Tool\n{product}", "Tool"))
t("bad names of values", 10, 10, e(".set 2nd x", "line 1: bad name: 2nd"), e("a\n.set a_b x y", "line 2: bad name: a_b"),
  e(".set " + AZ[:21] + " x", "line 1: bad name: " + AZ[:21]))
t("set without name or value", 10, 4, e(".set", "line 1: bad argument: .set"), e(".set tea", "line 1: bad argument: .set"),
  e(".set 2nd", "line 1: bad argument: .set"))
t("value set in a box is undone at its end", 10, 7,
  r(20, ".set a out\n.box\n{a}\n.set a in\n{a}\n.end\n{a}", L(*box(20, "out", "", "in"), "", "out")))
t("values are not replaced in verbatim", 10, 9, r(0, ".set a X\n.verbatim\n{a}\n.set a Y\n.end\n{a}", "{a}\n.set a Y\n\nX"))
t("set ends the list and prints nothing", 10, 5, r(0, "+ a\n.set x y\n+ b\nc\n.set x y\nd", "1. a\n\n1. b c\n\nd"))

# %% 11
t("columns example", 11, 11, r(21, ".columns 2\nleft\n.next\nright side\n.end", "left        right\n            side"))
t("three and four columns", 11, 11,
  r(0, ".columns 3\na\n.next\nb\n.next\nc\n.end", "a" + " "*20 + "b" + " "*20 + "c"),
  r(0, ".columns 4\na\n.next\nb\n.next\nc\n.next\nd\n.end", "a" + " "*14 + "b" + " "*14 + "c" + " "*14 + "d"),
  r(62, ".columns 3\n.rule\n.next\n.rule\n.next\n.rule\n.end", "   ".join(["-"*18]*3)))
t("columns leave no spaces at the end of a line", 11, 1,
  r(21, ".columns 2\none two three\n.next\nx\n.end", "one two     x\nthree"), r(0, ".columns 3\na\n.end\nb", "a\n\nb"))
t("next beyond the last column or outside of columns", 11, 11,
  e(".columns 2\n.next\n.next\n.end", "line 3: too many columns"), e("a\n.next", "line 2: no columns here"),
  e(".columns 2\n.box\n.next", "line 3: no columns here"), e(".columns 2\n.end\n.next", "line 3: no columns here"))
t("bad arguments of columns and next", 11, 4, *[e(".columns" + v, "line 1: bad argument: .columns") for v in ("", " 1", " 5", " 2 3", " 02")],
  e(".next x", "line 1: bad argument: .next"))
t("columns without room are too narrow", 11, 7, e("a\n.columns 3\n.end", "line 2: too narrow", 20), e(".columns 4\n.end", "line 1: too narrow", 40),
  r(20, ".columns 2\nabcdefgh\n.next\nx\n.end", "abcdefgh   x"))
t("settings carry on to the next column and are undone at the end", 11, 11,
  r(21, ".columns 2\n.align right\n.set v in\n{v}\n.next\n{v}\n.end\nout", " "*7 + "in" + " "*10 + "in\n\nout"))
t("heading in a column is shortened", 11, 3, r(21, ".columns 2\n# abcdefghijkl\n.next\n## abcdefghi\n.end",
  "abcdef...   abcdefghi\n=========   ---------"))
t("open columns and the innermost block", 11, 7, e("a\n.columns 2\n.box\n.end\n.next", "line 2: not closed: .columns"),
  e(".columns 2\n.next\n.end\n.end", "line 4: nothing to end"))
t("boxes and columns in each other", 11, 11,
  r(35, ".columns 2\n.box\na\n.end\n.next\nb\n\nc\n.end", L("+--------------+   b", "| a            |", "+--------------+   c")),
  r(25, ".box\n.columns 2\na\n.next\nb\n.end\n.end", L(*box(25, "a" + " "*11 + "b"))))
t("next ends the list", 11, 5, r(21, ".columns 2\n+ a\n+ b\n.next\n+ c\n.end", "1. a        1. c\n2. b"))
t("value as number of columns", 11, 10, r(21, ".set n 2\n.columns {n}\na\n.next\nb\n.end", "a" + " "*11 + "b"))

# %% 12
t("table example with blanks around and inside cells", 12, 12,
  r(0, ".table\nItem|Price\n\n  Tea  |  2.50 \nGreen \t tea|10\n.end", "Item       Price\n---------  -----\nTea         2.50\nGreen tea     10"))
t("short rows, empty cells and no spaces at the end", 12, 1,
  r(0, ".table\nName|Note|More\nabc\nx||long one\n|yy\n.end", "Name  Note  More\n----  ----  --------\nabc\nx           long one\n      yy"))
t("only columns of numbers stand right", 12, 12,
  r(0, ".table\na|b|c|d\n-12|7|7|\n3.50||x|\n.end", "   a  b  c  d\n----  -  -  -\n -12  7  7\n3.50     x"))
t("too wide table loses characters from the widest column", 12, 12,
  r(20, ".table\nabcdefghijklmno|ABCDEFGHIJ\nx|y\n.end", "abcdef...  ABCDEF...\n---------  ---------\nx          y"),
  r(20, ".table\nabcdefghijklmno|ABCDEFGH\nx|y\n.end", "abcdefg...  ABCDEFGH\n----------  --------\nx           y"))
t("cells in very narrow columns become dots", 12, 3,
  r(20, ".table\n" + "|".join(["aaaaa"]*7) + "\n1|b|c|d|e|f|g\n.end",
    "..  .  .  .  .  .  .\n--  -  -  -  -  -  -\n 1  b  c  d  e  f  g"))
t("table that cannot fit is too narrow at its end", 12, 12,
  e("a\n.table\na|b|c|d|e|f|g|h\n.end\n.foo", "line 2: too narrow", 20), e(".box\n.table\na|b|c|d|e|f|g\n.end\n.end", "line 2: too narrow", 20))
t("every line in a table is a row", 12, 12,
  r(0, ".table\n# x\n- y\n.rule\n .end\n.end z\n.end", "# x\n------\n- y\n.rule\n.end\n.end z"))
t("table without rows leaves no empty line", 12, 4, r(0, "a\n.table\n\n  \n.end\nb", "a\n\nb"))
t("table takes no argument", 12, 4, e(".table 2\n.end", "line 1: bad argument: .table"))
t("open table at the end of the text", 12, 7, e(".table\na\n.end x", "line 1: not closed: .table"))
t("values in table rows may bring cells and the end", 12, 10,
  r(0, ".set v p | 5\n.set q .end\n.table\na|b\n{v}\n{q}\n{v}", "a  b\n-  -\np  5\n\np | 5"))
t("alignment does not affect tables", 12, 6, r(20, ".align right\n.table\na|b\nc|d\n.end\ne", "a  b\n-  -\nc  d\n\n" + " "*19 + "e"))

# %% 13
t("table of contents example", 13, 13, r(0, ".toc\n# Start\n## First steps",
  "Start\n  First steps\n\nStart\n=====\n\nFirst steps\n-----------"))
t("contents list headings before it and in blocks", 13, 13,
  r(20, "### A\n.box\n# B\n.end\n.toc\n## C", L("A", "", *box(20, "B", "="), "", "    A", "B", "  C", "", "C", "-")),
  r(21, ".columns 2\n.toc\n.next\n### X\n### Y\n.end", "    X       X\n    Y\n            Y"))
t("contents up to a level", 13, 13, r(0, ".toc 2\n.toc 1\n.toc 3\n### C\n## B\n# A",
  "  B\nA\n\nA\n\n    C\n  B\nA\n\nC\n\nB\n-\n\nA\n="))
t("contents without headings leave no empty line", 13, 4, r(0, "a\n.toc\nb", "a\n\nb"), r(0, "a\n.toc 1\n### B", "a\n\nB"))
t("bad arguments of toc", 13, 4, *[e(".toc " + v, "line 1: bad argument: .toc") for v in ("0", "4", "all", "1 2")])
t("contents show the full title or shorten it to their own room", 13, 13,
  r(20, ".toc\n.box\n### abcdefghijklmno\n### abcdefghijklmnopqrs\n# abcdefghijklmnopqrs\n.end",
    L("    abcdefghijklmno", "    abcdefghijklm...", "abcdefghijklmnopqrs", "", *box(20, "abcdefghijklmno", "", "abcdefghijklm...", "", "abcdefghijklm...", "="*16))))
t("contents line in a box is shortened", 13, 3, r(20, ".box\n.toc\n.end\n## abcdefghijklmnopqrs",
  L(*box(20, "  abcdefghijk..."), "", "abcdefghijklmnopqrs", "-"*19)))
t("lines in verbatim are not in the contents", 13, 9, r(0, ".toc\n### A\n.verbatim\n# B\n.end", "    A\n\nA\n\n# B"))
t("lines in tables are not in the contents", 13, 12, r(0, ".toc\n### A\n.table\n# B\n.end", "    A\n\nA\n\n# B\n---"))
t("contents and headings with values", 13, 10, r(0, ".set n 1\n.set p Tool\n.toc {n}\n# My {p}\n.set p Saw\n## My {p}",
  "My Tool\n\nMy Tool\n=======\n\nMy Saw\n------"))
t("alignment does not affect the contents", 13, 6, r(20, ".align center\n.toc\n### A", "    A\n\nA"))

# %% 14
t("cut word gets hyphens", 14, 14, r(20, "see " + AZ + " now", "see\nabcdefghijklmnopqrs-\ntuvwxyz now"),
  r(0, "x"*130 + " now", L("x"*59 + "-", "x"*59 + "-", "x"*12 + " now")))
t("word or rest exactly as long as the line has no hyphen", 14, 14,
  r(20, "a " + AZ[:20] + " b", "a\n" + AZ[:20] + "\nb"), r(20, "x"*21, "x"*19 + "-\nxx"), r(20, "x"*39 + " b", L("x"*19 + "-", "x"*20, "b")))
t("hyphens in list items", 14, 14, r(20, "- " + AZ + "\n+ " + AZ, "- abcdefghijklmnopq-\n  rstuvwxyz\n1. abcdefghijklmnop-\n   qrstuvwxyz"))
t("hyphens in boxes and columns", 14, 14, r(20, ".box\n" + AZ + "\n.end", L(*box(20, "abcdefghijklmno-", "pqrstuvwxyz"))),
  r(21, ".columns 2\nx\n.next\n" + AZ + "\n.end", "x           abcdefgh-\n            ijklmnop-\n            qrstuvwx-\n            yz"))
t("shortened text gets no hyphen", 14, 14, r(20, "# " + AZ + "\n.verbatim\n" + AZ + "\n.end", "abcdefghijklmnopq...\n" + "="*20 + "\n\nabcdefghijklmnopq..."))
t("lines with a cut word are aligned", 14, 6,
  r(20, ".align justify\nsee " + AZ + " now and later", "see\nabcdefghijklmnopqrs-\ntuvwxyz    now   and\nlater"),
  r(20, ".align right\n" + AZ, "abcdefghijklmnopqrs-\n" + " "*13 + "tuvwxyz"))

# %% 15
t("quote example", 15, 15, r(24, ".quote Ada\nNumbers are not the only thing.\n.end", "> Numbers are not the\n> only thing.\n>" + " "*17 + "-- Ada"))
t("empty lines in a quote are a single sign", 15, 1, r(20, ".quote\na\n\nb\n.verbatim\n\nc\n.end\n.end", "> a\n>\n> b\n>\n>\n> c"))
t("quote with author only, and with nothing", 15, 15, r(20, "a\n.quote Ada\n.end\nb", "a\n\n>" + " "*13 + "-- Ada\n\nb"),
  r(20, "a\n.quote\n.end\nb", "a\n\nb"))
t("author of a quote is shortened", 15, 3, r(20, ".quote abcdefghijklmnopqrst\nx\n.end", "> x\n> -- abcdefghijkl..."),
  r(20, ".quote abcdefghijklmno\n.end", "> -- abcdefghijklmno"))
t("quotes and boxes in each other", 15, 15, r(20, ".quote\n.quote B\nx\n.end\n.end", "> > x\n> >" + " "*13 + "-- B"),
  r(20, ".box\n.quote\nx\n\ny\n.end\n.end", L(*box(20, "> x", ">", "> y"))),
  r(20, ".quote\n.box\nx\n.end\n.end", L(*["> " + l for l in box(18, "x")])))
t("quote without room is too narrow", 15, 7, e(".box\n.box\n.quote\n.quote\n.quote", "line 5: too narrow", 20),
  e(".box\n.box\n.quote\n+ a", "line 4: too narrow", 20))
t("open quote and settings in a quote", 15, 7, e("a\n.quote Ada\nb", "line 2: not closed: .quote"),
  r(20, ".set v out\n.quote\n.align right\n.set v in\n{v}\n.end\n{v}", ">" + " "*17 + "in\n\nout"))
t("long word in a quote gets hyphens", 15, 14, r(20, ".quote\n" + AZ + "\n.end", "> abcdefghijklmnopq-\n> rstuvwxyz"))
t("heading in a quote is in the contents", 15, 13, r(20, ".toc\n.quote\n## A\n.end", "  A\n\n> A\n> -"))
t("next in a quote inside columns", 15, 11, e(".columns 2\n.quote\n.next", "line 3: no columns here"))
t("alignment of a quote", 15, 6, r(20, ".align center\n.quote Ada\nab\n.end", ">" + " "*9 + "ab\n>" + " "*13 + "-- Ada"))
t("value as author of a quote", 15, 10, r(20, ".set who Ada\n.quote {who}\n.end", ">" + " "*13 + "-- Ada"))

# %% 16
D = "-"*10
t("notes are numbered by their first reference", 16, 16,
  r(0, ".note tea Green tea only.\n.note unused Never.\nMilk[^milk] and [^tea], [^Milk].\n- item[^tea]\n+ last [^bun]\n.note milk Cold.\n.note bun Sweet.",
    L("Milk[1] and [2], [1].", "", "- item[2]", "1. last [3]", "", D, "[1] Cold.", "[2] Green tea only.", "[3] Sweet.")))
t("notes without references print nothing", 16, 4, r(0, "a\n.note tea Green.\nb", "a\n\nb"), r(0, ".note tea Green.", ""))
t("references outside of paragraphs and items stay as written", 16, 16,
  r(20, "# A[^x]\n.box B[^x]\n.end\n.table\n[^x]\n.end\n.quote C[^x]\n.end\n[^n]\n.note n See [^x].",
    L("A[^x]", "=====", "", "+- B[^x] ----------+", "+------------------+", "", "[^x]", "----", "", ">" + " "*11 + "-- C[^x]", "", "[1]", "", D, "[1] See [^x].")))
t("references in verbatim stay as written", 16, 9, r(0, ".verbatim\n[^x]\n.note 2nd\n.end", "[^x]\n.note 2nd"))
t("note given twice", 16, 16, e(".note tea A\n.note bun B\n.note Tea C", "line 3: note given twice: Tea"),
  e(".note tea A\n.box\n.note tea B\n.end", "line 3: note given twice: tea"))
t("unknown notes show at the end, leftmost first", 16, 16, e("a\nb [^Tea] [^bun]\n[^x]", "line 2: unknown note: Tea"),
  e("[^tea]\n.foo", "line 2: unknown directive: .foo"))
t("of the errors at the end the smallest line counts", 16, 4, e("[^tea]\n.box", "line 1: unknown note: tea"),
  e(".box\n[^tea]", "line 1: not closed: .box"))
t("labels of notes follow the rule for names", 16, 10, e(".note 2nd Text", "line 1: bad name: 2nd"), e(".note tea: Text", "line 1: bad name: tea:"),
  r(0, "[^2nd] [^a b] [^] [^" + AZ[:21] + "]", "[^2nd] [^a b] [^] [^" + AZ[:21] + "]"),
  r(0, "[^" + AZ[:20].upper() + "]\n.note " + AZ[:20] + " ok", L("[1]", "", D, "[1] ok")))
t("note without label or text", 16, 4, e(".note", "line 1: bad argument: .note"), e(".note tea", "line 1: bad argument: .note"),
  e(".note 2nd", "line 1: bad argument: .note"))
t("note texts are filled into the full width", 16, 16,
  r(20, "[^a]\n.note a alpha beta gamma delta", L("[1]", "", D, "[1] alpha beta gamma", "    delta")))
t("long word in a note gets hyphens", 16, 14, r(20, "[^a]\n.note a " + AZ, L("[1]", "", D, "[1] abcdefghijklmno-", "    pqrstuvwxyz")))
t("alignment does not affect notes", 16, 6, r(20, ".align right\n[^a]\n.note a Tea.", L(" "*17 + "[1]", "", D, "[1] Tea.")))
t("note defined in a block belongs to the whole text", 16, 16,
  r(20, ".box\n[^b]\n.note a A.\n.end\n[^a]\n.note b B.", L(*box(20, "[1]"), "", "[2]", "", D, "[1] B.", "[2] A.")))
t("note ends the list", 16, 5, r(0, "+ a\n.note n N.\n+ b", "1. a\n\n1. b"))
t("values in notes and references from values", 16, 10,
  r(0, ".set v Tea[^t]\n.set w green\n.note t Only {w}.\n.set w black\n{v} {w}", L("Tea[1] black", "", D, "[1] Only green.")))
t("tenth note has a wider number", 16, 16,
  r(20, " ".join(f"[^n{i}]" for i in range(1, 11)) + "\n" + "\n".join(f".note n{i} alpha beta gamma" for i in range(1, 11)),
    L("[1] [2] [3] [4] [5]", "[6] [7] [8] [9] [10]", "", D, *[f"[{i}] alpha beta gamma" for i in range(1, 10)], "[10] alpha beta", "     gamma")))

# %% 17
t("numbered headings example", 17, 17, r(0, ".numbering on\n### Tea\n# Food\n### Bread\n## Pie",
  "0.0.1 Tea\n\n1 Food\n======\n\n1.0.1 Bread\n\n1.1 Pie\n-------"))
t("headings without number change no count", 17, 17,
  r(0, "# A\n.numbering on\n# B\n## C\n.numbering off\n# D\n.numbering on\n## E", "A\n=\n\n1 B\n===\n\n1.1 C\n-----\n\nD\n=\n\n1.2 E\n-----"))
t("numbering is undone at the end of a block, counts go on", 17, 7,
  r(20, ".box\n.numbering on\n# A\n.end\n# B\n.quote\n.numbering on\n# C\n.end", L(*box(20, "1 A", "==="), "", "B", "=", "", "> 2 C", "> ===")))
t("contents show the numbers", 17, 17, r(0, ".toc 2\n.numbering on\n# A\n### B\n## C", "1 A\n  1.1 C\n\n1 A\n===\n\n1.0.1 B\n\n1.1 C\n-----"))
t("number counts when a title is shortened", 17, 3, r(20, ".toc\n.numbering on\n## abcdefghijklmnopq",
  L("  0.1 abcdefghijk...", "", "0.1 abcdefghijklm...", "-"*20)))
t("bad arguments of numbering", 17, 4, *[e(".numbering" + v, "line 1: bad argument: .numbering") for v in ("", " yes", " On", " on off")])
t("numbering prints nothing and ends the list", 17, 5, r(0, "+ a\n.numbering on\n+ b", "1. a\n\n1. b"))
t("headings in verbatim and tables are not counted", 17, 9, r(0, ".numbering on\n.verbatim\n# x\n.end\n.table\n# y\n.end\n### A\n# B",
  "# x\n\n# y\n---\n\n0.0.1 A\n\n1 B\n==="))
t("numbering goes on in the next column", 17, 11, r(21, ".columns 2\n.numbering on\n### A\n.next\n### B\n.end\n### C", "0.0.1 A     0.0.2 B\n\nC"))

# %% 18
t("unknown values are errors", 18, 18, e("a\n\nThe {Prodct} and {x}", "line 3: unknown value: Prodct"),
  e("{tea}\n.set tea Green", "line 1: unknown value: tea"), e(".set a b\n# {a} {c}", "line 2: unknown value: c"))
t("unknown value comes before other errors of its line", 18, 18, e(".foo {x}", "line 1: unknown value: x"),
  e(".rule {x}", "line 1: unknown value: x"), e(".end {x}", "line 1: unknown value: x"), e(".foo\n{x}", "line 1: unknown directive: .foo"))
t("unknown values in directives of every kind", 18, 18, e(".set a {b}", "line 1: unknown value: b"), e(".note a {b}", "line 1: unknown value: b"),
  e(".quote {b}", "line 1: unknown value: b"), e(".box {b}", "line 1: unknown value: b"), e(".table\na\nb|{b}\n.end", "line 3: unknown value: b"),
  e(".toc {b}", "line 1: unknown value: b"), e(".numbering {b}", "line 1: unknown value: b"), e(".columns {b}", "line 1: unknown value: b"))
t("two braces give one", 18, 18, r(0, ".set tea Green\n{{tea} {{{tea} {{tea}} {{{{tea} {{ {tea}}", "{tea} {Green {tea}} {{tea} { Green}"),
  r(0, "{{none} }}", "{none} }}"))
t("two braces in titles, tables and values", 18, 18,
  r(0, ".set a {{b}\n{a}\n### {{c}\n.table\n{{d}|{{\n.end", "{b}\n\n{c}\n\n{d}  {\n---  -"))
t("braces in verbatim are left alone", 18, 9, r(0, ".verbatim\n{none} {{tea} {{\n.end", "{none} {{tea} {{"))
t("value set only in a block is unknown after it", 18, 7, e(".box\n.set a b\n{a}\n.end\n{a}", "line 5: unknown value: a"),
  e(".columns 2\n.set a b\n.next\n{a}\n.end\n{a}", "line 6: unknown value: a"))
t("braces around no name are still no error", 18, 10, r(0, "{ } {2nd} {a_b} {" + AZ[:21] + "}", "{ } {2nd} {a_b} {" + AZ[:21] + "}"))

# %% 19
def p(width, page, text, *pages, args=None):
    lines = []
    for number, (content, left) in enumerate(pages, 1):
        lines += content + [""] * (page - 2 - len(content)) + ["", " " * left + f"- {number} -"]
    return (["render", "--width", str(width), "--page", str(page)], text, 0, L(*lines))
items = "".join(f"- {c}\n" for c in "abcdefghij")
t("output is cut into pages", 19, 19, p(20, 10, items, ([f"- {c}" for c in "abcdefgh"], 7), (["- i", "- j"], 7)),
  p(21, 12, items, ([f"- {c}" for c in "abcdefghij"], 8)))
t("empty lines at the start of a page are left out", 19, 19,
  p(20, 10, "## T\na\n\nb\n\nc\n\nd\n", (["T", "-", "", "a", "", "b", "", "c"], 7), (["d"], 7)),
  p(20, 10, ".verbatim\n\n\na\n.end\n", (["a"], 7)))
t("no page for empty lines only", 19, 19, p(20, 10, ".verbatim\n" + "x\n"*8 + "\n\n.end\n", (["x"]*8, 7)),
  p(20, 10, ".verbatim\n\n\n.end\n"), p(20, 10, ""))
t("page number with two digits", 19, 19, p(21, 10, "- x\n"*73, *[(["- x"]*8, 8)]*9, (["- x"], 7)))
t("page without width and in any order", 19, 2,
  (["render", "--page", "10"], "a\n", 0, "a" + "\n"*9 + " "*27 + "- 1 -"),
  (["render", "--page", "10", "--width", "20"], "a\n", 0, "a" + "\n"*9 + " "*7 + "- 1 -"))
t("wrong values of page", 19, 2, *[a(f"render --page {v}", f"error: bad value: --page: {v}") for v in ("9", "201", "010", "ten", "--width")],
  a("render --page", "error: missing value: --page"), a("render --page 10 --page", "error: option given twice: --page"),
  a("render --page 10 --width 5", "error: bad value: --width: 5"), a("render --width 30 --page 5 --foo", "error: bad value: --page: 5"),
  a("render --width 30 --page 20 --width 30", "error: option given twice: --width"))
t("errors in the text are not put on pages", 19, 4, (["render", "--page", "10"], "a\n.foo\n", 1, "line 2: unknown directive: .foo"),
  (["render", "--page", "10"], "a[^b]\n", 1, "line 1: unknown note: b"))
t("notes are part of the pages", 19, 19, p(20, 10, "a[^n]\n\nb\n\nc\n.note n N.\n", (["a[1]", "", "b", "", "c", "", D, "[1] N."], 7)))
t("without page nothing changes", 19, 19, r(20, items, items.strip()))

# %% 20
t("outline example", 20, 20, o(0, "Hello.\n# Start\n## First steps", "2: Start\n3:   First steps"))
t("outline of a text without headings", 20, 20, o(0, "a\n.rule\n#b", ""), o(0, "", ""))
t("outline finds headings in blocks and shows nothing else", 20, 20,
  o(20, ".toc\n.box Title\n### A\n.end\n.columns 2\n.next\n# B\n.end\n.quote Ada\n## C[^x]\n.end\nx[^n]\n.note n N.", "3:     A\n7: B\n10:   C[^x]"))
t("outline line is shortened with its number", 20, 3,
  o(20, "# abcdefghijklmnopqrst\n### abcdefghijklmnopqrst\n# abcdefghijklmnopq", "1: abcdefghijklmn...\n2:     abcdefghij...\n3: abcdefghijklmnopq"),
  o(20, "\n"*9 + ".box\n## abcdefghijklmn\n## abcdefghijklmno\n.end", "11:   abcdefghijklmn\n12:   abcdefghijk..."))
t("outline shows numbers of headings", 20, 17, o(0, ".numbering on\n# A\n### B\n.numbering off\n## C", "2: 1 A\n3:     1.0.1 B\n5:   C"))
t("outline puts values in", 20, 10, o(0, ".set h # My\n{h} Tool\n## {{x}", "2: My Tool\n3:   {x}"))
t("outline leaves out lines in verbatim", 20, 9, o(0, ".verbatim\n# a\n.end\n# b", "4: b"))
t("outline leaves out rows of tables", 20, 12, o(0, ".table\n# a\n.end\n# b", "4: b"))
t("outline refuses what render refuses", 20, 20, *[o(20, text, out, 1) for text, out in (
  ("# A\n.foo", "line 2: unknown directive: .foo"), ("# A\n.toc 4", "line 2: bad argument: .toc"), ("# A\n.box", "line 2: not closed: .box"),
  ("# A\nx[^n]", "line 2: unknown note: n"), ("# A\n.columns 3\n.end", "line 2: too narrow"),
  ("# A\n.box\n.box\n.box\n- a", "line 5: too narrow"), (".table\na|b|c|d|e|f|g|h\n.end", "line 1: too narrow"))],
  o(26, "# A\n.columns 2\n.end", "1: A"))
t("outline refuses unknown values", 20, 18, o(0, "# A {x}", "line 1: unknown value: x", 1))
t("options of outline", 20, 2, a("outline --page 10", "error: unknown option: --page"), a("outline --width 19", "error: bad value: --width: 19"),
  a("outline --width", "error: missing value: --width"), a("outline --width 30 --width 30", "error: option given twice: --width"),
  a("outline --foo", "error: unknown option: --foo"), a("Outline", "error: usage"))

for row in T:
    for c, x in zip(row["calls"], row["expect"]):
        w = int(c["args"][c["args"].index("--width") + 1]) if "--width" in c["args"] and x["code"] == 0 else 60
        for line in x["out"].split("\n"):
            assert line == line.rstrip() and (x["code"] or len(line) <= w), (row["name"], line)
    assert len(row["calls"]) <= 12, row["name"]
# neighbouring tests of a requirement's own rule are joined in pairs, so that about a third to 40 % have rule = since
merged, joined = [], False
for row in T:
    last = merged[-1] if merged else None
    if (last and not joined and row["rule"] == row["since"] == last["since"] == last["rule"]
            and row.get("until") == last.get("until") and len(last["calls"] + row["calls"]) <= 8):
        last["name"] += "; " + row["name"]
        last["calls"] += row["calls"]
        last["expect"] += row["expect"]
        joined = True
    else:
        merged.append(row)
        joined = False
T = merged
with open("tests.jsonl", "w") as f:
    f.writelines(json.dumps(row) + "\n" for row in T)
print(sum(x["rule"] == x["since"] for x in T), len(T))
