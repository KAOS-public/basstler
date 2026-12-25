agents.result.RunResultStreaming.__post_init__
  1. newly, here: changes field agents.result.RunResultStreaming._failure_stage; changes field agents.result.RunResultStreaming._run_loop_failure; changes field agents.result.RunResultStreaming._run_loop_failure_stage; changes field agents.result.RunResultStreaming._stored_failure_stage
agents.result.RunResultStreaming._record_run_loop_failure (new function)
  2. newly, here: changes field agents.result.RunResultStreaming._run_loop_failure
agents.result.RunResultStreaming._input_guardrail_tripwire (new function)
  3. newly, through what it calls: changes field agents.result.RunResultStreaming._run_loop_failure [through _record_run_loop_failure]
  4. newly calls: agents.result.RunResultStreaming._record_run_loop_failure
agents.result.RunResultStreaming._finalize_run_loop_failure (new function)
  5. newly, here: changes field agents.result.RunResultStreaming._run_loop_failure; changes field agents.result.RunResultStreaming._run_loop_failure_stage; raises builtins.IndexError or a subclass [maybe]; reads field agents.result.RunResultStreaming._run_loop_failure
agents.result.RunResultStreaming.failure_stage (new function)
  6. newly, here: reads field agents.result.RunResultStreaming._failure_stage
agents.result.RunResultStreaming.stream_events
  7. newly, here: changes field agents.result.RunResultStreaming._failure_stage; reads field agents.result.RunResultStreaming._stored_failure_stage
  8. newly, through what it calls: changes field agents.result.RunResultStreaming._stored_failure_stage [through _check_errors]
agents.result.RunResultStreaming._check_errors
  9. newly, here: changes field agents.result.RunResultStreaming._stored_failure_stage; reads field agents.result.RunResultStreaming._run_loop_failure_stage
agents.run.AgentRunner.run_streamed
agents.run.AgentRunner.run_streamed.<locals>.run_loop_impl (new function)
  10. newly, here: reads field _current_agent [maybe]; reads field _current_step [maybe]; reads field _current_turn [maybe]; reads field _current_turn_persisted_item_count [maybe]; reads field _generated_items [maybe]; reads field _handoff_guardrails_pending [maybe]; reads field _last_processed_response [maybe]; reads field _model_responses [maybe]; reads field _nested_history_owned_session_item_refs [maybe]; reads field _original_input [maybe]; reads field _pending_input [maybe]; reads field _reasoning_item_id_policy [maybe]; reads field _session_items [maybe]; reads field _starting_agent [maybe]; reads field _tool_input_guardrail_results [maybe]; and 43 more
  11. newly, through what it calls: changes an unknown object [through start_streaming]; changes field _auto_previous_response_id [through start_streaming]; changes field _conversation_id [through start_streaming]; changes field _current_agent [through start_streaming]; changes field _current_step [through start_streaming]; changes field _current_turn [through start_streaming]; changes field _current_turn_persisted_item_count [through start_streaming]; changes field _generated_items [through start_streaming]; changes field _handoff_guardrails_pending [through start_streaming]; changes field _input_guardrail_results [through start_streaming]; changes field _last_processed_response [through start_
  12. newly calls: agents.run_internal.guardrails.input_guardrail_tool_gate_scope; agents.run_internal.run_loop.start_streaming; contextlib.nullcontext; contextlib.nullcontext.__enter__; contextlib.nullcontext.__exit__
agents.run.AgentRunner.run_streamed.<locals>.run_loop
  13. newly, here: reads variable run_loop_impl of agents.run.AgentRunner.run_streamed
  14. newly, through what it calls: changes field agents.result.RunResultStreaming._run_loop_failure [through _finalize_run_loop_failure]; changes field agents.result.RunResultStreaming._run_loop_failure_stage [through _finalize_run_loop_failure]; changes field agents.result.RunResultStreaming._stored_failure_stage [through run_loop_impl]
  15. newly calls: agents.result.RunResultStreaming._finalize_run_loop_failure; agents.run.AgentRunner.run_streamed.<locals>.run_loop_impl
  16. no longer calls: agents.run_internal.guardrails.input_guardrail_tool_gate_scope; agents.run_internal.run_loop.start_streaming; contextlib.nullcontext; contextlib.nullcontext.__enter__; contextlib.nullcontext.__exit__
agents.run_internal.guardrails.run_input_guardrails_with_queue
  17. newly, through what it calls: changes field agents.result.RunResultStreaming._run_loop_failure [through _record_run_loop_failure]
  18. newly calls: agents.result.RunResultStreaming._record_run_loop_failure
agents.run_internal.run_loop._run_output_guardrails_for_stream
  19. newly, through what it calls: changes field agents.result.RunResultStreaming._run_loop_failure [through _record_run_loop_failure]
  20. newly calls: agents.result.RunResultStreaming._record_run_loop_failure
agents.run_internal.run_loop._finalize_streamed_final_output
  21. newly, here: changes field agents.result.RunResultStreaming._stored_failure_stage
  22. newly, through what it calls: changes field agents.result.RunResultStreaming._run_loop_failure [through _run_output_guardrails_for_stream]
agents.run_internal.run_loop.start_streaming
  23. newly, here: changes field agents.result.RunResultStreaming._stored_failure_stage
  24. newly, through what it calls: changes field agents.result.RunResultStreaming._run_loop_failure [through run_input_guardrails_with_queue]
  25. newly calls: agents.result.RunResultStreaming._input_guardrail_tripwire
agents.run_internal.run_loop.run_single_turn_streamed
  26. newly, here: changes field agents.result.RunResultStreaming._stored_failure_stage
  27. newly, through what it calls: changes field agents.result.RunResultStreaming._run_loop_failure [through _record_run_loop_failure]
  28. newly calls: agents.result.RunResultStreaming._record_run_loop_failure
agents.run_internal.run_loop.run_single_turn_streamed.<locals>.raise_if_input_guardrail_tripwire_known
  29. newly, through what it calls: changes field agents.result.RunResultStreaming._run_loop_failure [through _input_guardrail_tripwire]
  30. newly calls: agents.result.RunResultStreaming._input_guardrail_tripwire
agents.run_internal.run_loop.run_single_turn_streamed.<locals>.get_model_stream
  31. newly, through what it calls: changes field agents.result.RunResultStreaming._run_loop_failure [through _input_guardrail_tripwire]
  32. newly calls: agents.result.RunResultStreaming._input_guardrail_tripwire
agents.run_internal.run_loop.run_single_turn_streamed.<locals>.<lambda> (new function)
  33. newly, here: reads variable streamed_result of agents.run_internal.run_loop.run_single_turn_streamed
  34. newly, through what it calls: changes field agents.result.RunResultStreaming._run_loop_failure [through _record_run_loop_failure]
  35. newly calls: agents.result.RunResultStreaming._record_run_loop_failure
