# Recommender: what to work on next

The recommender decides what to implement and in which order, across every plan of every
repository a plan hub lists. It is a personal feature of the plan site: each person ranks
by a policy they keep themselves, or by the default one until they write it. It is not part
of a project's playbook, which configures a repository's hooks, skills and tools for
everyone who works on it.

## How it is built

| Part | Where | What it does |
|---|---|---|
| The engine | `basstler-recommender` (`basstler.recommender`) | The policy model, the task sources and the ranking. It reads plans through basstler-plan and pull requests through basstler-github, and knows nothing of the site or of a playbook. |
| The site | `basstler-hub` (`basstler.plan_site`) | Reads the policy from the registry's notes, runs the ranking in the site build, publishes its result and mounts the `basstler recommender` commands. |

The engine installs with basstler, and every build of the plan site ranks what to work on
next.

## The ranking

The site build ranks what you can act on now, across every repository the hub lists. Each
thing to do is a task, and a task source draws it:

| Task source | What it draws |
|---|---|
| `pull-request-stage` | A plan item's open pull request that needs you. The stages are, in order: resolve its conflicts, fix its failing checks, answer its unresolved review threads, review a draft yourself and mark it ready, test it yourself and merge it when no check tested it, merge it. In a fork, a pull request the card's Contribute button can open upstream is to be contributed instead of merged, once no check of it is running. The first stage that applies is the task. |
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

1. A pull request that only needs merging or contributing upstream comes first, since
   that takes no effort.
2. The policy's `kind_order`. A task whose item names no kind comes after every kind.
3. Moving an open pull request on comes before starting an item or taking an issue.
4. An open pull request that already has a review comes before one that has none.
5. Higher leverage first. A task's leverage is the number of items still to be done that
   wait on its item, directly or through other items, in any plan of the same repository.
   An item waits on the items its `depends_on` names. If its open pull request merges into
   the branch of another item's open pull request, it waits on that item too.
   A done or deferred item does not count. Nothing is written in `plan.yaml` for it.
6. The smaller size bucket first. A task that is not sized comes last.

One rule overrides them: a task on a stacked pull request comes after the tasks of the
pull requests under it, and a day does not take it before them. While none of those needs
you, such as one waiting for review upstream, it ranks as any other.

The size of a task is the bucket holding the lines its open pull request adds and deletes.
Before there is a pull request, the size is the bucket the item's own `size` names in
`plan.yaml`. A task counts its bucket's points; merging, contributing upstream and a task
that is not sized count none.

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

