"""
The flows of a change in the words and lines a reader gets, as a page and as JSON.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass, field
from functools import cached_property

from basstler.class_property import classproperty
from basstler.flows_from_tests.call_recorder import StepKind
from basstler.flows_from_tests.call_tree import CallStep
from basstler.flows_from_tests.changed_functions import (
    ChangedFunction,
    FunctionChangeKind,
)
from basstler.flows_from_tests.folding import (
    DrawnFold,
    DrawnLine,
    DrawnStep,
    Folding,
    PathAndNeighbours,
    ShownChanges,
)
from basstler.flows_from_tests.pull_request_flows import ComparedFlow, Observation
from basstler.flows_from_tests.step_words import StepWords
from basstler.flows_from_tests.test_choice import EntryHeight
from basstler.flows_from_tests.tree_comparison import StepMark
from basstler.render_common import TemplatePage

# %% the parts of the document


@dataclass(frozen=True, kw_only=True)
class SeenIn:
    """
    Something that reaches a function, and how many of the tests run showed it.
    """

    title: str
    """
    What it is, in plain words.
    """

    code_name: str
    """
    Its name in the code.
    """

    tests: int
    """
    In how many tests it was seen.
    """


@dataclass(frozen=True, kw_only=True)
class ChangeView:
    """
    One changed function: what changed in it and what reaches it.
    """

    title: str
    """
    What the function does, in plain words.
    """

    code_name: str
    """
    Its qualified name.
    """

    path: str
    """
    The file it is in.
    """

    line: int
    """
    The line it starts at.
    """

    kind: FunctionChangeKind
    """
    What happened to it.
    """

    difference: tuple[str, ...]
    """
    Its lines, each after the mark of a unified difference.
    """

    callers: tuple[SeenIn, ...]
    """
    The functions seen to call it.
    """

    entries: tuple[SeenIn, ...]
    """
    The programs and commands seen to reach it.
    """


@dataclass(frozen=True, kw_only=True)
class LineView:
    """
    One line of a drawn flow.
    """

    title: str
    """
    What the step does, in plain words.
    """

    code_name: str = ""
    """
    The function's qualified name, empty for anything else.
    """

    path: str = ""
    """
    The file the function is in, empty for anything else.
    """

    called_at_line: int = 0
    """
    The line of the caller's file that first takes the step, zero when unknown.
    """

    count: int = 1
    """
    How often the step ran there.
    """

    marks: tuple[StepMark, ...] = ()
    """
    What the change does to it.
    """

    is_indirect: bool = False
    """
    Whether the caller's code does not name the function, so that a library, an operator
    or a callback runs it.
    """

    is_open: bool = False
    """
    Whether the lines below are shown at once.
    """

    is_fold: bool = False
    """
    Whether the line stands for several steps folded away.
    """

    hidden_steps: int = 0
    """
    How many steps opening it can bring up.
    """

    hidden_changes: int = 0
    """
    How many of them changed, each drawn in full elsewhere on the page.
    """

    change: ChangeView | None = None
    """
    The changed function, where it is drawn for the first time.
    """

    lines: tuple[LineView, ...] = ()
    """
    The lines below it.
    """

    def shown(self) -> Iterator[LineView]:
        """
        :return: The line and those below it that are shown before anything is opened.
        """
        yield self
        if self.is_open:
            for line in self.lines:
                yield from line.shown()


@dataclass(frozen=True, kw_only=True)
class FlowView:
    """
    One flow.
    """

    start: str
    """
    What the test itself starts or calls first that leads to a change.
    """

    test: str
    """
    The identifier of the test that runs it.
    """

    test_title: str
    """
    What the test's name says.
    """

    ran_at_base: bool
    """
    Whether the test also ran at the base, so new and gone steps can be told.
    """

    ran_at_head: bool
    """
    Whether the test also ran at the head.
    """

    lines: tuple[LineView, ...]
    """
    What the test starts and calls.
    """


@dataclass(frozen=True, kw_only=True)
class FlowsDocument:
    """
    Everything the page and the JSON hold.
    """

    base: str
    """
    The commit the change starts from.
    """

    head: str
    """
    The commit the change ends at.
    """

    tests_run: int
    """
    How many tests were run to find the flows.
    """

    changed_count: int
    """
    How many functions changed.
    """

    flows: tuple[FlowView, ...]
    """
    The flows, in the order they were chosen.
    """

    not_drawn: tuple[ChangeView, ...]
    """
    The changed functions a test runs and no flow draws.
    """

    not_run: tuple[ChangeView, ...]
    """
    The changed functions none of the tests ran.
    """

    other_files: tuple[str, ...]
    """
    The changed files outside the tests in which no function changed.
    """

    @property
    def drawn_count(self) -> int:
        """
        How many changed functions a flow draws.
        """
        return self.changed_count - len(self.not_drawn) - len(self.not_run)

    def shown_count(self) -> int:
        """
        :return: How many lines of the trees are shown before anything is opened.
        """
        return sum(
            1 for flow in self.flows for line in flow.lines for _ in line.shown()
        )

    def json_text(self) -> str:
        """
        :return: The document as JSON.
        """
        return json.dumps(asdict(self), indent=1, ensure_ascii=False) + "\n"


# %% writing it


@dataclass(frozen=True, kw_only=True)
class DocumentWriter:
    """
    Puts compared flows into words and lines.
    """

    observation: Observation
    """
    What the tests ran.
    """

    folding: Folding = field(default_factory=PathAndNeighbours)
    """
    How the steps the change leaves alone are folded.
    """

    most_reaching: int = 8
    """
    How many callers and commands are listed for one function at most.
    """

    @cached_property
    def words(self) -> StepWords:
        """
        What names the steps.
        """
        return StepWords(
            catalogs=(self.observation.catalog, self.observation.base_catalog)
        )

    @cached_property
    def changed(self) -> dict[str, ChangedFunction]:
        """
        The changed functions, by the name a call tree gives them.
        """
        return self.observation.change.functions

    def document(
        self, *, base: str, head: str, flows: Iterable[ComparedFlow]
    ) -> FlowsDocument:
        """
        :param base: The commit the change starts from.
        :param head: The commit the change ends at.
        :param flows: The flows drawn.
        :return: The document showing them.
        """
        flows = tuple(flows)
        changes = ShownChanges(changed_functions=self.changed)
        drawn = frozenset().union(
            *(flow.reached(changed=self.changed) for flow in flows)
        )
        reached = self.observation.reached_names
        surveyed = self.observation.head_survey or self.observation.base_survey
        return FlowsDocument(
            base=base,
            head=head,
            tests_run=len(surveyed),
            changed_count=len(self.changed),
            flows=tuple(self.flow_view(flow=flow, changes=changes) for flow in flows),
            not_drawn=self.change_views(names=reached - drawn),
            not_run=self.change_views(names=self.changed.keys() - reached - drawn),
            other_files=tuple(
                path.as_posix() for path in self.observation.change.other_paths
            ),
        )

    def flow_view(self, *, flow: ComparedFlow, changes: ShownChanges) -> FlowView:
        """
        :param changes: The changed steps drawn so far, which is added to.
        :return: One flow in words.
        """
        root = self.folding.drawn(step=flow.comparison, changes=changes)
        lines = tuple(self.line_view(line=line, caller="") for line in root.lines)
        first = next(
            (
                line
                for line in root.lines
                if isinstance(line, DrawnStep) and line.is_open
            ),
            root,
        )
        return FlowView(
            start=self.start(step=first.compared.step),
            test=flow.test,
            test_title=self.words.test_title(identifier=flow.test),
            ran_at_base=flow.base is not None,
            ran_at_head=flow.head is not None,
            lines=lines,
        )

    def start(self, *, step: CallStep) -> str:
        """
        :param step: What the test itself starts or calls.
        :return: What it is and how a user gets there.
        """
        if step.kind is StepKind.PROGRAM:
            return f"the program {step.name}"
        if step.kind is StepKind.PREPARATION:
            return "the preparation of the test"
        name = self.words.code_name(recorded_name=step.name)
        if self.observation.observed.height_of(entry=step) is EntryHeight.COMMAND:
            return f"the command {name}"
        return f"{name}, called by the test directly"

    # %% lines

    def line_view(self, *, line: DrawnLine, caller: str) -> LineView:
        """
        :param caller: The function calling it, as call trees name it.
        :return: One drawn line in words.
        """
        if isinstance(line, DrawnFold):
            return self.fold_view(fold=line, caller=caller)
        return self.step_view(drawn=line, caller=caller)

    def fold_view(self, *, fold: DrawnFold, caller: str) -> LineView:
        """
        :param caller: The function calling the steps.
        :return: The line standing for the steps of *fold*.
        """
        return LineView(
            title=f"{len(fold.lines)} more steps",
            is_fold=True,
            hidden_steps=fold.hidden_steps(),
            hidden_changes=self.hidden_changes(steps=fold.lines, is_included=True),
            lines=tuple(
                self.step_view(drawn=line, caller=caller) for line in fold.lines
            ),
        )

    def step_view(self, *, drawn: DrawnStep, caller: str) -> LineView:
        """
        :param caller: The function calling the step.
        :return: One step in words.
        """
        step = drawn.compared.step
        is_function = step.is_function
        change = self.changed.get(step.name) if drawn.is_new_here else None
        return LineView(
            title=self.words.title(step=step),
            code_name=self.words.code_name(recorded_name=step.name)
            if is_function
            else "",
            path=step.name.partition("::")[0] if is_function else "",
            called_at_line=step.line,
            count=step.count,
            marks=drawn.compared.marks,
            is_indirect=step.kind is StepKind.FUNCTION
            and self.is_indirect(called=step.name, caller=caller),
            is_open=drawn.is_open,
            hidden_steps=drawn.hidden_steps(),
            hidden_changes=0
            if drawn.is_open
            else self.hidden_changes(steps=(drawn,), is_included=False),
            change=self.change_view(function=change) if change else None,
            lines=tuple(
                self.line_view(line=line, caller=step.name if is_function else "")
                for line in drawn.lines
            ),
        )

    @staticmethod
    def hidden_changes(*, steps: tuple[DrawnStep, ...], is_included: bool) -> int:
        """
        :param is_included: Whether *steps* are hidden too, not only what they call.
        :return: How many steps hidden with *steps* changed.
        """
        marked = sum(1 for line in steps for step in line.compared.walk() if step.marks)
        return marked - (
            0 if is_included else sum(1 for line in steps if line.compared.marks)
        )

    def is_indirect(self, *, called: str, caller: str) -> bool:
        """
        :return: Whether *caller* names *called* neither before nor after the change.
        """
        versions = [
            function
            for catalog in (self.observation.catalog, self.observation.base_catalog)
            if (function := catalog.function(recorded_name=caller)) is not None
        ]
        code_name = self.words.code_name(recorded_name=called)
        owner, _, name = code_name.rpartition(".")
        if name == "__init__":
            name = owner.rpartition(".")[2]
        return bool(versions) and all(name not in each.source for each in versions)

    # %% changed functions

    def change_views(self, *, names: Iterable[str]) -> tuple[ChangeView, ...]:
        """
        :return: The changed functions called *names*, in file order.
        """
        wanted = frozenset(names)
        return tuple(
            self.change_view(function=function)
            for name, function in self.changed.items()
            if name in wanted
        )

    def change_view(self, *, function: ChangedFunction) -> ChangeView:
        """
        :return: One changed function in words.
        """
        name = function.recorded_name
        is_removed = function.kind is FunctionChangeKind.REMOVED
        observed = (
            self.observation.base_observed if is_removed else self.observation.observed
        )
        text = function.head or function.base
        entries = observed.entries_reaching(recorded_name=name)
        return ChangeView(
            title=self.words.function_title(recorded_name=name),
            code_name=function.qualified_name,
            path=function.path.as_posix(),
            line=text.first_line,
            kind=function.kind,
            difference=function.difference(),
            callers=self.seen_in(counts=observed.callers.get(name, Counter())),
            entries=self.seen_in(counts=entries),
        )

    def seen_in(self, *, counts: Counter[str]) -> tuple[SeenIn, ...]:
        """
        :param counts: In how many tests each function or program was seen.
        :return: Those seen most, in words.
        """
        ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
        return tuple(
            SeenIn(
                title=self.words.function_title(recorded_name=name)
                if "::" in name
                else f"Starts {name}",
                code_name=self.words.code_name(recorded_name=name)
                if "::" in name
                else "",
                tests=tests,
            )
            for name, tests in ordered[: self.most_reaching]
        )


# %% the page


@dataclass(frozen=True, kw_only=True)
class FlowsPage(TemplatePage):
    """
    The document as one page that needs nothing beside itself.
    """

    document: FlowsDocument
    """
    What it shows.
    """

    title: str
    """
    What the change is called.
    """

    @classproperty
    def template(cls) -> str:
        return "pull_request_flows.html"

    def html(self) -> str:
        """
        :return: The page.
        """
        return self.render_template(document=self.document, title=self.title)
