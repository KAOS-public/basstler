function siteCopyPagePart(attribute) {
  return document.querySelector("[" + attribute + "]");
}

// The part of an address after "#" is never sent to the server. Decoding one cut in the
// middle of a character throws, which leaves the page saying that it holds no command.
function siteShowCopyPageCommand() {
  var command = decodeURIComponent(location.hash.slice(1));
  var isBlank = command.trim() === "";
  siteCopyPagePart("{{ copy_page_attribute.COMMAND }}").textContent = command;
  siteCopyPagePart("{{ copy_page_attribute.COMMAND_PANEL }}").hidden = isBlank;
  siteCopyPagePart("{{ copy_page_attribute.NO_COMMAND }}").hidden = !isBlank;
}

siteCopyPagePart("{{ copy_page_attribute.COPY_BUTTON }}").addEventListener("click", function (event) {
  siteCopyCommand(
    event.currentTarget, siteCopyPagePart("{{ copy_page_attribute.COMMAND }}").textContent, "Copied!"
  );
});
// Loading anew leaves nothing of the command shown before, nor of its "Copied!".
window.addEventListener("hashchange", function () { location.reload(); });
siteShowCopyPageCommand();
