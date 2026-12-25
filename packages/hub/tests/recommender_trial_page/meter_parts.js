/* Where each part of a bar ends, in percent of the bar: a limit's mark at its place. */
(meter) => {
  const whole = meter.getBoundingClientRect();
  return Object.fromEntries([...meter.children].map((part) => {
    const place = part.getBoundingClientRect();
    const end = ["least", "most"].includes(part.className) ? place.left + 1 : place.right;
    return [part.className, ((end - whole.left) / whole.width) * 100];
  }));
}
