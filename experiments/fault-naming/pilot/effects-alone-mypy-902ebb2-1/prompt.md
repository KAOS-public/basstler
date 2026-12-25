You review one change to the Python project mypy. The folder you are in holds the whole project twice: in `old/` as it was before the change, in `new/` as it is after it. The commit message and the change itself are below. The change has been merged.

Question: which behaviour that worked before does this change break, or alter without saying so?

You also get a list of effects: what the functions this change writes in newly do, or no longer do, compared with before.

How to read it:
- A line without a number names a function. The numbered lines under it are its differences. A function with no numbered line under it has no difference that was found.
- `newly` means only after the change, `no longer` means only before it. `here` means in the function's own code. `[maybe]` means that it is not certain.
- The list was worked out from the code without running it. It can be incomplete, and a line can be wrong. It shows only functions the change writes in, not the code that uses them. It does not say whether a difference is good or bad.

The list:

```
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

Use both sides of type context for generic type inference (part 1) (#22286)

Ref https://github.com/python/mypy/issues/22063

Fixes https://github.com/python/mypy/issues/4150
Fixes https://github.com/python/mypy/issues/5311
Fixes https://github.com/python/mypy/issues/5874
Fixes https://github.com/python/mypy/issues/5971
Fixes https://github.com/python/mypy/issues/8861
Fixes https://github.com/python/mypy/issues/10105
Fixes https://github.com/python/mypy/issues/12760
Fixes https://github.com/python/mypy/issues/15087
Fixes https://github.com/python/mypy/issues/15462
Fixes https://github.com/python/mypy/issues/15569
Fixes https://github.com/python/mypy/issues/16310
Fixes https://github.com/python/mypy/issues/16376
Fixes https://github.com/python/mypy/issues/16953
Fixes https://github.com/python/mypy/issues/17025
Fixes https://github.com/python/mypy/issues/17694
Fixes https://github.com/python/mypy/issues/18233
Fixes https://github.com/python/mypy/issues/18236
Fixes https://github.com/python/mypy/issues/18267
Fixes https://github.com/python/mypy/issues/18427
Fixes https://github.com/python/mypy/issues/18689
Fixes https://github.com/python/mypy/issues/19259
Fixes https://github.com/python/mypy/issues/19304
Fixes https://github.com/python/mypy/issues/20219
Fixes https://github.com/python/mypy/issues/20648
Fixes https://github.com/python/mypy/issues/21532
Fixes https://github.com/python/mypy/issues/21796
Fixes https://github.com/python/mypy/issues/21809

I think this is the right thing to do, even though this unfortunately
(but unsurprisingly) causes some visible slow-down (because we infer
2-3x more constraints):

```
master                    4.013s (0.0%)  | stdev 0.011s 
new-inference             4.081s (+1.7%) | stdev 0.005s
```
I add couple micro-optimizations in relevant code paths to minimize the
impact.

The implementation is generally straightforward: use both sides buy
default, and only fall back to outer context if there are problems (to
give consistent type errors). My plan is to split the change into few
smaller things:
1. Basic implementation of the idea (this PR).
2. Targeted improvements of meet/join (as needed).
3. Targeted improvements to the solver such us meet sorting and/or
priming.
4. Update the second pass of argument inference in the same manner.
5. Remove (most of) existing special-casing (depends on step 4).
6. Fix false-negative bug due to `Any` leaking from partial context.
This is present on master and quite benign, but may happen more often
with the new logic.
7. Implement some targeted performance optimizations (like removing
`pre_validate_solutions` hack, and making protocol checks faster).

## Change

```diff
diff --git a/mypy/checkexpr.py b/mypy/checkexpr.py
index 2ed757ee..b871ad55 100644
--- a/mypy/checkexpr.py
+++ b/mypy/checkexpr.py
@@ -19,6 +19,7 @@ from mypy.checker_shared import ExpressionCheckerSharedApi
 from mypy.checkmember import analyze_member_access, has_operator
 from mypy.checkstrformat import StringFormatterChecker
 from mypy.constant_fold import constant_fold_expr
