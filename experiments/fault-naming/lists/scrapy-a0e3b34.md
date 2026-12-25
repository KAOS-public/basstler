scrapy.core.downloader._examples (new function)
scrapy.core.downloader.Slot.__init__
  1. newly, here: changes field scrapy.core.downloader.Slot._scheduled_queued
scrapy.core.downloader.Downloader.__init__
  2. newly, here: changes field scrapy.core.downloader.Downloader._size_blocked; changes field scrapy.core.downloader.Downloader._size_bypass_call; changes field scrapy.core.downloader.Downloader._size_bypass_due; changes field scrapy.core.downloader.Downloader._size_bypass_warned; changes field scrapy.core.downloader.Downloader._size_stall; changes field scrapy.core.downloader.Downloader._size_stall_warned; changes field scrapy.core.downloader.Downloader._unscheduled_transfers
scrapy.core.downloader.Downloader.fetch
  3. newly, here: changes field _on_unscheduled_response_release; raises builtins.ImportError or a subclass [maybe]; reads field _on_unscheduled_response_release [maybe]; reads field call_soon_threadsafe [maybe]
scrapy.core.downloader.Downloader.fetch.<locals>.<lambda> (new function)
  4. newly, here: reads variable call_from_thread of scrapy.core.downloader.Downloader.fetch; reads variable self of scrapy.core.downloader.Downloader.fetch
  5. newly calls: functools.partial; scrapy.core.downloader.Downloader._on_unscheduled_response_release; twisted.internet.reactor.callFromThread
scrapy.core.downloader.Downloader.needs_backout
  6. newly, here: changes field scrapy.core.downloader.Downloader._size_stall
  7. newly, through what it calls: changes field scrapy.core.downloader.Downloader._size_stall_warned [through _size_stall_ended]; changes interpreter [through _size_stall_ended]
  8. newly calls: scrapy.core.downloader.Downloader._size_stall_ended
scrapy.core.downloader.Downloader._size_stall_ended (new function)
  9. newly, here: changes field scrapy.core.downloader.Downloader._size_stall; changes field scrapy.core.downloader.Downloader._size_stall_warned; changes streams; raises builtins.AssertionError; reads clock; reads field _slot [maybe]; reads field _total_active_size [maybe]; reads field _tracked_responses [maybe]; reads field engine [maybe]; reads field scheduler [maybe]; reads field scraper [maybe]; reads field scrapy.core.downloader.Downloader._SIZE_BYPASS_DELAY; reads field scrapy.core.downloader.Downloader._size_stall; reads field scrapy.core.downloader.Downloader._size_stall_warned; reads field scrapy.core.downloader.Downloader._stats; and 5 more
  10. newly, through what it calls: changes interpreter [through _collect_responses]
  11. newly calls: builtins.bool; logging.Logger.warning; scrapy.commands._PdbHandler.emit; scrapy.core.downloader.Downloader._collect_responses; scrapy.core.downloader.Downloader._exceeds_max_active_size; scrapy.core.downloader._examples; scrapy.utils.log.LogCounterHandler.emit; scrapy.utils.log.TopLevelFormatter.filter; scrapy.utils.log._ColoredFormatter.format; scrapy.utils.log._SpiderRecordDefaultFilter.filter; time.monotonic
scrapy.core.downloader.Downloader._collect_responses (new function)
  12. newly, here: changes interpreter; reads field _response_active_size [maybe]; reads field scrapy.core.downloader.Downloader.middleware
  13. newly calls: gc.collect
scrapy.core.downloader.Downloader._enqueue_request
  14. newly, here: changes field _scheduled_queued [maybe]; changes field builtins.str._scheduled_queued [maybe]; changes field scrapy.core.downloader.Slot._scheduled_queued [maybe]; reads field _scheduled_queued [maybe]; reads field _unscheduled_requests [maybe]; reads field scrapy.core.downloader.Downloader.middleware; reads field scrapy.core.downloader.Slot._scheduled_queued [maybe]
  15. newly, through what it calls: changes field scrapy.core.downloader.Downloader._size_blocked [through _process_queue]; changes field scrapy.core.downloader.Downloader._size_bypass_call [through _process_queue]; changes field scrapy.core.downloader.Downloader._size_bypass_due [through _process_queue]; changes field scrapy.core.downloader.Downloader._size_bypass_warned [through _process_queue]; changes field scrapy.core.downloader.Downloader._unscheduled_transfers [through _process_queue]
