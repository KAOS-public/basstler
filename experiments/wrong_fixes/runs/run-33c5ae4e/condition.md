With a release cooldown active, `fromager bootstrap -r requirements.txt` must accept a too-new version that a top-level requirement pins with `==` (both pre-built wheels and source packages).
Top-level requirements without `==` must still skip too-new versions, and a `==` pin found only in a dependency's metadata must still be blocked by the cooldown.
