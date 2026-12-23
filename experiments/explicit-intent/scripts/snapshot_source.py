"""The source of one function of a snapshot, by its place `file::name`."""

import ast


def source_in_snapshot(work, project, place):
    file, name = place.split("::")
    source = (work / "snap" / project / file).read_text()
    nodes = [ast.parse(source)]
    for part in name.split("."):
        nodes = [n for node in nodes for n in node.body if getattr(n, "name", None) == part]
    return "\n".join(source.splitlines()[min([nodes[0].lineno, *(d.lineno for d in nodes[0].decorator_list)]) - 1 : nodes[0].end_lineno])
