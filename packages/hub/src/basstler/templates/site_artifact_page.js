// Only letters, digits, "-" and "_" are an identifier, so no address leads elsewhere.
siteShowAddress(
  function (identifier) {
    return /^[A-Za-z0-9_-]+$/.test(identifier);
  },
  function (panel, identifier) {
    var artifact = "{{ artifact_root }}" + identifier;
    sitePartOf(panel, "{{ artifact_page_attribute.LINK }}").href = artifact;
    sitePartOf(panel, "{{ artifact_page_attribute.ARTIFACT_ADDRESS }}").textContent = artifact;
  }
);
