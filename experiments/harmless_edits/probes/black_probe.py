"""
Formats fixed sources with black and prints the results.
"""

from __future__ import annotations

import black
from black.comments import contains_pragma_comment, list_comments, make_comment
from black.brackets import get_leaves_inside_matching_brackets
from black.mode import Mode, Preview, TargetVersion

SOURCES = [
    "x = {  'a':1, 'b':2 }  #comment\n",
    "#!shebang\n#:special\n#type: ignore\nx=1 #!not\n",
    "# fmt: off\ncustom = [ 1,2,\n   3]\n# fmt: on\nregular = [ 1,2,\n   3]\n",
    "class A:\n  # fmt: off\n  x   = 1\n  # fmt: on\n  y   = 2\n",
    "if   True : # fmt: skip\n    pass\nx    = 5 # fmt: skip\ny   = 6\n",
    "def f(a,): # fmt: skip\n    return   a\nclass B( A ): # fmt: skip\n    z   =1\n",
    "for  i in  x : pass # fmt: skip\nwhile  1 :\n    a( 1 )\n",
    "result = some_function_name(argument_one, argument_two)[0] + other_function(x, y)"
    ".attribute.method(call) if condition_is_true else default_value_name * 3 ** 2\n",
    "assert some_type_of_boolean_expression, 'followed by a really long string that is'"
    " 'used to explain the assertion error message'\n",
    "x = not a and b or c == d in e is not f | g ^ h & i << j + k * -l ** m\n" * 2,
    "for x in (1,2,3): print( x , end = '' )\nlambda a, b=1, *c, **d: a[b:c, d]\n",
    "try:\n  pass\n# fmt: off\nexcept   E :\n  pass\n# fmt: on\nfinally:\n  z=1\n",
    "del (a, b), (c)\nprint(* args, ** kwargs)\nfor (x, y) in z:\n    return_value(x)\n",
    "foo = ( # pylint: disable=x\n  1 # noqa\n  + 2 # type: ignore\n)\n",
    "a[ # comment\n 1\n]\n# yapf: disable\nq  = 1\n# yapf: enable\n",
    "with  open( 'a' ) as f , open('b') as g : # fmt: skip\n  pass\n",
    "@decorator # fmt: skip\ndef  h ( ) :\n    x = [ # fmt: off\n 1,  2]\n",
    "value = this_is_a_very_long_name.first_method(argument).second_method(argument)"
    ".third_method(argument)\nif x:\n    if aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa and "
    "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb and ccccccccccccccccccccccccc or ddddd:\n"
    "        pass\n",
    "print('hello'); y = 2 # fmt: skip\nz  =  3;  w = 4\n",
    "x = [\n    1, 2,\n    # comment\n\n    3,\n]  \n\n\n\n# end\n\n",
]
MODES = [
    Mode(),
    Mode(line_length=40, magic_trailing_comma=False),
    Mode(preview=True, target_versions={TargetVersion.PY312}),
]
for mode in MODES:
    for source in SOURCES:
        try:
            print(black.format_str(source, mode=mode))
        except Exception as error:
            print(type(error).__name__, str(error)[:200])
for content in (
    "#a",
    "#!a",
    "#:a",
    "#",
    "#type: int",
    "# type: ignore[x]",
    "#\xa0b",
    "a",
):
    print(repr(make_comment(content, mode=Mode())))
for prefix in ("", "  # a\n\n# b\n", "# a\\\n #b", "\n\n#c\r\n"):
    for is_end in (True, False):
        print(list_comments(prefix, is_endmarker=is_end, mode=Mode()))
print(contains_pragma_comment([]), get_leaves_inside_matching_brackets([]))
print(len(list(Preview)))
