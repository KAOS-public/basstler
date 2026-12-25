You review one change to the Python project narwhals. The folder you are in holds the whole project twice: in `old/` as it was before the change, in `new/` as it is after it. The commit message and the change itself are below. The change has been merged.

Question: which behaviour that worked before does this change break, or alter without saying so?

You also get a list of effects: what the functions this change writes in newly do, or no longer do, compared with before.

How to read it:
- A line without a number names a function. The numbered lines under it are its differences. A function with no numbered line under it has no difference that was found.
- `newly` means only after the change, `no longer` means only before it. `here` means in the function's own code. `[maybe]` means that it is not certain.
- The list was worked out from the code without running it. It can be incomplete, and a line can be wrong. It shows only functions the change writes in, not the code that uses them. It does not say whether a difference is good or bad.

The list:

```
narwhals._arrow.series.ArrowSeries.scatter
  1. newly, here: raises builtins.LookupError or a subclass [maybe]; raises narwhals.exceptions.ShapeError
  2. newly calls: narwhals._arrow.series.ArrowSeries._type; narwhals._arrow.utils.repeat; pyarrow.ChunkedArray.cast
narwhals._pandas_like.series.PandasLikeSeries.scatter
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

fix: support scalar values in `Series.scatter` for `pandas` and `pyarrow` (#4138)

## Change

```diff
diff --git a/src/narwhals/_arrow/series.py b/src/narwhals/_arrow/series.py
index 9f3ec91..889d540 100644
--- a/src/narwhals/_arrow/series.py
+++ b/src/narwhals/_arrow/series.py
@@ -22,6 +22,7 @@ from narwhals._arrow.utils import (
     native_to_narwhals_dtype,
     nulls_like,
     pad_series,
+    repeat,
     sortable,
     zeros,
 )
@@ -476,9 +477,22 @@ class ArrowSeries(EagerSeries["ChunkedArrayAny"]):
         return self._with_native(self.native.slice(start, stop - start))
 
     def scatter(self, indices: Self, values: Self) -> Self:
+        n_values, n_indices = len(values), len(indices)
+        if n_values not in {1, n_indices}:
+            msg = f"Expected object of length {n_indices}, got length: {n_values}"
+            raise ShapeError(msg)
+        target_type = self._type
+        values_native = (
+            values.native.cast(target_type)
+            if values.native.type != target_type
+            else values.native
+        )
+        if n_values == n_indices:
+            sorted_indices = pc.sort_indices(indices.native)
+            replacements = values_native.take(sorted_indices).combine_chunks()
+        else:
+            replacements = repeat(values_native[0], n_indices)
         mask = pc.is_in(arange(start=0, end=len(self), step=1), indices.native)
-        sorted_indices = pc.sort_indices(indices.native)
-        replacements = values.native.take(sorted_indices).combine_chunks()
         return self._with_native(pc.replace_with_mask(self.native, mask, replacements))
 
     def to_list(self) -> list[Any]:
diff --git a/src/narwhals/_pandas_like/series.py b/src/narwhals/_pandas_like/series.py
index adbec63..27e728c 100644
--- a/src/narwhals/_pandas_like/series.py
+++ b/src/narwhals/_pandas_like/series.py
@@ -305,9 +305,11 @@ class PandasLikeSeries(EagerSeries[Any]):
         # to understand why signature differs from `CompliantSeries`
         impl = self._implementation
         native_series, indices_native = self.native, indices.native
-        values_native = set_index(
-            values.native, native_series.index[indices_native], implementation=impl
-        )
+        target_index = native_series.index[indices_native]
+        values_native = values.native
+        if len(values_native) == 1 and len(target_index) > 1:
+            values_native = values_native.repeat(len(target_index))
+        values_native = set_index(values_native, target_index, implementation=impl)
         series = native_series if in_place else native_series.copy(deep=True)
 
         if impl.is_pandas() and in_place and NUMPY_VERSION < (2,):  # pragma: no cover
