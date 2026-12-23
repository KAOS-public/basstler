# What do reviewers say about new code? The plan

Pushed before any drawn comment was read or counted. Later changes are listed at the end, with their reason.

## Question

What would help a reviewer judge *new* code in a pull request faster, without missing more? The first step is to see what
reviewers say about new code today.

## Words

- **New code**: a line inside a function or class that did not exist in that file before the pull request. A method added to
  an old class counts. So does a new test function.
- **Comment**: the first comment of a review thread, attached to a line. Replies are read, but not counted.
- **Reader**: the assistant (a language model) that judges every comment. No person has judged them.

## Source

GitHub's interface is refused in this session for every repository but this one. So the comments of other projects come from
[GH Archive](https://www.gharchive.org/), a public record of GitHub's public events, through the public copy that ClickHouse
offers for queries (table `github_events`). The code comes from the projects themselves with plain `git`.

- **Time**: 1 October 2024 to 31 May 2025. Later, the archive holds fewer and fewer of the comments (3,000 a month instead of
  5,000 for five large projects, 20 in August 2026).
- **Projects**: a list of 24 public Python projects with, in that time, at least 300 comments on Python files, by at least 14
  people, on at least 40 pull requests, whose history names the pull request of each merge. Eight are drawn from it (seed 20261223).
- **Comments**: on a `.py` file, first of their thread, not by a bot, not by the author of the pull request, on a merged pull
  request, on new code. Drawn at random (same seed), 25 for each project, at most 2 for each pull request.
- **This repository** (`KAOS-public/basstler`): 40 comments drawn in the same way, at most 2 for each pull request. All its code is written by
  agents and reviewed by one person, whose account also opens the pull requests, so the rule "not by the author" is left
  out. It is reported apart from the eight others, never pooled with them.

Published data sets of review comments were looked at first. The largest recent one keeps only comments after which the code
changed. That hides just what is to be counted here.

## What is judged for each comment

### 1. Subject: exactly one

Go down the list and take the first that fits what the comment *asks for or points at*. A question that points at a problem
counts as that problem.

| Key | Subject | Example of the kind |
|---|---|---|
| `aim` | Not what was asked, or the wrong thing to want: scope, whether the feature should do this at all, which behaviour the users need | "should this apply to nightly builds too?" |
| `behaviour` | Wrong behaviour, missed case, error handling, safety, speed | "fails when the list is empty" |
| `exists` | Something in the project, the language or a library already does this | "we have a helper for this" |
| `place` | Belongs elsewhere or has the wrong shape: which class or module, the form of an interface, how the work is divided | "make this a method of X" |
| `too_much` | Not needed: code, option, check or comment that can go, or a shorter form with the same behaviour | "this branch cannot happen" |
| `tests` | Tests missing, or a test that does not show what it should | "add a case for None" |
| `name_text` | A name, a comment, a docstring, a message | "call this `row_count`" |
| `style` | Layout, type hints, import order, project conventions about form | "use an f-string" |
| `question` | The reviewer asks in order to understand and names no problem | "why is this needed?" |
| `other` | Praise, process, notes to others | "nice" |

If two fit, the one the reviewer spends more words on wins; if equal, the one higher in the list.

### 2. Who could have raised it: the least that is enough

| Key | Meaning |
|---|---|
| `program` | A fixed rule in a tool that exists or could be written in a day, without a language model |
| `diff` | A language model that sees only the diff |
| `repository` | A language model that can also read the rest of the project at that commit |
| `aim` | Only somebody who knows what the change is for, what the project decided, or how its users work, and none of that is in the diff or the code |

"Could" means that the needed facts are there, not that a model would find it. So these numbers are upper limits for
programs and models.

### 3. What happened then

The function as it stood at the comment is compared with the merged version, and the replies are read.

- `asked`: changed in the way the comment asked;
- `differently`: changed at that place in another way;
- `none`: nothing changed because of the comment;
- `unclear`.

For `question` and `other`: `none`, unless a change followed that answers it.

### 4. Would one sentence of the author have helped?

`yes` if a sentence in the description or beside the code, which the author could have written *without knowing the comment*
("I was asked for this, I left out that, I chose this way because"), would have answered it, so that the reviewer need not have asked.
`no` otherwise. A defect the author did not know of is `no`.

## Agreement

60 comments, drawn at random (45 of the eight projects, 15 of this repository), are judged a second time after all others,
in another order, without looking at the first judgement. Reported: share of equal answers and Cohen's kappa (agreement beyond
chance; 1 is perfect) for each of the four judgements. Both are the same reader, so this shows whether the judgement can be repeated, not whether it is right.

## Numbers reported

For the eight projects: each project weighs the same. Share of each subject with a 95% interval, from drawing pull requests
within each project again 10,000 times. The same for *changed the code* (`asked` or `differently`), for *who could have raised it*, and for the one sentence.
No test of a hypothesis is made: this part describes.

## What this cannot show

- What reviewers *think* without writing it, and how long they take.
- What they missed.
- Unmerged pull requests, and projects that merge without naming the pull request.
- The share of agent-written code in the eight projects is unknown. The time is before most of it.

## Changes after the push

Written after the count; none of these was planned.

- **Fewer comments from one project.** Poetry gave 17, not 25: it had no more. So the eight projects give 192 comments, and
  this repository 40.
- **Commits that are gone.** The commit a comment was made on could not be fetched for all 17 comments of Poetry and 5 of
  Transformers. There, "new" and the code shown come from the piece of the diff that is stored with the comment.
- **Renamed code counts as new.** "New" means that the name did not exist before. At least four of the 232 comments are on
  code that was only renamed or moved.
- **One reply slipped in.** The archive does not say which comment answers which; threads were put together by place. One drawn
  comment is really a thank-you in a longer talk.
- **This repository has two reviewing accounts**, not one. One of them wrote 1,168 of the 1,184 first comments.
- **Long texts were cut** for reading: comments after 700 characters, replies after 260, code around the line only.
- **The second judgement was not fully blind.** It came directly after the last part of the first one, so comments 161 to 232
  were still fresh. The agreement is therefore too high rather than too low.
- **A slip, put right before counting.** The verdicts for comments 161 to 200 were first saved wrongly (17 of 40 differed from the
  ones made while reading). They were replaced by the ones made while reading, before the second judgement and any count.
- **Two shares were added** to the count: comments in test code, and what changed the code split by who could have raised it.
