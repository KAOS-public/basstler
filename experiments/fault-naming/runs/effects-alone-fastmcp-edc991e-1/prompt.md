You review one change to the Python project fastmcp. The folder you are in holds the whole project twice: in `old/` as it was before the change, in `new/` as it is after it. The commit message and the change itself are below. The change has been merged.

Question: which behaviour that worked before does this change break, or alter without saying so?

You also get a list of effects: what the functions this change writes in newly do, or no longer do, compared with before.

How to read it:
- A line without a number names a function. The numbered lines under it are its differences. A function with no numbered line under it has no difference that was found.
- `newly` means only after the change, `no longer` means only before it. `here` means in the function's own code. `[maybe]` means that it is not certain.
- The list was worked out from the code without running it. It can be incomplete, and a line can be wrong. It shows only functions the change writes in, not the code that uses them. It does not say whether a difference is good or bad.

The list:

```
fastmcp.server.providers.base._listed (new function)
fastmcp.server.providers.base._keep_hidden (new function)
  1. newly, here: reads field key [maybe]
fastmcp.server.providers.base.Provider.get_tasks
  2. newly calls: fastmcp.server.providers.base.Provider._apply_task_transforms
  3. no longer calls: fastmcp.server.providers.base.Provider.transforms; fastmcp.server.transforms.Transform.list_prompts; fastmcp.server.transforms.Transform.list_resource_templates; fastmcp.server.transforms.Transform.list_resources; fastmcp.server.transforms.Transform.list_tools; fastmcp.server.transforms.catalog.CatalogTransform.list_prompts; fastmcp.server.transforms.catalog.CatalogTransform.list_resource_templates; fastmcp.server.transforms.catalog.CatalogTransform.list_resources; and 18 more
fastmcp.server.providers.base.Provider._apply_task_transforms (new function)
  4. newly, through what it calls: changes an unknown object [through prompts]; changes fastmcp._compat._installed [through prompts]; changes field collections.abc.Callable.__signature__ [through list_tools]; changes field fastmcp.experimental.transforms.code_mode.CodeMode._built_discovery_tools [through list_tools]; changes field fastmcp.experimental.transforms.code_mode.CodeMode._cached_execute_tool [through list_tools]; changes field logging.Logger.propagate [through prompts]; changes interpreter [through prompts]; changes something held by an unknown object [through list_tools]; changes something held by fastmcp._compat._ALIASES [through prompts]; changes streams [through prompts]; raises b
  5. newly calls: fastmcp.prompts; fastmcp.prompts.base; fastmcp.resources; fastmcp.resources.base; fastmcp.resources.template; fastmcp.server.providers.base.Provider.transforms; fastmcp.server.providers.base._keep_hidden; fastmcp.server.providers.base._listed; fastmcp.server.transforms; fastmcp.server.transforms.Transform.list_prompts; fastmcp.server.transforms.Transform.list_resource_templates; fastmcp.server.transforms.Transform.list_resources; and 24 more
fastmcp.server.providers.fastmcp_provider.FastMCPProvider.get_tasks
  6. newly calls: fastmcp.server.providers.base.Provider._apply_task_transforms
  7. no longer calls: builtins.isinstance; fastmcp.server.providers.base.Provider.transforms; fastmcp.server.transforms.Transform.list_prompts; fastmcp.server.transforms.Transform.list_resource_templates; fastmcp.server.transforms.Transform.list_resources; fastmcp.server.transforms.Transform.list_tools; fastmcp.server.transforms.catalog.CatalogTransform.list_prompts; fastmcp.server.transforms.catalog.CatalogTransform.list_resource_templates; and 18 more
fastmcp.server.providers.local_provider.local_provider.LocalProvider.get_tasks
  8. newly calls: fastmcp.server.providers.base.Provider._apply_task_transforms
  9. no longer calls: builtins.isinstance; fastmcp.server.providers.base.Provider.transforms; fastmcp.server.transforms.Transform.list_prompts; fastmcp.server.transforms.Transform.list_resource_templates; fastmcp.server.transforms.Transform.list_resources; fastmcp.server.transforms.Transform.list_tools; fastmcp.server.transforms.catalog.CatalogTransform.list_prompts; fastmcp.server.transforms.catalog.CatalogTransform.list_resource_templates; and 18 more
fastmcp.server.providers.wrapped_provider._WrappedProvider.get_tasks
  10. newly calls: fastmcp.server.providers.base.Provider._apply_task_transforms
  11. no longer calls: builtins.isinstance; fastmcp.prompts; fastmcp.prompts.base; fastmcp.resources; fastmcp.resources.base; fastmcp.resources.template; fastmcp.server.providers.base.Provider.transforms; fastmcp.server.transforms.Transform.list_prompts; and 25 more
fastmcp.server.server.FastMCP.get_tasks
  12. newly, here: reads field fastmcp.server.providers.openapi.components.OpenAPIResource.task_config [maybe]; reads field fastmcp.server.providers.openapi.components.OpenAPIResourceTemplate.task_config [maybe]; reads field fastmcp.server.providers.proxy.ProxyPrompt.task_config [maybe]; reads field fastmcp.server.providers.proxy.ProxyResource.task_config [maybe]; reads field fastmcp.server.providers.proxy.ProxyTemplate.task_config [maybe]; reads field task_config [maybe]
  13. newly calls: fastmcp.server.providers.base.Provider._apply_task_transforms; fastmcp.utilities.tasks.TaskConfig.supports_tasks
  14. no longer calls: builtins.isinstance; fastmcp.server.providers.base.Provider.transforms; fastmcp.server.transforms.Transform.list_prompts; fastmcp.server.transforms.Transform.list_resource_templates; fastmcp.server.transforms.Transform.list_resources; fastmcp.server.transforms.Transform.list_tools; fastmcp.server.transforms.catalog.CatalogTransform.list_prompts; fastmcp.server.transforms.catalog.CatalogTransform.list_resource_templates; and 18 more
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

tasks: register task tools hidden by search and CodeMode (#5262)

* tasks: keep catalog-hidden task tools registered with Docket

* tasks: keep task tools a catalog transform adds

---------

## Change

```diff
diff --git a/fastmcp_slim/fastmcp/server/providers/base.py b/fastmcp_slim/fastmcp/server/providers/base.py
index 7941039d..83c68792 100644
--- a/fastmcp_slim/fastmcp/server/providers/base.py
+++ b/fastmcp_slim/fastmcp/server/providers/base.py
@@ -31,7 +31,7 @@ from __future__ import annotations
 from collections.abc import AsyncIterator, Sequence
 from contextlib import asynccontextmanager
 from functools import partial
