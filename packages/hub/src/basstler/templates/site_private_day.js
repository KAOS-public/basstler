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

// Which day the list is of, seen from now.
function siteNameDay() {
  var heading = document.querySelector("[{{ private_day_attribute.DAY_TEXT }}]");
  var day = document.querySelector("[{{ private_day_attribute.LIST_DAY }}]").getAttribute("{{ private_day_attribute.LIST_DAY }}");
  var daysAgo = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(day + "T00:00:00").getTime()) / 86400000);
  var opening = daysAgo < 1 ? "Today, " : daysAgo === 1 ? "Yesterday's list, " : "List of ";
  heading.textContent = opening + heading.getAttribute("{{ private_day_attribute.DAY_TEXT }}");
}

function siteShowWhetherDayIsOver() {
  document.querySelector("[{{ private_day_attribute.LIST_DAY }}]").hidden = !siteDayIsOver();
  siteNameDay();
}

siteShowWhetherDayIsOver();
setInterval(siteShowWhetherDayIsOver, 60000);
