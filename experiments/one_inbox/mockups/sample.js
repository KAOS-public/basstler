// The sample every page shows: 25 open rows of 7 orchestrators, as of Wednesday 2026-12-23, 08:00 UTC.
// Pull request and issue numbers, sizes, dates and what builds on what come from basstler's public repository.
// Run names, some states and the wording of questions are invented where the public record has none.
const REPO = 'https://github.com/KAOS-public/basstler/';
const TODAY = Date.UTC(2026, 11, 23);
const RUNS = {
  goals: 'Goals', plans: 'Shared plans', hooks: 'Hooks', orchestration: 'Orchestration',
  start: 'Session start', triage: 'Review triage', issues: 'Issues and site',
};
const span = (first, last) => Array.from({ length: last - first + 1 }, (_, i) => first + i);

// kind: question | review (both need the person) | stuck | moving
// holds: the pull requests that cannot go on before this row is settled, its own included.
const ROWS = [
  { id: 'move-goals', run: 'goals', kind: 'question', number: 235, since: '2026-12-04', holds: span(376, 381),
    title: 'Move the six goal pull requests onto the port to main?',
    why: 'Six pull requests still build on an old experiment branch. Its content was carried over to today’s main in #382.',
    options: [
      { label: 'Move them', effect: 'conflicts are solved once', recommended: true },
      { label: 'Leave them', effect: 'conflicts are solved six times, later' }] },
  { id: 'item-problem', run: 'plans', kind: 'question', number: 409, since: '2026-12-05', holds: [409],
    title: 'Must every new plan item say which problem it solves?',
    why: 'A new command explains any plan item, but only from what was written down. Existing plans stay as they are.',
    options: [
      { label: 'Yes, required', effect: 'saving a new item without one is refused', recommended: true },
      { label: 'No, optional', effect: 'the command says nothing about those items' }] },
  { id: 'started-session', run: 'orchestration', kind: 'question', number: 454, since: '2026-12-19', holds: [454, 315],
    title: 'What should a session started by another session be told first?',
    why: 'It is told the name of a skill, but it does not have the plugin that holds the skill, so nothing happens.',
    options: [
      { label: 'The steps themselves', effect: 'works today, with a longer message', recommended: true },
      { label: 'Wait for the plugin', effect: 'both pull requests stay on hold' }] },
  { id: 'started-session-again', same: 'started-session', run: 'issues', kind: 'question', number: 315, since: '2026-12-21', holds: [454, 315],
    title: 'The next review round starts in a session without the plugin: what should it be told?',
    why: 'The loop starts its next session with a skill’s name, which that session does not know.',
    options: [
      { label: 'The steps themselves', effect: 'works today, with a longer message', recommended: true },
      { label: 'Wait for the plugin', effect: 'the loop stays on hold' }] },
  { id: 'low-risk', run: 'orchestration', kind: 'question', number: 477, since: '2026-12-19', holds: [477],
    title: 'May low-risk pull requests in this repository merge without you?',
    why: 'Low risk means routine, judged fit, all tests green on today’s main, and no change to hooks, stored files, defaults or permissions.',
    options: [
      { label: 'Yes, low-risk only', effect: 'you see them afterwards and can undo them', recommended: true },
      { label: 'No, I merge all', effect: 'each one waits for you' }] },
  { id: 'flows', run: 'goals', kind: 'question', number: 396, since: '2026-12-04', holds: [396], tryMinutes: 15,
    title: 'Flows as code: accept the design or drop it?',
    why: 'The trial wrote one real process as plain Python and drew its picture from that code. Try it before you answer, about 15 minutes.',
    options: [
      { label: 'Accept', effect: 'it is cut into small pull requests', recommended: true },
      { label: 'Drop', effect: '#396 is closed' }] },
  { id: 'hook-answer', run: 'hooks', kind: 'review', number: 464, since: '2026-12-18', holds: span(464, 473), lines: 328, files: 10,
    title: 'One shared answer for every hook that decides a tool call',
    why: 'Two hooks each built their own answer. Now both use one. Nothing a user sees changes.' },
  { id: 'claim-field', run: 'plans', kind: 'review', number: 455, since: '2026-12-18', holds: span(455, 462), lines: 382, files: 10,
    title: 'A plan item can say who is working on it',
    why: 'Several orchestrators can then share a plan without starting the same item twice.' },
  { id: 'moves', run: 'triage', kind: 'review', number: 486, since: '2026-12-19', lines: 8565, files: 171,
    holds: [486, 300, 326, ...span(487, 495), 299, ...span(301, 309), 311, 312, 317, 318, 319, 320, 322, 323, 324],
    title: 'Prove that moved code was only moved',
    why: 'Files that were only moved no longer need reading. Nine more pieces build on it.' },
  { id: 'setup-rows', run: 'start', kind: 'review', number: 555, since: '2026-12-22', holds: span(555, 559), lines: 1177, files: 13,
    title: 'Read the notes once at session start, not once per check',
    why: 'A server that hangs is waited for once. A check that got no answer says so instead of passing.' },
  { id: 'path-text', run: 'start', kind: 'review', number: 543, since: '2026-12-22', holds: [543], lines: 428, files: 14,
    title: 'Keep Windows folder lists readable for Git Bash',
    why: 'A rule rewrote the folders in PATH in a way Git Bash splits in two.' },
  { id: 'path-text-again', same: 'path-text', run: 'hooks', kind: 'review', number: 543, since: '2026-12-22', holds: [543], lines: 428, files: 14,
    title: 'Hooks on Windows need the PATH fix',
    why: 'Hooks do not find their commands on Windows until #543 is in.' },
  { id: 'own-table', run: 'orchestration', kind: 'review', number: 480, since: '2026-12-19', holds: [480], lines: 675, files: 23,
    title: 'Choose your own model and effort for each difficulty',
    why: 'A table with a missing row is refused, never filled in with a dearer model.' },
  { id: 'issue-form', run: 'issues', kind: 'review', number: 370, since: '2026-12-03', holds: [370], lines: 2209, files: 39,
    title: 'Refuse an issue that follows none of the repository’s forms',
    why: 'Issues filed from the command line skip the forms today and come out in any shape.' },

  { id: 'older-triage', run: 'triage', kind: 'stuck', by: 'you', number: 299, since: '2026-12-19', behind: 'moves',
    holds: [299, ...span(301, 309), 311, 312, 317, 318, 319, 320, 322, 323, 324],
    title: 'Nineteen older review triage pull requests',
    why: 'They wait for #486, which waits for your review.' },
  { id: 'kickoff-split', run: 'issues', kind: 'stuck', by: 'nobody', number: 371, since: '2026-12-03', holds: [371, 372, 374],
    title: 'Split the start of work into two skills',
    why: 'It conflicts with main, and no session is working on it.' },
  { id: 'plan-edits', run: 'issues', kind: 'stuck', by: 'nobody', number: 347, since: '2026-11-29', holds: [347],
    title: 'Propose a plan change as a form that names each edit',
    why: 'It conflicts with main. Its session ended without solving that.' },
  { id: 'announce-save', run: 'plans', kind: 'stuck', by: 'run', number: 342, since: '2026-12-08', behind: 'plan-edits', holds: [342],
    title: 'Say on the plan’s issue what a save changed',
    why: 'It needs #347 first, which is on the board of Issues and site.' },
  { id: 'port-checks', run: 'goals', kind: 'stuck', by: 'machine', number: 382, since: '2026-12-22', holds: [382],
    title: 'The port of the goals experiment to main',
    why: 'Its checks have waited for a free machine since Tuesday evening.' },
  { id: 'usage-limit', run: 'orchestration', kind: 'stuck', by: 'limit', number: 481, since: '2026-12-21', holds: [481],
    title: 'A first list of what reviews keep asking for',
    why: 'It stopped at the weekly usage limit and goes on by itself on Friday.' },

  { id: 'checkers', run: 'triage', kind: 'moving', number: 238, since: '2026-12-22', title: 'Compare three type checkers', why: 'Two of three are measured.' },
  { id: 'faster-tests', run: 'start', kind: 'moving', number: 497, since: '2026-12-22', title: 'Faster tests', why: 'The Windows run is being shortened.' },
  { id: 'project-steps', run: 'hooks', kind: 'moving', number: 475, since: '2026-12-22', title: 'Let a project switch on its own hook steps', why: 'It is being planned.' },
  { id: 'site-check', run: 'plans', kind: 'moving', number: 425, since: '2026-12-22', title: 'The setup check misses a plan site that exists', why: 'The fix is being tested.' },
  { id: 'clear-error', run: 'orchestration', kind: 'moving', number: 496, since: '2026-12-22', title: 'A clear error for a repository that cannot be read', why: 'A conflict with main is being solved.' },
];