scrapy.core.downloader.Downloader._process_queue
  16. newly, here: changes field scrapy.core.downloader.Downloader._unscheduled_transfers; changes field scrapy.core.downloader.Slot._scheduled_queued; reads field _unscheduled_requests [maybe]; reads field scrapy.core.downloader.Downloader._unscheduled_transfers; reads field scrapy.core.downloader.Downloader.middleware; reads field scrapy.core.downloader.Slot._scheduled_queued
  17. newly, through what it calls: changes field scrapy.core.downloader.Downloader._size_blocked [through _next_transfer_index]; changes field scrapy.core.downloader.Downloader._size_bypass_call [through _next_transfer_index]; changes field scrapy.core.downloader.Downloader._size_bypass_due [through _next_transfer_index]; changes field scrapy.core.downloader.Downloader._size_bypass_warned [through _next_transfer_index]; changes streams [through _next_transfer_index]
  18. newly calls: scrapy.core.downloader.Downloader._cancel_size_bypass; scrapy.core.downloader.Downloader._next_transfer_index
  19. no longer calls: collections.deque.popleft
scrapy.core.downloader.Downloader._download
  20. newly, here: reads field scrapy.core.downloader.Downloader.middleware
  21. newly, through what it calls: changes field scrapy.core.downloader.Downloader._size_blocked [through _end_transfer]; changes field scrapy.core.downloader.Downloader._size_bypass_call [through _end_transfer]; changes field scrapy.core.downloader.Downloader._size_bypass_due [through _end_transfer]; changes field scrapy.core.downloader.Downloader._size_bypass_warned [through _end_transfer]; changes field scrapy.core.downloader.Downloader._unscheduled_transfers [through _end_transfer]; changes field scrapy.core.downloader.Slot._scheduled_queued [through _end_transfer]; changes streams [through _end_transfer]
scrapy.core.downloader.Downloader._add_unscheduled_request (new function)
  22. newly, here: reads field _unscheduled_requests [maybe]; reads field scrapy.core.downloader.Downloader.middleware
scrapy.core.downloader.Downloader._unscheduled_size_exceeded (new function)
  23. newly, here: reads field _max_active_size [maybe]; reads field _response_rough_size [maybe]; reads field _unscheduled_response_active_size [maybe]; reads field scrapy.core.downloader.Downloader._unscheduled_transfers; reads field scrapy.core.downloader.Downloader.middleware
scrapy.core.downloader.Downloader._next_transfer_index (new function)
  24. newly, here: changes field scrapy.core.downloader.Downloader._size_blocked; raises builtins.IndexError or a subclass [maybe]; raises builtins.StopIteration or a subclass [maybe]; raises builtins.ValueError or a subclass [maybe]; reads field _unscheduled_requests [maybe]; reads field scrapy.core.downloader.Downloader._size_bypass_due; reads field scrapy.core.downloader.Downloader.middleware; reads field scrapy.core.downloader.Slot._scheduled_queued; reads field scrapy.core.downloader.Slot.queue
  25. newly, through what it calls: changes field scrapy.core.downloader.Downloader._size_bypass_call [through _schedule_size_bypass]; changes field scrapy.core.downloader.Downloader._size_bypass_due [through _bypass_size_limit]; changes field scrapy.core.downloader.Downloader._size_bypass_warned [through _bypass_size_limit]; changes streams [through _bypass_size_limit]; raises builtins.AssertionError [through _bypass_size_limit]
  26. newly calls: builtins.next; scrapy.core.downloader.Downloader._bypass_size_limit; scrapy.core.downloader.Downloader._schedule_size_bypass; scrapy.core.downloader.Downloader._unscheduled_size_exceeded
