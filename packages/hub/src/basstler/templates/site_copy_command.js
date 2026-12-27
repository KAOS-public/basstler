// What each button showing a result reads otherwise, and the timer that restores it.
var siteShownCopyResults = new WeakMap();

function siteCopyCommand(button, command, succeededLabel, missingLabel) {
  var resetTimeoutMilliseconds = 1800;

  function showResult(className, label) {
    var shown = siteShownCopyResults.get(button);
    var originalLabel = shown ? shown.originalLabel : button.textContent;
    if (shown) {
      clearTimeout(shown.resetTimer);
    }
    button.classList.remove("action-button-copied", "action-button-failed");
    button.classList.add(className);
    button.textContent = label;
    var resetTimer = setTimeout(function () {
      siteShownCopyResults.delete(button);
      button.classList.remove(className);
      button.textContent = originalLabel;
    }, resetTimeoutMilliseconds);
    siteShownCopyResults.set(button, { originalLabel: originalLabel, resetTimer: resetTimer });
  }

  function onCopySucceeded() {
    showResult("action-button-copied", succeededLabel);
  }

  function onCopyFailed() {
    showResult("action-button-failed", "Copy failed");
  }

  function copyViaTemporaryTextarea() {
    var textarea = document.createElement("textarea");
    textarea.value = command;
    textarea.style.position = "fixed";
    textarea.style.opacity = "0";
    document.body.appendChild(textarea);
    textarea.focus();
    textarea.select();
    var succeeded = false;
    try {
      succeeded = document.execCommand("copy");
    } catch (error) {
      succeeded = false;
    }
    document.body.removeChild(textarea);
    if (succeeded) {
      onCopySucceeded();
    } else {
      onCopyFailed();
    }
  }

  if (command === null) {
    showResult("action-button-failed", missingLabel);
  } else if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(command).then(onCopySucceeded, copyViaTemporaryTextarea);
  } else {
    copyViaTemporaryTextarea();
  }
}

// Unfolds or folds what a Review button offers.
function siteToggleReview(button) {
  var choices = button.closest("article").querySelector(".review-choices");
  choices.hidden = !choices.hidden;
  button.setAttribute("aria-expanded", String(!choices.hidden));
  button.querySelector(".review-arrow").textContent = choices.hidden ? "\u25be" : "\u25b4";
}

// Copies the command of the pair of ticked boxes; the page holds every command.
function siteCopyReviewCommand(button) {
  var choices = button.closest(".review-choices");
  var values = Number(choices.querySelector("[data-review-values]").checked);
  var agents = Number(choices.querySelector("[data-review-agents]").checked);
  var commands = JSON.parse(button.getAttribute("data-review-commands"));
  siteCopyCommand(button, commands[values][agents], "Copied!");
}
