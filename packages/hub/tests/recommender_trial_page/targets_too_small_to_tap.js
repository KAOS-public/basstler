// The controls smaller than a fingertip, each by its text or id and its size.
() => {
  const SMALLEST = 44;
  return [...document.querySelectorAll("a, button, input, select, textarea, summary")]
    .filter((control) => control.offsetParent)
    .map((control) => ({ control, box: (control.type === "checkbox" ? control.closest("label") : control).getBoundingClientRect() }))
    .filter(({ box }) => box.width < SMALLEST || box.height < SMALLEST)
    .map(({ control, box }) => `${control.textContent || control.id}: ${Math.round(box.width)} x ${Math.round(box.height)}`);
}
