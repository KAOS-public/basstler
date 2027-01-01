function siteAnswersForm() {
  return document.querySelector("[{{ private_day_attribute.ANSWERS_FORM }}]");
}

// Posts to the local server with its token. The promise holds the text it answers with.
function sitePostPrivately(path, details) {
  var posted = new URLSearchParams(new FormData(siteAnswersForm()));
  Object.keys(details).forEach(function (name) {
    posted.set(name, details[name]);
  });
  return fetch(path, { method: "POST", body: posted }).then(function (response) {
    if (!response.ok) {
      throw new Error("the local server answered " + response.status);
    }
    return response.text();
  });
}

// Posts one answer. The promise holds the line to show once the server has stored it.
function siteSendAnswer(answer, details) {
  var form = siteAnswersForm();
  if (!form) {
    return Promise.reject(new Error("no server keeps the answers"));
  }
  return sitePostPrivately(
    form.getAttribute("action"),
    Object.assign({ "{{ posted_answer_field.ANSWER }}": answer }, details)
  );
}

function siteShowNotSaved(shown) {
  var problem = shown.querySelector("[role=alert]");
  if (!problem) {
    problem = document.createElement("p");
    problem.className = "answer-problem";
    problem.setAttribute("role", "alert");
    shown.appendChild(problem);
  }
  problem.textContent = {{ not_saved_text | tojson }};
}

function siteForgetProblem(shown) {
  var problem = shown.querySelector("[role=alert]");
  if (problem) {
    problem.remove();
  }
}

// One line with Undo, for an answer that holds.
function siteAnsweredLine(answer, line, whenTakenBack) {
  var answered = document.createElement("p");
  answered.className = "answered-line";
  answered.setAttribute("{{ private_day_attribute.ANSWERED }}", answer);
  answered.setAttribute("role", "status");
  var words = document.createElement("span");
  words.textContent = line;
  var undo = document.createElement("button");
  undo.type = "button";
  undo.className = "quiet-button";
  undo.textContent = {{ answering_label.UNDO | tojson }};
  undo.addEventListener("click", function () {
    undo.disabled = true;
    siteSendAnswer(answer, { "{{ posted_answer_field.UNDONE }}": "true" }).then(function () {
      whenTakenBack(answered);
    }, function () {
      undo.disabled = false;
      siteShowNotSaved(answered);
    });
  });
  answered.append(words, undo);
  return answered;
}

// Shows a remark above its field, which then takes the one numbered after it.
function siteAskForNextRemark(card, answer, line) {
  var next = answer.replace(/\d+$/, function (number) { return Number(number) + 1; });
  var form = card.querySelector("form");
  form.reset();
  form.setAttribute("{{ private_day_attribute.ANSWER_DETAILS }}", next);
  card.before(siteAnsweredLine(answer, line, function (answered) { answered.remove(); }));
}

// Shows one line with Undo in place of what was answered.
function siteGiveWay(card, answer, line) {
  siteForgetProblem(card);
  if (card.hasAttribute("{{ private_day_attribute.REMARKS }}")) {
    siteAskForNextRemark(card, answer, line);
    return;
  }
  var work = card.getAttribute("{{ private_day_attribute.WORK }}");
  var answered = siteAnsweredLine(answer, line, function (answered) {
    if (work && siteDayPath() && siteToday().contains(answered)) {
      siteAwaitTask(answered, card);
      return;
    }
    answered.remove();
    card.hidden = false;
    if (work) {
      siteChooseDay();
    }
  });
  if (work) {
    answered.setAttribute("{{ private_day_attribute.ANSWERED_WORK }}", work);
  }
  card.after(answered);
  card.hidden = true;
}

// Keeps the place of an answer that was taken back until the day has its task again.
function siteAwaitTask(answered, card) {
  answered.querySelector("span").textContent = {{ undone_text | tojson }};
  answered.querySelector("button").remove();
  siteNoteChoice(answered, {{ choosing_text | tojson }});
  siteChooseDay().catch(function () {
    if (card.isConnected) {
      card.hidden = false;
      answered.remove();
    }
  });
}

function siteToday() {
  return document.querySelector("aside.today");
}

function siteDayPath() {
  var form = siteAnswersForm();
  return form && form.getAttribute("{{ private_day_attribute.DAY_PATH }}");
}

// Says in the line of an answer how choosing the day again goes.
function siteNoteChoice(answered, text) {
  var note = answered.querySelector("[{{ private_day_attribute.CHOICE_NOTE }}]");
  if (!note) {
    note = document.createElement("span");
    note.className = "choice-note";
    note.setAttribute("{{ private_day_attribute.CHOICE_NOTE }}", "");
    answered.append(note);
  }
  note.textContent = text;
}

function siteForEachChoiceNote(change) {
  document.querySelectorAll("[{{ private_day_attribute.CHOICE_NOTE }}]").forEach(change);
}

