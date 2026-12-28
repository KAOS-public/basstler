function planPageCopyActionCommand(button) {
  var modelPicker = button.previousElementSibling;
  var hasModelPicker = modelPicker && modelPicker.classList.contains("model-picker");
  siteCopyCommand(
    button,
    button.getAttribute("data-action-command"),
    hasModelPicker
      ? "Copied - run /model " + modelPicker.getAttribute("data-model")
        + " and /effort " + modelPicker.getAttribute("data-effort") + " first"
      : "Copied!"
  );
}

function planPageHandoverReceiver(text, repositoryName) {
  var login = /^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$/;
  var repository = /^[A-Za-z0-9._-]+$/;
  var parts = text.trim().replace(/^@/, "").split("/");
  if (parts.length === 1 && login.test(parts[0])) {
    return {login: parts[0], repository: parts[0] + "/" + repositoryName};
  }
  if (parts.length === 2 && login.test(parts[0]) && repository.test(parts[1])) {
    return {login: parts[0], repository: parts[0] + "/" + parts[1]};
  }
  return null;
}

function planPageCopyHandoverCommand(button) {
  var input = button.parentElement.querySelector(".handover-receiver");
  var receiver = planPageHandoverReceiver(input.value, button.getAttribute("data-repository-name"));
  input.classList.toggle("handover-receiver-invalid", receiver === null);
  if (receiver === null) {
    input.focus();
    siteCopyCommand(button, null, "", "Type a GitHub login or owner/repository first");
    return;
  }
  siteCopyCommand(
    button,
    [
      button.getAttribute("data-handover-command"),
      button.getAttribute("data-receiver-repository-option"), receiver.repository,
      button.getAttribute("data-receiver-login-option"), receiver.login
    ].join(" "),
    "Copied - run it in your checkout"
  );
}

function planPageRevealItem(target) {
  var page = document.getElementById("plan-page");
  var highlightMilliseconds = 2200;
  if (!target || !target.classList.contains("item")) {
    return false;
  }
  if (target.offsetParent === null && page.classList.contains("hide-done")) {
    document.getElementById("show-done-toggle").checked = true;
    page.classList.remove("hide-done");
  }
  target.scrollIntoView({behavior: "smooth", block: "center"});
  target.classList.remove("item-highlighted");
  void target.offsetWidth;
  target.classList.add("item-highlighted");
  window.setTimeout(function () {
    target.classList.remove("item-highlighted");
  }, highlightMilliseconds);
  return true;
}

function planPageHighlightItem(event, link) {
  var identifier = link.getAttribute("data-item-identifier");
  if (planPageRevealItem(document.getElementById("item-" + identifier))) {
    event.preventDefault();
  }
}

function planPageRevealLocationHash() {
  var address = new URL(window.location.href);
  if (!address.hash) {
    return;
  }
  // The browser percent-encodes the hash, so each card's anchor is encoded alike.
  planPageRevealItem(Array.prototype.find.call(document.querySelectorAll(".item"), function (card) {
    return new URL("#" + card.id, address).hash === address.hash;
  }));
}

function planPageCloseModelPickers() {
  document.querySelectorAll(".model-picker.model-picker-open").forEach(function (picker) {
    picker.classList.remove("model-picker-open");
  });
}

function planPageToggleModelPicker(event, toggleButton) {
  event.stopPropagation();
  var picker = toggleButton.closest(".model-picker");
  var wasOpen = picker.classList.contains("model-picker-open");
  planPageCloseModelPickers();
  if (wasOpen) {
    return;
  }
  var list = picker.querySelector(".model-picker-list");
  var toggleRect = toggleButton.getBoundingClientRect();
  list.style.top = (toggleRect.bottom + 4) + "px";
  list.style.left = toggleRect.left + "px";
  picker.classList.add("model-picker-open");
}

function planPageSelectModel(event, optionElement) {
  event.stopPropagation();
  var picker = optionElement.closest(".model-picker");
  var toggleButton = picker.querySelector(".model-picker-toggle");
  picker.setAttribute("data-model", optionElement.getAttribute("data-model"));
  picker.setAttribute("data-effort", optionElement.getAttribute("data-effort"));
  toggleButton.textContent =
    optionElement.querySelector(".model-picker-choice").textContent + " ▾";
  picker.querySelectorAll(".model-picker-option-selected").forEach(function (selected) {
    selected.classList.remove("model-picker-option-selected");
  });
  optionElement.classList.add("model-picker-option-selected");
  planPageCloseModelPickers();
  toggleButton.focus();
}

document.addEventListener("click", planPageCloseModelPickers);
document.addEventListener("keydown", function (event) {
  if (event.key === "Escape") {
    var openPicker = event.target.closest(".model-picker-open");
    planPageCloseModelPickers();
    if (openPicker) {
      openPicker.querySelector(".model-picker-toggle").focus();
    }
  }
  if ((event.key !== "Enter" && event.key !== " ") || !event.target.closest(".model-picker")) {
    return;
  }
  if (event.repeat) {
    // A held key would open the list again right after its choice was picked.
    event.preventDefault();
  } else if (event.target.matches(".model-picker-list li")) {
    event.preventDefault();
    event.target.click();
  }
});
