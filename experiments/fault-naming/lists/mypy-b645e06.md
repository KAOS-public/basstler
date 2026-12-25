mypy.build.find_cache_meta
  1. newly, here: reads field mypy.options.Options.num_workers [maybe]
  2. newly calls: mypy.nodes.SymbolTable.copy
  3. no longer calls: mypy.errorcodes.ErrorCode.__repr__
  4. no longer: reads field mypy.errorcodes.ErrorCode.category
mypy.build.validate_meta
  5. no longer calls: mypy.build.options_snapshot
  6. no longer: changes field mypy.cache.CacheMeta.options; changes field mypy.options.Options._per_module_cache; changes field mypy.options.Options._unused_configs; changes mypy.defaults.CACHE_DIR; changes mypy.defaults.MANY_ERRORS_THRESHOLD; changes mypy.defaults.SQLITE_NUM_SHARDS; changes mypy.util.fields_cache; changes something held by mypy.defaults.CACHE_DIR; and 27 more
mypy.build.write_cache
  7. newly calls: mypy.errorcodes.ErrorCode.__eq__; mypy.errorcodes.ErrorCode.__hash__
mypy.build.State.new_state
  8. newly, here: reads field local_partial_types [maybe]; reads field mypy.options.Options.local_partial_types [maybe]
  9. newly calls: mypy.options.Options.apply_changes; re.Pattern.apply_changes
  10. no longer: changes field mypy.cache.CacheMeta.options; reads field mypy.errorcodes.ErrorCode.category
mypy.build.State.write_cache
  11. newly, here: reads field mypy.options.Options.local_partial_types [maybe]; reads field mypy.options.Options.num_workers [maybe]
mypy.build.process_graph
  12. newly, through what it calls: changes field pass_num [through wait_for_done]
  13. newly calls: mypy.build.process_results
  14. no longer calls: builtins.bytes.fromhex; builtins.dict.items; mypy.errors.Errors.simplify_path
  15. no longer: changes field builtins.bytes.interface_hash; changes field builtins.int.interface_hash; changes field builtins.list.interface_hash; changes field builtins.str.interface_hash; changes field builtins.tuple.interface_hash
mypy.build.process_results (new function)
  16. newly, here: changes field interface_hash [maybe]; raises builtins.KeyError or a subclass [maybe]; reads field interface_hash [maybe]; reads field mypy.build.BuildManager.errors; reads field mypy.build.BuildManager.flush_errors; reads field mypy.build.ModuleResult.error_lines; reads field mypy.build.ModuleResult.interface_hash; reads field xpath [maybe]
  17. newly calls: builtins.bytes.fromhex; mypy.errors.Errors.simplify_path
mypy.build.process_stale_scc
  18. newly, here: reads field local_partial_types [maybe]
  19. newly, through what it calls: changes field pass_num [through process_stale_scc_implementation]
  20. newly calls: builtins.all; mypy.build.BuildManager.commit; mypy.build.process_results; mypy.build.process_stale_scc_full; mypy.build.process_stale_scc_implementation; mypy.build.process_stale_scc_interface
  21. no longer calls: builtins.dict.get; builtins.set; builtins.set.add; builtins.set.discard; mypy.build.BuildManager.add_stats; mypy.build.BuildManager.commit_module; mypy.build.maybe_load_deps; mypy.build.order_ascc_ex; and 7 more
mypy.build.process_stale_scc_full (new function)
  22. newly, here: changes field builtins.list.dep_hashes [maybe]; changes field builtins.str.dep_hashes [maybe]; changes field dep_hashes [maybe]; raises builtins.AssertionError; raises builtins.KeyError or a subclass [maybe]; raises builtins.LookupError or a subclass [maybe]; raises builtins.ValueError or a subclass [maybe]; reads clock; reads field deferred_nodes [maybe]; reads field dependencies [maybe]; reads field interface_hash [maybe]; reads field meta [maybe]; reads field mypy.build.BuildManager.done_sccs; reads field mypy.build.BuildManager.error_formatter; reads field mypy.build.BuildManager.errors; and 8 more
  23. newly, through what it calls: changes an unknown object [through parse_all]; changes field builtins.NoneType.defs [through parse_all]; changes field mypy.build.BuildManager.gc_freeze_cycles [through maybe_load_deps]; changes field mypy.errorcodes.ErrorCode.defs [through parse_all]; changes field mypy.errors.ErrorInfo.defs [through parse_all]; changes field mypy.errors.ErrorWatcher._has_new_errors [through parse_all]; changes field mypy.nodes.ImportBase.defs [through parse_all]; changes field mypy.nodes.MypyFile.defs [through parse_all]; changes field mypy.nodes.SymbolTable.defs [through parse_all]; changes field mypy.options.Options.defs [through parse_all]; changes field mypy.scope.Scope.
  24. newly calls: mypy.build.BuildManager.add_stats; mypy.build.BuildManager.commit_module; mypy.build.BuildManager.parse_all; mypy.build.maybe_load_deps; mypy.build.order_ascc_ex; mypy.build.write_cache_meta; mypy.build.write_cache_meta_ex; mypy.cache.CacheMetaEx.__init__; mypy.errors.Errors.file_messages; mypy.errors.Errors.format_messages; mypy.errors.Errors.simplify_path; time.time
mypy.semanal.SemanticAnalyzer.ad_hoc_error (new function)
  25. newly, here: reads field mypy.types.TypeOfAny.special_form
  26. newly, through what it calls: changes field mypy.errors.ErrorWatcher._has_new_errors [through fail]; changes field mypy.errors.Errors.seen_import_error [through fail]; changes something held by argument self [through fail]; raises builtins.AssertionError [through __init__]
  27. newly calls: mypy.nodes.TempNode.__init__; mypy.semanal.SemanticAnalyzer.fail; mypy.types.AnyType.__init__
mypy.semanal.SemanticAnalyzer.refresh_top_level
  28. newly, here: reads field mypy.options.Options.num_workers [maybe]
  29. newly calls: mypy.semanal.SemanticAnalyzer.ad_hoc_error
  30. no longer calls: mypy.nodes.TempNode.__init__; mypy.semanal.SemanticAnalyzer.fail; mypy.types.AnyType.__init__
mypy.semanal.SemanticAnalyzer.analyze_member_lvalue
  31. newly, here: reads field mypy.nodes.Var.is_inferred [maybe]; reads field mypy.nodes.Var.is_initialized_in_class [maybe]
  32. newly calls: mypy.semanal.SemanticAnalyzer.is_cls_member_ref
mypy.semanal.SemanticAnalyzer.is_cls_member_ref (new function)
  33. newly, here: reads field mypy.nodes.MemberExpr.expr; reads field mypy.nodes.Var.is_cls [maybe]; reads field node [maybe]
mypy.test.testcmdline.parse_args
  34. newly calls: re.search; shlex.split
  35. no longer calls: builtins.str.split; re.match
