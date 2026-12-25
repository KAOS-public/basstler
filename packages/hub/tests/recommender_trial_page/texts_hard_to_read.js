// The texts whose contrast with their ground is below what WCAG asks of normal text.
() => {
  const LOWEST_CONTRAST = 4.5;
  const canvas = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  const channelsOf = (color) => {
    canvas.clearRect(0, 0, 1, 1);
    canvas.fillStyle = color;
    canvas.fillRect(0, 0, 1, 1);
    return [...canvas.getImageData(0, 0, 1, 1).data];
  };
  const luminanceOf = (channels) => {
    const [red, green, blue] = channels.map((channel) => {
      const share = channel / 255;
      return share <= 0.04045 ? share / 12.92 : ((share + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
  };
  const groundOf = (element) => {
    const channels = channelsOf(getComputedStyle(element).backgroundColor);
    return channels[3] === 255 || !element.parentElement ? channels : groundOf(element.parentElement);
  };
  const contrastOf = (element) => {
    const [darker, lighter] = [channelsOf(getComputedStyle(element).color), groundOf(element)].map(luminanceOf).sort((first, second) => first - second);
    return (lighter + 0.05) / (darker + 0.05);
  };
  return [...document.querySelectorAll("body *")]
    .filter((element) => element.offsetParent && [...element.childNodes].some((node) => node.nodeType === Node.TEXT_NODE && node.data.trim()))
    .filter((element) => contrastOf(element) < LOWEST_CONTRAST)
    .map((element) => `${element.textContent.trim().slice(0, 40)}: ${contrastOf(element).toFixed(1)}`);
}
