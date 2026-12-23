"""Writes tests.jsonl; every expected answer is worked out by hand from requirements.md."""
import json

tests = []
def T(name, since, rule, *pairs, until=None):
    assert 1 <= len(pairs) <= 12, name
    t = {"name": name, "since": since, "rule": rule, "calls": [p[0] for p in pairs], "expect": [p[1] for p in pairs]}
    if until: t["until"] = until
    tests.append(t)

def c(do, **f): return {"do": do, **{k.rstrip("_"): v for k, v in f.items()}}
def L(lines): return [{"item": i, "count": n} for i, n in lines]
def R(i, p, n): return c("receive", item=i, place=p, count=n)
def TK(i, p, n): return c("take", item=i, place=p, count=n)
def MV(i, f, t, n): return c("move", item=i, from_=f, to=t, count=n)
def S(i): return c("stock", item=i)
def P(p): return c("place", place=p)
I, U, RD, ND = c("items"), c("undo"), c("redo"), c("needed")
def DL(p, *l): return c("delivery", place=p, lines=L(l))
def O(who, *l): return c("order", customer=who, lines=L(l))
def SO(n): return c("show-order", order=n)
def SH(n): return c("ship", order=n)
def CA(n): return c("cancel", order=n)
def MN(i, n): return c("minimum", item=i, count=n)
def PR(i, n): return c("price", item=i, price=n)
def LM(p, n): return c("limit", place=p, count=n)
def RT(o, i, n, p): return c("return", order=o, item=i, count=n, place=p)
def RC(k, *l): return c("recipe", kit=k, parts=L(l))
def B(k, p, n): return c("build", kit=k, place=p, count=n)
def CP(p, t): return c("close-place", place=p, to=t)
def DC(i, f, p): return c("discount", item=i, from_=f, percent=p)

def ok(x, *low): return {"ok": x, **({"low": list(low)} if low else {})}
def n(x, *low): return ok({"count": x}, *low)
def ft(a, b): return ok({"from": a, "to": b})
def st(total, *p): return ok({"total": total, "places": [{"place": a, "count": b} for a, b in p]})
def pl(*p): return ok(L(p))
def it(*p): return ok([{"item": a, "total": b} for a, b in p])
def un(x, *low): return ok({"undone": x}, *low)
def rd(x, *low): return ok({"redone": x}, *low)
def pcs(x, *low): return ok({"pieces": x}, *low)
def o(x, *low): return ok({"order": x}, *low)
def mn(i, x, *low): return ok({"item": i, "minimum": x}, *low)
def pr(i, x): return ok({"item": i, "price": x})
def lm(p, x): return ok({"place": p, "limit": x})
def left(x): return ok({"left": x})
def rc(k, x): return ok({"kit": k, "parts": x})
def mv(*l): return ok({"moved": L(l)})
def dc(i, f, p): return ok({"item": i, "from": f, "percent": p})
def tk(*l): return ok({"taken": [{"item": i, "place": p, "count": x} for i, p, x in l]})
def so8(num, who, state, *l): return ok({"order": num, "customer": who, "state": state, "lines": L(l)})
def so(num, who, state, total, *l):
    return ok({"order": num, "customer": who, "state": state, "amount": total,
               "lines": [{"item": i, "count": x, "price": p, "amount": a} for i, x, p, a in l]})
def nd(*l): return ok([{"item": i, "buy": b, "orders": os} for i, b, os in l])
def e(err, **k): return {"error": err, **k}
def bn(f, **k): return e("bad-name", field=f, **k)
def bc(f, **k): return e("bad-count", field=f, **k)
def bl(f): return e("bad-list", field=f)
UO, NU, NR, SP = e("unknown-order"), e("nothing-to-undo"), e("nothing-to-redo"), e("same-place")

# %% 1 receive and stock
T("receive adds up per place and stock lists the places", 1, 1,
  (R("tea","shelf",5), n(5)), (R("tea","shelf",2), n(7)), (R("tea","cellar",1), n(1)), (R("jam","shelf",4), n(4)),
  (S("tea"), st(8,("cellar",1),("shelf",7))))
T("places sort by character codes with hyphen and digits", 1, 1,
  (R("tea","ab",1), n(1)), (R("tea","a1",2), n(2)), (R("tea","a-b",3), n(3)), (R("tea","a",4), n(4)),
  (S("tea"), st(10,("a",4),("a-b",3),("a1",2),("ab",1))))
T("other or missing do is an unknown command", 1, 1,
  ({"do":"sell","item":"tea"}, e("unknown-command")), ({"item":"tea"}, e("unknown-command")), ({}, e("unknown-command")),
  ({"do":None}, e("unknown-command")), ({"do":5}, e("unknown-command")), ({"do":["stock"]}, e("unknown-command")))
T("fields not described are ignored", 1, 1,
  ({**R("tea","shelf",5),"color":"red","to":7}, n(5)), ({**S("tea"),"count":"x"}, st(5,("shelf",5))))

# %% 2 take and move
T("a place emptied by take or move is not listed", 2, 1,
  (R("tea","shelf",5), n(5)), (R("tea","cellar",2), n(2)), (TK("tea","cellar",2), n(0)), (S("tea"), st(5,("shelf",5))),
  (MV("tea","shelf","attic",5), ft(0,5)), (S("tea"), st(5,("attic",5))), (TK("tea","attic",5), n(0)), (S("tea"), st(0)))
T("move answers both places", 2, 2,
  (R("tea","shelf",3), n(3)), (R("tea","cellar",4), n(4)), (MV("tea","shelf","cellar",1), ft(2,5)), (S("tea"), st(7,("cellar",5),("shelf",2))))
T("take more than the place holds is refused and changes nothing", 2, 2,
  (R("tea","shelf",2), n(2)), (R("tea","cellar",9), n(9)), (TK("tea","shelf",3), e("not-enough",have=2)),
  (TK("tea","attic",1), e("not-enough",have=0)), (TK("jam","shelf",1), e("not-enough",have=0)), (S("tea"), st(11,("cellar",9),("shelf",2))))
T("move more than the place holds is refused and changes nothing", 2, 2,
  (R("tea","shelf",2), n(2)), (R("tea","cellar",9), n(9)), (MV("tea","shelf","cellar",3), e("not-enough",have=2)),
  (MV("tea","attic","cellar",1), e("not-enough",have=0)), (S("tea"), st(11,("cellar",9),("shelf",2))))
T("move to the same place is refused, enough pieces or not", 2, 2,
  (R("tea","shelf",2), n(2)), (MV("tea","shelf","shelf",1), SP), (MV("tea","shelf","shelf",3), SP), (MV("tea","attic","attic",1), SP),
  (S("tea"), st(2,("shelf",2))))

# %% 3 names
T("names are trimmed and made small in the first commands", 3, 3,
  (R(" Tea","SHELF",5), n(5)), (R("TEA  "," shelf ",1), n(6)), (TK("tEa","Shelf",2), n(4)), (MV("Tea","shelf"," Cellar",1), ft(3,1)),
  (S(" TEA "), st(4,("cellar",1),("shelf",3))))
T("wrong item names", 3, 3,
  *[(S(x), bn("item")) for x in ("", "   ", "1tea", "-tea", "green tea", "tea_1", "tee\u00fc", "tea\u00b2", 5, None, ["tea"])], (c("stock"), bn("item")))
