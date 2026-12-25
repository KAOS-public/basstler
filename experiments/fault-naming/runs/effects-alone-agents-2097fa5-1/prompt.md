You review one change to the Python project agents. The folder you are in holds the whole project twice: in `old/` as it was before the change, in `new/` as it is after it. The commit message and the change itself are below. The change has been merged.

Question: which behaviour that worked before does this change break, or alter without saying so?

You also get a list of effects: what the functions this change writes in newly do, or no longer do, compared with before.

How to read it:
- A line without a number names a function. The numbered lines under it are its differences. A function with no numbered line under it has no difference that was found.
- `newly` means only after the change, `no longer` means only before it. `here` means in the function's own code. `[maybe]` means that it is not certain.
- The list was worked out from the code without running it. It can be incomplete, and a line can be wrong. It shows only functions the change writes in, not the code that uses them. It does not say whether a difference is good or bad.

The list:

```
agents.models._openai_websocket._filter_openai_websocket_handshake_tracebacks (new function)
  1. newly, here: raises builtins.IndexError or a subclass [maybe]; reads field __cause__ [maybe]; reads field __context__ [maybe]; reads field __traceback__ [maybe]; reads field f_globals [maybe]; reads field tb_frame [maybe]; reads field tb_next [maybe]; reads interpreter
  2. newly calls: builtins.BaseException.with_traceback; builtins.id; builtins.type; builtins.vars
agents.models._openai_websocket.await_openai_websocket_handshake (new function)
  3. newly calls: agents.models._openai_websocket._filter_openai_websocket_handshake_tracebacks; builtins.BaseException.with_traceback
agents.models._openai_websocket.OpenAIWebSocketHandshakeContext.__init__ (new function)
  4. newly, here: changes field agents.models._openai_websocket.OpenAIWebSocketHandshakeContext._factory; changes field agents.models._openai_websocket.OpenAIWebSocketHandshakeContext._manager
agents.models._openai_websocket.OpenAIWebSocketHandshakeContext._enter (new function)
  5. newly, here: changes field agents.models._openai_websocket.OpenAIWebSocketHandshakeContext._manager; raises builtins.AssertionError; reads field agents.models._openai_websocket.OpenAIWebSocketHandshakeContext._factory; reads field agents.models._openai_websocket.OpenAIWebSocketHandshakeContext._manager
agents.models._openai_websocket.OpenAIWebSocketHandshakeContext.__aenter__ (new function)
  6. newly, here: changes field agents.models._openai_websocket.OpenAIWebSocketHandshakeContext._factory; changes field agents.models._openai_websocket.OpenAIWebSocketHandshakeContext._manager
  7. newly calls: agents.models._openai_websocket.await_openai_websocket_handshake
agents.models._openai_websocket.OpenAIWebSocketHandshakeContext.__aexit__ (new function)
  8. newly, here: reads field agents.models._openai_websocket.OpenAIWebSocketHandshakeContext._manager
agents.models.openai_responses.OpenAIResponsesWSModel._ensure_websocket_connection
  9. newly, here: raises builtins.LookupError or a subclass [maybe]; raises builtins.UnicodeEncodeError or a subclass [maybe]
  10. newly calls: hashlib.sha256; json.dumps
  11. no longer calls: builtins.tuple
agents.models.openai_responses.OpenAIResponsesWSModel._open_websocket_connection
  12. newly calls: agents.models._openai_websocket.await_openai_websocket_handshake
  13. no longer calls: websockets.asyncio.client.connect
agents.models.openai_responses.OpenAIResponsesWSModel._open_websocket_connection.<locals>.<lambda> (new function)
  14. newly, here: reads variable connect of agents.models.openai_responses.OpenAIResponsesWSModel._open_websocket_connection; reads variable connect_kwargs of agents.models.openai_responses.OpenAIResponsesWSModel._open_websocket_connection; reads variable ws_url of agents.models.openai_responses.OpenAIResponsesWSModel._open_websocket_connection
  15. newly calls: websockets.asyncio.client.connect
agents.realtime.openai_realtime.OpenAIRealtimeWebSocketModel.connect
agents.realtime.openai_realtime.OpenAIRealtimeWebSocketModel._create_websocket_connection
  16. newly calls: agents.models._openai_websocket.await_openai_websocket_handshake
  17. no longer calls: websockets.connect
agents.realtime.openai_realtime.OpenAIRealtimeWebSocketModel._create_websocket_connection.<locals>.<lambda> (new function)
  18. newly, here: reads variable connect_kwargs of agents.realtime.openai_realtime.OpenAIRealtimeWebSocketModel._create_websocket_connection; reads variable url of agents.realtime.openai_realtime.OpenAIRealtimeWebSocketModel._create_websocket_connection
  19. newly calls: websockets.connect
agents.voice.models.openai_stt.OpenAISTTTranscriptionSession._process_websocket_connection
  20. newly calls: agents.models._openai_websocket.OpenAIWebSocketHandshakeContext.__aenter__; agents.models._openai_websocket.OpenAIWebSocketHandshakeContext.__aexit__; agents.models._openai_websocket.OpenAIWebSocketHandshakeContext.__init__
  21. no longer calls: agents.models._openai_websocket.get_openai_websocket_logger; agents.voice.models.openai_stt._prepare_websocket_headers; agents.voice.models.openai_stt._prepare_websocket_url; websockets.connect
  22. no longer: reads agents.models._openai_websocket._OPENAI_WEBSOCKET_LOGGER; reads field params
agents.voice.models.openai_stt.OpenAISTTTranscriptionSession._process_websocket_connection.<locals>.<lambda> (new function)
  23. newly, here: reads field agents.voice.models.openai_stt.OpenAISTTTranscriptionSession._client; reads variable self of agents.voice.models.openai_stt.OpenAISTTTranscriptionSession._process_websocket_connection
  24. newly, through what it calls: raises agents.exceptions.UserError [through _prepare_websocket_url]
  25. newly calls: agents.models._openai_websocket.get_openai_websocket_logger; agents.voice.models.openai_stt._prepare_websocket_headers; agents.voice.models.openai_stt._prepare_websocket_url; websockets.connect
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

fix: remove temporary WebSocket handshake data from error tracebacks (#6647)

## Change

```diff
diff --git a/src/agents/models/_openai_websocket.py b/src/agents/models/_openai_websocket.py
index 7568e2b5..3c07daa8 100644
--- a/src/agents/models/_openai_websocket.py
+++ b/src/agents/models/_openai_websocket.py
@@ -1,8 +1,9 @@
 from __future__ import annotations
 
 import logging
