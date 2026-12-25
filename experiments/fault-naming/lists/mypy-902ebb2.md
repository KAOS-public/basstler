mypy.checkexpr.ExpressionChecker.check_callable_call
mypy.checkexpr.ExpressionChecker.infer_function_type_arguments_using_context
mypy.checkexpr.ExpressionChecker.infer_function_type_arguments
  1. newly calls: mypy.checkexpr.has_erased_component
mypy.checkexpr.ExpressionChecker.accept
mypy.constraints.infer_constraints
  2. newly, here: reads field is_recursive [maybe]
mypy.constraints.handle_recursive_union
  3. newly, here: reads field is_recursive [maybe]
mypy.infer.infer_function_type_arguments
mypy.infer.infer_type_arguments
  4. newly, here: reads field is_recursive [maybe]
  5. no longer: raises builtins.LookupError or a subclass
mypy.join.join_similar_callables
  6. newly, here: reads field args [maybe]
  7. newly calls: mypy.join.InstanceJoiner.__init__; mypy.join.InstanceJoiner.join_instances
mypy.join.combine_similar_callables
  8. newly, here: reads field args [maybe]
  9. newly calls: mypy.join.InstanceJoiner.__init__; mypy.join.InstanceJoiner.join_instances
mypy.messages.pretty_callable
  10. newly, here: reads field is_bound [maybe]
mypy.typeops.bind_self_inner
  11. newly, here: reads field is_recursive [maybe]
