# What the readers were told

Every reader was a new sonnet agent at medium effort with nothing but its own folder.
`reader_folders.py` and `rival_folders.py` write the folders.

## Marking the drawn pull requests (13 readers)

The message, with the reader's own folder for `<folder>`:

> Your folder is `<folder>`. Read INSTRUCTIONS.md in it first and do exactly what it says
> for every pull request folder beside it. Stay inside your folder. Do not start other
> agents.

`INSTRUCTIONS.md` is `READER_INSTRUCTIONS.md`. The marks and reasons are in
`data/marks/<reader>/<pull request>.tsv`: `reading-1-*` is the first reading of all 50,
`reading-2-*` the second reading of 16.

## Judging the planted edits (2 readers)

> Your folder is `<folder>`. Read INSTRUCTIONS.md in it first and do exactly what it says.
> Stay inside your folder. Do not start other agents.

`INSTRUCTIONS.md` is `RIVAL_INSTRUCTIONS.md`; for the reader shown the prover's answer,
`RIVAL_ADDITION.md` follows it. The answers and reasons are in `data/rival/`.