diff --git a/tests/series_only/scatter_test.py b/tests/series_only/scatter_test.py
index d608f78..1282380 100644
--- a/tests/series_only/scatter_test.py
+++ b/tests/series_only/scatter_test.py
@@ -6,6 +6,7 @@ from typing import TYPE_CHECKING, Any
 import pytest
 
 import narwhals as nw
+from narwhals.exceptions import ShapeError
 from tests.utils import ConstructorEager, assert_equal_data, assert_equal_series
 
 if TYPE_CHECKING:
@@ -68,3 +69,70 @@ def test_scatter_2862(constructor_eager: ConstructorEager) -> None:
     assert_equal_series(s.scatter(1, 999), [1, 999, 3], "a")
     assert_equal_series(s.scatter([0, 2], [999, 888]), [999, 2, 888], "a")
     assert_equal_series(s.scatter([2, 0], [999, 888]), [888, 2, 999], "a")
+
+
+def test_scatter_scalar_broadcast(constructor_eager: ConstructorEager) -> None:
+    s = series(constructor_eager, "a", [1, 2, 3, 4])
+    assert_equal_series(s.scatter([0, 2], 999), [999, 2, 999, 4], "a")
+    assert_equal_series(s.scatter([0, 2], [999]), [999, 2, 999, 4], "a")
+    assert_equal_series(
+        s.scatter([0, 2], series(constructor_eager, "v", [999])), [999, 2, 999, 4], "a"
+    )
+
+
+def test_scatter_broadcast_nested(
+    constructor_eager: ConstructorEager, request: pytest.FixtureRequest
+) -> None:
+    if any(x in str(constructor_eager) for x in ("polars", "pyarrow_table")):
+        reason = (
+            "Neither Polars' scatter nor pyarrow's replace_with_mask support list types."
+        )
+        request.applymarker(pytest.mark.xfail(reason=reason))
+    if "cudf" in str(constructor_eager):
+        reason = "cuDF ListColumn._cast_setitem_value rejects Series values."
+        request.applymarker(pytest.mark.xfail(reason=reason))
+    s = series(constructor_eager, "a", [[1], [2], [3]])
+    assert_equal_series(s.scatter([0, 2], [[9, 9]]), [[9, 9], [2], [9, 9]], "a")
+
+
+def test_scatter_length_mismatch(
+    constructor_eager: ConstructorEager, request: pytest.FixtureRequest
+) -> None:
+    if "polars" in str(constructor_eager):
+        reason = (
+            "Polars silently ignores extra values instead of raising "
+            "(https://github.com/pola-rs/polars/issues/30713)."
+        )
+        request.applymarker(pytest.mark.xfail(reason=reason))
+    s = series(constructor_eager, "a", [1, 2, 3, 4])
+    with pytest.raises(ShapeError, match="Expected object of length 2"):
+        s.scatter([0, 2], [7, 8, 9])
+
+
+def test_scatter_casts_values(constructor_eager: ConstructorEager) -> None:
+    s = series(constructor_eager, "a", [1.0, 2.0, 3.0])
+    assert_equal_series(s.scatter([0, 2], 7), [7.0, 2.0, 7.0], "a")
+    assert_equal_series(s.scatter([0, 2], [7, 8]), [7.0, 2.0, 8.0], "a")
+    s = series(constructor_eager, "a", ["x", "y", "z"])
+    assert_equal_series(s.scatter([0, 2], None), [None, "y", None], "a")
+
+
+@pytest.mark.parametrize(
+    ("indices", "values", "expected"),
+    [
+        ([0, 2], 99, [99, 2, 99, 4]),
+        (0, 99, [99, 2, 3, 4]),
+        ([0, 2], [99, 88], [99, 2, 88, 4]),
+    ],
+    ids=["broadcast", "single", "equal-length"],
+)
+def test_scatter_scalar_narrow_int_pyarrow(
+    indices: int | list[int], values: int | list[int], expected: list[int]
+) -> None:
+    pytest.importorskip("pyarrow")
+    import pyarrow as pa
+
+    s = nw.from_native(pa.chunked_array([[1, 2, 3, 4]], type=pa.int8()), series_only=True)
+    output = s.scatter(indices, values)
+    assert output.dtype == nw.Int8
+    assert_equal_series(output, expected, "")

```