+from mypy.constraints import Constraint
 from mypy.erasetype import erase_type, remove_instance_last_known_values, replace_meta_vars
 from mypy.errors import ErrorInfo, ErrorWatcher, report_internal_error
 from mypy.expandtype import (
@@ -1792,8 +1793,18 @@ class ExpressionChecker(ExpressionVisitor[Type], ExpressionCheckerSharedApi):
                     callee = freshen_function_type_vars(callee)
                 self.freshen_cache[(context, original_callee)] = callee
 
+        initial_callee = callee
+        initial_formal_to_actual = None
+        constraints: list[Constraint] = []
         if callee.is_generic():
-            callee = self.infer_function_type_arguments_using_context(callee, context)
+            initial_formal_to_actual = map_actuals_to_formals(
+                arg_kinds,
+                arg_names,
+                callee.arg_kinds,
+                callee.arg_names,
+                lambda i: self.accept(args[i]),
+            )
+            callee, constraints = self.infer_function_type_arguments_using_context(callee, context)
 
         formal_to_actual = map_actuals_to_formals(
             arg_kinds,
@@ -1825,12 +1836,22 @@ class ExpressionChecker(ExpressionVisitor[Type], ExpressionCheckerSharedApi):
                     )
                     callee = callee.copy_modified(arg_types=[new_arg_type])
 
-        if callee.is_generic():
+        if initial_callee.is_generic():
             need_refresh = any(
-                isinstance(v, (ParamSpecType, TypeVarTupleType)) for v in callee.variables
+                isinstance(v, (ParamSpecType, TypeVarTupleType)) for v in initial_callee.variables
             )
+            assert initial_formal_to_actual is not None
             callee = self.infer_function_type_arguments(
-                callee, args, arg_kinds, arg_names, formal_to_actual, need_refresh, context
+                callee,
+                initial_callee,
+                constraints,
+                args,
+                arg_kinds,
+                arg_names,
+                formal_to_actual,
+                initial_formal_to_actual,
+                need_refresh,
+                context,
             )
             if need_refresh:
                 # Argument kinds etc. may have changed due to
@@ -2113,7 +2134,7 @@ class ExpressionChecker(ExpressionVisitor[Type], ExpressionCheckerSharedApi):
 
     def infer_function_type_arguments_using_context(
         self, callable: CallableType, error_context: Context
-    ) -> CallableType:
+    ) -> tuple[CallableType, list[Constraint]]:
         """Unify callable return type to type context to infer type vars.
 
         For example, if the return type is set[t] where 't' is a type variable
@@ -2122,7 +2143,7 @@ class ExpressionChecker(ExpressionVisitor[Type], ExpressionCheckerSharedApi):
         """
         ctx = self.type_context[-1]
         if not ctx:
-            return callable
+            return callable, []
         # The return type may have references to type metavariables that
         # we are inferring right now. We must consider them as indeterminate
         # and they are not potential results; thus we replace them with the
@@ -2179,8 +2200,8 @@ class ExpressionChecker(ExpressionVisitor[Type], ExpressionCheckerSharedApi):
             # TODO: we may want to add similar exception if all arguments are lambdas, since
             # in this case external context is almost everything we have.
             if not is_generic_instance(ctx) and not is_literal_type_like(ctx):
