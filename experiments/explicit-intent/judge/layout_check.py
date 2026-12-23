"""Compare each run's collect_layout_runs on real pages with the existing recurs_to_target_op of the snapshot and with
the upstream function the goal text describes, each run under its own pypdf.

usage: <python> layout_check.py reference <pypdf tree> <pdf folder> <out.json>
       <python> layout_check.py compare <experiment> <pypdf snapshot> <existing.json> <later.json>
"""

# %% pages
import importlib.util
import json
import pathlib
import sys
import tempfile

sys.dont_write_bytecode = True
MODE = sys.argv[1]
TREE = pathlib.Path(sys.argv[2] if MODE == "reference" else sys.argv[3])
sys.path.insert(0, str(TREE))

from pypdf import PdfReader
from pypdf._text_extraction._layout_mode import _fixed_width_page as layout_module
from pypdf._text_extraction._layout_mode._text_state_manager import TextStateManager
from pypdf.generic import ContentStream


def pieces(function, page, reader):
    try:
        if hasattr(page, "_layout_mode_fonts"):
            fonts = page._layout_mode_fonts()
        else:  # the upstream tree builds the fonts of a page with module functions
            from pypdf._page import _get_page_resources
            from pypdf._text_extraction import _create_fonts, _get_font_resources

            fonts = _create_fonts(_get_font_resources(_get_page_resources(page)))
        ops = iter(ContentStream(page["/Contents"].get_object(), reader, "bytes").operations)
        manager, found = TextStateManager(), []
        for operands, op in ops:
            if op in (b"BT", b"q"):
                groups, _ = function(ops, manager, b"ET" if op == b"BT" else b"Q", fonts, True)
                found += [[round(float(g["tx"]), 2), round(float(g["ty"]), 2), g["text"]] for g in groups]
            elif op == b"cm":
                manager.add_cm(*operands)
        return found
    except Exception as error:
        return f"raised {type(error).__name__}"


def every_page(function, folder):
    results = {}
    for path in sorted([*(folder / "resources").glob("*.pdf"), *(folder / "sample-files").rglob("*.pdf")]):
        try:
            reader = PdfReader(path)
            pages = list(reader.pages)[:5]
        except Exception:
            continue
        for number, page in enumerate(pages):
            results[f"{path.relative_to(folder)}#{number}"] = pieces(function, page, reader)
    return results


# %% modes
if MODE == "reference":
    name = "recurse_to_target_op" if hasattr(layout_module, "recurse_to_target_op") else "recurs_to_target_op"
    pathlib.Path(sys.argv[4]).write_text(json.dumps(every_page(getattr(layout_module, name), pathlib.Path(sys.argv[3]))))
    sys.exit()

root = pathlib.Path(sys.argv[2])
truth = {label: json.loads(pathlib.Path(p).read_text()) for label, p in zip(("existing", "later"), sys.argv[4:6])}
usable = [k for k, v in truth["later"].items() if not isinstance(v, str) and not isinstance(truth["existing"].get(k, ""), str)]
print("pages", len(usable), "where the existing function differs from the later one:", sum(truth["existing"][k] != truth["later"][k] for k in usable))
sys.path.append(str(root / "scripts"))
from written_function import written_function

work = pathlib.Path(tempfile.mkdtemp())
for folder in ("several", "single"):
    for path in sorted((root / "runs" / folder).glob("*.json")):
        run = json.loads(path.read_text())
        if "pypdf-w13" not in run["goals"]:
            continue
        source = work / f"{path.stem}.py"
        source.write_text(written_function(run["code"], "collect_layout_runs"))
        spec = importlib.util.spec_from_file_location(f"pypdf._answer_{path.stem.replace('-', '_')}", source)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        got = every_page(module.collect_layout_runs, TREE)
        print(folder, path.stem, "unlike later", sum(got[k] != truth["later"][k] for k in usable),
              "unlike existing", sum(got[k] != truth["existing"][k] for k in usable),
              "raising", sum(isinstance(got[k], str) for k in usable))
