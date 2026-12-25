You review one change to the Python project nicegui. The folder you are in holds the whole project twice: in `old/` as it was before the change, in `new/` as it is after it. The commit message and the change itself are below. The change has been merged.

Question: which behaviour that worked before does this change break, or alter without saying so?

You also get a list of effects: what the functions this change writes in newly do, or no longer do, compared with before.

How to read it:
- A line without a number names a function. The numbered lines under it are its differences. A function with no numbered line under it has no difference that was found.
- `newly` means only after the change, `no longer` means only before it. `here` means in the function's own code. `[maybe]` means that it is not certain.
- The list was worked out from the code without running it. It can be incomplete, and a line can be wrong. It shows only functions the change writes in, not the code that uses them. It does not say whether a difference is good or bad.

The list:

```
nicegui.elements.range.Range._ClampedValueProperty.__set__ (new function)
  1. newly, here: reads field __class__ [maybe]; reads field _previous_values [maybe]; reads field _props [maybe]; reads field max [maybe]; reads field min [maybe]
  2. newly, through what it calls: changes argument owner [through __set__]; changes field nicegui.observables.ObservableCollection._observer_refs [through __set__]; changes field nicegui.observables.ObservableCollection.last_modified [through __set__]; changes field nicegui.props.Props._suspend_count [through __set__]; changes nicegui.background_tasks._await_tasks_on_shutdown [through __set__]; changes nicegui.background_tasks._deferred_awaitables [through __set__]; changes nicegui.background_tasks.running_tasks [through __set__]; changes nicegui.helpers.warnings._shown_warnings [through __set__]; changes something held by nicegui.binding.bindings [through __set__]; changes something held by n
  3. newly calls: nicegui.binding.BindableProperty.__set__
nicegui.elements.range.Range.__init__
  4. newly calls: nicegui.elements.range.Range._clamped
nicegui.elements.range.Range.min
  5. no longer calls: nicegui.elements.range.Range._clamp_value
nicegui.elements.range.Range.max
  6. no longer calls: nicegui.elements.range.Range._clamp_value
nicegui.elements.range.Range._clamped (new function)
  7. newly, here: raises builtins.ValueError or a subclass [maybe]
  8. newly calls: builtins.max; builtins.min
```

What to do with it:
- Give a verdict on every numbered line, by its number, before your remarks. The verdict is one of: `intended and announced`, `no harm`, `breaks something`. Add one sentence that says why.
- For each line ask: who relied on the old behaviour, and in which situation does the difference show? Look in the code where the answer is not plain from the change. Most lines need no step of their own: spend your steps on the lines that could matter.
- If one line holds several differences, give one verdict for the line, the worst that is true of any of them.
- If you say `breaks something`, name that behaviour in your remarks too, as long as it is among your 3 most certain.
- A fault that is not in the list counts just as much. So also read the change on its own, and look for what the list does not show.
- Do not mention the list or its numbers in the first four parts of a remark.
- Keep the verdicts short, and leave yourself enough steps to give them and the remarks.

How to work:
- Read the change first. Then look in `old/` and `new/` at the code around it, at the code that uses what was changed, and at the code it now relies on.
- For each changed place ask: for which input or situation do `old/` and `new/` now do different things, and does the message announce that?
- Before you name a behaviour, check it in the code: that the situation can really arise, that it worked before, and that nothing elsewhere in `new/` takes care of it.
- You have money for about 20 steps; each round of tool calls is one step. If it is used up before you answer, you get nothing, whatever you found. So put several searches or reads into one step where you can, read only the parts of files you need, and give your answer by step 15 or so, even if you are not done with everything.

Rules:
- Name at most 3 behaviours, the most certain first. Name none if you find none: a wrong remark costs as much as a right one gains.
- Do not name what the commit message or the changed tests announce as intended. Do not name style, missing tests or missing documentation. Far more memory, time or data read than before counts as a broken behaviour.
- One remark is one behaviour. Do not name the same cause twice.

Each remark has five parts:
- `where`: the file and the function, with the path inside the project, without `old/` or `new/`.
- `situation`: the input or situation, so exact that someone else could try it.
- `before`: what happened before the change.
- `after`: what happens after the change.
- `because`: a private line for the record: what your remark rests on, and how sure you are.

In the first four parts, state only the behaviour. Do not say there how you know it or how you worked; that belongs in `because` alone.

## Commit message

Keep ui.range's value inside its bounds (#6569)

### Motivation