T("a name has at most 20 characters after trimming", 3, 3,
  (R("a"*20,"shelf",1), n(1)), (R("  "+"A"*20+"  ","shelf",1), n(2)), (R("a"*21,"shelf",1), bn("item")), (R("t","s-1-",1), n(1)),
  (S("A"*20), st(2,("shelf",2))))
T("only the letters A to Z become small, a kelvin sign does not", 3, 3, (R("\u212aiwi","shelf",1), bn("item")), (S("kiwi"), st(0)))
T("the first wrong name in field order is reported", 3, 3,
  (MV("1","2","3",1), bn("item")), (MV("tea","2","3",1), bn("from")), (MV("tea","shelf","3",1), bn("to")),
  ({"do":"move","to":"3","count":1,"item":"tea"}, bn("from")), (R("1","2",1), bn("item")), (R("tea",None,1), bn("place")),
  ({"do":"take","item":"tea","count":1}, bn("place")))
T("move between two spellings of one place is the same place", 3, 2, (R("tea","shelf",2), n(2)), (MV("tea"," Shelf","SHELF",1), SP))
T("the command itself is not a name", 3, 3, (c("Stock",item="tea"), e("unknown-command")), (c(" stock",item="tea"), e("unknown-command")), (S("tea"), st(0)))

# %% 4 amounts
T("wrong counts of receive", 4, 4,
  *[(R("tea","shelf",x), bc("count")) for x in (0, -1, 1000001, 5.0, 2.5, "5", True, None, [5])],
  (c("receive",item="tea",place="shelf"), bc("count")), (S("tea"), st(0)))
T("the bounds of a count are allowed and sums may exceed them", 4, 4,
  (R("tea","shelf",1000000), n(1000000)), (R("tea","shelf",1), n(1000001)), (TK("tea","shelf",1000000), n(1)))
T("wrong counts of take and move come before not-enough and same-place", 4, 4,
  (TK("tea","shelf",0), bc("count")), (TK("tea","shelf",True), bc("count")), (MV("tea","shelf","shelf",0), bc("count")),
  (MV("tea","shelf","cellar",1.0), bc("count")), (MV("tea","shelf","cellar",1000001), bc("count")))
T("names and counts are checked in field order", 4, 4,
  (MV("tea","shelf","4",0), bn("to")), (MV("tea","4","4",0), bn("from")), (R("4","shelf","x"), bn("item")), (TK("tea","4",0), bn("place")),
  ({"do":"receive"}, bn("item")))

# %% 5 place and items
T("place lists its items sorted", 5, 5,
  (R("tea","shelf",2), n(2)), (R("coffee","shelf",4), n(4)), (R("jam","cellar",1), n(1)), (P("shelf"), pl(("coffee",4),("tea",2))), (P("cellar"), pl(("jam",1))))
T("place and items without pieces are empty lists", 5, 5,
  (I, ok([])), (P("shelf"), ok([])), (R("tea","shelf",1), n(1)), (TK("tea","shelf",1), n(0)), (P("shelf"), ok([])), (I, ok([])))
T("place takes a name like every command", 5, 3,
  (R("Tea","Shelf",2), n(2)), (P(" SHELF"), pl(("tea",2))), (I, it(("tea",2))), (P("top shelf"), bn("place")), (c("place"), bn("place")))

# %% 6 undo
T("undo goes back change by change to the start", 6, 6,
  (R("tea","shelf",5), n(5)), (TK("tea","shelf",2), n(3)), (MV("tea","shelf","cellar",3), ft(0,3)),
  (U, un("move")), (S("tea"), st(3,("shelf",3))), (U, un("take")), (S("tea"), st(5,("shelf",5))), (U, un("receive")), (S("tea"), st(0)), (U, NU))
T("undo passes over questions and errors", 6, 6,
  (R("tea","shelf",5), n(5)), (S("tea"), st(5,("shelf",5))), (P("shelf"), pl(("tea",5))), (I, it(("tea",5))), (TK("tea","shelf",9), e("not-enough",have=5)),
  (R("tea","shelf",0), bc("count")), (c("sell"), e("unknown-command")), (U, un("receive")), (I, ok([])), (U, NU))

# %% 7 deliveries
T("delivery adds all lines and answers the sum", 7, 7,
  (R("tea","shelf",1), n(1)), (DL("shelf",("tea",5),("jam",2),("tea",3)), pcs(10)), (P("shelf"), pl(("jam",2),("tea",9))))
T("delivery without a proper list", 7, 7,
  (c("delivery",place="shelf"), bl("lines")), (c("delivery",place="shelf",lines=[]), bl("lines")), (c("delivery",place="shelf",lines="tea"), bl("lines")),
  (c("delivery",place="shelf",lines={"item":"tea","count":1}), bl("lines")), (c("delivery",place="shelf",lines=None), bl("lines")), (U, NU))
T("a wrong delivery entry is named by its line and nothing is stored", 7, 7,
  (DL("shelf",("tea",5),("jam",0)), bc("count",line=2)), (DL("shelf",("tea",5),("jam",1),("7up",1)), bn("item",line=3)),
  (c("delivery",place="shelf",lines=[{"item":"tea","count":1},"jam"]), bn("item",line=2)), (c("delivery",place="shelf",lines=[None]), bn("item",line=1)), (I, ok([])), (U, NU))
T("delivery names are trimmed and made small", 7, 3, (DL(" Shelf",("TEA",5),(" tea",2)), pcs(7)), (P("shelf"), pl(("tea",7))))
T("delivery reports the first wrong field", 7, 4,
  (c("delivery",place="?",lines=[]), bn("place")), (DL("shelf",("?",0),("jam",1)), bn("item",line=1)), (DL("shelf",("tea",0),("?",1)), bc("count",line=1)),
  (DL("shelf",("tea",5.0)), bc("count",line=1)), (DL("shelf",("tea",True)), bc("count",line=1)), (DL("shelf",("tea",1000001)), bc("count",line=1)))
T("a delivery is one change for undo", 7, 6,
  (R("tea","shelf",1), n(1)), (DL("shelf",("tea",5),("jam",2)), pcs(7)), (U, un("delivery")), (P("shelf"), pl(("tea",1))), (U, un("receive")), (U, NU))

# %% 8 orders
T("order and show-order", 8, 8,
  (O("ann",("tea",2),("jam",1)), o(1)), (O("bob",("jam",3)), o(2)), (SO(1), so8(1,"ann","open",("tea",2),("jam",1))), (SO(2), so8(2,"bob","open",("jam",3))), until=10)
T("show-order wants the whole number of an existing order", 8, 8,
  (SO(1), UO), (O("ann",("tea",2)), o(1)), (SO("1"), UO), (SO(1.0), UO), (SO(True), UO), (SO(0), UO), (SO(2), UO), (SO(-1), UO), (SO(None), UO), (SO([1]), UO), (c("show-order"), UO))
T("order customer and items are names", 8, 3,
  (O(" ANN ",(" Tea",2)), o(1)), (SO(1), so8(1,"ann","open",("tea",2))), (O("ann b",("tea",2)), bn("customer")),
  (c("order",lines=L([("tea",1)])), bn("customer")), (O("ann",("tea",1),("t!",1)), bn("item",line=2)), until=10)
