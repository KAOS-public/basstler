"""Reads the paragraphs and lists of a text."""

from itertools import groupby

from bullets import BulletList, Numbering, read_item


def split_paragraphs(text):
    """Return the paragraphs and lists of the text, in order.

    A paragraph is the list of its words. Blank lines end both paragraphs and
    lists.
    """
    return [
        block
        for has_words, run in groupby(text.splitlines(), key=has_any_word)
        if has_words
        for block in split_run(run)
    ]


def has_any_word(line):
    return bool(line.split())


def split_run(lines):
    """Return the blocks of neighbouring lines that are not blank.

    The lines before the first item form a paragraph; the items and the lines
    below them form one list.
    """
    paragraph = []
    items = []
    numbering = Numbering()
    words = paragraph  # The words that a line of ordinary text adds to.
    for line in lines:
        item = read_item(line)
        if item:
            items.append(numbering.number(item))
            words = item.words
        else:
            words.extend(line.split())
    blocks = [paragraph] if paragraph else []
    if items:
        blocks.append(BulletList(items))
    return blocks