-from collections.abc import Mapping
-from typing import Any
+import sys
+from collections.abc import Awaitable, Callable, Mapping
+from typing import Any, TypeVar
 
 import httpx2
 from openai import AsyncOpenAI, NotGiven, Omit
@@ -10,6 +11,8 @@ from openai import AsyncOpenAI, NotGiven, Omit
 from .._httpx_compat import is_legacy_httpx_instance
 from ..exceptions import UserError
 
+_T = TypeVar("_T")
+
 
 class _OpenAIWebSocketLoggerAdapter(logging.LoggerAdapter):  # type: ignore[type-arg]
     """Prevent the WebSocket dependency from logging sensitive connection data."""
@@ -31,6 +34,89 @@ def get_openai_websocket_logger() -> logging.LoggerAdapter[logging.Logger]:
     return _OPENAI_WEBSOCKET_LOGGER
 
 
+def _filter_openai_websocket_handshake_tracebacks(error: BaseException) -> None:
+    """Remove owned handshake prefixes while preserving application tracebacks.
+
+    Stop at the first application frame. Its remaining traceback and existing
+    cause/context belong to that application and must remain intact.
+    """
+    owned_modules = {
+        __name__,
+        "agents.models.openai_responses",
+        "agents.realtime.openai_realtime",
+        "agents.voice.models.openai_stt",
+        "contextlib",
+        "socket",
+        "ssl",
+    }
+    pending = [error]
+    seen: set[int] = set()
+    while pending:
+        current = pending.pop()
+        if id(current) in seen:
+            continue
+        seen.add(id(current))
+        remaining = current.__traceback__
+        while remaining is not None:
+            namespace = remaining.tb_frame.f_globals
+            name = namespace.get("__name__")
+            if type(name) is not str or not (
+                name in owned_modules
+                or name == "websockets"
+                or name.startswith("websockets.")
+                or name == "asyncio"
+                or name.startswith("asyncio.")
+            ):
+                break
+            module = sys.modules.get(name)
+            if module is None or vars(module) is not namespace:
+                break
+            remaining = remaining.tb_next
+        BaseException.with_traceback(current, remaining)
+        if remaining is None:
+            if current.__cause__ is not None:
+                pending.append(current.__cause__)
+            if current.__context__ is not None:
+                pending.append(current.__context__)
+
+
+async def await_openai_websocket_handshake(factory: Callable[[], Awaitable[_T]]) -> _T:
+    """Run connection setup without retaining owned handshake traceback locals."""
+    try:
+        return await factory()
+    except BaseException as error:
+        _filter_openai_websocket_handshake_tracebacks(error)
+        # Explicitly use the filtered traceback on Python 3.10 as well as 3.11+.
+        raise BaseException.with_traceback(error, error.__traceback__)  # noqa: B904
+    finally:
+        del factory
+
+
+class OpenAIWebSocketHandshakeContext:
+    """Keep the existing context-manager lifecycle after an owned handshake."""
+
+    def __init__(self, factory: Callable[[], Any]):
+        self._factory: Callable[[], Any] | None = factory
+        self._manager: Any = None
+
+    async def _enter(self) -> Any:
+        assert self._factory is not None
+        self._manager = self._factory()
+        return await self._manager.__aenter__()
+
+    async def __aenter__(self) -> Any:
+        try:
+            return await await_openai_websocket_handshake(self._enter)
+        except BaseException:
+            self._manager = None
+            raise
+        finally:
+            self._factory = None
+
+    async def __aexit__(self, exc_type: Any, exc: Any, traceback: Any) -> Any:
+        return await self._manager.__aexit__(exc_type, exc, traceback)
+
+
 def _is_openai_omitted_value(value: Any) -> bool:
     return isinstance(value, Omit | NotGiven)
 
