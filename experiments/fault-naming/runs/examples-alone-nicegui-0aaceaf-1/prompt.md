You review one change to the Python project nicegui. The folder you are in holds the whole project twice: in `old/` as it was before the change, in `new/` as it is after it. The commit message and the change itself are below. The change has been merged.

Question: which behaviour that worked before does this change break, or alter without saying so?

You can also run code, with the tool `run`. It runs your own Python script (`code`) or tests of the project (`tests`) against the project before the change (`old`), after it (`new`), or both in turn (`both`). It answers with what was printed and the exit code. There is no network, only the temporary folder can be written to, and each side stops after 60 seconds.

What to do with it:
- Before you answer, try at least three different inputs or situations on both sides.
- Read the change first, then choose them: where the two sides could differ, and where the message announces no difference. An input that only shows the announced change does not help, and neither does one that never reaches the changed code.
- Use what the project's users could really do, and go through its usual entry points where you can, not only through an inner function.
- Put several inputs into one script and run it with `both`: that is one step. Print the result of each input, and catch and print the error of each one, so that one failure does not hide the others.
- If a script fails because of its set-up, that says nothing about the change. Mend it, or try a simpler one. If it still fails after two or three tries, go on by reading, and answer all the same.
- If the two sides differ, check that the message does not announce it and that the old result was right. Then it is a remark. If they do not differ, that holds only for the inputs you tried.
- A fault that you found by reading and could not run counts just as much, if you are sure of it.
- Begin to run early, by step 5 or so, and leave yourself enough steps to answer.
- Do not mention in the first four parts of a remark that you ran something. Put what you ran and what it printed, in short, in `because`.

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

Speed up enqueuing element updates and bindable property access (#6533)

### Motivation

After #6527 and #6528, profiling `label.text = ...` and page
construction showed two remaining hot spots in the update path:

- `Outbox.enqueue_update` stores the element in a
`weakref.WeakValueDictionary`. Each assignment creates a new `KeyedRef`,
and during construction every element is enqueued several times (once
for itself, once by every child, once per prop change), e.g. 20,000
times for 6,000 elements.
- `BindableProperty.__get__` and `__set__` build the attribute name
`'___' + self.name` on every access, up to three times per assignment.

### Implementation

- `Outbox.updates` is a plain `dict`. It became a `WeakValueDictionary`
in #4938, which removed reference cycles between clients and elements.
The weak values do not add anything, though: an element in `updates` is
either still registered in `client.elements`, or it was removed via
`Client.remove_elements` or the rollback of a failed constructor, which
both call `enqueue_delete` and replace the entry with the `deleted`
sentinel. The outbox clears `updates` after each flush, and
`build_response` clears it for the initial page.
`test_no_cyclic_references_when_deleting_elements` and `..._clients`
from #4938 still pass.
- `BindableProperty` computes the attribute name once in `__set_name__`.
The one place that creates a `BindableProperty` outside a class body
(`bindable_dataclass`) calls `__set_name__` explicitly, so it gets the
attribute name as well.

Measured in-process on main vs. this branch:

| | main | this PR |
|---|---|---|
| `label.set_text(...)` | 1.35 µs | 0.88 µs |
| `input.set_value(...)` | 4.67 µs | 3.92 µs |
| setting the text of 100 labels in one outbox tick | 126 µs | 88 µs |
| building 5000 labels | 34.5 ms | 29.6 ms |
| building 6000 mixed elements | 128.6 ms | 112.0 ms |

No new tests: the behavior is unchanged, and the reference tests from
#4938 cover that deleted elements are still freed without the garbage
collector.

### Progress

- [x] The PR title is a short phrase starting with a verb like "Add
...", "Fix ...", "Update ...", "Remove ...", etc.
- [x] The implementation is complete.
- [x] This PR does not address a security issue.
- [x] Pytests are not necessary (see **Implementation**).
- [x] Documentation is not necessary.
- [x] No breaking changes to the public API.




measurements and wording by the model, scope chosen by the author.")

---------

## Change

```diff
diff --git a/nicegui/binding.py b/nicegui/binding.py
index c6db293..7e032d8 100644
--- a/nicegui/binding.py
+++ b/nicegui/binding.py
@@ -267,17 +267,19 @@ class BindableProperty:
 
     def __set_name__(self, _, name: str) -> None:
         self.name = name  # pylint: disable=attribute-defined-outside-init
+        self._attribute_name = '___' + name  # pylint: disable=attribute-defined-outside-init
 
     def __get__(self, owner: Any, _=None) -> Any:
-        return getattr(owner, '___' + self.name)
+        return getattr(owner, self._attribute_name)
 
     def __set__(self, owner: Any, value: Any) -> None:
-        has_attr = hasattr(owner, '___' + self.name)
-        previous_value = getattr(owner, '___' + self.name) if has_attr else None
+        attribute_name = self._attribute_name
+        has_attr = hasattr(owner, attribute_name)
+        previous_value = getattr(owner, attribute_name) if has_attr else None
         value_changed = has_attr and previous_value != value
         if has_attr and not value_changed:
             return
-        setattr(owner, '___' + self.name, value)
+        setattr(owner, attribute_name, value)
         _propagate(owner, (self.name,))
         if value_changed:
             self._handle_change(owner, value, previous_value)
diff --git a/nicegui/element.py b/nicegui/element.py
index e6e6a03..611aa14 100644
--- a/nicegui/element.py
+++ b/nicegui/element.py
@@ -82,7 +82,8 @@ class Element(Visibility):
             parent_slot = slot_stack[-1]
             parent_slot.children.append(self)
             self._parent_slot = weakref.ref(parent_slot)
-            client.outbox.enqueue_update(parent_slot.parent)
+            if not parent_slot.parent.is_deleted:
+                client.outbox.enqueue_update(parent_slot.parent)
 
     def __init_subclass__(cls, *,
                           component: str | Path | None = None,
diff --git a/nicegui/outbox.py b/nicegui/outbox.py
index bf58616..18a6b55 100644
--- a/nicegui/outbox.py
+++ b/nicegui/outbox.py
@@ -36,7 +36,7 @@ class Outbox:
 
     def __init__(self, client: Client) -> None:
         self._client = weakref.ref(client)
-        self.updates: weakref.WeakValueDictionary[ElementId, Element | Deleted] = weakref.WeakValueDictionary()
+        self.updates: dict[ElementId, Element | Deleted] = {}
         self.messages: deque[Message] = deque()
         self.message_history: deque[HistoryEntry] = deque()
         self.next_message_id: int = 0

```