-from typing import TYPE_CHECKING, Any, Literal, cast
+from typing import TYPE_CHECKING, Any, Literal, TypeVar, cast
 
 from typing_extensions import Self
 
@@ -54,6 +54,18 @@ if TYPE_CHECKING:
     from fastmcp.tools.base import Tool
 
 
+_C = TypeVar("_C", bound=FastMCPComponent)
+
+
+def _listed(before: Sequence[_C], after: Sequence[_C]) -> Sequence[_C]:
+    return after
+
+
+def _keep_hidden(before: Sequence[_C], after: Sequence[_C]) -> Sequence[_C]:
+    listed = {c.key for c in after}
+    return [*after, *(c for c in before if c.key not in listed)]
+
+
 class Provider:
     """Base class for dynamic component providers.
 
@@ -512,30 +524,49 @@ class Provider:
                 self._list_prompts,
             )
         )
-        tools = cast("Sequence[Tool]", results[0])
-        resources = cast("Sequence[Resource]", results[1])
-        templates = cast("Sequence[ResourceTemplate]", results[2])
-        prompts = cast("Sequence[Prompt]", results[3])
-
-        # Apply provider's own transforms sequentially
-        # For tasks, we need the fully-transformed names
-        for transform in self.transforms:
-            tools = await transform.list_tools(tools)
-            resources = await transform.list_resources(resources)
-            templates = await transform.list_resource_templates(templates)
-            prompts = await transform.list_prompts(prompts)
-
+        components = [component for result in results for component in result]
         return [
             c
-            for c in [
-                *tools,
-                *resources,
-                *templates,
-                *prompts,
-            ]
+            for c in await self._apply_task_transforms(components)
             if c.task_config.supports_tasks()
         ]
 
+    async def _apply_task_transforms(
+        self, components: Sequence[FastMCPComponent]
+    ) -> list[FastMCPComponent]:
+        """Apply this provider's transforms to components bound for Docket.
+
+        Registration needs the names components are called by, so renaming
+        transforms apply. Catalog transforms (search, CodeMode) only replace
+        what is *listed*: the components they hide stay callable, so they are
+        kept alongside whatever the catalog transform returns.
+        """
+        from fastmcp.prompts.base import Prompt
+        from fastmcp.resources.base import Resource
+        from fastmcp.resources.template import ResourceTemplate
+        from fastmcp.server.transforms.catalog import CatalogTransform
+        from fastmcp.tools.base import Tool
+
+        tools: Sequence[Tool] = [c for c in components if isinstance(c, Tool)]
+        resources: Sequence[Resource] = [
+            c for c in components if isinstance(c, Resource)
+        ]
+        templates: Sequence[ResourceTemplate] = [
+            c for c in components if isinstance(c, ResourceTemplate)
+        ]
+        prompts: Sequence[Prompt] = [c for c in components if isinstance(c, Prompt)]
+
+        for transform in self.transforms:
+            keep = _keep_hidden if isinstance(transform, CatalogTransform) else _listed
+            tools = keep(tools, await transform.list_tools(tools))
+            resources = keep(resources, await transform.list_resources(resources))
+            templates = keep(
+                templates, await transform.list_resource_templates(templates)
+            )
+            prompts = keep(prompts, await transform.list_prompts(prompts))
+
+        return [*tools, *resources, *templates, *prompts]
+
     # -------------------------------------------------------------------------
     # Lifecycle methods
     # -------------------------------------------------------------------------
diff --git a/fastmcp_slim/fastmcp/server/providers/fastmcp_provider.py b/fastmcp_slim/fastmcp/server/providers/fastmcp_provider.py
index 9d0b0a92..4289ab0c 100644
--- a/fastmcp_slim/fastmcp/server/providers/fastmcp_provider.py
+++ b/fastmcp_slim/fastmcp/server/providers/fastmcp_provider.py
@@ -554,28 +554,9 @@ class FastMCPProvider(Provider):
         # Get tasks with child server's transforms already applied
         components = list(await self.server.get_tasks())
 
-        # Separate by type for this provider's transform application
-        tools = [c for c in components if isinstance(c, Tool)]
-        resources = [c for c in components if isinstance(c, Resource)]
-        templates = [c for c in components if isinstance(c, ResourceTemplate)]
-        prompts = [c for c in components if isinstance(c, Prompt)]
-
-        # Apply this provider's transforms sequentially
-        for transform in self.transforms:
-            tools = await transform.list_tools(tools)
-            resources = await transform.list_resources(resources)
-            templates = await transform.list_resource_templates(templates)
-            prompts = await transform.list_prompts(prompts)
-
-        # Filter to only task-eligible components (same as base Provider)
         return [
             c
-            for c in [
-                *tools,
-                *resources,
-                *templates,
-                *prompts,
-            ]
+            for c in await self._apply_task_transforms(components)
             if c.task_config.supports_tasks()
         ]
 
diff --git a/fastmcp_slim/fastmcp/server/providers/local_provider/local_provider.py b/fastmcp_slim/fastmcp/server/providers/local_provider/local_provider.py
index 8336b08e..ebb66257 100644
--- a/fastmcp_slim/fastmcp/server/providers/local_provider/local_provider.py
+++ b/fastmcp_slim/fastmcp/server/providers/local_provider/local_provider.py
@@ -455,27 +455,9 @@ class LocalProvider(
         """
         components = list(self._components.values())
 
