"""The intended behaviour of the project `tracker2`; it supplies the expected answers of the hidden scenarios."""

import copy

ORDER = [
    "unknown_command", "not_allowed", "bad_value", "unknown_item", "unknown_user", "unknown_sprint", "exists", "archived", "wrong_state",
    "cycle", "blocked", "open_parts", "too_much_work", "sprint_full",
]
READING = {"show", "list", "journal", "search", "load", "sprint", "inbox"}
LISTS = {"list": "items", "journal": "entries", "search": "items", "sprint": "items", "inbox": "notices"}
FIELDS = {"title": 1, "state": 1, "priority": 3, "labels": 5, "assignee": 6, "blocked_by": 7, "parent": 8, "archived": 10,
          "estimate": 11, "sprint": 16}
STATES = ("open", "doing", "done")
ONE_ITEM = {"close", "reopen", "start", "set_priority", "edit", "add_label", "remove_label", "assign", "block", "unblock", "set_parent",
            "archive", "unarchive", "set_estimate", "merge", "plan", "watch", "unwatch"}


class Refused(Exception):
    def __init__(self, code, item=None):
        self.code, self.item = code, item


def refuse(errors):
    errors = set(errors)
    if errors:
        raise Refused(min(errors, key=ORDER.index))


def when(condition, code):
    return {code} if condition else set()


def whole(value, minimum):
    return isinstance(value, int) and not isinstance(value, bool) and value >= minimum


def adapt(command, step):
    """From requirement 12 on the blocker of an item is named `blocker`, before that `by`."""
    for one in [command, command.get("change", {})]:
        if step < 12 and "blocker" in one:
            one["by"] = one.pop("blocker")
    return command


