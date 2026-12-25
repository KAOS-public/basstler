() => [...document.querySelectorAll("body *")]
  .filter((element) => element.checkVisibility() && !element.closest('[aria-hidden="true"], .stack')
    && [...element.childNodes].some((node) => node.nodeType === Node.TEXT_NODE && node.data.trim())
    && parseFloat(getComputedStyle(element).fontSize) < 26)
  .map((element) => element.textContent.trim())