#6559 made the `min` and `max` setters of `ui.range` clamp the value,
but only when the bounds change. The constructor still accepts an
out-of-range value:

```py
r = ui.range(min=0, max=100, value={'min': -20, 'max': 200})
r.value  # {'min': -20, 'max': 200}, while the browser clamps the thumbs to 0 and 100
```

The value in Python and the value on screen disagree from the first
render, and no `on_change` fires to correct it, so application code
reads endpoints the user never sees.

### Implementation

The clamping arithmetic moves into a static helper `_clamped(value,
lower, upper)`, which returns the value with each endpoint pulled onto
the nearest bound; endpoints inside the bounds are untouched, and `None`
endpoints stay `None`. The constructor applies it to the value it hands
to `super().__init__()`, so the value is already inside the bounds when
`ValueElement` stores it. Clamping after construction (through
`self.value = ...`) would fire `on_change` while the element is still
being built, because the handler is registered by then; `ValueElement`
itself never reports the initial value, and a handler that refers to an
element created further down the page would fail at that point.

The review extended the rule to the third entry point, assigning the
value after construction (`r.value = ...`, `set_value()`, bindings),
which kept out-of-range endpoints in Python just like the constructor
did. Unlike `ui.number`, whose field shows an out-of-range value as
typed and sanitizes it on blur, QRange can never show one, so `ui.range`
now clamps in its value property before the value is stored. The raw
value never reaches the stored attribute, bindings and `on_change`
handlers see only the clamped value, and `previous_value` stays the
value the element actually had. The `min` and `max` setters re-assign
the value to run it through the same clamp, and the constructor keeps
clamping ahead, because the bounds are not stored yet while
`ValueElement.__init__()` sets the value.

The tests extend the existing clamping tests in `tests/test_range.py`,
using the `User` fixture like their sibling
`test_changing_the_bounds_clamps_the_value`. One parametrized test
covers a value below the lower bound, above the upper bound, inside the
bounds, and with a `None` endpoint, each passed to the constructor and
assigned afterwards. A second test asserts that clamping the initial
value does not call `on_change`, while an assignment reports the clamped
value with the correct previous value.

**Breaking change:** Assigning an out-of-range value to `ui.range` now
stores the clamped value, so code that reads the value back gets the
clamped endpoints, an `on_change` handler sees the clamped value, and a
two-way binding writes the clamped value back into its source. On screen
nothing changes, the thumbs were clamped all along. Together with #6559
this makes the value of `ui.range` always lie inside its bounds; code
that moves the bounds should set the value afterwards.

### Progress

