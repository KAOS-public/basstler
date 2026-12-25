## 1. Replaying a record of placed stones

`python3 main.py replay` reads a record from standard input and prints to standard output. The board has columns `a` to `e` and rows `1` to `5`.

The first line is `players N`, N a single digit from 2 to 4; they are called A, B, C, D. Each further line, such as `A place c2`, puts a stone on an empty cell. Exactly one space separates words; a further space anywhere makes the line's form wrong. Turns go A, B and so on, then A again.

Print the rows, row 1 first (`.` or the owner's letter), then a line per player, `A 3`, the score: its stones on the board. Last comes `next B`, whose turn it is. Exit code 0.

At the first wrong line, print only, for example, `line 4: occupied` (counted from 1), exit code 1. The first fitting reason counts:

- `bad header`: wrong or missing first line
- `bad move`: not the form above, with player `A` to `D`, column `a` to `i`, row `1` to `9`
- `not your turn`
- `off board`
- `occupied`

## 2. Notes and board size

People want to write notes into a record and play on other boards.

Lines that are empty or hold only spaces, and lines whose first character is `#`, are now skipped. They still count for the line numbers in errors. The header is the first line that is not skipped. If there is none, the error is `line 1: bad header`.

The header may give a size: `players 3 size 7x4` means 7 columns (`a` to `g`) and 4 rows (`1` to `4`). Both numbers are single digits from 3 to 9; anything else is a `bad header`. Without a size the board stays 5 by 5.

On that 7x4 board, `A place h2` and `A place a5` are `off board`.

## 3. Moving a stone

Instead of placing, a player may use the turn to move one of its stones: `A move c2 c3` takes the stone from `c2` to `c3`. The target must be an empty cell directly above, below, left or right of the start.

A move line is refused with the first of these reasons that fits, printed as `line 6: too far`, alone and with exit code 1:

- `bad move`: not of this form; both cells are written as for placing
- `not your turn`
- `off board`: one or both of the cells
- `not yours`: the first cell holds no stone of this player
- `too far`: the second cell is not one of the four neighbours of the first (the first cell itself is `too far` too)
- `occupied`

## 4. Passing and the end of the game

`A pass` uses the turn and does nothing on the board. As soon as there have been as many passes directly one after another as there are players, the game is over. A placed or moved stone in between makes the count start again at zero.

When the game is over, the last line of the output is `over` instead of `next B`.

A pass can be refused as `bad move` (anything after the word `pass`), then `game over`, then `not your turn`, printed like the other reasons with the line number and exit code 1. Correctly written `place` and `move` lines after the end are refused with `game over` too; for them this is also checked right after `bad move` and before `not your turn`.

## 5. Capturing

Stones can now be captured. After a player has placed or moved a stone, look from its new cell in the four directions up, down, left and right. If the next cell holds a stone of another player, and the cell right behind that one holds a stone of the player who has just played, the stone in the middle is captured and leaves the board. One turn can capture in several directions at once.

Example: A has `b2`, B has `c2`. `A place d2` empties `c2`.

Only the player whose turn it is captures. A stone put between two stones of another player stays.

A player's score is now its stones on the board plus 2 points for each stone it has captured so far.

## 6. Towers

`A raise c2` uses the turn to put one more stone on A's own stone at `c2`. This makes a tower of height 2, and once more of height 3. A single stone is a tower of height 1.

Refusals, first fitting one: `bad move`, `game over`, `not your turn`, `off board`, `not yours` (no tower of this player there), `too high` (already 3). Raising captures nothing. It resets the count of passes.

- A tower on the board scores its height.
- `move` carries the whole tower.
- A tower of any height closes in and is captured like a single stone. It is captured whole, and each of its stones is one captured stone for the score.

The board still shows only the owner's letter. After the score lines, before the last line, print `tower c2 A 3` for each tower of height 2 or 3, by row, then by column.

## 7. Walls

Between the header and the first line of play (`place`, `move`, `raise` or `pass`) the record may hold lines such as `wall b2`. The board shows `#` there. Walls never go away and belong to nobody.

A wall line is refused with the first fitting reason: `bad move` (wrong form, or a line of play came before it), `off board`, `occupied` (there is a wall already).

Placing or moving onto a wall is refused as `occupied`.

A wall also helps to capture: if the tower that was just placed or moved has a tower of another player next to it, and the cell right behind that one is a wall, the tower in the middle is captured, just as if a tower of the capturing player stood there. The edge of the board does not do this.

## 8. A log of captures

`python3 main.py replay --log` prints the same as `replay`, but before the board it lists the captures of the whole record, one line for each captured tower:

`line 7: A takes c2 from B height 1`

The number is the line of the record on which it happened, then come the capturing player, the cell, the former owner and the height of the captured tower. The lines follow the order of the record. If one turn captures several towers, they are listed by row (row 1 first), and within a row by column (`a` first).

Without captures nothing is added. If the record has a wrong line, only the error is printed, without any log.

## 9. Limited stones

The header may end with a number of stones per player, after the size if there is one: `players 2 stones 8` or `players 3 size 7x4 stones 8`. The number goes from 1 to 50, without leading zeros; anything else is a `bad header`.

Each player then starts with that many stones in hand. `place` and `raise` each take one from the hand; `move` takes none. Captured stones do not come back to any hand.

A player with an empty hand who places or raises gets the refusal `no stones`. It is checked last: after `occupied` for `place`, after `too high` for `raise`.

With this header, each score line also shows the hand: `A 5 left 3`. Without `stones` in the header the hands are endless and the score lines stay as they are.

## 10. Points for lines

Players want to be rewarded for building lines. A line is a run of three or more cells directly next to each other in one row or one column, each holding a tower of the same player. A run is always taken as long as it goes: four in a row are one line, not two.

Each line adds 3 points to the score of its owner for as long as it stands. Neither its length nor the heights of the towers change these 3 points. A tower may belong to one line in its row and one in its column at the same time; then both count. Diagonals do not count.

Example: A has single stones on `a1`, `b1`, `c1`, `a2`, `a3` and nothing else. Its score is 5 + 3 + 3 = 11.

## 11. Gems

A line `gem c3 4` puts a gem worth 4 on `c3`. The value goes from 1 to 9. Gem lines stand where wall lines stand, before the first line of play, and the two may be mixed.

A gem line is refused with the first fitting reason: `bad move` (wrong form, or a line of play came before it), `off board`, `occupied` (a wall or a gem is there already). A wall line for a cell with a gem is also `occupied`.

A cell with a gem and no tower counts as empty, so towers can be placed on it and moved to it. The board shows it as `*`. While a tower stands there, the board shows the owner's letter and the owner's score includes the value of the gem. The gem stays on its cell when the tower leaves or is captured.

## 12. Higher towers move further

Until now, a move went to one of the four neighbouring cells, whatever the height of the tower. From now on, a tower moves as many cells as it is high, or fewer: height 1 moves one cell, height 2 one or two, height 3 one to three. It moves in a straight line along its row or column, and all cells it crosses must be free of towers and walls. Gems do not stop it.

`too far` now means: the target is the starting cell, is in neither the same row nor the same column, or is more cells away than the tower is high. A new reason, `blocked`, means that a tower or wall stands between start and target. It is checked after `too far` and before `occupied`.

Only the cell where the tower ends matters for capturing.

## 13. Naming the winner

When the game is over, the program shall say who won. After the line `over`, print one more line, `winner A`.

The winner is the player with the highest score. If several players share the highest score, the one of them who has captured the most stones wins; each stone of a captured tower counts here. If some of them are still equal, they win together and are named in the order A, B, C, D, with a space between: `winner A C`.

While the game is still going on, there is no winner line.

Example: a game for two in which both only pass ends with `A 0`, `B 0`, `over`, `winner A B`.

## 14. Jumping

`A jump c2 c4 e4` uses the turn to carry A's tower from `c2` over neighbouring towers: one or more hops, each exactly two cells along a row or column. Each hop needs a tower of any player on the cell between, and an empty landing cell. Towers of any height can jump. Towers jumped over stay unharmed.

Once lifted, the tower no longer stands on its starting cell: that cell is empty, and landing there is allowed, even at the end. Captures happen only from the last landing cell, as after a move, and appear in the log.

Refusals, first fitting one: `bad move` (including fewer than two cells), `game over`, `not your turn`, `off board` (any of the cells), `not yours`. Then for each hop in order: `too far` (not two cells straight), `nothing to jump` (no tower between; a wall is none), `occupied` (tower or wall on the landing cell).

A jump resets the count of passes. After a jump, wall and gem lines are `bad move`.

## 15. Walls no longer help to capture

Until now, a wall right behind a tower of another player closed that tower in, as if it were a tower of the capturing player. Players found this unfair, so it is withdrawn altogether. A capture now always needs two towers: the one that has just arrived and another one on the opposite side.

Example: there is a wall on `a1` and B has a tower on `b1`. After `A place c1`, the tower on `b1` stays, A gets no points for it, and the log shows nothing.

Walls are still shown as `#`, and no tower can be placed on them, end on them, or move or jump across them.

## 16. Resigning

`A resign` uses A's turn to leave the game. Refusals, first fitting one: `bad move`, `game over`, `not your turn`.

All towers of that player leave the board; nobody gets points for them, and gems under them show again. The player's turns are skipped from then on. Its score line is only `A out`, also when hands are shown. Its captures stay in the log but no longer count for anyone, and it cannot be a winner.

The game is over when all players still in the game have passed directly one after another. A resignation sets the count of passes back to zero. The game is also over at once when only one player is left; that player is the winner.

Example: with three players, after `A resign`, the passes of B and C end the game.

A resignation is a line of play: wall and gem lines after it are `bad move`.

## 17. Full towers are harder to capture

Until now, a tower of height 3 was captured as easily as a single stone. From now on there is an exception for it: a tower of height 3 is captured only if at least one of the two towers that close it in has height 2 or 3. It does not matter whether that is the tower that has just arrived or the one on the other side.

If both are single stones, the tower of height 3 stays where it is, there are no points, and the log shows nothing. Other towers closed in by the same turn are still captured.

Towers of height 1 and 2 are captured as before, by towers of any height.

## 18. Two teams

With four players the header may have the word `teams` right after the 4: `players 4 teams size 7x4 stones 8`. With 2 or 3 players it is a `bad header`. A and C play against B and D.

- A tower of the partner on the opposite side closes in like an own one. Nobody captures the partner's towers. The player whose turn it is gets the captured stones.
- Moving, raising or jumping with the partner's tower is still `not yours`.
- The three-in-a-line points still need towers of one player.

Directly after the four score lines, before any `tower` lines, print `AC 12` and `BD 9`: the sum of the scores of the members still in the game, or `AC out` if both resigned.

The game is also over at once when one team has completely resigned. The winner line names teams: `winner AC`, by the higher sum, then by more captured stones of members still in the game, else `winner AC BD`. A team that is out cannot win.

## 19. New points for captured towers

Until now, each captured stone brought 2 points, so a tower of height 3 brought 6. From now on, the points for a captured tower are its height multiplied by itself: 1 point for height 1, 4 points for height 2, 9 points for height 3. This holds for every capture in the record.

The score is therefore the heights of the player's towers on the board, plus these capture points, plus the points for gems and lines. Team sums use the new scores.

When scores are equal at the end, the winner is still decided by the number of captured stones, not by capture points: a captured tower of height 3 counts as 3 stones there.

## 20. Taking back

A line `undo`, without a player, takes back the latest `place`, `move`, `raise`, `jump`, `pass` or `resign` that has not been taken back yet. Everything is as it was before that line: towers, scores, hands, whose turn it is, the count of passes, and who is in the game. Its captures vanish from the log.

Several `undo` lines go back one step each. An `undo` cannot itself be taken back. It is also allowed when the game is over, and the game then goes on.

Refusals: `bad move` if anything follows the word, then `nothing to undo` if nothing is left to take back.

A line of play that was taken back still counts as one for the start of the record: wall and gem lines after it remain `bad move`.

## 21. No more points for lines

Until now, three or more towers of one player directly next to each other in a row or column brought 3 points for the line. This is withdrawn altogether, because it made the games too slow. Lines bring no points any more, neither during the game nor at its end.

A score now consists of the heights of the player's towers on the board, the points for captured towers and the values of the gems under its towers. The team sums and the choice of the winner use these scores.

Example: A has only single stones on `a1`, `b1` and `c1`, no gem is under them, and A has captured nothing. Its score is 3.

## 22. Where can a tower go?

`python3 main.py reach c2` reads a record like `replay`, but prints only two lines about the tower on `c2` after the last line of the record:

```
move c1 c3
jump e2 c4 e4
```

The first names the cells it could move to, the second the cells where a jump of one or more hops could end. Its own cell is never named. Cells are sorted by row, then by column. If there are none, the line is `move -` or `jump -`. Any player's tower may be asked about; whose turn it is and whether the game is over do not matter. `reach` always comes with exactly one argument.

A wrong line in the record is reported exactly as by `replay`. Otherwise, print only `bad cell` if the argument is not a cell of this board, or only `no tower` if no tower stands there, both with exit code 1.

## 23. Joining towers

Until now, a move to a cell with a tower was always refused as `occupied`. From now on there is an exception: a `move` may end on another tower of the same player if both heights together are at most 3. The two become one tower with the sum of the heights. If the sum is more than 3, the reason is `too high`, given instead of `occupied`.

Towers of other players, partners included, and walls are still `occupied`. A jump still cannot land on any tower. Towers between start and target still give `blocked`.

The distance depends on the height before joining. The joined tower captures from its cell like one that has just arrived, with its new height. Hands do not change. An `undo` separates the towers again.

In the answer of `reach`, the `move` line also names cells where the tower could join another.

## 24. Territory at the end

When the game is over, enclosed land counts. An area is a group of cells without tower or wall, connected through their sides, as large as possible; cells with uncovered gems belong to it like any others. An area touches the towers that stand directly above, below, left or right of one of its cells.

If an area touches towers of exactly one player, that player gets 1 point for each of its cells. If it touches no tower, or towers of several players, no player gets points.

In a game with teams, an area that touches towers of both partners and of nobody else adds its cells to the team's sum only, not to a player's score.

These points are in the printed scores and sums and count for the winner. While the game is going on, or when an `undo` has reopened it, there are none.
