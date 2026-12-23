"""
Calls the styles of rich with fixed arguments and prints what comes back.
"""

from __future__ import annotations

from rich.color import Color, ColorSystem
from rich.style import Style, StyleStack

styles = [
    Style.parse(text)
    for text in (
        "bold red on blue",
        "not italic underline2 link https://example.org",
        "none",
        "dim #ff8800 on default",
        "reverse blink overline strike",
        "bold not dim green",
    )
]
styles += [
    Style(color="red", bgcolor="white", bold=True, link="a", meta={"k": 1}),
    Style.null(),
    Style.from_color(Color.parse("cyan"), Color.parse("black")),
    Style.from_color(Color.parse("cyan")),
    Style.from_meta({"x": 2}),
    Style.on({"y": 3}, click="go"),
    Style(italic=False),
]
for style in styles:
    print(
        style,
        repr(style),
        bool(style),
        style.color,
        style.bgcolor,
        style.meta,
        style.transparent_background,
        style.background_style,
        style.without_color,
        style.link,
    )
    print(style.get_html_style())
    plain = style.update_link(None)
    print(plain, plain.link, style.copy() == style, style.update_link("z").link)
    print(style.clear_meta_and_links())
    for system in (ColorSystem.TRUECOLOR, ColorSystem.STANDARD, None):
        print(repr(plain.render("text", color_system=system)))
        print(repr(plain.render("text", color_system=system, legacy_windows=True)))
    print(repr(plain.render("")))
for left in styles:
    print([str(left + right) for right in styles], left + None)
    print([left == right for right in styles], [left != right for right in styles])
print(Style.combine(styles[:3]), Style.chain(*styles[2:5]), Style.pick_first(None, "a"))
print(Style.normalize("BOLD   red"), Style.normalize("no such style"))
for wrong in ("on", "not nothing", "link", "bold nosuchcolor", "red on nosuch"):
    try:
        print(Style.parse(wrong))
    except Exception as error:
        print(type(error).__name__, error)
try:
    Style.pick_first(None)
except Exception as error:
    print(type(error).__name__, error)
stack = StyleStack(styles[0])
stack.push(styles[1])
print(stack.current, repr(stack), stack.pop(), stack.current)
