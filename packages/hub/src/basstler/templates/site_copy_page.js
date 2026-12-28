function siteCopyPagePart(parent, attribute) {
  return parent.querySelector("[" + attribute + "]");
}

// The part of an address after "#" is never sent to the server. Decoding one cut in the
// middle of a character throws, which leaves the page saying that it holds no command.
function siteShowCommandOfAddress() {
  var place = siteCopyPagePart(document, "{{ copy_page_attribute.COMMAND_PLACE }}");
  var noCommand = siteCopyPagePart(document, "{{ copy_page_attribute.NO_COMMAND }}");
  place.replaceChildren();
  noCommand.hidden = false;
  var command = decodeURIComponent(location.hash.slice(1));
  if (command.trim() === "") {
    return;
  }
  var template = siteCopyPagePart(document, "{{ copy_page_attribute.COMMAND_TEMPLATE }}");
  var panel = template.content.cloneNode(true);
  siteCopyPagePart(panel, "{{ copy_page_attribute.COMMAND }}").textContent = command;
  siteCopyPagePart(panel, "{{ copy_page_attribute.COPY_BUTTON }}").addEventListener("click", function (event) {
    siteCopyCommand(event.currentTarget, command, "Copied!");
  });
  place.appendChild(panel);
  noCommand.hidden = true;
}

window.addEventListener("hashchange", siteShowCommandOfAddress);
siteShowCommandOfAddress();