diff --git a/src/agents/models/openai_responses.py b/src/agents/models/openai_responses.py
index deaa5c50..4bb18017 100644
--- a/src/agents/models/openai_responses.py
+++ b/src/agents/models/openai_responses.py
@@ -2,6 +2,7 @@ from __future__ import annotations
 
 import asyncio
 import contextlib
+import hashlib
 import inspect
 import json
 import weakref
@@ -92,6 +93,7 @@ from ..util._json import _to_dump_compatible
 from ..version import __version__
 from ._openai_retry import get_openai_retry_advice
 from ._openai_websocket import (
+    await_openai_websocket_handshake,
     get_openai_websocket_logger,
     merge_openai_client_websocket_headers,
     prepare_openai_client_websocket_base_url,
@@ -1187,7 +1189,7 @@ class OpenAIResponsesWSModel(OpenAIResponsesModel):
             OpenAIResponsesWebSocketOptions, dict(websocket_options or {})
         )
         self._ws_connection: Any | None = None
-        self._ws_connection_identity: tuple[str, tuple[tuple[str, str], ...]] | None = None
+        self._ws_connection_identity: bytes | None = None
         self._ws_connection_loop_ref: weakref.ReferenceType[asyncio.AbstractEventLoop] | None = None
         self._ws_request_lock: asyncio.Lock | None = None
         self._ws_request_lock_loop_ref: weakref.ReferenceType[asyncio.AbstractEventLoop] | None = (
@@ -1352,12 +1354,14 @@ class OpenAIResponsesWSModel(OpenAIResponsesModel):
             prompt=prompt,
         )
 
+        events = self._iter_websocket_response_events(create_kwargs)
+        create_kwargs = {}
         if stream:
-            return self._iter_websocket_response_events(create_kwargs)
+            return events
 
         final_response: Response | None = None
         terminal_event_type: str | None = None
-        async for event in self._iter_websocket_response_events(create_kwargs):
+        async for event in events:
             event_type = getattr(event, "type", None)
             if isinstance(event, ResponseCompletedEvent):
                 final_response = event.response
@@ -1546,6 +1550,9 @@ class OpenAIResponsesWSModel(OpenAIResponsesModel):
                         raise wrapped_disconnect from exc
                     raise
         finally:
+            create_kwargs = {}
+            request_headers = {}
+            ws_url = ""
             request_lock.release()
 
     def _should_wrap_pre_event_websocket_disconnect(self, exc: Exception) -> bool:
@@ -1684,39 +1691,44 @@ class OpenAIResponsesWSModel(OpenAIResponsesModel):
         request_close_generation: int | None = None,
     ) -> Any:
         running_loop = asyncio.get_running_loop()
-        identity = (
-            ws_url,
-            tuple(sorted((str(key).lower(), str(value)) for key, value in headers.items())),
-        )
+        identity = hashlib.sha256(
+            json.dumps(
+                [ws_url, sorted((str(key).lower(), str(value)) for key, value in headers.items())]
+            ).encode()
+        ).digest()
 
-        if (
-            request_close_generation is not None
-            and self._ws_client_close_generation != request_close_generation
-        ):
-            raise _websocket_close_invalidation_error()
+        try:
+            if (
+                request_close_generation is not None
+                and self._ws_client_close_generation != request_close_generation
+            ):
+                raise _websocket_close_invalidation_error()
 
