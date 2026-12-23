"""Answer "which functions, in which order, achieve this goal?" from checked statements, without a model.

The filters are queries in krrood's entity query language; the order of the answers is a
word score (BM25) plus how well the declared types fit. A function may be answered with one
that produces an input it needs, so an answer is a chain of one or two calls.
"""

import json
import math
import re
from collections import Counter
from dataclasses import dataclass, field

from krrood.entity_query_language.factories import an, entity, in_, variable

COMMON = set(
    "a an the of to in is it its and or that this for with when whether be by as at from on if are not no than then one "
    "which what has have any all each every given gives return returns result results function value must new them their "
    "only also into so but can may after before self none same other does do was were there they".split()
)
SIMPLE = {"str", "int", "float", "bool", "bytes", "list", "dict", "tuple", "set", "frozenset", "None", "Any", "object", "Optional", "Union", "Sequence", "Iterable", "Iterator", "Mapping", "Callable", "Literal", "cast", "Self"}


def words(text):
    """The words of a text or identifier, lower case, without common words and plain endings."""
    parts = re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", text)
    found = []
    for part in parts:
        part = part.lower()
        if part in COMMON or len(part) < 2:
            continue
        for ending in ("ings", "ing", "ies", "ed", "es", "s"):
            if part.endswith(ending) and len(part) - len(ending) >= 3:
                part = part[: -len(ending)]
                break
        found.append(part.rstrip("e"))
    return found


def type_names(text):
    return set(re.findall(r"[A-Za-z_]\w*", (text or "").replace("typing.", "")))


@dataclass(eq=False)
class Statement:
    """One stated function, with what the checks found."""

    place: str
    name: str
    owner: str
    parameters: list
    returns: str
    purpose: str
    needs: list
    outcomes: list
    raises: list
    effects: list
    line: int
    status: str
    takes: set = field(default_factory=set)
    gives: set = field(default_factory=set)
    tokens: Counter = field(default_factory=Counter)

    @classmethod
    def read(cls, one):
        said = [o for o in one["outcomes"] if o.get("status") != "contradicted"]
        needs = [n for n in one["needs"] if n.get("status") != "contradicted"]
        tokens = Counter()
        for weight, text in (
            (3, one["name"].split(".")[-1]), (3, one["purpose"]), (1, one["owner"]),
            (1, " ".join(o["text"] for o in said)), (1, " ".join(n["text"] for n in needs)),
            (1, " ".join(p["name"] for p in one["parameters"])),
        ):
            for word in set(words(text)):
                tokens[word] += weight
        owner = one["owner"].split(".")[-1]
        takes = set().union(*(type_names(p["type"]) for p in one["parameters"] if p["default"] is None), {owner} if owner else set())
        gives = {owner if n == "Self" else n for n in type_names(one["returns"])}
        if gives & {"TypeGuard", "TypeIs"}:
            gives = {"bool"}
        return cls(
            f"{one['file']}::{one['name']}", one["name"], one["owner"], one["parameters"], one["returns"], one["purpose"],
            one["needs"], one["outcomes"], one["raises"], one["effects"], one["line"], one.get("status", "unchecked"),
            takes, gives, tokens,
        )


@dataclass
class Answer:
    """Calls in the order they run, with the score that ranks them."""

    calls: list
    score: float


class StatementProgram:
    def __init__(self, path):
        self.take([Statement.read(one) for one in json.load(open(path, encoding="utf-8"))])

    @classmethod
    def of_statements(cls, statements):
        program = cls.__new__(cls)
        program.take(statements)
        return program

    def take(self, statements):
        self.statements = statements
        self.frequency = Counter(word for s in self.statements for word in s.tokens)
        self.second_call_costs = 8.0
        self.mean = sum(sum(s.tokens.values()) for s in self.statements) / len(self.statements)

    def word_scores(self, statement, asked):
        """What each asked word adds (BM25 with k1 = 3, b = 1, a word counting at most three times)."""
        length = sum(statement.tokens.values()) / self.mean
        total = len(self.statements)
        scores = {}
        for word in asked:
            count = min(statement.tokens.get(word, 0), 3)
            if count:
                rarity = math.log(1 + (total - self.frequency[word] + 0.5) / (self.frequency[word] + 0.5))
                scores[word] = rarity * count * 4 / (count + 3 * length)
        return scores

    def allowed(self, without_effects):
        """Every statement no check contradicted as a whole and that has none of the refused effects."""
        one = variable(Statement, domain=self.statements)
        query = an(entity(one).where(one.status != "contradicted"))
        found = list(query.evaluate())
        return [s for s in found if not set(s.effects) & set(without_effects)]

    def producing(self, wanted, statements):
        """Every statement whose result holds one of the wanted types."""
        found = []
        for name in wanted:
            one = variable(Statement, domain=statements)
            found += an(entity(one).where(in_(name, one.gives))).evaluate()
        return list({id(s): s for s in found}.values())

    def fit(self, statement, have, want, extra=frozenset()):
        """How well the declared types fit: the wanted result, the inputs at hand, and the inputs missing."""
        score = 0.0
        special = want - SIMPLE
        if special:
            score += 4 if special & statement.gives else 0
        elif want & statement.gives:
            score += 1.5
        available = have | extra
        score += 2.0 * len((statement.takes - SIMPLE) & available)
        score -= 1.5 * len((statement.takes - SIMPLE) - available)
        return score

    def answer(self, text, have=(), want=(), without_effects=(), count=5):
        """The best answers for a goal: its words, the types at hand and the type wanted."""
        asked = set(words(text))
        have, want = {t for h in have for t in type_names(h)}, {t for w in want for t in type_names(w)}
        statements = self.allowed(without_effects)
        scored = []
        for one in statements:
            by_word = self.word_scores(one, asked)
            if by_word:
                scored.append((sum(by_word.values()) + self.fit(one, have, want), one, by_word))
        scored.sort(key=lambda s: -s[0])
        answers = [Answer([one], score) for score, one, _ in scored[:40]]
        lexical = {id(one): by_word for _, one, by_word in scored}
        for score, last, by_word in scored[:40]:
            missing = (last.takes - SIMPLE) - have
            for first in self.producing(missing, statements) if missing else ():
                if first is last or (first.takes - SIMPLE) - have:
                    continue
                gained = lexical.get(id(first), {})
                together = sum(max(by_word.get(w, 0), gained.get(w, 0)) for w in {*by_word, *gained})
                made = first.gives & missing
                answers.append(Answer([first, last], together + self.fit(last, have, want, made) + self.fit(first, have, set()) * 0.5 - self.second_call_costs))
        answers.sort(key=lambda a: -a.score)
        kept, seen = [], set()
        for one in answers:
            if one.calls[-1].place not in seen:
                seen.add(one.calls[-1].place)
                kept.append(one)
        return kept[:count]


def describe(statement, checked=True):
    """A statement as text, with what the checks found when asked for."""
    mark = lambda one: f" [{one.get('status', 'unchecked')}]" if checked else ""
    given = ", ".join(f"{p['name']}: {p['type'] or '?'}" + (f" = {p['default']}" if p["default"] else "") for p in statement.parameters)
    lines = [f"{statement.place}({given}) -> {statement.returns or '?'}  (line {statement.line})", f"  for: {statement.purpose}"]
    lines += [f"  needs: {n['text']}{mark(n)}" for n in statement.needs]
    lines += [f"  afterwards: {o['text']}{mark(o)}" for o in statement.outcomes]
    lines += [f"  raises: {r}" for r in statement.raises]
    lines += [f"  effects: {', '.join(statement.effects)}"] if statement.effects else []
    return "\n".join(lines)
