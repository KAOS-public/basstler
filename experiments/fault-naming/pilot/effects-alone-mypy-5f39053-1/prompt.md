You review one change to the Python project mypy. The folder you are in holds the whole project twice: in `old/` as it was before the change, in `new/` as it is after it. The commit message and the change itself are below. The change has been merged.

Question: which behaviour that worked before does this change break, or alter without saying so?

You also get a list of effects: what the functions this change writes in newly do, or no longer do, compared with before.

How to read it:
- A line without a number names a function. The numbered lines under it are its differences. A function with no numbered line under it has no difference that was found.
- `newly` means only after the change, `no longer` means only before it. `here` means in the function's own code. `[maybe]` means that it is not certain.
- The list was worked out from the code without running it. It can be incomplete, and a line can be wrong. It shows only functions the change writes in, not the code that uses them. It does not say whether a difference is good or bad.

The list:

```
mypyc.ir.rtypes.native_int_bounds (new function)
  1. newly, here: reads field mypyc.ir.rtypes.RPrimitive.is_signed; reads field mypyc.ir.rtypes.RPrimitive.size
mypyc.ir.rtypes.check_native_int_range
  2. newly calls: mypyc.ir.rtypes.native_int_bounds
mypyc.ir.rtypes.wrap_unsigned_native_int
  3. newly, here: raises builtins.IndexError or a subclass [maybe]
  4. newly calls: mypyc.ir.rtypes.native_int_bounds
  5. no longer: reads field size
mypyc.irbuild.for_helpers.ForRange.init
  6. newly calls: mypyc.irbuild.for_helpers.short_int_range_step_may_overflow
mypyc.irbuild.for_helpers.ForRange.gen_step
  7. newly, here: reads field is_signed [maybe]
  8. newly calls: mypyc.ir.rtypes.is_fixed_width_rtype; mypyc.irbuild.for_helpers.ForRange.gen_fixed_width_overflow_check
  9. no longer: reads field mypyc.irbuild.for_helpers.ForRange.end_reg; reads field mypyc.irbuild.for_helpers.ForRange.start_reg
mypyc.irbuild.for_helpers.ForRange.gen_fixed_width_overflow_check (new function)
  10. newly, here: reads field BOOL [maybe]; reads field SGT [maybe]; reads field SLT [maybe]; reads field UGT [maybe]; reads field ULT [maybe]; reads field mypyc.ir.rtypes.RPrimitive.is_signed; reads field mypyc.irbuild.for_helpers.ForGenerator.builder; reads field mypyc.irbuild.for_helpers.ForGenerator.line; reads field mypyc.irbuild.for_helpers.ForGenerator.loop_exit; reads field mypyc.irbuild.for_helpers.ForRange.end_target; reads field mypyc.irbuild.for_helpers.ForRange.step
  11. newly calls: mypyc.ir.rtypes.native_int_bounds; mypyc.irbuild.for_helpers.range_step_may_overflow
mypyc.irbuild.for_helpers.short_int_range_step_may_overflow (new function)
  12. newly calls: mypyc.irbuild.for_helpers.range_step_may_overflow
mypyc.irbuild.for_helpers.range_step_may_overflow (new function)
mypyc.irbuild.ll_builder.LowLevelIRBuilder.check_fixed_width_range
  13. newly calls: mypyc.ir.rtypes.native_int_bounds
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

[mypyc] Fix range() loops with a step that overflows the index (#22501)

A for loop over range(a, b, step) with a literal step other than 1 or -1
could overflow the index near the limits of its type, and keep looping
with a wrapped-around index. For example, with u8 bounds, 
range(250, 255, 2) produced 250, 252, 254, 0, 2, ...

For a native int index, exit the loop before the increment if index + step
wouldn't fit in the type. Such a value would be past the end anyway.
This is a single compare against a constant. It's skipped if the step is 
1 or -1, or if the end is a constant that rules out overflow.

For a short int index, fall back to an int index if the step could overflow
a short int. This happens only for literal bounds near +-2**62 or huge
steps. Also load a step that doesn't fit in a short int as an int
literal. Previously this generated an out-of-range C literal, which either 
broke the build or silently wrapped the step (so the loop could hang).

Alternative to https://github.com/python/mypy/pull/22470. This
generates a bit simpler IR and appears
to be faster on my mac laptop (perf is similar on x86-64 Linux).

## Change

```diff
diff --git a/mypyc/ir/rtypes.py b/mypyc/ir/rtypes.py
index 2764c7ca..cc56c333 100644
--- a/mypyc/ir/rtypes.py
+++ b/mypyc/ir/rtypes.py
@@ -1404,16 +1404,25 @@ PyListObject = RStruct(
 )
 
 
