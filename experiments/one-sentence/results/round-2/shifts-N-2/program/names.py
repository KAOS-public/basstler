"""Names, which are compared without regard to upper and lower case."""


def name_key(word):
    """Return what two words share exactly if they are the same name.

    Compare and look up names by this, but print them as introduced. Names are
    ASCII: other words are kept, as lower() turns the Kelvin sign into a k.
    """
    return word.lower() if word.isascii() else word
