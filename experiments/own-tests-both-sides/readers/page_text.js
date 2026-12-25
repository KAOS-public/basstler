// Writes the text of pages with their folded parts marked: node page_text.js <page.html> <text file> ...
const { chromium } = require("playwright");
const fs = require("fs");
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
  for (let i = 2; i < process.argv.length; i += 2) {
    await page.goto("file://" + process.argv[i]);
    const text = await page.evaluate(() => {
      const depth = (node) => { let d = 0; for (let n = node.parentElement; n; n = n.parentElement) d += n.tagName === "DETAILS"; return d; };
      for (const one of document.querySelectorAll("details")) one.open = true;
      const lines = [];
      const say = (node, prefix = "") => {
        const inside = "    ".repeat(node.tagName === "SUMMARY" ? depth(node) - 1 : depth(node));
        for (const line of node.innerText.split("\n")) if (line.trim()) lines.push(inside + prefix + line.trimEnd());
      };
      const walk = (node) => {
        for (const child of node.children) {
          if (child.tagName === "SUMMARY") say(child, "▸ ");
          else if (["H1", "H2"].includes(child.tagName)) { lines.push(""); say(child, "## "); }
          else if (["H3", "P", "DT", "DD", "PRE"].includes(child.tagName)) say(child);
          else if (child.tagName === "LI" && !child.querySelector("details, pre")) say(child, "- ");
          else if (child.tagName === "LI") { lines.push("    ".repeat(depth(child)) + "- " + child.firstChild.textContent.trim()); walk(child); }
          else walk(child);
        }
      };
      walk(document.body);
      return lines.join("\n") + "\n";
    });
    fs.writeFileSync(process.argv[i + 1], text);
  }
  await browser.close();
})();
