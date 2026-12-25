agents.realtime.session.RealtimeSession.__init__
  1. newly, here: changes field agents.realtime.session.RealtimeSession._connect_scope; changes field agents.realtime.session.RealtimeSession._connect_task
agents.realtime.session.RealtimeSession.__aenter__
  2. newly, here: changes field agents.realtime.session.RealtimeSession._connect_scope; changes field agents.realtime.session.RealtimeSession._connect_task; raises builtins.AssertionError; reads field agents.realtime.session.RealtimeSession._connect_task
  3. newly calls: agents.exceptions.UserError.__init__; agents.realtime.session.RealtimeSession.__aenter__.<locals>.connect_model; agents.realtime.session.RealtimeSession._consume_task_result; agents.realtime.session.RealtimeSession.close; asyncio.Task.cancel; asyncio.Task.cancelled; asyncio.Task.done; asyncio.Task.exception; asyncio.Task.result; asyncio.create_task; asyncio.wait; builtins.object
agents.realtime.session.RealtimeSession.__aenter__.<locals>.connect_model (new function)
  4. newly, here: changes field agents.realtime.session.RealtimeSession._connect_task; reads agents.realtime.session._CONNECT_SCOPES; reads field agents.realtime.session.RealtimeSession._connect_scope; reads field agents.realtime.session.RealtimeSession._model; reads variable model_config of agents.realtime.session.RealtimeSession.__aenter__; reads variable self of agents.realtime.session.RealtimeSession.__aenter__
  5. newly calls: asyncio.current_task; contextvars.ContextVar.get; contextvars.ContextVar.reset; contextvars.ContextVar.set
agents.realtime.session.RealtimeSession.close
  6. newly, here: reads agents.realtime.session._CONNECT_SCOPES; reads field agents.realtime.session.RealtimeSession._connect_scope
  7. newly calls: contextvars.ContextVar.get
agents.realtime.session.RealtimeSession._cleanup
  8. newly, here: reads field agents.realtime.session.RealtimeSession._connect_task
  9. newly calls: asyncio.Task.cancel; asyncio.Task.done; asyncio.gather