-                return callable.copy_modified()
-        args = infer_type_arguments(
+                return callable.copy_modified(), []
+        args, constraints = infer_type_arguments(
             callable.variables, ret_type, erased_ctx, skip_unsatisfied=True
         )
         # Only substitute non-Uninhabited and non-erased types.
@@ -2192,23 +2213,28 @@ class ExpressionChecker(ExpressionVisitor[Type], ExpressionCheckerSharedApi):
                 new_args.append(arg)
         # Don't show errors after we have only used the outer context for inference.
         # We will use argument context to infer more variables.
-        return self.apply_generic_arguments(
-            callable, new_args, error_context, skip_unsatisfied=True
+        return (
+            self.apply_generic_arguments(callable, new_args, error_context, skip_unsatisfied=True),
+            constraints,
         )
 
     def infer_function_type_arguments(
         self,
         callee_type: CallableType,
+        initial_callee_type: CallableType,
+        ret_constraints: list[Constraint],
         args: list[Expression],
         arg_kinds: list[ArgKind],
         arg_names: Sequence[str | None] | None,
         formal_to_actual: list[list[int]],
+        initial_formal_to_actual: list[list[int]],
         need_refresh: bool,
         context: Context,
     ) -> CallableType:
         """Infer the type arguments for a generic callee type.
 
-        Infer based on the types of arguments.
+        Infer based on the types of arguments. The `initial_callee_type` is callee
+        type before applying arguments inferred from return type context.
 
         Return a derived callable type that has the arguments applied.
         """
@@ -2233,6 +2259,44 @@ class ExpressionChecker(ExpressionVisitor[Type], ExpressionCheckerSharedApi):
                 else:
                     pass1_args.append(arg)
 
+            # First, try inferring callee type using both argument type and return
+            # constraints. Do not do this if special_sig is set or for type objects,
+            # those are special-cased elsewhere.
+            if (
+                initial_callee_type != callee_type
+                and initial_callee_type.special_sig is None
+                and not initial_callee_type.is_type_obj()
+                # This is not very principled, but also prefer outer context for
+                # recursive types (because values can never be recursive).
+                and not type_state.infer_unions
+            ):
+                inferred_args, _ = infer_function_type_arguments(
+                    initial_callee_type,
+                    pass1_args,
+                    arg_kinds,
+                    arg_names,
+                    initial_formal_to_actual,
+                    context=self.argument_infer_context(),
+                    strict=self.chk.in_checked_function(),
+                    extra_constraints=ret_constraints,
+                )
+                # Only use two-side inference if it is fully successful,
+                # otherwise, fallback to return type context as a tiebreaker.
+                if not any(
+                    a is None
+                    or isinstance(get_proper_type(a), UninhabitedType)
+                    or has_erased_component(a)
+                    or set(get_type_vars(a)) & set(callee_type.variables)
+                    for a in inferred_args
+                ):
+                    return self.apply_inferred_arguments(
+                        initial_callee_type, inferred_args, context
+                    )
+
+            if not callee_type.is_generic():
+                # Fast path: return context inferred all type arguments.
+                return callee_type
+
             inferred_args, _ = infer_function_type_arguments(
                 callee_type,
                 pass1_args,
@@ -6281,7 +6345,12 @@ class ExpressionChecker(ExpressionVisitor[Type], ExpressionCheckerSharedApi):
             # context, and use enclosing one, see infer_lambda_type_using_context().
             # TODO: consider using cache for more expression kinds.
             elif (
-                isinstance(node, (CallExpr, ListExpr, TupleExpr, DictExpr, OpExpr, MemberExpr))
+                (
+                    isinstance(node, (CallExpr, ListExpr, TupleExpr, DictExpr, OpExpr))
+                    # Only cache non-static access, it may be slow, and may freshen type vars.
+                    or isinstance(node, MemberExpr)
+                    and node.node is None
+                )
                 and not (self.in_lambda_expr or self.chk.current_node_deferred)
                 and not self.chk.options.disable_expression_cache
             ):
diff --git a/mypy/constraints.py b/mypy/constraints.py
index e54983c9..aa095316 100644
--- a/mypy/constraints.py
+++ b/mypy/constraints.py
@@ -311,7 +311,13 @@ def infer_constraints(
         for (t, a) in reversed(type_state.inferring)
     ):
         return []
-    if has_recursive_types(template) or isinstance(get_proper_type(template), Instance):
+    # This guard matches the one we use for subtyping, it is slightly more risky,
+    # but it is much faster than has_recursive_types().
+    if (
+        isinstance(template, TypeAliasType)
+        and template.is_recursive
+        or isinstance(get_proper_type(template), Instance)
+    ):
         # This case requires special care because it may cause infinite recursion.
         # Note that we include Instances because the may be recursive as str(Sequence[str]).
         if not has_type_vars(template):
@@ -529,6 +535,8 @@ def handle_recursive_union(template: UnionType, actual: Type, direction: int) ->
     # the union in two parts, and try inferring sequentially.
     non_type_var_items = [t for t in template.items if not isinstance(t, TypeVarType)]
     type_var_items = [t for t in template.items if isinstance(t, TypeVarType)]
+    if not type_var_items or not non_type_var_items:
+        return []
     return infer_constraints(
         UnionType.make_union(non_type_var_items), actual, direction
     ) or infer_constraints(UnionType.make_union(type_var_items), actual, direction)
diff --git a/mypy/infer.py b/mypy/infer.py
index 2c155ee2..d514900e 100644
--- a/mypy/infer.py
+++ b/mypy/infer.py
@@ -8,6 +8,7 @@ from typing import Final
 from mypy.constraints import (
     SUBTYPE_OF,
     SUPERTYPE_OF,
+    Constraint,
     infer_constraints,
     infer_constraints_for_callable,
 )
@@ -40,6 +41,7 @@ def infer_function_type_arguments(
     context: ArgumentInferContext,
     strict: bool = True,
     allow_polymorphic: bool = False,
+    extra_constraints: list[Constraint] | None = None,
 ) -> tuple[list[Type | None], list[TypeVarLikeType]]:
     """Infer the type arguments of a generic function.
 
@@ -58,6 +60,8 @@ def infer_function_type_arguments(
     constraints = infer_constraints_for_callable(
         callee_type, arg_types, arg_kinds, arg_names, formal_to_actual, context
     )
+    if extra_constraints:
+        constraints += extra_constraints
 
     # Solve constraints.
     type_vars = callee_type.variables
@@ -71,10 +75,11 @@ def infer_type_arguments(
     is_supertype: bool = False,
     skip_unsatisfied: bool = False,
     erase_types: bool = True,
-) -> list[Type | None]:
+) -> tuple[list[Type | None], list[Constraint]]:
     # Like infer_function_type_arguments, but only match a single type
     # against a generic type.
     constraints = infer_constraints(
         template, actual, SUPERTYPE_OF if is_supertype else SUBTYPE_OF, erase_types=erase_types
     )
-    return solve_constraints(type_vars, constraints, skip_unsatisfied=skip_unsatisfied)[0]
+    solutions, _ = solve_constraints(type_vars, constraints, skip_unsatisfied=skip_unsatisfied)
+    return solutions, constraints
diff --git a/mypy/join.py b/mypy/join.py
index 824dab59..dccefe8a 100644
--- a/mypy/join.py
+++ b/mypy/join.py
@@ -829,8 +829,11 @@ def join_similar_callables(t: CallableType, s: CallableType) -> CallableType:
     # The result should always use 'function' as a fallback if either operands are using it.
     if t.fallback.type.fullname == "builtins.function":
         fallback = t.fallback
-    else:
+    elif s.fallback.type.fullname == "builtins.function":
         fallback = s.fallback
+    else:
+        fallback = InstanceJoiner().join_instances(t.fallback, s.fallback)
+        assert isinstance(fallback, Instance)
     instance_type = None
     if t.instance_type is not None and s.instance_type is not None:
         instance_type = join_types(t.instance_type, s.instance_type)
@@ -888,8 +891,11 @@ def combine_similar_callables(t: CallableType, s: CallableType) -> CallableType:
     # The result should always use 'function' as a fallback if either operands are using it.
     if t.fallback.type.fullname == "builtins.function":
         fallback = t.fallback
-    else:
+    elif s.fallback.type.fullname == "builtins.function":
         fallback = s.fallback
+    else:
+        fallback = InstanceJoiner().join_instances(t.fallback, s.fallback)
+        assert isinstance(fallback, Instance)
     instance_type = None
     if t.instance_type is not None and s.instance_type is not None:
         instance_type = join_types(t.instance_type, s.instance_type)
diff --git a/mypy/messages.py b/mypy/messages.py
index 83af3608..1ef5dea6 100644
--- a/mypy/messages.py
+++ b/mypy/messages.py
@@ -3136,7 +3136,7 @@ def pretty_callable(tp: CallableType, options: Options, skip_self: bool = False)
         # TODO: avoid different logic for incremental runs.
         first_arg = get_first_arg(tp)
 
-    if tp.is_type_obj():
+    if tp.is_type_obj() or not tp.is_bound:
         skip_self = True
     if first_arg and not skip_self:
         if s:
diff --git a/mypy/typeops.py b/mypy/typeops.py
index 9046be74..8c53d250 100644
--- a/mypy/typeops.py
+++ b/mypy/typeops.py
@@ -561,7 +561,7 @@ def bind_self_inner(
             return type_state.bind_self_cache[cache_key]
 
         # Solve for these type arguments using the actual class or instance type.
-        typeargs = infer_type_arguments(
+        typeargs, _ = infer_type_arguments(
             self_vars, self_param_type, original_type, is_supertype=True, erase_types=False
         )
         if (
@@ -570,7 +570,7 @@ def bind_self_inner(
             and isinstance(original_type, (Instance, TypeVarType, TupleType))
         ):
             # In case we call a classmethod through an instance x, fallback to type(x).
-            typeargs = infer_type_arguments(
+            typeargs, _ = infer_type_arguments(
                 self_vars,
                 self_param_type,
                 TypeType(original_type),
diff --git a/test-data/unit/check-functions.test b/test-data/unit/check-functions.test
index 445b5ce2..2124d705 100644
--- a/test-data/unit/check-functions.test
+++ b/test-data/unit/check-functions.test
@@ -3957,3 +3957,25 @@ Ex = TypeVar("Ex", covariant=True)
 
 def takes_lambda(func: Callable[[Ex], Any]) -> None:
     pass
+
+[case testTypeObjectJoinWithOverloadsCorrectFallback]
+from typing import Iterable, overload
+
+class M(type): ...
+class A(metaclass=M): ...
+class B: ...
+class C(metaclass=M):
+    @overload
+    def __init__(self, x: int) -> None: ...
+    @overload
+    def __init__(self, x: str) -> None: ...
+    def __init__(self, x):
+        pass
+
+def f(x: Iterable[object]) -> None: ...
+f([A, B, C])
+f([B, A, C])
+f([B, C, A])
+f([A, C, B])
+f([C, A, B])
+f([C, B, A])
diff --git a/test-data/unit/check-inference-context.test b/test-data/unit/check-inference-context.test
index dbbee77b..53705ee4 100644
--- a/test-data/unit/check-inference-context.test
+++ b/test-data/unit/check-inference-context.test
@@ -1635,3 +1635,48 @@ def foo(args: Union[Iterable[Union[str, int]], str, int]) -> Iterable[str]:
     )
     return args
 [builtins fixtures/isinstancelist.pyi]
+
+[case testInferenceContextBothSidesInvariant]
+from typing import TypeVar, Generic
+
+T = TypeVar("T")
+
+class B(Generic[T]): ...
+class C(B[int]): ...
+
+def first(xs: list[T]) -> T: ...
+
+b: B[int]
+cs: list[C]
+b = first(cs)  # OK
+reveal_type(b)  # N: Revealed type is "__main__.C"
+
+[case testInferenceContextBothSidesNarrow]
+from typing import TypeVar, Generic
+
+T = TypeVar("T")
+
+class B(Generic[T]): ...
+class C(B[int]): ...
+
+def same(x: T) -> T: ...
+
+b: B[int]
+b = same(C())  # This should narrow
+reveal_type(b)  # N: Revealed type is "__main__.C"
+
+[case testInferenceContextBothSidesJoin]
+from typing import TypeVar, Generic, Callable, Union
+
+T = TypeVar("T")
+
+class A: ...
+class B: ...
+class C: ...
+
+def make(x: T) -> Callable[[T], None]: ...
+
+x: Union[B, C]
+fn: Callable[[Union[A, B]], None]
+fn = make(x)
+reveal_type(fn)  # N: Revealed type is "def (__main__.B | __main__.C | __main__.A)"
diff --git a/test-data/unit/check-parameter-specification.test b/test-data/unit/check-parameter-specification.test
index 2441770b..0e3d5ab4 100644
--- a/test-data/unit/check-parameter-specification.test
+++ b/test-data/unit/check-parameter-specification.test
@@ -2814,6 +2814,20 @@ x: Union[Any, C[[Any, Any]]]
 
 def test(x: int) -> None: ...
 
-x = foo(test)  # E: Argument 1 to "foo" has incompatible type "Callable[[int], None]"; expected "Callable[[Any, Any], None]"
-reveal_type(x)  # N: Revealed type is "__main__.C[[Any, Any]]"
+x = foo(test)
+reveal_type(x)  # N: Revealed type is "__main__.C[Any] | __main__.C[[Any, Any]]"
+[builtins fixtures/paramspec.pyi]
+
+[case testTwoSidedInferenceWithParamSpec]
+from typing import Callable, Generic, TypeVar
+from typing_extensions import ParamSpec
+
+P = ParamSpec("P")
+T = TypeVar("T")
+class C(Generic[P, T]): ...
+
+def thing(func: Callable[P, T], *args: P.args, **kwargs: P.kwargs) -> C[P, T]: ...
+
+def test(x: int = 0) -> None: ...
+f: C[[], None] = thing(test)
 [builtins fixtures/paramspec.pyi]
diff --git a/test-data/unit/check-python313.test b/test-data/unit/check-python313.test
index d52cb575..7af7a55e 100644
--- a/test-data/unit/check-python313.test
+++ b/test-data/unit/check-python313.test
@@ -480,3 +480,26 @@ reveal_type(x)  # N: Revealed type is "builtins.list[tuple[()]]"
 reveal_type(y)  # N: Revealed type is "builtins.list[tuple[()]]"
 reveal_type(z)  # N: Revealed type is "builtins.list[tuple[()]]"
 [builtins fixtures/tuple.pyi]
+
+[case testInferenceContextBothSidesSlack]
+from typing import Never
+
+class Vec[T]:  # invariant in T
+    def _items(self) -> list[T]: ...
+    def _append(self, item: T) -> None: ...
+
+def concat_vecs[T1, T2, T_slack=Never](
+    left: Vec[T1],
+    right: Vec[T2],
+) -> Vec[T1 | T2 | T_slack]:
+    return Vec()
+
+class A: ...
+class B: ...
+class C: ...
+
+def test_vec_concat(left: Vec[A], right: Vec[B]) -> None:
+    reveal_type(concat_vecs(left, right))  # N: Revealed type is "__main__.Vec[__main__.A | __main__.B]"
+    _0: Vec[A | B]     = concat_vecs(left, right)  # OK
+    _1: Vec[A | B | C] = concat_vecs(left, right)  # OK
+    _2: Vec[object]    = concat_vecs(left, right)  # OK
diff --git a/test-data/unit/check-recursive-types.test b/test-data/unit/check-recursive-types.test
index 5d81e76b..81d1b5da 100644
--- a/test-data/unit/check-recursive-types.test
+++ b/test-data/unit/check-recursive-types.test
@@ -15,6 +15,15 @@ class Bad: ...
 x = ["foo", {"bar": [Bad()]}]  # E: List item 0 has incompatible type "Bad"; expected "str | list[JSON] | dict[str, JSON]"
 [builtins fixtures/isinstancelist.pyi]
 
+[case testRecursiveAliasNestedWithAny]
+from typing import Any, Dict, List, Union
+
+JSON = Union[str, List[JSON], Dict[str, JSON]]
+
+a: Any
+x: JSON = {"str": [{"bar": a}]}
+[builtins fixtures/isinstancelist.pyi]
+
 [case testRecursiveAliasBasicGenericSubtype]
 from typing import Union, TypeVar, Sequence, List
 
@@ -298,8 +307,8 @@ a = [[b]]  # OK
 b = aa  # E: Incompatible types in assignment (expression has type "Nested[A]", variable has type "B")
 
 def join(a: T, b: T) -> T: ...
-reveal_type(join(a, b))  # N: Revealed type is "typing.Sequence[__main__.A | typing.Sequence[__main__.A | ...]]"
-reveal_type(join(b, a))  # N: Revealed type is "typing.Sequence[__main__.A | typing.Sequence[__main__.A | ...]]"
+reveal_type(join(aa, b))  # N: Revealed type is "typing.Sequence[__main__.A | typing.Sequence[__main__.A | ...]]"
+reveal_type(join(b, aa))  # N: Revealed type is "typing.Sequence[__main__.A | typing.Sequence[__main__.A | ...]]"
 [builtins fixtures/isinstancelist.pyi]
 
 [case testRecursiveAliasWithRecursiveInstanceInference]
diff --git a/test-data/unit/check-typeguard.test b/test-data/unit/check-typeguard.test
index 0c93834f..9d98e64f 100644
--- a/test-data/unit/check-typeguard.test
+++ b/test-data/unit/check-typeguard.test
@@ -897,3 +897,27 @@ def main(x: Union[A, B]) -> None:
     else:
         reveal_type(x)  # N: Revealed type is "__main__.A | __main__.B"
 [builtins fixtures/tuple.pyi]
+
+[case testTypeGuardOnRecursiveType]
+from typing import Callable, TypeVar, Union
+from typing_extensions import TypeGuard
+
+X = TypeVar("X")
+Y = TypeVar("Y")
+
+Foo = Union[list["Foo"], str, int]
+
+def is_str(o: Foo) -> TypeGuard[str]:
+    return isinstance(o, str)
+
+def ensure(guard: Callable[[Foo], TypeGuard[Y]], x: Foo) -> Y:
+    if guard(x):
+        return x
+    raise
+
+def test_ensure_is_str(s: Foo) -> None:
+    reveal_type(s)  # N: Revealed type is "builtins.list[...] | builtins.str | builtins.int"
+    x = ensure(is_str, s)
+    reveal_type(x)  # N: Revealed type is "builtins.str"
+    reveal_type(ensure(is_str, s))  # N: Revealed type is "builtins.str"
+[builtins fixtures/tuple.pyi]
diff --git a/test-data/unit/check-typevar-tuple.test b/test-data/unit/check-typevar-tuple.test
index c298e8e1..0efaad63 100644
--- a/test-data/unit/check-typevar-tuple.test
+++ b/test-data/unit/check-typevar-tuple.test
@@ -3309,3 +3309,18 @@ reveal_type(a[0])  # N: Revealed type is "tuple[builtins.int, builtins.str]"
 reveal_type(a[1])  # N: Revealed type is "tuple[builtins.int, builtins.str]"
 reveal_type(a[2])  # N: Revealed type is "builtins.tuple[Any, ...]"
 [builtins fixtures/tuple.pyi]
+
+[case testTwoSidedInferenceWithTypeVarTuple]
+from typing import Generic, TypeVarTuple, Unpack
+
+Ts = TypeVarTuple("Ts")
+
+class A: ...
+class B: ...
+class C(A, B): ...
+
+def pack(*args: Unpack[Ts]) -> tuple[Unpack[Ts]]: ...
+x: tuple[A, B] = pack(A(), B())
+x = pack(C(), C())
+reveal_type(x)  # N: Revealed type is "tuple[__main__.C, __main__.C]"
+[builtins fixtures/tuple.pyi]
diff --git a/test-data/unit/check-warnings.test b/test-data/unit/check-warnings.test
index a2d201fa..8ab1f398 100644
--- a/test-data/unit/check-warnings.test
+++ b/test-data/unit/check-warnings.test
@@ -260,3 +260,25 @@ def foo(a1: A) -> int:
 class A:
     def __init__(self, x: int) -> None:
         self._x = x
+
+[case testReturnAnyGeneric]
+# flags: --warn-return-any
+from typing import Any, TypeVar
+
+T = TypeVar("T")
+def same(x: T) -> T: ...
+def test() -> list[int]:
+    a: Any
+    return same(a)  # E: Returning Any from function declared to return "list[int]"
+
+[case testRedundantCastGenericReturn]
+# flags: --warn-redundant-casts
+from typing import TypeVar, cast
+
+T = TypeVar("T")
+
+def identity(xs: list[T]) -> list[T]:
+    return xs
+
+def f(xs: list[int]) -> list[int]:
+    return cast(list[int], identity(xs))  # E: Redundant cast to "list[int]"

```
