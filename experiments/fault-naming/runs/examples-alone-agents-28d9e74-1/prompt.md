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

feat: identify model and guardrail failures in streamed runs (#6727)

## Change

```diff
diff --git a/src/agents/result.py b/src/agents/result.py
index 22b75509..14523226 100644
--- a/src/agents/result.py
+++ b/src/agents/result.py
@@ -66,6 +66,7 @@ if TYPE_CHECKING:
     from .tool_context import ToolContext
 
 T = TypeVar("T")
+_FailureStage = Literal["model", "input_guardrail", "output_guardrail"]
 
 
 @dataclass(frozen=True)
@@ -792,6 +793,11 @@ class RunResultStreaming(RunResultBase):
     )
 
     def __post_init__(self, _run_impl_task: asyncio.Task[Any] | None) -> None:
+        # Keep transient diagnostics outside the public dataclass shape.
+        self._run_loop_failure: tuple[BaseException, _FailureStage] | None = None
+        self._run_loop_failure_stage: _FailureStage | None = None
+        self._stored_failure_stage: _FailureStage | None = None
+        self._failure_stage: _FailureStage | None = None
         self._current_agent_ref = weakref.ref(self.current_agent)
         # Store the original input at creation time (it will be set via input field)
         if self._original_input is None:
@@ -926,6 +932,37 @@ class RunResultStreaming(RunResultBase):
         if task is not None:
             await asyncio.shield(task)
 
+    def _record_run_loop_failure(self, error: BaseException, stage: _FailureStage) -> None:
+        self._run_loop_failure = (error, stage)
+
+    def _input_guardrail_tripwire(
+        self, result: InputGuardrailResult
+    ) -> InputGuardrailTripwireTriggered:
+        error = InputGuardrailTripwireTriggered(result)
+        self._record_run_loop_failure(error, "input_guardrail")
+        return error
+
+    def _finalize_run_loop_failure(self, error: BaseException | None) -> None:
+        failure = self._run_loop_failure
+        self._run_loop_failure_stage = (
+            failure[1] if failure is not None and failure[0] is error else None
+        )
+        # A replacement error must not retain the original through this result.
+        self._run_loop_failure = None
+
+    @property
+    def failure_stage(self) -> Literal["model", "input_guardrail", "output_guardrail"] | None:
+        """The source of the error that `stream_events()` raised.
+
+        Read this property when catching an exception from `stream_events()`.
+        It returns `model`, `input_guardrail`, or `output_guardrail` when the SDK
+        can identify the source. It returns `None` for success, cancellation,
+        and unknown or ambiguous sources, including tool, hook, and session
+        errors. A model failure recovered by a retry does not set a failure
+        stage. This property does not change the exception.
+        """
+        return self._failure_stage
+
     @property
     def run_loop_exception(self) -> BaseException | None:
         """The exception raised by the background run loop, if any.
@@ -1032,6 +1069,7 @@ class RunResultStreaming(RunResultBase):
         - A tripwire exception if a guardrail is tripped, e.g. InputGuardrailTripwireTriggered
           or OutputGuardrailTripwireTriggered.
         """
+        self._failure_stage = None
         consumer_registered = False
         registered_consumer_task: asyncio.Task[Any] | None = None
         item_acknowledgement_pending = False
@@ -1158,6 +1196,11 @@ class RunResultStreaming(RunResultBase):
 
         stored_exception = self._stored_exception
         if stored_exception is not None:
+            self._failure_stage = (
+                None
+                if isinstance(stored_exception, asyncio.CancelledError)
+                else self._stored_failure_stage
+            )
             if _is_error_data_redacted(stored_exception):
                 _detach_data_redacted_error_traceback(stored_exception)
                 # The streaming result retains caller-visible run data. Drop the local reference
@@ -1198,6 +1241,7 @@ class RunResultStreaming(RunResultBase):
             max_turns_exc = MaxTurnsExceeded(f"Max turns ({self.max_turns}) exceeded")
             max_turns_exc.run_data = self._create_error_details()
             self._stored_exception = max_turns_exc
+            self._stored_failure_stage = None
             self._max_turns_handled = True
 
         # Fetch all the completed guardrail results from the queue and raise if needed
@@ -1207,6 +1251,7 @@ class RunResultStreaming(RunResultBase):
                 tripwire_exc = InputGuardrailTripwireTriggered(guardrail_result)
                 tripwire_exc.run_data = self._create_error_details()
                 self._stored_exception = tripwire_exc
+                self._stored_failure_stage = "input_guardrail"
 
         # Check the tasks for any exceptions
         if self.run_loop_task and self.run_loop_task.done():
@@ -1220,6 +1265,7 @@ class RunResultStreaming(RunResultBase):
                     ):
                         run_impl_exc.run_data = self._create_error_details()
                     self._stored_exception = run_impl_exc
+                    self._stored_failure_stage = self._run_loop_failure_stage
 
         if (
             not self._tool_error_selected
@@ -1236,6 +1282,7 @@ class RunResultStreaming(RunResultBase):
                     ):
                         in_guard_exc.run_data = self._create_error_details()
                     self._stored_exception = in_guard_exc
+                    self._stored_failure_stage = "input_guardrail"
 
     def _cleanup_tasks(self):
         if self.run_loop_task and not self.run_loop_task.done():
diff --git a/src/agents/run.py b/src/agents/run.py
index c846aebd..8cfc3e79 100644
--- a/src/agents/run.py
+++ b/src/agents/run.py
@@ -2955,7 +2955,7 @@ class AgentRunner:
                 sandbox_runtime.apply_result_metadata(streamed_result)
 
         # Kick off the actual agent loop in the background and return the streamed result object.
-        async def run_loop() -> None:
+        async def run_loop_impl() -> None:
             configuration_agent = (
                 run_state._current_agent
                 if run_state is not None and run_state._current_agent is not None
@@ -2989,6 +2989,15 @@ class AgentRunner:
                     sandbox_runtime=sandbox_runtime,
                 )
 
+        async def run_loop() -> None:
+            try:
+                await run_loop_impl()
+            except BaseException as error:
+                streamed_result._finalize_run_loop_failure(error)
+                raise
+            else:
+                streamed_result._finalize_run_loop_failure(None)
+
         # Keep the outer task frame inside the boundary so it cannot retain run payloads.
         streamed_result.run_loop_task = asyncio.create_task(
             _await_data_redacted_error_boundary(run_loop)
diff --git a/src/agents/run_internal/guardrails.py b/src/agents/run_internal/guardrails.py
index 876bb0a3..3db6d804 100644
--- a/src/agents/run_internal/guardrails.py
+++ b/src/agents/run_internal/guardrails.py
@@ -224,6 +224,11 @@ async def run_input_guardrails_with_queue(
             if not t.done():
                 t.cancel()
         await asyncio.gather(*guardrail_tasks, return_exceptions=True)
+        if (
+            isinstance(error, Exception)
+            and asyncio.current_task() is not streamed_result._input_guardrails_task
+        ):
+            streamed_result._record_run_loop_failure(error, "input_guardrail")
         if (
             isinstance(error, Exception)
             and asyncio.current_task() is streamed_result._input_guardrails_task
diff --git a/src/agents/run_internal/model_retry.py b/src/agents/run_internal/model_retry.py
index ccaed7d0..490319b7 100644
--- a/src/agents/run_internal/model_retry.py
+++ b/src/agents/run_internal/model_retry.py
@@ -718,6 +718,7 @@ async def stream_response_with_retry(
     replay_unsafe_request: bool = False,
     has_hosted_mcp: bool = False,
     reported_usage: dict[int, Usage] | None = None,
+    on_failure: Callable[[Exception], None] | None = None,
 ) -> AsyncGenerator[TResponseStreamEvent, None]:
     request_attempt = 1
     policy_attempt = 1
@@ -919,6 +920,8 @@ async def stream_response_with_retry(
                 conversation_id=conversation_id,
             )
             if not decision.retry:
+                if on_failure is not None:
+                    on_failure(error)
                 raise
 
             logger.debug(
diff --git a/src/agents/run_internal/run_loop.py b/src/agents/run_internal/run_loop.py
index e6af19c1..47064ad9 100644
--- a/src/agents/run_internal/run_loop.py
+++ b/src/agents/run_internal/run_loop.py
@@ -539,6 +539,7 @@ async def _run_output_guardrails_for_stream(
     except asyncio.CancelledError:
         raise
     except Exception as exc:
+        streamed_result._record_run_loop_failure(exc, "output_guardrail")
         # Publish at a single boundary so no failure path can omit results that already
         # finished. A guardrail raising a non-tripwire error reports the same completed
         # results a tripwire does.
@@ -646,6 +647,7 @@ async def _finalize_streamed_final_output(
                     and streamed_result._cancel_mode != "immediate"
                 ):
                     streamed_result._stored_exception = safe_error
+                    streamed_result._stored_failure_stage = None
                     streamed_result.is_complete = True
                     streamed_result._event_queue.put_nowait(QueueCompleteSentinel())
                     return
@@ -677,6 +679,7 @@ async def _finalize_streamed_final_output(
                     and streamed_result._cancel_mode != "immediate"
                 ):
                     streamed_result._stored_exception = safe_persistence_error
+                    streamed_result._stored_failure_stage = None
                     streamed_result.is_complete = True
                     streamed_result._event_queue.put_nowait(QueueCompleteSentinel())
                     return
@@ -688,6 +691,7 @@ async def _finalize_streamed_final_output(
                 and streamed_result._cancel_mode != "immediate"
             ):
                 streamed_result._stored_exception = persistence_error
+                streamed_result._stored_failure_stage = None
             if redacted_persistence_error is None:
                 raise
         else:
@@ -724,6 +728,7 @@ async def _finalize_streamed_final_output(
             if streamed_result._cancel_mode == "immediate":
                 raise
             streamed_result._stored_exception = persistence_error
+            streamed_result._stored_failure_stage = None
             streamed_result.is_complete = True
             streamed_result._event_queue.put_nowait(QueueCompleteSentinel())
             return
@@ -1410,7 +1415,7 @@ async def start_streaming(
                                 wrapper=context_wrapper,
                             )
                         )
-                        raise InputGuardrailTripwireTriggered(result)
+                        raise streamed_result._input_guardrail_tripwire(result)
                 sequential_guardrails = []
 
             if sandbox_runtime is not None:
@@ -1754,7 +1759,7 @@ async def start_streaming(
                     None,
                 )
                 if tripping_result is not None:
-                    raise InputGuardrailTripwireTriggered(tripping_result)
+                    raise streamed_result._input_guardrail_tripwire(tripping_result)
 
                 store_setting = current_agent.model_settings.resolve(
                     run_config.model_settings
@@ -1932,7 +1937,7 @@ async def start_streaming(
                                     wrapper=context_wrapper,
                                 )
                             )
-                            raise InputGuardrailTripwireTriggered(result)
+                            raise streamed_result._input_guardrail_tripwire(result)
 
                 if parallel_guardrails:
                     streamed_result._input_guardrails_task = asyncio.create_task(
@@ -2204,7 +2209,7 @@ async def start_streaming(
                             await streamed_result._input_guardrails_task
                         for guardrail_result in streamed_result.input_guardrail_results:
                             if guardrail_result.output.tripwire_triggered:
-                                raise InputGuardrailTripwireTriggered(guardrail_result)
+                                raise streamed_result._input_guardrail_tripwire(guardrail_result)
                     except BaseException:
                         if run_state is not None:
                             run_state._terminal_unrecoverable = True
@@ -2387,6 +2392,7 @@ async def start_streaming(
             # Task.exception() cannot report cancellation. Keep the selected
             # tool failure observable instead of ending the stream successfully.
             streamed_result._stored_exception = error
+            streamed_result._stored_failure_stage = None
         raise
     else:
         streamed_result.is_complete = True
@@ -2570,7 +2576,7 @@ async def run_single_turn_streamed(
     async def raise_if_input_guardrail_tripwire_known() -> None:
         tripwire_result = streamed_result._triggered_input_guardrail_result
         if tripwire_result is not None:
-            raise InputGuardrailTripwireTriggered(tripwire_result)
+            raise streamed_result._input_guardrail_tripwire(tripwire_result)
 
         task = streamed_result._input_guardrails_task
         if task is None or not task.done():
@@ -2582,7 +2588,7 @@ async def run_single_turn_streamed(
 
         tripwire_result = streamed_result._triggered_input_guardrail_result
         if tripwire_result is not None:
-            raise InputGuardrailTripwireTriggered(tripwire_result)
+            raise streamed_result._input_guardrail_tripwire(tripwire_result)
 
     try:
         turn_input = ItemHelpers.input_to_new_input_list(streamed_result.input)
@@ -2733,10 +2739,14 @@ async def run_single_turn_streamed(
     if check_input is not None:
         try:
             await check_input(filtered.input)
+        except Exception as error:
+            streamed_result._record_run_loop_failure(error, "input_guardrail")
+            raise
         except asyncio.CancelledError as error:
             # A cancelled task has no exception for stream_events() to retrieve.
             if streamed_result._cancel_mode != "immediate":
                 streamed_result._stored_exception = error
+                streamed_result._stored_failure_stage = None
             raise
 
     previous_response_id = (
@@ -2782,7 +2792,7 @@ async def run_single_turn_streamed(
     def get_model_stream() -> AsyncIterator[TResponseStreamEvent]:
         tripwire = streamed_result._triggered_input_guardrail_result
         if tripwire is not None:
-            raise _StreamAttemptSkipped(InputGuardrailTripwireTriggered(tripwire))
+            raise _StreamAttemptSkipped(streamed_result._input_guardrail_tripwire(tripwire))
         return model.stream_response(
             filtered.instructions,
             filtered.input,
@@ -2808,6 +2818,7 @@ async def run_single_turn_streamed(
         timeout=model_settings.timeout,
         failed_retry_attempts_out=stream_failed_retry_attempts,
         reported_usage=reported_usage,
+        on_failure=lambda error: streamed_result._record_run_loop_failure(error, "model"),
         has_hosted_mcp=_has_hosted_mcp(all_tools, filtered.input),
         replay_unsafe_request=any(
             isinstance(tool, ProgrammaticToolCallingTool) for tool in all_tools
@@ -2858,9 +2869,12 @@ async def run_single_turn_streamed(
                     )
                     reported_usage.clear()
                     context_wrapper.usage.add(usage)
+                streamed_result._record_run_loop_failure(terminal_error, "model")
                 raise terminal_error
             elif getattr(event, "type", None) in {"error", "response.error"}:
-                raise response_error_event_failure_error(cast(str, event.type), event)
+                terminal_error = response_error_event_failure_error(cast(str, event.type), event)
+                streamed_result._record_run_loop_failure(terminal_error, "model")
+                raise terminal_error
 
             if terminal_response is not None:
                 if is_completed_event and not terminal_response.output and streamed_response_output:
@@ -2899,13 +2913,15 @@ async def run_single_turn_streamed(
                 streamed_response_output.append(event.item)
 
         if final_response is None:
-            raise ModelBehaviorError(
+            terminal_error = ModelBehaviorError(
                 "Model did not produce a final response! The stream ended before a "
                 "response.completed event was received. "
                 f"event_count={stream_event_count}, last_event_type={last_stream_event_type!r}, "
                 f"response_id={stream_response_id!r}, request_id={stream_request_id!r}. "
                 "Share these IDs when reporting this issue; None means no value was observed."
             )
+            streamed_result._record_run_loop_failure(terminal_error, "model")
+            raise terminal_error
 
     record_compaction_model_response(
         session, context_wrapper, compaction_input_digests, final_response, reasoning_item_id_policy
diff --git a/tests/fixtures/released_api_contract_policy.json b/tests/fixtures/released_api_contract_policy.json
index c47d5ae5..70c09445 100644
--- a/tests/fixtures/released_api_contract_policy.json
+++ b/tests/fixtures/released_api_contract_policy.json
@@ -573,6 +573,13 @@
     }
   ],
   "public_properties": [
+    {
+      "class_name": "RunResultStreaming",
+      "module": "agents.result",
+      "names": [
+        "failure_stage"
+      ]
+    },
     {
       "class_name": "RunState",
       "module": "agents.run_state",
diff --git a/tests/test_agent_runner_streamed.py b/tests/test_agent_runner_streamed.py
index 4e6b7850..1634be44 100644
--- a/tests/test_agent_runner_streamed.py
+++ b/tests/test_agent_runner_streamed.py
@@ -294,7 +294,9 @@ async def test_streamed_run_rejects_failed_terminal_response_payload_events(
                 self.first_turn_args = self.last_turn_args.copy()
 
             response = get_response_obj(
-                [get_text_message("partial final")], response_id="resp-partial"
+                [get_text_message("partial final")],
+                response_id="resp-partial",
+                usage=Usage(requests=1, input_tokens=7, output_tokens=3, total_tokens=10),
             )
             yield terminal_event_cls(
                 type=terminal_event_type,
@@ -307,7 +309,7 @@ async def test_streamed_run_rejects_failed_terminal_response_payload_events(
 
     result = Runner.run_streamed(agent, input="test")
     stream_events: list[StreamEvent] = []
-    with pytest.raises(ModelBehaviorError, match=terminal_event_type):
+    with pytest.raises(ModelBehaviorError, match=terminal_event_type) as caught:
         async for event in result.stream_events():
             stream_events.append(event)
 
@@ -318,6 +320,11 @@ async def test_streamed_run_rejects_failed_terminal_response_payload_events(
     assert result.final_output is None
     assert result.raw_responses == []
 
+    assert result.run_loop_exception is caught.value
+    assert result.failure_stage == "model"
+    assert result.context_wrapper.usage.requests == 1
+    assert result.context_wrapper.usage.total_tokens == 10
+
 
 @pytest.mark.asyncio
 async def test_streamed_run_rejects_response_error_terminal_event() -> None:
@@ -361,7 +368,7 @@ async def test_streamed_run_rejects_response_error_terminal_event() -> None:
 
     result = Runner.run_streamed(agent, input="test")
     stream_events: list[StreamEvent] = []
-    with pytest.raises(ModelBehaviorError, match="error"):
+    with pytest.raises(ModelBehaviorError, match="error") as caught:
         async for event in result.stream_events():
             stream_events.append(event)
 
@@ -374,6 +381,9 @@ async def test_streamed_run_rejects_response_error_terminal_event() -> None:
     assert result.final_output is None
     assert result.raw_responses == []
 
+    assert result.run_loop_exception is caught.value
+    assert result.failure_stage == "model"
+
 
 @pytest.mark.asyncio
 @pytest.mark.parametrize("preserve_raw_usage", [None, False, True])
@@ -813,7 +823,7 @@ async def test_streamed_terminal_failure_closes_the_model_stream(terminal_event_
     agent = Agent(name="test", model=TerminalFailureModel())
     result = Runner.run_streamed(agent, input="test")
 
-    with pytest.raises(ModelBehaviorError, match=terminal_event_type):
+    with pytest.raises(ModelBehaviorError, match=terminal_event_type) as caught:
         async for _ in result.stream_events():
             pass
 
@@ -822,6 +832,9 @@ async def test_streamed_terminal_failure_closes_the_model_stream(terminal_event_
         "later by asyncio's async-generator hook"
     )
 
+    assert result.run_loop_exception is caught.value
+    assert result.failure_stage == "model"
+
 
 @pytest.mark.asyncio
 async def test_subsequent_runs():
diff --git a/tests/test_released_api_contract.py b/tests/test_released_api_contract.py
index 8c9fe0c2..6b4631ff 100644
--- a/tests/test_released_api_contract.py
+++ b/tests/test_released_api_contract.py
@@ -3672,6 +3672,11 @@ def test_repository_release_policy_declares_v020_contract_surfaces() -> None:
             "agents.voice.testing",
         }
     ) == (
+        {
+            "class_name": "RunResultStreaming",
+            "module": "agents.result",
+            "names": ["failure_stage"],
+        },
         {
             "class_name": "RunState",
             "module": "agents.run_state",
diff --git a/tests/test_stream_failure_stage.py b/tests/test_stream_failure_stage.py
new file mode 100644
index 00000000..fc2093b1
--- /dev/null
+++ b/tests/test_stream_failure_stage.py
@@ -0,0 +1,507 @@
+from __future__ import annotations
+
+import asyncio
+import dataclasses
+import inspect
+from typing import Any
+
+import httpx
+import pytest
+from openai import APIConnectionError
+
+from agents import (
+    Agent,
+    GuardrailFunctionOutput,
+    InputGuardrailTripwireTriggered,
+    ModelBehaviorError,
+    ModelRetrySettings,
+    ModelSettings,
+    ModelTimeoutError,
+    OutputGuardrailTripwireTriggered,
+    RunConfig,
+    RunHooks,
+    Runner,
+    SQLiteSession,
+    UserError,
+    input_guardrail,
+    output_guardrail,
+    retry_policies,
+)
+from agents.decorators import tool
+from agents.result import RunResultStreaming
+from agents.testing import ModelCall, ModelStep, ScriptedModel
+
+from .test_responses import get_function_tool_call, get_text_message
+
+
+async def consume(result: RunResultStreaming) -> None:
+    async for _ in result.stream_events():
+        pass
+
+
+@pytest.mark.asyncio
+@pytest.mark.parametrize("stage", ["model", "blocking_input", "parallel_input", "output_guardrail"])
+@pytest.mark.parametrize("error_type", [TimeoutError, ValueError])
+async def test_stream_failure_stage_preserves_plain_error(stage: str, error_type: type[Exception]):
+    error = error_type("synthetic callback failure")
+    cause = RuntimeError("synthetic cause")
+    error.__cause__ = cause
+
+    @input_guardrail(run_in_parallel=stage == "parallel_input")
+    async def check_input(*args: Any) -> GuardrailFunctionOutput:
+        raise error
+
+    @output_guardrail
+    async def check_output(*args: Any) -> GuardrailFunctionOutput:
+        raise error
+
+    model = ScriptedModel(
+        [ModelStep(error=error) if stage == "model" else ModelStep(output=[get_text_message("ok")])]
+    )
+    agent = Agent(
+        name="test",
+        model=model,
+        input_guardrails=[check_input] if stage.endswith("input") else [],
+        output_guardrails=[check_output] if stage == "output_guardrail" else [],
+    )
+    result = Runner.run_streamed(agent, "test", run_config=RunConfig(tracing_disabled=True))
+    assert result.failure_stage is None
+    with pytest.raises(error_type) as caught:
+        await consume(result)
+    assert caught.value is error
+    assert caught.value.__cause__ is cause
+    assert str(caught.value) == "synthetic callback failure"
+    assert result.failure_stage == ("input_guardrail" if stage.endswith("input") else stage)
+    if stage == "blocking_input":
+        assert len(model.calls) == 0
+    elif stage != "parallel_input":
+        assert len(model.calls) == 1
+    assert result._run_loop_failure is None
+
+
+@pytest.mark.asyncio
+@pytest.mark.parametrize("output", [False, True])
+@pytest.mark.parametrize("parallel", [False, True])
+async def test_stream_failure_stage_keeps_existing_tripwire_types(output: bool, parallel: bool):
+    @input_guardrail(run_in_parallel=parallel)
+    async def check_input(*args: Any) -> GuardrailFunctionOutput:
+        return GuardrailFunctionOutput(output_info=None, tripwire_triggered=True)
+
+    @output_guardrail
+    async def check_output(*args: Any) -> GuardrailFunctionOutput:
+        return GuardrailFunctionOutput(output_info=None, tripwire_triggered=True)
+
+    result = Runner.run_streamed(
+        Agent(
+            name="test",
+            model=ScriptedModel([ModelStep(output=[get_text_message("ok")])]),
+            input_guardrails=[] if output else [check_input],
+            output_guardrails=[check_output] if output else [],
+        ),
+        "test",
+        run_config=RunConfig(tracing_disabled=True),
+    )
+    expected = OutputGuardrailTripwireTriggered if output else InputGuardrailTripwireTriggered
+    with pytest.raises(expected):
+        await consume(result)
+    assert result.failure_stage == ("output_guardrail" if output else "input_guardrail")
+
+
+@pytest.mark.asyncio
+@pytest.mark.parametrize("first", ["model", "guardrail"])
+@pytest.mark.parametrize("shared_error", [False, True])
+async def test_stream_failure_stage_follows_competing_exception_selection(
+    first: str, shared_error: bool
+):
+    model_started = asyncio.Event()
+    model_finished = asyncio.Event()
+    guardrail_started = asyncio.Event()
+    guardrail_error = TimeoutError("guardrail")
+    model_error = guardrail_error if shared_error else TimeoutError("model")
+
+    # The responder controls cancellation and completion order at the model boundary.
+    async def respond(call: ModelCall) -> Any:
+        model_started.set()
+        try:
+            await guardrail_started.wait()
+            if first == "guardrail":
+                await asyncio.Event().wait()
+            raise model_error
+        except asyncio.CancelledError:
+            raise model_error from None
+        finally:
+            model_finished.set()
+
+    @input_guardrail
+    async def check_input(*args: Any) -> GuardrailFunctionOutput:
+        await model_started.wait()
+        guardrail_started.set()
+        if first == "model":
+            await model_finished.wait()
+        raise guardrail_error
+
+    result = Runner.run_streamed(
+        Agent(
+            name="test",
+            model=ScriptedModel([ModelStep.respond(respond)]),
+            input_guardrails=[check_input],
+        ),
+        "test",
+        run_config=RunConfig(tracing_disabled=True),
+    )
+    with pytest.raises(TimeoutError) as caught:
+        await asyncio.wait_for(consume(result), 2)
+    assert caught.value is guardrail_error
+    assert result.failure_stage == "input_guardrail"
+    assert model_finished.is_set()
+    assert result.run_loop_task is not None and result.run_loop_task.done()
+    assert result._input_guardrails_task is not None and result._input_guardrails_task.done()
+
+
+@pytest.mark.asyncio
+async def test_stream_failure_stage_does_not_keep_recovered_retry():
+    error = APIConnectionError(
+        message="synthetic", request=httpx.Request("POST", "https://example.com")
+    )
+    model = ScriptedModel([error, [get_text_message("ok")]])
+    result = Runner.run_streamed(
+        Agent(
+            name="test",
+            model=model,
+            model_settings=ModelSettings(
+                retry=ModelRetrySettings(
+                    max_retries=1,
+                    policy=retry_policies.network_error(),
+                    backoff={"initial_delay": 0, "jitter": False},
+                ),
+            ),
+        ),
+        "test",
+        run_config=RunConfig(tracing_disabled=True),
+    )
+    await consume(result)
+    assert result.final_output == "ok"
+    assert len(model.calls) == 2
+    assert result.failure_stage is None
+
+
+@pytest.mark.asyncio
+async def test_stream_failure_stage_is_local_when_runs_share_an_exception():
+    error = TimeoutError("shared")
+
+    @input_guardrail(run_in_parallel=False)
+    async def check_input(*args: Any) -> GuardrailFunctionOutput:
+        raise error
+
+    results = [
+        Runner.run_streamed(
+            Agent(name="model", model=ScriptedModel([ModelStep(error=error)])),
+            "test",
+            run_config=RunConfig(tracing_disabled=True),
+        ),
+        Runner.run_streamed(
+            Agent(name="guardrail", model=ScriptedModel(), input_guardrails=[check_input]),
+            "test",
+            run_config=RunConfig(tracing_disabled=True),
+        ),
+    ]
+    caught = await asyncio.gather(*(consume(result) for result in results), return_exceptions=True)
+    assert caught == [error, error]
+    assert [result.failure_stage for result in results] == ["model", "input_guardrail"]
+    assert not hasattr(error, "failure_stage")
+
+
+@pytest.mark.asyncio
+async def test_nested_model_failure_belongs_to_outer_guardrail():
+    error = TimeoutError("validator model")
+
+    @input_guardrail(run_in_parallel=False)
+    async def check_input(*args: Any) -> GuardrailFunctionOutput:
+        await Runner.run(
+            Agent(name="validator", model=ScriptedModel([ModelStep(error=error)])),
+            "test",
+            run_config=RunConfig(tracing_disabled=True),
+        )
+        return GuardrailFunctionOutput(output_info=None, tripwire_triggered=False)
+
+    result = Runner.run_streamed(
+        Agent(name="test", model=ScriptedModel(), input_guardrails=[check_input]),
+        "test",
+        run_config=RunConfig(tracing_disabled=True),
+    )
+    with pytest.raises(TimeoutError) as caught:
+        await consume(result)
+    assert caught.value is error
+    assert result.failure_stage == "input_guardrail"
+
+
+@pytest.mark.asyncio
+@pytest.mark.parametrize("operation", ["hook", "session"])
+async def test_stream_failure_stage_leaves_other_failures_unknown(operation: str):
+    error = TimeoutError("synthetic infrastructure")
+
+    class Hooks(RunHooks):
+        async def on_llm_start(self, *args: Any) -> None:
+            raise error
+
+    class Session(SQLiteSession):
+        async def add_items(self, items: Any) -> None:
+            raise error
+
+    session = Session("failure-stage") if operation == "session" else None
+    try:
+        result = Runner.run_streamed(
+            Agent(name="test", model=ScriptedModel([ModelStep(output=[get_text_message("ok")])])),
+            "test",
+            hooks=Hooks() if operation == "hook" else None,
+            session=session,
+            run_config=RunConfig(tracing_disabled=True),
+        )
+        with pytest.raises(TimeoutError) as caught:
+            await consume(result)
+        assert caught.value is error
+        assert result.failure_stage is None
+    finally:
+        if session is not None:
+            session.close()
+
+
+@pytest.mark.asyncio
+async def test_stream_failure_stage_is_none_after_immediate_cancel():
+    started = asyncio.Event()
+    settled = asyncio.Event()
+
+    # The responder holds a live model call so cancellation exercises cleanup.
+    async def respond(call: ModelCall) -> Any:
+        started.set()
+        try:
+            await asyncio.Event().wait()
+        finally:
+            settled.set()
+
+    result = Runner.run_streamed(
+        Agent(name="test", model=ScriptedModel([ModelStep.respond(respond)])),
+        "test",
+        run_config=RunConfig(tracing_disabled=True),
+    )
+    consumer = asyncio.create_task(consume(result))
+    await asyncio.wait_for(started.wait(), 2)
+    result.cancel()
+    await asyncio.wait_for(consumer, 2)
+    assert settled.is_set()
+    assert result.failure_stage is None
+
+
+@pytest.mark.asyncio
+async def test_failure_stage_is_read_only_and_preserves_dataclass_shape():
+    result = Runner.run_streamed(
+        Agent(name="test", model=ScriptedModel([ModelStep(output=[get_text_message("ok")])])),
+        "test",
+        run_config=RunConfig(tracing_disabled=True),
+    )
+    await consume(result)
+    assert result.failure_stage is None
+    with pytest.raises(AttributeError):
+        setattr(result, "failure_stage", "model")  # noqa: B010
+    assert "failure_stage" not in inspect.signature(RunResultStreaming).parameters
+    assert all("failure_stage" not in field.name for field in dataclasses.fields(result))
+    assert "failure_stage" not in RunResultStreaming.__match_args__
+    assert "failure_stage" not in result.to_state().to_json()
+
+
+@pytest.mark.asyncio
+async def test_session_error_replacing_output_guardrail_error_stays_unknown():
+    guardrail_error = TimeoutError("guardrail")
+    persistence_error = ValueError("save failed")
+
+    @output_guardrail
+    async def check_output(*args: Any) -> GuardrailFunctionOutput:
+        raise guardrail_error
+
+    class Session(SQLiteSession):
+        async def add_items(self, items: Any) -> None:
+            if any(item.get("role") == "assistant" for item in items):
+                raise persistence_error
+            await super().add_items(items)
+
+    session = Session("failure-stage")
+    try:
+        result = Runner.run_streamed(
+            Agent(
+                name="test",
+                model=ScriptedModel([ModelStep(output=[get_text_message("ok")])]),
+                output_guardrails=[check_output],
+            ),
+            "test",
+            session=session,
+            run_config=RunConfig(tracing_disabled=True),
+        )
+        with pytest.raises(ValueError) as caught:
+            await consume(result)
+        assert caught.value is persistence_error
+        assert result.failure_stage is None
+        assert result._run_loop_failure is None
+    finally:
+        session.close()
+
+
+@pytest.mark.asyncio
+async def test_model_retry_policy_failure_stays_unknown():
+    error = ValueError("policy failed")
+
+    def policy(*args: Any) -> Any:
+        raise error
+
+    result = Runner.run_streamed(
+        Agent(
+            name="test",
+            model=ScriptedModel([ModelStep(error=TimeoutError("model"))]),
+            model_settings=ModelSettings(retry=ModelRetrySettings(max_retries=1, policy=policy)),
+        ),
+        "test",
+        run_config=RunConfig(tracing_disabled=True),
+    )
+    with pytest.raises(ValueError) as caught:
+        await consume(result)
+    assert caught.value is error
+    assert result.failure_stage is None
+
+
+@pytest.mark.asyncio
+@pytest.mark.parametrize("operation", ["model", "hook"])
+async def test_stream_failure_stage_uses_operation_for_a_reused_tripwire(operation: str):
+    @input_guardrail(run_in_parallel=False)
+    async def check_input(*args: Any) -> GuardrailFunctionOutput:
+        return GuardrailFunctionOutput(output_info=None, tripwire_triggered=True)
+
+    previous = Runner.run_streamed(
+        Agent(name="guarded", model=ScriptedModel(), input_guardrails=[check_input]),
+        "test",
+        run_config=RunConfig(tracing_disabled=True),
+    )
+    with pytest.raises(InputGuardrailTripwireTriggered) as caught:
+        await consume(previous)
+    error = caught.value
+
+    class Hooks(RunHooks):
+        async def on_llm_end(self, *args: Any) -> None:
+            raise error
+
+    result = Runner.run_streamed(
+        Agent(
+            name="test",
+            model=ScriptedModel(
+                [
+                    ModelStep(error=error)
+                    if operation == "model"
+                    else ModelStep(output=[get_text_message("ok")])
+                ]
+            ),
+        ),
+        "test",
+        hooks=Hooks() if operation == "hook" else None,
+        run_config=RunConfig(tracing_disabled=True),
+    )
+    with pytest.raises(InputGuardrailTripwireTriggered) as reused:
+        await consume(result)
+    assert reused.value is error
+    assert result.failure_stage == ("model" if operation == "model" else None)
+
+
+@pytest.mark.asyncio
+@pytest.mark.parametrize("repeat", [False, True])
+async def test_stream_cleanup_error_does_not_report_previous_model_failure(
+    monkeypatch: pytest.MonkeyPatch,
+    repeat: bool,
+):
+    model_error = TimeoutError("model")
+    cleanup_error = ValueError("provider cleanup")
+
+    # ScriptedModel cannot make the runner-owned provider's cleanup fail.
+    async def cleanup(self: RunResultStreaming) -> None:
+        raise cleanup_error
+
+    result = Runner.run_streamed(
+        Agent(name="test", model=ScriptedModel([ModelStep(error=model_error)])),
+        "test",
+        run_config=RunConfig(tracing_disabled=True),
+    )
+    if repeat:
+        with pytest.raises(TimeoutError):
+            await consume(result)
+        assert result.failure_stage == "model"
+    monkeypatch.setattr(RunResultStreaming, "_await_model_provider_cleanup", cleanup)
+    with pytest.raises(ValueError) as caught:
+        await consume(result)
+    assert caught.value is cleanup_error
+    assert result.run_loop_exception is model_error
+    assert result.failure_stage is None
+
+
+@pytest.mark.asyncio
+async def test_sdk_model_deadline_keeps_its_exception_and_stage():
+    settled = asyncio.Event()
+
+    # A pending responder exercises the SDK deadline and provider cancellation.
+    async def respond(call: ModelCall) -> Any:
+        try:
+            await asyncio.Event().wait()
+        finally:
+            settled.set()
+
+    result = Runner.run_streamed(
+        Agent(
+            name="test",
+            model=ScriptedModel([ModelStep.respond(respond)]),
+            model_settings=ModelSettings(timeout=0.01),
+        ),
+        "test",
+        run_config=RunConfig(tracing_disabled=True),
+    )
+    with pytest.raises(ModelTimeoutError) as caught:
+        await consume(result)
+    assert result.run_loop_exception is caught.value
+    assert result.failure_stage == "model"
+    assert settled.is_set()
+
+
+@pytest.mark.asyncio
+async def test_stream_tool_error_stays_unknown():
+    error = ValueError("tool")
+
+    @tool(failure_error_function=None)
+    def fail() -> str:
+        raise error
+
+    result = Runner.run_streamed(
+        Agent(
+            name="test",
+            model=ScriptedModel([ModelStep(output=[get_function_tool_call("fail", "{}")])]),
+            tools=[fail],
+        ),
+        "test",
+        run_config=RunConfig(tracing_disabled=True),
+    )
+    with pytest.raises(UserError) as caught:
+        await consume(result)
+    assert caught.value.__cause__ is error
+    assert result.failure_stage is None
+
+
+@pytest.mark.asyncio
+async def test_premature_model_stream_end_has_model_failure_stage():
+    model = ScriptedModel([ModelStep.stream([])])
+    result = Runner.run_streamed(
+        Agent(name="test", model=model),
+        "test",
+        run_config=RunConfig(tracing_disabled=True),
+    )
+    with pytest.raises(
+        ModelBehaviorError, match="Model did not produce a final response"
+    ) as caught:
+        await consume(result)
+    assert result.run_loop_exception is caught.value
+    assert result.failure_stage == "model"
+    assert result.final_output is None
+    assert result.raw_responses == []
+    assert len(model.calls) == 1

```
