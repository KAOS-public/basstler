function siteCopyPagePart(attribute) {
  return document.querySelector("[" + attribute + "]");
}

function siteShowCopyPageCommand(command) {
  siteCopyPagePart("{{ copy_page_attribute.COMMAND }}").textContent = command;
  siteCopyPagePart("{{ copy_page_attribute.COMMAND_PANEL }}").hidden = command === "";
  siteCopyPagePart("{{ copy_page_attribute.NO_COMMAND }}").hidden = command !== "";
}

// The part of an address after "#" is never sent to the server. Decoding one cut in the
// middle of a character throws, so the page first says that it holds no command.
function siteShowCopyPageCommandOfAddress() {
  siteShowCopyPageCommand("");
  siteShowCopyPageCommand(decodeURIComponent(location.hash.slice(1)).trim());
}

siteCopyPagePart("{{ copy_page_attribute.COPY_BUTTON }}").addEventListener("click", function (event) {
  siteCopyCommand(
    event.currentTarget, siteCopyPagePart("{{ copy_page_attribute.COMMAND }}").textContent, "Copied!"
  );
});
window.addEventListener("hashchange", siteShowCopyPageCommandOfAddress);
siteShowCopyPageCommandOfAddress();
