// Copies what a session is told, and says where to paste it.
function siteCopyForSession(button) {
  siteCopyCommand(button, button.getAttribute("data-action-command"), "Copied!");
  var hint = button.closest("article").querySelector("[{{ private_day_attribute.PASTING_HINT }}]");
  hint.textContent = hint.getAttribute("{{ private_day_attribute.PASTING_HINT }}");
}

// The locally served site makes the day anew; the page then comes back by itself.
function siteRefreshPrivateDay(button) {
  var form = document.querySelector("[{{ vocabulary.local_build_attribute.REBUILD_FORM }}]");
  if (!form) {
    siteWaitForNewerRanking(button);
    return;
  }
  button.disabled = true;
  siteShowRankingStatus("Refreshing\u2026");
  form.submit();
}
