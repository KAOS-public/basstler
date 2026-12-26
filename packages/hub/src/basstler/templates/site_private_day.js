// Copies what a session is told, and says where to paste it.
function siteCopyForSession(button) {
  siteCopyCommand(button, button.getAttribute("data-action-command"), "Copied!");
  var hint = button.closest("article").querySelector("[{{ private_day_attribute.PASTING_HINT }}]");
  hint.textContent = hint.getAttribute("{{ private_day_attribute.PASTING_HINT }}");
}

function siteDayIsOver() {
  var day = document.querySelector("[{{ private_day_attribute.LIST_DAY }}]").getAttribute("{{ private_day_attribute.LIST_DAY }}");
  return Date.now() >= new Date(day + "T24:00:00").getTime();
}

function siteShowWhetherDayIsOver() {
  document.querySelector("[{{ private_day_attribute.LIST_DAY }}]").hidden = !siteDayIsOver();
}

siteShowWhetherDayIsOver();
setInterval(siteShowWhetherDayIsOver, 60000);
