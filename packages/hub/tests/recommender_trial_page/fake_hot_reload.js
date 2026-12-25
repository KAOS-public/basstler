// A viewer that carries the page's own state over a reload, in a browser that lets the
// page keep nothing itself.
{
  const keptUnder = "state-carried-by-the-viewer";
  const storage = window.sessionStorage;
  let readState = () => ({});
  const hot = {
    snapshot: (read) => { readState = read; },
    ready: (start) => start(JSON.parse(storage.getItem(keptUnder) ?? "{}")),
  };
  // The browser may run this before or after the script that adds the database.
  window.claude = { ...window.claude, hot };
  // A write made while the page closes may be lost, so the state is kept as it changes.
  for (const change of ["input", "click"]) {
    window.addEventListener(change, () => storage.setItem(keptUnder, JSON.stringify(readState())));
  }
  Object.defineProperty(window, "localStorage", { get() { throw new Error("no storage"); } });
}
