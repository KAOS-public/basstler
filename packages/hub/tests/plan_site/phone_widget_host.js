// A small stand-in for the phone that runs the widget: it loads each visit's replies, lays the
// rendered tree out, and returns every text, plate, picture and tap area with its place.
async ({ program, letterWidths, visits }) => {
  // %% the tree, recorded as the widget builds it

  const node =
    kind =>
    (...parts) => {
      const isModifier = part => part instanceof Steps;
      const isNode = part => part?.isNode || part === null || part === undefined || part === false;
      const isParameters = part => !isModifier(part) && !isNode(part) && typeof part === "object";
      return {
        isNode: true,
        kind,
        steps: parts.find(isModifier)?.steps ?? [],
        content: parts.filter(part => typeof part !== "object" && part !== false),
        children: parts.filter(part => part?.isNode),
        parameters: Object.assign({}, ...parts.filter(isParameters)),
      };
    };

  class Steps {
    constructor(steps = []) {
      this.steps = steps;
    }
  }
  const STEPS = ["background", "fillMaxSize", "padding", "semantics", "size", "toggleable"];
  for (const name of STEPS)
    Steps.prototype[name] = function (...values) {
      return new Steps([...this.steps, { name, values }]);
    };

  const named = (...names) => Object.fromEntries(names.map(name => [name, name]));
  const numbered = weights => Object.fromEntries(weights);
  const phone = {
    Modifier: new Steps(),
    Box: node("Box"),
    Canvas: node("Canvas"),
    Column: node("Column"),
    Icon: node("Icon"),
    Image: node("Image"),
    MaterialTheme: node("MaterialTheme"),
    Surface: node("Surface"),
    Text: node("Text"),
    Alignment: named("Center", "CenterHorizontally", "CenterStart", "TopStart"),
    Arrangement: named("Center"),
    Brush: { verticalGradient: stops => stops },
    CircleShape: "CircleShape",
    Color: Object.assign(value => value, { Transparent: "transparent" }),
    ColorProvider: (day, night) => [day, night],
    ContentScale: named("Fit"),
    FontWeight: numbered([
      ["Normal", 400],
      ["SemiBold", 600],
      ["Bold", 700],
    ]),
    Path: value => value,
    TextOverflow: named("Ellipsis"),
    openUrl: address => address,
  };

  // %% measuring texts

  const LINE_HEIGHT = 1.17;
  const EMOJI_WIDTH = 1.25;

  function widthOf(text, { fontSize, fontWeight = 400 }, fontScale) {
    const widths = letterWidths[fontWeight > 400 ? "bold" : "regular"];
    const widthOfLetter = letter =>
      letter in widths ? widths[letter] / 1000 : /\p{Emoji}/u.test(letter) ? EMOJI_WIDTH : 1;
    const letters = [...text].filter(letter => !/\p{M}/u.test(letter));
    const total = letters.reduce((sum, letter) => sum + widthOfLetter(letter), 0);
    return total * fontSize * fontScale;
  }

  // %% colours

  const hexOf = value =>
    typeof value === "string" ? value : "#" + (value % 0x1000000).toString(16).padStart(6, "0");
  const paintOf = ([day, night]) => ({ day: hexOf(day), night: hexOf(night) });

  function paintsIn(canvas) {
    const paints = [];
    canvas.content[0]({ drawPath: ({ color }) => paints.push(paintOf(color)) });
    return paints;
  }

  // %% laying the tree out

  class Screen {
    constructor({ size: { width, height }, fontScale }) {
      this.fontScale = fontScale;
      this.pieces = [];
      this.room = { left: 0, top: 0, width, height };
    }

    add(kind, place, more = {}) {
      const words = { text: "", address: "", description: "" };
      const nothing = { ...words, holder: null, isCut: false, paints: [] };
      this.pieces.push({ kind, ...place, ...nothing, ...more });
      return this.pieces.length - 1;
    }

    // A node stands in the room that its steps leave it, and never reaches out of it.
    lay(one, room, holder = null, alignment = "TopStart") {
      let place = { ...room };
      let within = holder;
      const description = one.steps.find(({ name }) => name === "semantics")?.values[0];
      for (const { name, values } of one.steps) {
        if (name === "padding") place = this.padded(place, values[0]);
        if (name === "size") place = this.sized(place, values);
        if (name === "background")
          this.add("plate", place, { holder: within, paints: [paintOf(values[0])] });
        if (name === "toggleable")
          within = this.add("area", place, {
            address: values[1],
            description: description?.contentDescription ?? "",
          });
      }
      this.record(one, place, within, alignment);
      const { contentAlignment } = one.parameters;
      for (const child of one.children) this.lay(child, place, within, contentAlignment);
    }

    padded(place, { start, top }) {
      const width = Math.max(0, place.width - start);
      const height = Math.max(0, place.height - top);
      return { left: place.left + start, top: place.top + top, width, height };
    }

    sized(place, [width, height]) {
      if (!(width >= 0 && height >= 0)) throw new Error(`No such size: ${width}x${height}`);
      const [widest, highest] = [place.width, place.height];
      return { ...place, width: Math.min(width, widest), height: Math.min(height, highest) };
    }

    record(one, place, holder, alignment) {
      if (one.kind === "Text") this.recordText(one, place, holder, alignment);
      if (one.kind === "Canvas") this.add("drawing", place, { holder, paints: paintsIn(one) });
      if (one.kind === "Surface")
        this.add("ground", place, { paints: one.parameters.color.map(([, c]) => paintOf(c)) });
      if (one.kind === "Image") this.add("picture", place, { holder, address: one.content[0] });
    }

    recordText({ content, parameters }, place, holder, alignment) {
      const lines = String(content[0]).split("\n");
      const widths = lines.map(line => widthOf(line, parameters, this.fontScale));
      const width = Math.max(...widths);
      const linesAbove = parameters.lineHeight * (lines.length - 1);
      const height = (linesAbove + parameters.fontSize * LINE_HEIGHT) * this.fontScale;
      const spare = { across: place.width - width, down: place.height - height };
      const ink = {
        left: place.left + (alignment === "Center" ? spare.across / 2 : 0),
        top: place.top + (alignment === "TopStart" ? 0 : spare.down / 2),
        width,
        height,
      };
      const text = lines.join(" ");
      const paints = [paintOf(parameters.color)];
      const isCut = Math.min(spare.across, spare.down) < -0.5;
      this.add("text", ink, { text, holder, isCut, paints });
    }
  }

  // %% running the widget

  const names = [...Object.keys(phone), "fetch"];
  const run = new Function(...names, `"use strict";\nlet widget;\n${program}\nreturn widget;`);
  const widgetFor = fetch => run(...Object.values(phone), fetch);

  function answer(reply, address, asked) {
    asked.push(address);
    if (!reply.status) return Promise.reject(new Error("no network"));
    const ok = reply.status >= 200 && reply.status < 300;
    return Promise.resolve({
      ok,
      status: reply.status,
      json: async () => JSON.parse(reply.text),
    });
  }

  function wordsIn(one) {
    const own = one.kind === "Text" ? [String(one.content[0]).replaceAll("\n", " ")] : [];
    return [...own, ...one.children.flatMap(wordsIn)];
  }

  async function shown(visit) {
    const asked = [];
    let reply;
    const widget = widgetFor(address => answer(reply, address, asked));
    const state = JSON.parse(JSON.stringify(widget.initialState));
    const now = Date.parse(visit.lookedAt);
    const settings = visit.settings ?? undefined;
    const context = { ...visit, ...visit.size, now, state, settings };
    let failures = 0;
    for (reply of visit.replies) {
      const loaded = { ...context, state: JSON.parse(JSON.stringify(state)) };
      const isGood = await widget.load(loaded).then(
        () => true,
        () => false,
      );
      if (isGood) Object.assign(state, loaded.state);
      failures += isGood ? 0 : 1;
    }
    const screen = new Screen(visit);
    screen.lay(widget.render(context), screen.room);
    const { circular, rectangular } = widget.lockScreen;
    return {
      pieces: screen.pieces,
      asked,
      failures,
      changes: widget.timeline(context).map(({ at }) => new Date(at).toISOString()),
      circle: wordsIn(circular({ ...context, width: 68, height: 68 })),
      rectangle: wordsIn(rectangular({ ...context, width: 154, height: 68 })),
    };
  }

  const screens = [];
  for (const visit of visits) screens.push(await shown(visit));
  // A page hands one text over far faster than all the objects in it.
  return JSON.stringify(screens);
};
