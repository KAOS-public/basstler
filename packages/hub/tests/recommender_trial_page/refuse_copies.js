// The clipboard refuses every text.
Object.defineProperty(navigator, "clipboard", {
  value: { writeText: async () => { throw new Error("refused"); } },
});
