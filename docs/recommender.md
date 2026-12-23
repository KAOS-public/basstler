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
| `pull-request-stage` | A plan item's open pull request that needs you. The stages are, in order: resolve its conflicts, fix its failing checks, answer its unresolved review threads, review a draft yourself and mark it ready, merge it. The first stage that applies is the task. |
| `startable-item` | A plan item that is not started, has no open pull request, and whose dependencies are all ready to build on. |
| `issue` | An open issue that nobody else is assigned to: yours or someone else's, unassigned or assigned to you. An issue a plan is tracked in is left out. It ranks as a `bug`. |

A pull request only needs merging when it merges into its repository's default branch, is
out of draft, its checks passed, every review thread is resolved and no reviewer is asked
for.

Work that waits on someone else is listed and never ranked. A pull request waits when its
checks still run, when it waits for someone else's review, or when it is stacked on
another pull request, which has to merge first. The pull request of an item that is an
experiment (its `experiment` in `plan.yaml` lists questions) is never merged: it waits for
its verdict and is never ranked. An issue waits when it is
assigned only to other accounts. An item set aside is neither a task nor waiting, nor
counted as waiting on another: a deferred item, and every item of a plan handed over to
someone else (its `handed_over` in `plan.yaml` names the receiver). An item not started
that depends on handed-over work not done yet waits on its receiver, linking the handover
pull request where there is one.

Six rules order the tasks, and each rule decides only what the rules before it leave equal:

1. A pull request that only needs merging comes first, since merging takes no effort.
2. The policy's `kind_order`. A task whose item names no kind comes after every kind.
3. Moving an open pull request on comes before starting an item or taking an issue.
4. An open pull request that already has a review comes before one that has none.
5. Higher leverage first. A task's leverage is the number of items still to be done that
   wait on its item, directly or through other items, in any plan of the same repository.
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
| The Recommended tab | What to fix, folded into one line naming how many tasks need it, every ranked task grouped by kind in rank order, and the work waiting on someone else. `#recommended` at the end of the hub's address opens it. |

Each task shows its reasons as chips, the one naming its pull request linking it, and two
actions. The first is the one its item's card offers, such as Start now or Resolve, which
copies its command, or Open for an issue. Why says where the task ranks and what to fix
about it. Once more pull requests wait for review than the limit allows, a task that starts
new work reads "Finish or park one first" instead of its action.

One chip holds two numbers: how many items the task's item *frees now*, which have nothing
left to wait for once it lands, and how many wait on it at all (its leverage), most of
which usually wait on something else too. The ranking uses the leverage.

The hub reads `recommendations.json` past every cache when it opens, and offers the newer
ranking when the file is newer than the page. Refresh waits for a newer ranking and then
shows it; it starts no build on the published site. The site served on your own computer
(`basstler plan-site serve`) ranks too when its registry's notes hold a policy, private
repositories included, and its Refresh builds the site anew first. The published site
ranks only the public repositories it publishes.

## What the waits end in

The ranking lists what you can act on. `basstler recommender waits` answers the other
question: what holds the rest up. It follows what every open item of one repository waits
on to the last thing in the chain, which itself waits on nothing, and prints these ends,
the one freeing the most items first:

```bash
basstler recommender waits --repository owner/repo --limit 15 --data waits.json
```

Without `--repository` it reads this checkout's plans; `--data` also writes every end as
JSON. It changes nothing.

| An end is | When | Way out |
|---|---|---|
| being built | Its branch got a commit in the last 7 days and its checks have not passed. | None needed. |
| waiting for your review | Its open pull request's checks passed, or it is quiet with nothing to fix. | Review it, after resolving its conflicts if it has any. |
| waiting for an answer | The item lists `blockers`, or its plan was handed over. | Answer. |
| not started, and startable | Nothing holds it and nobody began it. | Start it. |
| stalled | Quiet for more than 7 days, with failed checks, conflicts or no pull request. | Resolve it. |
| deferred, a circle, does not exist | Nothing will ever land it. | Change a `depends_on`. |
| in another repository | It belongs to a repository the command does not follow. | Look there. |

Conflicts are found by merging the branches in a temporary clone, not read from a label.
Below an end that is not started the command quotes the sentences of the item's `notes`
that name something to settle first, such as an overlap or an owner's decision; it finds
them by a fixed list of words, so read the note as well.

When more pull requests wait for your review than `awaiting_review_limit` allows, the
command says so first and advises starting nothing. It counts every draft left for your
own review; the hub's strip counts only pull requests waiting for someone else's.

The command ends with the waiting items that could be begun on a branch that has not
landed yet, and whether each branch merges cleanly into the default branch.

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
| `basstler recommender show-policy` | Reads the registry's policy, checks it and prints it. |
| `basstler recommender waits` | Prints what the waits of one repository's open items end in, and a way out of each. |
| `basstler recommender check-focus` | Checks every hub plan's `focus` against the policy's focus areas. |
| `basstler recommender check-plan-focus <plan.yaml> --policy <file>` | Checks one plan's `focus` against a policy file. A plan save runs it. |

The first two take `--registry <owner/repository>`; without it they use the registry the
checkout's notes name.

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
