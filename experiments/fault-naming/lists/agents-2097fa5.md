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
