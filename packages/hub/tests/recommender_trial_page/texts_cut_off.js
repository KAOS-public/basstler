() => [...document.querySelectorAll("main *, nav *, header *")]
  .filter((element) => element.offsetParent && element.scrollWidth > element.clientWidth + 1 && element.clientWidth)
  .filter((element) => getComputedStyle(element).display !== "inline" && !element.matches("input, select, textarea, .stack, .meter, .stack *"))
  .map((element) => element.textContent.slice(0, 60))
