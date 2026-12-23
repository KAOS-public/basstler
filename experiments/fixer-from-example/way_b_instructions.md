You write an automatic code correction in Python from examples of it.

Below are one or more examples: a Python file before a correction was made by hand, and the
same file after it. Work out what the correction is and write a rule that makes it wherever
else the same repository needs it. You see the examples and nothing else; the repository is
large, and its code will look different from them.

## What the rule must do

- Turned loose on each file *before*, it gives the file *after*: the same syntax tree and
  the same comments. Layout does not matter, nor the order of imports.
- It leaves each file *after* alone.
- It is then run on every Python file of the repository. A place it changes wrongly is
  worse than a place it leaves. Yield a `RefusedNode` with a reason for a place the
  correction is about but that you cannot decide from the code; yield nothing for code the
  correction is not about.

## The form of a rule

A module that subclasses `MatcherRule` and binds an instance to `RULE`:

```python
from __future__ import annotations

from collections.abc import Iterator

import libcst
from libcst import matchers
from libcst.helpers import parse_template_expression

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule


class SomeCorrection(MatcherRule):
    """
    What it corrects.
    """

    def matches_in(self, *, module: PositionedModule) -> Iterator[RewrittenNode | RefusedNode]:
        ...


RULE = SomeCorrection()
```

- `module.module` is the `libcst.Module`. `module.metadata` is a `MetadataWrapper` of that
  same tree: `module.metadata.resolve(QualifiedNameProvider)` gives a mapping from its nodes,
  and `matchers.findall(module.module, matcher, metadata_resolver=module.metadata)` finds
  nodes in it.
- `RewrittenNode(node=..., replacement=..., imports=(...), kind="...")`: `node` is a node of
  that tree, the very object; `replacement` is the new node, built from nodes of the tree or
  parsed; `imports` are the import statements the new code needs, each binding one name, such
  as `"from pathlib import Path"` or `"import os"` - they are added only where the module lacks
  them; `kind` says in a few words which case of the rule this is.
- `RefusedNode(node=..., reason="...")`.
- Never add an import yourself. A place inside another place is found again in a second round,
  so yield both. The rule is run again on its own result until it yields no `RewrittenNode`.
- Only `libcst`, the two `basstler` modules above and the standard library may be imported.

Write it so that a person can review it: short, with names that say what they mean.

Answer with the whole module in one Python code block and nothing else.
