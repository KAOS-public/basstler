"""Reading the functions of a commit without importing them."""

import ast
import subprocess


def git(repo, *arguments):
    return subprocess.run(
        ["git", "-C", repo, *arguments], capture_output=True, encoding="utf-8", check=True
    ).stdout


def python_sources(repo, commit, prefixes):
    """Every non-test Python file of a commit, by path, read in one process."""
    paths = [
        p
        for p in git(repo, "ls-tree", "-r", "--name-only", commit).splitlines()
        if p.endswith(".py")
        and any(p.startswith(x) for x in prefixes)
        and "/tests/" not in p
        and "/test_" not in p
        and "_vendor" not in p
    ]
    result = {}
    process = subprocess.Popen(
        ["git", "-C", repo, "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    )
    for path in paths:
        process.stdin.write(f"{commit}:{path}\n".encode())
        process.stdin.flush()
        size = int(process.stdout.readline().split()[2])
        result[path] = process.stdout.read(size + 1)[:-1].decode("utf-8", "replace")
    process.stdin.close()
    return result


def functions(sources):
    """Every function by (path, qualified name), with its node and source."""
    found = {}

    def walk(node, prefix, path, text):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                walk(child, prefix + [child.name], path, text)
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                found[path, ".".join(prefix + [child.name])] = (child, text)
            elif isinstance(child, (ast.If, ast.Try)):
                walk(child, prefix, path, text)

    for path, text in sources.items():
        walk(ast.parse(text), [], path, text)
    return found