T("order counts are amounts", 8, 4,
  (O("ann",("tea",0)), bc("count",line=1)), (O("ann",("tea",1),("jam",2.0)), bc("count",line=2)), (O("ann",("tea",1),("jam","2")), bc("count",line=2)),
  (O("ann",("tea",1000001)), bc("count",line=1)), (O("4",("tea",0)), bn("customer")), (O("ann",("tea",1000000)), o(1)))
T("order without a proper list", 8, 7,
  (c("order",customer="ann"), bl("lines")), (c("order",customer="ann",lines=[]), bl("lines")), (c("order",customer="ann",lines={}), bl("lines")),
  (c("order",customer="",lines=[]), bn("customer")), (c("order",customer="ann",lines=[{"item":"tea","count":1},7]), bn("item",line=2)))
T("a refused order uses up no number", 8, 7, (O("ann",("tea",1),("jam",0)), bc("count",line=2)), (SO(1), UO), (U, NU), (O("ann",("tea",1)), o(1)))
T("undo of an order frees its number", 8, 6,
  (O("ann",("tea",1)), o(1)), (O("bob",("tea",2)), o(2)), (U, un("order")), (SO(2), UO), (O("cid",("jam",3)), o(2)), (U, un("order")), (U, un("order")), (SO(1), UO), (O("dan",("tea",1)), o(1)))
T("show-order is no change for undo", 8, 6, (R("tea","shelf",1), n(1)), (SO(1), UO), (O("ann",("tea",1)), o(1)), (SO(9), UO), (U, un("order")), (U, un("receive")), (U, NU))

# %% 9 ship and cancel
T("ship empties places by name", 9, 9,
  (R("tea","shelf",2), n(2)), (R("tea","cellar",5), n(5)), (O("ann",("tea",6)), o(1)), (SH(1), tk(("tea","cellar",5),("tea","shelf",1))), (S("tea"), st(1,("shelf",1))), until=13)
T("ship goes line by line as shown", 9, 8,
  (R("tea","shelf",9), n(9)), (R("jam","shelf",9), n(9)), (O("ann",("tea",2),("jam",1),("tea",1)), o(1)), (SH(1), tk(("tea","shelf",3),("jam","shelf",1))),
  (P("shelf"), pl(("jam",8),("tea",6))))
T("ship without enough takes nothing and names the item", 9, 9,
  (R("jam","shelf",5), n(5)), (R("tea","shelf",1), n(1)), (R("tea","cellar",2), n(2)), (O("ann",("jam",2),("tea",4),("oil",1)), o(1)),
  (SH(1), e("not-enough",item="tea",have=3)), (I, it(("jam",5),("tea",3))), (R("tea","attic",1), n(1)), (SH(1), e("not-enough",item="oil",have=0)), (CA(1), o(1)))
T("a cancelled order still exists and is not open", 9, 9,
  (R("tea","shelf",5), n(5)), (O("ann",("tea",2)), o(1)), (CA(1), o(1)), (SO(1), so8(1,"ann","cancelled",("tea",2))), (SH(1), e("not-open",state="cancelled")),
  (CA(1), e("not-open",state="cancelled")), (O("bob",("tea",1)), o(2)), (S("tea"), st(5,("shelf",5))), until=10)
T("a shipped order can be neither shipped nor cancelled", 9, 9,
  (R("tea","shelf",2), n(2)), (O("ann",("tea",2)), o(1)), (SH(1), tk(("tea","shelf",2))), (SH(1), e("not-open",state="shipped")), (CA(1), e("not-open",state="shipped")),
  (SO(1), so8(1,"ann","shipped",("tea",2))), until=10)
T("ship and cancel want the whole number of an order", 9, 8,
  (O("ann",("tea",1)), o(1)), (SH("1"), UO), (SH(1.0), UO), (SH(True), UO), (SH(0), UO), (c("ship"), UO), (CA("1"), UO), (CA(1.0), UO), (CA(True), UO), (CA(2), UO), (c("cancel"), UO), (CA(1), o(1)))

# %% 10 minimum
T("take that makes an item low is answered with low", 10, 10,
  (R("tea","shelf",7), n(7)), (MN("tea",5), mn("tea",5)), (TK("tea","shelf",2), n(5)), (TK("tea","shelf",1), n(4,"tea")), (TK("tea","shelf",1), n(3)),
  (R("tea","shelf",2), n(5)), (TK("tea","shelf",1), n(4,"tea")))
T("minimum itself can make an item low", 10, 10,
  (MN("tea",5), mn("tea",5,"tea")), (MN("tea",8), mn("tea",8)), (MN("tea",0), mn("tea",0)), (MN("tea",1), mn("tea",1,"tea")), (S("tea"), st(0)))
T("undo names all items it makes low, sorted", 10, 10,
  (MN("tea",2), mn("tea",2,"tea")), (MN("jam",1), mn("jam",1,"jam")), (DL("shelf",("tea",5),("oil",1),("jam",2)), pcs(8)), (U, un("delivery","jam","tea")), (U, un("minimum")), (U, un("minimum")))
T("ship can make items low", 10, 10,
  (DL("shelf",("tea",5),("jam",5)), pcs(10)), (MN("tea",4), mn("tea",4)), (MN("jam",4), mn("jam",4)), (O("ann",("tea",2),("jam",2)), o(1)),
  (SH(1), {**tk(("tea","shelf",2),("jam","shelf",2)), "low":["jam","tea"]}), (U, un("ship")), until=16)
T("minimum item is a name", 10, 3, (MN(" TEA",2), mn("tea",2,"tea")), (MN("t a",2), bn("item")), (c("minimum",count=2), bn("item")), (MN("",-1), bn("item")))
T("minimum count goes from 0 to 1000000", 10, 4,
  (MN("tea",-1), bc("count")), (MN("tea",1000001), bc("count")), (MN("tea",0.0), bc("count")), (MN("tea",False), bc("count")), (MN("tea",None), bc("count")),
  (c("minimum",item="tea"), bc("count")), (MN("tea","3"), bc("count")), (MN("tea",0), mn("tea",0)), (MN("tea",1000000), mn("tea",1000000,"tea")))
T("setting the same minimum again is a change", 10, 6,
  (R("tea","shelf",5), n(5)), (MN("tea",3), mn("tea",3)), (MN("tea",3), mn("tea",3)), (U, un("minimum")), (TK("tea","shelf",3), n(2,"tea")), (U, un("take")), (U, un("minimum")),
  (TK("tea","shelf",3), n(2)))

# %% 11 prices
T("show-order shows prices and amounts", 11, 11,
  (PR("tea",250), pr("tea",250)), (PR("jam",99), pr("jam",99)), (O("ann",("tea",2),("oil",4),("jam",3)), o(1)),
  (SO(1), so(1,"ann","open",797,("tea",2,250,500),("oil",4,0,0),("jam",3,99,297))))
T("an order keeps the prices it was made with", 11, 11,
  (O("ann",("tea",2)), o(1)), (PR("tea",10), pr("tea",10)), (O("bob",("tea",2)), o(2)), (PR("tea",30), pr("tea",30)), (O("cid",("tea",2)), o(3)),
  (SO(1), so(1,"ann","open",0,("tea",2,0,0))), (SO(2), so(2,"bob","open",20,("tea",2,10,20))), (SO(3), so(3,"cid","open",60,("tea",2,30,60))))
T("joined entries are one line with one amount", 11, 8,
  (PR("tea",10), pr("tea",10)), (O("Ann",("tea",2),("jam",1),(" TEA",3)), o(1)), (SO(1), so(1,"ann","open",50,("tea",5,10,50),("jam",1,0,0))))