-        if self._ws_connection is not None and self._ws_connection_identity == identity:
+            if self._ws_connection is not None and self._ws_connection_identity == identity:
+                if (
+                    self._ws_connection_loop_ref is not None
+                    and self._ws_connection_loop_ref() is running_loop
+                    and self._is_websocket_connection_reusable(self._ws_connection)
+                ):
+                    return self._ws_connection
+            if self._ws_connection is not None:
+                await self._drop_websocket_connection()
             if (
-                self._ws_connection_loop_ref is not None
-                and self._ws_connection_loop_ref() is running_loop
-                and self._is_websocket_connection_reusable(self._ws_connection)
+                request_close_generation is not None
+                and self._ws_client_close_generation != request_close_generation
             ):
-                return self._ws_connection
-        if self._ws_connection is not None:
-            await self._drop_websocket_connection()
-        if (
-            request_close_generation is not None
-            and self._ws_client_close_generation != request_close_generation
-        ):
-            raise _websocket_close_invalidation_error()
-        self._ws_connection = await self._open_websocket_connection(
-            ws_url,
-            headers,
-            connect_timeout=connect_timeout,
-        )
-        self._ws_connection_identity = identity
-        self._ws_connection_loop_ref = weakref.ref(running_loop)
-        return self._ws_connection
+                raise _websocket_close_invalidation_error()
+            self._ws_connection = await self._open_websocket_connection(
+                ws_url,
+                headers,
+                connect_timeout=connect_timeout,
+            )
+            self._ws_connection_identity = identity
+            self._ws_connection_loop_ref = weakref.ref(running_loop)
+            return self._ws_connection
+        finally:
+            headers = {}
+            ws_url = ""
 
     def _is_websocket_connection_reusable(self, connection: Any) -> bool:
         try:
@@ -1840,10 +1852,12 @@ class OpenAIResponsesWSModel(OpenAIResponsesModel):
         if "max_size" in self._websocket_options:
             connect_kwargs["max_size"] = self._websocket_options["max_size"]
 
-        return await connect(
-            ws_url,
-            **connect_kwargs,
-        )
+        try:
+            return await await_openai_websocket_handshake(lambda: connect(ws_url, **connect_kwargs))
+        finally:
+            headers = {}
+            connect_kwargs = {}
+            ws_url = ""
 
 
 @dataclass
diff --git a/src/agents/realtime/openai_realtime.py b/src/agents/realtime/openai_realtime.py
index aa2f0877..57c29809 100644
--- a/src/agents/realtime/openai_realtime.py
+++ b/src/agents/realtime/openai_realtime.py
@@ -102,7 +102,10 @@ from agents.util._types import MaybeAwaitable
 from .. import _debug
 from ..exceptions import UserError
 from ..logger import log_model_and_tool_action_warning, logger
-from ..models._openai_websocket import get_openai_websocket_logger
+from ..models._openai_websocket import (
+    await_openai_websocket_handshake,
+    get_openai_websocket_logger,
+)
 from ..run_context import RunContextWrapper, TContext
 from ..tracing import get_trace_provider
 from ..usage import Usage
@@ -671,6 +674,10 @@ class OpenAIRealtimeWebSocketModel(RealtimeModel):
             self.model = previous_model
             raise
         finally:
