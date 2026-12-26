function siteAnswersForm() {
  return document.querySelector("[{{ private_day_attribute.ANSWERS_FORM }}]");
}

// Posts one answer. The promise holds the line to show once the server has stored it.
function siteSendAnswer(answer, details) {
  var form = siteAnswersForm();
  if (!form) {
    return Promise.reject(new Error("no server keeps the answers"));
  }
  var posted = new URLSearchParams(new FormData(form));
  posted.set("{{ posted_answer_field.ANSWER }}", answer);
  Object.keys(details).forEach(function (name) {
    posted.set(name, details[name]);
  });
  return fetch(form.getAttribute("action"), { method: "POST", body: posted }).then(function (response) {
    if (!response.ok) {
      throw new Error("the local server answered " + response.status);
    }
    return response.text();
  });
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

// Shows one line with Undo in place of what was answered.
function siteGiveWay(card, answer, line) {
  siteForgetProblem(card);
  var answered = document.createElement("p");
  answered.className = "answered-line";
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
      answered.remove();
      card.hidden = false;
    }, function () {
      undo.disabled = false;
      siteShowNotSaved(answered);
    });
  });
  answered.append(words, undo);
  card.hidden = true;
  card.after(answered);
}

function siteAnswer(pressed, answer, details) {
  var card = pressed.closest("article");
  pressed.disabled = true;
  siteSendAnswer(answer, details).then(function (line) {
    pressed.disabled = false;
    siteGiveWay(card, answer, line);
  }, function () {
    pressed.disabled = false;
    siteShowNotSaved(card);
  });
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
    var button = siteElementAbout("{{ private_day_attribute.ANSWER }}", answer);
    standing.remove();
    // A page served while the day is made anew may lack what a newer day offers.
    if (button) {
      siteGiveWay(button.closest("article"), answer, standing.textContent);
    }
  });
}

siteShowStandingAnswers();