T("price item is a name", 11, 3, (PR("Tea ",5), pr("tea",5)), (PR("tea!",5), bn("item")), (c("price",price=0), bn("item")), (O("ann",("TEA",1)), o(1)), (SO(1), so(1,"ann","open",5,("tea",1,5,5))))
T("a price is an amount under its own field", 11, 4,
  (PR("tea",0), bc("price")), (PR("tea",2.5), bc("price")), (PR("tea",3.0), bc("price")), (PR("tea","3"), bc("price")), (PR("tea",True), bc("price")), (PR("tea",1000001), bc("price")),
  (c("price",item="tea",count=3), bc("price")), (PR("tea",1000000), pr("tea",1000000)))
T("undo of a price, also of the same price again", 11, 6,
  (PR("tea",10), pr("tea",10)), (PR("tea",20), pr("tea",20)), (PR("tea",20), pr("tea",20)), (U, un("price")), (O("ann",("tea",1)), o(1)), (SO(1), so(1,"ann","open",20,("tea",1,20,20))),
  (U, un("order")), (U, un("price")), (O("ann",("tea",1)), o(1)), (SO(1), so(1,"ann","open",10,("tea",1,10,10))))

# %% 12 limits
T("receive into a full place is refused", 12, 12,
  (LM("shelf",10), lm("shelf",10)), (R("tea","shelf",7), n(7)), (R("jam","shelf",4), e("place-full",room=3)), (R("jam","shelf",3), n(3)), (R("tea","shelf",1), e("place-full",room=0)),
  (R("tea","cellar",50), n(50)), (P("shelf"), pl(("jam",3),("tea",7))))
T("a limit below the content moves nothing and leaves no room", 12, 12,
  (R("tea","shelf",7), n(7)), (LM("shelf",5), lm("shelf",5)), (S("tea"), st(7,("shelf",7))), (R("tea","shelf",1), e("place-full",room=0)), (TK("tea","shelf",3), n(4)),
  (R("tea","shelf",2), e("place-full",room=1)), (LM("shelf",6), lm("shelf",6)), (R("tea","shelf",2), n(6)))
T("move into a full place is refused after the other checks", 12, 12,
  (LM("shelf",4), lm("shelf",4)), (R("jam","shelf",3), n(3)), (R("tea","cellar",5), n(5)), (MV("tea","cellar","shelf",2), e("place-full",room=1)), (MV("tea","cellar","shelf",6), e("not-enough",have=5)),
  (MV("jam","shelf","shelf",3), SP), (S("tea"), st(5,("cellar",5))), (MV("tea","cellar","shelf",1), ft(4,1)))
T("a delivery that does not fit names the line and its room", 12, 7,
  (LM("shelf",5), lm("shelf",5)), (DL("shelf",("tea",3),("jam",4),("oil",1)), e("place-full",room=2,line=2)), (P("shelf"), ok([])), (DL("shelf",("tea",6)), e("place-full",room=5,line=1)),
  (DL("shelf",("tea",3),("jam",2)), pcs(5)))
T("a wrong later entry is reported before a full place", 12, 4, (LM("shelf",5), lm("shelf",5)), (DL("shelf",("tea",9),("jam",0)), bc("count",line=2)), (P("shelf"), ok([])))
T("undo is not stopped by a limit", 12, 12,
  (R("tea","shelf",7), n(7)), (LM("shelf",3), lm("shelf",3)), (TK("tea","shelf",6), n(1)), (U, un("take")), (S("tea"), st(7,("shelf",7))), (MV("tea","shelf","cellar",7), ft(0,7)), (U, un("move")),
  (S("tea"), st(7,("shelf",7))))
T("limit place is a name", 12, 3, (LM(" Shelf ",2), lm("shelf",2)), (R("tea","SHELF",3), e("place-full",room=2)), (LM("9",2), bn("place")), (LM(None,0), bn("place")))
T("limit count is an amount", 12, 4,
  (LM("shelf",0), bc("count")), (LM("shelf",2.0), bc("count")), (LM("shelf","2"), bc("count")), (LM("shelf",True), bc("count")), (LM("shelf",1000001), bc("count")), (c("limit",place="shelf"), bc("count")),
  (R("tea","shelf",9), n(9)))
T("undo of a limit brings back the old one, also when set to the same", 12, 6,
  (LM("shelf",2), lm("shelf",2)), (LM("shelf",2), lm("shelf",2)), (LM("shelf",9), lm("shelf",9)), (U, un("limit")), (R("tea","shelf",3), e("place-full",room=2)), (U, un("limit")),
  (R("tea","shelf",3), e("place-full",room=2)), (U, un("limit")), (R("tea","shelf",3), n(3)))

# %% 13 returns
T("return puts pieces into any place and counts what is left", 13, 13,
  (R("tea","shelf",5), n(5)), (O("ann",("tea",2),("jam",1),("tea",2)), o(1)), (R("jam","shelf",1), n(1)), (SH(1), tk(("tea","shelf",4),("jam","shelf",1))),
  (RT(1,"tea",1,"cellar"), left(3)), (RT(1,"tea",4,"cellar"), e("too-many",left=3)), (RT(1,"tea",3,"shelf"), left(0)), (RT(1,"tea",1,"shelf"), e("too-many",left=0)),
  (RT(1,"oil",1,"shelf"), e("too-many",left=0)), (S("tea"), st(5,("cellar",1),("shelf",4))), (SO(1), so(1,"ann","shipped",0,("tea",4,0,0),("jam",1,0,0))))
T("return only from a shipped order", 13, 13,
  (O("ann",("tea",2)), o(1)), (RT(1,"tea",1,"shelf"), e("not-shipped",state="open")), (RT(1,"oil",9,"shelf"), e("not-shipped",state="open")), (CA(1), o(1)), (RT(1,"tea",1,"shelf"), e("not-shipped",state="cancelled")), (S("tea"), st(0)))
T("return wants the whole number of an order", 13, 8,
  (R("tea","shelf",2), n(2)), (O("ann",("tea",2)), o(1)), (SH(1), tk(("tea","shelf",2))), (RT("1","tea",1,"shelf"), UO), (RT(1.0,"tea",1,"shelf"), UO), (RT(True,"tea",1,"shelf"), UO), (RT(0,"tea",1,"shelf"), UO),
  (RT(2,"tea",1,"shelf"), UO), (c("return",item="tea",count=1,place="shelf"), UO), (S("tea"), st(0)))
T("return item and place are names", 13, 3,
  (R("tea","shelf",2), n(2)), (O("ann",("tea",2)), o(1)), (SH(1), tk(("tea","shelf",2))), (RT(1," TEA",1,"Cellar "), left(1)), (S("tea"), st(1,("cellar",1))),
  (RT(1,"t a",1,"5"), bn("item")), (RT(1,"tea",1,"5"), bn("place")))
T("return checks item, count and place before the order", 13, 4,
  (RT(7,"4",0,"4"), bn("item")), (RT(7,"tea",0,"4"), bc("count")), (RT(7,"tea",1,"4"), bn("place")), (RT(7,"tea",1.0,"shelf"), bc("count")), (RT(7,"tea",True,"shelf"), bc("count")),
  (RT(7,"tea",1000001,"shelf"), bc("count")), (RT(7,"tea",1,"shelf"), UO))
