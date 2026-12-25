# How each list of the gate was made

Written down after the gate, from the notes of the runs. A side is the project before or after the change. Limits: 14 GB, 45 minutes a side.

| Fault | Read | Why not the whole project |
|---|---|---|
| narwhals-7dc193c, pypdf-6353efe, pypdf-8cd1b79, pypdf-a3061e3, fastmcp-edc991e, fastmcp-b5c9b56, fastmcp-9f5d434, fastmcp-21dc2a0, scrapy-a0e3b34, nicegui-0aaceaf, nicegui-cb94767, django-537c6df | whole project | |
| agents-b62fc86 | part around the change | out of memory after 265 s |
| agents-2e66aa0 | part around the change | out of memory after 307 s |
| agents-d33794a | part around the change | out of memory after 428 s |
| agents-6d1e385 | part around the change | out of memory after 329 s |
| agents-2097fa5 | part around the change | out of memory after 250 s |
| sqlalchemy-6793728 | part around the change (388 and 426 s) | not done after 45 minutes |
| mypy-b645e06 | part around the change (945 and 890 s) | not done after 45 minutes |
| agents-28d9e74 | changed files alone | out of memory after 299 s, the part after 212 s |
