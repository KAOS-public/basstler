# What the free look found, case by case

No model was called. The verdicts are by the one who wrote the plan, who knows the repairs, so they lean towards "tied".
**tied**: the line itself is the wrong behaviour or its direct cause. **near**: it names the right function or the way to the fault, but a reader still has to find the fault. **not**: no help.

Way 2 columns: does the program read the whole project as shipped ("breaks": it stops with an error; "too large": out of memory at 15 GB, or not done after 20 minutes); what was read in the end (the whole project, a part of up to about 40,000 lines around the change, or the changed files alone); seconds and memory for the new side. Way 4 columns: calls compared, calls whose result differs.

| Change | Reader | As shipped | Read | Seconds | MB | Way 2 | What it shows | Compared | Differ | Way 4 | What it shows |
|---|---|---|---|--:|--:|---|---|--:|--:|---|---|
| agents-6d1e385 | missed | too large | part | 50 | 155 | tied | _skill_metadata newly reads the skill files: that download is the fault | 18 | 1 | not |  |
| fastmcp-b5c9b56 | missed | yes | whole | 60 | 878 | tied | _discover_skills newly calls safe_join and logs a warning: that call drops the skills | 0 | 0 | nothing to compare |  |
| pypdf-8cd1b79 | missed | yes | whole | 70 | 321 | tied | generate_file_identifiers no longer changes ContentStream._data: the lost side effect is the fault | 5 | 0 | not |  |
| pypdf-a3061e3 | missed | yes | whole | 65 | 307 | tied | PdfReader newly calls get_stream_size, which reads getbuffer: the fault | 237 | 0 | not |  |
| agents-2097fa5 | missed | too large | part | 59 | 190 | near | newly calls the handshake helper, where the time runs out | 992 | 0 | not |  |
| agents-28d9e74 | missed | too large | changed files | 32 | 226 | near | newly asks for the tripwire, 413 words | 10563 | 0 | not |  |
| agents-2e66aa0 | missed | too large | part | 355 | 473 | near | newly reads path and validation_alias | 1077 | 0 | not |  |
| agents-d33794a | missed | too large | part | 167 | 294 | near | right function; the order of its steps is the fault | 248 | 11 | not |  |
| fastmcp-21dc2a0 | missed | yes | whole | 334 | 866 | near | right function | 3117 | 23 | near | another renamed tool comes back |
| fastmcp-edc991e | missed | yes | whole | 84 | 820 | near | right function | 195 | 0 | not |  |
| mypy-b645e06 | missed | too large | changed files | 27 | 178 | near | process_stale_scc is split in two; what goes to which half is the fault | 3272 | 60 | not |  |
| narwhals-7dc193c | missed | breaks | whole | 57 | 324 | near | right function, says little | 123 | 20 | not |  |
| nicegui-0aaceaf | missed | yes | whole | 56 | 517 | near | 492 functions differ; the right one is among the 5 the change writes in | 1975 | 0 | not |  |
| nicegui-cb94767 | missed | yes | whole | 76 | 716 | near | right function | 80 | 8 | near | a missing bound newly raises |
| pypdf-6353efe | missed | yes | whole | 96 | 333 | near | right function | 289 | 0 | not |  |
| scrapy-a0e3b34 | missed | yes | whole | 15 | 193 | near | right function, buried in 875 words | 3320 | 4 | not |  |
| sqlalchemy-6793728 | missed | breaks | changed files | 16 | 97 | near | right functions; the value passed on is the fault | 3664 | 1986 | not |  |
| agents-b62fc86 | missed | too large | part | 176 | 275 | not | says it may raise KeyError; the fault is an error no longer raised | 378 | 0 | not |  |
| django-537c6df | missed | breaks | part | 34 | 239 | not | the changed settings class shows no difference | 65 | 28 | near | other errors now become ImproperlyConfigured; not the one of the fault |
| fastmcp-9f5d434 | missed | yes | whole | 97 | 1148 | not |  | 9672 | 159 | not |  |
| agents-0f87da2 | found | too large | changed files | 1 | 43 | tied | pop_item newly calls Fernet.extract_timestamp, which raises InvalidToken | 9 | 0 | not |  |
| django-bdbda29 | found | breaks | changed files | 0 | 38 | tied | newly returns a plain wrapper instead of marking the view | 0 | 0 | nothing to compare |  |
| optuna-0d05a96 | found | yes | whole | 62 | 786 | tied | newly makes a threading.Lock kept in a field: it can no longer be pickled | 4 | 0 | not |  |
| pytest-2a9e201 | found | yes | whole | 24 | 198 | tied | get and set newly raise ValueError | 7400 | 0 | not |  |
| django-1a9fba7 | found | breaks | changed files | 1 | 43 | near | right functions | 1788 | 194 | not |  |
| django-856c915 | found | breaks | changed files | 1 | 46 | near | newly reads order_by | 60 | 0 | not |  |
| fastmcp-771b626 | found | yes | whole | 155 | 1460 | near | right function | 8185 | 102 | near |  |
| fastmcp-c2718fd | found | yes | whole | 104 | 1148 | near | right function | 1703 | 19 | not |  |
| fastmcp-ca0bb3a | found | yes | whole | 216 | 1460 | near | newly makes blob contents | 2190 | 3 | near | body comes back in another form |
| pytest-aaa3e7e | found | yes | whole | 25 | 200 | near | right function | 301 | 34 | not |  |
| sqlalchemy-5a7032b | found | breaks | changed files | 1 | 51 | near | newly changes _with_options | 346 | 0 | not |  |
| astropy-9d09fec | found | breaks | changed files | 1 | 41 | not |  | 627 | 12 | near | shape and values differ, the mask is not shown |
| django-7e9885f | found | breaks | changed files | 1 | 41 | not | right function named, nothing said | 45 | 0 | not |  |
| fastmcp-f6cfbf7 | found | yes | whole | 68 | 895 | not | no function differs | 100 | 0 | not |  |
| pylint-dd07305 | found | breaks | whole | 372 | 1503 | not |  | 0 | 0 | nothing to compare |  |
| pypdf-c7d391c | found | yes | whole | 60 | 312 | not |  | 1638 | 148 | near | extra operands reach the failing call |
| pypdf-da93da3 | found | yes | whole | 96 | 354 | not |  | 265 | 0 | not |  |
| sqlfluff-8046b3e | found | yes | whole | 78 | 350 | not | no function differs: the grammar is data | 0 | 0 | nothing to compare |  |
| sqlglot-0e534d4 | found | breaks | changed files | 33 | 427 | not |  | 354 | 0 | not |  |
| sympy-9d5db70 | found | not tried | changed files | 2 | 42 | not |  | 0 | 0 | nothing to compare |  |