T("return into a full place is refused after its other checks", 13, 12,
  (R("tea","cellar",4), n(4)), (O("ann",("tea",4)), o(1)), (SH(1), tk(("tea","cellar",4))), (LM("shelf",3), lm("shelf",3)), (R("jam","shelf",1), n(1)), (RT(1,"tea",3,"shelf"), e("place-full",room=2)),
  (RT(1,"tea",5,"shelf"), e("too-many",left=4)), (RT(1,"tea",2,"shelf"), left(2)), (P("shelf"), pl(("jam",1),("tea",2))))
T("undo of a return", 13, 6,
  (R("tea","shelf",3), n(3)), (O("ann",("tea",3)), o(1)), (SH(1), tk(("tea","shelf",3))), (RT(1,"tea",2,"shelf"), left(1)), (U, un("return")), (S("tea"), st(0)), (RT(1,"tea",3,"shelf"), left(0)))
T("undo of a return can make an item low", 13, 10,
  (R("tea","shelf",3), n(3)), (O("ann",("tea",3)), o(1)), (SH(1), tk(("tea","shelf",3))), (MN("tea",2), mn("tea",2,"tea")), (RT(1,"tea",2,"shelf"), left(1)), (U, un("return","tea")))

# %% 14 ship order
T("ship empties the place with the fewest pieces first", 14, 14,
  (R("tea","attic",9), n(9)), (R("tea","cellar",10), n(10)), (R("tea","shelf",2), n(2)), (O("ann",("tea",12)), o(1)), (SH(1), tk(("tea","shelf",2),("tea","attic",9),("tea","cellar",1))), (S("tea"), st(9,("cellar",9))))
T("ship sorts places with equally many by name", 14, 14,
  (R("tea","shelf",2), n(2)), (R("tea","cellar",2), n(2)), (R("tea","attic",3), n(3)), (O("ann",("tea",5)), o(1)), (SH(1), tk(("tea","cellar",2),("tea","shelf",2),("tea","attic",1))))
T("ship chooses the places for each line by that item alone", 14, 14,
  (R("tea","attic",1), n(1)), (R("tea","shelf",2), n(2)), (R("jam","attic",10), n(10)), (R("jam","shelf",3), n(3)), (O("ann",("tea",2),("jam",4)), o(1)),
  (SH(1), tk(("tea","attic",1),("tea","shelf",1),("jam","shelf",3),("jam","attic",1))))

# %% 15 redo
T("redo brings changes back one by one", 15, 15,
  (R("tea","shelf",5), n(5)), (TK("tea","shelf",2), n(3)), (U, un("take")), (U, un("receive")), (RD, rd("receive")), (S("tea"), st(5,("shelf",5))), (RD, rd("take")), (S("tea"), st(3,("shelf",3))),
  (RD, NR), (U, un("take")), (S("tea"), st(5,("shelf",5))))
T("a new change ends redo", 15, 15, (R("tea","shelf",5), n(5)), (U, un("receive")), (R("jam","shelf",1), n(1)), (RD, NR), (I, it(("jam",1))), (U, un("receive")), (RD, rd("receive")), (I, it(("jam",1))))
T("questions and errors do not end redo", 15, 15,
  (R("tea","shelf",5), n(5)), (U, un("receive")), (S("tea"), st(0)), (P("shelf"), ok([])), (I, ok([])), (SO(1), UO), (TK("tea","shelf",1), e("not-enough",have=0)), (U, NU), (c("sell"), e("unknown-command")),
  (RD, rd("receive")), (S("tea"), st(5,("shelf",5))))
T("redo of setting the same value is a change", 15, 6, (PR("tea",5), pr("tea",5)), (PR("tea",5), pr("tea",5)), (U, un("price")), (RD, rd("price")), (U, un("price")), (U, un("price")), (U, NU), (RD, rd("price")), (RD, rd("price")), (RD, NR))
T("redo of order, ship and return", 15, 15,
  (R("tea","shelf",3), n(3)), (O("ann",("tea",3)), o(1)), (SH(1), tk(("tea","shelf",3))), (RT(1,"tea",1,"attic"), left(2)), (U, un("return")), (U, un("ship")), (U, un("order")), (RD, rd("order")), (RD, rd("ship")), (RD, rd("return")),
  (RT(1,"tea",3,"attic"), e("too-many",left=2)), (S("tea"), st(1,("attic",1))))
T("redo can make an item low", 15, 10,
  (R("tea","shelf",5), n(5)), (MN("tea",4), mn("tea",4)), (TK("tea","shelf",3), n(2,"tea")), (U, un("take")), (RD, rd("take","tea")), (U, un("take")), (U, un("minimum")), (RD, rd("minimum")), (RD, rd("take","tea")))

# %% 16 kits
T("build takes the parts and puts the kits", 16, 16,
  (RC("box",("tea",2),("jam",1)), rc("box",2)), (DL("shelf",("tea",7),("jam",3)), pcs(10)), (B("box","shelf",2), n(2)), (P("shelf"), pl(("box",2),("jam",1),("tea",3))), (B("box","shelf",1), n(3)), (I, it(("box",3),("tea",1))))
T("build without recipe or enough parts", 16, 16,
  (B("box","shelf",1), e("no-recipe")), (RC("box",("tea",2),("jam",1)), rc("box",2)), (DL("shelf",("tea",4)), pcs(4)), (R("jam","cellar",9), n(9)), (B("box","shelf",3), e("not-enough",item="tea",have=4)),
  (B("box","shelf",2), e("not-enough",item="jam",have=0)), (I, it(("jam",9),("tea",4))))
T("recipe parts for one item are joined", 16, 16,
  (RC("box",("tea",1),("jam",1),("TEA",2)), rc("box",2)), (DL("shelf",("tea",5),("jam",5)), pcs(10)), (B("box","shelf",2), e("not-enough",item="tea",have=5)), (B("box","shelf",1), n(1)), (P("shelf"), pl(("box",1),("jam",4),("tea",2))))
T("a new recipe replaces the old one", 16, 16, (RC("box",("tea",1),("jam",1)), rc("box",2)), (RC("box",("oil",2)), rc("box",1)), (R("oil","shelf",4), n(4)), (B("box","shelf",2), n(2)), (I, it(("box",2))))
T("a recipe naming the kit itself is refused with its line", 16, 7,
  (RC("box",("tea",1),(" Box",1)), e("own-part",line=2)), (RC("box",("box",1)), e("own-part",line=1)), (U, NU), (B("box","shelf",1), e("no-recipe")))
T("all recipe fields are checked before own-part", 16, 4, (RC("box",("box",1),("tea",0)), bc("count",line=2)), (RC("box",("box",1),("t a",1)), bn("item",line=2)), (RC("box",("box",0)), bc("count",line=1)))
T("recipe without a proper list", 16, 7,
  (c("recipe",kit="box"), bl("parts")), (c("recipe",kit="box",parts=[]), bl("parts")), (c("recipe",kit="box",parts="tea"), bl("parts")), (c("recipe",kit="box",lines=L([("tea",1)])), bl("parts")),
  (c("recipe",kit="4",parts=[]), bn("kit")), (c("recipe",kit="box",parts=[{"item":"tea","count":1},[]]), bn("item",line=2)))
