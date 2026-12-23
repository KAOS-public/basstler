// Writes the mock-ups' sample as exported boards, one folder a board, the way today's boards store their rows.
// Run: node experiments/one_inbox/export_sample.js <pull request titles, number<TAB>title a line> <folder> [today]
// With "today" the fields the row format does not have yet are left out; with "untouched" also, but every row then
// counts as last changed when it was asked, instead of yesterday.
const fs = require('fs'), path = require('path');
const [titlesFile, target, mode] = process.argv.slice(2);
const sample = fs.readFileSync(path.join(__dirname, 'mockups', 'sample.js'), 'utf-8');
const { ROWS, RUNS, link } = new Function(`${sample}; return { ROWS, RUNS, link };`)();
const titles = new Map(fs.readFileSync(titlesFile, 'utf-8').trim().split('\n').map(l => { const [n, ...t] = l.split('\t'); return [+n, t.join('\t')]; }));
const YESTERDAY = '2026-12-22T17:00:00Z';
const KINDS = { question: 'decision', review: 'review', stuck: 'hold', moving: 'running' };
const STATUS = { question: 'you', review: 'you', stuck: 'waiting', moving: 'running' };
const pull = n => `https://github.com/KAOS-public/basstler/pull/${n}`;
const NEW_FIELDS = r => ({
  asked: r.since, lines: r.lines, minutes: r.tryMinutes, matter: r.same ?? (ROWS.some(o => o.same === r.id && r.kind === 'question') ? r.id : undefined),
  worked_on: r.kind === 'stuck' ? r.by !== 'nobody' : undefined,
});
const item = (r, order) => ({
  kind: KINDS[r.kind], order, title: r.title, url: link(r), note: r.why,
  options: r.options?.map((o, i) => ({ key: 'ab'[i], text: `${o.label}: ${o.effect}`, ...(o.recommended ? { recommended: true } : {}) })),
  ...(mode ? {} : NEW_FIELDS(r)),
});
// A board's map: each row, then what cannot go on before it is settled.
const steps = run => {
  const rows = ROWS.filter(r => r.run === run), done = [];
  for (const r of rows.filter(r => r.id !== 'announce-save')) {
    // A row that stands for several pull requests is one step under its own pull request's title.
    done.push({ id: r.id, title: r.id === 'older-triage' ? titles.get(r.number) : r.title, status: STATUS[r.kind], after: r.behind ? [r.behind] : undefined, url: link(r) });
    const elsewhere = new Set(ROWS.filter(o => o.behind === r.id).flatMap(o => o.holds));
    for (const n of (r.holds ?? []).filter(n => (r.kind === 'question' ? r.holds.length > 1 : n !== r.number) && !elsewhere.has(n)))
      done.push({ id: `${r.id}-${n}`, title: titles.get(n), status: 'waiting', after: [r.id], url: pull(n) });
  }
  if (run === 'plans') {
    const [first, then] = ['plan-edits', 'announce-save'].map(id => ROWS.find(r => r.id === id));
    done.push({ id: first.id, title: first.title, status: 'waiting', url: link(first) }, { id: then.id, title: then.title, status: 'waiting', after: [first.id], url: link(then) });
  }
  return done;
};
for (const [run, title] of Object.entries(RUNS)) {
  const folder = path.join(target, run); fs.mkdirSync(folder, { recursive: true });
  const row = (id, data, updatedAt = YESTERDAY) => ({ id, data, version: 3, updatedAt });
  const collections = {
    board: [row('meta', { title, updated: YESTERDAY, summary: `Sample board of ${title}.` })],
    items: ROWS.filter(r => r.run === run).map((r, i) => row(r.id, item(r, i + 1), mode === 'untouched' ? `${r.since}T09:00:00Z` : YESTERDAY)),
    map: [row(`${run}-map`, { order: 1, title, steps: steps(run) })],
  };
  for (const [name, rows] of Object.entries(collections)) {
    if (run === 'triage') fs.writeFileSync(path.join(folder, `${name}.json`), JSON.stringify({ docs: rows }, null, 1) + '\n');
    else fs.writeFileSync(path.join(folder, `${name}.jsonl`), rows.map(r => JSON.stringify(r)).join('\n') + '\n');
  }
}
