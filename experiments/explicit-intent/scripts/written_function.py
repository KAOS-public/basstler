"""One asked function out of a file a run wrote, with the imports and helpers it uses."""

import ast


def written_function(code, name):
    """The function, every top-level definition it reaches, and the imports those use; empty if it was not written."""
    try:
        body = ast.parse(code).body
    except SyntaxError:
        return "# this file does not parse\n" + code
    lines, defined, imports = code.splitlines(), {}, []
    for node in body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            defined[node.name] = node
        elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.TypeAlias)):
            for target in ast.walk(node):
                if isinstance(target, ast.Name) and isinstance(target.ctx, ast.Store):
                    defined[target.id] = node
        elif isinstance(node, (ast.Import, ast.ImportFrom, ast.If, ast.Try)):
            imports.append(node)
    if name not in defined:
        return ""
    reached, waiting, used = {}, [name], set()
    while waiting:
        one = waiting.pop()
        if one in reached or one not in defined:
            continue
        reached[one] = defined[one]
        names = {n.id for n in ast.walk(defined[one]) if isinstance(n, ast.Name)}
        names |= {w for n in ast.walk(defined[one]) if isinstance(n, ast.Constant) and isinstance(n.value, str) for w in n.value.split() if w.isidentifier()} & set(defined)
        used |= names
        waiting += names
    first = lambda node: min([node.lineno, *(d.lineno for d in getattr(node, "decorator_list", []))])
    kept = [n for n in imports if not isinstance(n, (ast.Import, ast.ImportFrom)) or any((a.asname or a.name).split(".")[0] in used for a in n.names)]
    nodes = sorted({id(n): n for n in [*kept, *reached.values()]}.values(), key=first)
    return "\n\n".join("\n".join(lines[first(n) - 1 : n.end_lineno]) for n in nodes)