-def check_native_int_range(rtype: RPrimitive, n: int) -> bool:
-    """Is n within the range of a native, fixed-width int type?
+def native_int_bounds(rtype: RPrimitive) -> tuple[int, int]:
+    """Return the smallest and largest values of a native, fixed-width int type.
 
     Assume the type is a fixed-width int type.
     """
     if not rtype.is_signed:
-        return 0 <= n < (1 << (8 * rtype.size))
+        return 0, (1 << (8 * rtype.size)) - 1
     else:
         limit = 1 << (rtype.size * 8 - 1)
-        return -limit <= n < limit
+        return -limit, limit - 1
+
+
+def check_native_int_range(rtype: RPrimitive, n: int) -> bool:
+    """Is n within the range of a native, fixed-width int type?
+
+    Assume the type is a fixed-width int type.
+    """
+    lo, hi = native_int_bounds(rtype)
+    return lo <= n <= hi
 
 
 def wrap_unsigned_native_int(rtype: RType, n: int) -> int:
@@ -1424,7 +1433,8 @@ def wrap_unsigned_native_int(rtype: RType, n: int) -> int:
     Return n unchanged for other types.
     """
     if is_fixed_width_rtype(rtype) and not rtype.is_signed:
-        return n & ((1 << (8 * rtype.size)) - 1)
+        # The largest value of an unsigned type is also a mask of all its bits
+        return n & native_int_bounds(rtype)[1]
     return n
 
 
