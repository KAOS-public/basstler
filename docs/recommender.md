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
| `issue` | An open issue that nobody else is assigned to: yours or someone else's, unassigned or assigned to you. An issue a plan is tracked in is left out. It ranks as a `bug`. |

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
pull request where there is one. A blocked item without an open pull request whose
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
about it. Once more pull requests wait for review than the limit allows, a task that starts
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
| `basstler recommender draw-questions` | Experimental: draws pairs of work to compare two orders by. |
| `basstler recommender score-orders` | Experimental: scores every order by your answers. |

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
`owner/repo:plan/item` or `owner/repo#12`, in any letter case.

| File | What it holds |
|---|---|
| `problems.json` | Problems you met, each with its dated occurrences. |
| `benefits.json` | How much a piece of work helps `daily_work`, `phd`, `research` or `tools`, what that rests on, and optionally `judged_from`: `before_start` or `after_start`, the text it was judged from. |
| `corrections.json` | The one focus area of a piece of work, its deadline, kind or size, or why it is set aside. |
| `preferences.json` | What you want more or less of, until a last day. |
| `work-log.json` | The points done for each focus area, day by day. |
| `issues.json` | Open issues with their labels and body, as GitHub's API returns them. |
| `weights.json` | What each feature counts, where it differs from the default. |
| `questions.json`, `question-key.json` | The pairs `draw-questions` drew, and what the orders say of them. |
| `comparisons.json` | Your answers. |

An invented example of each is in
`test_support/basstler_testing/dataset/daily-list/private/`.

The points logged for the day already are taken off its budget. The list then takes its
entries one by one:

1. An area leaves the list for the week where a task would take it past its most share.
   Shares count against the planned week: the day's point budget times five working days.
2. Work due today or within the next fourteen days comes first, the nearest deadline
   leading, whatever its area.
3. Next is an area with useful work whose fourteen days without any would run out before
   the next list, then the area missing the most points of its least share.
4. Within the area, the order decides. The benefit order adds up a weighted value for each
   beneficiary, a near deadline and your preferences. By default the effort and whether
   the work is started count so little that they only part nearly equal work. How many
   items wait on it decides only between equal sums.

Work whose size nothing says counts as the middle size of the sized work, and its entry
says so. A size the policy does not have is refused. Work judged to help none of the four
beneficiaries is not listed. Work not judged at all, or only as no help to some of them,
is never ordered: one such task a day is listed last, with a question that would settle
whether it helps. It is one with a near deadline if there is any, then one of the area
whose least share is furthest out of reach.
The published ranking names no focus area, so an area comes only from your corrections.

The findings name what the list cannot do:

- dated work left out, with its date and the reason;
- an area whose useful ready work counts fewer points than its least share still misses,
  with how many more of its tasks are not judged, wait or are set aside. The ranking names
  a waiting plan item by its pull request alone, so its area is unknown, and such work is
  counted apart;
- an area short of its least share whose useful ready work the list leaves out, and why:
  dated work comes first, another area comes first, the list already holds its most
  tasks, or the work does not fit what is left of the day or of the area's most share. An
  area is given enough once it takes, on the
  day, an equal part of what it misses for each working day left of the week;
- a last week below its plan, and each area that ended it below its least share;
- an empty work log, one without an entry for more than three working days, and entries of
  a day after the one listed;
- names in the private folder that match no work of the ranking.

The published ranking holds only ready work and does not say what an item waits for. So a
deadline of work that is not ready is a finding, and does not move the steps before it:
give the step that is ready the deadline yourself.

In the written list, `ready_or_waiting` counts the work the ranking holds. Work that is
deferred, handed over or waits on your own work is not in the ranking and not counted.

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
| `today/list` | The day, the counts and the note, and optionally `states`, `shares`, `sources`, `findings`, `half_finished` and `preferences_held_back`. |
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
  `another` with the work in `note`, and `day` with the `day`.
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
