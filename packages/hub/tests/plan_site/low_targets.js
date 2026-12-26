() => Array.from(document.querySelectorAll("button, a, summary"))
  .filter(function (target) {
    var height = target.getBoundingClientRect().height;
    return height > 0 && height < 40;
  })
  .map(function (target) { return target.textContent.trim(); })