-        # Separate by component type for transform application
-        tools = [c for c in components if isinstance(c, Tool)]
-        resources = [c for c in components if isinstance(c, Resource)]
-        templates = [c for c in components if isinstance(c, ResourceTemplate)]
-        prompts = [c for c in components if isinstance(c, Prompt)]
-
-        # Apply this provider's transforms sequentially
-        for transform in self.transforms:
-            tools = await transform.list_tools(tools)
-            resources = await transform.list_resources(resources)
-            templates = await transform.list_resource_templates(templates)
-            prompts = await transform.list_prompts(prompts)
-
         return [
             c
-            for c in [
-                *tools,
-                *resources,
-                *templates,
-                *prompts,
-            ]
+            for c in await self._apply_task_transforms(components)
             if c.task_config.supports_tasks()
         ]
 
diff --git a/fastmcp_slim/fastmcp/server/providers/wrapped_provider.py b/fastmcp_slim/fastmcp/server/providers/wrapped_provider.py
index f33e9d53..035037c4 100644
--- a/fastmcp_slim/fastmcp/server/providers/wrapped_provider.py
+++ b/fastmcp_slim/fastmcp/server/providers/wrapped_provider.py
@@ -103,37 +103,12 @@ class _WrappedProvider(Provider):
 
     async def get_tasks(self) -> Sequence[FastMCPComponent]:
         """Delegate to inner's get_tasks and apply wrapper's transforms."""
