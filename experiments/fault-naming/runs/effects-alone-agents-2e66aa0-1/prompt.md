You review one change to the Python project agents. The folder you are in holds the whole project twice: in `old/` as it was before the change, in `new/` as it is after it. The commit message and the change itself are below. The change has been merged.

Question: which behaviour that worked before does this change break, or alter without saying so?

You also get a list of effects: what the functions this change writes in newly do, or no longer do, compared with before.

How to read it:
- A line without a number names a function. The numbered lines under it are its differences. A function with no numbered line under it has no difference that was found.
- `newly` means only after the change, `no longer` means only before it. `here` means in the function's own code. `[maybe]` means that it is not certain.
- The list was worked out from the code without running it. It can be incomplete, and a line can be wrong. It shows only functions the change writes in, not the code that uses them. It does not say whether a difference is good or bad.

The list:

```
agents.function_schema._build_function_schema
  1. newly, here: reads field path [maybe]; reads field validation_alias [maybe]
  2. newly calls: pydantic.AliasChoices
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

fix: accept advertised argument names for strict tools with AliasPath (#6823)

## Change

```diff
diff --git a/src/agents/function_schema.py b/src/agents/function_schema.py
index 11854ce7..41c87c36 100644
--- a/src/agents/function_schema.py
+++ b/src/agents/function_schema.py
@@ -10,7 +10,7 @@ from typing import Annotated, Any, Literal, cast, get_args, get_origin, get_type
 
 # griffelib exposes the `griffe` package at runtime but currently does not ship typing markers.
 from griffe import Docstring, DocstringSectionKind  # type: ignore[import-untyped]
-from pydantic import BaseModel, ConfigDict, Field, create_model
+from pydantic import AliasChoices, AliasPath, BaseModel, ConfigDict, Field, create_model
 from pydantic.fields import FieldInfo
 
 from .exceptions import ModelBehaviorError, UserError
@@ -553,6 +553,19 @@ def _build_function_schema(
                     Field(default=default, description=field_description),
                 )
 
+            field = fields[name][1]
+            alias = field.validation_alias
+            if strict_json_schema and isinstance(alias, AliasPath):
+                # The schema advertises the parameter name for a single path. Prefer
+                # that key over sibling values, but keep a nested form under the
+                # same key usable. Leave explicit AliasChoices in their declared order.
+                choices = (
+                    AliasChoices(alias, name)
+                    if alias.path[0] == name
+                    else AliasChoices(name, alias)
+                )
+                fields[name] = (ann, FieldInfo.merge_field_infos(field, validation_alias=choices))
+
     # 3. Dynamically build a Pydantic model
     dynamic_model = create_model(
         f"{func_name}_args",
diff --git a/tests/test_function_tool_approval_arguments.py b/tests/test_function_tool_approval_arguments.py
index 02b4c829..99395813 100644
--- a/tests/test_function_tool_approval_arguments.py
+++ b/tests/test_function_tool_approval_arguments.py
@@ -12,6 +12,8 @@ from uuid import UUID
 import pytest
 from pydantic import (
     AfterValidator,
+    AliasChoices,
+    AliasPath,
     BaseModel,
     BeforeValidator,
     Field,
@@ -104,10 +106,62 @@ async def test_plugin_can_prepare_raw_strict_tool_input(monkeypatch):
     assert seen == ["2026-11-26", date(2026, 11, 26)]
 
 
+@pytest.mark.parametrize(
+    "alias,nested",
+    [
+        (AliasPath("location", "city"), {"location": {"city": "Rome"}}),
+        (AliasPath("town"), {"town": "Rome"}),
+        (AliasPath("city", "name"), {"city": {"name": "Rome"}}),
+        (AliasChoices("city", AliasPath("place", 0)), {"place": ["Rome"]}),
+    ],
+)
+async def test_path_alias_accepts_the_advertised_parameter_and_original_path(alias, nested):
+    seen = []
+
+    @tool(failure_error_function=None)
+    def weather(city: Annotated[str, Field(validation_alias=alias)] = "London") -> str:
+        seen.append(city)
+        return city
+
+    assert list(weather.params_json_schema["properties"]) == ["city"]
+    assert weather.params_json_schema["required"] == ["city"]
+    for arguments in ({"city": "Paris"}, nested, {}):
+        await run_agent(scripted_agent(weather, json.dumps(arguments)), "go")
+    assert seen == ["Paris", "Rome", "London"]
+
+
+async def test_advertised_argument_is_not_replaced_by_a_sibling_path():
+    seen = []
+
+    @tool(failure_error_function=None)
+    def weather(
+        cities: list[str], city: Annotated[str, Field(validation_alias=AliasPath("cities", 0))]
+    ) -> str:
+        seen.append((cities, city))
+        return city
+
+    await run_agent(scripted_agent(weather, '{"cities":["Rome"],"city":"Paris"}'), "go")
+    assert seen == [(["Rome"], "Paris")]
+
+
+async def test_path_alias_keeps_validation_and_unrelated_aliases():
+    seen = []
+
+    day_field = Field(validation_alias=AliasPath("dates", 0), strict=True)
+    city_field = Field("London", alias="town")
+
+    @tool(failure_error_function=None)
+    def weather(day: date = day_field, city: str = city_field) -> str:
+        seen.append((day, city))
+        return city
+
+    assert list(weather.params_json_schema["properties"]) == ["day", "town"]
+    await run_agent(scripted_agent(weather, '{"day":"2026-11-26","city":"Paris"}'), "go")
+    assert seen == [(date(2026, 11, 26), "London")]
+
+
 @pytest.mark.parametrize("key", ["day", "when"])
 async def test_strict_wire_arguments_use_the_selected_alias(key):
-    from pydantic import AliasChoices
-
     class Record(BaseModel, strict=True):
         day: date = Field(validation_alias=AliasChoices("day", "when"))
 
@@ -125,8 +179,6 @@ async def test_strict_wire_arguments_use_the_selected_alias(key):
 
 @pytest.mark.parametrize("dates,expected", [([None], None), ([], date(2026, 11, 26))])
 async def test_alias_path_precedence_preserves_sibling_input(dates, expected):
-    from pydantic import AliasChoices, AliasPath
-
     class Record(BaseModel, strict=True, validate_by_name=True):
         dates: list[str | None]
         day: date | None = Field(validation_alias=AliasChoices(AliasPath("dates", 0), "when"))
@@ -706,8 +758,6 @@ async def test_resume_selection_reuses_preparation_or_requires_approval(invalid)
 
 @pytest.mark.parametrize("complex_alias", [False, True])
 async def test_nested_input_aliases_keep_original_policy_keys(complex_alias):
-    from pydantic import AliasChoices
-
     seen = []
     effects = []
 

```
