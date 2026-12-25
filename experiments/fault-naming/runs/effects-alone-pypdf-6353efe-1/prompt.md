You review one change to the Python project pypdf. The folder you are in holds the whole project twice: in `old/` as it was before the change, in `new/` as it is after it. The commit message and the change itself are below. The change has been merged.

Question: which behaviour that worked before does this change break, or alter without saying so?

You also get a list of effects: what the functions this change writes in newly do, or no longer do, compared with before.

How to read it:
- A line without a number names a function. The numbered lines under it are its differences. A function with no numbered line under it has no difference that was found.
- `newly` means only after the change, `no longer` means only before it. `here` means in the function's own code. `[maybe]` means that it is not certain.
- The list was worked out from the code without running it. It can be incomplete, and a line can be wrong. It shows only functions the change writes in, not the code that uses them. It does not say whether a difference is good or bad.

The list:

```
pypdf._page.PageObject.page_number
  1. no longer calls: builtins.enumerate; pypdf.generic._base.IndirectObject.__eq__
  2. no longer: raises builtins.ValueError or a subclass; reads field indirect_reference; reads field pages; reads field pypdf.generic._base.IndirectObject.generation; reads field pypdf.generic._base.IndirectObject.idnum
pypdf._reader.PdfReader._get_page_number_by_indirect
  3. newly calls: builtins.getattr; pypdf._page._VirtualList.__getitem__; pypdf._page._VirtualList.__len__; pypdf._reader.PdfReader._get_page_number_by_indirect
pypdf._writer.PdfWriter.__init__
  4. newly, here: changes field pypdf._writer.PdfWriter._page_id2num
pypdf._writer.PdfWriter._get_page_number_by_indirect
  5. newly, here: changes field pypdf._writer.PdfWriter._page_id2num; changes something held by argument self [maybe]; raises builtins.IndexError or a subclass [maybe]; reads field pypdf._writer.PdfWriter._page_id2num; reads field pypdf._writer.PdfWriter.flattened_pages
  6. newly calls: pypdf.generic._data_structures.DictionaryObject.setdefault; typing.cast
  7. no longer calls: pypdf._page.PageObject.page_number; pypdf.generic._base.IndirectObject.__init__; pypdf.generic._base.IndirectObject.get_object; pypdf.generic._base.PdfObject.get_object
  8. no longer: reads field pages; reads field pypdf._page.PageObject.indirect_reference; reads field pypdf.generic._base.IndirectObject.generation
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

PI: Look up PageObject.page_number in constant time (#4439)

* PI: Look up PageObject.page_number in constant time

Code that asks for the page number of many pages, such as patching the
named destinations when a page is merged, got slow for long documents.
A single page.page_number call took O(n) time in the worst case and now
takes O(1), plus one O(n) rebuild after the pages changed; asking for
the number of every page went from O(n²) to O(n), n = number of pages.

## Problem

page.page_number compared the indirect references of the pages of the
document, starting with the first page, until it found its own. A call
for the page at position k took O(k) time, so asking for the number of
every page took O(n²) time. Everything that asks for page_number once
per page or once per destination paid this, for example
NamedReferenceLink.patch_reference().

## Solution

page.page_number now asks the document, which keeps a dictionary from
object number to page number, O(n) memory. PdfReader already had one;
PdfWriter now keeps one as well. As pages can be added, inserted and
removed, an entry is only used after checking that the page at that
position still has that object number. Otherwise the dictionary is
rebuilt, which takes O(n) time once after the pages changed.

## Benchmark

page_number of every page, CPU time in ms, best of 3, Python 3.13:

| Scenario                     |  Pages |      main |   PR | Speedup |
|------------------------------|-------:|----------:|-----:|--------:|
| PdfWriter, blank pages       |  1,000 |     658.9 |  2.0 |    329× |
| PdfWriter, blank pages       | 10,000 |  81,986.1 | 21.6 |  3,796× |
| irbookonlinereading, writer  |    581 |     277.0 |  1.0 |    277× |
| irbookonlinereading, reader  |    581 |     282.2 |  3.5 |     81× |
| GeoTopo-book, writer         |    117 |       9.5 |  0.2 |     48× |
| GeoTopo-book, reader         |    117 |      11.0 |  0.7 |     16× |

Created via:

    import time
    from pypdf import PdfReader, PdfWriter

    def best_of_3(make_pages):
        times = []
        for _ in range(3):
            pages = make_pages()
            start = time.process_time()
            [page.page_number for page in pages]
            times.append(time.process_time() - start)
        return min(times) * 1000  # ms

    def blank_writer(n):
        writer = PdfWriter()
        for _ in range(n):
            writer.add_blank_page(100, 100)
        return list(writer.pages)

    print(best_of_3(lambda: blank_writer(10_000)))
    print(best_of_3(lambda: list(PdfWriter(clone_from="GeoTopo-book.pdf").pages)))
    print(best_of_3(lambda: list(PdfReader("GeoTopo-book.pdf").pages)))

## Behavior

What stays the same:

- page.page_number returns the same values as on main.
- A page that is not in the document still gives None. That lookup
  still takes O(n) time, as it rebuilds the dictionary.

What changed:

- PdfReader.get_page_number() follows reader.remove_page(). On main it
  kept the numbers from before the removal: after removing the first of
  four pages, the remaining pages gave 1, 2, 3 instead of 0, 1, 2, and
  the removed page gave 0 instead of None.
- PdfWriter.get_page_number() gives None for a page of another
  document. On main, a page of another writer gave its page number in
  that writer.

* Annotate the result of _get_page_number_by_indirect() in page_number

IndirectObject.pdf is typed Any, so mypy reported "Returning Any from
function declared to return int | None" for PageObject.page_number.

---------

## Change

```diff
diff --git a/pypdf/_page.py b/pypdf/_page.py
index 6dd6679..9e8de08 100644
--- a/pypdf/_page.py
+++ b/pypdf/_page.py
@@ -1817,13 +1817,10 @@ class PageObject(DictionaryObject):
         """
         if self.indirect_reference is None:
             return None
-        # Compare the indirect references, not the pages themselves: two pages
-        # with identical contents compare equal, so `list.index` would return
-        # the position of the first match for all of them.
-        for number, page in enumerate(self.indirect_reference.pdf.pages):
-            if page.indirect_reference == self.indirect_reference:
-                return number
-        return None
+        page_number: int | None = self.indirect_reference.pdf._get_page_number_by_indirect(
+            self.indirect_reference
+        )
+        return page_number
 
     def _debug_for_extract(self) -> str:  # pragma: no cover
         out = ""
diff --git a/pypdf/_reader.py b/pypdf/_reader.py
index c0761a7..b3a8c8e 100644
--- a/pypdf/_reader.py
+++ b/pypdf/_reader.py
@@ -383,7 +383,14 @@ class PdfReader(PdfDocCommon):
         else:
             idnum = indirect_reference.idnum
         assert self._page_id2num is not None, "hint for mypy"
-        return self._page_id2num.get(idnum, None)
+        number: int | None = self._page_id2num.get(idnum, None)
+        if number is not None and not (
+            number < len(self.pages) and getattr(self.pages[number].indirect_reference, "idnum", None) == idnum
+        ):
+            # The pages changed since the map was built, for example by remove_page().
+            self._page_id2num = None
+            return self._get_page_number_by_indirect(indirect_reference)
+        return number
 
     def _get_object_from_stream(
         self, indirect_reference: IndirectObject
diff --git a/pypdf/_writer.py b/pypdf/_writer.py
index f0db943..e92918a 100644
--- a/pypdf/_writer.py
+++ b/pypdf/_writer.py
@@ -386,6 +386,7 @@ class PdfWriter(PdfDocCommon):
             }
         )
         self.flattened_pages = []
+        self._page_id2num: dict[int, int] = {}
         self._encryption: Encryption | None = None
         self._encrypt_entry: DictionaryObject | None = None
 
@@ -748,10 +749,14 @@ class PdfWriter(PdfDocCommon):
         self, indirect_reference: int | NullObject | IndirectObject | None
     ) -> int | None:
         """