-        # Import here to avoid circular imports
-        from fastmcp.prompts.base import Prompt
-        from fastmcp.resources.base import Resource
-        from fastmcp.resources.template import ResourceTemplate
-        from fastmcp.tools.base import Tool
-
         # Get tasks from inner (already has inner's transforms)
         components = list(await self._inner.get_tasks())
 
-        # Apply this wrapper's transforms to the components
-        # We need to apply transforms per component type
-        tools = [c for c in components if isinstance(c, Tool)]
-        resources = [c for c in components if isinstance(c, Resource)]
-        templates = [c for c in components if isinstance(c, ResourceTemplate)]
-        prompts = [c for c in components if isinstance(c, Prompt)]
-
-        # Apply this wrapper's transforms sequentially
-        for transform in self.transforms:
-            tools = await transform.list_tools(tools)
-            resources = await transform.list_resources(resources)
-            templates = await transform.list_resource_templates(templates)
-            prompts = await transform.list_prompts(prompts)
-
         return [
             c
-            for c in [
-                *tools,
-                *resources,
-                *templates,
-                *prompts,
-            ]
+            for c in await self._apply_task_transforms(components)
             if c.task_config.supports_tasks()
         ]
 
diff --git a/fastmcp_slim/fastmcp/server/server.py b/fastmcp_slim/fastmcp/server/server.py
index 6f999f69..001b3ce3 100644
--- a/fastmcp_slim/fastmcp/server/server.py
+++ b/fastmcp_slim/fastmcp/server/server.py
@@ -808,7 +808,7 @@ class FastMCP(
     # are inherited from AggregateProvider which handles aggregation and namespacing
 
     async def get_tasks(self) -> Sequence[FastMCPComponent]:
-        """Get task-eligible components with all transforms applied.
+        """Get task-eligible components with server-level transforms applied.
 
         Overrides AggregateProvider.get_tasks() to apply server-level transforms
         after aggregation. AggregateProvider handles provider-level namespacing.
@@ -816,24 +816,10 @@ class FastMCP(
         # Get tasks from AggregateProvider (handles aggregation and namespacing)
         components = list(await super().get_tasks())
 
-        # Separate by component type for server-level transform application
-        tools = [c for c in components if isinstance(c, Tool)]
-        resources = [c for c in components if isinstance(c, Resource)]
-        templates = [c for c in components if isinstance(c, ResourceTemplate)]
-        prompts = [c for c in components if isinstance(c, Prompt)]
-
-        # Apply server-level transforms sequentially
-        for transform in self.transforms:
-            tools = await transform.list_tools(tools)
-            resources = await transform.list_resources(resources)
-            templates = await transform.list_resource_templates(templates)
-            prompts = await transform.list_prompts(prompts)
-
         return [
-            *tools,
-            *resources,
-            *templates,
-            *prompts,
+            c
+            for c in await self._apply_task_transforms(components)
+            if c.task_config.supports_tasks()
         ]
 
     def add_transform(self, transform: Transform) -> None:
diff --git a/tests/tasks/server/test_task_catalog_transforms.py b/tests/tasks/server/test_task_catalog_transforms.py
new file mode 100644
index 00000000..b3d5bcce
--- /dev/null
+++ b/tests/tasks/server/test_task_catalog_transforms.py
@@ -0,0 +1,112 @@
+"""Task-enabled tools hidden by a catalog transform stay registered with Docket.
+
+Search and CodeMode replace the tool listing with synthetic discovery tools, but
+the tools they hide remain callable. Registration has to follow what is
+callable, not what is listed.
+"""
+
+from __future__ import annotations
+
+from collections.abc import Sequence
+
+import pytest
+
+from fastmcp import Client, FastMCP
+from fastmcp.experimental.transforms.code_mode import CodeMode
+from fastmcp.server.transforms import Namespace
+from fastmcp.server.transforms.catalog import CatalogTransform
+from fastmcp.server.transforms.search import BM25SearchTransform, RegexSearchTransform
+from fastmcp.tools.base import Tool
+from fastmcp.utilities.tasks import TaskConfig
+from fastmcp_tasks import TasksExtension
+from tests.tasks.task_helpers import run_task, running_task_server
+
+
+def make_server() -> FastMCP:
+    mcp = FastMCP("catalog-tasks")
+    mcp.add_extension(TasksExtension())
+
+    @mcp.tool(task=TaskConfig(mode="optional"))
+    async def slow_thing(n: int) -> dict:
+        return {"n": n}
+
+    return mcp
+
+
+@pytest.mark.parametrize(
+    "transform",
+    [BM25SearchTransform(), RegexSearchTransform(), CodeMode()],
+    ids=["bm25", "regex", "code_mode"],
+)
+async def test_server_level_catalog_transform_keeps_hidden_task_tool(transform):
+    mcp = make_server()
+    mcp.add_transform(transform)
+
+    assert [c.name for c in await mcp.get_tasks()] == ["slow_thing"]
+
+    async with running_task_server(mcp):
+        final = await run_task(mcp, "slow_thing", {"n": 2})
+        assert final.status == "completed"
+
+    async with Client(mcp) as client:
+        result = await client.call_tool("slow_thing", {"n": 1})
+    assert result.data == {"n": 1}
+
+
+async def test_provider_level_search_keeps_hidden_task_tool():
+    mcp = make_server()
+    mcp.providers[0].add_transform(BM25SearchTransform())
+
+    assert [c.name for c in await mcp.get_tasks()] == ["slow_thing"]
+
+
+async def test_mounted_child_search_keeps_hidden_task_tool():
+    child = FastMCP("child")
+
+    @child.tool(task=True)
+    async def slow_thing(n: int) -> int:
+        return n
+
+    child.add_transform(BM25SearchTransform())
+    parent = FastMCP("parent")
+    parent.add_extension(TasksExtension())
+    parent.mount(child, namespace="child")
+
+    assert [c.name for c in await parent.get_tasks()] == ["child_slow_thing"]
+
+    async with running_task_server(parent):
+        final = await run_task(parent, "child_slow_thing", {"n": 3})
+        assert final.status == "completed"
+
+
+async def test_renaming_transforms_still_apply_alongside_search():
+    mcp = make_server()
+    mcp.add_transform(Namespace("api"))
+    mcp.add_transform(BM25SearchTransform())
+
+    assert [c.name for c in await mcp.get_tasks()] == ["api_slow_thing"]
+
+
+async def test_search_listing_still_hides_task_tool():
+    mcp = make_server()
+    mcp.add_transform(BM25SearchTransform())
+
+    names = [t.name for t in await mcp.list_tools()]
+    assert "slow_thing" not in names
+
+
+async def test_task_tool_added_by_catalog_transform_is_registered():
+    async def synthetic_slow(n: int) -> int:
+        return n
+
+    class AddsTaskTool(CatalogTransform):
+        async def transform_tools(self, tools: Sequence[Tool]) -> Sequence[Tool]:
+            return [Tool.from_function(synthetic_slow, task=True)]
+
+    mcp = make_server()
+    mcp.add_transform(AddsTaskTool())
+
+    assert sorted(c.name for c in await mcp.get_tasks()) == [
+        "slow_thing",
+        "synthetic_slow",
+    ]

```
