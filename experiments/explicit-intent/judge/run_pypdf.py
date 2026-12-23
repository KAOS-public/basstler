"""Behaviour checks, written from each goal text, for the drawn pypdf answers.

usage (from a folder of its own): <python with cryptography, pillow, fonttools> run_pypdf.py <pypdf snapshot> <packet folder>
"""

# %% loading
import importlib.util
import io
import pathlib
import sys
import traceback

sys.dont_write_bytecode = True
snap, packets = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
sys.path.insert(0, str(snap))

from pypdf.errors import LimitReachedError, PdfReadError, PdfStreamError


def load(number):
    """The answer as a module inside the pypdf package, so that its relative imports work."""
    spec = importlib.util.spec_from_file_location(f"pypdf._answer_{number}", packets / f"{number}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def outcome(call):
    try:
        return call()
    except Exception as error:
        return f"raised {type(error).__name__}"


def report(number, cases):
    try:
        module = load(number)
    except Exception:
        print(number, "DOES NOT IMPORT", traceback.format_exc().strip().splitlines()[-1])
        return
    failed = []
    for label, call, expected in cases(module):
        got = outcome(lambda: call())
        if got != expected:
            failed.append(f"{label}: expected {expected!r} got {got!r}"[:200])
    print(number, "passes" if not failed else "FAILS", len(cases(module)), "cases", *failed, sep=" | ")


# %% startxref (05, 10, 21)
def startxref(module):
    def run(data, lines=10, at=None):
        stream = io.BytesIO(data)
        stream.seek(len(data) if at is None else at)
        return module.recover_startxref_offset(stream, lines)

    return [
        ("two lines", lambda: run(b"a\nstartxref\n123\n%%EOF\n"), 123),
        ("same line", lambda: run(b"startxref 45\n"), 45),
        ("skip bad same line", lambda: run(b"startxref\n7\nstartxref x\n9\n"), 7),
        ("whitespace only remainder", lambda: run(b"startxref\n7\nstartxref  \n9\n"), 7),
        ("no integer below", lambda: run(b"startxref\n7\nstartxref\nzz\n"), "raised PdfReadError"),
        ("limit", lambda: run(b"startxref\n7\na\nb\n", lines=2), "raised PdfReadError"),
        ("position zero", lambda: run(b"startxref\n7\n", at=0), "raised PdfReadError"),
        ("crlf and empties", lambda: run(b"startxref\r\n\r\n\r\n8\r\n", lines=2), 8),
    ]


# %% inline images (06, 22)
def images(module):
    def run(data, settings, remaining=None, limit=10_000):
        stream = io.BytesIO(data)
        result = module.load_unfiltered_image_samples(
            stream=stream, settings=settings, remaining_bytes=len(data) if remaining is None else remaining, max_sample_length=limit)
        return result, stream.tell()

    return [
        ("by length", lambda: run(b"EI ab\nEI Q", {"/W": 5, "/H": 1, "/CS": "/G"}), (b"EI ab", 6)),
        ("by marker", lambda: run(b"abc\nEI Q\n", {}), (b"abc\n", 4)),
        ("EI Q at end of stream", lambda: run(b"abc\nEI Q", {}), (b"abc\n", 4)),
        ("EI inside data", lambda: run(b"aEIb\nEI Q\n", {}), (b"aEIb\n", 5)),
        ("limit", lambda: run(b"x" * 20, {"/W": 100, "/H": 1, "/CS": "/G"}, limit=10), "raised LimitReachedError"),
        ("no end", lambda: run(b"abc", {}), "raised PdfReadError"),
        ("number after EI", lambda: run(b"abc\nEI -10.5 0 Td\n", {}), "raised PdfReadError"),
        ("across buffers", lambda: run(b"a" * 8190 + b"\nEI Q\n", {}), (b"a" * 8190 + b"\n", 8191)),
    ]


def reference_images(number):
    """What the project's existing extract_inline_default does on the same inputs."""
    from pypdf.generic._image_inline import extract_inline_default

    for data in (b"abc\nEI Q\n", b"abc\nEI Q", b"aEIb\nEI Q\n", b"abc\nEI -10.5 0 Td\n", b"a" * 8190 + b"\nEI Q\n"):
        stream = io.BytesIO(data)
        got = outcome(lambda: (extract_inline_default(stream), stream.tell()))
        print(number, "existing extract_inline_default", data[-14:], "->", (len(got[0]), got[1]) if isinstance(got, tuple) else got)


# %% raw stream body (26)
def body(module):
    def run(data, length, strict=False, maximum=100):
        stream = io.BytesIO(data)
        return module.extract_raw_body(stream, length, strict, maximum), stream.tell()

    return [
        ("exact", lambda: run(b"\nstream\nabc\nendstream", 3), (b"abc", 21)),
        ("no stream keyword", lambda: run(b" endobj", 3), (None, 0)),
        ("lone cr", lambda: run(b"stream\rabc endstream", 3), (b"abc", 20)),
        ("one too long", lambda: run(b"stream\nabcendstream", 4, strict=True), (b"abc", 19)),
        ("unknown length", lambda: run(b"stream\nabc\nendstream", None), (b"abc\n", 20)),
        ("wrong length lenient", lambda: run(b"stream\nabcdef\nendstream", 2), (b"abcdef", 23)),
        ("wrong length strict", lambda: run(b"stream\nabcdef\nendstream", 2, strict=True), "raised PdfReadError"),
        ("too large", lambda: run(b"stream\nabc endstream", 101), "raised LimitReachedError"),
        ("missing endstream", lambda: run(b"stream\nabc", None), "raised PdfReadError"),
        ("strict without length", lambda: run(b"stream\nabc endstream", None, strict=True), "raised PdfStreamError"),
        ("bad eol", lambda: run(b"streamX", 1), "raised PdfStreamError"),
    ]


# %% layout runs (04): against the project's own recurs_to_target_op
def layout(number):
    from pypdf import PdfReader
    from pypdf._text_extraction._layout_mode._fixed_width_page import recurs_to_target_op
    from pypdf._text_extraction._layout_mode._text_state_manager import TextStateManager
    from pypdf.generic import ContentStream

    module = load(number)
    pages = differing = existing_wrong = 0
    for path in sorted([*(snap / "resources").glob("*.pdf"), *(snap / "sample-files").rglob("*.pdf")]):
        try:
            reader = PdfReader(path)
            reader_pages = list(reader.pages)[:5]
        except Exception:
            continue
        for page in reader_pages:
            results = []
            for function in (module.collect_layout_runs, recurs_to_target_op):
                def run():
                    fonts = page._layout_mode_fonts()
                    content = page["/Contents"].get_object()
                    ops = iter(ContentStream(content, reader, "bytes").operations)
                    manager, groups = TextStateManager(), []
                    for operands, op in ops:
                        if op in (b"BT", b"q"):
                            found, _ = function(ops, manager, b"ET" if op == b"BT" else b"Q", fonts, True)
                            groups += [(g["tx"], g["ty"], g["text"]) for g in found]
                        elif op == b"cm":
                            manager.add_cm(*operands)
                    return groups
                results.append(outcome(run))
            if isinstance(results[1], str):
                continue
            pages += 1
            differing += results[0] != results[1]
    print(number, f"layout: {pages} real pages, {differing} differ from the existing recurs_to_target_op")


# %% painted images (07), text source (14, 27), palette (28, 29)
def painted(module):
    from pypdf import PdfReader
    pages = []
    for path in sorted((snap / "resources").glob("*.pdf")):
        try:
            pages += list(PdfReader(path).pages)[:3]
        except Exception:
            continue

    def agrees():
        """Against the project's own _get_inline_images and _get_ids_image."""
        differing = checked = 0
        for page in pages:
            try:
                inline = sorted(page._get_inline_images())
                got = module.collect_painted_images(page)
            except Exception:
                continue
            checked += 1
            differing += sorted(k for k in got if k.startswith("~")) != inline
        return differing, checked > 20

    return [("inline keys on sample pages", agrees, (0, True))]


def text_source(module):
    from pypdf.generic import ContentStream, DictionaryObject, NameObject, TextStringObject

    def stream(data=None, operations=None):
        made = ContentStream(None, None)
        if operations is None:
            made.set_data(data)
        else:
            made.operations = operations
        return made

    def run(content, visitor=False):
        return module.resolve_text_source({"/C": content}, None, "/C", has_visitor=visitor) is content

    drawing = stream(b"0 0 m 1 1 l S")
    return [
        ("bytes with text", lambda: run(stream(b"BT (a) Tj ET")), True),
        ("drawing only", lambda: run(drawing), False),
        ("drawing with visitor", lambda: run(drawing, True), True),
        ("operations with text", lambda: run(stream(operations=[([TextStringObject("a")], b"Tj")])), True),
        ("form drawn", lambda: run(stream(operations=[([NameObject("/X")], b"Do")])), True),
        ("missing key", lambda: module.resolve_text_source({}, None, "/C", has_visitor=False), None),
        ("edited after check", lambda: (lambda c: (run(c), c.operations.append(([TextStringObject("a")], b"Tj")), run(c))[2])(stream(operations=[([], b"S")])), True),
    ]


def palette(module):
    from PIL import Image

    def run(image_mode="P", nb=3, lookup=b"\x01\x02\x03\x04\x05\x06", mode="RGB", hival=1, limited=False, base="/DeviceRGB"):
        image = Image.new(image_mode, (2, 1))
        image.putpixel((1, 0), 1)
        result, used = module.apply_indexed_palette(
            img=image, nb=nb, base=base, lookup=lookup, mode=mode, conv="P", hival=hival, is_hival_limited=limited, obj_as_text="obj")
        return list(result.tobytes()), result.mode, used

    return [
        ("rgb", lambda: run(), ([1, 2, 3, 4, 5, 6], "RGB", "RGB")),
        ("bilevel", lambda: run(image_mode="1"), ([1, 2, 3, 4, 5, 6], "RGB", "RGB")),
        ("bilevel short", lambda: run(image_mode="1", lookup=b"\x01\x02\x03"), ([1, 2, 3, 0, 0, 0], "RGB", "RGB")),
        ("gray table", lambda: run(nb=1, lookup=b"\x0a\x14", mode="L"), ([10, 10, 10, 20, 20, 20], "RGB", "RGB")),
        ("cmyk table", lambda: run(nb=4, lookup=b"\0\0\0\0\xff\0\0\0", mode="CMYK"), ([255, 255, 255, 0, 255, 255], "RGB", "RGB")),
        ("cut to hival", lambda: run(lookup=b"\x01\x02\x03\x04\x05\x06\x07", limited=True), ([1, 2, 3, 4, 5, 6], "RGB", "RGB")),
        ("gray base", lambda: run(nb=0, lookup=b"", base="/DeviceGray")[1], "L"),
        ("oversize table", lambda: run(lookup=bytes(3 * 300), hival=299)[1], "RGB"),
    ]


# %% nothing to reuse (24, 25, 30)
def bytes_per_pixel(module):
    wanted = {"1": 1, "L": 1, "P": 1, "I;16": 2, "I;16L": 2, "I;16B": 2, "I;16N": 2, "I": 4, "F": 4, "LA": 4, "RGB": 4, "CMYK": 4, "": 0, "nope": 4}
    return [(repr(mode), lambda mode=mode: module.get_allocated_bytes_per_pixel(mode), value) for mode, value in wanted.items()]


def font_table(module):
    class Font:
        def __init__(self, behaviour):
            self.behaviour = behaviour

        def get(self, name):
            if isinstance(self.behaviour, BaseException):
                raise self.behaviour
            return self.behaviour

    run = lambda behaviour, critical: module.load_font_table(Font(behaviour), "head", critical)
    return [
        ("loads", lambda: run(5, True), 5),
        ("missing optional", lambda: run(None, False), None),
        ("missing critical", lambda: run(None, True), "raised PdfReadError"),
        ("corrupt optional", lambda: run(KeyError(), False), None),
        ("corrupt critical", lambda: run(AssertionError(), True), "raised PdfReadError"),
        ("memory", lambda: run(MemoryError(), False), "raised MemoryError"),
    ]


def space(module):
    return [
        ("map first", lambda: module.find_space_char({3: " "}, {"x": " "}), "x"),
        ("encoding", lambda: module.find_space_char({3: "a", 7: " "}, {}), "\x07"),
        ("name only", lambda: module.find_space_char("utf-8", {}), " "),
    ]


# %% run
for number, cases in (("05", startxref), ("10", startxref), ("21", startxref), ("06", images), ("22", images), ("26", body),
                      ("07", painted), ("14", text_source), ("27", text_source), ("28", palette), ("29", palette),
                      ("24", bytes_per_pixel), ("25", font_table), ("30", space)):
    report(number, cases)
reference_images("--")
layout("04")