scrapy.core.downloader.Downloader._resume_size_blocked (new function)
  27. newly, here: changes field scrapy.core.downloader.Downloader._size_blocked; reads field queue [maybe]; reads field scrapy.core.downloader.Downloader._size_blocked; reads field scrapy.core.downloader.Downloader._size_bypass_due; reads field scrapy.core.downloader.Downloader.slots
  28. newly, through what it calls: changes field scrapy.core.downloader.Downloader._size_bypass_call [through _schedule_size_bypass]; changes field scrapy.core.downloader.Downloader._size_bypass_due [through _process_queue]; changes field scrapy.core.downloader.Downloader._size_bypass_warned [through _process_queue]; changes field scrapy.core.downloader.Downloader._unscheduled_transfers [through _process_queue]; changes randomness [through _process_queue]; changes streams [through _process_queue]; raises builtins.AssertionError [through _process_queue]; raises builtins.TypeError [through values]
  29. newly calls: scrapy.core.downloader.Downloader._process_queue; scrapy.core.downloader.Downloader._schedule_size_bypass; scrapy.core.downloader.Downloader._unscheduled_size_exceeded; scrapy.http.headers.Headers.values
scrapy.core.downloader.Downloader._on_unscheduled_response_release (new function)
  30. newly, here: changes field _unscheduled_response_active_size [maybe]; changes something held by argument self [maybe]; reads field _unscheduled_response_active_size [maybe]; reads field scrapy.core.downloader.Downloader.middleware
  31. newly, through what it calls: changes field scrapy.core.downloader.Downloader._size_blocked [through _resume_size_blocked]; changes field scrapy.core.downloader.Downloader._size_bypass_call [through _cancel_size_bypass]; changes field scrapy.core.downloader.Downloader._size_bypass_due [through _cancel_size_bypass]; changes field scrapy.core.downloader.Downloader._size_bypass_warned [through _resume_size_blocked]; changes field scrapy.core.downloader.Downloader._unscheduled_transfers [through _resume_size_blocked]; changes randomness [through _resume_size_blocked]; changes streams [through _resume_size_blocked]; raises builtins.AssertionError [through _resume_size_blocked]; raises builtins.
  32. newly calls: scrapy.core.downloader.Downloader._cancel_size_bypass; scrapy.core.downloader.Downloader._resume_size_blocked
scrapy.core.downloader.Downloader._schedule_size_bypass (new function)
  33. newly, here: changes field scrapy.core.downloader.Downloader._size_bypass_call; reads field scrapy.core.downloader.Downloader._SIZE_BYPASS_DELAY; reads field scrapy.core.downloader.Downloader._size_bypass_call; reads field scrapy.core.downloader.Downloader._unscheduled_transfers
  34. newly calls: scrapy.core.downloader.Downloader._size_bypass_timeout
scrapy.core.downloader.Downloader._cancel_size_bypass (new function)
  35. newly, here: changes field scrapy.core.downloader.Downloader._size_bypass_call; changes field scrapy.core.downloader.Downloader._size_bypass_due; reads field scrapy.core.downloader.Downloader._size_bypass_call
scrapy.core.downloader.Downloader._size_bypass_timeout (new function)
  36. newly, here: changes field scrapy.core.downloader.Downloader._size_bypass_call; changes field scrapy.core.downloader.Downloader._size_bypass_due
  37. newly, through what it calls: changes field scrapy.core.downloader.Downloader._size_blocked [through _resume_size_blocked]; changes field scrapy.core.downloader.Downloader._size_bypass_warned [through _resume_size_blocked]; changes field scrapy.core.downloader.Downloader._unscheduled_transfers [through _resume_size_blocked]; changes interpreter [through _collect_responses]; changes randomness [through _resume_size_blocked]; changes streams [through _resume_size_blocked]; raises builtins.AssertionError [through _resume_size_blocked]; raises builtins.TypeError [through _resume_size_blocked]
  38. newly calls: scrapy.core.downloader.Downloader._collect_responses; scrapy.core.downloader.Downloader._resume_size_blocked; scrapy.core.downloader.Downloader._schedule_size_bypass