-        Generate _page_id2num.
+        Retrieve the page number from an indirect reference.
+
+        The index of every page is remembered. As pages are added, inserted and
+        removed, an index is only trusted after checking the page at that
+        position; otherwise the index is rebuilt.
 
         Args:
-            indirect_reference:
+            indirect_reference: The indirect reference to locate.
 
         Returns:
             The page number or None
@@ -761,12 +766,36 @@ class PdfWriter(PdfDocCommon):
         if is_null_or_none(indirect_reference):
             return None
         assert indirect_reference is not None, "mypy"
-        if isinstance(indirect_reference, int):
-            indirect_reference = IndirectObject(indirect_reference, 0, self)
-        obj = indirect_reference.get_object()
-        if isinstance(obj, PageObject):
-            return obj.page_number
-        return None
+        if isinstance(indirect_reference, IndirectObject):
+            if indirect_reference.pdf is not self:
+                # A page of another document is not a page of this one.
+                return None
+            idnum = indirect_reference.idnum
+        else:
+            idnum = cast(int, indirect_reference)
+        # A writer starts with an empty page list; only _flatten() sets it to
+        # None, while it rebuilds the list. Every page of a writer is an
+        # indirect object.
+        assert self.flattened_pages is not None, "mypy"
+        pages = self.flattened_pages
+
+        # The remembered number is still right if the page at that position
+        # has this object number.
+        number = self._page_id2num.get(idnum)
+        if (
+            number is not None
+            and number < len(pages)
+            and cast(IndirectObject, pages[number].indirect_reference).idnum == idnum
+        ):
+            return number
+
+        # Pages were added, inserted or removed since the numbers were
+        # remembered, or the object is no page of this writer. A page that
+        # appears twice keeps its first position.
+        self._page_id2num = {}
+        for index, page in enumerate(pages):
+            self._page_id2num.setdefault(cast(IndirectObject, page.indirect_reference).idnum, index)
+        return self._page_id2num.get(idnum)
 
     def add_blank_page(
         self, width: float | None = None, height: float | None = None
diff --git a/tests/test_page.py b/tests/test_page.py
index ea0c036..e38c92c 100644
--- a/tests/test_page.py
+++ b/tests/test_page.py
@@ -343,6 +343,68 @@ def test_page_number_of_identical_pages():
         assert number == page.page_number
 
 
+def test_page_number_follows_inserted_and_removed_pages():
+    """
+    The page number of every page must stay right when pages are inserted
+    in front of it, removed in front of it, or removed completely
+    (ISO 32000-2:2020, 7.7.3.2, page tree nodes: the order of the leaf
+    nodes defines the page numbers).
+    """
+    writer = PdfWriter()
+    pages = [writer.add_blank_page(width=100 + i, height=200) for i in range(4)]
+    assert [page.page_number for page in pages] == [0, 1, 2, 3]
+
+    writer.insert_blank_page(width=300, height=300, index=0)
+    assert writer.pages[0].page_number == 0
+    assert [page.page_number for page in pages] == [1, 2, 3, 4]
+
+    writer.remove_page(1)  # the first of the original pages
+    assert [page.page_number for page in pages[1:]] == [1, 2, 3]
+    assert pages[0].page_number is None
+    assert writer.get_page_number(pages[2]) == 2
+
+    last = writer.add_blank_page(width=50, height=50)
+    assert last.page_number == 4
+    assert [page.page_number for page in writer.pages] == [0, 1, 2, 3, 4]
+
+
+def test_page_number_of_a_reader_follows_removed_pages():
+    """After a page of a reader is removed, the pages behind it move up (ISO 32000-2:2020, 7.7.3.2)."""
+    writer = PdfWriter()
+    for i in range(4):
+        writer.add_blank_page(width=100 + i, height=200)
+    output = BytesIO()
+    writer.write(output)
+    reader = PdfReader(output)
+    pages = list(reader.pages)
+    assert [page.page_number for page in pages] == [0, 1, 2, 3]
+
+    reader.remove_page(0)
+    assert [page.page_number for page in pages[1:]] == [0, 1, 2]
+    assert [reader.get_page_number(page) for page in pages[1:]] == [0, 1, 2]
+
+
+def test_page_number_of_a_page_of_another_document():
+    """
+    A page that is not in the page tree of a writer has no page number in it
+    (ISO 32000-2:2020, 7.7.3.2), even if the writer has a page at the same
+    position or with the same object number.
+    """
+    first = PdfWriter()
+    second = PdfWriter()
+    for writer in (first, second):
+        for i in range(4):
+            writer.add_blank_page(width=100 + i, height=200)
+    output = BytesIO()
+    first.write(output)
+    reader = PdfReader(output)
+
+    assert second.get_page_number(first.pages[2]) is None
+    assert second.get_page_number(reader.pages[2]) is None
+    assert first.pages[2].page_number == 2
+    assert second.get_page_number(second.pages[2]) == 2
+
+
 def test_page_number_of_named_destination():
     """A named destination has to resolve to the page it points at."""
     writer = PdfWriter()

```
