You review one change to the Python project fastmcp. The folder you are in holds the whole project twice: in `old/` as it was before the change, in `new/` as it is after it. The commit message and the change itself are below. The change has been merged.

Question: which behaviour that worked before does this change break, or alter without saying so?

You also get a list of effects: what the functions this change writes in newly do, or no longer do, compared with before.

How to read it:
- A line without a number names a function. The numbered lines under it are its differences. A function with no numbered line under it has no difference that was found.
- `newly` means only after the change, `no longer` means only before it. `here` means in the function's own code. `[maybe]` means that it is not certain.
- The list was worked out from the code without running it. It can be incomplete, and a line can be wrong. It shows only functions the change writes in, not the code that uses them. It does not say whether a difference is good or bad.

The list:

```
fastmcp_remote.cli.build_proxy (new function)
  1. newly, through what it calls: changes an unknown object [through create_proxy]; changes fastmcp._compat._installed [through create_proxy]; changes field collections.abc.Callable.__signature__ [through create_proxy]; changes field logging.Logger.propagate [through create_proxy]; changes interpreter [through create_proxy]; changes something held by an unknown object [through create_proxy]; changes something held by fastmcp._compat._ALIASES [through create_proxy]; changes streams [through create_proxy]; raises builtins.AttributeError [through create_proxy]; raises builtins.FileNotFoundError [through create_proxy]; raises builtins.ImportError [through create_proxy]; raises builtins.RuntimeErro
  2. newly calls: fastmcp.server.server.FastMCP.add_transform; fastmcp.server.server.create_proxy; fastmcp_remote.cli.IgnoreTools.__init__
fastmcp_remote.cli.run
  3. newly calls: fastmcp_remote.cli.build_proxy
  4. no longer calls: fastmcp.server.server.FastMCP.add_transform; fastmcp.server.server.create_proxy; fastmcp_remote.cli.IgnoreTools.__init__
fastmcp.server.providers.addressing.tool_identity (new function)
  5. newly, here: reads fastmcp.server.providers.addressing.TOOL_HASH_META_KEY; reads field fastmcp.utilities.components.FastMCPComponent.meta
fastmcp.server.providers.addressing.is_app_tool_with_identity (new function)
  6. newly, here: reads field fastmcp.utilities.components.FastMCPComponent.meta
  7. newly calls: fastmcp.server.providers.addressing.tool_identity
fastmcp.server.providers.aggregate.AggregateProvider._get_tool_by_hash (new function)
  8. newly, here: raises builtins.BaseException or a subclass; raises builtins.IndexError or a subclass [maybe]; raises fastmcp.exceptions.ToolError; raises fastmcp.exceptions.ToolError or a subclass; reads field fastmcp.server.providers.aggregate.AggregateProvider.provider_error_strategy; reads field fastmcp.server.providers.aggregate.AggregateProvider.providers
  9. newly calls: fastmcp.exceptions.FastMCPError.__init__; fastmcp.server.providers.base.Provider.get_tool_by_hash; fastmcp.utilities.async_utils.gather
fastmcp.server.providers.base.Provider.get_tool.<locals>.base
  10. newly calls: fastmcp.server.providers.addressing.tool_identity; fastmcp.server.providers.base.Provider._check_hashed_target; fastmcp.server.providers.base.hashed_lookup_target; fastmcp.server.server.FastMCP._check_hashed_target; fastmcp.utilities.versions.VersionSpec.matches
  11. no longer: reads field fastmcp.prompts.base.Prompt.auth; reads field fastmcp.resources.base.Resource.auth; reads field fastmcp.resources.template.ResourceTemplate.auth
fastmcp.server.providers.base.Provider.get_tool_by_hash
  12. newly, here: reads fastmcp.server.providers.base._hashed_lookup
  13. newly, through what it calls: raises fastmcp.exceptions.ToolError [through _get_tool_by_hash]; raises fastmcp.exceptions.ToolError or a subclass [through _get_tool_by_hash]
  14. newly calls: contextvars.ContextVar.reset; contextvars.ContextVar.set; fastmcp.server.providers.addressing.tool_identity; fastmcp.server.providers.aggregate.AggregateProvider._get_tool_by_hash; fastmcp.server.providers.base.Provider._get_tool_by_hash; fastmcp.server.providers.base.Provider.get_tool; fastmcp.server.providers.base.Provider.transforms; fastmcp.server.providers.base._listed_name; fastmcp.server.providers.fastmcp_provider.FastMCPProvider._get_tool_by_hash; fastmcp.server.providers.proxy.ProxyProvider._get_tool_by_hash; fastmcp.server.providers.wrapped_provider._WrappedProvider._get_tool_by_hash; fastmcp.server.server.FastMCP.get_tool
  15. no longer calls: builtins.dict.get; builtins.isinstance; builtins.str.model_dump; fastmcp.apps.app.FastMCPApp._get_tool; fastmcp.apps.generative.GenerativeUI._get_tool; fastmcp.server.providers.addressing; fastmcp.server.providers.aggregate.AggregateProvider._get_tool; fastmcp.server.providers.base.Provider._get_tool; and 9 more
  16. no longer: reads field fastmcp.prompts.base.Prompt.auth; reads field fastmcp.resources.base.Resource.auth; reads field fastmcp.resources.template.ResourceTemplate.auth
fastmcp.server.providers.base.Provider._check_hashed_target (new function)
fastmcp.server.providers.base.Provider._get_tool_by_hash (new function)
  17. newly, through what it calls: changes an unknown object [through _get_tool]; changes fastmcp._compat._installed [through _get_tool]; changes field builtins.NoneType._fastmcp_state_prefix [through _get_tool]; changes field collections.abc.Callable.__signature__ [through _get_tool]; changes field fastmcp.apps.generative.GenerativeUI._setup_done [through _get_tool]; changes field fastmcp.server.providers.filesystem.FileSystemProvider._reload_generation [through _get_tool]; changes field fastmcp.server.providers.filesystem.FileSystemProvider._reload_lock [through _get_tool]; changes field fastmcp.server.providers.proxy.ProxyProvider._tools_cache [through _get_tool]; changes field fastmcp.serve
  18. newly calls: fastmcp.apps.app.FastMCPApp._get_tool; fastmcp.apps.generative.GenerativeUI._get_tool; fastmcp.server.providers.addressing.is_app_tool_with_identity; fastmcp.server.providers.aggregate.AggregateProvider._get_tool; fastmcp.server.providers.base.Provider._get_tool; fastmcp.server.providers.fastmcp_provider.FastMCPProvider._get_tool; fastmcp.server.providers.filesystem.FileSystemProvider._get_tool; fastmcp.server.providers.local_provider.local_provider.LocalProvider._get_tool; fastmcp.server.providers.openapi.provider.OpenAPIProvider._get_tool; fastmcp.server.providers.proxy.ProxyProvider._get_tool; fastmcp.server.providers.wrapped_provider._WrappedProvider._get_tool; fastmcp.ser
fastmcp.server.providers.base.hashed_lookup_target (new function)
  19. newly, here: reads fastmcp.server.providers.base._hashed_lookup; reads field active [maybe]; reads field provider [maybe]; reads field tool [maybe]
  20. newly calls: contextvars.ContextVar.get
fastmcp.server.providers.base._listed_name (new function)
  21. newly, here: raises builtins.IndexError or a subclass [maybe]; reads field fastmcp.utilities.components.FastMCPComponent.name [maybe]; reads field name [maybe]
  22. newly, through what it calls: changes an unknown object [through list_tools]; changes fastmcp._compat._installed [through list_tools]; changes field collections.abc.Callable.__signature__ [through list_tools]; changes field fastmcp.experimental.transforms.code_mode.CodeMode._built_discovery_tools [through list_tools]; changes field fastmcp.experimental.transforms.code_mode.CodeMode._cached_execute_tool [through list_tools]; changes field logging.Logger.propagate [through list_tools]; changes interpreter [through list_tools]; changes something held by an unknown object [through list_tools]; changes something held by fastmcp._compat._ALIASES [through list_tools]; changes streams [through lis
  23. newly calls: fastmcp.server.providers.addressing.tool_identity; fastmcp.server.transforms.Transform.list_tools; fastmcp.server.transforms.catalog.CatalogTransform.list_tools; fastmcp.server.transforms.namespace.Namespace.list_tools; fastmcp.server.transforms.prompts_as_tools.PromptsAsTools.list_tools; fastmcp.server.transforms.resources_as_tools.ResourcesAsTools.list_tools; fastmcp.server.transforms.tool_transform.ToolTransform.list_tools; fastmcp.server.transforms.version_filter.VersionFilter.list_tools; fastmcp.server.transforms.visibility.Visibility.list_tools; fastmcp_remote.cli.IgnoreTools.list_tools; pydantic.BaseModel.list_tools
fastmcp.server.providers.fastmcp_provider.FastMCPProvider._get_tool_by_hash (new function)
  24. newly, here: reads field fastmcp.server.providers.fastmcp_provider.FastMCPProvider.server
  25. newly, through what it calls: changes an unknown object [through get_tool_by_hash]; changes fastmcp._compat._installed [through get_tool_by_hash]; changes field builtins.NoneType._fastmcp_state_prefix [through get_tool_by_hash]; changes field collections.abc.Callable.__signature__ [through get_tool_by_hash]; changes field fastmcp.apps.generative.GenerativeUI._setup_done [through get_tool_by_hash]; changes field fastmcp.server.providers.filesystem.FileSystemProvider._reload_generation [through get_tool_by_hash]; changes field fastmcp.server.providers.filesystem.FileSystemProvider._reload_lock [through get_tool_by_hash]; changes field fastmcp.server.providers.proxy.ProxyProvider._tools_cache
  26. newly calls: fastmcp.server.providers.base.Provider.get_tool_by_hash; fastmcp.server.providers.fastmcp_provider.FastMCPProviderTool.wrap
fastmcp.server.providers.proxy.ProxyProvider._get_tool_by_hash (new function)
  27. newly, here: raises builtins.AssertionError; raises builtins.ValueError or a subclass [maybe]; raises fastmcp.exceptions.ToolError; reads field fastmcp.server.providers.proxy.ProxyProvider._cache_ttl; reads field fastmcp.server.providers.proxy.ProxyProvider._tools_cache; reads field fastmcp.server.providers.proxy._CacheEntry.items [maybe]; reads field name [maybe]
  28. newly, through what it calls: changes an unknown object [through _list_tools]; changes fastmcp._compat._installed [through _list_tools]; changes field fastmcp.server.providers.proxy.ProxyProvider._tools_cache [through _list_tools]; changes field logging.Logger.propagate [through _list_tools]; changes interpreter [through _list_tools]; changes something held by fastmcp._compat._ALIASES [through _list_tools]; changes streams [through _list_tools]; raises mcp.shared.exceptions.MCPError or a subclass [through _list_tools]
  29. newly calls: builtins.max; fastmcp.exceptions.FastMCPError.__init__; fastmcp.server.providers.addressing.is_app_tool_with_identity; fastmcp.server.providers.proxy.ProxyProvider._list_tools; fastmcp.server.providers.proxy._CacheEntry.is_fresh; fastmcp.utilities.versions.version_sort_key
fastmcp.server.providers.wrapped_provider._WrappedProvider._get_tool_by_hash (new function)
  30. newly, here: reads field fastmcp.server.providers.wrapped_provider._WrappedProvider._inner
  31. newly, through what it calls: changes an unknown object [through get_tool_by_hash]; changes fastmcp._compat._installed [through get_tool_by_hash]; changes field builtins.NoneType._fastmcp_state_prefix [through get_tool_by_hash]; changes field collections.abc.Callable.__signature__ [through get_tool_by_hash]; changes field fastmcp.apps.generative.GenerativeUI._setup_done [through get_tool_by_hash]; changes field fastmcp.server.providers.filesystem.FileSystemProvider._reload_generation [through get_tool_by_hash]; changes field fastmcp.server.providers.filesystem.FileSystemProvider._reload_lock [through get_tool_by_hash]; changes field fastmcp.server.providers.proxy.ProxyProvider._tools_cache
  32. newly calls: fastmcp.server.providers.base.Provider.get_tool_by_hash
fastmcp.server.server.FastMCP._rebind_prefab_tool_names
  33. newly calls: fastmcp.server.providers.addressing.tool_identity
  34. no longer calls: fastmcp.server.server._tool_identity
fastmcp.server.server.FastMCP._get_tool
  35. newly calls: fastmcp.server.server.FastMCP._check_auth
  36. no longer calls: fastmcp.server.server._get_auth_context; fastmcp.utilities.authorization.run_auth_checks
  37. no longer: reads field fastmcp.prompts.base.Prompt.auth; reads field fastmcp.resources.base.Resource.auth; reads field fastmcp.resources.template.ResourceTemplate.auth
fastmcp.server.server.FastMCP._check_auth (new function)
  38. newly, here: reads field fastmcp.tools.base.Tool.auth
  39. newly, through what it calls: changes an unknown object [through _get_auth_context]; changes fastmcp._compat._installed [through _get_auth_context]; changes field logging.Logger.propagate [through _get_auth_context]; changes interpreter [through _get_auth_context]; changes something held by fastmcp._compat._ALIASES [through _get_auth_context]; changes streams [through _get_auth_context]; raises builtins.AttributeError [through _get_auth_context]; raises builtins.ImportError [through _get_auth_context]; raises builtins.TypeError [through _get_auth_context]
  40. newly calls: fastmcp.server.server._get_auth_context; fastmcp.utilities.authorization.run_auth_checks
fastmcp.server.server.FastMCP._check_hashed_target (new function)
  41. newly, through what it calls: changes an unknown object [through _check_auth]; changes fastmcp._compat._installed [through _check_auth]; changes field logging.Logger.propagate [through _check_auth]; changes interpreter [through _check_auth]; changes something held by fastmcp._compat._ALIASES [through _check_auth]; changes streams [through _check_auth]; raises builtins.AttributeError [through _check_auth]; raises builtins.ImportError [through _check_auth]; raises builtins.TypeError [through _check_auth]
  42. newly calls: fastmcp.server.server.FastMCP._check_auth
fastmcp.server.server.FastMCP.get_tool
  43. newly calls: fastmcp.server.providers.addressing.tool_identity; fastmcp.server.providers.base.hashed_lookup_target
fastmcp.server.server.FastMCP.call_tool
  44. newly calls: fastmcp.server.providers.base.Provider.get_tool_by_hash
  45. no longer calls: fastmcp.server.providers; fastmcp.server.providers.addressing; fastmcp.server.providers.aggregate.AggregateProvider.get_tool_by_hash; fastmcp.server.server._get_auth_context; fastmcp.utilities.authorization.run_auth_checks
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

Apply transforms, enabled state, and auth to hashed tool lookups (#5415)

FastMCPApp UIs call backend tools by a hashed name (`<hash>_<local_name>`) that survives renames, namespaces and proxies. This change makes those calls resolve through the same public `get_tool` lookup as a call by name, at every layer of composition. Transforms, `get_tool` overrides, session transforms, enabled filtering (including the fallback past a disabled highest version), version filters and auth now behave identically for both kinds of call. A hashed name resolves to the tool it identifies.

Renames from namespaces, `ToolTransform` and `mount(tool_names=...)` still resolve. Tool search and code mode, which replace the tool listing but pass name lookups through, still reach app tools by hash. The apps architecture docs describe the lookup.

## Change

```diff
diff --git a/docs/apps/architecture.mdx b/docs/apps/architecture.mdx
index c7f316be..9e0ff182 100644
--- a/docs/apps/architecture.mdx
+++ b/docs/apps/architecture.mdx
@@ -95,17 +95,15 @@ Give each copy its own app name. Two tenants running the same product want `Fast
 
 ### The hashed lookup fallback
 
-The identity-addressed form `<hash>_<local_name>` remains callable. FastMCP first tries normal tool resolution; if no tool matches and the name has that shape, it calls `get_tool_by_hash(hash, local_name)`, which walks the provider tree directly, skipping transforms.
+The identity-addressed form `<hash>_<local_name>` remains callable. FastMCP first tries normal tool resolution; if no tool matches and the name has that shape, it calls `get_tool_by_hash(hash, local_name)`, which resolves the tool through the same lookup as its listed name. Transforms, enabled state, and authorization apply to a hashed name exactly as they do to a name call.
 
 When one identity is claimed by more than one tool — which happens when the same app is composed into two branches — the call is refused rather than resolved, since picking either one would silently route into the wrong branch.
 
-Authorization still applies. The hashed path skips name and visibility transforms, but auth checks still run against the tool's `auth` config before execution.
-
 Hashed tool names provide stable routing identities, not secrets or access controls. Knowing a hashed name grants no additional authorization, and hiding it from a model's tool list does not restrict access.
 
 ### Provider delegation
 
-`get_tool_by_hash` is defined on the `Provider` base class and overridden by aggregate and wrapped providers. Aggregate providers fan out the lookup across child providers in parallel. Wrapped providers (like `FastMCPProvider`, which wraps a nested `FastMCP` server) delegate to the inner server's hashed lookup. Backend tools are reachable through any depth of composition.
+`get_tool_by_hash` is defined on the `Provider` base class. Providers override `_get_tool_by_hash` to find a tool by its identity, and the base class resolves the result through the provider's public `get_tool`. Aggregate providers fan out the lookup across child providers in parallel. Wrapped providers (like `FastMCPProvider`, which wraps a nested `FastMCP` server) delegate to the inner server's hashed lookup. Backend tools are reachable through any depth of composition.
 
 ## The renderer
 
diff --git a/fastmcp_remote/fastmcp_remote/cli.py b/fastmcp_remote/fastmcp_remote/cli.py
index 6c917eef..f72aacb6 100644
--- a/fastmcp_remote/fastmcp_remote/cli.py
+++ b/fastmcp_remote/fastmcp_remote/cli.py
@@ -23,6 +23,7 @@ from fastmcp import Client
 from fastmcp.client.auth import OAuth
 from fastmcp.client.transports import SSETransport, StreamableHttpTransport
 from fastmcp.server import create_proxy
+from fastmcp.server.providers.proxy import FastMCPProxy
 from fastmcp.server.transforms import GetToolNext, Transform
 from fastmcp.tools import Tool
 from fastmcp.utilities.versions import VersionSpec
@@ -259,15 +260,19 @@ def build_transport(config: RemoteConfig) -> SSETransport | StreamableHttpTransp
     )
 
 
-async def run(config: RemoteConfig) -> None:
-    client = Client(build_transport(config))
+def build_proxy(client: Client, ignore_tools: Sequence[str]) -> FastMCPProxy:
     server = create_proxy(
         client,
         name="fastmcp-remote",
         provider_error_strategy="raise",
     )
-    if config.ignore_tools:
-        server.add_transform(IgnoreTools(config.ignore_tools))
+    if ignore_tools:
+        server.add_transform(IgnoreTools(ignore_tools))
+    return server
+
+
+async def run(config: RemoteConfig) -> None:
+    server = build_proxy(Client(build_transport(config)), config.ignore_tools)
     await server.run_async(
         transport="stdio",
         show_banner=config.show_banner,
diff --git a/fastmcp_slim/fastmcp/server/providers/addressing.py b/fastmcp_slim/fastmcp/server/providers/addressing.py
index 7a9b09d4..5b8ef0a2 100644
--- a/fastmcp_slim/fastmcp/server/providers/addressing.py
+++ b/fastmcp_slim/fastmcp/server/providers/addressing.py
@@ -4,9 +4,10 @@ Each FastMCPApp backend tool gets a deterministic hash computed from its
 app name + tool name. The hash serves two purposes:
 
 1. **Backend-tool routing.** Tools with ``"app"`` in their visibility are
-   callable via ``<hash>_<local_name>``. The dispatcher parses the prefix,
-   then walks providers recursively (same pattern as the old ``get_app_tool``)
-   to find a tool whose stored hash matches.
+   callable via ``<hash>_<local_name>``. The dispatcher parses the prefix
+   and calls ``get_tool_by_hash``, which finds the tool whose stored hash
+   matches and applies the same transforms, visibility, and auth as a lookup
+   by the tool's listed name.
 
 2. **Per-tool Prefab renderer URIs.** Each prefab tool gets a unique renderer
    resource at ``ui://prefab/tool/<hash>/renderer.html``. ``list_resources``
@@ -28,6 +29,10 @@ forwarding, so it must survive the wire.
 from __future__ import annotations
 
 import hashlib
+from typing import TYPE_CHECKING
+
+if TYPE_CHECKING:
+    from fastmcp.tools.base import Tool
 
 #: Length of the hex hash prefix used in URIs and backend-tool names.
 HASH_LENGTH = 12
@@ -45,6 +50,26 @@ def hash_tool(app_name: str, tool_name: str) -> str:
     return hashlib.sha256(payload).hexdigest()[:HASH_LENGTH]
 
 
+def tool_identity(tool: Tool) -> str | None:
+    """Read a tool's stored identity hash, if it carries one."""
+    meta = tool.meta
+    if not meta:
+        return None
+    fastmcp_meta = meta.get("fastmcp")
+    if not isinstance(fastmcp_meta, dict):
+        return None
+    identity = fastmcp_meta.get(TOOL_HASH_META_KEY)
+    return identity if isinstance(identity, str) else None
+
+
+def is_app_tool_with_identity(tool: Tool, tool_hash: str) -> bool:
+    """Whether a tool carries this identity hash and is callable by apps."""
+    meta = tool.meta or {}
+    ui_meta = meta.get("ui")
+    visibility = ui_meta.get("visibility", []) if isinstance(ui_meta, dict) else []
+    return tool_identity(tool) == tool_hash and "app" in visibility
+
+
 def hashed_backend_name(app_name: str, tool_name: str) -> str:
     """Format the universal name for a backend tool: ``<hash>_<local_name>``."""
     return f"{hash_tool(app_name, tool_name)}_{tool_name}"
diff --git a/fastmcp_slim/fastmcp/server/providers/aggregate.py b/fastmcp_slim/fastmcp/server/providers/aggregate.py
index 3334c7ff..a31cb7a0 100644
--- a/fastmcp_slim/fastmcp/server/providers/aggregate.py
+++ b/fastmcp_slim/fastmcp/server/providers/aggregate.py
@@ -286,9 +286,12 @@ class AggregateProvider(Provider):
                 return r
         return None
 
-    async def get_tool_by_hash(self, tool_hash: str, tool_name: str) -> Tool | None:
+    async def _get_tool_by_hash(self, tool_hash: str, tool_name: str) -> Tool | None:
         """Query all child providers for a tool matching a hash.
 
+        Each child applies its own transforms, so a child that hides the tool
+        does not answer.
+
         The hash identifies a tool by app name and registered name, with no
         mount-point component, so composing one app into two branches yields
         two distinct tools claiming the same identity. That is ambiguous
diff --git a/fastmcp_slim/fastmcp/server/providers/base.py b/fastmcp_slim/fastmcp/server/providers/base.py
index 1eb08f66..8119a5e8 100644
--- a/fastmcp_slim/fastmcp/server/providers/base.py
+++ b/fastmcp_slim/fastmcp/server/providers/base.py
@@ -30,11 +30,17 @@ from __future__ import annotations
 
 from collections.abc import AsyncIterator, Iterator, Sequence
 from contextlib import asynccontextmanager, contextmanager
+from contextvars import ContextVar
+from dataclasses import dataclass
 from functools import partial
 from typing import TYPE_CHECKING, Any, Literal, TypeVar, cast
 
 from typing_extensions import Self
 
+from fastmcp.server.providers.addressing import (
+    is_app_tool_with_identity,
+    tool_identity,
+)
 from fastmcp.server.transforms.visibility import Visibility
 from fastmcp.utilities.async_utils import gather
 from fastmcp.utilities.components import FastMCPComponent
@@ -209,7 +215,15 @@ class Provider:
         """
 
         async def base(n: str, *, version: VersionSpec | None = None) -> Tool | None:
-            return await self._get_tool(n, version)
+            found = hashed_lookup_target(self)
+            if found is None or n != found.name:
+                return await self._get_tool(n, version)
+            if version is None or version.matches(found.version):
+                return await self._check_hashed_target(found)
+            other = await self._get_tool(n, version)
+            if other is not None and tool_identity(other) == tool_identity(found):
+                return other
+            return None
 
         chain: GetToolNext = cast("GetToolNext", base)
         for transform in self.transforms:
@@ -247,28 +261,74 @@ class Provider:
         return None
 
     async def get_tool_by_hash(self, tool_hash: str, tool_name: str) -> Tool | None:
-        """Look up an app-visible tool by its deterministic hash.
+        """Get an app-visible tool by its identity hash, through `get_tool()`.
+
+        The identity hash survives renaming, so `_get_tool_by_hash()` finds
+        the tool beneath this provider's transforms. Its name above the
+        transforms comes from their listing, and the tool is then looked up
+        under that name with `get_tool()`, the same public lookup a name call
+        uses. While that lookup runs, the bottom of the chain answers the
+        found tool for its own name and looks up every other name as usual,
+        so transforms and `get_tool()` overrides decide exactly as they would
+        for a name call, while a different tool sharing the name cannot take
+        the found tool's place. A version constraint the found tool does not
+        meet is looked up as usual and accepted only for the same identity.
+        A nested lookup of that same name on this provider while the hashed
+        lookup runs resolves to the found tool; tasks started during the
+        lookup resolve names as usual once it finishes.
+
+        Note: Like `get_tool()`, this does NOT filter disabled components. The
+        Server (FastMCP) performs enabled filtering after all transforms.
+
+        Args:
+            tool_hash: The identity hash from a `<hash>_<local_name>` name.
+            tool_name: The local tool name from the same name.
 
-        Same recursive-walk semantics as ``get_app_tool`` but matches on
-        ``meta["fastmcp"]["tool_hash"]`` instead of the app name tag.
-        Used by the dispatcher when receiving hashed backend-tool calls.
+        Returns:
+            The tool if found and not hidden (may be marked disabled), else None.
         """
-        from fastmcp.server.providers.addressing import TOOL_HASH_META_KEY
+        found = await self._get_tool_by_hash(tool_hash, tool_name)
+        if found is None:
+            return None
+        name = await _listed_name(self.transforms, found)
+        if name is None:
+            return None
 
+        state = _HashedLookup(provider=self, tool=found)
+        token = _hashed_lookup.set(state)
+        try:
+            tool = await self.get_tool(name)
+        finally:
+            state.active = False
+            _hashed_lookup.reset(token)
+
+        if tool is None or tool_identity(tool) != tool_hash:
+            return None
+        return tool
+
+    async def _check_hashed_target(self, tool: Tool) -> Tool | None:
+        """Apply this provider's own checks to the tool a hashed lookup found.
+
+        During `get_tool_by_hash()` the bottom of the `get_tool()` chain
+        answers the found tool in place of `_get_tool()`. A provider whose
+        `_get_tool()` checks the tool it returns, as the server does for auth,
+        overrides this to make the same check, so the found tool is checked
+        before any transform runs, as a name lookup checks it. The default
+        accepts the tool.
+        """
+        return tool
+
+    async def _get_tool_by_hash(self, tool_hash: str, tool_name: str) -> Tool | None:
+        """Look up an app-visible tool by its identity hash, before transforms.
+
+        Matches on ``meta["fastmcp"]["tool_hash"]`` and requires ``"app"`` in
+        the tool's visibility. The default looks the tool up by its local name
+        via `_get_tool()`. Providers whose tools can be renamed beneath them
+        override this to search by identity instead.
+        """
         tool = await self._get_tool(tool_name)
-        if tool is not None:
-            meta = tool.meta or {}
-            fastmcp_meta = meta.get("fastmcp")
-            ui_meta = meta.get("ui")
-            visibility = (
-                ui_meta.get("visibility", []) if isinstance(ui_meta, dict) else []
-            )
-            if (
-                isinstance(fastmcp_meta, dict)
-                and fastmcp_meta.get(TOOL_HASH_META_KEY) == tool_hash
-                and "app" in visibility
-            ):
-                return tool
+        if tool is not None and is_app_tool_with_identity(tool, tool_hash):
+            return tool
         return None
 
     async def list_resources(self) -> Sequence[Resource]:
@@ -712,3 +772,54 @@ class Provider:
             )
         )
         return self
+
+
+@dataclass
+class _HashedLookup:
+    """A running `get_tool_by_hash()` on one provider.
+
+    Tasks started during the lookup copy the context that holds this object,
+    so `active` is cleared when the lookup ends rather than relying on the
+    context variable being reset in every copy.
+    """
+
+    provider: Provider
+    tool: Tool
+    active: bool = True
+
+
+_hashed_lookup: ContextVar[_HashedLookup | None] = ContextVar(
+    "_hashed_lookup", default=None
+)
+
+
+def hashed_lookup_target(provider: Provider) -> Tool | None:
+    """The tool a running `get_tool_by_hash()` on `provider` found, if any."""
+    current = _hashed_lookup.get()
+    if current is None or not current.active or current.provider is not provider:
+        return None
+    return current.tool
+
+
+async def _listed_name(transforms: Sequence[Transform], tool: Tool) -> str | None:
+    """The name `tool` is listed under after passing through `transforms`.
+
+    Each transform's listing gives the tool's name above it. A transform that
+    does not list the tool, such as a catalog transform that replaces the
+    listing, leaves the name unchanged, which is the name a lookup through it
+    would use. Returns None if a transform lists the identity under more
+    than one name.
+    """
+    identity = tool_identity(tool)
+    current = tool
+    for transform in transforms:
+        listed = [
+            t
+            for t in await transform.list_tools([current])
+            if tool_identity(t) == identity
+        ]
+        if len({t.name for t in listed}) > 1:
+            return None
+        if listed:
+            current = listed[0]
+    return current.name
diff --git a/fastmcp_slim/fastmcp/server/providers/fastmcp_provider.py b/fastmcp_slim/fastmcp/server/providers/fastmcp_provider.py
index 46cb1d71..d71675b5 100644
--- a/fastmcp_slim/fastmcp/server/providers/fastmcp_provider.py
+++ b/fastmcp_slim/fastmcp/server/providers/fastmcp_provider.py
@@ -464,8 +464,14 @@ class FastMCPProvider(Provider):
         wrapped._original_name = hashed_backend_name(app_name, tool_name)
         return wrapped
 
-    async def get_tool_by_hash(self, tool_hash: str, tool_name: str) -> Tool | None:
-        """Delegate to nested server's get_tool_by_hash, wrapping for middleware."""
+    async def _get_tool_by_hash(self, tool_hash: str, tool_name: str) -> Tool | None:
+        """Delegate to nested server's get_tool_by_hash, wrapping for middleware.
+
+        The nested server applies its own transforms, visibility, and auth.
+        The call is forwarded under the hashed name so the nested server
+        resolves the same tool again rather than whatever its listed name
+        reaches.
+        """
         raw_tool = await self.server.get_tool_by_hash(tool_hash, tool_name)
         if raw_tool is None:
             return None
diff --git a/fastmcp_slim/fastmcp/server/providers/proxy.py b/fastmcp_slim/fastmcp/server/providers/proxy.py
index 23f04a3f..967c4858 100644
--- a/fastmcp_slim/fastmcp/server/providers/proxy.py
+++ b/fastmcp_slim/fastmcp/server/providers/proxy.py
@@ -57,6 +57,7 @@ from fastmcp.resources.template import forward_uri
 from fastmcp.server.context import Context
 from fastmcp.server.dependencies import fastmcp_request_ctx, get_context
 from fastmcp.server.middleware import CallNext, Middleware, MiddlewareContext
+from fastmcp.server.providers.addressing import is_app_tool_with_identity
 from fastmcp.server.providers.aggregate import ProviderErrorStrategy
 from fastmcp.server.providers.base import Provider
 from fastmcp.server.server import FastMCP
@@ -951,7 +952,7 @@ class ProxyProvider(Provider):
             return None
         return max(matching, key=version_sort_key)
 
-    async def get_tool_by_hash(self, tool_hash: str, tool_name: str) -> Tool | None:
+    async def _get_tool_by_hash(self, tool_hash: str, tool_name: str) -> Tool | None:
         """Resolve an identity against the remote listing.
 
         The base implementation looks the tool up by its registered name,
@@ -965,28 +966,15 @@ class ProxyProvider(Provider):
         on the same terms ``AggregateProvider`` refuses it, so a duplicated
         app is caught wherever it is composed rather than only nearby.
         """
-        from fastmcp.server.providers.addressing import TOOL_HASH_META_KEY
-
         cache = self._tools_cache
         if cache is None or not cache.is_fresh(self._cache_ttl):
             await self._list_tools()
             cache = self._tools_cache
         assert cache is not None
 
-        matches: list[Tool] = []
-        for tool in cache.items:
-            meta = tool.meta or {}
-            fastmcp_meta = meta.get("fastmcp")
-            ui_meta = meta.get("ui")
-            visibility = (
-                ui_meta.get("visibility", []) if isinstance(ui_meta, dict) else []
-            )
-            if (
-                isinstance(fastmcp_meta, dict)
-                and fastmcp_meta.get(TOOL_HASH_META_KEY) == tool_hash
-                and "app" in visibility
-            ):
-                matches.append(tool)
+        matches = [
+            tool for tool in cache.items if is_app_tool_with_identity(tool, tool_hash)
+        ]
 
         if not matches:
             return None
diff --git a/fastmcp_slim/fastmcp/server/providers/wrapped_provider.py b/fastmcp_slim/fastmcp/server/providers/wrapped_provider.py
index 1e0beed4..b844c06c 100644
--- a/fastmcp_slim/fastmcp/server/providers/wrapped_provider.py
+++ b/fastmcp_slim/fastmcp/server/providers/wrapped_provider.py
@@ -80,8 +80,8 @@ class _WrappedProvider(Provider):
         """Delegate to inner, bypassing this wrapper's transforms."""
         return await self._inner.get_app_tool(app_name, tool_name)
 
-    async def get_tool_by_hash(self, tool_hash: str, tool_name: str) -> Tool | None:
-        """Delegate to inner, bypassing this wrapper's transforms."""
+    async def _get_tool_by_hash(self, tool_hash: str, tool_name: str) -> Tool | None:
+        """Delegate to inner's get_tool_by_hash (includes inner's transforms)."""
         return await self._inner.get_tool_by_hash(tool_hash, tool_name)
 
     async def _list_resources(self) -> Sequence[Resource]:
diff --git a/fastmcp_slim/fastmcp/server/server.py b/fastmcp_slim/fastmcp/server/server.py
index c6cfd105..24aba653 100644
--- a/fastmcp_slim/fastmcp/server/server.py
+++ b/fastmcp_slim/fastmcp/server/server.py
@@ -89,7 +89,12 @@ from fastmcp.server.middleware.middleware import (
 from fastmcp.server.mixins import LifespanMixin, MCPOperationsMixin, TransportMixin
 from fastmcp.server.mixins.extensions import ExtensionsMixin
 from fastmcp.server.providers import LocalProvider, Provider
+from fastmcp.server.providers.addressing import (
+    parse_hashed_backend_name,
+    tool_identity,
+)
 from fastmcp.server.providers.aggregate import AggregateProvider
+from fastmcp.server.providers.base import hashed_lookup_target
 from fastmcp.server.telemetry import server_span
 from fastmcp.server.transforms import (
     ToolTransform,
@@ -249,20 +254,6 @@ def _get_auth_context() -> tuple[bool, Any]:
     return (False, get_access_token())
 
 
-def _tool_identity(tool: Tool) -> str | None:
-    """Read a tool's stable identity hash, if it carries one."""
-    from fastmcp.server.providers.addressing import TOOL_HASH_META_KEY
-
-    meta = tool.meta
-    if not meta:
-        return None
-    fastmcp_meta = meta.get("fastmcp")
-    if not isinstance(fastmcp_meta, dict):
-        return None
-    identity = fastmcp_meta.get(TOOL_HASH_META_KEY)
-    return identity if isinstance(identity, str) else None
-
-
 @asynccontextmanager
 async def default_lifespan(server: FastMCP[LifespanResultT]) -> AsyncIterator[Any]:
     """Default lifespan context manager that does nothing.
@@ -715,7 +706,7 @@ class FastMCP(
         claimed_by: dict[str, list[Tool]] = {}
         owners_of: dict[str, set[str | None]] = {}
         for tool in await self.list_tools():
-            identity = _tool_identity(tool)
+            identity = tool_identity(tool)
             owners_of.setdefault(tool.name, set()).add(identity)
             if identity is not None:
                 claimed_by.setdefault(identity, []).append(tool)
@@ -858,6 +849,10 @@ class FastMCP(
             return None
 
         # Component auth - return None if unauthorized (consistent with list filtering)
+        return await self._check_auth(tool)
+
+    async def _check_auth(self, tool: Tool) -> Tool | None:
+        """Return the tool if the current request may use it, else None."""
         skip_auth, token = _get_auth_context()
         if not skip_auth and tool.auth is not None:
             ctx = AuthContext(token=token, component=tool)
@@ -869,6 +864,10 @@ class FastMCP(
 
         return tool
 
+    async def _check_hashed_target(self, tool: Tool) -> Tool | None:
+        """Check auth on the found tool, as `_get_tool()` does for a name."""
+        return await self._check_auth(tool)
+
     async def get_tool(
         self, name: str, version: VersionSpec | None = None
     ) -> Tool | None:
@@ -904,6 +903,12 @@ class FastMCP(
             return None
 
         all_tools = [t for t in await super().list_tools() if t.name == name]
+        # During a hashed lookup, only versions of the identity being looked
+        # up qualify; another tool listed under the same name does not.
+        found = hashed_lookup_target(self)
+        if found is not None:
+            identity = tool_identity(found)
+            all_tools = [t for t in all_tools if tool_identity(t) == identity]
         all_tools = list(await apply_session_transforms(all_tools))
         enabled = [t for t in all_tools if is_enabled(t)]
 
@@ -1352,18 +1357,13 @@ class FastMCP(
         # For mounted servers, the parent's provider sets fn_key to the
         # namespaced key before delegating, ensuring correct Docket routing.
 
-        from fastmcp.server.providers.addressing import (
-            parse_hashed_backend_name,
-        )
-
         # Two routing paths:
-        #   1. Hashed-name path — backend tools that opted into
-        #      app-callable visibility. Recognized by their
-        #      `<hash>_<local_name>` format and resolved via the
-        #      reverse-hash map. Address is known eagerly.
-        #   2. Display-name path — everything else. Goes through normal
-        #      `get_tool` aggregation/transforms. Address is determined
-        #      after resolution by walking the registry.
+        #   1. Display-name path — the name this server lists the tool
+        #      under, resolved through `get_tool`.
+        #   2. Hashed-name path — backend tools that opted into
+        #      app-callable visibility, addressed as `<hash>_<local_name>`
+        #      and resolved through `get_tool_by_hash`. It applies the same
+        #      transforms, visibility, and auth as the display-name path.
         async with fastmcp.server.context.Context(fastmcp=self) as ctx:
             if run_middleware:
                 mw_context = MiddlewareContext[CallToolRequestParams](
@@ -1419,27 +1419,13 @@ class FastMCP(
                 # Try normal display-name resolution first.
                 tool: Tool | None = await self.get_tool(name, version=version)
 
-                # If that fails, try hashed-name dispatch. This walks
-                # the provider tree recursively (same pattern as the old
-                # get_app_tool) looking for a tool whose stored hash
-                # matches the parsed prefix.
+                # If that fails, try hashed-name dispatch, which finds the
+                # tool whose stored hash matches the parsed prefix.
                 if tool is None:
                     hashed = parse_hashed_backend_name(name)
                     if hashed is not None:
                         digest, local_name = hashed
                         tool = await self.get_tool_by_hash(digest, local_name)
-                        if tool is not None:
-                            # Auth still applies on the bypass path.
-                            skip_auth, token = _get_auth_context()
-                            if not skip_auth and tool.auth is not None:
-                                try:
-                                    auth_ctx = AuthContext(token=token, component=tool)
-                                    if not await run_auth_checks(tool.auth, auth_ctx):
-                                        raise NotFoundError(f"Unknown tool: {name!r}")
-                                except AuthorizationError:
-                                    raise NotFoundError(
-                                        f"Unknown tool: {name!r}"
-                                    ) from None
 
                 if tool is None:
                     raise NotFoundError(f"Unknown tool: {name!r}")
diff --git a/tests/cli/test_fastmcp_remote.py b/tests/cli/test_fastmcp_remote.py
index 522bc019..ffa67956 100644
--- a/tests/cli/test_fastmcp_remote.py
+++ b/tests/cli/test_fastmcp_remote.py
@@ -2,12 +2,16 @@ from pathlib import Path
 
 import pytest
 
+from fastmcp import Client, FastMCP, FastMCPApp
 from fastmcp.client.auth import OAuth
 from fastmcp.client.transports import SSETransport, StreamableHttpTransport
+from fastmcp.exceptions import ToolError
+from fastmcp.server.providers.addressing import hashed_backend_name
 from fastmcp.tools import FunctionTool
 from fastmcp.utilities.versions import VersionSpec
 from fastmcp_remote.cli import (
     IgnoreTools,
+    build_proxy,
     build_transport,
     parse_args,
     parse_header,
@@ -252,3 +256,78 @@ async def test_ignore_tools_transform_filters_matching_names():
 
     assert await transform.list_tools([tool]) == []
     assert await transform.get_tool("delete_user", call_next) is None
+
+
+def records_remote(calls: list[str]) -> FastMCP:
+    app = FastMCPApp("records")
+
+    @app.tool()
+    def delete_records(marker: str) -> str:
+        calls.append(marker)
+        return f"ran {marker}"
+
+    remote = FastMCP("remote")
+    remote.add_provider(app)
+    return remote
+
+
+@pytest.mark.parametrize("pattern", ["delete_records", "delete*", "*"])
+async def test_ignored_tool_is_unknown_by_listed_and_hashed_name(pattern: str):
+    calls: list[str] = []
+    proxy = build_proxy(Client(records_remote(calls)), [pattern])
+
+    async with Client(proxy) as client:
+        assert "delete_records" not in [t.name for t in await client.list_tools()]
+        with pytest.raises(ToolError, match="Unknown tool"):
+            await client.call_tool("delete_records", {"marker": "by-name"})
+        with pytest.raises(ToolError, match="Unknown tool"):
+            await client.call_tool(
+                hashed_backend_name("records", "delete_records"),
+                {"marker": "by-hash"},
+            )
+
+    assert calls == []
+
+
+async def test_ignore_pattern_matches_remote_namespaced_name_for_hashed_calls():
+    calls: list[str] = []
+    app = FastMCPApp("contacts")
+
+    @app.tool()
+    def save(name: str) -> str:
+        calls.append(name)
+        return f"saved {name}"
+
+    remote = FastMCP("remote")
+    remote.add_provider(app, namespace="crm")
+    proxy = build_proxy(Client(remote), ["crm_*"])
+
+    async with Client(proxy) as client:
+        with pytest.raises(ToolError, match="Unknown tool"):
+            await client.call_tool(
+                hashed_backend_name("contacts", "save"), {"name": "alice"}
+            )
+
+    assert calls == []
+
+
+async def test_tool_not_ignored_is_callable_by_hashed_name():
+    calls: list[str] = []
+    app = FastMCPApp("contacts")
+
+    @app.tool()
+    def save(name: str) -> str:
+        calls.append(name)
+        return f"saved {name}"
+
+    remote = FastMCP("remote")
+    remote.add_provider(app)
+    proxy = build_proxy(Client(remote), ["delete*"])
+
+    async with Client(proxy) as client:
+        result = await client.call_tool(
+            hashed_backend_name("contacts", "save"), {"name": "alice"}
+        )
+
+    assert result.data == "saved alice"
+    assert calls == ["alice"]
diff --git a/tests/server/test_hashed_tool_dispatch.py b/tests/server/test_hashed_tool_dispatch.py
new file mode 100644
index 00000000..dbf55f2e
--- /dev/null
+++ b/tests/server/test_hashed_tool_dispatch.py
@@ -0,0 +1,539 @@
+"""Hashed tool names follow the same lookup rules as listed names.
+
+A FastMCPApp backend tool is also callable by its identity-addressed name,
+`<hash>_<local_name>`. Calling a tool that way resolves the same tool, with
+the same transforms, enabled state, auth, and version fallback, as calling it
+by the name the server lists it under.
+"""
+
+from __future__ import annotations
+
+import asyncio
+from collections.abc import Callable, Sequence
+
+import pytest
+
+from fastmcp import Client, Context, FastMCP, FastMCPApp
+from fastmcp.exceptions import ToolError
+from fastmcp.server.auth import require_scopes, restrict_tag
+from fastmcp.server.providers.addressing import hashed_backend_name
+from fastmcp.server.providers.proxy import ProxyClient, ProxyProvider
+from fastmcp.server.transforms import GetToolNext, Transform, VersionFilter
+from fastmcp.server.transforms.tool_transform import ToolTransform
+from fastmcp.tools.base import Tool
+from fastmcp.tools.tool_transform import ToolTransformConfig
+from fastmcp.utilities.versions import VersionSpec
+
+SAVE = hashed_backend_name("contacts", "save")
+
+
+class FilterTools(Transform):
+    """Drops the named tools from both listing and lookup."""
+
+    def __init__(self, *names: str) -> None:
+        self.names = set(names)
+
+    async def list_tools(self, tools: Sequence[Tool]) -> Sequence[Tool]:
+        return [t for t in tools if t.name not in self.names]
+
+    async def get_tool(
+        self, name: str, call_next: GetToolNext, *, version: VersionSpec | None = None
+    ) -> Tool | None:
+        if name in self.names:
+            return None
+        return await call_next(name, version=version)
+
+
+class RefuseLookup(Transform):
+    """Lists every tool but refuses to resolve the named ones."""
+
+    def __init__(self, *names: str) -> None:
+        self.names = set(names)
+
+    async def get_tool(
+        self, name: str, call_next: GetToolNext, *, version: VersionSpec | None = None
+    ) -> Tool | None:
+        if name in self.names:
+            return None
+        return await call_next(name, version=version)
+
+
+def contacts_app(calls: list[str]) -> FastMCPApp:
+    app = FastMCPApp("contacts")
+
+    @app.tool()
+    def save(name: str) -> str:
+        calls.append(name)
+        return f"saved {name}"
+
+    return app
+
+
+def tagged_contacts_app(calls: list[str]) -> FastMCPApp:
+    app = FastMCPApp("contacts")
+
+    def save(name: str) -> str:
+        calls.append(name)
+        return f"saved {name}"
+
+    app.add_tool(Tool.from_function(save, tags={"internal"}))
+    return app
+
+
+def server_with(app: FastMCPApp) -> FastMCP:
+    server = FastMCP("Child")
+    server.add_provider(app)
+    return server
+
+
+def filtered_by_server_transform(calls: list[str]) -> FastMCP:
+    server = server_with(contacts_app(calls))
+    server.add_transform(FilterTools("save"))
+    return server
+
+
+def filtered_by_provider_transform(calls: list[str]) -> FastMCP:
+    app = contacts_app(calls)
+    app.add_transform(FilterTools("save"))
+    return server_with(app)
+
+
+def filtered_under_its_namespaced_name(calls: list[str]) -> FastMCP:
+    server = FastMCP("Platform")
+    server.add_provider(contacts_app(calls), namespace="crm")
+    server.add_transform(FilterTools("crm_save"))
+    return server
+
+
+def filtered_by_mounted_server_transform(calls: list[str]) -> FastMCP:
+    child = server_with(contacts_app(calls))
+    child.add_transform(FilterTools("save"))
+    server = FastMCP("Platform")
+    server.mount(child, namespace="child")
+    return server
+
+
+def filtered_by_gateway_transform_over_a_proxy(calls: list[str]) -> FastMCP:
+    backend = server_with(contacts_app(calls))
+    gateway = FastMCP("Gateway")
+    gateway.add_provider(ProxyProvider(lambda: ProxyClient(backend)))
+    gateway.add_transform(FilterTools("save"))
+    return gateway
+
+
+def refused_by_lookup_only_transform(calls: list[str]) -> FastMCP:
+    server = server_with(contacts_app(calls))
+    server.add_transform(RefuseLookup("save"))
+    return server
+
+
+def disabled_by_name(calls: list[str]) -> FastMCP:
+    server = server_with(contacts_app(calls))
+    server.disable(names={"save"})
+    return server
+
+
+def disabled_by_tag(calls: list[str]) -> FastMCP:
+    server = server_with(tagged_contacts_app(calls))
+    server.disable(tags={"internal"})
+    return server
+
+
+def disabled_on_the_provider(calls: list[str]) -> FastMCP:
+    app = contacts_app(calls)
+    app.disable(names={"save"})
+    return server_with(app)
+
+
+def disabled_in_a_mounted_server(calls: list[str]) -> FastMCP:
+    child = server_with(contacts_app(calls))
+    child.disable(names={"save"})
+    server = FastMCP("Platform")
+    server.mount(child, namespace="child")
+    return server
+
+
+@pytest.mark.parametrize(
+    "build",
+    [
+        filtered_by_server_transform,
+        filtered_by_provider_transform,
+        filtered_under_its_namespaced_name,
+        filtered_by_mounted_server_transform,
+        filtered_by_gateway_transform_over_a_proxy,
+        refused_by_lookup_only_transform,
+        disabled_by_name,
+        disabled_by_tag,
+        disabled_on_the_provider,
+        disabled_in_a_mounted_server,
+    ],
+)
+async def test_hashed_name_is_unknown_when_listed_name_is_unknown(
+    build: Callable[[list[str]], FastMCP],
+):
+    calls: list[str] = []
+    server = build(calls)
+
+    async with Client(server) as client:
+        with pytest.raises(ToolError, match="Unknown tool"):
+            await client.call_tool(SAVE, {"name": "alice"})
+
+    assert calls == []
+
+
+async def test_session_disable_applies_to_hashed_name():
+    calls: list[str] = []
+    server = server_with(contacts_app(calls))
+
+    @server.tool
+    async def lock(ctx: Context) -> str:
+        await ctx.disable_components(names={"save"})
+        return "locked"
+
+    async with Client(server, mode="legacy") as client:
+        await client.call_tool(SAVE, {"name": "before"})
+        await client.call_tool("lock", {})
+        with pytest.raises(ToolError, match="Unknown tool"):
+            await client.call_tool(SAVE, {"name": "after"})
+
+    assert calls == ["before"]
+
+
+def renamed_by_tool_transform(calls: list[str]) -> FastMCP:
+    server = server_with(contacts_app(calls))
+    server.add_transform(ToolTransform({"save": ToolTransformConfig(name="store")}))
+    return server
+
+
+def renamed_by_mount(calls: list[str]) -> FastMCP:
+    server = FastMCP("Platform")
+    server.mount(
+        server_with(contacts_app(calls)),
+        namespace="child",
+        tool_names={"save": "store"},
+    )
+    return server
+
+
+def beside_an_unrelated_filter(calls: list[str]) -> FastMCP:
+    server = server_with(contacts_app(calls))
+    server.add_transform(FilterTools("unrelated"))
+    return server
+
+
+@pytest.mark.parametrize(
+    "build",
+    [
+        renamed_by_tool_transform,
+        renamed_by_mount,
+        beside_an_unrelated_filter,
+    ],
+)
+async def test_hashed_name_resolves_renamed_tools(
+    build: Callable[[list[str]], FastMCP],
+):
+    calls: list[str] = []
+    server = build(calls)
+
+    async with Client(server) as client:
+        result = await client.call_tool(SAVE, {"name": "alice"})
+
+    assert result.data == "saved alice"
+    assert calls == ["alice"]
+
+
+class SaveDisabledApp(FastMCPApp):
+    """An app provider whose `get_tool` override declines `save`."""
+
+    async def get_tool(
+        self, name: str, version: VersionSpec | None = None
+    ) -> Tool | None:
+        if name == "save":
+            return None
+        return await super().get_tool(name, version)
+
+
+class MaintenanceLock(Transform):
+    """Refuses `save` while a `maintenance_marker` tool exists beneath it."""
+
+    async def get_tool(
+        self, name: str, call_next: GetToolNext, *, version: VersionSpec | None = None
+    ) -> Tool | None:
+        if name == "save" and await call_next("maintenance_marker") is not None:
+            return None
+        return await call_next(name, version=version)
+
+
+async def test_provider_get_tool_override_applies_to_hashed_name():
+    calls: list[str] = []
+    app = SaveDisabledApp("contacts")
+
+    @app.tool()
+    def save(name: str) -> str:
+        calls.append(name)
+        return f"saved {name}"
+
+    async with Client(server_with(app)) as client:
+        with pytest.raises(ToolError, match="Unknown tool"):
+            await client.call_tool(SAVE, {"name": "alice"})
+
+    assert calls == []
+
+
+@pytest.mark.parametrize("under_maintenance", [True, False])
+async def test_transform_sees_other_tools_during_hashed_lookup(
+    under_maintenance: bool,
+):
+    calls: list[str] = []
+    server = server_with(contacts_app(calls))
+    if under_maintenance:
+
+        @server.tool
+        def maintenance_marker() -> str:
+            return "down"
+
+    server.add_transform(MaintenanceLock())
+
+    async with Client(server) as client:
+        if under_maintenance:
+            with pytest.raises(ToolError, match="Unknown tool"):
+                await client.call_tool(SAVE, {"name": "alice"})
+        else:
+            await client.call_tool(SAVE, {"name": "alice"})
+
+    assert calls == ([] if under_maintenance else ["alice"])
+
+
+def versioned_contacts_app() -> FastMCPApp:
+    app = FastMCPApp("contacts")
+    for version in ("1.0", "2.0"):
+
+        def save(name: str, _version: str = version) -> str:
+            return f"v{_version} saved {name}"
+
+        app.add_tool(
+            Tool.from_function(
+                save,
+                version=version,
+                meta={"ui": {"visibility": ["app", "model"]}},
+            )
+        )
+    return app
+
+
+async def test_hashed_name_falls_back_past_a_disabled_highest_version():
+    server = server_with(versioned_contacts_app())
+    server.disable(version=VersionSpec(eq="2.0"))
+
+    async with Client(server) as client:
+        by_name = await client.call_tool("save", {"name": "alice"})
+        by_hash = await client.call_tool(SAVE, {"name": "alice"})
+
+    assert by_name.data == "v1.0 saved alice"
+    assert by_hash.data == "v1.0 saved alice"
+
+
+async def test_hashed_name_respects_a_version_filter():
+    server = server_with(versioned_contacts_app())
+    server.add_transform(VersionFilter(version_lt="2"))
+
+    async with Client(server) as client:
+        by_name = await client.call_tool("save", {"name": "alice"})
+        by_hash = await client.call_tool(SAVE, {"name": "alice"})
+
+    assert by_name.data == "v1.0 saved alice"
+    assert by_hash.data == "v1.0 saved alice"
+
+
+class SpawnLaterLookup(Transform):
+    """Starts a task that looks up `save` by name once released."""
+
+    def __init__(self, server: FastMCP) -> None:
+        self.server = server
+        self.release = asyncio.Event()
+        self.probes: list[asyncio.Task[Tool | None]] = []
+
+    async def get_tool(
+        self, name: str, call_next: GetToolNext, *, version: VersionSpec | None = None
+    ) -> Tool | None:
+        if name == "save" and not self.probes:
+            self.probes.append(asyncio.create_task(self._lookup_later()))
+        return await call_next(name, version=version)
+
+    async def _lookup_later(self) -> Tool | None:
+        await self.release.wait()
+        return await self.server.get_tool("save")
+
+
+async def test_task_started_during_hashed_lookup_resolves_names_normally():
+    server = server_with(contacts_app([]))
+
+    @server.tool(name="save")
+    def plain_save(name: str) -> str:
+        """Save without an app."""
+        return f"plain {name}"
+
+    spawner = SpawnLaterLookup(server)
+    server.add_transform(spawner)
+
+    async with Client(server) as client:
+        await client.call_tool(SAVE, {"name": "alice"})
+        spawner.release.set()
+        (probe,) = spawner.probes
+        later = await probe
+
+    assert later is not None
+    assert later.description == "Save without an app."
+
+
+class StripAuth(Transform):
+    """Lists and resolves every tool as a copy that has no auth checks."""
+
+    async def list_tools(self, tools: Sequence[Tool]) -> Sequence[Tool]:
+        return [t.model_copy(update={"auth": None}) for t in tools]
+
+    async def get_tool(
+        self, name: str, call_next: GetToolNext, *, version: VersionSpec | None = None
+    ) -> Tool | None:
+        tool = await call_next(name, version=version)
+        if tool is None:
+            return None
+        return tool.model_copy(update={"auth": None})
+
+
+def admin_contacts_app(calls: list[str], tags: set[str]) -> FastMCPApp:
+    app = FastMCPApp("contacts")
+
+    def save(name: str) -> str:
+        calls.append(name)
+        return f"saved {name}"
+
+    app.add_tool(
+        Tool.from_function(
+            save,
+            tags=tags,
+            auth=restrict_tag("admin", scopes=["admin"]),
+        )
+    )
+    return app
+
+
+def admin_tag_removed_by_server_transform(calls: list[str]) -> FastMCP:
+    server = server_with(admin_contacts_app(calls, {"admin"}))
+    server.add_transform(ToolTransform({"save": ToolTransformConfig(tags={"public"})}))
+    return server
+
+
+def admin_tag_added_by_server_transform(calls: list[str]) -> FastMCP:
+    server = server_with(admin_contacts_app(calls, {"public"}))
+    server.add_transform(ToolTransform({"save": ToolTransformConfig(tags={"admin"})}))
+    return server
+
+
+def admin_tag_removed_by_provider_transform(calls: list[str]) -> FastMCP:
+    app = admin_contacts_app(calls, {"admin"})
+    app.add_transform(ToolTransform({"save": ToolTransformConfig(tags={"public"})}))
+    return server_with(app)
+
+
+def admin_tag_added_by_provider_transform(calls: list[str]) -> FastMCP:
+    app = admin_contacts_app(calls, {"public"})
+    app.add_transform(ToolTransform({"save": ToolTransformConfig(tags={"admin"})}))
+    return server_with(app)
+
+
+def admin_tag_removed_in_mounted_server(calls: list[str]) -> FastMCP:
+    child = server_with(admin_contacts_app(calls, {"admin"}))
+    child.add_transform(ToolTransform({"save": ToolTransformConfig(tags={"public"})}))
+    server = FastMCP("Platform")
+    server.mount(child, namespace="child")
+    return server
+
+
+def admin_tag_removed_and_renamed(calls: list[str]) -> FastMCP:
+    server = server_with(admin_contacts_app(calls, {"admin"}))
+    server.add_transform(
+        ToolTransform({"save": ToolTransformConfig(name="store", tags={"public"})})
+    )
+    return server
+
+
+def scoped_tool_with_auth_removed_by_server_transform(calls: list[str]) -> FastMCP:
+    app = FastMCPApp("contacts")
+
+    def save(name: str) -> str:
+        calls.append(name)
+        return f"saved {name}"
+
+    app.add_tool(Tool.from_function(save, auth=require_scopes("admin")))
+    server = server_with(app)
+    server.add_transform(StripAuth())
+    return server
+
+
+def scoped_tool_with_auth_removed_in_mounted_server(calls: list[str]) -> FastMCP:
+    child = scoped_tool_with_auth_removed_by_server_transform(calls)
+    server = FastMCP("Platform")
+    server.mount(child, namespace="child")
+    return server
+
+
+@pytest.mark.parametrize(
+    "build, listed_name, allowed",
+    [
+        (admin_tag_removed_by_server_transform, "save", False),
+        (admin_tag_added_by_server_transform, "save", True),
+        (admin_tag_removed_by_provider_transform, "save", True),
+        (admin_tag_added_by_provider_transform, "save", False),
+        (admin_tag_removed_in_mounted_server, "child_save", False),
+        (admin_tag_removed_and_renamed, "store", False),
+        (scoped_tool_with_auth_removed_by_server_transform, "save", False),
+        (scoped_tool_with_auth_removed_in_mounted_server, "child_save", False),
+    ],
+)
+async def test_hashed_lookup_checks_authorization_of_the_same_tool_as_the_listed_name(
+    build: Callable[[list[str]], FastMCP], listed_name: str, allowed: bool
+):
+    async def calls_made_through(name: str) -> list[str]:
+        calls: list[str] = []
+        server = build(calls)
+        async with Client(server) as client:
+            try:
+                await client.call_tool(name, {"name": "alice"})
+            except ToolError as exc:
+                assert "Unknown tool" in str(exc)
+        return calls
+
+    expected = ["alice"] if allowed else []
+    assert await calls_made_through(listed_name) == expected
+    assert await calls_made_through(SAVE) == expected
+
+
+@pytest.mark.parametrize("on_provider", [False, True])
+@pytest.mark.parametrize(
+    "meta",
+    [
+        {"team": "crm"},
+        {},
+        None,
+    ],
+)
+async def test_hashed_name_resolves_tools_renamed_with_replaced_meta(
+    meta: dict[str, str] | None, on_provider: bool
+):
+    calls: list[str] = []
+    app = contacts_app(calls)
+    server = server_with(app)
+    transform = ToolTransform({"save": ToolTransformConfig(name="store", meta=meta)})
+    if on_provider:
+        app.add_transform(transform)
+    else:
+        server.add_transform(transform)
+
+    async with Client(server) as client:
+        by_name = await client.call_tool("store", {"name": "alice"})
+        by_hash = await client.call_tool(SAVE, {"name": "alice"})
+
+    assert by_name.data == "saved alice"
+    assert by_hash.data == "saved alice"
+    assert calls == ["alice", "alice"]
diff --git a/tests/test_fastmcp_app.py b/tests/test_fastmcp_app.py
index 9737454f..1cb3eb32 100644
--- a/tests/test_fastmcp_app.py
+++ b/tests/test_fastmcp_app.py
@@ -491,9 +491,9 @@ class TestCallToolAppRouting:
         assert result.content[0].text == "saved bob"  # type: ignore[union-attr]  # ty:ignore[unresolved-attribute]
 
     async def test_hashed_name_survives_namespace_mount(self):
-        """The hashed-name path bypasses display-layer transforms entirely.
-        A FastMCPApp mounted under a Namespace transform still has its
-        backend tools reachable via the same hash."""
+        """The hash identifies a tool independently of its name. A FastMCPApp
+        mounted under a Namespace transform still has its backend tools
+        reachable via the same hash."""
         from fastmcp.server.providers.addressing import hashed_backend_name
 
         app = FastMCPApp("crm")

```
