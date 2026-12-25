**Plan** (#224, piece 8: #673, then #601, #603, #604, #605 stacked on it, main 91e7c74b merged in; piece 9 on top: #615, #616, #618, #619, #620)
- each notes read and fetch once in a session start, in one process

**Done**
- #673 1938290c, #601 6faeaf8f, #603 ea9e4cc4: Windows green
- #604 75a1dd5a: the package waits for git alone, not for a program git leaves running (the Windows failure of dc7a6343); merged up into #605 a2f1626a
- #615 7088a487, #616 f3081599, #618 66c1fb18 pushed; Linux suites green on #618 (7288 passed)
- Windows green on #604, #605 and #618
- #718 f93bf243 on #605: `silence_limit` and five new tests; Linux suites green (7265 passed)

**Next**
- judges read all of these; Windows results of #615, #616, #718
- #619, #620 are rebuilt but not pushed; they wait for the verdict on #615 and #618. Open there: keep the tests' `PersonalNotesPath.PULL_REQUEST_PROGRESS`; the setup check runs before the shell writes the file where no step loads the notes
