// Counts what a person opens, presses and reads on each page, at 390 px, by the rules of HYPOTHESIS.md.
// Run: NODE_PATH=$(npm root -g) CHROME=<path to chrome> node experiments/one_inbox/measure.js [<page the command wrote>]
const path = require('path');
const { chromium } = require('playwright');
const page = name => `file://${name === 'inbox' ? path.resolve(process.argv[2]) : `${path.join(__dirname, 'mockups', name)}.html`}`;
const RUNS = ['issues', 'triage', 'start', 'hooks', 'orchestration', 'plans', 'goals'];

// Visible text lines from the top down to the end of `until`; with `only`, just those inside that selector.
const READ = ({ until, only }) => {
  const end = until && document.querySelector(until);
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT), lines = [];
  while (walker.nextNode()) {
    const node = walker.currentNode, parent = node.parentElement, text = node.textContent.trim();
    if (!text || parent.closest('script,style') || !parent.checkVisibility()) continue;
    if (only && !parent.closest(only)) continue;
    if (end && !end.contains(node) && end.compareDocumentPosition(node) & Node.DOCUMENT_POSITION_FOLLOWING) break;
    lines.push(text);
  }
  return lines;
};
class Reader {
  constructor(tab) { this.tab = tab; this.opened = 0; this.pressed = 0; this.words = 0; this.seen = new Set(); }
  async open(name, hash = '') { this.opened++; await this.tab.goto('about:blank'); await this.tab.goto(page(name) + hash); }
  async press(selector) { this.pressed++; await this.tab.locator(selector).first().click(); await this.tab.waitForTimeout(750); }
  async read(options = {}) {
    for (const line of await this.tab.evaluate(READ, options)) {
      if (!options.again && this.seen.has(line)) continue;
      this.seen.add(line); this.words += line.split(/\s+/).filter(w => /[\p{L}\p{N}]/u.test(w)).length;
    }
  }
  get result() { return { opened: this.opened, pressed: this.pressed, words: this.words, minutes: +(this.words / 230 + this.pressed * 2 / 60 + this.opened * 8 / 60).toFixed(1) }; }
}
const TOP = ['move-goals', 'item-problem', 'started-session'], BOARD = { 'move-goals': 'goals', 'item-problem': 'plans', 'started-session': 'orchestration' };
const SHOWN = '[data-card]:not([hidden])';
const answerOnBoards = async r => {
  for (const id of TOP) { await r.open('boards', '#' + BOARD[id]); await r.read({ only: `article:has([data-answer="${id}"])` }); await r.press(`[data-answer="${id}"]`); }
};
const PAGES = {
  boards: {
    async know(r) { for (const run of RUNS) { await r.open('boards', '#' + run); await r.read(); } },
    // What an answer holds up is on the Plan map; the last board read is the first one answered on.
    async answer(r) {
      for (const run of RUNS) { await r.open('boards', '#' + run); await r.read(); await r.press('#tab-plan-map'); await r.read(); }
      await r.press('#tab-needs-you'); await r.press('[data-answer="move-goals"]');
      for (const id of TOP.slice(1)) { await r.open('boards', '#' + BOARD[id]); await r.press(`[data-answer="${id}"]`); }
    },
    async stuck(r) { for (const run of RUNS) { await r.open('boards', '#' + run); await r.press('#tab-progress'); await r.read(); } },
    async all(r) {
      for (const run of RUNS) { await r.open('boards', '#' + run); await r.read(); await r.press('#tab-plan-map'); await r.read(); await r.press('#tab-progress'); await r.read(); }
      await r.press('#tab-needs-you'); await r.press('[data-answer="move-goals"]');
      for (const id of TOP.slice(1)) { await r.open('boards', '#' + BOARD[id]); await r.press(`[data-answer="${id}"]`); }
    },
  },
  next: {
    async know(r) { await r.open('next'); await r.press('#all-open'); await r.read({ until: '#list' }); },
    async answer(r) { await r.open('next'); for (const _ of TOP) { await r.read({ until: '#card' }); await r.press('#answer-0'); } },
    async all(r) { await r.open('next'); await r.press('#all-open'); await r.read({ until: '#list' }); await r.press('#answer-0'); await r.read({ until: '#card' }); await r.press('#answer-0'); await r.read({ until: '#card' }); await r.press('#answer-0'); },
  },
  standstill: {
    async know(r) { await r.open('standstill'); await r.read({ until: '#you' }); },
    async answer(r) { await r.open('standstill'); await r.read({ until: '#you' }); for (const id of TOP) { await r.press(`#line-${id}`); await r.read({ until: '#you' }); await r.press(`#answer-${id}-0`); } },
    async stuck(r) { await r.open('standstill'); await r.read({ until: '#other' }); },
    async all(r) { await this.answer(r); },
  },
  letter: {
    async know(r) { await r.open('letter'); await r.read({ until: '#reviews' }); },
    async answer(r) { await r.open('letter'); await r.read({ until: '[data-row="started-session"]' }); for (const id of TOP) await r.press(`#pick-${id}-0`); await r.press('#send'); },
    async stuck(r) { await r.open('letter'); await r.read({ until: '#stuck' }); },
    async all(r) { await r.open('letter'); await r.read({ until: '#stuck' }); for (const id of TOP) await r.press(`#pick-${id}-0`); await r.press('#send'); },
  },
  // One list of all open rows, without a ranking (simple.py). It cannot say which three are the most urgent: its `answer`
  // is what a reader needs who already knows, and then opens the three boards. `with notes` shows each row's note too.
  simple: {
    async know(r) { await r.open('simple'); await r.read({ until: '#asked' }); },
    async answer(r) { await r.open('simple'); await r.read({ until: '#asked' }); await answerOnBoards(r); },
    async stuck(r) { await r.open('simple'); await r.read({ until: '#held' }); },
    async all(r) { await r.open('simple'); await r.read({ until: '#held' }); await answerOnBoards(r); },
  },
  'simple with notes': {
    async know(r) { await r.open('simple', '#notes'); await r.read({ until: '#asked' }); },
    async answer(r) { await r.open('simple', '#notes'); await r.read({ until: '#asked' }); await answerOnBoards(r); },
    async stuck(r) { await r.open('simple', '#notes'); await r.read({ until: '#held' }); },
    async all(r) { await r.open('simple', '#notes'); await r.read({ until: '#held' }); await answerOnBoards(r); },
  },
  // The page of `basstler orchestration inbox`. The recommended answer is the first press on each card.
  ...(process.argv[2] && { inbox: {
    async know(r) { await r.open('inbox'); await r.press('#all summary'); await r.read({ until: '#all' }); },
    async answer(r) { await r.open('inbox'); for (const _ of TOP) { await r.read({ until: SHOWN }); await r.press(`${SHOWN} .best`); } },
    async stuck(r) { await r.open('inbox'); await r.press('[data-view=stuck]'); await r.read({ until: '#stuck' }); },
    async all(r) {
      await r.open('inbox'); await r.press('#all summary'); await r.read({ until: '#all' });
      for (const _ of TOP) { await r.read({ until: SHOWN }); await r.press(`${SHOWN} .best`); }
      await r.press('[data-view=stuck]'); await r.read({ until: '#stuck' });
    },
  } }),
};
(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROME });
  const results = {};
  for (const [name, tasks] of Object.entries(PAGES)) for (const task of ['know', 'answer', 'stuck', 'all']) {
    const context = await browser.newContext({ viewport: { width: 390, height: 844 }, reducedMotion: 'reduce' });
    const reader = new Reader(await context.newPage());
    if (!tasks[task]) { (results[name] ??= {})[task] = null; await context.close(); continue; }
    await tasks[task](reader); (results[name] ??= {})[task] = reader.result; await context.close();
  }
  // Like for like: only the titles, and every text of what needs the person; here a repeated line counts again.
  const reader = async () => new Reader(await browser.newPage({ viewport: { width: 390, height: 844 } }));
  const alike = async (task, only, name, open) => {
    const r = await reader();
    await open(r, () => r.read({ only, again: true }));
    results[name][task] = r.result;
  };
  const everyBoard = async (r, read) => { for (const run of RUNS) { await r.open('boards', '#' + run); await read(); } };
  await alike('know, titles only', '#view h2', 'boards', everyBoard);
  await alike('know, every text', '#view', 'boards', everyBoard);
  if (process.argv[2]) {
    await alike('know, titles only', '#all', 'inbox', async (r, read) => { await r.open('inbox'); await r.press('#all summary'); await read(); });
    await alike('know, every text', SHOWN, 'inbox', async (r, read) => {
      await r.open('inbox');
      for (let card = 0; card < await r.tab.locator('[data-card]').count(); card++) { await r.press('#all summary'); await r.press(`[data-open="${card}"]`); await read(); }
    });
  }
  await browser.close();
  for (const [name, tasks] of Object.entries(results)) for (const [task, r] of Object.entries(tasks))
    console.log([name, task, ...(r ? [r.opened, r.pressed, r.words, `${Math.round(100 * r.words / results.boards[task].words)}%`, r.minutes] : ['not offered'])].join('\t'));
})();