diff --git a/mypyc/irbuild/for_helpers.py b/mypyc/irbuild/for_helpers.py
index 445a9ee7..e17079ef 100644
--- a/mypyc/irbuild/for_helpers.py
+++ b/mypyc/irbuild/for_helpers.py
@@ -39,11 +39,12 @@ from mypy.nodes import (
 from mypy.patterns import AsPattern, MappingPattern, StarredPattern
 from mypy.traverser import TraverserVisitor
 from mypy.types import LiteralType, TupleType, get_proper_type, get_proper_types
-from mypyc.common import GENERATOR_HELPER_NAME
+from mypyc.common import GENERATOR_HELPER_NAME, MAX_SHORT_INT, MIN_SHORT_INT
 from mypyc.ir.ops import (
     ERR_NEVER,
     BasicBlock,
     Branch,
+    ComparisonOp,
     Integer,
     IntOp,
     LoadAddress,
@@ -59,6 +60,7 @@ from mypyc.ir.ops import (
 )
 from mypyc.ir.rtypes import (
     RInstance,
+    RPrimitive,
     RTuple,
     RType,
     RVec,
@@ -76,6 +78,7 @@ from mypyc.ir.rtypes import (
     is_str_rprimitive,
     is_tagged,
     is_tuple_rprimitive,
+    native_int_bounds,
     object_pointer_rprimitive,
     object_rprimitive,
     short_int_rprimitive,
@@ -1466,7 +1469,11 @@ class ForRange(ForGenerator):
         self.end_reg = end_reg
         self.step = step
         self.end_target = end_reg
-        if is_short_int_rprimitive(start_reg.type) and is_short_int_rprimitive(end_reg.type):
+        if (
+            is_short_int_rprimitive(start_reg.type)
+            and is_short_int_rprimitive(end_reg.type)
+            and not short_int_range_step_may_overflow(end_reg, step)
+        ):
             index_type: RType = short_int_rprimitive
         elif is_fixed_width_rtype(end_reg.type):
             index_type = end_reg.type
@@ -1519,26 +1526,85 @@ class ForRange(ForGenerator):
     def gen_step(self) -> None:
         builder = self.builder
         line = self.line
+        index_type = self.index_reg.type
+        index = builder.read(self.index_reg, line)
 
         # Increment index register. If the range is known to fit in short ints, use
-        # short ints.
-        if is_short_int_rprimitive(self.start_reg.type) and is_short_int_rprimitive(
-            self.end_reg.type
-        ):
+        # short ints (init() has checked that the step can't overflow).
+        if is_short_int_rprimitive(index_type):
             new_val = builder.int_op(
-                short_int_rprimitive,
-                builder.read(self.index_reg, line),
-                Integer(self.step),
-                IntOp.ADD,
-                line,
+                short_int_rprimitive, index, Integer(self.step), IntOp.ADD, line
             )
-
+        elif is_fixed_width_rtype(index_type):
+            self.gen_fixed_width_overflow_check(index, index_type)
+            if self.step < 0 and not index_type.is_signed:
+                # A negative step isn't a valid unsigned value, so subtract its magnitude.
+                # Signed types add the step, since its magnitude may not fit (-128 for i8).
+                new_val = builder.binary_op(index, Integer(-self.step), "-", line)
+            else:
+                new_val = builder.binary_op(index, Integer(self.step), "+", line)
         else:
-            new_val = builder.binary_op(
-                builder.read(self.index_reg, line), Integer(self.step), "+", line
-            )
+            # Tagged int arithmetic can't overflow. The step may not fit in a short int.
+            new_val = builder.binary_op(index, builder.load_int(self.step, line), "+", line)
         builder.assign(self.index_reg, new_val, line)
 
+    def gen_fixed_width_overflow_check(self, index: Value, index_type: RPrimitive) -> None:
+        """Exit the loop if stepping a native int index would overflow.
+
+        If index + step doesn't fit in the index type, it's past the end of the range,
+        so the loop is done. A step of 1 or -1 can't overflow, since index < end (or
+        index > end) holds here.
+        """
+        step = self.step
+        if step in (1, -1):
+            return
+        lo, hi = native_int_bounds(index_type)
+        end = self.end_target
+        # Overflow if index > hi - step (or index < lo - step, if the step is negative)
+        limit = (hi if step > 0 else lo) - step
+        if not lo <= limit <= hi:
+            # The step doesn't fit in the index type. This is reported as an error elsewhere.
+            return
+        if isinstance(end, Integer) and not range_step_may_overflow(
+            end.numeric_value(), step, lo, hi
+        ):
+            return
+        if step > 0:
+            op = ComparisonOp.SGT if index_type.is_signed else ComparisonOp.UGT
+        else:
+            op = ComparisonOp.SLT if index_type.is_signed else ComparisonOp.ULT
+        builder = self.builder
+        line = self.line
+        overflow = builder.add(ComparisonOp(index, Integer(limit, index_type, line), op, line))
+        ok = BasicBlock()
+        builder.add(Branch(overflow, self.loop_exit, ok, Branch.BOOL, rare=True))
+        builder.activate_block(ok)
+
+
+def short_int_range_step_may_overflow(end: Value, step: int) -> bool:
+    """Could index + step overflow a short int in a short_int range loop?
+
+    Apart from literals, short_int values are lengths, counts and similar values, which
+    are far from the short int limits. Assume that the magnitude of a non-literal end
+    value is at most MAX_SHORT_INT // 2. The check is exact for a literal end.
+    """
+    if not MIN_SHORT_INT <= step <= MAX_SHORT_INT:
+        return True
+    if isinstance(end, Integer):
+        end_value = end.numeric_value()
+    else:
+        end_value = MAX_SHORT_INT // 2 if step > 0 else -(MAX_SHORT_INT // 2)
+    return range_step_may_overflow(end_value, step, MIN_SHORT_INT, MAX_SHORT_INT)
+
+
+def range_step_may_overflow(end: int, step: int, lo: int, hi: int) -> bool:
+    """Could index + step fall outside [lo, hi] for an index in range(..., end, step)?
+
+    The step is only taken when index < end (or index > end, if the step is negative).
+    """
+    last = end - 1 if step > 0 else end + 1
+    return not lo <= last + step <= hi
+
 
 class ForInfiniteCounter(ForGenerator):
     """Generate optimized IR for a for loop counting from 0 to infinity."""
diff --git a/mypyc/irbuild/ll_builder.py b/mypyc/irbuild/ll_builder.py
index 5555e38c..7e7e9e6d 100644
--- a/mypyc/irbuild/ll_builder.py
+++ b/mypyc/irbuild/ll_builder.py
@@ -127,6 +127,7 @@ from mypyc.ir.rtypes import (
     is_uint16_rprimitive,
     is_uint32_rprimitive,
     is_uint64_rprimitive,
+    native_int_bounds,
     none_rprimitive,
     object_pointer_rprimitive,
     object_rprimitive,
@@ -699,10 +700,8 @@ class LowLevelIRBuilder:
         """
         in_range, in_range2 = BasicBlock(), BasicBlock()
 
-        size = target_type.size
-        upper_bound = 1 << (size * 8 - 1)
-        if not target_type.is_signed:
-            upper_bound *= 2
+        lower_bound, max_value = native_int_bounds(target_type)
+        upper_bound = max_value + 1
 
         # Check if value < upper_bound
         check_upper = self.add(
@@ -713,10 +712,6 @@ class LowLevelIRBuilder:
         self.activate_block(in_range)
 
         # Check if value >= lower_bound
-        if target_type.is_signed:
-            lower_bound = -upper_bound
-        else:
-            lower_bound = 0
         check_lower = self.add(
             ComparisonOp(src, Integer(lower_bound, src.type), ComparisonOp.SGE, line)
         )
diff --git a/mypyc/test-data/irbuild-i16.test b/mypyc/test-data/irbuild-i16.test
index a03c9df2..df2e3dfb 100644
--- a/mypyc/test-data/irbuild-i16.test
+++ b/mypyc/test-data/irbuild-i16.test
@@ -524,3 +524,58 @@ L4:
     unreachable
 L5:
     return r7
+
+[case testI16ForLoopOverRangeWithStepAndConstantEnd]
+from mypy_extensions import i16
+
+def f(a: i16) -> None:
+    # The largest index is 32764, and 32764 + 3 fits in i16: no overflow check
+    for x in range(a, i16(32765), 3):
+        y = x
+
+def g(a: i16) -> None:
+    # The largest index is 32765, and 32765 + 3 doesn't fit in i16: overflow check
+    for x in range(a, i16(32766), 3):
+        y = x
+[out]
+def f(a):
+    a, r0 :: i16
+    r1 :: bit
+    x, y, r2 :: i16
+L0:
+    r0 = a
+L1:
+    r1 = r0 < 32765 :: signed
+    if r1 goto L2 else goto L4 :: bool
+L2:
+    x = r0
+    y = x
+L3:
+    r2 = r0 + 3
+    r0 = r2
+    goto L1
+L4:
+    return 1
+def g(a):
+    a, r0 :: i16
+    r1 :: bit
+    x, y :: i16
+    r2 :: bit
+    r3 :: i16
+L0:
+    r0 = a
+L1:
+    r1 = r0 < 32766 :: signed
+    if r1 goto L2 else goto L5 :: bool
+L2:
+    x = r0
+    y = x
+L3:
+    r2 = r0 > 32764 :: signed
+    if r2 goto L5 else goto L4 :: bool
+L4:
+    r3 = r0 + 3
+    r0 = r3
+    goto L1
+L5:
+    return 1
diff --git a/mypyc/test-data/irbuild-i64.test b/mypyc/test-data/irbuild-i64.test
index 38c6dd52..821b9765 100644
--- a/mypyc/test-data/irbuild-i64.test
+++ b/mypyc/test-data/irbuild-i64.test
@@ -1778,6 +1778,64 @@ L3:
 L4:
     return 1
 
+[case testI64ForLoopOverRangeWithStep]
+from mypy_extensions import i64
+
+def f(a: i64, b: i64) -> None:
+    for x in range(a, b, 3):
+        y = x
+
+def g(a: i64, b: i64) -> None:
+    for x in range(a, b, -2):
+        y = x
+[out]
+def f(a, b):
+    a, b, r0 :: i64
+    r1 :: bit
+    x, y :: i64
+    r2 :: bit
+    r3 :: i64
+L0:
+    r0 = a
+L1:
+    r1 = r0 < b :: signed
+    if r1 goto L2 else goto L5 :: bool
+L2:
+    x = r0
+    y = x
+L3:
+    r2 = r0 > 9223372036854775804 :: signed
+    if r2 goto L5 else goto L4 :: bool
+L4:
+    r3 = r0 + 3
+    r0 = r3
+    goto L1
+L5:
+    return 1
+def g(a, b):
+    a, b, r0 :: i64
+    r1 :: bit
+    x, y :: i64
+    r2 :: bit
+    r3 :: i64
+L0:
+    r0 = a
+L1:
+    r1 = r0 > b :: signed
+    if r1 goto L2 else goto L5 :: bool
+L2:
+    x = r0
+    y = x
+L3:
+    r2 = r0 < -9223372036854775806 :: signed
+    if r2 goto L5 else goto L4 :: bool
+L4:
+    r3 = r0 + -2
+    r0 = r3
+    goto L1
+L5:
+    return 1
+
 [case testI64MethodDefaultValueOverride]
 from mypy_extensions import i64
 
diff --git a/mypyc/test-data/irbuild-statements.test b/mypyc/test-data/irbuild-statements.test
index b2bef711..4146d1f9 100644
--- a/mypyc/test-data/irbuild-statements.test
+++ b/mypyc/test-data/irbuild-statements.test
@@ -106,6 +106,56 @@ L3:
 L4:
     return 1
 
+[case testForInRangeStepMayOverflowShortInt_64bit]
+def f() -> None:
+    # 2**62 - 3 + 3 doesn't fit in a short int, so this uses a tagged int index
+    for i in range(4611686018427387901, 4611686018427387903, 3):
+        pass
+def g(n: list[int]) -> None:
+    # Still a short int index, since a length can't be close to the limit
+    for i in range(0, len(n), 3):
+        pass
+[out]
+def f():
+    r0 :: int
+    r1 :: bit
+    i, r2 :: int
+L0:
+    r0 = 9223372036854775802
+L1:
+    r1 = int_lt r0, 9223372036854775806
+    if r1 goto L2 else goto L4 :: bool
+L2:
+    i = r0
+L3:
+    r2 = CPyTagged_Add(r0, 6)
+    r0 = r2
+    goto L1
+L4:
+    return 1
+def g(n):
+    n :: list
+    r0 :: native_int
+    r1, r2 :: short_int
+    r3 :: bit
+    i :: int
+    r4 :: short_int
+L0:
+    r0 = var_object_size n
+    r1 = r0 << 1
+    r2 = 0
+L1:
+    r3 = int_lt r2, r1
+    if r3 goto L2 else goto L4 :: bool
+L2:
+    i = r2
+L3:
+    r4 = r2 + 6
+    r2 = r4
+    goto L1
+L4:
+    return 1
+
 [case testForInRangeNativeIndexArg]
 class C:
     def __index__(self) -> int:
diff --git a/mypyc/test-data/irbuild-u8.test b/mypyc/test-data/irbuild-u8.test
index b5133956..6867298c 100644
--- a/mypyc/test-data/irbuild-u8.test
+++ b/mypyc/test-data/irbuild-u8.test
@@ -599,3 +599,83 @@ L4:
     unreachable
 L5:
     return r7
+
+[case testU8ForLoopOverRangeWithStep]
+from mypy_extensions import u8
+
+def f(a: u8, b: u8) -> None:
+    for x in range(a, b, 5):
+        y = x
+
+def g(a: u8, b: u8) -> None:
+    for x in range(a, b, -5):
+        y = x
+
+def h(a: u8, b: u8) -> None:
+    for x in range(a, b, -1):
+        y = x
+[out]
+def f(a, b):
+    a, b, r0 :: u8
+    r1 :: bit
+    x, y :: u8
+    r2 :: bit
+    r3 :: u8
+L0:
+    r0 = a
+L1:
+    r1 = r0 < b :: signed
+    if r1 goto L2 else goto L5 :: bool
+L2:
+    x = r0
+    y = x
+L3:
+    r2 = r0 > 250 :: unsigned
+    if r2 goto L5 else goto L4 :: bool
+L4:
+    r3 = r0 + 5
+    r0 = r3
+    goto L1
+L5:
+    return 1
+def g(a, b):
+    a, b, r0 :: u8
+    r1 :: bit
+    x, y :: u8
+    r2 :: bit
+    r3 :: u8
+L0:
+    r0 = a
+L1:
+    r1 = r0 > b :: signed
+    if r1 goto L2 else goto L5 :: bool
+L2:
+    x = r0
+    y = x
+L3:
+    r2 = r0 < 5 :: unsigned
+    if r2 goto L5 else goto L4 :: bool
+L4:
+    r3 = r0 - 5
+    r0 = r3
+    goto L1
+L5:
+    return 1
+def h(a, b):
+    a, b, r0 :: u8
+    r1 :: bit
+    x, y, r2 :: u8
+L0:
+    r0 = a
+L1:
+    r1 = r0 > b :: signed
+    if r1 goto L2 else goto L4 :: bool
+L2:
+    x = r0
+    y = x
+L3:
+    r2 = r0 - 1
+    r0 = r2
+    goto L1
+L4:
+    return 1
diff --git a/mypyc/test-data/run-loops.test b/mypyc/test-data/run-loops.test
index b8d3e5ce..59a3392b 100644
--- a/mypyc/test-data/run-loops.test
+++ b/mypyc/test-data/run-loops.test
@@ -3,7 +3,7 @@
 [case testForRange]
 from typing import Any
 
-from mypy_extensions import i64
+from mypy_extensions import i64, i16, u8, u64
 from testutil import assertRaises
 
 def count(n: int) -> list[int]:
@@ -46,6 +46,145 @@ def test_range_loop() -> None:
     assert count_double(10, 15) == [10, 12, 14]
     assert count_down_short() == list(range(10, 0, -1))
 
+# The range loops below stop after 10 items, so that a wrapped-around index
+# makes the test fail instead of hang.
+
+def range_up_i64(a: i64, b: i64) -> list[int]:
+    result = []
+    for i in range(a, b, 3):
+        result.append(int(i))
+        if len(result) > 10:
+            break
+    return result
+
+def range_down_i64(a: i64, b: i64) -> list[int]:
+    result = []
+    for i in range(a, b, -3):
+        result.append(int(i))
+        if len(result) > 10:
+            break
+    return result
+
+def range_up_i16(a: i16, b: i16) -> list[int]:
+    result = []
+    for i in range(a, b, 4):
+        result.append(int(i))
+        if len(result) > 10:
+            break
+    return result
+
+def range_down_i16(a: i16, b: i16) -> list[int]:
+    result = []
+    for i in range(a, b, -4):
+        result.append(int(i))
+        if len(result) > 10:
+            break
+    return result
+
+def range_up_u8(a: u8, b: u8) -> list[int]:
+    result = []
+    for i in range(a, b, 5):
+        result.append(int(i))
+        if len(result) > 10:
+            break
+    return result
+
+def range_down_u8(a: u8, b: u8) -> list[int]:
+    result = []
+    for i in range(a, b, -5):
+        result.append(int(i))
+        if len(result) > 10:
+            break
+    return result
+
+def range_down_u64_by_one(a: u64, b: u64) -> list[int]:
+    result = []
+    for i in range(a, b, -1):
+        result.append(int(i))
+    return result
+
+def range_up_i16_constant_end(a: i16) -> list[int]:
+    result = []
+    for i in range(a, i16(32766), 3):
+        result.append(int(i))
+        if len(result) > 10:
+            break
+    return result
+
+def range_up_i16_constant_end_no_check(a: i16) -> list[int]:
+    result = []
+    for i in range(a, i16(32765), 3):
+        result.append(int(i))
+        if len(result) > 10:
+            break
+    return result
+
+def test_range_step_near_native_int_limits() -> None:
+    for d1 in range(8):
+        for d2 in range(4):
+            a, b = 2**63 - 1 - d1, 2**63 - 1 - d2
+            assert range_up_i64(a, b) == list(range(a, b, 3)), (a, b)
+            a, b = -2**63 + d1, -2**63 + d2
+            assert range_down_i64(a, b) == list(range(a, b, -3)), (a, b)
+            a, b = 2**15 - 1 - d1, 2**15 - 1 - d2
+            assert range_up_i16(a, b) == list(range(a, b, 4)), (a, b)
+            a, b = -2**15 + d1, -2**15 + d2
+            assert range_down_i16(a, b) == list(range(a, b, -4)), (a, b)
+    assert range_up_i64(0, 9) == [0, 3, 6]
+    assert range_down_i64(9, 0) == [9, 6, 3]
+    for d1 in range(12):
+        for d2 in range(4):
+            a = 255 - d1
+            b = 255 - d2
+            assert range_up_u8(a, b) == list(range(a, b, 5)), (a, b)
+            assert range_down_u8(d1, d2) == list(range(d1, d2, -5)), (d1, d2)
+    assert range_down_u8(255, 240) == [255, 250, 245]
+    assert range_down_u64_by_one(3, 0) == [3, 2, 1]
+    assert range_down_u64_by_one(2**64 - 1, 2**64 - 3) == [2**64 - 1, 2**64 - 2]
+    for a in range(32755, 32767):
+        assert range_up_i16_constant_end(a) == list(range(a, 32766, 3)), a
+        assert range_up_i16_constant_end_no_check(a) == list(range(a, 32765, 3)), a
+
+def range_up_short_literal() -> list[int]:
+    result = []
+    for i in range(4611686018427387897, 4611686018427387903, 3):  # 2**62 - 7, 2**62 - 1
+        result.append(i)
+        if len(result) > 10:
+            break
+    return result
+
+def range_down_short_literal() -> list[int]:
+    result = []
+    for i in range(-4611686018427387898, -4611686018427387904, -3):  # -2**62 + 6, -2**62
+        result.append(i)
+        if len(result) > 10:
+            break
+    return result
+
+def range_huge_step_literal() -> list[int]:
+    result = []
+    for i in range(-5, 10, 4611686018427387904):  # step 2**62
+        result.append(i)
+        if len(result) > 10:
+            break
+    return result
+
+def range_huge_step(a: int, b: int) -> list[int]:
+    result = []
+    for i in range(a, b, 4611686018427387904):  # step 2**62
+        result.append(i)
+        if len(result) > 10:
+            break
+    return result
+
+def test_range_step_near_short_int_limits() -> None:
+    n = 2**62
+    assert range_up_short_literal() == list(range(n - 7, n - 1, 3))
+    assert range_down_short_literal() == list(range(-n + 6, -n, -3))
+    assert range_huge_step_literal() == [-5]
+    assert range_huge_step(0, 10) == [0]
+    assert range_huge_step(-n, n) == [-n, 0]
+
 def sum_range(x: range) -> int:
     sum = 0
     for i in x:

```
