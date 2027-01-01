// Cuts a picture into bands from top to bottom, and returns where the visible part of each one
// lies, in shares of the picture's width and height.
async ({ address, bands }) => {
  const image = new Image();
  image.src = address;
  await image.decode();
  const { width, height } = image;
  const pen = new OffscreenCanvas(width, height).getContext("2d");
  pen.drawImage(image, 0, 0);
  const { data } = pen.getImageData(0, 0, width, height);
  const points = Array.from({ length: width * height }, (_, i) => i)
    .filter(i => data[4 * i + 3] > 25)
    .map(i => ({ x: i % width, y: Math.floor(i / width) }));
  const inBands = Map.groupBy(points, ({ y }) => Math.floor((y * bands) / height));
  return [...inBands.values()].map(band => {
    const left = Math.min(...band.map(({ x }) => x));
    const right = Math.max(...band.map(({ x }) => x)) + 1;
    const [top, foot] = [band[0].y, band.at(-1).y + 1];
    return {
      left: left / width,
      top: top / height,
      width: (right - left) / width,
      height: (foot - top) / height,
    };
  });
};