T("build has the room its parts leave", 16, 12, (RC("box",("tea",2)), rc("box",1)), (R("tea","shelf",4), n(4)), (LM("shelf",4), lm("shelf",4)), (B("box","shelf",2), n(2)), (P("shelf"), pl(("box",2))))
T("build in a place over its limit is refused", 16, 12,
  (RC("box",("tea",2)), rc("box",1)), (R("tea","shelf",10), n(10)), (LM("shelf",3), lm("shelf",3)), (B("box","shelf",1), e("place-full",room=0)), (B("box","shelf",4), e("place-full",room=1)), (B("box","shelf",6), e("not-enough",item="tea",have=10)),
  (P("shelf"), pl(("tea",10))))
T("setting the same recipe again is a change", 16, 6, (RC("box",("tea",1)), rc("box",1)), (RC("box",("tea",1)), rc("box",1)), (U, un("recipe")), (B("box","shelf",1), e("not-enough",item="tea",have=0)), (U, un("recipe")), (B("box","shelf",1), e("no-recipe")), (U, NU))
T("build can make its parts low", 16, 10,
  (RC("box",("tea",2),("jam",1)), rc("box",2)), (DL("shelf",("tea",5),("jam",3)), pcs(8)), (MN("tea",4), mn("tea",4)), (MN("jam",3), mn("jam",3)), (MN("box",1), mn("box",1,"box")), (B("box","shelf",1), n(1,"jam","tea")), (U, un("build","box")), (RD, rd("build","jam","tea")))
T("kits are ordered, shipped and returned like any item", 16, 14,
  (RC("box",("tea",1)), rc("box",1)), (R("tea","attic",3), n(3)), (R("tea","shelf",2), n(2)), (B("box","attic",3), n(3)), (B("box","shelf",2), n(2)), (O("ann",("box",4)), o(1)), (SH(1), tk(("box","shelf",2),("box","attic",2))),
  (RT(1,"box",1,"shelf"), left(3)), (I, it(("box",2))))

# %% 17 open orders and low
T("an order can make items low", 17, 17,
  (DL("shelf",("tea",10),("jam",3)), pcs(13)), (MN("tea",5), mn("tea",5)), (MN("jam",1), mn("jam",1)), (O("ann",("tea",5)), o(1)), (O("bob",("jam",3),("oil",9),("tea",1)), o(2,"jam","tea")), (O("cid",("tea",50)), o(3)))
T("shipping an order gives no warning any more", 17, 17,
  (R("tea","shelf",10), n(10)), (MN("tea",5), mn("tea",5)), (O("ann",("tea",6)), o(1,"tea")), (SH(1), tk(("tea","shelf",6))), (R("tea","shelf",1), n(5)), (TK("tea","shelf",1), n(4,"tea")))
T("a cancelled order does not count for low", 17, 17,
  (R("tea","shelf",10), n(10)), (MN("tea",5), mn("tea",5)), (O("ann",("tea",6)), o(1,"tea")), (CA(1), o(1)), (TK("tea","shelf",5), n(5)), (U, un("take")), (U, un("cancel","tea")), (RD, rd("cancel")))
T("take and minimum count open orders for low", 17, 10,
  (R("tea","shelf",10), n(10)), (O("ann",("tea",6)), o(1)), (MN("tea",4), mn("tea",4)), (TK("tea","shelf",1), n(9,"tea")), (MN("tea",3), mn("tea",3)), (MN("tea",4), mn("tea",4,"tea")))
T("undo and redo of an order and low", 17, 15,
  (R("tea","shelf",4), n(4)), (MN("tea",2), mn("tea",2)), (O("ann",("tea",3)), o(1,"tea")), (U, un("order")), (RD, rd("order","tea")), (R("tea","shelf",1), n(5)), (U, un("receive","tea")))
T("an item without a minimum is not low through orders", 17, 10, (O("ann",("tea",5)), o(1)), (MN("tea",3), mn("tea",3,"tea")), (MN("tea",0), mn("tea",0)), (O("bob",("tea",5)), o(2)))

# %% 18 close-place
T("close-place moves everything", 18, 18,
  (DL("cellar",("tea",5),("jam",2)), pcs(7)), (R("tea","shelf",1), n(1)), (CP("cellar","shelf"), mv(("jam",2),("tea",5))), (P("cellar"), ok([])), (P("shelf"), pl(("jam",2),("tea",6))), (CP("cellar","shelf"), mv()))
T("close-place of an empty place removes its limit and is a change", 18, 6, (LM("cellar",2), lm("cellar",2)), (CP("cellar","shelf"), mv()), (R("tea","cellar",3), n(3)), (U, un("receive")), (U, un("close-place")), (R("tea","cellar",3), e("place-full",room=2)))
T("close-place to the same place is refused", 18, 18, (CP("shelf","shelf"), SP), (R("tea","shelf",3), n(3)), (LM("shelf",1), lm("shelf",1)), (CP(" Shelf","SHELF"), SP), (R("tea","shelf",1), e("place-full",room=0)))
T("close-place into a full place is refused and changes nothing", 18, 12,
  (LM("shelf",6), lm("shelf",6)), (LM("cellar",4), lm("cellar",4)), (R("oil","shelf",3), n(3)), (DL("cellar",("tea",2),("jam",2)), pcs(4)), (CP("cellar","shelf"), e("place-full",room=3)), (P("cellar"), pl(("jam",2),("tea",2))), (P("shelf"), pl(("oil",3))),
  (R("tea","cellar",1), e("place-full",room=0)), (TK("tea","cellar",1), n(1)), (CP("cellar","shelf"), mv(("jam",2),("tea",1))))
T("undo of close-place restores places and limit", 18, 6,
  (R("tea","cellar",3), n(3)), (LM("cellar",3), lm("cellar",3)), (R("tea","shelf",1), n(1)), (CP("cellar","shelf"), mv(("tea",3))), (U, un("close-place")), (S("tea"), st(4,("cellar",3),("shelf",1))), (R("tea","cellar",1), e("place-full",room=0)))
T("redo of close-place", 18, 15, (LM("cellar",3), lm("cellar",3)), (R("tea","cellar",3), n(3)), (CP("cellar","shelf"), mv(("tea",3))), (U, un("close-place")), (RD, rd("close-place")), (S("tea"), st(3,("shelf",3))), (R("tea","cellar",4), n(4)), (RD, NR))
T("close-place of an empty place ends redo", 18, 15, (R("tea","shelf",1), n(1)), (U, un("receive")), (CP("shelf","shelf"), SP), (CP("cellar","attic"), mv()), (RD, NR))
T("close-place never makes an item low", 18, 10, (R("tea","cellar",3), n(3)), (MN("tea",3), mn("tea",3)), (CP("cellar","shelf"), mv(("tea",3))), (U, un("close-place")), (TK("tea","cellar",1), n(2,"tea")))

# %% 19 discount
T("discount applies from the given count and rounds", 19, 19,
  (PR("tea",33), pr("tea",33)), (DC("tea",10,15), dc("tea",10,15)), (O("ann",("tea",11)), o(1)), (O("bob",("tea",9)), o(2)), (O("cid",("tea",10)), o(3)),
  (SO(1), so(1,"ann","open",309,("tea",11,33,309))), (SO(2), so(2,"bob","open",297,("tea",9,33,297))), (SO(3), so(3,"cid","open",281,("tea",10,33,281))))