var siteDayChoices = 0;

// Asks for the day that follows from the answers, and shows it unless a later one is on
// its way. The promise fails only when no day came and none is on its way.
function siteChooseDay() {
  if (!siteDayPath()) {
    return Promise.resolve();
  }
  siteDayChoices += 1;
  var choice = siteDayChoices;
  return sitePostPrivately(siteDayPath(), {}).then(function (markup) {
    if (choice === siteDayChoices) {
      siteShowDay(new DOMParser().parseFromString(markup, "text/html"));
    }
  }, function (failure) {
    if (choice === siteDayChoices) {
      siteForEachChoiceNote(function (note) { note.textContent = {{ not_chosen_text | tojson }}; });
      throw failure;
    }
  });
}

// The lines in the place of answered tasks, each with the works that stand before it.
function siteLinesOfTasks(today) {
  var before = [];
  var lines = [];
  today.querySelectorAll("[{{ private_day_attribute.WORK }}], [{{ private_day_attribute.ANSWERED_WORK }}]").forEach(function (shown) {
    if (shown.hasAttribute("{{ private_day_attribute.WORK }}")) {
      before.push(shown.getAttribute("{{ private_day_attribute.WORK }}"));
    } else {
      lines.push({ line: shown, before: before.slice() });
    }
  });
  return lines;
}

function siteTaskAmong(shown, work) {
  return shown.querySelector("[{{ private_day_attribute.WORK }}=" + CSS.escape(work) + "]");
}

// Puts a line behind the last task it stood behind, else above every task.
function sitePutBack(today, kept) {
  var tasks = kept.before.map(function (work) { return siteTaskAmong(today, work); }).filter(Boolean);
  if (tasks.length) {
    tasks[tasks.length - 1].parentElement.append(kept.line);
  } else {
    today.querySelector(".do-now, .empty").before(kept.line);
  }
}

// Keeps what is open and what was typed while the day was chosen.
function siteKeepWhatIsOpen(today, coming) {
  [".why-these", "[{{ private_day_attribute.ANSWERED_TODAY }}]"].forEach(function (fold) {
    if (today.querySelector(fold) && coming.querySelector(fold)) {
      coming.querySelector(fold).open = today.querySelector(fold).open;
    }
  });
  today.querySelectorAll("[{{ private_day_attribute.ANSWER_DETAILS }}]").forEach(function (form) {
    var same = coming.querySelector("[{{ private_day_attribute.ANSWER_DETAILS }}=" + CSS.escape(form.getAttribute("{{ private_day_attribute.ANSWER_DETAILS }}")) + "]");
    if (same) {
      same.hidden = form.hidden;
      same.querySelector("input").value = form.querySelector("input").value;
    }
  });
}

// Puts the day chosen again in place of the one shown, the lines of this visit included.
function siteShowDay(chosen) {
  var today = siteToday();
  var coming = chosen.querySelector("aside.today");
  var form = chosen.querySelector("[{{ private_day_attribute.ANSWERS_FORM }}]");
  var kept = siteLinesOfTasks(today).filter(function (shown) {
    var answer = shown.line.getAttribute("{{ private_day_attribute.ANSWERED }}");
    return form.querySelector("[{{ private_day_attribute.STANDING_ANSWER }}=" + CSS.escape(answer) + "]");
  });
  var focused = today.contains(document.activeElement) && document.activeElement.closest("[{{ private_day_attribute.ANSWER_DETAILS }}]");
  siteKeepWhatIsOpen(today, coming);
  today.replaceWith(coming);
  kept.forEach(function (shown) { sitePutBack(coming, shown); });
  siteForEachChoiceNote(function (note) { note.remove(); });
  siteAnswersForm().replaceWith(form);
  siteShowStandingAnswers();
  siteHideListedTwice();
  siteShowWhetherDayIsOver();
  var asked = focused && siteElementAbout("{{ private_day_attribute.ANSWER_DETAILS }}", focused.getAttribute("{{ private_day_attribute.ANSWER_DETAILS }}"));
  if (asked) {
    asked.querySelector("input").focus();
  }
}

// Hides each recommended task that the day has, or had until it was answered there.
function siteHideListedTwice() {
  document.querySelectorAll(".hub-main [{{ private_day_attribute.WORK }}]").forEach(function (card) {
    var work = CSS.escape(card.getAttribute("{{ private_day_attribute.WORK }}"));
    card.closest("li").hidden = Boolean(siteToday().querySelector(
      "[{{ private_day_attribute.WORK }}=" + work + "], [{{ private_day_attribute.ANSWERED_WORK }}=" + work + "]"
    ));
  });
}

function siteAnsweredToday() {
  return document.querySelector("[{{ private_day_attribute.ANSWERED_TODAY }}]");
}

