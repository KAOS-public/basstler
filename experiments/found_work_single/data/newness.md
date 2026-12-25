# Is each change new?

Checked 2026-12-25 against main at `d7421c455`, the 23 records, the list of work in progress, the 111
open pull requests (titles, files, added lines searched by keyword) and the `experiment/*`
branches. #299's diff is too large for GitHub to serve, so
the files on its branch were searched instead. Keywords were seen to find a case we know (#697).

| | answer | nearest thing found |
|---|---|---|
| 1 | new | record 22 (cancelled runs replaced by later ones) is about a pull request's checks; no open pull request changes how the plan site's runs are judged |
| 2 | new | no open pull request touches the handover command |
| 3 | new | #699 and #698 add other options to the same commands; none adds a size |
| 4 | new | #567, merged, stated the refused save as known and left it: "it has to be run again"; #605 repeats a refused push in another step |
| 5 | new | half of issue #425, open: the problem was already written down there, no pull request or branch repairs it |
| 6 | new | #419 and #422, merged, made the ranking and its page; no command prints it |
| 7 | new | #703 and #701 change the same file for other reasons |
| 8 | new | #604, #673, #695 change the same hooks; none changes which line is shown |
| 9 | new | #330 and #426, merged, install the service; nothing removes it |
| 10 | new | no open pull request touches the local site's commands for this |

Not new: 0. Could not check: 0.