T("half a cent is rounded upwards and the order sums rounded lines", 19, 19,
  (PR("tea",5), pr("tea",5)), (PR("jam",1), pr("jam",1)), (DC("tea",1,50), dc("tea",1,50)), (DC("jam",1,50), dc("jam",1,50)), (O("ann",("tea",1),("jam",1)), o(1)), (SO(1), so(1,"ann","open",4,("tea",1,5,3),("jam",1,1,1))))
T("joined entries reach the discount together", 19, 8, (PR("tea",100), pr("tea",100)), (DC("tea",10,10), dc("tea",10,10)), (O("ann",("tea",6),("jam",1),("tea",4)), o(1)), (SO(1), so(1,"ann","open",900,("tea",10,100,900),("jam",1,0,0))))
T("a new discount replaces the old one and 0 removes it", 19, 19,
  (PR("tea",100), pr("tea",100)), (DC("tea",2,50), dc("tea",2,50)), (DC("tea",5,10), dc("tea",5,10)), (O("ann",("tea",4)), o(1)), (O("bob",("tea",5)), o(2)), (DC("tea",1,0), dc("tea",1,0)), (O("cid",("tea",5)), o(3)),
  (SO(1), so(1,"ann","open",400,("tea",4,100,400))), (SO(2), so(2,"bob","open",450,("tea",5,100,450))), (SO(3), so(3,"cid","open",500,("tea",5,100,500))))
T("an order keeps its discount and price", 19, 19,
  (PR("tea",100), pr("tea",100)), (O("ann",("tea",2)), o(1)), (DC("tea",1,100), dc("tea",1,100)), (O("bob",("tea",2)), o(2)), (DC("tea",1,50), dc("tea",1,50)), (PR("tea",10), pr("tea",10)),
  (SO(1), so(1,"ann","open",200,("tea",2,100,200))), (SO(2), so(2,"bob","open",0,("tea",2,100,0))))
T("discount item is a name", 19, 3, (DC(" TEA",2,10), dc("tea",2,10)), (DC("t a",0,101), bn("item")), (c("discount",from_=1,percent=1), bn("item")), (PR("tea",10), pr("tea",10)), (O("ann",("Tea",2)), o(1)), (SO(1), so(1,"ann","open",18,("tea",2,10,18))))
T("the from of a discount is an amount", 19, 4,
  (DC("tea",0,10), bc("from")), (DC("tea",1000001,10), bc("from")), (DC("tea",2.0,10), bc("from")), (DC("tea","shelf",10), bc("from")), (DC("tea",True,10), bc("from")), (c("discount",item="tea",percent=10), bc("from")), (DC("tea",0,101), bc("from")), (DC("tea",0,0), bc("from")), (DC("tea",1000000,10), dc("tea",1000000,10)))
T("percent goes from 0 to 100", 19, 4,
  (DC("tea",1,101), bc("percent")), (DC("tea",1,-1), bc("percent")), (DC("tea",1,10.0), bc("percent")), (DC("tea",1,"10"), bc("percent")), (DC("tea",1,False), bc("percent")), (DC("tea",1,None), bc("percent")), (c("discount",item="tea",from_=1), bc("percent")), (U, NU), (DC("tea",1,100), dc("tea",1,100)), (DC("tea",1,0), dc("tea",1,0)))
T("undo and redo of a discount", 19, 6,
  (PR("tea",100), pr("tea",100)), (DC("tea",1,10), dc("tea",1,10)), (DC("tea",1,10), dc("tea",1,10)), (U, un("discount")), (O("ann",("tea",1)), o(1)), (SO(1), so(1,"ann","open",90,("tea",1,100,90))), (U, un("order")), (U, un("discount")), (O("bob",("tea",1)), o(1)), (SO(1), so(1,"bob","open",100,("tea",1,100,100))))
T("redo of a discount and a new discount ending redo", 19, 15,
  (PR("tea",100), pr("tea",100)), (DC("tea",1,10), dc("tea",1,10)), (U, un("discount")), (DC("tea",0,10), bc("from")), (RD, rd("discount")), (O("ann",("tea",1)), o(1)), (SO(1), so(1,"ann","open",90,("tea",1,100,90))), (U, un("order")), (DC("jam",1,0), dc("jam",1,0)), (RD, NR))

# %% 20 needed
T("needed adds open orders and minimum and subtracts the stock", 20, 20,
  (MN("jam",3), mn("jam",3,"jam")), (O("ann",("tea",4)), o(1)), (O("bob",("oil",1)), o(2)), (O("cid",("tea",3),("oil",1),("tea",1)), o(3)), (R("tea","shelf",3), n(3)), (R("tea","cellar",1), n(1)), (R("oil","shelf",2), n(2)),
  (ND, nd(("jam",3,[]),("tea",4,[1,3]))))
T("needed with nothing to buy", 20, 17, (ND, ok([])), (R("tea","shelf",5), n(5)), (MN("tea",2), mn("tea",2)), (O("ann",("tea",3)), o(1)), (ND, ok([])), (O("bob",("tea",3)), o(2,"tea")), (ND, nd(("tea",3,[1,2]))))
T("needed leaves out shipped and cancelled orders", 20, 20,
  (R("tea","shelf",2), n(2)), (O("ann",("tea",2)), o(1)), (O("bob",("tea",7)), o(2)), (O("cid",("tea",1)), o(3)), (ND, nd(("tea",8,[1,2,3]))), (SH(1), tk(("tea","shelf",2))), (CA(2), o(2)), (ND, nd(("tea",1,[3]))))
T("needed lists a kit but not its parts", 20, 20, (RC("box",("tea",2)), rc("box",1)), (O("ann",("box",3)), o(1)), (R("tea","shelf",9), n(9)), (ND, nd(("box",3,[1]))), (TK("tea","shelf",9), n(0)), (ND, nd(("box",3,[1]))))
T("needed is no change for undo and redo", 20, 6, (O("ann",("tea",2)), o(1)), (ND, nd(("tea",2,[1]))), (U, un("order")), (ND, ok([])), (RD, rd("order")), (ND, nd(("tea",2,[1]))), (RD, NR), (U, un("order")), (U, NU))
T("needed shows small names sorted by character codes", 20, 3, (O("Ann",("AB",1),(" A1",2),("a-B ",3)), o(1)), (ND, nd(("a-b",3,[1]),("a1",2,[1]),("ab",1,[1]))))