// Counts the folded answers, and hides the fold without any and once the day is over.
function siteCountAnsweredToday() {
  var fold = siteAnsweredToday();
  var count = fold.querySelectorAll("li").length;
  fold.querySelector("summary").textContent = "Answered today: " + count;
  fold.hidden = !count || siteDayIsOver();
}

// Folds an answer whose task the day no longer shows.
function siteFoldAnswer(answer, line) {
  var entry = document.createElement("li");
  entry.append(siteAnsweredLine(answer, line, function () {
    entry.remove();
    siteCountAnsweredToday();
    var takenBack = siteToday().querySelector("[{{ private_day_attribute.TAKEN_BACK }}]");
    takenBack.textContent = siteDayPath() ? {{ choosing_text | tojson }} : {{ taken_back_text | tojson }};
    siteChooseDay().finally(function () {
      siteToday().querySelector("[{{ private_day_attribute.TAKEN_BACK }}]").textContent = (
        siteElementAbout("{{ private_day_attribute.ANSWER }}", answer) ? "" : {{ taken_back_text | tojson }}
      );
    }).catch(function () {});
  }));
  siteAnsweredToday().querySelector("ul").append(entry);
}

// Stores an answer, then fills the place of the task it was about.
function siteAnswer(pressed, answer, details) {
  var card = pressed.closest("article");
  pressed.disabled = true;
  siteSendAnswer(answer, details).then(function (line) {
    pressed.disabled = false;
    var shown = siteCardNow(card);
    siteGiveWay(shown, answer, line);
    if (siteDayPath() && shown.hasAttribute("{{ private_day_attribute.WORK }}")) {
      siteFillPlaces(shown.parentElement);
    }
  }, function () {
    pressed.disabled = false;
    siteShowNotSaved(siteCardNow(card));
  });
}

// The task's card in the day shown now, which may have come in since the press.
function siteCardNow(card) {
  var work = card.getAttribute("{{ private_day_attribute.WORK }}");
  return card.isConnected || !work ? card : siteTaskAmong(siteToday(), work) || card;
}

// Says in the lines of answered tasks that the day is chosen again, and chooses it.
function siteFillPlaces(within) {
  within.querySelectorAll("[{{ private_day_attribute.ANSWERED_WORK }}]").forEach(function (answered) {
    siteNoteChoice(answered, {{ choosing_text | tojson }});
  });
  siteChooseDay().catch(function () {});
}

function siteElementAbout(attribute, answer) {
  return document.querySelector("[" + attribute + "=" + CSS.escape(answer) + "]");
}

// Asks for the day or the sentence an answer needs, else sends it at once.
function sitePressAnswer(button) {
  var answer = button.getAttribute("{{ private_day_attribute.ANSWER }}");
  var asked = siteElementAbout("{{ private_day_attribute.ANSWER_DETAILS }}", answer);
  if (!asked) {
    siteAnswer(button, answer, {});
    return;
  }
  var isShown = !asked.hidden;
  button.closest("article").querySelectorAll("[{{ private_day_attribute.ANSWER_DETAILS }}]").forEach(function (form) {
    form.hidden = true;
  });
  asked.hidden = isShown;
  if (!isShown) {
    asked.querySelector("input").focus();
  }
}

function siteSendDetails(event) {
  event.preventDefault();
  var form = event.target;
  siteAnswer(
    form.querySelector("button"),
    form.getAttribute("{{ private_day_attribute.ANSWER_DETAILS }}"),
    Object.fromEntries(new FormData(form))
  );
}

function siteShowStandingAnswers() {
  document.querySelectorAll("[{{ private_day_attribute.STANDING_ANSWER }}]").forEach(function (standing) {
    var answer = standing.getAttribute("{{ private_day_attribute.STANDING_ANSWER }}");
    if (siteElementAbout("{{ private_day_attribute.ANSWERED }}", answer)) {
      standing.remove();
      return;
    }
    var work = standing.getAttribute("{{ private_day_attribute.STANDING_WORK }}");
    var answered = siteElementAbout("{{ private_day_attribute.ANSWER }}", answer)
      || (work && siteTaskAmong(siteToday(), work))
      || siteElementAbout("{{ private_day_attribute.REMARKS }}", answer.split("/")[0]);
    standing.remove();
    if (answered) {
      siteGiveWay(answered.closest("article"), answer, standing.textContent);
    } else {
      siteFoldAnswer(answer, standing.textContent);
    }
  });
  siteCountAnsweredToday();
}

siteShowStandingAnswers();
siteHideListedTwice();
// What was answered while a Refresh ran still stands in the day it made.
if (siteDayPath() && siteToday().querySelector("[{{ private_day_attribute.ANSWERED_WORK }}]")) {
  siteFillPlaces(siteToday());
}
setInterval(siteCountAnsweredToday, 60000);