The build writes the result to `recommendations.json` at the site's root. Its `origin` says
whom the work was ranked for (the GitHub account's number), by which release of basstler,
from which repositories and plans, whether each repository is public or private, and what
could not be read: a repository, a plan, a whole listing of issues or review threads, or
the threads of a pull request after its first 100 when those are all resolved. Of
a repository that is not public, or may not be, that pull request's number is left out. A
pull request whose changed lines cannot be read is still ranked, without a size, and one
whose checks cannot be read stops the build. The account is the one the build reads GitHub
with, so an organisation's published site built with a person's token names that person by
number. Each of its `tasks` names its `work`, as `owner/repo:plan/item` or
`owner/repo#12`, and the `focus_areas` it serves.

Its `refill` holds what a reader needs to fill the diverse day again without some of the
work: the `rules`, which are the policy's `slots` and `weekly_targets`; each task that is
stacked on another (`stacked_work`); and the names of all the work that is not finished
(`unfinished_work`), deferred and waiting work included. On a published site nothing in
`refill` comes from a repository that is not public. So `rules` is `null` when the
repository holding your policy is private, or when GitHub did not say who can read it. The
default policy, which basstler ships, is always shown. The site on your own computer always
holds the rules.

The hub shows the ranking:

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

The site also has a page at `copy/` for a surface that can open a link but not copy text,
such as a widget on a phone. It shows the command that stands URL-encoded after the `#` of
its address, as in `<site>/copy/#%2Fplan-item-kickoff%20my-plan%20my-item`, with a button
that copies it. A browser never sends that part of an address to a server.

The page at `open/` does the same for a surface that may not link claude.ai: with the last
part of a Claude artifact's address after the `#`, as in `<site>/open/#<identifier>`, it
shows a button that opens the artifact. A private artifact stays private.

The build also writes `phone-widget.json`, a file of a few KB for a surface that may not
fetch the whole ranking, such as a widget on a phone. It holds the build time (`at`), the
first five tasks of the diverse day (`tasks`: a `title` of at most 100 characters, the
repository's name as `place`, what you do next as `time`, and one button in `actions`), how
much work is `waiting`, links to the Recommended tab (`more` and `home`) and, when something
is ready to merge, how many tasks are (`insight`). The widget fits the texts into its own
size. A button opens the item's card, else the Recommended tab, never GitHub. The file
is made from the published ranking, so it covers only what the site publishes. It names
a task that starts new work also over the review limit; the hub then holds its button
back.

Beside "committed items waiting on it", a task shows "can start once this lands": how many
of those items cannot start yet, and can once its work lands. They are not started, have
neither a blocker nor an open pull request, and everything else their `depends_on` names is
ready to build on. A task that is ready to build on itself holds none of them. The number
does not order the tasks.

The hub reads `recommendations.json` past every cache when it opens, and offers the newer
ranking when the file is newer than the page. Refresh waits for a newer ranking and then
shows it; it starts no build on the published site. The site served on your own computer
(`basstler plan-site serve`) ranks too, private repositories included, and its Refresh builds
the site anew first. The published site ranks only the public repositories it publishes.

## The policy file

Every rule the ranking follows comes from one file, `_priorities.yaml`, in the plans
directory of the notes branch of a person's own registry, next to `_hub.yaml`. The
recommender itself names no repository, plan, topic or focus area.

Until that file exists, the ranking follows the default policy basstler ships
([`default-priorities.yaml`](https://github.com/KAOS-public/basstler/blob/main/packages/recommender/src/basstler/recommender/default-priorities.yaml)),
and the hub says so. It declares no focus areas, so it never reports a `focus` as
undeclared, nor a `size` that names none of its buckets. Your own file replaces it whole:
nothing of the default is merged in. To start from the default, print it with
`basstler recommender show-policy` and save it as your file. Once the file is yours, declare your
`focus_areas` in it, or `basstler recommender check-focus` reports each `focus`, and size
items by its bucket names, or the ranking reports each other `size`. Your file is read from
the registry's notes, so a site served without a registry always ranks by the default.

A policy that breaks a rule is refused with an error naming the rule and how to fix it,
and a key no section reads is refused rather than ignored.

| Key | What it sets |
|---|---|
| `kind_order` | Every item kind (`bug`, `maintenance`, `feature`) once, the one ranked first leading. |
| `daily_queue` | The day's queue: `maximum_point_budget_for_the_day`, and `slots`, each a `task_source_name` and its `slot_count`. |
| `awaiting_review_limit` | No new item starts while more of the owner's own open pull requests wait for review than this. |
| `size_buckets` | The size classes a change falls in, smallest first; see below. |
| `focus_areas` | Optional. The areas of work plans and items serve, each a `name`: why work is done, such as a degree or a product. |
| `weekly_targets` | Optional. A `focus_area_name` and the `least_point_share_of_the_week` its items take. The shares add up to 1 at most. |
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
| `basstler recommender next` | Prints the diverse day's tasks from the ranking the published site holds, each with the command or the page that takes it up, and first what could not be read, so tasks may be missing. |
| `basstler recommender put-off <work>` | Leaves a task out of your day [until a day, or until other work is over](#putting-a-task-off). |
| `basstler recommender undo <work>` | Puts a task you put off back on the list. |
| `basstler recommender show-policy` | Reads the registry's policy, checks it and prints it. Prints the default when the registry holds no policy or no registry is named. |
| `basstler recommender check-focus` | Checks every hub plan's `focus` against the policy's focus areas. |
| `basstler recommender check-plan-focus <plan.yaml> --policy <file>` | Checks one plan's `focus` against a policy file. A plan save runs it. |

`next`, `put-off`, `show-policy` and `check-focus` take `--registry <owner/repository>`;
without it they use the registry the checkout's notes name.

`next --ranking <file>` reads the `recommendations.json` a site build wrote in that file,
in place of the published one.

`next` leaves out the work your [log of answers](#the-log-of-answers) puts off now.
`--answers-folder <folder>` reads the log in another folder, as `put-off` and `undo` do. The
next task takes the free place by the same rules: the slots, the budget and the weekly
shares. After the tasks, one line for each task put off says until when. Work in the log
that is no longer ranked is not mentioned. The place stays empty, and `next` says why, in
two cases: an older release made the ranking, or the site does not show the rules of your
policy, as the repository of your notes is not known to be public. Without a log nothing
changes.

`next` refuses a ranking an older release made, which does not say what was read for it.
Build the site again: it uses the current release, started from a checkout of the registry
with `"${BASSTLER_PYTHON}" -m basstler.plan_site.build_start`.

## The day for other programs

`basstler recommender next --json` prints the same day as one JSON object, of the
published ranking or of a file's:

```bash
basstler recommender next --ranking site/recommendations.json --json
```

| Part | What it holds |
|---|---|
| `day`, `ranked_at` | When the work was ranked, with its zone, and the day of that moment in the same zone: UTC on a published site, so near midnight it can differ from your own day. |
| `origin` | For whom it was ranked (`account_id`) and by which release, every repository read with its `visibility` and plans, and as `unread` what could not be read: the `repository`, the `plan_id` or `null` when it is no single plan, the `reason`, and the `listing` that was not read whole, such as `issues` or `review threads`, or `null` when it is all of the repository or a plan. While `unread` is not empty, tasks may be missing. |
| `tasks`, `next_tasks` | The day's tasks in order, and the ten ranked first after them. A task's `work` is the name it keeps while its title changes, `owner/repo:plan/item` or `owner/repo#12`; `repositories` are its own and each other its texts name by an address or as `owner/repo#12`, a repository of `origin` also as `owner/repo` alone; `offer` holds a `command`, a `url`, or in `held_back_because` why it has to wait; `pull_request_url` is set whenever the task is a pull request or its plan item has an open one, whichever `state` the task is in. |
| `point_budget`, `listed_points` | The day's budget and what its tasks add up to. |
| `awaiting_review`, `waiting_count` | The pull requests waiting for review against the policy's limit, and how much work waits at all. |
| `findings`, `policy_notice` | What to fix, and that the default policy ranked the work. |

Once a log of answers is read, the object always holds two parts more, also when
nothing is put off. Its shape is then
[`answered-day-list.schema.json`](https://github.com/KAOS-public/basstler/blob/main/packages/recommender/src/basstler/recommender/answered-day-list.schema.json):

| Part | What it holds |
|---|---|
| `put_off` | Each ranked task left out: its `title`, its `repository`, and the `answer` of the log that put it off. |
| `unfilled_because` | Why the place of a task put off stays empty, or `null`. |

Without a log the shape is
[`day-list.schema.json`](https://github.com/KAOS-public/basstler/blob/main/packages/recommender/src/basstler/recommender/day-list.schema.json),
or `DayList` of `basstler.recommender.day_list` in Python. A new field keeps
`schema_version`, so ignore fields you do not know. One removed or changed raises it: when
the number is higher than the one you know, update rather than read the list in part. The
schema lists the values of `kind`, `state`, `visibility` and `owner_step`, and a release may
add one without a new `schema_version`: show a value you do not know as plain text. `size`
is the name of one of the policy's own [size buckets](#size-buckets), so it is any text. Read
this object rather than `recommendations.json`, which belongs to one release of the site.

## Putting a task off

```bash
basstler recommender put-off acme/widgets:faster-widgets/cache-lookup --until 2030-03-06
basstler recommender put-off acme/widgets#12 --until-over acme/widgets:faster-widgets/cache-lookup
basstler recommender undo acme/widgets#12
```

Name the work as `next --json` does in its field `work`. A name the list does not know is
refused, with the names most like it. Give one of the two ends:

- `--until <day>`: the task is back at the start of that day, in your computer's time zone.
  The day has to be after today, and before the last one a calendar holds, 9999-12-31.
- `--until-over <work>`: the task is back once the other work is over.

`undo` brings the task back at once, also when you put it off several times.

Your answers are kept in `basstler/recommender/answers.json` in your configuration
directory, which is `~/.config` unless `XDG_CONFIG_HOME` names another. A site build never
reads them. To keep them elsewhere, give all three commands the same `--answers-folder
<folder>`; `put-off` makes the folder when it is missing.

Your answers are yours alone. On Linux and macOS only you can read the log, and a folder that
`put-off` made. And `put-off` and `undo` refuse to write the log into a git checkout or a bare
repository when one of its remotes is a public repository, or when it cannot be read that
each is a private one on GitHub. What counts is where the log really lies: when
`answers.json` is a link, that is the place it leads to.

`put-off` reads the published ranking to know what work there is. `--ranking <file>` reads
the file of a site build instead.

## The log of answers

What you answer about your work is kept as a log: one JSON file, which
other programs may write and read too. Nothing is ever deleted from it. An answer
that no longer holds is taken back by a further answer.

```json
{
  "schema_version": 1,
  "answers": [
    {
      "answer_id": "6f1d2c1e-3a44-4f0e-9d61-0c8f6b1d7a01",
      "work": "acme/widgets:faster-widgets/cache-lookup",
      "answered_at": "2030-03-04T08:15:00+01:00",
      "back_at": "2030-03-06T00:00:00+01:00",
      "kind": "put_off_until_day"
    }
  ]
}
```

| Part of an answer | What it holds |
|---|---|
| `answer_id` | A UUID of its own. |
| `work` | The work it is about, by the name the day's JSON gives it: `owner/repo:plan/item` or `owner/repo#12`. An item without an `id` goes by its branch, so its name may hold more `/`. |
| `answered_at` | When you answered, with the time zone. |
| `kind` | What you answered; see below. |

| `kind` | What it means | What else it holds |
|---|---|---|
| `put_off_until_day` | The work is left out until a day. | `back_at`: the start of that day in your time zone. |
| `put_off_until_over` | The work is left out until other work is over: a plan item that is done or gone, an issue that is closed. While that cannot be read, the work stays left out. | `awaited_work`: the name of the other work. |
| `taken_back` | An earlier answer no longer holds. | `taken_back_id`: the `answer_id` of that answer. |

When several answers put off the same work, the latest one that was not taken back decides.
So once you take back the latest, the one before it holds again. `undo` takes back all of
them. An answer of the kind `taken_back` cannot be taken back: to put the work off again, add
a new answer.

The schema is
[`answer-log.schema.json`](https://github.com/KAOS-public/basstler/blob/main/packages/recommender/src/basstler/recommender/answer-log.schema.json),
or `AnswerLog` of `basstler.recommender.work_answer` in Python. A later release may add a
`kind` without a new `schema_version`. A release refuses a log that holds a `kind` or a key
it does not know, and leaves the file as it is.

`put-off` and `undo` lock the file `answers.json.lock` beside the log while they write, and
replace the log as a whole. A program that writes to the same file should do the same, as
`AnswerStore` of `basstler.recommender.answer_store` does in Python. The lock is `flock`,
and on Windows one byte at position 2^30 of the lock's file.

When `put-off` or `undo` is killed halfway, the log stays as it was, but an unfinished copy
may stay beside it, in a folder named `.unfinished-` and some letters that only you can read.
You may delete it.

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