scrapy.core.downloader.Downloader._bypass_size_limit (new function)
  39. newly, here: changes field scrapy.core.downloader.Downloader._size_bypass_due; changes field scrapy.core.downloader.Downloader._size_bypass_warned; changes streams; raises builtins.AssertionError; reads field _unscheduled_response_active_size [maybe]; reads field _unscheduled_responses [maybe]; reads field scrapy.core.downloader.Downloader._SIZE_BYPASS_DELAY; reads field scrapy.core.downloader.Downloader._size_bypass_warned; reads field scrapy.core.downloader.Downloader._stats; reads field scrapy.core.downloader.Downloader.middleware; reads scrapy.core.downloader.logger
  40. newly calls: logging.Logger.warning; scrapy.commands._PdbHandler.emit; scrapy.core.downloader._examples; scrapy.utils.log.LogCounterHandler.emit; scrapy.utils.log.TopLevelFormatter.filter; scrapy.utils.log._ColoredFormatter.format; scrapy.utils.log._SpiderRecordDefaultFilter.filter
scrapy.core.downloader.Downloader._end_transfer
  41. newly, here: changes field scrapy.core.downloader.Downloader._unscheduled_transfers; reads field _unscheduled_requests [maybe]; reads field scrapy.core.downloader.Downloader._unscheduled_transfers; reads field scrapy.core.downloader.Downloader.middleware
  42. newly, through what it calls: changes field scrapy.core.downloader.Downloader._size_blocked [through _process_queue]; changes field scrapy.core.downloader.Downloader._size_bypass_call [through _process_queue]; changes field scrapy.core.downloader.Downloader._size_bypass_due [through _process_queue]; changes field scrapy.core.downloader.Downloader._size_bypass_warned [through _process_queue]; changes field scrapy.core.downloader.Slot._scheduled_queued [through _process_queue]; changes streams [through _process_queue]
  43. newly calls: scrapy.core.downloader.Downloader._resume_size_blocked
scrapy.core.downloader.Downloader.close
  44. newly, here: changes field _on_unscheduled_response_release [maybe]; reads field scrapy.core.downloader.Downloader.middleware
  45. newly, through what it calls: changes field scrapy.core.downloader.Downloader._size_bypass_call [through _cancel_size_bypass]; changes field scrapy.core.downloader.Downloader._size_bypass_due [through _cancel_size_bypass]
  46. newly calls: scrapy.core.downloader.Downloader._cancel_size_bypass
scrapy.core.downloader.middleware.DownloaderMiddlewareManager.__init__
  47. newly, here: changes field scrapy.core.downloader.middleware.DownloaderMiddlewareManager._on_unscheduled_response_release; changes field scrapy.core.downloader.middleware.DownloaderMiddlewareManager._unscheduled_requests; changes field scrapy.core.downloader.middleware.DownloaderMiddlewareManager._unscheduled_response_active_size; changes field scrapy.core.downloader.middleware.DownloaderMiddlewareManager._unscheduled_responses
scrapy.core.downloader.middleware.DownloaderMiddlewareManager._count_response_size
  48. newly, here: changes argument request [maybe]; changes field scrapy.core.downloader.middleware.DownloaderMiddlewareManager._unscheduled_response_active_size; reads field scrapy.core.downloader.middleware.DownloaderMiddlewareManager._unscheduled_requests; reads field scrapy.core.downloader.middleware.DownloaderMiddlewareManager._unscheduled_response_active_size; reads field scrapy.core.downloader.middleware.DownloaderMiddlewareManager._unscheduled_responses
scrapy.core.downloader.middleware.DownloaderMiddlewareManager._discount_response_size
  49. newly, here: reads field scrapy.core.downloader.middleware.DownloaderMiddlewareManager._on_unscheduled_response_release
scrapy.core.engine.ExecutionEngine.download_async
scrapy.core.engine.ExecutionEngine._download
  50. newly, here: reads field _add_unscheduled_request [maybe]
  51. newly calls: builtins.hasattr
