siteShowAddress(
  function (command) {
    return command.trim() !== "";
  },
  function (panel, command) {
    sitePartOf(panel, "{{ copy_page_attribute.COMMAND }}").textContent = command;
    sitePartOf(panel, "{{ copy_page_attribute.COPY_BUTTON }}").addEventListener("click", function (event) {
      siteCopyCommand(event.currentTarget, command, "Copied!");
    });
  }
);
