# Recommender: what to work on next

The recommender decides what to implement and in which order, across every plan of every
repository a plan hub lists. It is a personal feature of the plan site: each person ranks
by a policy they keep themselves. It is not part of a project's playbook, which configures
a repository's hooks, skills and tools for everyone who works on it.

## How it is built

| Part | Where | What it does |
|---|---|---|
| The engine | `basstler-recommender` (`basstler.recommender`) | The policy model, the task sources and the ranking. It reads plans through basstler-plan and pull requests through basstler-github, and knows nothing of the site or of a playbook. |
| The site | `basstler-hub` (`basstler.plan_site`) | Reads the policy from the registry's notes, runs the ranking in the site build, publishes its result and mounts the `basstler recommender` commands. |

The engine installs with basstler and does nothing until a policy file exists. With one,
every build of the plan site ranks what to work on next.

## The ranking

The site build ranks what you can act on now, across every repository the hub lists. Each
thing to do is a task, and a task source draws it:

| Task source | What it draws |
|---|---|
| `pull-request-stage` | A plan item's open pull request that needs you. The stages are, in order: resolve its conflicts, fix its failing checks, answer its unresolved review threads, review a draft yourself and mark it ready, test it yourself and merge it when no check tested it, merge it. The first stage that applies is the task. |
| `startable-item` | A plan item that is not started, records no blocker, has no open pull request, and whose dependencies are all ready to build on. |
| `issue` | An open issue that nobody else is assigned to: yours or someone else's, unassigned or assigned to you. An issue a plan is tracked in is left out, also once the plan is gone: its title starts with `[plan-tracking] `. It ranks as a `bug`. |

A pull request only needs merging when it merges into its repository's default branch, is
out of draft, its checks passed, every review thread is resolved and no reviewer is asked
for. When all of that holds but no check tested it - none reported, as in a repository
without CI, or every one was skipped or neutral - you are asked to test it yourself first,
and it ranks like any other open pull request, unless GitHub holds it for a review or check
it requires.

A fork's pull request with an open upstream one lands through that one: whatever its
checks say, it waits for the review there and is never yours to merge. When GitHub did
not let the build read the upstream's pull requests, one that would otherwise be yours to
test or merge waits as well, and its reason says that the upstream could not be read.

Work that waits on someone else is listed and never ranked. A pull request waits when its
checks still run, when it waits for someone else's review, or when it is stacked on
another pull request, which has to merge first. The pull request of an item that is an
experiment (its `experiment` in `plan.yaml` lists questions) is never merged: it waits for
its verdict and is never ranked. An issue waits when it is
assigned only to other accounts. An item set aside is neither a task nor waiting, nor
counted as waiting on another: a deferred item, and every item of a plan handed over to
someone else (its `handed_over` in `plan.yaml` names the receiver). An item not started
that depends on handed-over work not done yet waits on its receiver, linking the handover
pull request where there is one, else its own card. A blocked item without an open pull request whose
dependencies are all ready is held by its blocker alone: it is listed apart, with what the
blocker says, since that can be your own decision.

Six rules order the tasks, and each rule decides only what the rules before it leave equal:

1. A pull request that only needs merging comes first, since merging takes no effort.
2. The policy's `kind_order`. A task whose item names no kind comes after every kind.
3. Moving an open pull request on comes before starting an item or taking an issue.
4. An open pull request that already has a review comes before one that has none.
5. Higher leverage first. A task's leverage is the number of items still to be done that
   wait on its item, directly or through other items, in any plan of the same repository.
   An item waits on the items its `depends_on` names. If its open pull request merges into
   the branch of another item's open pull request, it waits on that item too.
   A done or deferred item does not count. Nothing is written in `plan.yaml` for it.
6. The smaller size bucket first. A task that is not sized comes last.

The size of a task is the bucket holding the lines its open pull request adds and deletes.
Before there is a pull request, the size is the bucket the item's own `size` names in
`plan.yaml`. A task counts its bucket's points; merging and a task that is not sized count
none.

The day's queue fills the entries of `daily_queue.slots` in order. Each entry takes the
highest ranked tasks of its task source, as many as `slot_count`. The queue passes over a
task that would take the day past `maximum_point_budget_for_the_day` and takes the next
one that fits. A task that counts more points than the whole budget takes a day by itself
when it is the first task of that day. The page reports a slot that names a task source the
ranking does not have, and that slot stays empty.

The ranking fills one queue for each way the owner may want to spend the day:

| Day | Which tasks it takes |
|---|---|
| Diverse | Every task. Each next task comes from the focus area furthest below its share of the day: an area's `weekly_targets` share, while the areas without one split what the targets leave. A task serving no area counts as an area of its own, and is a finding. Within an area, the first ranked goes first. |
| One per focus area | Only the tasks serving that area, first ranked first. |
| One per kind | Only the tasks of that kind, in `kind_order`'s order. |

The page lists what to fix about a task under the task and again together at the top. Each
finding says how to fix it:

| Finding | Fix |
|---|---|
| The item names no `kind` | Set `kind` in `plan.yaml`. |
| Nothing sizes the item | Set `size` in `plan.yaml` to one of the policy's size buckets. |
| A `focus` or a `size` the policy does not declare | Declare it in the policy, or correct the item. |
| Neither the item nor its plan names a `focus`, while the policy declares areas | Set `focus` on the item or its plan. |
| The task counts more points than a day's budget | Split the item, or raise the budget. |

The build writes the result to `recommendations.json` at the site's root, and the hub
shows it:

| Part of the hub | What it shows |
|---|---|
| The strip | How many plan items' pull requests wait for someone else's review, teammates' included, against the policy's `awaiting_review_limit`; when the ranking was built; and a Refresh button, which waits for a newer ranking (below). |
| Today | A menu showing the possible day queues. Choosing one shows its queue at once: "Do this now", the day's first task, then the rest of its queue and its points against the budget. The browser keeps the choice for the next visit. Today sits beside the repositories, and above them at phone width. |
| The Recommended tab | What to fix, folded into one line naming how many tasks need it, every ranked task grouped by kind in rank order, the items held by a blocker, and the work waiting on someone else. `#recommended` at the end of the hub's address opens it. |

Each task shows its reasons as chips, the one naming its pull request linking it, and two
actions. The first is the one its item's card offers, such as Start now or Resolve, which
copies its command, or Open for an issue. Why says where the task ranks and what to fix
about it. Work with an open pull request, here, in the owner's own day and on a plan item's
card, also has Review ▾: it copies the `review-page` command for a session or a terminal, with
values and agents unless their boxes are cleared. Once more pull requests wait for review than the limit allows, a task that starts
new work reads "Finish or park one first" instead of its action.

