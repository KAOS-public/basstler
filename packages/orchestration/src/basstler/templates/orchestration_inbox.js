// Shows one matter at a time, and keeps the person's answers on the page. Without it every matter is shown.
{
  const find = selector => document.querySelector(selector);
  const every = selector => [...document.querySelectorAll(selector)];
  const cards = every('[data-card]');
  const answered = new Map(), postponed = [], opened = new Set();
  let budget = +find('#time [aria-pressed=true]').dataset.budget, chosen = null, last = null;

  const counted = (number, one, many) => `${number} ${number === 1 ? one : many}`;
  const left = () => cards.filter(card => !answered.has(card) && !opened.has(card))
    .sort((first, second) => postponed.indexOf(first) - postponed.indexOf(second));
  const fitting = () => {
    let spent = 0;
    return left().filter(card => {
      const fits = !postponed.includes(card) && spent + +card.dataset.minutes <= budget;
      if (fits) spent += +card.dataset.minutes;
      return fits;
    });
  };
  const title = card => card.querySelector('h1').textContent.trim();
  const names = card => JSON.parse(card.dataset.held);

  function answersByBoard() {
    const boards = new Map();
    for (const [card, answer] of answered)
      for (const row of card.querySelectorAll('[data-board]')) {
        const board = row.dataset.board;
        boards.set(board, [...(boards.get(board) || []), `- ${row.dataset.row} (${title(card)}): ${answer}`]);
      }
    return [...boards].map(([board, lines]) => `${board}\n${lines.join('\n')}`).join('\n\n');
  }

  function draw({ arriving = false } = {}) {
    const fits = fitting(), shown = chosen || fits[0] || left()[0];
    cards.forEach(card => { card.hidden = card !== shown; card.classList.toggle('arriving', arriving && card === shown); });
    every('.left').forEach(number => { number.textContent = cards.length - answered.size; });
    find('#nothing').hidden = Boolean(shown);
    if (!shown) find('#nothing h1').textContent = opened.size ? 'Only the reviews you opened are left.' : 'Nothing needs you.';
    const freed = new Set(fits.flatMap(names)).size, reviews = fits.some(card => card.dataset.review);
    find('#fits').textContent = fits.length
      ? `${counted(fits.length, 'answer fits', 'answers fit')}${freed ? `, and ${counted(freed, 'thing goes', 'things go')} on${reviews ? ' once you approve' : ''}` : ''}.`
      : shown ? 'Nothing more fits in that time.' : '';
    find('#said').innerHTML = last ? '<span></span><button class="plain" data-undo>Undo</button>' : '';
    if (last) find('#said span').textContent = last.said;
    find('#yours').hidden = !answered.size;
    find('#yours summary').textContent = `Your ${counted(answered.size, 'answer', 'answers')} to copy`;
    find('#answers').textContent = answersByBoard();
    find('#copy').textContent = 'Copy';
    every('[data-open]').forEach((button, place) => {
      button.classList.toggle('past', answered.has(cards[place]) || opened.has(cards[place]));
      button.classList.toggle('shown', cards[place] === shown);
    });
    every('[data-budget]').forEach(button => button.setAttribute('aria-pressed', +button.dataset.budget === budget));
  }

  function view(name) {
    every('main > section').forEach(section => { section.hidden = section.id !== name; });
    every('[data-view]').forEach(link => {
      link.classList.toggle('now', link.dataset.view === name);
      link.toggleAttribute('aria-current', link.dataset.view === name);
    });
  }

  function leave(card, said) {
    last = { card, said };
    chosen = null;
    draw({ arriving: true });
  }

  document.addEventListener('click', event => {
    const pressed = event.target.closest('button, a');
    if (!pressed) return;
    const card = pressed.closest('[data-card]'), data = pressed.dataset;
    if (data.view) { event.preventDefault(); view(data.view); }
    else if (data.budget) { budget = +data.budget; chosen = null; draw(); }
    else if ('answer' in data) {
      answered.set(card, data.answer);
      leave(card, `Kept: ${data.answer}`);
    }
    else if ('opened' in data) { opened.add(card); leave(card, `Opened: ${title(card)}`); }
    else if ('later' in data) { postponed.push(card); leave(card, 'Put last.'); }
    else if ('undo' in data) {
      answered.delete(last.card);
      opened.delete(last.card);
      if (postponed.includes(last.card)) postponed.splice(postponed.indexOf(last.card), 1);
      chosen = last.card;
      last = null;
      draw({ arriving: true });
    }
    else if (data.open) {
      chosen = cards[+data.open];
      answered.delete(chosen);
      opened.delete(chosen);
      last = null;
      find('#all').open = matchMedia('(min-width: 940px)').matches;
      draw({ arriving: true });
      scrollTo(0, 0);
    }
    else if (pressed.id === 'copy') {
      getSelection().selectAllChildren(find('#answers'));
      const copied = document.execCommand('copy');
      pressed.textContent = copied ? 'Copied' : 'Selected: copy it from your menu';
    }
  });

  document.documentElement.classList.add('live');
  find('#all').open = matchMedia('(min-width: 940px)').matches;
  view(location.hash === '#stuck' ? 'stuck' : 'needs-you');
  draw();
}
