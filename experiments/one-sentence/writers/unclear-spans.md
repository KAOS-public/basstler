# Places with two readings (no test written)

1. Requirement 3, "in the order in which the call lists its arguments": with keyword arguments in another order than in the signature
   (`c.free(start="x", minutes=0, end=...)` or `c.add(tags=["!"], start="x", end=...)`), the order may be that of the signature
   or that written in the call. Tests with several bad arguments always give them in signature order.
2. Requirement 20, `rename_tag("x", "x")` when no entry has the tag `x`: either `NotFound` ("If no entry has the tag `old`"),
   or `[]` ("If `old` and `new` are the same tag, the ids are returned").
