# Places with two readings (no test written)

1. **18 with 12, closing an empty place into a place over its limit.** "every command that puts pieces into a place is refused if the place would then hold more than its limit" / "If nothing is stored at `place`, `moved` is `[]` and the call still counts as successful."
   a) No pieces are put in, so it succeeds. b) `to` would hold more than its limit afterwards, so `place-full` with `room` 0.
2. **20, `orders` when stock covers the orders and only the minimum is short** (stock 10, open order of 2, minimum 20). a) "all open orders that contain the item": `[1]`. b) "`[]` if only the minimum is the reason": `[]`.
3. **3, tabs and line breaks at the ends of a name.** a) Only the space character is removed, so `"\ttea"` is `bad-name`. b) "Spaces" means white space, so it is `tea`.
4. **18, `place` and `to` equal but not valid names** (`"4"` and `"4"`). a) `bad-name`, as field checks come first. b) "the answer is always `same-place`".
