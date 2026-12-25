// A viewer that carries the page's own state over a reload, in a browser that lets the
// page keep nothing itself. The state is kept by the test's own process.
{
  let readState = () => ({});
  const hot = {
    snapshot: (read) => { readState = read; },
    ready: async (start) => start(await window.readCarriedState()),
  };
  // The browser may run this before or after the script that adds the database.
  window.claude = { ...window.claude, hot };
  for (const change of ["input", "click"]) {
    window.addEventListener(change, () => window.carryState(readState()));
  }
  Object.defineProperty(window, "localStorage", { get() { throw new Error("no storage"); } });
}
