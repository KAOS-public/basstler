function sitePartOf(parent, attribute) {
  return parent.querySelector("[" + attribute + "]");
}

// Shows what stands after the "#" of the address, now and whenever it changes. Decoding
// one cut in the middle of a character throws, which leaves the page showing nothing.
function siteShowAddress(isShown, fill) {
  function show() {
    var place = sitePartOf(document, "{{ address_page_attribute.PLACE }}");
    var nothing = sitePartOf(document, "{{ address_page_attribute.NOTHING_TO_SHOW }}");
    place.replaceChildren();
    nothing.hidden = false;
    var held = decodeURIComponent(location.hash.slice(1));
    if (!isShown(held)) {
      return;
    }
    var template = sitePartOf(document, "{{ address_page_attribute.PLACE_TEMPLATE }}");
    var panel = template.content.cloneNode(true);
    fill(panel, held);
    place.appendChild(panel);
    nothing.hidden = true;
  }
  window.addEventListener("hashchange", show);
  show();
}
