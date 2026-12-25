You review one change to the Python project pypdf. The folder you are in holds the whole project twice: in `old/` as it was before the change, in `new/` as it is after it. The commit message and the change itself are below. The change has been merged.

Question: which behaviour that worked before does this change break, or alter without saying so?

You can also run code, with the tool `run`. It runs your own Python script (`code`) or tests of the project (`tests`) against the project before the change (`old`), after it (`new`), or both in turn (`both`). It answers with what was printed and the exit code. There is no network, only the temporary folder can be written to, and each side stops after 60 seconds.

What to do with it:
- Before you answer, try at least three different inputs or situations on both sides.
- Read the change first, then choose them: where the two sides could differ, and where the message announces no difference. An input that only shows the announced change does not help, and neither does one that never reaches the changed code.
- Use what the project's users could really do, and go through its usual entry points where you can, not only through an inner function.
- Put several inputs into one script and run it with `both`: that is one step. Print the result of each input, and catch and print the error of each one, so that one failure does not hide the others.
- If a script fails because of its set-up, that says nothing about the change. Mend it, or try a simpler one. If it still fails after two or three tries, go on by reading, and answer all the same.
- If the two sides differ, check that the message does not announce it and that the old result was right. Then it is a remark. If they do not differ, that holds only for the inputs you tried.
- A fault that you found by reading and could not run counts just as much, if you are sure of it.
- Begin to run early, by step 5 or so, and leave yourself enough steps to answer.
- Do not mention in the first four parts of a remark that you ran something. Put what you ran and what it printed, in short, in `because`.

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