class Reference:
    def __init__(self, level):
        self.level = level
        self.items, self.journals, self.users, self.sprints, self.watching = {}, {}, {}, {}, []
        self.protected = False
        self.time = 0

    def answer(self, command):
        before = copy.deepcopy(self.__dict__)
        try:
            refuse(when(not hasattr(self, "do_" + command["do"]), "unknown_command"))
            short = command["do"] in LISTS and "first" in command
            refuse(when(short and not whole(command["first"], 1), "bad_value"))
            result = self.run(command) or {}
            if short:
                result[LISTS[command["do"]]] = result[LISTS[command["do"]]][: command["first"]]
        except Refused as refusal:
            self.__dict__.update(before)
            return {"ok": False, "error": refusal.code, **({"item": refusal.item} if refusal.item is not None else {})}
        self.time += 1
        by = command.get("by") if self.level >= 12 else None
        for number, item in sorted(self.items.items()):
            old = before["items"].get(number)
            for field in sorted(FIELDS):
                if old is not None and old[field] != item[field]:
                    self.journals[number].append({"field": field, "from": old[field], "to": item[field], "by": by, "time": self.time})
                    for user, watched in self.watching:
                        if watched == number and user != by and user in self.users and (user, number) in before["watching"]:
                            self.users[user]["inbox"].append({"item": number, "field": field, "time": self.time})
        return {"ok": True, **result}

    @staticmethod
    def newest(events):
        """What the last command did stands first; what one command did keeps its order."""
        return [{k: v for k, v in e.items() if k != "time"} for e in sorted(events, key=lambda e: -e["time"])]

    def run(self, command):
        """One command with the rules that hold for all commands."""
        before = copy.deepcopy(self.items)
        if self.protected and command["do"] not in READING:
            user = self.users.get(command.get("by"))
            refuse(when(user is None or (user["role"] != "member" and command["do"] not in ("create", "watch", "unwatch")), "not_allowed"))
        result = getattr(self, "do_" + command["do"])(command)
        if command["do"] in READING or command["do"] == "bulk":
            return result
        self.reopen_parents()
        errors = set()
        for number, item in self.items.items():
            old = before.get(number)
            if old and old["archived"] and command["do"] != "unarchive" and old != item:
                errors.add("archived")
        for user, data in self.users.items():
            if data["limit"] is not None and self.doing(self.items, user) > max(data["limit"], self.doing(before, user)):
                errors.add("too_much_work")
        for sprint, data in self.sprints.items():
            if self.hours(self.items, sprint) > max(data["capacity"], self.hours(before, sprint)):
                errors.add("sprint_full")
        refuse(errors)
        return result

    @staticmethod
    def doing(items, user):
        return sum(i["assignee"] == user and i["state"] == "doing" for i in items.values())

    @staticmethod
    def hours(items, sprint):
        return sum(i["estimate"] for i in items.values() if i["sprint"] == sprint and i["state"] != "done")

    def reopen_parents(self):
        changed = True
        while changed:
            changed = False
            for item in self.items.values():
                parent = self.items.get(item["parent"])
                if parent and item["state"] != "done" and parent["state"] == "done":
                    parent["state"] = "open"
                    changed = True

    # checks
    def item(self, *numbers):
        """The first of the items named, none of them archived."""
        refuse(when(any(n not in self.items for n in numbers), "unknown_item"))
        refuse(when(any(self.items[n]["archived"] for n in numbers), "archived"))
        return self.items[numbers[0]]

    def user(self, name):
        refuse(when(name is not None and name not in self.users, "unknown_user"))

    def open_sprint(self, name):
        refuse(when(name is not None and (name not in self.sprints or self.sprints[name]["closed"]), "unknown_sprint"))

    def named(self, text):
        text = text.strip()
        refuse(when(not 1 <= len(text) <= 12, "bad_value"))
        return text

    def percentage(self, part, whole_of):
        return 100 * part // whole_of if whole_of else 100

    def label(self, text):
        text = text.strip().lower()
        refuse(when(not text, "bad_value"))
        return text

    def title(self, text):
        refuse(when(not text.strip(), "bad_value"))
        return text.strip()

    def waits(self, item):
        return when(any(self.items[b]["state"] != "done" for b in item["blocked_by"]), "blocked")

    def cyclic(self):
        def reaches(start, following):
            seen, todo = set(), list(following(start))
            while todo:
                number = todo.pop()
                if number == start:
                    return True
                if number not in seen:
                    seen.add(number)
                    todo += following(number)
            return False

        return any(reaches(n, lambda i: self.items[i]["blocked_by"]) or reaches(n, lambda i: [p for p in [self.items[i]["parent"]] if p])
                   for n in self.items)

    def listed(self, chosen):
        fields = ("item", "title", "state") + (("priority",) if self.level >= 3 else ())
        found = sorted((i for i in self.items.values() if not i["archived"] and chosen(i)), key=lambda i: (i["priority"] * (-1 if self.level >= 18 else 1), i["item"]))
        return [{f: i[f] for f in fields} for i in found]

    # commands
    def do_create(self, c):
        title = self.title(c["title"])
        if c.get("parent") is not None:
            self.item(c["parent"])
        number = len(self.items) + 1
        self.items[number] = {"item": number, "title": title, "state": "open", "priority": 3, "labels": [], "assignee": None, "blocked_by": [],
                              "parent": c.get("parent"), "archived": False, "estimate": 0, "sprint": None}
        self.journals[number] = []
        return {"item": number}

    def do_show(self, c):
        refuse(when(c["item"] not in self.items, "unknown_item"))
        item = self.items[c["item"]]
        return {"item": c["item"], **copy.deepcopy({f: item[f] for f, since in FIELDS.items() if since <= self.level})}

    def do_close(self, c):
        item = self.item(c["item"])
        parts = any(i["parent"] == c["item"] and i["state"] != "done" for i in self.items.values())
        refuse(when(item["state"] == "done", "wrong_state") | self.waits(item) | when(parts, "open_parts"))
        item["state"] = "done"

    def do_reopen(self, c):
        item = self.item(c["item"])
        refuse(when(item["state"] != "done", "wrong_state"))
        item["state"] = "open"

    def do_start(self, c):
        item = self.item(c["item"])
        refuse(when(item["state"] != "open", "wrong_state") | (self.waits(item) if self.level < 18 else set()))
        item["state"] = "doing"

    def do_list(self, c):
        refuse(when("state" in c and c["state"] not in STATES, "bad_value"))
        return {"items": self.listed(lambda i: i["state"] == c.get("state", i["state"]))}

    def do_set_priority(self, c):
        refuse(when(not whole(c["priority"], 1) or c["priority"] > 5, "bad_value"))
        return self.set(self.item(c["item"]), "priority", c["priority"])

    @staticmethod
    def set(thing, field, value):
        before, thing[field] = thing[field], value
        return {"before": before}

    def do_journal(self, c):
        refuse(when(c["item"] not in self.items, "unknown_item"))
        entries = self.newest(copy.deepcopy(self.journals[c["item"]]))
        for entry in entries:
            if self.level < 12:
                del entry["by"]
        return {"entries": entries}

    def do_edit(self, c):
        title = self.title(c["title"])
        self.item(c["item"])["title"] = title

    def do_add_label(self, c):
        label = self.label(c["label"])
        item = self.item(c["item"])
        item["labels"] = sorted({*item["labels"], label})

    def do_remove_label(self, c):
        label = self.label(c["label"])
        item = self.item(c["item"])
        item["labels"] = sorted({*item["labels"]} - {label})

    def do_add_user(self, c):
        name = self.named(c["user"])
        refuse(when(name in self.users, "exists"))
        self.users[name] = {"role": "member", "limit": None, "inbox": []}

    def do_assign(self, c):
        refuse(when(c["item"] not in self.items, "unknown_item"))
        self.user(c["user"])
        self.item(c["item"])["assignee"] = c["user"]

    def do_block(self, c):
        blocker = c["blocker"] if self.level >= 12 else c["by"]
        item = self.item(c["item"], blocker)
        refuse(when(item["state"] == "done", "wrong_state"))
        item["blocked_by"] = sorted({*item["blocked_by"], blocker})
        refuse(when(self.cyclic(), "cycle"))

    def do_unblock(self, c):
        blocker = c["blocker"] if self.level >= 12 else c["by"]
        item = self.item(c["item"], blocker)
        item["blocked_by"] = sorted({*item["blocked_by"]} - {blocker})

    def do_set_parent(self, c):
        item = self.item(c["item"], *([c["parent"]] if c["parent"] is not None else []))
        answer = self.set(item, "parent", c["parent"])
        refuse(when(self.cyclic(), "cycle"))
        return answer

    def do_search(self, c):
        refuse(when("state" in c and c["state"] not in STATES, "bad_value"))
        label = self.label(c["label"]) if "label" in c else None
        self.user(c.get("assignee"))
        return {"items": self.listed(lambda i: c.get("text", "").lower() in i["title"].lower() and (label is None or label in i["labels"])
                                     and i["state"] == c.get("state", i["state"]) and i["assignee"] == c.get("assignee", i["assignee"]))}

    def do_archive(self, c):
        item = self.item(c["item"])
        refuse(when(item["state"] != "done", "wrong_state"))
        item["archived"] = True

    def do_unarchive(self, c):
        refuse(when(c["item"] not in self.items, "unknown_item"))
        refuse(when(not self.items[c["item"]]["archived"], "wrong_state"))
        self.items[c["item"]]["archived"] = False

    def do_set_estimate(self, c):
        refuse(when(not whole(c["hours"], 0), "bad_value"))
        return self.set(self.item(c["item"]), "estimate", c["hours"])

    def do_load(self, c):
        self.user(c["user"])
        mine = [i for i in self.items.values() if i["assignee"] == c["user"] and i["state"] != "done"]
        hours, total = sum(i["estimate"] for i in mine), sum(i["estimate"] for i in self.items.values() if i["state"] != "done")
        return {"hours": hours, "count": len(mine), "share": self.percentage(hours, total)}

    def do_set_role(self, c):
        refuse(when(c["role"] not in ("guest", "member"), "bad_value"))
        self.user(c["user"])
        return self.set(self.users[c["user"]], "role", c["role"])

    def do_protect(self, c):
        self.protected = c["on"]

    def do_set_limit(self, c):
        refuse(when(c["limit"] is not None and not whole(c["limit"], 0), "bad_value"))
        self.user(c["user"])
        return self.set(self.users[c["user"]], "limit", c["limit"])

    def do_merge(self, c):
        refuse(when(c["item"] == c["into"], "bad_value"))
        item, into = self.item(c["item"], c["into"]), self.items[c["into"]]
        moved = [o for o in self.items.values() if o["parent"] == c["item"] or c["item"] in o["blocked_by"]]
        refuse(when(any(o["archived"] for o in moved), "archived") | when("done" in (item["state"], into["state"]), "wrong_state"))
        into["labels"] = sorted({*into["labels"], *item["labels"]})
        for other in self.items.values():
            if other["parent"] == c["item"]:
                other["parent"] = c["into"]
            if c["item"] in other["blocked_by"]:
                other["blocked_by"] = sorted({*other["blocked_by"], c["into"]} - {c["item"]})
        item["blocked_by"], item["state"] = [], "done"
        refuse(when(self.cyclic(), "cycle"))

    def do_bulk(self, c):
        refuse(when(c["change"]["do"] not in ONE_ITEM, "bad_value"))
        for number in c["items"]:
            try:
                self.run({**c["change"], "item": number, **({"by": c["by"]} if "by" in c else {})})
            except Refused as refusal:
                raise Refused(refusal.code, number)

    def do_add_sprint(self, c):
        refuse(when(not whole(c["capacity"], 0), "bad_value"))
        name = self.named(c["sprint"])
        refuse(when(name in self.sprints, "exists"))
        self.sprints[name] = {"capacity": c["capacity"], "closed": False}

    def do_plan(self, c):
        refuse(when(c["item"] not in self.items, "unknown_item"))
        self.open_sprint(c["sprint"])
        self.item(c["item"])["sprint"] = c["sprint"]

    def do_sprint(self, c):
        refuse(when(c["sprint"] not in self.sprints, "unknown_sprint"))
        items = [i for i in self.items.values() if i["sprint"] == c["sprint"] and not i["archived"]]
        return {"items": self.listed(lambda i: i["sprint"] == c["sprint"]), "hours": self.hours(self.items, c["sprint"]),
                "progress": self.percentage(sum(i["state"] == "done" for i in items), len(items))}

    def do_close_sprint(self, c):
        refuse(when(c["sprint"] == c["into"], "bad_value"))
        self.open_sprint(c["sprint"])
        self.open_sprint(c["into"])
        for item in self.items.values():
            if item["sprint"] == c["sprint"] and item["state"] != "done":
                item["sprint"] = c["into"]
        self.sprints[c["sprint"]]["closed"] = True

    def do_watch(self, c):
        refuse(when(c["item"] not in self.items, "unknown_item"))
        self.user(c["user"])
        self.item(c["item"])
        if (c["user"], c["item"]) not in self.watching:
            self.watching.append((c["user"], c["item"]))

    def do_unwatch(self, c):
        refuse(when(c["item"] not in self.items, "unknown_item"))
        self.user(c["user"])
        self.item(c["item"])
        self.watching = [w for w in self.watching if w != (c["user"], c["item"])]

    def do_inbox(self, c):
        self.user(c["user"])
        return {"notices": self.newest(self.users[c["user"]]["inbox"])}

    def do_remove_user(self, c):
        self.user(c["user"])
        for item in self.items.values():
            if item["assignee"] == c["user"] and not item["archived"]:
                item["assignee"] = None
        del self.users[c["user"]]
        self.watching = [w for w in self.watching if w[0] != c["user"]]

    def do_rename_label(self, c):
        old, new = self.label(c["label"]), self.label(c["name"])
        for item in self.items.values():
            if old in item["labels"] and not item["archived"]:
                item["labels"] = sorted({*item["labels"]} - {old} | {new})
