# Places left without a test

1. Requirement 3, "spaces": only the character U+0020, or also tabs, line breaks and other white space at the ends and inside of a name.
2. Requirements 1 and 3, "characters" in lengths (guest, name, phone): code points, or what a reader sees as one character (combined accents, emoji made of several code points).
3. Requirement 2, whole numbers: `-0` is written without fraction or exponent. It either fits where 0 is allowed, or is refused as negative.
4. Requirement 1: a line that is not JSON, or is JSON but not an object. It either gets `unknown action` (there is no known `action`), or never occurs because each line is said to hold an object.