# %% more pairs of an older rule and a newer thing
T("undo of a ship", 9, 6, (R("tea","shelf",3), n(3)), (O("ann",("tea",2)), o(1)), (SH(1), tk(("tea","shelf",2))), (U, un("ship")), (S("tea"), st(3,("shelf",3))), (CA(1), o(1)))
T("undo of a cancel", 9, 6, (R("tea","shelf",3), n(3)), (O("ann",("tea",2)), o(1)), (CA(1), o(1)), (U, un("cancel")), (SH(1), tk(("tea","shelf",2))), (S("tea"), st(1,("shelf",1))))
T("shipped out items are listed nowhere", 9, 5, (DL("shelf",("tea",2),("jam",1)), pcs(3)), (O("ann",("tea",2)), o(1)), (SH(1), tk(("tea","shelf",2))), (P("shelf"), pl(("jam",1))), (I, it(("jam",1))), (S("tea"), st(0)))
T("a new order after redo of an order gets the next number", 15, 8, (O("ann",("tea",1)), o(1)), (U, un("order")), (RD, rd("order")), (O("bob",("tea",1)), o(2)), (SO(1), {"ok":{"order":1,"customer":"ann","state":"open","lines":[{"item":"tea","count":1,"price":0,"amount":0}],"amount":0}}))
T("redo of an order keeps its prices", 15, 11, (PR("tea",10), pr("tea",10)), (O("ann",("tea",2)), o(1)), (PR("tea",30), pr("tea",30)), (U, un("price")), (U, un("order")), (RD, rd("order")), (RD, rd("price")), (SO(1), so(1,"ann","open",20,("tea",2,10,20))))
T("recipe kit and parts are trimmed and made small", 16, 3, (RC(" BOX",(" Tea",1)), rc("box",1)), (R("tea","shelf",2), n(2)), (B("box","shelf",1), n(1)), (P("shelf"), pl(("box",1),("tea",1))))
T("build kit and place are trimmed and made small", 16, 3, (RC("box",("tea",1)), rc("box",1)), (R("tea","shelf",2), n(2)), (B("Box "," SHELF",1), n(1)), (S("box"), st(1,("shelf",1))))
T("wrong names of recipe", 16, 3, (RC("b x",("t a",1)), bn("kit")), (c("recipe",parts=L([("tea",1)])), bn("kit")), (RC("box",("tea",1),("",1)), bn("item",line=2)), (RC("box",("4",0)), bn("item",line=1)))
T("wrong names of build", 16, 3, (B("b x","4",0), bn("kit")), (B("box","4",0), bn("place")), (c("build",kit="box",count=1), bn("place")), (c("build",place="shelf",count=1), bn("kit")))
T("recipe counts are amounts", 16, 4, (RC("box",("tea",0)), bc("count",line=1)), (RC("box",("jam",1),("tea",1.0)), bc("count",line=2)), (RC("box",("tea",1000001)), bc("count",line=1)), (RC("box",("tea",True)), bc("count",line=1)), (RC("box",("tea",1000000)), rc("box",1)))
T("build count is an amount and checked before the recipe", 16, 4, (B("box","shelf",0), bc("count")), (B("box","shelf",1.0), bc("count")), (B("box","shelf","1"), bc("count")), (B("box","shelf",True), bc("count")), (B("box","shelf",1000001), bc("count")), (c("build",kit="box",place="shelf"), bc("count")), (B("box","shelf",1), e("no-recipe")))
T("undo of a replaced recipe brings back the old one", 16, 6, (R("tea","shelf",3), n(3)), (RC("box",("tea",1)), rc("box",1)), (RC("box",("tea",3)), rc("box",1)), (U, un("recipe")), (B("box","shelf",3), n(3)))
T("undo of a build", 16, 6, (RC("box",("tea",1),("jam",2)), rc("box",2)), (DL("shelf",("tea",3),("jam",4)), pcs(7)), (B("box","shelf",2), n(2)), (U, un("build")), (P("shelf"), pl(("jam",4),("tea",3))), (S("box"), st(0)))
T("a refused build takes no part", 16, 7, (RC("box",("tea",1),("jam",2)), rc("box",2)), (DL("shelf",("tea",3),("jam",1)), pcs(4)), (B("box","shelf",1), e("not-enough",item="jam",have=1)), (P("shelf"), pl(("jam",1),("tea",3))), (U, un("delivery")))
T("redo of a recipe", 16, 15, (RC("box",("tea",1)), rc("box",1)), (U, un("recipe")), (B("box","shelf",1), e("no-recipe")), (RD, rd("recipe")), (B("box","shelf",1), e("not-enough",item="tea",have=0)), (RD, NR))
T("redo of a build", 16, 15, (RC("box",("tea",2)), rc("box",1)), (R("tea","shelf",5), n(5)), (B("box","shelf",2), n(2)), (U, un("build")), (RD, rd("build")), (P("shelf"), pl(("box",2),("tea",1))), (U, un("build")), (P("shelf"), pl(("tea",5))))
T("a build ends redo, a refused one does not", 16, 15, (RC("box",("tea",1)), rc("box",1)), (R("tea","shelf",2), n(2)), (R("jam","shelf",1), n(1)), (U, un("receive")), (B("box","shelf",3), e("not-enough",item="tea",have=2)), (RD, rd("receive")), (U, un("receive")), (B("box","shelf",1), n(1)), (RD, NR))
T("a kit has its own price in an order", 16, 11, (RC("box",("tea",2)), rc("box",1)), (PR("tea",100), pr("tea",100)), (O("ann",("box",2)), o(1)), (PR("box",150), pr("box",150)), (O("bob",("box",2)), o(2)), (SO(1), so(1,"ann","open",0,("box",2,0,0))), (SO(2), so(2,"bob","open",300,("box",2,150,300))))
T("a place whose parts are used up is not listed", 16, 1, (RC("box",("tea",2)), rc("box",1)), (R("tea","shelf",2), n(2)), (R("tea","cellar",1), n(1)), (B("box","shelf",1), n(1)), (S("tea"), st(1,("cellar",1))), (S("box"), st(1,("shelf",1))))
T("wrong names of close-place", 18, 3, (CP("c 1","s 1"), bn("place")), (CP("cellar","s 1"), bn("to")), (c("close-place",place="cellar"), bn("to")), (c("close-place",to="shelf"), bn("place")))
T("close-place names are trimmed and made small", 18, 3, (R("tea","cellar",1), n(1)), (CP(" CELLAR","Shelf "), mv(("tea",1))), (S("tea"), st(1,("shelf",1))))
T("ship after close-place takes the fewest first", 18, 14, (R("tea","attic",3), n(3)), (R("tea","cellar",2), n(2)), (R("tea","shelf",4), n(4)), (CP("cellar","attic"), mv(("tea",2))), (O("ann",("tea",5)), o(1)), (SH(1), tk(("tea","shelf",4),("tea","attic",1))))
T("close-place that just fits is allowed", 18, 12, (LM("shelf",5), lm("shelf",5)), (R("tea","shelf",2), n(2)), (DL("cellar",("tea",2),("jam",1)), pcs(3)), (CP("cellar","shelf"), mv(("jam",1),("tea",2))), (R("tea","shelf",1), e("place-full",room=0)))
T("a return leaves the discounted order as it was", 19, 13, (R("tea","shelf",2), n(2)), (PR("tea",100), pr("tea",100)), (DC("tea",2,10), dc("tea",2,10)), (O("ann",("tea",2)), o(1)), (SH(1), tk(("tea","shelf",2))), (RT(1,"tea",1,"shelf"), left(1)), (SO(1), so(1,"ann","shipped",180,("tea",2,100,180))))
T("a discount call does not name items that are low already", 19, 10, (MN("tea",2), mn("tea",2,"tea")), (DC("tea",1,10), dc("tea",1,10)), (U, un("discount")), (RD, rd("discount")))
T("needed follows undo of a minimum and a cancel", 20, 6, (MN("tea",2), mn("tea",2,"tea")), (O("ann",("jam",3)), o(1)), (CA(1), o(1)), (ND, nd(("tea",2,[]))), (U, un("cancel")), (ND, nd(("jam",3,[1]),("tea",2,[]))), (U, un("order")), (U, un("minimum")), (ND, ok([])))

with open("tests.jsonl", "w", encoding="utf-8") as f:
    for t in tests: f.write(json.dumps(t) + "\n")
same = sum(t["rule"] == t["since"] for t in tests)
print(len(tests), "tests,", same, "with rule = since")
