// Shows one matter at a time, and keeps the person's answers on the page. Without it every matter is shown.
{
  const find = selector => document.querySelector(selector);
  const every = selector => [...document.querySelectorAll(selector)];
  const cards = every('[data-card]');
  // An answer belongs to a group of boards that recommend the same; a card is answered when each group is.
  const answers = new Map(), postponed = [], opened = new Set();
  let copied = '', budget = +find('#time [aria-pressed=true]').dataset.budget, chosen = null, last = null;

  const counted = (number, one, many) => `${number} ${number === 1 ? one : many}`;
  const groups = card => [...card.querySelectorAll('.answers')];
  const isAnswered = card => groups(card).every(group => answers.has(group));
  const left = () => cards.filter(card => !isAnswered(card) && !opened.has(card));
  const fitting = waiting => {
    let spent = 0;
    return waiting.filter(card => {
      const fits = spent + +card.dataset.minutes <= budget;
      if (fits) spent += +card.dataset.minutes;
      return fits;
    });
  };
  const rows = group => JSON.parse(group.dataset.rows);
  const title = card => card.querySelector('h1').textContent.trim();
  const nothing = find('#nothing h1').textContent;
  const takeBack = card => { if (postponed.includes(card)) postponed.splice(postponed.indexOf(card), 1); };
  const putLast = card => { takeBack(card); postponed.push(card); };
  const names = card => JSON.parse(card.dataset.held);

  function answersByBoard() {
    const boards = new Map();
    for (const [group, answer] of answers)
      for (const { board, title: name, row } of rows(group)) {
        const heading = name === board ? name : `${name} (${board})`;
        boards.set(heading, [...(boards.get(heading) || []), `- ${row} (${title(group.closest('[data-card]'))}): ${answer}`]);
      }
    return [...boards].map(([board, lines]) => `${board}\n${lines.join('\n')}`).join('\n\n');
  }

  function draw({ arriving = false } = {}) {
    const waiting = left(), fresh = waiting.filter(card => !postponed.includes(card));
    const fits = fitting(fresh), shown = chosen || fits[0] || fresh[0] || postponed.find(card => waiting.includes(card));
    cards.forEach(card => { card.hidden = card !== shown; card.classList.toggle('arriving', arriving && card === shown); });
    every('.left').forEach(number => { number.textContent = cards.length - cards.filter(isAnswered).length; });
    find('#nothing').hidden = Boolean(shown);
    if (!shown) find('#nothing h1').textContent = opened.size ? 'Only the reviews you opened are left.' : nothing;
    groups(shown || cards[0] || document.body).forEach(group => group.querySelectorAll('[data-answer]').forEach(button => button.classList.toggle('kept', answers.get(group) === button.dataset.answer)));
    const held = new Set(fits.flatMap(names)).size;
    find('#fits').textContent = fits.length
      ? `About ${counted(fits.length, 'answer fits', 'answers fit')}${held ? `; ${fits.some(card => !names(card).length) ? 'at least ' : ''}${counted(held, 'thing waits', 'things wait')} for ${fits.length === 1 ? 'it' : 'them'}` : ''}.`
      : fresh.length ? `Nothing ${waiting.length > fresh.length ? 'but what you put last' : 'more'} fits in that time.`
      : shown ? 'Only what you put last is left.' : '';
    find('#said').innerHTML = last ? '<span></span><button class="plain" data-undo>Undo</button>' : '';
    if (last) find('#said span').textContent = last.said;
    find('#yours').hidden = !answers.size;
    find('#yours summary').textContent = `Your ${counted(answers.size, 'answer', 'answers')} to copy`;
    find('#answers').textContent = answersByBoard();
    find('#copy').textContent = 'Copy';
    every('[data-open]').forEach((button, place) => {
      button.classList.toggle('past', isAnswered(cards[place]) || opened.has(cards[place]));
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

  function leave(card, said, group = null) {
    last = { card, said, group };
    chosen = null;
    draw({ arriving: true });
  }

  function keep(group, answer) {
    const card = group.closest('[data-card]'), boards = rows(group).map(row => row.title);
    answers.set(group, answer);
    leave(card, `Kept${boards.length > 1 || groups(card).length > 1 ? ` for ${boards.join(' and ')}` : ''}: ${answer}`, group);
    if (!isAnswered(card)) { chosen = card; draw(); }
  }

  document.addEventListener('click', event => {
    const pressed = event.target.closest('button, a');
    if (!pressed) return;
    const card = pressed.closest('[data-card]'), data = pressed.dataset;
    if (data.view) { event.preventDefault(); view(data.view); }
    else if (data.budget) { budget = +data.budget; chosen = null; draw(); }
    else if ('answer' in data) keep(pressed.closest('.answers'), data.answer);
    else if ('written' in data) {
      const written = card.querySelector('textarea');
      if (written.value.trim()) keep(pressed.closest('.answers'), written.value.trim()); else written.focus();
    }
    else if ('opened' in data) { opened.add(card); leave(card, `Opened: ${title(card)}`); }
    else if ('later' in data) { putLast(card); leave(card, 'Put last.'); }
    else if ('undo' in data) {
      answers.delete(last.group);
      opened.delete(last.card);
      if (!last.group) takeBack(last.card);
      chosen = last.card;
      last = null;
      draw({ arriving: true });
    }
    else if (data.open) {
      chosen = cards[+data.open];
      opened.delete(chosen);
      last = null;
      find('#all').open = matchMedia('(min-width: 940px)').matches;
      draw({ arriving: true });
      scrollTo(0, 0);
    }
    else if (pressed.id === 'copy') {
      getSelection().selectAllChildren(find('#answers'));
      const isCopied = document.execCommand('copy');
      if (isCopied) copied = answersByBoard();
      pressed.textContent = isCopied ? 'Copied' : 'Selected: copy it from your menu';
    }
  });

  addEventListener('beforeunload', event => { if (answers.size && copied !== answersByBoard()) event.preventDefault(); });

  document.documentElement.classList.add('live');
  find('#all').open = matchMedia('(min-width: 940px)').matches;
  view(location.hash === '#stuck' ? 'stuck' : 'needs-you');
  draw();
}
