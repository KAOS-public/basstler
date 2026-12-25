You review one change to the Python project agents. The folder you are in holds the whole project twice: in `old/` as it was before the change, in `new/` as it is after it. The commit message and the change itself are below. The change has been merged.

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
