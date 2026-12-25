(element, top) => {
  const box = element.getBoundingClientRect();
  scrollBy(0, box.top + box.height / 2 - top);
}
