from kit import statement


def created(count):
    return [{"do": "create", "title": "a"} for _ in range(count)]


def do(name, item, **fields):
    return {"do": name, "item": item, **fields}


def merge(item, into):
    return do("merge", item, into=into)


def errors(answers):
    return [answer.get("error") for answer in answers]


merging = statement(
    "merging",
    "`merge` with `item` and `into`, both numbers of items, is for two items that turned out to be the same; it answers "
    "only `ok`. `item` and `into` with the same value are refused with `bad_value` (also when no item has that number); "
    "a missing or unknown `into` is refused with `unknown_item`, like `item`. Neither of the two may be done, "
    "otherwise `wrong_state`. The command then does all of this at once: (1) `into` gets the labels of `item` in "
    "addition to its own; `item` keeps its labels. (2) Every part of `item`, done or not, becomes a part of `into`. "
    "(3) Every item that waits for `item`, done or not, waits for `into` instead: `item` leaves its `blocked_by` and "
    "`into` is in it once. (4) `item` waits for nothing any more (its `blocked_by` is empty) and becomes `done`; so it "
    "is closed also when it was waiting or had open parts. Nothing else changes: `into` does not get the blockers of "
    "`item`, and both keep their title, priority, assignee, estimate and `parent`. It is refused with `cycle` when an "
    "item would so wait for itself (that is, `into` waits for `item`, directly or over other items) or be a part of "
    "itself (that is, `into` is a part of `item`, directly or over other items). That `item` waits for `into` or is a "
    "part of it is no hindrance. On archived items see `archived_refused`.")


@merging.case()
def the_second_item_takes_over_and_the_first_is_done(run):
    # 3 is a done part of 1, 4 an open one; 5 waits for 1 and 2, 6 for 1; 1 waits for 7, is a part of 8 and is doing
    given = [*created(8), do("add_label", 1, label="x"), do("add_label", 1, label="b"), do("add_label", 2, label="m"),
             do("add_label", 2, label="x"), do("set_parent", 3, parent=1), do("set_parent", 4, parent=1),
             do("set_parent", 1, parent=8), do("close", 3), do("block", 5, blocker=1), do("block", 5, blocker=2),
             do("block", 6, blocker=1), do("start", 1), do("block", 1, blocker=7)]
    answers = run([*given, merge(1, 2), *[do("show", number) for number in range(1, 7)]])
    assert answers[len(given)] == {"ok": True}
    one, two, three, four, five, six = answers[-6:]
    assert (one["state"], one["blocked_by"], one["labels"], one["parent"]) == ("done", [], ["b", "x"], 8)
    assert (two["state"], two["blocked_by"], two["labels"], two["parent"]) == ("open", [], ["b", "m", "x"], None)
    assert [three["parent"], four["parent"]] == [2, 2]
    assert [five["blocked_by"], six["blocked_by"]] == [[2], [2]]


@merging.case()
def a_done_item_that_waited_for_the_first_waits_for_the_second(run):
    # 3 is done and waits for 1, which was reopened
    answers = run([*created(3), do("block", 3, blocker=1), do("close", 1), do("close", 3), do("reopen", 1),
                   merge(1, 2), do("show", 3)])
    assert (answers[-1]["state"], answers[-1]["blocked_by"]) == ("done", [2])


@merging.case()
def both_items_must_be_different_and_not_done(run):
    answers = run([*created(3), do("close", 3), merge(1, 1), merge(9, 9), merge(3, 1), merge(1, 3), merge(1, 9),
                   {"do": "merge", "item": 1}])
    assert errors(answers[4:]) == ["bad_value", "bad_value", "wrong_state", "wrong_state", "unknown_item",
                                   "unknown_item"]


@merging.case()
def the_first_may_wait_for_or_be_a_part_of_the_second(run):
    answers = run([*created(2), do("block", 1, blocker=2), do("set_parent", 1, parent=2), merge(1, 2),
                   do("show", 1), do("show", 2)])
    assert answers[-3] == {"ok": True}
    assert (answers[-2]["state"], answers[-2]["parent"], answers[-1]["blocked_by"]) == ("done", 2, [])