+            api_key = None
+            headers = {}
+            url = ""
+            options = {}
             self._connection_attempt_active = False
 
     async def _create_websocket_connection(
@@ -706,7 +713,14 @@ class OpenAIRealtimeWebSocketModel(RealtimeModel):
             if "max_size" in transport_config:
                 connect_kwargs["max_size"] = transport_config["max_size"]
 
-        return await websockets.connect(url, **connect_kwargs)
+        try:
+            return await await_openai_websocket_handshake(
+                lambda: websockets.connect(url, **connect_kwargs)
+            )
+        finally:
+            headers = {}
+            connect_kwargs = {}
+            url = ""
 
     async def _send_tracing_config(
         self, tracing_config: RealtimeModelTracingConfig | Literal["auto"] | None
diff --git a/src/agents/voice/models/openai_stt.py b/src/agents/voice/models/openai_stt.py
index 4632ccd8..1231b701 100644
--- a/src/agents/voice/models/openai_stt.py
+++ b/src/agents/voice/models/openai_stt.py
@@ -15,6 +15,7 @@ from ... import _debug
 from ...exceptions import AgentsException, UserError
 from ...logger import logger
 from ...models._openai_websocket import (
+    OpenAIWebSocketHandshakeContext,
     get_openai_websocket_logger,
     merge_openai_client_websocket_headers,
     prepare_openai_client_websocket_base_url,
@@ -433,10 +434,12 @@ class OpenAISTTTranscriptionSession(StreamedTranscriptionSession):
     async def _process_websocket_connection(self) -> None:
         try:
             await refresh_openai_client_api_key_if_supported(self._client)
-            async with websockets.connect(
-                _prepare_websocket_url(self._client),
-                additional_headers=_prepare_websocket_headers(self._client),
-                logger=get_openai_websocket_logger(),
+            async with OpenAIWebSocketHandshakeContext(
+                lambda: websockets.connect(
+                    _prepare_websocket_url(self._client),
+                    additional_headers=_prepare_websocket_headers(self._client),
+                    logger=get_openai_websocket_logger(),
+                )
             ) as ws:
                 await self._setup_connection(ws)
                 self._process_events_task = asyncio.create_task(self._handle_events())
diff --git a/tests/models/test_websocket_handshake_errors.py b/tests/models/test_websocket_handshake_errors.py
new file mode 100644
index 00000000..014ea158
--- /dev/null
+++ b/tests/models/test_websocket_handshake_errors.py
@@ -0,0 +1,465 @@
+"""Exercise real handshake parsing with inert socket acquisition.
+
+Scripted models bypass the provider handshake and cannot test traceback ownership,
+typed transport failures, cancellation, or the parser's exception/response cycle.
+"""
+
+from __future__ import annotations
+
+import asyncio
+import json
+import ssl
+from contextlib import asynccontextmanager
+from types import MethodType, SimpleNamespace
+from typing import Any
+
+import httpx2
+import pytest
+from openai import AsyncOpenAI
+from openai.types.responses import Response
+from websockets.asyncio.client import ClientConnection, connect
+from websockets.client import ClientProtocol
+from websockets.exceptions import InvalidMessage, InvalidStatus, InvalidURI
+from websockets.uri import parse_uri
+
+from agents import ModelSettings, ModelTracing
+from agents.models.openai_responses import OpenAIResponsesWSModel
+from agents.realtime.openai_realtime import OpenAIRealtimeWebSocketModel
+
+pytestmark = pytest.mark.allow_call_model_methods
+_LABEL = "SYNTHETIC_WEBSOCKET_LABEL"
+
+
+@pytest.fixture
+async def client():
+    async with AsyncOpenAI(
+        api_key=_LABEL, timeout=None, http_client=httpx2.AsyncClient(trust_env=False)
+    ) as value:
+        yield value
+
+
+class _Handshake:
+    def __init__(self, mode: str):
+        self.mode = mode
+        self.protocol = ClientProtocol(parse_uri("wss://example.invalid/synthetic"))
+        self.transport = SimpleNamespace(abort=lambda: None)
+        self.response_rcvd = asyncio.get_running_loop().create_future()
+        self.response_rcvd.set_result(None)
+        self.connection_lost_waiter = asyncio.get_running_loop().create_future()
+        self.reached = asyncio.Event()
+        self.cancellation: asyncio.CancelledError | None = None
+        self.handshake = MethodType(ClientConnection.handshake, self)
+
+    @asynccontextmanager
+    async def send_context(self, **kwargs):
+        yield
+        if self.mode == "status":
+            self.protocol.receive_data(
+                b"HTTP/1.1 503 Synthetic unavailable\r\nRetry-After: 1\r\nContent-Length: 0\r\n\r\n"
+            )
+        elif self.mode == "eof":
+            self.protocol.receive_eof()
+        elif self.mode == "malformed":
+            self.protocol.receive_data(b"SYNTHETIC malformed status\r\n\r\n")
+        else:
+            self.reached.set()
+            try:
+                await asyncio.Event().wait()
+            except asyncio.CancelledError as error:
+                self.cancellation = error
+                raise
+
+
+def _replace_acquisition(monkeypatch, acquire):
+    # websockets renamed this internal TCP boundary within the supported 15-17 range.
+    method = (
+        "open_tcp_connection" if hasattr(connect, "open_tcp_connection") else "create_connection"
+    )
+    monkeypatch.setattr(connect, method, acquire)
+
+
+async def _call(surface: str, client: AsyncOpenAI, sessions: list[Any]) -> None:
+    if surface == "responses":
+        await OpenAIResponsesWSModel("synthetic-model", client).get_response(
+            system_instructions=None,
+            input="hello",
+            model_settings=ModelSettings(extra_headers={"Authorization": f"Bearer {_LABEL}"}),
+            tools=[],
+            output_schema=None,
+            handoffs=[],
+            tracing=ModelTracing.DISABLED,
+        )
+    elif surface == "realtime":
+        await OpenAIRealtimeWebSocketModel().connect({"api_key": _LABEL})
+    else:
+        pytest.importorskip("numpy")
+        from agents.voice import OpenAISTTModel, StreamedAudioInput, STTModelSettings
+
+        session = await OpenAISTTModel("synthetic-model", client).create_session(
+            StreamedAudioInput(), STTModelSettings(), False, False
+        )
+        sessions.append(session)
+        _ = [turn async for turn in session.transcribe_turns()]
+
+
+def _errors(error: BaseException):
+    pending = [error]
+    seen = set()
+    while pending:
+        current = pending.pop()
+        if id(current) in seen:
+            continue
+        seen.add(id(current))
+        yield current
+        pending.extend(
+            value for value in (current.__cause__, current.__context__) if value is not None
+        )
+
+
+def _contains_label(value: Any, seen: set[int]) -> bool:
+    if type(value) is str:
+        return _LABEL in value
+    if type(value) is bytes:
+        return _LABEL.encode() in value
+    if id(value) in seen:
+        return False
+    seen.add(id(value))
+    if type(value) is dict:
+        return any(_contains_label(item, seen) for item in value.values())
+    if type(value) in (tuple, list, set, frozenset):
+        return any(_contains_label(item, seen) for item in value)
+    # Caller-owned model/client objects are not traversed or changed.
+    return False
+
+
+def _error_facts(error: BaseException):
+    nodes = list(_errors(error))
+    positions = {id(value): index for index, value in enumerate(nodes)}
+    return [
+        (
+            type(value),
+            value.args,
+            positions.get(id(value.__cause__)),
+            positions.get(id(value.__context__)),
+            value.__suppress_context__,
+        )
+        for value in nodes
+    ]
+
+
+def _assert_no_owned_handshake_material(error: BaseException) -> None:
+    for current in _errors(error):
+        traceback = current.__traceback__
+        while traceback is not None:
+            frame = traceback.tb_frame
+            owner = frame.f_globals.get("__name__", "")
+            if owner.startswith(("agents.", "websockets.", "asyncio.")) or owner in (
+                "ssl",
+                "socket",
+            ):
+                assert frame.f_code is not ClientConnection.handshake.__code__
+                assert not any(_contains_label(value, set()) for value in frame.f_locals.values())
+            traceback = traceback.tb_next
+
+
+@pytest.mark.parametrize("surface", ["responses", "realtime", "stt"])
+@pytest.mark.parametrize("mode", ["status", "eof", "malformed"])
+async def test_public_handshake_failures_preserve_errors_without_owned_credentials(
+    surface, mode, client, monkeypatch
+):
+    connections = []
+
+    async def acquire(_connector):
+        connection = _Handshake(mode)
+        connections.append(connection)
+        return connection
+
+    _replace_acquisition(monkeypatch, acquire)
+    with pytest.raises(Exception) as caught:
+        await _call(surface, client, [])
+
+    original = connections[-1].protocol.handshake_exc
+    error = caught.value
+    if mode == "eof" and surface == "responses":
+        assert type(error) is RuntimeError
+        assert error.__cause__ is original
+        assert len(connections) == 2
+    else:
+        assert error is original
+        assert len(connections) == 1
+    if mode == "status":
+        assert type(original) is InvalidStatus
+        assert original.response.status_code == 503
+        assert original.response.headers["Retry-After"] == "1"
+        assert original.response._exception is original
+    else:
+        assert type(original) is InvalidMessage
+        assert isinstance(original.__cause__, EOFError if mode == "eof" else ValueError)
+    assert connections[-1].request.headers["Authorization"] == f"Bearer {_LABEL}"
+    _assert_no_owned_handshake_material(error)
+
+
+@pytest.mark.parametrize("surface", ["responses", "realtime", "stt"])
+async def test_public_handshake_cancellation_preserves_task_and_message(
+    surface, client, monkeypatch
+):
+    connection = _Handshake("cancel")
+    sessions = []
+
+    async def acquire(_connector):
+        return connection
+
+    _replace_acquisition(monkeypatch, acquire)
+    operation = asyncio.create_task(_call(surface, client, sessions))
+    ready = asyncio.create_task(connection.reached.wait())
+    try:
+        completed, _ = await asyncio.wait((operation, ready), return_when=asyncio.FIRST_COMPLETED)
+        if operation in completed:
+            await operation
+            pytest.fail("The connection attempt ended before the controlled handshake wait")
+        operation.cancel("SYNTHETIC_CANCEL")
+        with pytest.raises(asyncio.CancelledError) as caught:
+            await operation
+        assert operation.cancelled()
+        if hasattr(operation, "cancelling"):
+            assert operation.cancelling() == 1
+        assert any(error.args == ("SYNTHETIC_CANCEL",) for error in _errors(caught.value))
+        assert isinstance(connection.cancellation, asyncio.CancelledError)
+        if surface == "stt":
+            task = sessions[0]._connection_task
+            assert task.cancelled()
+            with pytest.raises(asyncio.CancelledError) as owned:
+                task.exception()
+            assert any(error is connection.cancellation for error in _errors(owned.value))
+            _assert_no_owned_handshake_material(owned.value)
+        else:
+            assert any(error is connection.cancellation for error in _errors(caught.value))
+        _assert_no_owned_handshake_material(caught.value)
+    finally:
+        for task in (operation, ready):
+            if not task.done():
+                task.cancel()
+        await asyncio.gather(operation, ready, return_exceptions=True)
+
+
+@pytest.mark.parametrize("surface", ["responses", "realtime", "stt"])
+async def test_public_handshake_timeout_preserves_native_cancellation_cause(
+    surface, client, monkeypatch
+):
+    connections = []
+    attempt_tasks = []
+    original_init = connect.__init__
+
+    def init(self, *args, **kwargs):
+        kwargs["open_timeout"] = 0
+        original_init(self, *args, **kwargs)
+
+    async def acquire(_connector):
+        connection = _Handshake("timeout")
+        connections.append(connection)
+        attempt_tasks.append(asyncio.current_task())
+        return connection
+
+    monkeypatch.setattr(connect, "__init__", init)
+    _replace_acquisition(monkeypatch, acquire)
+
+    async def library_baseline():
+        await connect(
+            "wss://example.invalid/synthetic", additional_headers={"Authorization": _LABEL}
+        )
+
+    with pytest.raises((TimeoutError, asyncio.TimeoutError)) as baseline:
+        await asyncio.create_task(library_baseline())
+    baseline_task = attempt_tasks[-1]
+    with pytest.raises((TimeoutError, asyncio.TimeoutError)) as caught:
+        await asyncio.create_task(_call(surface, client, []))
+    connection = connections[-1]
+    assert _error_facts(caught.value) == _error_facts(baseline.value)
+    assert "timed out during opening handshake" in str(caught.value)
+    assert any(error is connection.cancellation for error in _errors(caught.value))
+    if hasattr(baseline_task, "cancelling"):
+        assert attempt_tasks[-1].cancelling() == baseline_task.cancelling()
+    _assert_no_owned_handshake_material(caught.value)
+
+
+@pytest.mark.parametrize("surface", ["responses", "realtime", "stt"])
+async def test_public_tls_failure_preserves_native_diagnostics(surface, client, monkeypatch):
+    error = ssl.SSLCertVerificationError(1, "SYNTHETIC certificate failure")
+    error.verify_code = 62
+    error.verify_message = "SYNTHETIC hostname mismatch"
+    error.library = "SSL"
+    error.reason = "CERTIFICATE_VERIFY_FAILED"
+
+    async def acquire(protocol_factory, *args, **kwargs):
+        del protocol_factory
+        raise error
+
+    monkeypatch.setattr(asyncio.get_running_loop(), "create_connection", acquire)
+    with pytest.raises(ssl.SSLCertVerificationError) as caught:
+        await _call(surface, client, [])
+    assert caught.value is error
+    assert (error.verify_code, error.verify_message, error.library, error.reason) == (
+        62,
+        "SYNTHETIC hostname mismatch",
+        "SSL",
+        "CERTIFICATE_VERIFY_FAILED",
+    )
+    _assert_no_owned_handshake_material(error)
+
+
+@pytest.mark.parametrize("surface", ["responses", "realtime", "stt"])
+async def test_callback_failure_preserves_application_traceback_and_prior_cause(
+    surface, client, monkeypatch
+):
+    state = {"benign": "SYNTHETIC_CALLER_STATE"}
+
+    def previous_failure():
+        raise ValueError("SYNTHETIC prior cause")
+
+    try:
+        previous_failure()
+    except ValueError as cause:
+        error = RuntimeError("SYNTHETIC caller failure")
+        error.__cause__ = cause
+        cause_traceback = cause.__traceback__
+
+    async def acquire(_connector):
+        caller_state = state  # noqa: F841 - inspected through the preserved application traceback
+        raise error
+
+    _replace_acquisition(monkeypatch, acquire)
+    with pytest.raises(RuntimeError) as caught:
+        await _call(surface, client, [])
+    assert caught.value is error
+    assert error.__cause__ is not None
+    assert error.__cause__.__traceback__ is cause_traceback
+    traceback = error.__traceback__
+    preserved = False
+    while traceback is not None:
+        if traceback.tb_frame.f_code is acquire.__code__:
+            assert traceback.tb_frame.f_locals["caller_state"] is state
+            assert (
+                traceback.tb_frame.f_locals["_connector"].additional_headers["Authorization"]
+                == f"Bearer {_LABEL}"
+            )
+            preserved = True
+        traceback = traceback.tb_next
+    assert preserved
+    assert state == {"benign": "SYNTHETIC_CALLER_STATE"}
+
+
+@pytest.mark.parametrize("surface", ["responses", "realtime", "stt"])
+async def test_connection_constructor_failure_has_no_owned_authorization_locals(surface, client):
+    client.websocket_base_url = "ftp://example.invalid/synthetic"
+    with pytest.raises(InvalidURI) as caught:
+        if surface == "realtime":
+            await OpenAIRealtimeWebSocketModel().connect(
+                {"api_key": _LABEL, "url": "ftp://example.invalid/synthetic"}
+            )
+        else:
+            await _call(surface, client, [])
+    assert caught.value.uri.startswith("ftp://example.invalid/")
+    _assert_no_owned_handshake_material(caught.value)
+
+
+async def test_stt_setup_error_after_entry_keeps_existing_context_cleanup(client, monkeypatch):
+    pytest.importorskip("numpy")
+    from agents.voice import OpenAISTTModel, StreamedAudioInput, STTModelSettings
+
+    error = RuntimeError("SYNTHETIC session setup error")
+    socket = object()
+    entered = []
+    exited = []
+
+    class Context:
+        async def __aenter__(self):
+            entered.append(socket)
+            return socket
+
+        async def __aexit__(self, exc_type, exc, traceback):
+            exited.append((exc_type, exc, traceback))
+            return False
+
+    monkeypatch.setattr("websockets.connect", lambda *args, **kwargs: Context())
+    session = await OpenAISTTModel("synthetic-model", client).create_session(
+        StreamedAudioInput(), STTModelSettings(), False, False
+    )
+
+    async def fail_setup(connection):
+        assert connection is socket
+        raise error
+
+    monkeypatch.setattr(session, "_setup_connection", fail_setup)
+    with pytest.raises(RuntimeError) as caught:
+        _ = [turn async for turn in session.transcribe_turns()]
+    assert caught.value is error
+    assert entered == [socket]
+    assert len(exited) == 1
+    assert exited[0][0] is RuntimeError
+    assert exited[0][1] is error
+    assert exited[0][2] is not None
+
+
+async def test_responses_connection_identity_keeps_reuse_and_detects_changed_credentials(
+    client, monkeypatch
+):
+    response = Response(
+        id="synthetic-response",
+        created_at=123,
+        model="synthetic-model",
+        object="response",
+        output=[],
+        tool_choice="none",
+        tools=[],
+        parallel_tool_calls=False,
+        top_p=None,
+    )
+    frame = json.dumps(
+        {"type": "response.completed", "response": response.model_dump(), "sequence_number": 0}
+    )
+    connections = []
+
+    class Connection:
+        closed = False
+
+        async def send(self, payload):
+            assert json.loads(payload)["type"] == "response.create"
+
+        async def recv(self):
+            return frame
+
+        async def close(self):
+            self.closed = True
+
+    async def connect_without_network(*args, **kwargs):
+        connection = Connection()
+        connections.append(connection)
+        return connection
+
+    monkeypatch.setattr("websockets.asyncio.client.connect", connect_without_network)
+    model = OpenAIResponsesWSModel("synthetic-model", client)
+
+    async def respond():
+        return await model.get_response(
+            system_instructions=None,
+            input="hello",
+            model_settings=ModelSettings(),
+            tools=[],
+            output_schema=None,
+            handoffs=[],
+            tracing=ModelTracing.DISABLED,
+        )
+
+    try:
+        assert (await respond()).response_id == response.id
+        assert (await respond()).response_id == response.id
+        assert len(connections) == 1
+        assert not _contains_label(model._ws_connection_identity, set())
+        client.api_key = "SYNTHETIC_REPLACEMENT"
+        assert (await respond()).response_id == response.id
+        assert len(connections) == 2
+        assert connections[0].closed
+        assert not connections[1].closed
+    finally:
+        await model.close()
+    assert connections[-1].closed

```
