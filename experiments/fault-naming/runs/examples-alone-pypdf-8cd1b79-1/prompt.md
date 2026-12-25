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

SEC: Make file identifiers non-deterministic (#4366)

Previously, the file identifiers were generated as MD5 hash from the
file content. This has multiple side effects:

  * For large files, this requires calculation overhead.
  * MD5 is regularly flagged as being insecure, while recommended in the
    specification.
  * Templated low entropy PDF files allow retrieving secrets from
    encrypted files based on the identifiers, given one document with
    the same template.

For this reason, switch to a completely random string, as this
"attempt[s] to ensure the uniqueness of file identifiers" as well, while
allowing no insights into the actual document.

This closes #2003 as well, which has been open/stale for a few years,
given no explicit reason for the change. With the above bullet points,
this has changed now.

## Change

```diff
diff --git a/pypdf/_writer.py b/pypdf/_writer.py
index 6847764..af7032d 100644
--- a/pypdf/_writer.py
+++ b/pypdf/_writer.py
@@ -29,8 +29,8 @@
 
 import decimal
 import enum
-import hashlib
 import re
+import secrets
 import struct
 import sys
 from collections.abc import Callable, Iterable, Mapping, Sequence
@@ -137,13 +137,6 @@ class ObjectDeletionFlag(enum.IntFlag):
     IMAGES = XOBJECT_IMAGES | INLINE_IMAGES | DRAWING_IMAGES
 
 
-def _rolling_checksum(stream: BytesIO, blocksize: int = 65536) -> str:
-    hash_object = hashlib.md5(usedforsecurity=False)
-    for block in iter(lambda: stream.read(blocksize), b""):
-        hash_object.update(block)
-    return hash_object.hexdigest()
-
-
 class PdfWriter(PdfDocCommon):
     """
     Write a PDF file out, given pages produced by another class or through
@@ -1258,12 +1251,6 @@ class PdfWriter(PdfDocCommon):
             ):
                 after_page_append(page.get_object())
 
-    def _compute_document_identifier(self) -> ByteStringObject:
-        stream = BytesIO()
-        self._write_pdf_structure(stream)
-        stream.seek(0)
-        return ByteStringObject(_rolling_checksum(stream).encode("utf8"))
-
     def generate_file_identifiers(self) -> None:
         """
         Generate an identifier for the PDF that will be written.
@@ -1278,9 +1265,9 @@ class PdfWriter(PdfDocCommon):
         """
         if self._ID:
             id1 = self._ID[0]
-            id2 = self._compute_document_identifier()
+            id2 = ByteStringObject(secrets.token_bytes(16))
         else:
-            id1 = self._compute_document_identifier()
+            id1 = ByteStringObject(secrets.token_bytes(16))
             id2 = id1
         self._ID = ArrayObject((id1, id2))
 
diff --git a/tests/test_writer.py b/tests/test_writer.py
index 2de3667..2cdcde8 100644
--- a/tests/test_writer.py
+++ b/tests/test_writer.py
@@ -4201,3 +4201,36 @@ def test_find_outline_item__cyclic(name: str) -> None:
 
     with pytest.raises(expected_exception=LimitReachedError, match=r"^Detected cyclic outline hierarchy\.$"):
         writer.find_outline_item("Dummy")
+
+
+def test_generate_file_identifiers__non_deterministic() -> None:
+    writer1 = PdfWriter(clone_from=RESOURCE_ROOT / "crazyones.pdf")
+    writer2 = PdfWriter(clone_from=RESOURCE_ROOT / "crazyones.pdf")
+
+    assert writer1._ID == writer2._ID
+
+    writer1.generate_file_identifiers()
+    writer2.generate_file_identifiers()
+
+    assert writer1._ID[0] == writer2._ID[0]
+    assert writer1._ID[1] != writer2._ID[1]
+
+
+def test_generate_file_identifiers__initially_identical() -> None:
+    writer = PdfWriter()
+    writer.add_blank_page(width=10, height=10)
+
+    writer.generate_file_identifiers()
+    assert writer._ID[0] == writer._ID[1]
+
+
+def test_generate_file_identifiers__update() -> None:
+    writer = PdfWriter()
+    writer.add_blank_page(width=10, height=10)
+
+    writer.generate_file_identifiers()
+    id_permanent, id_changing = writer._ID[:2]
+
+    writer.generate_file_identifiers()
+    assert writer._ID[0] == id_permanent
+    assert writer._ID[1] != id_changing

```
