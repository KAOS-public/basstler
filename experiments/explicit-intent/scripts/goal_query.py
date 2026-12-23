"""Turn a goal into the program's question without a model: its words, the types at hand and the type wanted."""

import ast


def question_of(goal):
    tree = ast.parse(goal["signature"].rstrip().removesuffix("...").rstrip() + ("\n    pass" if goal["signature"].rstrip().endswith((":", "...")) else ": pass"))
    function = tree.body[0]
    arguments = [*function.args.posonlyargs, *function.args.args, *function.args.kwonlyargs]
    have = [ast.unparse(a.annotation) for a in arguments if a.annotation]
    text = " ".join([goal["goal"], function.name, *(a.arg for a in arguments)])
    return {"text": text, "have": have, "want": [ast.unparse(function.returns)] if function.returns else []}