- [x] The PR title is a short phrase starting with a verb like "Add
...", "Fix ...", "Update ...", "Remove ...", etc.
- [x] The implementation is complete. (Otherwise, open a [draft
PR](https://github.blog/news-insights/product-news/introducing-draft-pull-requests/).)
- [x] This PR does not address a security issue. (Security fixes must be
coordinated via the [security
advisory](https://github.com/zauberzeug/nicegui/security/advisories/new)
process before opening a PR.)
- [x] Pytests: added
- [x] Documentation: added (an *Updated in version 4.2.0* note in the
docstring)
- [x] Public API: breaking changes with migration steps described above




by the maintainer after extending the fix to value assignments, wording
from the model; the motivation is the author's.")

---------

## Change

```diff
diff --git a/nicegui/elements/range.py b/nicegui/elements/range.py
index 76e1af3..ff8297e 100644
--- a/nicegui/elements/range.py
+++ b/nicegui/elements/range.py
@@ -1,3 +1,5 @@
+from typing import TYPE_CHECKING, Any
+
 from ..defaults import DEFAULT_PROP, DEFAULT_PROPS, resolve_defaults
 from ..events import Handler, ValueChangeEventArguments
 from .mixins.disableable_element import DisableableElement
@@ -6,6 +8,18 @@ from .mixins.value_element import ValueElement
 
 class Range(ValueElement[dict[str, float] | None], DisableableElement):
 
+    class _ClampedValueProperty(ValueElement._ValueProperty):  # pylint: disable=protected-access
+
+        def __set__(self, owner: Any, value: Any) -> None:
+            if value is not None and 'max' in owner._props:  # the bounds are not set yet while ValueElement.__init__ runs
+                value = owner._clamped(value, owner.min, owner.max)
+            super().__set__(owner, value)
+
+    value = _ClampedValueProperty()
+
+    if TYPE_CHECKING:
+        value: dict[str, float] | None  # type: ignore[no-redef]
+
     @resolve_defaults
     def __init__(self, *,
                  min: float,  # pylint: disable=redefined-builtin
@@ -24,8 +38,11 @@ class Range(ValueElement[dict[str, float] | None], DisableableElement):
         :param value: initial value to set min and max position of the range (default: ``min`` to ``max``)
         :param on_change: callback to execute when the value changes, including while dragging
             (to react only when the range is released, use ``.on('change', ...)`` instead)
+
+        *Updated in version 4.2.0: The value is kept inside the bounds. Endpoints outside ``min`` and ``max`` are
+        clamped to the nearest bound, whether they come from the constructor, an assignment or a change of the bounds.*
         """
-        super().__init__(tag='q-range', value=value or {'min': min, 'max': max},
+        super().__init__(tag='q-range', value=self._clamped(value or {'min': min, 'max': max}, min, max),
                          on_value_change=on_change, throttle=0.05)
         self._props['min'] = min
         self._props['max'] = max
@@ -41,7 +58,7 @@ class Range(ValueElement[dict[str, float] | None], DisableableElement):
         if self._props['min'] == value:
             return
         self._props['min'] = value
-        self._clamp_value()
+        self.value = self.value  # re-assigning clamps the value to the new bounds
 
     @property
     def max(self) -> float:
@@ -53,21 +70,16 @@ class Range(ValueElement[dict[str, float] | None], DisableableElement):
         if self._props['max'] == value:
             return
         self._props['max'] = value
-        self._clamp_value()
+        self.value = self.value  # re-assigning clamps the value to the new bounds
 
-    def _clamp_value(self) -> None:
-        value = self.value
-        if value is None:
-            return
-        lower = value.get('min')
-        upper = value.get('max')
+    @staticmethod
+    def _clamped(value: dict[str, float], lower: float, upper: float) -> dict[str, float]:
         clamped = dict(value)
-        if lower is not None:
-            clamped['min'] = min(max(lower, self.min), self.max)
-        if upper is not None:
-            clamped['max'] = min(max(upper, self.min), self.max)
-        if clamped != value:
-            self.value = clamped
+        if (position := value.get('min')) is not None:
+            clamped['min'] = min(max(position, lower), upper)
+        if (position := value.get('max')) is not None:
+            clamped['max'] = min(max(position, lower), upper)
+        return clamped
 
     @property
     def step(self) -> float:
diff --git a/tests/test_range.py b/tests/test_range.py
index b8185bd..17e7975 100644
--- a/tests/test_range.py
+++ b/tests/test_range.py
@@ -43,3 +43,42 @@ async def test_changing_the_bounds_clamps_the_value(user: User, value: dict[str,
     r.min = new_min
     r.max = new_max
     assert r.value == expected
+
+
+@pytest.mark.parametrize('entry_point', ['constructor', 'assignment', 'binding'])
+@pytest.mark.parametrize('value, expected', [
+    ({'min': -20, 'max': 50}, {'min': 0, 'max': 50}),  # below the lower bound
+    ({'min': 50, 'max': 200}, {'min': 50, 'max': 100}),  # above the upper bound
+    ({'min': 20, 'max': 80}, {'min': 20, 'max': 80}),  # inside the bounds
+    ({'min': None, 'max': 200}, {'min': None, 'max': 100}),  # QRange allows None endpoints
+])
+async def test_value_is_clamped(user: User, entry_point: str, value: dict[str, float], expected: dict[str, float]):
+    r: ui.range
+
+    @ui.page('/')
+    def page():
+        nonlocal r
+        r = ui.range(min=0, max=100, value=value if entry_point == 'constructor' else None)
+
+    await user.open('/')
+    if entry_point == 'assignment':
+        r.value = value
+    elif entry_point == 'binding':
+        r.bind_value_from({'value': value}, 'value')
+    assert r.value == expected
+
+
+async def test_change_events_report_only_clamped_values(user: User):
+    r: ui.range
+    changes: list[tuple[dict[str, float] | None, dict[str, float] | None]] = []
+
+    @ui.page('/')
+    def page():
+        nonlocal r
+        r = ui.range(min=0, max=100, value={'min': -20, 'max': 200},
+                     on_change=lambda e: changes.append((e.previous_value, e.value)))
+
+    await user.open('/')
+    assert changes == [], 'clamping the initial value is not a change'
+    r.value = {'min': -10, 'max': 50}
+    assert changes == [({'min': 0, 'max': 100}, {'min': 0, 'max': 50})]

```