// What the orchestrators decided on their own; each can still be undone.
const DECIDED = [
  { id: 'merged', run: 'start', number: 560, text: 'Merged two small fixes, #554 and #560', why: 'all checks were green on today’s main', undo: 'any time, by a revert' },
  { id: 'cut', run: 'hooks', number: 464, text: 'Cut six planned pull requests into ten', why: 'three were too big to read', undo: 'until #464 is merged' },
  { id: 'unreadable-claim', run: 'plans', number: 455, text: 'A plan that names its worker in a broken way is left off the site', why: 'showing it without the name would hide the mistake', undo: 'until #455 is merged' },
  { id: 'one-sample', run: 'triage', number: 495, text: 'A rename shows one example, not every place it touched', why: 'the rest is proven the same', undo: 'until #495 is merged' },
];
// What happened since the person last looked, Tuesday 18:00 UTC.
const CHANGED = [
  { run: 'start', text: 'Four pull requests merged: #552, #553, #554 and #560. Session start now has its own check command.' },
  { run: 'start', text: 'Five new pull requests opened, #555 to #559.' },
];

const byId = id => ROWS.find(r => r.id === id);
const needsYou = r => r.kind === 'question' || r.kind === 'review';
const days = r => Math.round((TODAY - Date.parse(r.since)) / 864e5);
const words = text => text.trim().split(/\s+/).filter(Boolean).length;
const link = r => REPO + (r.kind === 'moving' && [497, 475, 425].includes(r.number) || [481, 342].includes(r.number) ? 'issues/' : 'pull/') + r.number;
// The rule of HYPOTHESIS.md: things held x (1 + days waited / 7) / minutes to answer.
const minutes = r => r.kind === 'review' ? Math.max(1, r.lines / 25)
  : Math.max(1, words([r.title, r.why, ...r.options.flatMap(o => [o.label, o.effect])].join(' ')) / 200) + (r.tryMinutes || 0);
const urgency = r => r.holds.length * (1 + days(r) / 7) / minutes(r);
// The matters that need the person: a matter two boards hold is one, with both boards' names.
const MATTERS = ROWS.filter(r => needsYou(r) && !r.same)
  .map(r => ({ ...r, runs: [r.run, ...ROWS.filter(o => o.same === r.id).map(o => o.run)] }))
  .sort((a, b) => urgency(b) - urgency(a));
const time = m => m < 60 ? `${Math.max(1, Math.round(m))} min` : `${Math.round(m / 60)} h`;
const things = n => n === 1 ? '1 thing' : `${n} things`;