Beside "committed items waiting on it", a task shows "can start once this lands": how many
of those items cannot start yet, and can once its work lands. They are not started, have
neither a blocker nor an open pull request, and everything else their `depends_on` names is
ready to build on. A task that is ready to build on itself holds none of them. The number
does not order the tasks.

The hub reads `recommendations.json` past every cache when it opens, and offers the newer
ranking when the file is newer than the page. Refresh waits for a newer ranking and then
shows it; it starts no build on the published site. The site served on your own computer
(`basstler plan-site serve`) ranks too when its registry's notes hold a policy, private
repositories included, and its Refresh builds the site anew first. The published site
ranks only the public repositories it publishes.

## The policy file

Every rule the ranking follows comes from one file, `_priorities.yaml`, in the plans
directory of the notes branch of a person's own registry, next to `_hub.yaml`. The
recommender itself names no repository, plan, topic or focus area.

A policy that breaks a rule is refused with an error naming the rule and how to fix it,
and a key no section reads is refused rather than ignored.

| Key | What it sets |
|---|---|
| `kind_order` | Every item kind (`bug`, `maintenance`, `feature`) once, the one ranked first leading. |
| `daily_queue` | The day's queue: `maximum_point_budget_for_the_day`, and `slots`, each a `task_source_name` and its `slot_count`. |
| `awaiting_review_limit` | No new item starts while more of the owner's own open pull requests wait for review than this. |
| `size_buckets` | The size classes a change falls in, smallest first; see below. |
| `focus_areas` | Optional. The areas of work plans and items serve, each a `name`: why work is done, such as a degree or a product. |
| `weekly_targets` | Optional. A `focus_area_name` and the `least_point_share_of_the_week` its items take. The shares add up to 1 at most. Only `daily-list` below reads the other key, `most_point_share_of_the_week`, which may stand beside the least share or alone: keep it out of the site's policy. |
| `topics` | Optional. A subject within a focus area, such as a thesis chapter: a `name`, the `focus_area_name` it belongs to, and a `work_matcher` saying what marks work no plan item describes, such as someone else's pull request, as about it: `repositories`, `path_patterns` (globs over changed files), `labels` and `keywords`. |
| `writing_projects` | Optional. A long document: its `repository`, `target_page_count` and `bibliography_files` (BibTeX, relative to the repository's root). |

## Focus areas

A focus area is declared once, under `focus_areas`:

```yaml
focus_areas:
- name: research
- name: tooling
weekly_targets:
- focus_area_name: research
  least_point_share_of_the_week: 0.5
```

A weekly target or a topic naming an area the policy does not declare is refused, so a
misspelt name is never silently left unmet.

A plan names the areas it serves in `plan.yaml`'s `focus`, and an item may name one of its
own. Saving a plan refuses only a `focus` of the wrong shape. When the notes branch it
saves to holds the policy, the save also names every `focus` the policy does not declare,
and saves all the same. Across every repository of the hub, the same check is:

```bash
basstler recommender check-focus
```

It names every plan and item, across the hub's repositories, whose `focus` is an area the
policy does not declare, and exits with a status of its own when there is one.

## Commands

| Command | What it does |
|---|---|
| `basstler recommender show-policy` | Reads the registry's policy, checks it and prints it. |
| `basstler recommender check-focus` | Checks every hub plan's `focus` against the policy's focus areas. |
| `basstler recommender check-plan-focus <plan.yaml> --policy <file>` | Checks one plan's `focus` against a policy file. A plan save runs it. |
| `basstler recommender daily-list` | Experimental: writes one day's short list; see below. |
| `basstler recommender gather-state` | Experimental: writes down what became of each piece of work; see below. |
| `basstler recommender collect-answers` | Experimental: brings the page's answers into the private folder; see below. |
| `basstler recommender daily-page` | Experimental: writes the day's list as the page's documents; see below. |
| `basstler recommender morning` | Experimental: makes your day in one run; see [the short page](#the-short-page). |
| `basstler recommender draw-questions` | Experimental: draws pairs of work to compare two orders by. |
| `basstler recommender score-orders` | Experimental: scores every order by your answers. |
| `basstler recommender estimate-effort` | Experimental: tries guesses of a piece's size on finished work; see [Learning from the work so far](#experimental-learning-from-the-work-so-far). |
| `basstler recommender find-habits` | Experimental: looks for patterns in how work is started and ended. |

`show-policy` and `check-focus` take `--registry <owner/repository>`; without it they use
the registry the checkout's notes name.

## Experimental: a day's list by benefit

`daily-list` orders a published ranking anew by what you know of the work, inside weekly
shares. It fetches nothing and changes nothing the site publishes:

```bash
basstler recommender daily-list --recommendations recommendations.json \
  --private-folder ~/private-ranking --policy ~/daily-list-policy.yaml --output today.json
```

Give it a policy file of its own, a copy of `_priorities.yaml` with a
`most_point_share_of_the_week` for each area that must not take over. **Never add that key
to `_priorities.yaml` itself while a released basstler builds the site: releases without
it refuse the whole policy, and the ranking stops.** An area without the key has no cap.

`--day` picks another day than today and `--strategy` the order: `benefit`,
`equal-weights`, `today`, `smallest-first` or `random` (with `--seed`). Several take turns.

Your judgements are private: keep the folder and the written list outside every public
repository, and the list and the policy outside the folder. Each file of the folder is
optional, and a missing one means nothing is known; a file of any other name is a finding.
A file that breaks a rule is refused, naming the place. Work is named
`owner/repo:plan/item` or `owner/repo#12`, in any letter case. `benefits.json` and
`corrections.json` may name a whole plan, `owner/repo:plan`: its judgement holds for each
item without one of its own, and its `focus_area_name`, all that counts of its correction,
for each item to which neither a correction nor the plan's `focus` gives an area.

| File | What it holds |
|---|---|
| `problems.json` | Problems you met, each with its dated occurrences. |
| `benefits.json` | How much a piece of work helps `daily_work`, `phd`, `research` or `tools`, what that rests on, and optionally `judged_from`: `before_start` or `after_start`, the text it was judged from. The page shows you the reasons and counter arguments, so they say "you"; one that says "the owner" is refused. |
| `short-texts.json` | A short `title` and `reason` for a piece of `work`, the day they were `written_on` and what they were `written_from`; see [the short page](#the-short-page). |
| `session-judgements.json` | What a session judged of new work you had not: `sizes`, a `reason`, a `counter_argument` and a `focus_area_name`, with the day and the text it was judged from; and in `not_judged` the work it gave no answer about, and why. Only a Refresh of your hub page writes it. |
| `corrections.json` | The one focus area of a piece of work, its deadline, kind or size, or why it is set aside. `is_experiment_of_submitted_paper` marks an experiment for a paper you sent in already; the setting `paper_experiments` gives its area. `entry_id` names the entry somebody wrote on the page by hand about it, so an answer to that entry is about the work, whose own entry takes its place. |
| `preferences.json` | What you want more or less of, until a last day or until you change it. |
| `work-log.json` | What you answered "I did it" about, day by day. Only `collect-answers` writes it; merged work and reviews are counted without it. |
| `goals.json` | What you want done by a day: the works it takes, what to do first leading, the days kept free, its `result`, and whether it is `active`, `undecided` or `dropped`. Work no plan holds is named `extra:<id>`. |
| `held.json` | Work held until something is decided: `works` or a `goal`, `until` in words that complete "held until", and `asked_at`, the page that follows it. |
| `commitments.json` | The result and the day you want of a single piece of work. |
| `verdicts.json` | Work you closed with what you learned, which never comes back. |
| `extra-work.json` | Work no plan holds, such as a decision, reading or writing. It is ranked by the same rules. Reading is offered only just before the work it names in `needed_by`, and once `summary_url` links its summary. Writing is offered only for a goal or a result with a day. |
| `snoozed.json` | Work you put off, until a day or for good. |
| `wait-readings.json` | What a sentence of yours on what put off work waits for means: the `page_answer`, the `sentence` that was read, and the work it `returns_after`. Without that the sentence describes a rule of the list, which then decides. A reading no longer counts once you write another sentence. |
| `settings.json` | The rules you chose; see below. |
| `morning.json` | How `morning` works for you: your `time_zone`, without which the computer's own counts, the `landing_repositories` the work of their forks ends up in, and `skipped_plan_versions`, the commits whose saved plans are broken. |
| `problem.json`, `serves.json` | The problem your PhD solves, and which work serves it; see below. |
| `served.json` | The same for finished work, as `works`. One marked unsure is named and not counted. |
| `owner.json` | Your GitHub `accounts`; your `commit_emails` and `commit_names`, every address and name you write commits with; the `session_emails` and `session_names` an assistant writes commits with in your sessions; your `paper_repositories`, and `other_repositories`, each with its `focus_area_name`. Without an address or a name of yours no merged pull request counts as yours. |
| `work-notes.json` | What you noted with "I worked on something else". |
| `page-answers.json` | What you answered on the page that changes no other file. |
| `findings.json` | What was noticed about how you work. The page shows a new one each week. |
| `reviewed-work.json` | Which open work your review comments asked for: `work`, the `problem`, `link` (`sure` or `likely`), the `comments` and on how many `days`. |
| `counted-needs.json` | On how many `days` you named a `need`, by its `source`: `reviews` or `chats`. |
| `outside-work.json`, `outside-work-benefits.json`, `outside-work-waiting.json` | Work of repositories the ranking does not cover, whom it helps, and what of it waits for you. Only its help for `phd` and `tools` orders it. |
| `effort.json` | What finished work says of the effort of open work. Only what a finished piece usually took is read, for work whose size nothing says; no estimate was better than a plan's own size, which the page shows as a guess. |
| `observations.json` | What `gather-state` saw. Work whose plan calls it blocked, or records a blocker, stays off the list. |
| `shown.json` | The work and the questions the page showed on each day, and in `tasks` the points of what was to be done. `daily-page` and a Refresh of your hub page write it. |
| `issues.json` | Open issues with their labels and body, as GitHub's API returns them. |
| `weights.json` | What each feature counts, where it differs from the default. |
| `questions.json`, `question-key.json` | The pairs `draw-questions` drew, and what the orders say of them. |
| `comparisons.json` | Your answers. |

An invented example of each is in the folders `private`, `morning` and `phd-work` of
`test_support/basstler_testing/dataset/daily-list/`.

The points logged for the day already are taken off its budget. The list then takes its
entries one by one:

1. An area leaves the list for the week where a task would take it past its most share.
   Shares count against the planned week: the day's point budget times five working days.
2. The first place is for the area missing the most points of its least share this week.
3. Work due today or within the next fourteen days comes next, the nearest deadline
   leading, whatever its area.
4. Then the area behind its least share again, until it has what it needs on the day.
5. Next is an area with useful work whose fourteen days without any would run out before
   the next list.
6. Then one step towards something you aim at: the goal with the least time to spare gives
   it, and within a goal the work it names first. A goal that can no longer be met comes
   after every goal that can.
7. Then one half-finished piece, the one that helps most.
8. Then more steps, more half-finished pieces, and last new ideas, as many as the setting
   `new_work` lets in.

One place a day keeps a second goal of the same area moving, so that it does not starve
behind the first: where a task of your area's first goal is in the day, and the last day to
start another goal of that area is at most four weeks away or past, that goal's first step
that is ready gets a place. In a full day the last task of the first goal gives way, never
its first, one you began, one due soon or a priority issue; without such a task, or without
room in the day's points, nothing changes. While the first goal has work left that day,
listed or not, all later goals of the area together get one place and no more, also where
points stay free; only their work due soon still comes in. The rest of their work is left out
because "the earlier goal comes first". When an answer changes the day's list, no task gives way. A Refresh makes the list
anew, also later that day, so a task may give way then. The reason says "Keeps “…” moving.",
or names the work that waits for it.

An area served by 2, 4 or 5 gives what is due soon first, then what you aim at, then what is
half finished, and a new idea only without any of them. In all of them the order decides
between equals. The benefit order adds up a weighted value for each beneficiary, a near
deadline and your preferences. By default the effort and whether the work is started count so
little that they only part nearly equal work. How many items wait on it decides only between
equal sums.

Work shown on three working days without an answer or a sign that you worked on it rests for
a week, and the next of its kind takes its place. Its entry says so when it is back. It does
not rest once a goal it belongs to must begin now and can still be met. An area behind its
least share with nothing but resting work gets the piece it was longest without.

A list is never empty while something useful is ready. Its last resorts are, in this order:

1. new ideas, although `new_work` keeps them, and a finding says so;
2. the one question about work nobody judged;
3. ten minutes of deciding what comes next.

Work whose size nothing says counts what a finished piece usually took, by `effort.json`,
and the middle size of the sized work without that file. Its entry says so, such as "size
not known, usually 4 to 8 points". That guess never moves it in the order, where it stands
as the middle of the sized work does. A size the policy does not have is refused. Work judged to help none of the four
beneficiaries is not listed. Work not judged at all, or only as no help to some of them,
is never ordered: one such task a day is listed last, with a question that would settle
whether it helps. It is one with a near deadline if there is any, then one of the area
whose least share is furthest out of reach. The same work is asked about for the whole day,
until you answer or the work ends.
The published ranking names no focus area, so an area comes only from your corrections.

The findings name what the list cannot do:

- dated work left out, with its date and the reason;
- an area whose useful ready work counts fewer points than its least share still misses,
  with how many more of its tasks are not judged, wait or are set aside. The ranking names
  a waiting plan item by its pull request alone, so its area is unknown, and such work is
  counted apart;
- an area short of its least share whose useful ready work the list leaves out, and why:
  dated work comes first, another area comes first, an earlier goal of the area comes
  first, the list is full, or the work does not
  fit what is left of the day or of the area's most share. An area is given enough once it
  takes, on the day, an equal part of what it misses for each working day left of the week;
- a last week below its plan, and each area that ended it below its least share;
- an empty work log, one without an entry for more than three working days, and entries of
  a day after the one listed;
- names in the private folder that match no work of the ranking.

The published ranking holds only ready work and does not say what an item waits for. So a
deadline of work that is not ready is a finding, and does not move the steps before it:
give the step that is ready the deadline yourself.

In the written list, `ready_or_waiting` counts the work the ranking holds. Work that is
deferred, handed over or waits on your own work is not in the ranking and not counted.

### Your settings

`settings.json` holds each rule you chose, with `confirmed` once you did. A setting that is
missing has its recommended value. The two shares take the place of the policy's own.

| Setting | What it says | Recommended |
|---|---|---|
| `tools_most_share` | The most of a week for your own tools. | 0.3 |
| `phd_least_share` | The least of a week for your PhD. | 0.5 |
| `tools_scope` | What counts as your own tools: `all-tools`, `half` or `startup`. | `all-tools` |
| `phd_scope` | What counts for your PhD: `needed`, `all` or `writing`. | `needed` |
| `entries_a_day` | The most entries of a list. | 5 |
| `snooze_days` | How long "Not now" lasts without a day. | 7 |
| `new_work` | When a new idea may come in; see below. | `one_out_one_in` |
| `paper_experiments` | What experiments for a paper you sent in already count for: `phd` or `research_software`. | `phd` |
| `share_counts` | What fills a week's shares: `my_time` or `landed_work`. | `my_time` |

The tools are the policy's one area with a most share, the PhD its one area with a least
share.

Beside `settings`, the file may name `priority_issue_authors`, a list of GitHub logins such
as `["bakery-client"]`. An open issue one of them opened goes before all other work while
nobody or you are assigned to it, the oldest first, whether or not the shares have room for
it and anybody judged whom it helps. `gather-state` finds these issues in every repository
it reads, and so does a Refresh of your hub page.

An open pull request waits for you when it asks you for a review, when somebody else
answered last in each open conversation you began, or when the last comment of one names
you, as in `@you`. Then its entry is a review, also while it conflicts or its checks fail.
An answer a session posted under your account counts as somebody else's: it is told by its
form, so a long answer of your own, or one that names a commit, counts as a session's too.
With a conversation nobody answered yet, or where you spoke last in your own, the entry is a
session's to resume. Where a conversation a colleague began was answered from your side, or
only a colleague is asked for the review, it waits for them and stays off the list. A review
app is no colleague: what it remarked, also as the last one in a conversation, or that it
is asked for a review, changes nothing.
Your name in code, in a quote or in a mail address is no call, and a question to you stays
one, whoever speaks after it, until something under your account answers.

A task of yours that other work waits for, because you put that work off until the task is
done or a plan item depends on it, helps at least as much as that work and counts for its
goal, and its reason names it: "“…” waits for it." The value is that of the best piece it
frees, never a sum, and work that is held or dropped gives none. While it is not known what
you wait for, nothing is guessed: the day asks what you meant before questions that hold
off no work.

`my_time` is what you did yourself: work you said is done, your notes, the reviews you sent
(a quarter of the change, at least one point) and days with commits in a paper's repository
(half a day each). A task your list gave you to do counts by itself, with its points on the
list, on the day its pull request is merged, its issue is closed as completed, or its plan
says it is done. A pull request closed without a merge counts nothing. A review your list
gave you leaves the list and counts, with its points on the list, once you sent a review of
the newest commit: an approval, a request for changes or a comment you begin a thread
with; a reply alone is no review. A newer commit asks you again. A review counts once each
time a list gave it to you. Work counts once, also when you said before that it is done.
Work you dropped or handed over counts nothing when it is merged on a later day. Lists made before
`shown.json` had `tasks` count nothing this way. `landed_work` is each merged pull request
that is yours, by the lines somebody wrote. The page shows both.

A merged pull request is yours when one of your `accounts` opened it and you or an
assistant in your sessions wrote at least one of its commits. A colleague's commits alone
are not enough. Without `accounts`, only a commit of your own makes it
yours. The page and `gather-state` say how many have commits of an assistant alone.

### What counts for the PhD

With `phd_scope: needed` and a `serves.json`, work counts for the PhD when at least one of
these holds, and its entry says which:

1. `serves.json` names it: it serves a question of the problem in `problem.json`;
2. an active or undecided goal of the PhD's area names it;
3. other counted work that is still open cannot begin before it;
4. it is extra work of the PhD's area;
5. it is one of the `duties` of `serves.json`, which the PhD needs whatever its problem is.

Everything else judged to be of that area counts for the research software. Without a
`serves.json` the judged area decides, and the page's setting says so.

### Aimed, half finished, idea

Every open piece of work is in one of three states, however old it is:

| State | What it means |
|---|---|
| `aimed` | An active goal names it, you gave it a result and a day, or it has a deadline and must begin within fourteen days to meet it. |
| `half_finished` | You began it: a commit of its own, a pull request, a branch that exists, or your word. A status alone is not enough. |
| `idea` | Neither. A decision or a review about work that exists counts here too, says so, and is not held back by `new_work`. |

`new_work` in `settings.json` says when a new idea may come in:

| Value | When |
|---|---|
| `one_out_one_in` | One for each piece brought to an end since the last idea was begun. The default. |
| `goals_only` | Never. A day without anything you aim at or began shows a question or ten minutes of deciding instead. |
| `free` | Whenever it helps more than the half-finished work. |

A piece is brought to an end when it is certain to be finished, merged elsewhere or
replaced, when your work log names it, or when you close it with a verdict. The entry of a
new idea says why one is offered now, why this one, whom it helps, and what nobody knows.

A goal fits when its open points, after those its area has due earlier, can be done in the
working days left without its reserve at the pace its area really had: the points of finished
work a week, the middle one of the last eight full weeks. It is `tight` when only the planned
pace, the area's share of the week, brings it there, and `no` when neither does. When fewer
than four of those weeks finished work of the area, the pace is not known and the goal is never
said to fit; pieces nobody could find leave the answer open too. Each finding names both paces.
The last day to start is counted at the planned pace, so it is the latest one possible.

A goal whose day has passed aims no work any more, and the list asks what becomes of it: a new
day, an end with what came of it, or dropped. A goal that does not fit at the pace of the last
weeks, or at the planned one while that is not known, keeps its work aimed and takes no time
from later goals; the list asks what to leave out or by which other day.

Finished work counts by the lines its pull request changed, else by its plan's estimate, else
as work of unknown size does, and the list says how many sizes are guessed. It counts for the area its
plan gave it, or gives its work today. `paces` in the written list holds the pace of each area.
The work of an undecided goal is held, and the list asks you about the goal.
Work that an active goal names acts by that goal, whatever a dropped one says.

### What became of the work

```bash
basstler recommender gather-state --private-folder ~/private-ranking \
  --registry owner/repository --landing-repository owner/upstream
```

It reads the plans of the registry's hub with their history, the code repositories, the
repositories finished work ends up in, and the pull requests, and writes
`observations.json`. A source that cannot be read is named there with its problem, and what
was seen of it before stays.

A plan saved so badly that it cannot be read stops the run, naming its commit and file. Pass
that commit to `--skipped-plan-version` to go on without it; it is named among the problems.
When `observations.json` itself cannot be read, `--rebuild` makes it anew from the sources,
without what was seen of a source that cannot be read now. Every file is written whole or not
at all.

Work a plan save renames, or moves to another plan, keeps its past and your answers, and is
not counted as finished.

A sign that work is over is `certain` when a plan, a merge or all of its commits upstream
say so: the work leaves the list and is counted as hidden. It is `likely` when only a
sentence, a title or a closed pull request says so, when only a part of its branch landed, or
when what landed was reverted: the list asks you and does not offer the work, so the next
work takes its place. Without an answer for three days the work may be offered again.
A day found in a sentence never moves work either. Your corrections win both ways:
`still_open_on` overrides every sign first seen up to that day.

### A morning

Prepare once: the private folder with your files, a policy file of its own (see above), and
an `owner.json`. Then every morning has six steps. The commands never reach the page, so
steps 1 and 6 are done with the tools for the page's database.

**1. Copy the page's documents**, each to `~/page-now/<collection>/<id>.json`. The
collections are `today`, `recommendations`, `feedback`, `needs`, `pairs`, `pair_answers`,
`preferences`, `questions`, `question_answers`, `weeks`, `findings`, `finding_answers`,
`need_counts`, `settings`, `setting_answers` and `work_notes`.

- Start with an empty `~/page-now`, so that nothing of an earlier morning is left in it.
- `db_list` gives 100 documents a call. Call it again with `cursor` set to the `nextCursor`
  of the answer until that is empty.
- Write only the `data` of a document into its file. Keep its `version` in a list of your
  own for step 6.
- Write `~/page-now/export.json` last. It says how many documents each collection has and
  that no page of it is missing. A collection without documents is named too:

```json
{"collections": {
  "today": {"documents": 1, "nextCursor": null},
  "feedback": {"documents": 0, "nextCursor": null}
}}
```

Without this file, with a collection missing in it, or with another number of documents,
the commands stop before they write anything. So a part of the page is never taken for all
of it. On the very first morning there is no page yet: leave out step 2 and `--exported`.

**2. Collect the answers.** The day is today in `--time-zone`; `--day` names another.

```bash
basstler recommender collect-answers --private-folder ~/private-ranking \
  --policy ~/daily-list-policy.yaml --exported ~/page-now --pair-key ~/pairs/key.json \
  --time-zone Europe/Berlin
```

It prints a line for every answer: used and what it changed, not used and why, or taken
back. Running it again changes nothing.

**3. Look at what became of the work.** With some 300 open pull requests this takes two to
three minutes, and longer the first time, which also downloads the repositories.

```bash
basstler recommender gather-state --private-folder ~/private-ranking \
  --registry owner/repository --landing-repository owner/upstream
```

**4. Get the ranking**: `recommendations.json` lies at the root of the plan site.

**5. Make the list and the page's new documents.**

```bash
basstler recommender daily-list --private-folder ~/private-ranking \
  --policy ~/daily-list-policy.yaml --recommendations ~/recommendations.json \
  --day "$(TZ=Europe/Berlin date +%F)" --output ~/list.json
basstler recommender daily-page --private-folder ~/private-ranking \
  --policy ~/daily-list-policy.yaml --recommendations ~/recommendations.json \
  --daily-list ~/list.json --exported ~/page-now --output ~/page-new \
  --comparisons ~/pairs/documents.json --time-zone Europe/Berlin
```

**6. Copy the new documents to the page.** `~/page-new/manifest.json` names each document
as `new`, `changed`, `unchanged` or to `delete`, in the order to copy them.

- Keep that order. `today/list` is last. Send it in one call with the `recommendations`
  and `questions` before it: a call writes all or nothing, so the page never shows half a
  list.
- `db_write_files` takes 50 documents a call; send one call after the other. `set` a `new`
  or `changed` document, and `delete` one to be deleted with `db_write`.
- Give each document that exists its version of step 1 as `ifVersion`. A call that is
  refused has written nothing: read the document it names again and repeat the call.
- Never write to a collection of answers. Nothing in the manifest does.

An answer given while the morning runs is collected on the next one. That is why an entry
that left the list stays on the page for 14 days, and longer while it holds an answer that
was not read yet.

#### The comparisons

Two files belong to the pairs you are asked to compare. Both are lists, and `id` in the one
is the document's name in the other.

`--comparisons` holds what the page shows, in the order to ask:

```json
[{"path": "pairs/p001", "data": {
  "question": "Which of these would help you more, once it is done?",
  "left": {"title": "Print the menu", "text": "Guests see the dishes of the week."},
  "right": {"title": "Fix the oven", "text": "Bread is baked in the kitchen again."}}}]
```

`daily-page` writes the next twelve of them as a new `set` once you began the last one.

`--pair-key` holds which work each side is. The page never gets it:

```json
[{"id": "p001", "left": "owner/repo:menu/print", "right": "owner/repo#12",
  "repeats": null}]
```

`repeats` names an earlier pair that is asked again. Any other field is ignored, so
the lines of a `question-key.json` can be taken over once each has an `id`.

#### What becomes of an answer

| Answer | What becomes of it |
|---|---|
| A need | A problem of its own in `problems.json`, met on the day you wrote it. A likely match with a known problem is printed and never merged. A day it has to be ready by is the deadline of the work judged to solve it. |
| I needed this | The same for the problem the entry solves. |
| Not now | `snoozed.json`, until your day, for `snooze_days`, for good, or until other work is over. The last answer holds. |
| What does it wait for? | The work you name in `snoozed.json`: the entry comes back once that is merged or done. |
| I needed this, with a note such as "only a convenience" | The work is judged to help little from then on. |
| I worked on something else | `work-notes.json`: an hour is 1.5 points, half a day 6, a day 12. It is not counted again when a pull request of that day has the same text. |
| Wrong place in the list | Kept as you said it, in `page-answers.json`. |
| A sentence under an entry that asks something | `page-answers.json`. The work is not asked about again; it is judged by your sentence later. |
| I did it, on an entry to review, decide or read, or while its pull request is open | `work-log.json`, with its points. The same step of that work comes back after 7 days, and the work itself stays open. |
| I did it, on any other entry | `work-log.json`, and the work leaves the list. While its plan still calls it open, you are asked once after 7 days whether it is finished. |
| A wish | `preferences.json`. Without a last day it holds until you change it; after eight weeks you are asked once. |
| A comparison | `comparisons.json`. |
| What did you learn? | The missing sentence in `verdicts.json`. |
| A finding | Kept as you said it. |
| A setting | `settings.json`, confirmed. |
| Is it finished? | "Yes" sets the work aside. "No" and "partly" overrule every sign seen until then. |
| Is that a real date? | "Yes" makes the day a deadline. After "no" the day is not asked about again. |
| Do you go after this goal? | The goal is active or dropped from then on. `goals.json` itself stays as you wrote it. |
| What becomes of this goal? | A new day, or an end or a drop with your sentence. A goal that cannot be met gets another day, or your sentence on what to leave out. `goals.json` itself stays as you wrote it. |
| How does it end? | "Finish it" is a result by a day in `commitments.json`: the day you chose, else the proposed one. "Stop" takes your note as the verdict in `verdicts.json`; without a note the work stops too, and you are asked for the sentence. "Put it back" makes it an idea until somebody changes it again. |

What you settled is never deleted by a later run. A changed answer replaces only what that
answer said, and of two answers the later one holds. Only an answer with `undone: true`
takes something back, never one that is missing. Wishes, comparisons
and chosen settings are the exception: the page deletes them, so one that is gone was taken
back. A day is read only from a field for it: a day in a sentence is kept as you wrote it, and you are asked for the day.

An answer that cannot be read is named with its file, and all others are collected.

Answered questions stay on the page for good, so that you can still change the answer.

It asks at most two questions a day. One a week is how a begun piece ends that is not on
the list. The others are, in this order: work that seems to be over and would else be on the
list, goals whose day passed or that cannot be met, goals nobody decided on, other work that
seems to be over, and days only a sentence names. An open
question stays while there is reason to ask it, and one asked on three working days without an
answer rests for a week. What you answered is not asked again for four weeks.

### Comparing two orders

`draw-questions` first draws random pairs of work and then pairs the two orders disagree
on, in none of which one piece of work stands more than twice
(`--most-pairs-per-work`). Sixty questions therefore need at least sixty judged pieces of
work; with fewer, the pairs that disagree run out first. Decide on how many beforehand,
answer `questions.json` in `comparisons.json`, and open `question-key.json`, which says
what the orders say, only afterwards. `score-orders` then prints, for each kind of
question, how many were drawn, answered and left unanswered, and what became of every
answer given: counted, replaced by a later one about the same pair, or about no pair that
was drawn. The last are named in a finding and count nowhere. Names match in any letter
case, and a pair of one piece of work with itself is refused.

It then prints how often each order agrees with your answers to the random pairs, and for
the two orders two chances of answers as one-sided as yours if you sided with neither.
Both take what the two orders say from the key, so an answer keeps counting once its work
is finished or gone from the private folder; the other orders can only be given work that
is still there.

- against random orders of the same work, the one to read: answers about pairs that share
  a piece of work hang together, which such orders reproduce;
- by the sign test, which takes every answer as independent and so is too small when
  pairs share work.

Both commands take the work from `--work-file`, whose content `--compared-work` names:

| `--compared-work` | What the file holds |
|---|---|
| `published` | A `recommendations.json`; every file of the private folder counts. |
| `recorded`, `finished` | A JSON list of plan items, each with its `repository`, `plan`, `id`, `end` and `text_before_start`; `finished` takes only those whose `end` is `landed`. |

A recorded item is ordered only by what stood in its plan before its work began, how many
recorded items named it there as what they wait for, and its benefit judgements. A kind or
size it lacked then stays missing for every order, and an item already started when first
written down is left out. Judge the benefit of finished work from that text alone and say
so with `judged_from`: a `measured` judgement that does not is a finding, since it may
know how the work went.

`today` is the site's ranking and ignores every correction except setting work aside. On
recorded work it cannot see which work was started or reviewed, and it cannot tell apart
items that name neither kind nor size and that equally many others wait for. Two pieces of
work an order cannot tell apart are neither a disagreement nor a point for or against it.
`draw-questions` prints how many pairs that is for each order: where it is most of them,
the comparison says little about that order.

`equal-weights` counts every feature the same, one unit in a direction set beforehand, as
a baseline for your own weights.

### The daily page

`packages/recommender/src/basstler/recommender/trial_page/index.html` is one file that
runs as a private page with a database, on a phone and on a computer. It holds no data of
its own and only shows what the database's documents say. It has three parts:

- **Today**: the list, up to two questions, and, each opened with a tap, the week's
  shares, "I just needed something", "I worked on something else" and the comparisons.
  The first entry is open, with its kind of work, first step and goal. The others show
  title, kind, time and one reason until tapped.
- **Weeks**: one bar for each coming week, with a line at what the week holds and each
  goal's last day to start and deadline below the week it falls in. The same facts stand
  in words below the picture.
- **You**: how often each problem was met, the newest finding about how you work, your
  preferences and the settings.

A collection that is missing hides its part, or the part says that there is nothing yet.
One that cannot be read says so where it would show, and the list stays.

| Document | What the page shows of it |
|---|---|
| `today/list` | The day, the counts and the note, and optionally `states`, `shares` with `share_counts`, `sources`, `findings`, `half_finished` and `preferences_held_back`. |
| `recommendations/<id>` | One entry, optionally with `task_kind`, `links`, `state`, `goal`, `minutes`, `next_action`, `why_new`, `needed_first_for`, and `came_from` with its `problem` and `days`. |
| `questions/<id>` | A question of a `day`. The first two by `order` of the shown list's day are asked, and none of another day. |
| `weeks/plan` | The weeks' `capacity` and points for each area, the `goals`, `paces` and `paceOfAllAreas`. |
| `findings/<id>` | A finding of a `week`. The newest is asked about, the others are folded away. |
| `need_counts/<id>` | How often a problem was met, by `order`, and the `source` that counted it: `reviews`, `chats` or `page`. |
| `settings/<id>` | A value, its options and whether it is `confirmed`. |

At the top, the page says when the list of `today/list` is not today's, from the first look
of a new day by the clock of the device.

How the page reads some of the fields:

- `links` is a list of work, each with its `title`, `url` and `kind` (`plan_item`,
  `pull_request`, `issue`, `page` or `paper`), and with a `state` in words ready to show
  and `read_at` when that state was read. An entry shows them below its buttons, never
  behind a fold. A question, a group in `hidden`, a week, a goal and the `openWork` of a
  need can have them too; `half_finished` of `today/list` and `needed_first_for` are such
  lists, where a plain title is also allowed. Leave out a state that was not read. The
  line below the links tells the oldest `read_at`.
- `task_kind` is `build`, `review`, `read`, `write`, `experiment`, `decide` or `answer`.
  An entry without it shows the older field `kind`.
- A question of the kind `waits_for` asks which work an entry put off waits for. It has
  `links`, whose first is that work, and `returns_after` with the `event` (`merged` or
  `done`) and perhaps the `pull_request_number`. Without `options` the page offers `yes`,
  `another` with the work in `note`, and `day` with the `day`. With the `event` `asked` only
  you can tell; where it has a `work` too, both were put off for each other, and `yes`
  brings the one asked about back.
- `preferences_held_back` lists each `preference` that a limit holds back, by its
  identifier, with the reason as `text` and the identifier of the `setting` to change.
- A preference without `until`, or with an empty one, counts until it is ended.
- The comparisons are asked `set` by `set`, starting with the newest that has an answer.
  Write the next set ahead: it shows once the last one is answered. After 12 answers in a
  day the page asks no more until the next.
- In `shares`, `planned` is the points still to come, on top of `done`. `least` and `most`
  are points as well, not parts of a whole.
- A share is told in one sentence. An amount is rounded to one decimal before it is
  compared with a limit, so one just at its limit is told as reached.
- `share_counts` names the number the limits use: `my_time`, what you did yourself, or
  `landed_work`, all finished work, also by sessions. Each share then holds the points of
  both, `null` when not known, and `done` can be left out. The page shows both and says
  that your own time is a low estimate.
- In `sources`, `read_at` is the last time the source *was* read, `null` when it never
  was. A source that was not read this time is named below the list with the day its facts
  are from, or as never read. Without `sources` the page says that it does not know.
- In `goal`, `days_left` is shown as given. `fits` is `yes`, `tight` or `no` at the pace of
  the last weeks; with `null` the page says "pace not known". `fitsAsPlanned`, in the
  goals of `weeks/plan`, is the same at the planned pace.
- A pace has the `area`, the points `planned` for a week, and `finished` with the `middle`,
  `lowest` and `highest` week, or `null` when it is not known.
- `states` counts all open work: `aimed`, `half_finished` and `idea`. The `state` of an
  entry is one of these.
- `came_from` holds the `url` and `day` of each review that named the entry's problem. One
  whose `certainty` is `likely` is shown as "maybe" and not counted as certain.
- `next_action` is one sentence that says what to do now. It stands on the entry and again
  above the command, and opens the `url` of the entry's `start` or else its first link.
  Without it the entry shows the text of its `start` as the first step.
- `needs` of a question's option is `day` or `sentence`: the answer is stored only with
  one. `proposed_day` of the question is taken with the first tap and can be changed.
  Where `needs` is missing, an end (`close`, `stop`, `ended`, `dropped`, `leave_out`) asks
  for a sentence and a date (`finish`, `new_day`, `other_day`, `not_before`) for a day.
  In a question about what an entry waits for, `work` and `return_day` do the same.
- An answer to a question of the kind `finished` is recommended only beside a `proof`.
- An area, a reason for hiding work and a `confidence` are shown as they are written.

The page stores an answer in a document named after what it answers:

| Document | What it holds |
|---|---|
| `question_answers/<id>` | `option`, perhaps `note` or `day`, `at`, `changedAt` |
| `finding_answers/<id>` | `answer`, perhaps `note`, `at`, `changedAt` |
| `setting_answers/<id>` | `value`, `at`, `changedAt` |

Work no plan or repository shows is noted with "I worked on something else" as
`work_notes/<id>`: `day`, `area` (`phd`, `research_software`, `own_tools`, `other`),
`kind` (`read`, `write`, `experiment`, `meeting`, `build`, `other`), `length` (`hour`,
`half_day`, `day`), perhaps `text`, `at` and `changedAt`. The page shows those of the last
seven days. `noted` in a share says how many of its `done` points come from such notes.

"I did it" and "Not now" exclude each other. The later one is stored in `feedback/<id>`
with `replaces`, the `action` and `detail` of the one it took the place of, which gets
`undone: true`. Undoing the later one gives the earlier one again. When two devices leave
both standing, the one with the later `changedAt` counts.

After an undo the document stays, with `undone: true`: read it as no answer. An answer
given again takes that mark away, and one to a comparison then has `again: true`. When
two devices answer, the later tap counts, and the device whose answer does not count says
so. Of two answers to a comparison the first stands, until it is undone. A `note` or `day` that is `null` is none.
A need noted on the page has `readyBy` when it has to be ready by a day. An entry put off
until a day the reader chose has `until: "day"` and that day as `untilDay`.

An empty document is one that a device was about to write: read it as no answer. A setting
says "recommended value, not confirmed" until its document says `confirmed` or a value was
tapped. Once the document is confirmed with the tapped value, there is no undo left, only
another choice.

### The short page

One page with your day and everything else that is ready, in few words. Each task has one
button.

```bash
basstler recommender hub-page --daily-list list.json --recommendations recommendations.json \
  --private-folder private --policy _priorities.yaml --time-zone Europe/Berlin \
  --output day.html
```

Open `day.html` on any device; it needs no server and no network. It is private: the
command refuses to write it inside a built site, and no published page holds any of it.
Never build a site into a folder that already holds this page: nothing stops that build,
and a deploy would publish the page with it.

On your own computer the plan site shows the same day and keeps your answers:

```bash
basstler plan-site serve --private-folder ~/private-ranking
```

- Give the folder a policy of its own as `_priorities.yaml`; without one the registry's
  counts. `install-service` takes the same option.
- **Refresh** makes the day: it collects your answers, looks at the state of the work,
  ranks, chooses the list and builds the page. It looks at everything once a day, which
  takes long, and otherwise again at the work your lists held that is not over and at the
  work of no plan the page showed last. If a step fails, the old list stays and one line
  says that there is no new one, with the step and the reason under **Why**.
- The day makes itself: when the folder holds no list for today, `serve` runs the same
  build on its own, as it starts or when you open a page after midnight. The old list can
  be used meanwhile, and what you answer on it counts for the new one too. It tries once a
  day; if that fails, the page says so and **Refresh** tries again. Where GitHub could not
  be reached, or only the registry may hold the policy and cannot be read, a page opened
  five minutes later asks again. During the day only **Refresh** and your answers change the
  list; a Refresh that fails leaves the list of that day, and the page says from when it is.
- The terminal and the page show each step of a build, with how many repositories and plans
  are done. Before the first build is ready, a small page shows the steps and turns into
  the site. A build never waits for a password: git fails at once, and the rest is built.
  One line on the page says how many repositories could not be read, and **Why** opens their
  names, each with the first sentence of its cause.
- Before it chooses the list, a Refresh asks the program `claude`, if it is on the `PATH`,
  once about ready work nobody judged and its plans: whom each piece helps, how much, and
  its area. It asks about at most 25, the nearest deadline first, and sends their titles
  and notes, your `problem.json` and six of your judgements. The answer counts as an
  opinion, after `benefits.json` and your corrections, until the title or the notes change.
  Without an answer the day is made all the same, and one line says why; what failed is
  asked about again on the next day.
- **Later** stores the answer and leaves one line with **Undo**, which takes it back. So do
  the options of a question: work you **Keep** is not asked about for eight weeks, and work
  you **Drop** is gone from the page. Nothing is closed on GitHub.
- **Done** is there only for work in `extra-work.json`, which no plan and no GitHub page
  shows as finished. It asks for a link or one sentence on what came of it, and stores
  nothing without. Its points count from the next refresh. Work of no plan that builds
  nothing, such as something to read, has it too unless a refresh can see its end.
- The title of a question names its answers, and the line after an answer says what it did.
- Every one of these answers changes the day on the page within a few seconds, without a
  refresh: the other tasks keep their places, and another task comes in after them, chosen
  by the same rules from what the last refresh saw. **Undo** gives the day back as it was.
  Where nothing fits, one line says why the place stays free. If the day cannot be chosen
  again, the answer is kept and the line says to press **Refresh**. What a day is chosen
  from is kept in `hub-page/refreshed/` of the private folder.
- On a page opened again, **Answered today** under the day's tasks holds the answers to what the
  page no longer shows, each with **Undo**, until the day ends.
- The page names the day of its list, and says so once that day is over.
- Its points count what you did today too: "4 done and 8 listed of 12 points".
  A task with a time shows its points beside it, so that the tasks add up to the day.
- **Why these?** under the day says what the run itself recorded: what each area with a
  share has of its week, which rule listed each task, and why two pieces of work are left
  out, what you put off first and then what helps most. The startup line says that issues
  of `priority_issue_authors` go first, how many are listed and how many repositories could
  not be read.
- **More** and **Less** beside an area store a wish that each refresh uses. A new wish ends
  the older one for that area, and **Undo** only removes the new one. The line shown after
  a press says so when the wish moves no task yet.
- **What would you change?** takes any number of sentences, each with **Undo**. No rule uses
  them: `basstler recommender collect-answers` prints them.
- `basstler recommender morning --private-folder ~/private-ranking --output day.html` runs
  the same steps in a terminal. Its file has no buttons to answer, for nothing keeps them.

The button copies a command or a request, and a line says in which session to paste it. A
reading opens its page. A review's chip opens its pull request, and its button is Review ▾.

A task shows at most 25 words, its reason at most 8. `short-texts.json` holds the short
titles and reasons:

```json
{"texts": [{"work": "owner/repo:garden/raised-beds", "title": "Build the raised beds",
            "reason": "The seedlings need them in April.", "written_on": "2030-01-20",
            "written_from": "Raised beds along the wall\ndaily_work, some: The soil is too wet."}]}
```

`written_from` is the title of the work, then a line `beneficiary, size: reason` for each
of its judgements. Once either changes, the text is no longer used and a rule makes one. A
reason over 8 words, or a title and reason over 17 together, is refused, naming the work.

## Experimental: learning from the work so far

Two commands read the history of the plans, the merged pull requests and the lists of
issues and pull requests, and write what they find into the private folder, never into a
repository:

```bash
basstler recommender find-habits --private-folder ~/private-ranking \
  --policy ~/daily-list-policy.yaml --registry owner/repository \
  --landing-repository upstream-owner/repository
```

`estimate-effort` takes the same options. What a piece *took* is the number of lines
written by hand in its merged pull request, as the points of its size bucket. Lock files,
generated files, data and moved lines are left out. Thinking, reading, meetings, hours and
work that was thrown away are not seen.

| File | What it holds |
|---|---|
| `effort.json` | How close each rule came when it guessed finished work from work that had landed before: the plan's own size, the middle of similar work, and always the same size. Also what a finished piece of a plan usually took, and each size a plan named beside what the piece took. |
| `findings.json` | The patterns found, bringing work to an end first. Each says what it rests on, what else could explain it and one thing to try, with links to the work it is about. |

Open work gets an estimate (`works`) only when similar work guessed closer than every one
answer for all, by at least a tenth of a size on average. Otherwise the list stays empty:
an estimate would then only repeat what is usual.

A merged pull request counts as yours by the rule of the daily list, from `owner.json`.
Without that file none does, and the command says so. Shares are counted by points in every
repository alike.

Most patterns the past does not show are left out. Whether new things begin elsewhere when
a piece goes quiet is told either way: it is "not shown" unless there were half as many
more again as on ordinary days and chance alone would seldom give that. A finding resting
on fewer than twenty cases is `observed`, never `measured`. A piece counts as started once
its plan or a commit of its branch says so, and as ended once it landed, left every plan,
or its pull request was closed without merging. New things count wherever they appear: a
plan, a piece, an issue or a pull request, in every plan and repository that can be read.
A source that cannot be read is named when the command runs.

## Size buckets

Effort is counted in points, never in items. A size bucket is a size class of a change,
like a T-shirt size: a `name`, the `points` a change in it counts for, and
`most_changed_lines`, the most added and deleted lines a change in it has. A change falls
in the first bucket it fits. The last bucket has no `most_changed_lines`, so every change
falls in one, each other bucket ends above the one before it, and each bucket counts more
points than the one before it.

```yaml
size_buckets:
- name: S
  most_changed_lines: 50
  points: 1
- name: M
  most_changed_lines: 200
  points: 2
- name: XL
  points: 8
```

A change of 120 lines is an `M` and counts 2 points toward the day's budget and the
week's targets.
