Before this change somebody wrote down, from the old code alone, what other code could rely on in the functions it touches, each entry with a small test. A program ran the tests before and after the change. These held before and fail after it. Some may be changed on purpose, or fail only because of how the test was written:

{list}
