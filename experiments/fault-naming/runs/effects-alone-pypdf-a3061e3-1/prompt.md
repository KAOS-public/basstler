You review one change to the Python project pypdf. The folder you are in holds the whole project twice: in `old/` as it was before the change, in `new/` as it is after it. The commit message and the change itself are below. The change has been merged.

Question: which behaviour that worked before does this change break, or alter without saying so?

You also get a list of effects: what the functions this change writes in newly do, or no longer do, compared with before.

How to read it:
- A line without a number names a function. The numbered lines under it are its differences. A function with no numbered line under it has no difference that was found.
- `newly` means only after the change, `no longer` means only before it. `here` means in the function's own code. `[maybe]` means that it is not certain.
- The list was worked out from the code without running it. It can be incomplete, and a line can be wrong. It shows only functions the change writes in, not the code that uses them. It does not say whether a difference is good or bad.

The list:

```
pypdf._reader.PdfReader._read_standard_xref_table__handle_size (new function)
  1. newly, here: raises pypdf.errors.LimitReachedError; reads field getbuffer [maybe]
  2. newly, through what it calls: changes field pypdf._reader.PdfReader.xref [through _rebuild_xref_table]; changes field pypdf.generic._data_structures.ContentStream._data [through _rebuild_xref_table]; changes field pypdf.generic._data_structures.EncodedStreamObject.decoded_self [through _rebuild_xref_table]; changes files [through _rebuild_xref_table]; changes interpreter [through read_object]; changes processes [through _rebuild_xref_table]; changes pypdf._codecs.adobe_glyphs.adobe_glyphs [through _rebuild_xref_table]; changes streams [through read_object]; raises builtins.AssertionError [through read_object]; raises builtins.TypeError [through read_object]; raises builtins.ValueError [thr
  3. newly calls: pypdf._reader.PdfReader._rebuild_xref_table; pypdf._utils.get_stream_size; pypdf._utils.logger_warning; pypdf.generic._data_structures.read_object; typing.cast
pypdf._reader.PdfReader._read_standard_xref_table
  4. newly calls: pypdf._reader.PdfReader._read_standard_xref_table__handle_size
  5. no longer calls: builtins.isinstance; pypdf._reader.PdfReader._rebuild_xref_table
pypdf._utils.get_stream_size (new function)
  6. newly, here: reads field getbuffer [maybe]; reads field nbytes [maybe]
  7. newly calls: builtins.hasattr; typing.cast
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

SEC: Limit size of standard xref table (#4239)

The baseline is the actual file size.

## Change

```diff
diff --git a/pypdf/_reader.py b/pypdf/_reader.py
index c7d2816..ab627df 100644
--- a/pypdf/_reader.py
+++ b/pypdf/_reader.py
@@ -56,6 +56,7 @@ from ._utils import (
     WHITESPACES_AS_BYTES,
     StrByteType,
     StreamType,
+    get_stream_size,
     logger_warning,
     read_non_whitespace,
     read_previous_line,
@@ -1042,6 +1043,22 @@ class PdfReader(PdfDocCommon):
             cache[object_number] = (object_start, generation_number)
         return cache
 
+    def _read_standard_xref_table__handle_size(self, stream: StreamType) -> Optional[int]:
+        size = cast(int, read_object(stream, self))
+        if not isinstance(size, int):
+            logger_warning(
+                "Invalid/Truncated xref table. Rebuilding it.",
+                source=__name__,
+            )
+            self._rebuild_xref_table(stream)
+            stream.read()
+            return None
+        # A valid entry has a size of 20 bytes.
+        size_limit = get_stream_size(stream) // 20
+        if size > size_limit:
+            raise LimitReachedError(f"Declared size {size} exceeds allowed limit of {size_limit}!")
+        return size
+
     def _read_standard_xref_table(self, stream: StreamType) -> None:
         # standard cross-reference table
         ref = stream.read(3)
@@ -1065,14 +1082,8 @@ class PdfReader(PdfDocCommon):
             first_time = False
             read_non_whitespace(stream)
             stream.seek(-1, 1)
-            size = cast(int, read_object(stream, self))
-            if not isinstance(size, int):
-                logger_warning(
-                    "Invalid/Truncated xref table. Rebuilding it.",
-                    source=__name__,
-                )
-                self._rebuild_xref_table(stream)
-                stream.read()
+            size = self._read_standard_xref_table__handle_size(stream)
+            if size is None:
                 return
             read_non_whitespace(stream)
             stream.seek(-1, 1)
diff --git a/pypdf/_utils.py b/pypdf/_utils.py
index 1089a70..8537e5d 100644
--- a/pypdf/_utils.py
+++ b/pypdf/_utils.py
@@ -31,6 +31,7 @@ __author_email__ = "biziqe@mathieu.fenniak.net"
 
 import functools
 import logging
+import os
 import re
 import sys
 import warnings
@@ -45,6 +46,7 @@ from typing import (
     NoReturn,
     Optional,
     Union,
+    cast,
 )
 
 if sys.version_info[:2] >= (3, 10):
@@ -585,6 +587,17 @@ def _human_readable_bytes(bytes: int) -> str:
     return f"{bytes / 10**9:.1f} GB"
 
 
+def get_stream_size(stream: StreamType) -> int:
+    if hasattr(stream, "getbuffer"):
+        return cast(int, stream.getbuffer().nbytes)
+
+    position = stream.tell()
+    stream.seek(0, os.SEEK_END)
+    size = stream.tell()
+    stream.seek(position)
+    return size
+
+
 # The following class has been copied from Django:
 # https://github.com/django/django/blob/adae619426b6f50046b3daaa744db52989c9d6db/django/utils/functional.py#L51-L65
 # It received some modifications to comply with our own coding standards.
diff --git a/tests/test_reader.py b/tests/test_reader.py
index f10dbfc..d1f2c50 100644
--- a/tests/test_reader.py
+++ b/tests/test_reader.py
@@ -2439,7 +2439,9 @@ def test_issue2886(caplog):
     name = "issue2886.pdf"
 
     # Actual: 100_067
+    # Mock stream size, as xref table is broken: Declared size 200597 exceeds allowed limit of 25000!
     with mock.patch("pypdf.generic._base.NumberObject._LENGTH_LIMIT", 200_000), \
+            mock.patch("pypdf._reader.get_stream_size", return_value=5_000_000), \
             pytest.raises(PdfReadError, match=r"Unexpected empty line in Xref table\."):
         _ = PdfReader(BytesIO(get_data_from_url(url=url, name=name)))
 
@@ -2518,6 +2520,19 @@ def test_read_standard_xref_table__entry_invalid_but_object_found(caplog):
     assert "entry 1 in Xref table invalid but object found" in caplog.text
 
 
+def test_read_standard_xref_table__size_limit() -> None:
+    reader = PdfReader(RESOURCE_ROOT / "crazyones.pdf")
+
+    with pytest.raises(expected_exception=LimitReachedError, match=r"^Declared size 13 exceeds allowed limit of 5!$"):
+        reader._read_standard_xref_table(BytesIO(b"ref\n0 13\n" + b"a" * 100))
+
+    with pytest.raises(
+            expected_exception=PdfReadError,
+            match=r"^Invalid Elementary Object starting with b'a' @101: b'aaaaaaaaaaaaaaaaaaaaaaaaaaa'$"
+    ):
+        reader._read_standard_xref_table(BytesIO(b"ref\n0 5\n" + b"a" * 100))
+
+
 @pytest.mark.enable_socket
 def test_root_object_recovery_limit(caplog):
     url = "https://github.com/user-attachments/files/24525509/root_object_recovery_limit.pdf"
diff --git a/tests/test_utils.py b/tests/test_utils.py
index 5fb3530..12fdf34 100644
--- a/tests/test_utils.py
+++ b/tests/test_utils.py
@@ -5,6 +5,7 @@ import re
 import subprocess
 import sys
 from datetime import datetime, timedelta, timezone
+from io import BytesIO, StringIO
 from pathlib import Path
 from typing import Any, Callable
 
@@ -21,6 +22,7 @@ from pypdf._utils import (
     deprecate_with_replacement,
     deprecation_no_replacement,
     format_iso8824_date,
+    get_stream_size,
     logger_error,
     logger_warning,
     mark_location,
@@ -731,3 +733,13 @@ def test_classproperty():
     assert Container().value1 == 42
     assert Container().value2 == 1337
     assert Container().value3 == 2
+
+
+def test_get_stream_size(tmp_path) -> None:
+    assert get_stream_size(BytesIO(b"Hello World!")) == 12
+    assert get_stream_size(StringIO("Hello World!")) == 12
+
+    tmp_file = tmp_path / "file.txt"
+    tmp_file.write_bytes(b"Hello World!")
+    with tmp_file.open(mode="rb") as fd:
+        assert get_stream_size(fd) == 12

```
