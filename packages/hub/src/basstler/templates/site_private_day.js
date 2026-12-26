// Copies what a session is told, and says where to paste it.
function siteCopyForSession(button) {
  siteCopyCommand(button, button.getAttribute("data-action-command"), "Copied!");
  var hint = button.closest("article").querySelector("[{{ private_day_attribute.PASTING_HINT }}]");
  hint.textContent = hint.getAttribute("{{ private_day_attribute.PASTING_HINT }}");
}
