// A small robot in a quiet garden, beside what to work on next. The tasks come from the
// plan site's phone-widget.json, and every button opens a page of that site.

// %% where everything comes from

// The one address to replace. The host of it stands in the "hosts" of widget.json too.
const SITE = "https://example.github.io/plan-site/";
const PICTURES =
  "https://raw.githubusercontent.com/KAOS-public/basstler/main/assets/phone-widget/";

const M = Modifier;
const HOUR = 60 * 60 * 1000;
const DAY = 24 * HOUR;

// %% measures

// Phones give a widget up to this much less height than they report. They then paint it
// smaller, but leave the tap areas where they were.
const MISSING_HEIGHT = 13;
const FREE_FOOT = 14;
const TAP_EDGE = 8;
const SMALLEST_TAP = 32;
const GAP = 8;
const LINE_SPACING = 1.25;
const SPEECH_SIDE = 12;
const SPEECH_AIR = 14;
const LONGEST_TAIL = 40;
const FOOT_HEIGHT = 28;
const FOOT_AIR = 6;
const GROUND_AIR = 10;
const SOLES_ROOM = 5;
const BAND_TOP = 8;
const LEAST_WORDS = 130;
const FLAT = 150;
const LEAST_NAME_ROOM = 110;
// So wide the first button may always be, times the size of the letters.
const USUAL_PILL = 90;
const MOST_TIP_LINES = 4;
// Some phones have a wider font than the one the letters were measured in.
const FONT_TOLERANCE = 1.04;
const AGE_WORTH_SAYING = 2 * DAY + HOUR;

const LEAD = { size: 15, weight: FontWeight.SemiBold };
const SMALL_LEAD = { size: 13, weight: FontWeight.SemiBold };
const PLAIN = { size: 13, weight: FontWeight.Normal };
const DETAIL = { size: 12, weight: FontWeight.Normal };
const BUTTON = { size: 13, weight: FontWeight.Bold };
const QUIET_BUTTON = { size: 12, weight: FontWeight.SemiBold };
const title = size => ({ size, weight: FontWeight.Bold });
const taskName = size => ({ size, weight: FontWeight.SemiBold });

// %% colours

const COLOUR_NAMES = ["sky", "horizon", "farHill", "ground", "shade", "ink", "stone"];
// Each palette by day and by night, in the order of COLOUR_NAMES.
const PALETTES = {
  "Sea glass": [
    ["#F1F9FC", "#D3E9F4", "#C3E4EA", "#CDECDF", "#9CCFCB", "#1F6974", "#7FC4D2"],
    ["#1D424D", "#23505E", "#245A62", "#28605D", "#17393F", "#E6F5F6", "#6DB2BD"],
  ],
  "Morning sky": [
    ["#F2F8FE", "#D9E9FA", "#C6DEF6", "#D0EAEA", "#A3C6E2", "#2A628F", "#8DBDE8"],
    ["#213C57", "#28496A", "#2B5174", "#2C5B69", "#193046", "#E8F2FB", "#7BA8D1"],
  ],
  "Fresh mint": [
    ["#F3FBF6", "#D6F0E5", "#C4E8DA", "#DCEFCF", "#A4D2B4", "#2A6A51", "#8CCFAF"],
    ["#214838", "#285645", "#2B5F4D", "#38634A", "#183629", "#E8F6EE", "#79B697"],
  ],
  Lavender: [
    ["#F8F6FE", "#E8E2F9", "#D9D2F4", "#D8EAE8", "#BBB2E2", "#5B5691", "#B5A9E6"],
    ["#353160", "#413C72", "#494380", "#40566C", "#28244A", "#F0EDFA", "#9C90CC"],
  ],
  Peach: [
    ["#FFF9F3", "#FEE9DC", "#FCD8C6", "#E6EBD3", "#EABCA4", "#8C4F36", "#F4B392"],
    ["#53362B", "#644136", "#704839", "#5F5439", "#3D271F", "#FCEFE7", "#D0957A"],
  ],
  Blossom: [
    ["#FFF7F9", "#FBE6ED", "#F8D6E1", "#E0EBDD", "#E4B2C3", "#8D4766", "#EDA9C0"],
    ["#502F3E", "#60384B", "#6C3F55", "#515645", "#3A202C", "#FBEDF2", "#C98AA1"],
  ],
  "Deep sage": [
    ["#506B5B", "#48634F", "#3F5A48", "#365041", "#293E31", "#F8F3E7", "#CC8B6C"],
    ["#2B4034", "#33493C", "#385143", "#3D5847", "#1F2F26", "#F1EBDC", "#B87A5E"],
  ],
};
const DARK_BY_DAY = "Deep sage";
const LIGHTS = { PHONE: "Follow the phone", LIGHT: "Always light", DARK: "Always dark" };

// A phone that has no settings yet gets the usual palette and follows its own light.
const paletteOf = ({ settings }) =>
  PALETTES[settings?.colours] ? settings.colours : "Sea glass";

// Some phones paint a large form black when its colour lets nothing through.
const slightlyThin = hex => Color(Number("0xFC" + hex.slice(1)));

// The colours of the chosen palette. Drawings take them passed through slightlyThin.
function coloursOf(ctx, finish = hex => hex) {
  const light = ctx.settings?.light;
  const name = paletteOf(ctx);
  const [day, night] = PALETTES[name];
  const tone = (byDay, byNight) =>
    ColorProvider(
      finish(light === LIGHTS.DARK ? byNight : byDay),
      finish(light === LIGHTS.LIGHT ? byDay : byNight),
    );
  const isDark = name === DARK_BY_DAY;
  return {
    ...Object.fromEntries(COLOUR_NAMES.map((key, i) => [key, tone(day[i], night[i])])),
    plate: tone(isDark ? "#293E31" : "#FFFFFF", night[COLOUR_NAMES.indexOf("shade")]),
    paleStone: tone(isDark ? "#F8F3E7" : "#FFFFFF", "#EDF3F3"),
    leaf: tone(isDark ? "#A9C48F" : "#5FB595", "#86C5A5"),
    sun: tone("#FCE0A0", "#F0DDAE"),
    ray: tone("#F0C678", "#D9BC83"),
    onSun: tone("#1F3A3F", "#1F2F33"),
  };
}

// %% the robot's day

// What the robot can do. Its speech ends at `side`, or at `top` where the speech stands over
// it, in the units of the picture. Each scene has one line for a day.
const SCENES = {
  stretch: {
    side: [-12, 57],
    top: [23, 17],
    lines: [
      "Arms up. The sun does it too.",
      "One stretch for me, one for the tulips.",
      "I oiled a knee. The garden applauded.",
      "Good morning, moss. You look rested.",
    ],
  },
  water: {
    side: [-18, 67],
    top: [14, 26],
    lines: [
      "The daisies asked for sparkling.",
      "I watered a stone. It seemed pleased.",
      "One drop for the fern, one for luck.",
      "The snail has booked a second shower.",
    ],
  },
  review: {
    side: [-17, 69],
    top: [15, 26],
    chick: "watches",
    lines: [
      "I read every line. The commas waved.",
      "Found a bug. It lives in the roses now.",
      "Looks good to me. Tasty, says the chick.",
      "The magnifying glass found my glasses.",
    ],
  },
  code: {
    side: [-13, 62],
    top: [23, 22],
    lines: [
      "It compiles! The tulips had no doubts.",
      "I fixed a loop. I fixed a loop.",
      "Two tabs open: one code, one butterflies.",
      "The mouse left. It was a real mouse.",
    ],
  },
  tea: {
    side: [-17, 63],
    top: [16, 22],
    lines: [
      "Tea first. Then the rest of the garden.",
      "The tea is loading. Mostly steam so far.",
      "One sugar and a small cloud, please.",
      "The chick ordered a worm latte.",
    ],
  },
  bird: {
    side: [-7, 51],
    top: [34, 17],
    hasChickOnHead: true,
    lines: [
      "There is a bird on my head. We are fine.",
      "I am a tree now. Please speak softly.",
      "My new hat sings. Best hat so far.",
      "The bird says hello. I only translate.",
    ],
  },
  build: {
    side: [-4, 46],
    top: [39, 15],
    lines: [
      "I built a shed for the smaller shed.",
      "One screw is left over. It is art now.",
      "Measured twice. The snail measured once.",
      "The plank and I agreed on a corner.",
    ],
  },
  read: {
    side: [-9, 61],
    top: [30, 25],
    chick: "watches",
    lines: [
      "Good book. The worm in it agrees.",
      "Chapter two: the cactus did it.",
      "I read to the ferns. They lean in.",
      "This book has leaves too. We get along.",
    ],
  },
  knitting: {
    side: [-10, 63],
    top: [27, 25],
    chick: "scarf",
    lines: [
      "A scarf for the chick, a hat for the hill.",
      "Knit one, purl one, chase the ball.",
      "The cloud wants its wool back.",
      "It is a sock. Or a very small tent.",
    ],
  },
  write: {
    side: [-1, 48],
    top: [43, 19],
    lines: [
      "Dear diary, the moss is doing well.",
      "I wrote a poem. The snail is still reading.",
      "Headline of the day: carrot grows, quietly.",
      "I drew a map of the garden. North is soft.",
    ],
  },
  think: {
    side: [-3, 48],
    top: [41, 18],
    lines: [
      "If a leaf falls, does it file a report?",
      "I think, therefore I hum.",
      "Deep thought: soup is a warm pond.",
      "What do stones do for fun? They wait.",
    ],
  },
  sleep: { chick: "sleeps", lines: [] },
};
const ALL_LINES = Object.values(SCENES).flatMap(scene => scene.lines);

// From which hour the robot does what. One of the scenes is chosen for a day.
const HOURS = [
  { from: 6, scenes: ["stretch", "water"] },
  { from: 9, scenes: ["review", "code"] },
  { from: 12, scenes: ["tea", "bird"] },
  { from: 15, scenes: ["build", "read"] },
  { from: 19, scenes: ["knitting", "write", "think"] },
  { from: 22, scenes: ["sleep"] },
];

// Tells the hour and the number of the day at the phone's place.
function clockOf(timeZone) {
  const format = new Intl.DateTimeFormat("en-US", {
    timeZone,
    year: "numeric",
    month: "numeric",
    day: "numeric",
    hour: "numeric",
    hourCycle: "h23",
  });
  return time => {
    const parts = format.formatToParts(new Date(time));
    const numberOf = type => Number(parts.find(part => part.type === type).value);
    const midnight = Date.UTC(numberOf("year"), numberOf("month") - 1, numberOf("day"));
    return { hour: numberOf("hour"), day: midnight / DAY };
  };
}

function sceneAt({ now, timeZone }) {
  const { hour, day } = clockOf(timeZone)(now);
  const { scenes } = HOURS.findLast(({ from }) => from <= hour) ?? HOURS.at(-1);
  const act = scenes[day % scenes.length];
  const { chick = "looks", lines, ...pose } = SCENES[act];
  const line = lines[Math.floor(day / scenes.length) % lines.length] ?? "";
  return { ...pose, act, chick, line };
}

// %% reading the site's file

// An address below the site, with no step back out of it.
const PAGE_OF_SITE = /^(?!.*(?:\.\.|%2e))[\w.~!$&'()*+,;=:@/?#%-]*$/i;
const LONGEST_ADDRESS = 800;
const LONGEST_TEXT = 300;
const MOST_TASKS = 20;
const MOST_STONES = 18;

// A text on one line, without letters that are invisible or stand on one another.
function cleanText(value) {
  if (typeof value !== "string") return "";
  const visible = value
    .slice(0, LONGEST_TEXT)
    .replace(/[\p{Cc}\p{Cs}\s]+/gu, " ")
    .replace(/[\p{Cf}\p{Co}\p{Cn}]/gu, "")
    .replace(/(\p{M}{3})\p{M}+/gu, "$1");
  return visible.trim();
}

const listOf = value => (Array.isArray(value) ? value : []);
const countOf = value => (Number.isFinite(value) && value > 0 ? Math.round(value) : 0);

// The address, or null for one that is not a page of the site.
function pageOf(link) {
  const url = link?.url;
  if (typeof url !== "string" || url.length > LONGEST_ADDRESS) return null;
  return url.startsWith(SITE) && PAGE_OF_SITE.test(url.slice(SITE.length)) ? url : null;
}

// What a button says and opens, or null where the file has no such page.
function buttonOf(link) {
  const url = pageOf(link);
  const label = cleanText(link?.label);
  return url && label ? { label, url } : null;
}

const firstButtonOf = value => listOf(value?.actions).map(buttonOf).find(Boolean) ?? null;

function taskOf(task) {
  return {
    title: cleanText(task?.title),
    place: cleanText(task?.place).replace(/[_-]+/g, " ").trim(),
    time: cleanText(task?.time),
    button: firstButtonOf(task),
  };
}

function insightOf(insight) {
  const text = cleanText(insight?.text);
  if (!text) return null;
  return {
    number: cleanText(insight.big),
    text,
    tip: cleanText(insight.tip),
    button: firstButtonOf(insight),
  };
}

function stateOf(file) {
  return {
    builtAt: Date.parse(file.at),
    tasks: file.tasks
      .map(taskOf)
      .filter(task => task.title)
      .slice(0, MOST_TASKS),
    waiting: countOf(file.waiting),
    seeAll: buttonOf(file.more),
    home: pageOf(file.home) ?? pageOf(file.more),
    insight: insightOf(file.insight),
  };
}

// A file that did not come or is broken throws, so that the last good state stays.
async function readSite() {
  const reply = await fetch(SITE + "phone-widget.json");
  if (!reply.ok) throw new Error("The site answered " + reply.status);
  const file = await reply.json();
  if (!Array.isArray(file?.tasks) || Number.isNaN(Date.parse(file.at)))
    throw new Error("The site's file has another shape");
  return stateOf(file);
}

// %% fitting texts

// How wide a letter is, as a part of its size: the first kind that holds it.
const LETTER_WIDTHS = [
  [/[ijlI.,:;'’|![\] ·]/, 0.28],
  [/[ftr()"/{}^*_`-]/, 0.38],
  [/[a-ln-vx-zßà-öø-ÿ0-9]/, 0.56],
  [/[mwMW@%…]/, 0.88],
  [/[A-Z]/, 0.67],
  [/\p{Emoji_Presentation}/u, 1.3],
  [/[\u0000-\u10FF]/, 0.8],
  [/[^]/u, 1.05],
];
const WIDTHS_FOUND = new Map();

function letterWidth(letter) {
  if (!WIDTHS_FOUND.has(letter))
    WIDTHS_FOUND.set(letter, LETTER_WIDTHS.find(([kind]) => kind.test(letter))[1]);
  return WIDTHS_FOUND.get(letter);
}

const joined = (...texts) => texts.filter(Boolean).join(" · ");

// Measures texts in the letters of the phone, and breaks them into lines.
class Letters {
  constructor(fontScale) {
    this.fontScale = fontScale;
    this.partsOf = new Map();
  }

  widthOf(text, { size }) {
    if (!this.partsOf.has(text))
      this.partsOf.set(
        text,
        [...text].reduce((sum, letter) => sum + letterWidth(letter), 0),
      );
    return this.partsOf.get(text) * size * this.fontScale * FONT_TOLERANCE;
  }

  heightOf({ size }) {
    return size * LINE_SPACING * this.fontScale;
  }

  fits(text, style, room) {
    return this.widthOf(text, style) <= room;
  }

  // The first text that has room, or an empty one.
  firstFitting(texts, style, room) {
    return texts.find(text => text && this.fits(text, style, room)) ?? "";
  }

  // The start of a word that is longer than a line.
  startOf(word, style, room) {
    const letters = [...word];
    while (letters.length > 1 && !this.fits(letters.join(""), style, room)) letters.pop();
    return letters.join("");
  }

  // The text in one line, cut at a word's end where it is too long.
  cut(text, style, room) {
    if (this.fits(text, style, room)) return text;
    const words = text.split(" ");
    while (words.length && !this.fits(words.join(" ") + "…", style, room)) words.pop();
    const start = words.join(" ").replace(/[\s,;:·-]+$/, "");
    return (start || this.startOf(text, style, room - this.widthOf("…", style))) + "…";
  }

  // All lines that the text needs. A word longer than a line goes on in the next one.
  wrap(text, style, room) {
    const lines = [];
    let line = "";
    for (const word of text.split(" ")) {
      const longer = line ? line + " " + word : word;
      if (this.fits(longer, style, room)) {
        line = longer;
        continue;
      }
      if (line) lines.push(line);
      line = word;
      while (!this.fits(line, style, room) && [...line].length > 1) {
        lines.push(this.startOf(line, style, room));
        line = line.slice(lines.at(-1).length);
      }
    }
    return [...lines, line];
  }

  // At most so many lines of an even length; a longer text is cut in the last one.
  lines(text, style, room, most) {
    const all = this.wrap(text, style, room);
    if (all.length > most) {
      const rest = all.slice(most - 1).join(" ");
      return [...all.slice(0, most - 1), this.cut(rest, style, room)];
    }
    let narrower = room;
    while (this.isWhole(text, style, narrower - 4, all.length)) narrower -= 4;
    return this.wrap(text, style, narrower);
  }

  // Whether the text stands in so many lines with no word broken.
  isWhole(text, style, room, most) {
    return (
      this.wrap(text, style, room).length <= most &&
      text.split(" ").every(word => this.fits(word, style, room))
    );
  }

  // The first of the styles in which the whole text has room, else the last one. isCramped:
  // whether more height would show more of the text.
  fitted(text, styles, room, { most = 2, height = Infinity } = {}) {
    const linesIn = style => Math.min(most, Math.floor(height / this.heightOf(style)));
    const style =
      styles.find(one => this.isWhole(text, one, room, linesIn(one))) ?? styles.at(-1);
    const isCramped = linesIn(style) < Math.min(most, this.wrap(text, style, room).length);
    const lines = this.lines(text, style, room, Math.max(1, linesIn(style)));
    return { style, lines, isCramped };
  }

  blockHeight({ style, lines }) {
    return lines.length * this.heightOf(style);
  }
}

// %% placing

// Every piece of the widget has its own place, and is a function of the corner it is placed
// from, so that a tap area can hold the pieces it belongs to.
const box = (left, top, width, height) => ({ left, top, width, height });
const piecesFrom = (pieces, corner) =>
  [pieces]
    .flat(Infinity)
    .filter(Boolean)
    .map(piece => piece(corner));

const placed =
  (place, content, contentAlignment = Alignment.TopStart) =>
  corner =>
    Box(
      M.padding({
        start: Math.max(0, place.left - corner.left),
        top: Math.max(0, place.top - corner.top),
      }).size(place.width, place.height),
      { contentAlignment },
      content,
    );

// %% drawing

const rounded = number => Math.round(number * 100) / 100;
const point = (x, y) => rounded(x) + " " + rounded(y);
const ROUND = 0.5523;

// An oval around a middle. More squareness than ROUND makes a soft pebble.
function ovalPath(x, y, halfWidth, halfHeight, squareness = ROUND) {
  const [dx, dy] = [halfWidth * squareness, halfHeight * squareness];
  const [left, right, top, foot] = [
    x - halfWidth,
    x + halfWidth,
    y - halfHeight,
    y + halfHeight,
  ];
  return (
    `M${point(x, top)}C${point(x + dx, top)} ${point(right, y - dy)} ${point(right, y)}` +
    `C${point(right, y + dy)} ${point(x + dx, foot)} ${point(x, foot)}` +
    `C${point(x - dx, foot)} ${point(left, y + dy)} ${point(left, y)}` +
    `C${point(left, y - dy)} ${point(x - dx, top)} ${point(x, top)}Z`
  );
}

// Forms in a canvas just as large as they are: phones leave out large or many drawings.
const drawing = (place, forms) =>
  placed(
    place,
    Canvas(M.size(place.width, place.height), canvas =>
      forms.forEach(({ path, color }) => canvas.drawPath({ path: Path(path), color })),
    ),
  );

const LOGO = {
  width: 19,
  height: 22,
  body:
    "M2.22 5.1L2.22 13.68C2.22 17.23 4.47 20.39 7.83 21.55C11.19 22.7 14.91 21.6 17.09 18.8" +
    "C19.28 16 19.45 12.13 17.52 9.15C15.58 6.17 11.97 4.75 8.53 5.61" +
    "C7.75 5.8 7.27 6.59 7.47 7.37C7.66 8.15 8.45 8.62 9.23 8.43" +
    "C11.47 7.87 13.82 8.79 15.08 10.73C16.34 12.67 16.23 15.19 14.8 17.01" +
    "C13.38 18.84 10.96 19.55 8.78 18.8C6.59 18.05 5.12 15.99 5.12 13.68L5.12 5.1" +
    "C5.12 4.29 4.47 3.64 3.67 3.64C2.87 3.64 2.22 4.29 2.22 5.1Z",
  leaves: [
    [3.67, 4.44, 6.6, 50],
    [3.67, 4.44, 4.75, -50],
  ],
};

// A leaf from its foot, so long and turned so far to the right.
function leafPath(x, y, length, degrees) {
  const turn = (degrees * Math.PI) / 180;
  const at = (across, along) =>
    point(
      x + length * (across * Math.cos(turn) + along * Math.sin(turn)),
      y + length * (across * Math.sin(turn) - along * Math.cos(turn)),
    );
  return (
    `M${at(0, 0)}C${at(-0.42, 0.3)} ${at(-0.3, 0.8)} ${at(0, 1)}` +
    `C${at(0.3, 0.8)} ${at(0.42, 0.3)} ${at(0, 0)}Z`
  );
}

function logoForms(colours) {
  const eyes = [8.68, 13.17].map(x => ovalPath(x, 13.42, 1.27, 1.9));
  return [
    { path: LOGO.body + eyes.join(""), color: colours.ink },
    { path: LOGO.leaves.map(leaf => leafPath(...leaf)).join(""), color: colours.leaf },
  ];
}

const SUN_RADIUS = 24;
const SUN_RAY = 8;

function sunForms(colours) {
  const middle = SUN_RADIUS + SUN_RAY;
  const rays = Array.from({ length: 12 }, (_, i) => {
    const turn = (i * Math.PI) / 6;
    const foot = SUN_RADIUS + 1;
    return leafPath(
      middle + foot * Math.sin(turn),
      middle - foot * Math.cos(turn),
      SUN_RAY - 2,
      i * 30,
    );
  });
  return [
    { path: ovalPath(middle, middle, SUN_RADIUS, SUN_RADIUS), color: colours.sun },
    { path: rays.join(""), color: colours.ray },
  ];
}

// The speech of the robot: a pebble, and a tail to where the robot's words come from.
function speechForms(place, tail, isOver, colour) {
  const { width, height } = place;
  const [tailX, tailY] = [tail.x - place.left, tail.y - place.top];
  const x = Math.max(24, Math.min(width - 24, tailX));
  const y = Math.max(15, Math.min(height - 15, tailY));
  const end = point(tailX, tailY);
  const tailPath = isOver
    ? `M${point(x - 9, height - 5)}Q${point(x, height + 2)} ${end}` +
      `Q${point(x + 9, height + 3)} ${point(x + 9, height - 5)}Z`
    : `M${point(width - 7, y - 8)}Q${point(width + 1, y - 2)} ${end}` +
      `Q${point(width + 1, y + 7)} ${point(width - 7, y + 8)}Z`;
  const pebble = ovalPath(width / 2, height / 2, width / 2, height / 2, 0.9);
  return [{ path: pebble + tailPath, color: colour }];
}

// %% the robot and its stones

// The pictures reach from this corner of the figure, in the units they were drawn in. The
// robot stands on y = 130, and its soles reach 7 below that.
const ROBOT_FRAME = box(-15, -145, 148, 154);
const CHICK_FRAME = box(-13, -24, 28, 28);
const ROBOT_FOOT = 130;
const SOLES = 7;
const FIGURE = { left: 14, height: 143, width: 122, widthWithStones: 160, stonesAt: 141 };
const LARGEST_SCALE = 1.5;
const SMALLEST_SCALE = 0.3;

// One river stone for each piece of work that waits, each smaller than the one below it.
function stonePile(count) {
  const steps = Math.max(count - 1, 12);
  const thin = Math.min(1, 14 / count);
  const sideways = [0, 1.3, -1, 0.8, -1.4];
  let height = 0;
  return Array.from({ length: count }, (_, i) => {
    const thickness = (7.4 - (2.6 * i) / steps) * thin;
    height += thickness;
    return {
      x: sideways[i % sideways.length],
      top: height,
      halfWidth: 18 - (10 * i) / steps,
      thickness,
    };
  });
}

// The robot with its stones, standing on the ground at a scale.
class Robot {
  constructor({ scene, waiting, palette, left, ground, scale }) {
    Object.assign(this, { scene, palette, left, ground, scale });
    this.stones = stonePile(Math.min(waiting, MOST_STONES));
  }

  // Where the speech ends, beside the robot or over it.
  tail(isOver) {
    const [x, y] = this.scene[isOver ? "top" : "side"];
    return {
      x: this.left + x * this.scale,
      y: this.ground + (y - ROBOT_FOOT) * this.scale,
    };
  }

  picture(name, frame, { x, y, scale, label }) {
    const place = box(
      Math.max(0, x + frame.left * scale),
      Math.max(0, y + frame.top * scale),
      frame.width * scale,
      frame.height * scale,
    );
    const look = { contentScale: ContentScale.Fit, contentDescription: label };
    const image = Image(
      `${PICTURES}${this.palette}/${name}.png`,
      M.size(place.width, place.height),
      look,
    );
    // While a picture has not come, nothing stands in its place.
    const noPlaceholder = { surfaceVariant: Color.Transparent };
    return placed(place, MaterialTheme({ colorScheme: noPlaceholder }, image));
  }

  pieces(colours) {
    const figure = this.picture(this.scene.act, ROBOT_FRAME, {
      x: this.left,
      y: this.ground,
      scale: this.scale,
      label: "The garden robot",
    });
    if (!this.stones.length) return [figure];
    if (this.scene.hasChickOnHead) return [this.pile(colours), figure];
    return [this.pile(colours), this.chick(), figure];
  }

  // Where a raised arm of it can end.
  get reach() {
    return this.left - FIGURE.left * this.scale;
  }

  get stonesAt() {
    return this.left + FIGURE.stonesAt * this.scale;
  }

  pile(colours) {
    const { scale, stones } = this;
    const halfWidth = 20 * scale;
    const height = stones.at(-1).top * scale;
    const formOf = (color, isOdd) => ({
      color,
      path: stones
        .filter((_, i) => i % 2 === isOdd)
        .map(({ x, top, halfWidth: half, thickness }) =>
          ovalPath(
            halfWidth + x * scale,
            height + (thickness / 2 - top) * scale,
            half * scale,
            (thickness * scale) / 2,
          ),
        )
        .join(""),
    });
    const forms = [formOf(colours.stone, 0), formOf(colours.paleStone, 1)];
    return drawing(
      box(this.stonesAt - halfWidth, this.ground - height, 2 * halfWidth, height),
      forms.filter(({ path }) => path),
    );
  }

  chick() {
    return this.picture("chick-" + this.scene.chick, CHICK_FRAME, {
      x: this.stonesAt,
      y: this.ground + (1.6 - this.stones.at(-1).top) * this.scale,
      scale: this.scale * 1.2,
      label: this.stones.length + " stones wait",
    });
  }
}

// %% what every layout shares

// The ground changes its colour below the crest of a hill, by so much.
const BELOW_CREST = 14;
const HILL_FOOT = 18;
const GROUND_DROP = 9;
const BAND_DROP = 7;

// The words where no task stands.
const FIRST_VISIT = { title: "On its way", message: "The tasks come soon." };
const NOTHING_TO_DO = { title: "Nothing to do", message: "Enjoy the garden." };
const emptyWords = ({ builtAt }) => (builtAt ? NOTHING_TO_DO : FIRST_VISIT);

class Layout {
  constructor(ctx) {
    const { width, height, state, fontScale, now } = ctx;
    Object.assign(this, { width, height, state });
    this.edge = width < 150 || height < 130 ? 16 : 20;
    this.left = this.edge;
    this.right = width - this.edge;
    this.room = this.right - this.left;
    this.top = this.edge - 3;
    this.foot = height - FREE_FOOT;
    this.letters = new Letters(fontScale);
    this.controlScale = Math.min(fontScale, 1.25);
    this.pillHeight = 30 * this.controlScale;
    this.colours = coloursOf(ctx);
    this.drawnColours = coloursOf(ctx, slightlyThin);
    this.palette = paletteOf(ctx).toLowerCase().replace(" ", "-");
    this.scene = sceneAt(ctx);
    [this.first, ...this.next] = state.tasks;
    this.empty = emptyWords(state);
    this.ages = state.builtAt ? this.agesAt(now - state.builtAt) : [];
  }

  // What is said of old data, in words and shorter.
  agesAt(age) {
    const days = Math.floor(age / DAY);
    return age < AGE_WORTH_SAYING ? [] : [days + " days old", days + " d old"];
  }

  // The same where a text does not say it yet.
  agesUnsaidIn(text) {
    return this.ages.some(age => text.includes(age)) ? [] : this.ages;
  }

  root(background, pieces) {
    const nodes = piecesFrom(pieces, box(0, 0, 0, 0));
    const { ink, sky } = this.colours;
    return MaterialTheme(
      { colorScheme: { primary: ink, onPrimary: sky } },
      Surface({ color: background, contentColor: ink }, Box(M.fillMaxSize(), ...nodes)),
    );
  }

  // %% texts and buttons

  line(text, style, left, top, width, look) {
    return this.block({ style, lines: [text] }, left, top, width, look);
  }

  // Lines under one another, in one text, so that a screen reader reads them as one.
  block({ style, lines }, left, top, width, look = {}) {
    if (!lines.length) return [];
    const words = Text(lines.join("\n"), {
      fontSize: style.size,
      lineHeight: style.size * LINE_SPACING,
      fontWeight: style.weight,
      color: look.colour ?? this.colours.ink,
      letterSpacing: 0,
      maxLines: lines.length,
      overflow: TextOverflow.Ellipsis,
    });
    const place = box(left, top, width, this.letters.blockHeight({ style, lines }));
    return placed(place, words, look.alignment ?? Alignment.CenterStart);
  }

  pillWidth(button, most = this.room) {
    if (!button) return 0;
    return Math.min(most, Math.max(56, this.letters.widthOf(button.label, BUTTON) + 26));
  }

  plate(label, style, place, { colour, ink }) {
    const text = this.letters.cut(label, style, place.width - 12);
    const height = this.letters.heightOf(style);
    const middle = place.top + (place.height - height) / 2;
    const look = { colour: ink, alignment: Alignment.Center };
    return [
      placed(place, Box(M.fillMaxSize().background(colour, CircleShape))),
      this.line(text, style, place.left + 4, middle, place.width - 8, look),
    ];
  }

  pill(button, left, top, width = this.pillWidth(button), isStrong = false) {
    if (!button) return [];
    const { ink, sky, plate } = this.colours;
    const look = isStrong ? { colour: ink, ink: sky } : { colour: plate, ink };
    return this.plate(button.label, BUTTON, box(left, top, width, this.pillHeight), look);
  }

  // %% tap areas

  // Where a height lies between its places in the full and in the smaller picture.
  settled(y) {
    return y * (1 - MISSING_HEIGHT / this.height / 2);
  }

  // How far to the left the smaller picture moves what stands there.
  drift(x) {
    return (x * MISSING_HEIGHT) / this.height;
  }

  // The app makes no control of an empty area, so the area holds what it belongs to. It is a
  // check box that is never checked: one of those answers every tap and looks like nothing.
  tapArea(place, url, label, pieces) {
    if (!url) return pieces;
    const top = Math.max(TAP_EDGE, this.settled(place.top));
    const end = place.top + place.height;
    const foot = end >= this.height - TAP_EDGE ? this.height - TAP_EDGE : this.settled(end);
    return corner =>
      Box(
        M.padding({ start: place.left - corner.left, top: top - corner.top })
          .size(place.width, foot - top)
          .toggleable(false, openUrl(url))
          .semantics({ contentDescription: label }),
        ...piecesFrom(pieces, box(place.left, top)),
      );
  }

  // The area of a task, from side to side.
  taskArea(task, top, foot, pieces) {
    return this.wideArea(this.targetOf(task), top, foot, pieces);
  }

  wideArea(target, top, foot, pieces, right = this.width - TAP_EDGE) {
    const place = box(TAP_EDGE, top, right - TAP_EDGE, foot - top);
    return this.tapArea(place, target?.url, target?.says ?? target?.label, pieces);
  }

  // A task's button, with what a screen reader says of it beside its label.
  targetOf(task) {
    return task?.button && { ...task.button, says: task.button.label + ", " + task.title };
  }

  // %% the button for all tasks and the logo

  // What the button for all tasks says: its name, or how many there are where nothing else
  // does.
  get seeAllName() {
    return this.state.seeAll?.label ?? "";
  }

  get seeAllCount() {
    return this.next.length && this.seeAllName
      ? `All ${this.state.tasks.length}`
      : this.seeAllName;
  }

  seeAllWidth(label) {
    const width = this.letters.widthOf(label, QUIET_BUTTON) + 14;
    return Math.min(Math.max(48, width), 110 * this.controlScale);
  }

  // The button for all tasks, if it has a label, and the logo, at the right end of the first
  // line. left: where other things have to end.
  bar(label) {
    const { seeAll } = this.state;
    const { horizon, ink } = this.colours;
    const middle = this.top + LOGO.height / 2;
    const height = 22 * this.controlScale;
    const foot = Math.max(TAP_EDGE + SMALLEST_TAP + 4, middle + height / 2 + 3);
    const logoLeft = this.right - LOGO.width;
    const drift = this.drift(logoLeft + LOGO.width / 2);
    const plateRight = logoLeft - Math.max(GAP, drift - LOGO.width / 2);
    const plateLeft = plateRight - this.seeAllWidth(label);
    const hasSeeAll = !!label && plateLeft - drift - this.left > 50 * this.letters.fontScale;
    const logoFrom = Math.min(
      logoLeft - 4,
      this.width - TAP_EDGE - SMALLEST_TAP,
      logoLeft + 8 - drift,
    );
    const logoArea = hasSeeAll ? plateRight + 1 : logoFrom;
    const left = hasSeeAll ? plateLeft - drift - 3 : logoFrom;
    const place = box(plateLeft, middle - height / 2, plateRight - plateLeft, height);
    const pieces = [
      hasSeeAll &&
        this.tapArea(
          box(left, TAP_EDGE, logoArea - left, foot - TAP_EDGE),
          seeAll.url,
          seeAll.label,
          this.plate(label, QUIET_BUTTON, place, { colour: horizon, ink }),
        ),
      this.tapArea(
        box(logoArea, TAP_EDGE, this.width - TAP_EDGE - logoArea, foot - TAP_EDGE),
        this.state.home,
        "basstler, all tasks",
        [this.logo(logoLeft, this.top)],
      ),
    ];
    return { left, middle, foot, hasSeeAll, pieces };
  }

  logo(left, top) {
    return drawing(box(left, top, LOGO.width, LOGO.height), logoForms(this.drawnColours));
  }

  // %% the garden

  // A hill with its crest at x, y, which falls by drop at its farther side. Only its upper
  // edge is drawn: below it the background has its colour.
  hill({ x, y, drop }, color, foot) {
    const slope = drop / Math.max(x, this.width - x) ** 2;
    const top = Math.max(0, Math.floor(y));
    const heightAt = place => y + slope * (place - x) ** 2 - top;
    const bend = heightAt(0) - slope * x * this.width;
    const path =
      `M${point(0, heightAt(0))}Q${point(this.width / 2, bend)} ` +
      `${point(this.width, heightAt(this.width))}L${point(this.width, foot - top)}` +
      `L${point(0, foot - top)}Z`;
    return drawing(box(0, top, this.width, foot - top), [{ path, color }]);
  }

  groundCrest(ground) {
    return { x: this.width * 0.55, y: ground - 13, drop: GROUND_DROP };
  }

  bandCrest(band) {
    return { x: this.width * 0.4, y: band, drop: BAND_DROP };
  }

  // The sky fades down to the ground, and the ground to the band of the insight. All of it is
  // a gradient, as phones can paint one solid colour black.
  background(ground, band) {
    const { sky, horizon, ground: near, farHill } = this.colours;
    const changeAt = ({ y, drop }) => (y + drop + BELOW_CREST) / this.height;
    const first = changeAt(this.groundCrest(ground));
    const stops = [
      [0, sky],
      [first, horizon],
      [first + 0.001, near],
    ];
    if (!band) return Brush.verticalGradient([...stops, [1, near]]);
    const second = changeAt(this.bandCrest(band));
    const bandStops = [
      [second, near],
      [second + 0.001, farHill],
      [1, farHill],
    ];
    return Brush.verticalGradient([...stops, ...bandStops]);
  }

  hills(ground, farTop, band) {
    const top = Math.min(farTop, ground - 12);
    const { farHill, ground: near } = this.drawnColours;
    const far = { x: this.width * 0.12, y: top, drop: ground - top + 6 };
    const crest = this.groundCrest(ground);
    return [
      this.hill(far, farHill, ground - 3),
      this.hill(crest, near, crest.y + GROUND_DROP + HILL_FOOT),
      band && this.hill(this.bandCrest(band), farHill, band + BAND_DROP + HILL_FOOT),
    ];
  }

  // %% the robot and what it says

  get robotWidth() {
    return this.state.waiting ? FIGURE.widthWithStones : FIGURE.width;
  }

  robotScale(width, height) {
    return Math.min(
      LARGEST_SCALE,
      width / this.robotWidth,
      (height + SOLES_ROOM) / (FIGURE.height + SOLES),
    );
  }

  // The robot with its stones up to there. Its soles end above the words below.
  robotBefore(right, ground, scale) {
    const { scene, palette, state } = this;
    const left = right - this.robotWidth * scale;
    const stands = ground + Math.min(2, SOLES_ROOM - SOLES * scale);
    return new Robot({ scene, palette, waiting: state.waiting, left, ground: stands, scale });
  }

  robotInMiddle(ground, scale) {
    return this.robotBefore((this.width + this.robotWidth * scale) / 2, ground, scale);
  }

  // The height for the longest line, so that the hour changes no other place.
  speechHeight(room) {
    const counts = ALL_LINES.map(line => this.letters.wrap(line, PLAIN, room).length);
    return Math.max(...counts) * this.letters.heightOf(PLAIN) + SPEECH_AIR;
  }

  speech(robot, place, isOver) {
    const room = place.width - 2 * SPEECH_SIDE;
    const lines = this.letters.lines(this.scene.line, PLAIN, room, 9);
    const widest = Math.max(...lines.map(line => this.letters.widthOf(line, PLAIN)));
    const height = lines.length * this.letters.heightOf(PLAIN) + SPEECH_AIR;
    const tail = robot.tail(isOver);
    const top = isOver
      ? place.top + place.height - height
      : Math.max(place.top, Math.min(place.top + place.height - height, tail.y - height / 2));
    const width = Math.min(place.width, widest + 2 * SPEECH_SIDE);
    const left = isOver ? place.left : Math.max(place.left, tail.x - LONGEST_TAIL - width);
    const pebble = box(left, top, width, height);
    const [tailWidth, tailHeight] = [tail.x - left + 2, tail.y - top + 2];
    const canvas = box(left, top, Math.max(width, tailWidth), Math.max(height, tailHeight));
    return [
      drawing(canvas, speechForms(pebble, tail, isOver, this.drawnColours.plate)),
      this.block(
        { style: PLAIN, lines },
        left + SPEECH_SIDE,
        top + SPEECH_AIR / 2,
        width - SPEECH_SIDE,
      ),
    ];
  }

  // %% words over and under the tasks

  // The first of the plans, the fullest first, that has room, else the last one.
  planFrom(plans) {
    const measured = plans.map(plan => this.measured(plan)).filter(Boolean);
    return measured.find(plan => plan.fits) ?? measured.at(-1);
  }

  // What a task belongs to and its time, the fullest first. An old task is not for now.
  leadsOf(task) {
    const { ages } = this;
    if (!task) return ages.length ? ages : ["Today"];
    const { place, time } = task;
    if (ages.length) return [joined(ages[0], place, time), joined(ages[0], time), ...ages];
    return [joined("Now", place, time), joined(place, time), joined("Now", time), time, "Now"];
  }

  // The tasks that have no room, in one line: the next one by its whole name and the others
  // counted, or all counted where that name does not fit. An age comes before all others.
  restLine(tasks, room, ages = []) {
    const all = `${tasks.length} more`;
    const others = tasks.length > 1 ? `${tasks.length - 1} more` : "";
    const named = joined(`Then ${tasks[0].title}`, others);
    const texts = [...ages.map(age => joined(age, all)), named, all];
    return this.letters.firstFitting(texts, DETAIL, room);
  }

  // The first line of a low widget: what is said of the first task, and its button.
  headLine(leads, button, room, widestButton = room) {
    const { letters } = this;
    const width = this.pillWidth(button, Math.min(room, widestButton));
    const wordsRoom = width ? room - width - GAP : room;
    const style =
      [LEAD, SMALL_LEAD].find(one => leads.some(lead => letters.fits(lead, one, wordsRoom))) ??
      SMALL_LEAD;
    const text = letters.firstFitting(leads, style, wordsRoom);
    const beside = text ? letters.widthOf(text, style) + GAP : 0;
    const top = this.top + (this.pillHeight - letters.heightOf(style)) / 2;
    const pieces = [
      text && this.line(text, style, this.left, top, wordsRoom),
      this.pill(button, this.headButtonLeft(beside, room - width), this.top, width, true),
    ];
    return { text, pieces };
  }

  // The same with the count of the other tasks, for which a long button leaves room.
  countingHeadLine(button, room) {
    const { letters, first, next } = this;
    const leads = this.leadsOf(first);
    if (!next.length) return this.headLine(leads, button, room);
    const [more, least] = [`${next.length} more`, `+${next.length}`];
    const beforeCount = room - GAP - letters.widthOf(least, SMALL_LEAD) - 1;
    const widest = Math.max(beforeCount, USUAL_PILL * letters.fontScale);
    const counting = [...leads.map(lead => joined(lead, more)), more, least];
    return this.headLine([...counting, ...leads], button, room, widest);
  }
}

// %% small: one task over the robot

// What shows beside the title, the fullest first: the line over it, and at the foot the button
// for all tasks or only their count. The tiniest sizes have no foot line; there the whole
// widget leads to the first task. Only an empty widget does without the line over the title.
const SMALL_PLANS = [
  { hasHead: true, foot: "button" },
  { hasHead: true, foot: "count" },
  { hasHead: true },
  {},
];

class SmallLayout extends Layout {
  constructor(ctx) {
    super(ctx);
    this.plan = this.planFrom(SMALL_PLANS);
  }

  measured({ hasHead, foot }) {
    const { first, next, letters } = this;
    if (foot === "count" ? !next.length : !hasHead && first) return null;
    const feet = {
      button: [FOOT_HEIGHT * this.controlScale, FOOT_AIR + GAP],
      count: [letters.heightOf(DETAIL), 3],
    };
    const [footHeight, air] = feet[foot] ?? [0, 0];
    const titleTop = this.top + (hasHead ? this.pillHeight + 3 : 0);
    const footTop = this.foot - footHeight;
    const sizes = (first ? [17, 16, 15, 14] : [20, 17, 15]).map(title);
    const heading = letters.fitted(first?.title ?? this.empty.title, sizes, this.room, {
      height: footTop - air - titleTop,
    });
    const titleFoot = titleTop + letters.blockHeight(heading);
    return { hasHead, foot, titleTop, footTop, heading, titleFoot, fits: !heading.isCramped };
  }

  render() {
    const { first, letters, room, left } = this;
    const { hasHead, foot, titleTop, footTop, heading, titleFoot } = this.plan;
    const lines = first ? [] : this.messageIn(footTop - FOOT_AIR - titleFoot);
    const message = { style: DETAIL, lines };
    const messageHeight = lines.length && letters.blockHeight(message) + 2;
    const ground = footTop - 5;
    const robotTop = titleFoot + messageHeight + 4;
    const scale = this.robotScale(room, ground - robotTop);
    const target = this.targetOf(first) ?? (foot === "button" ? null : this.state.seeAll);
    const head = foot
      ? this.headLine(this.leadsOf(first), target, room)
      : this.countingHeadLine(target, room);
    const words = [
      hasHead && head.pieces,
      this.block(heading, left, titleTop, room),
      this.block(message, left, titleFoot + 2, room),
    ];
    const areaFoot = titleFoot + messageHeight + GAP;
    return this.root(this.background(ground), [
      this.hills(ground, ground - Math.max(8, (ground - robotTop) * 0.34)),
      scale >= SMALLEST_SCALE && this.robotInMiddle(ground, scale).pieces(this.drawnColours),
      this.wideArea(target, TAP_EDGE, areaFoot, words),
      foot === "button" && this.footLine(footTop, head.text),
      foot === "count" && this.countLine(areaFoot, head.text),
    ]);
  }

  headButtonLeft(_, atEnd) {
    return this.left + atEnd;
  }

  // How many tasks there are, under the title. Where a finger has room it opens them all.
  countLine(areaTop, lead) {
    const { plan, room, height } = this;
    const text = this.restLine(this.next, room, this.agesUnsaidIn(lead));
    const line = this.line(text, DETAIL, this.left, plan.footTop, room);
    const hasRoom = height - TAP_EDGE - this.settled(areaTop) >= SMALLEST_TAP;
    return hasRoom ? this.wideArea(this.state.seeAll, areaTop, height, [line]) : line;
  }

  // The words where no task stands, or none where they have no room.
  messageIn(height) {
    const lines = this.letters.lines(this.empty.message, DETAIL, this.room, 4);
    return this.letters.blockHeight({ style: DETAIL, lines }) + 6 <= height ? lines : [];
  }

  // The button for all tasks, and before it how many there are, and their age.
  footLine(top, lead) {
    const { next, letters, seeAllName } = this;
    const widest = seeAllName ? Math.min(this.seeAllWidth(seeAllName), this.room) : 0;
    const noteRoom = this.room - widest - GAP;
    const rest = next.length ? this.restLine(next, noteRoom, this.agesUnsaidIn(lead)) : "";
    const ages = seeAllName ? this.agesUnsaidIn(lead + rest) : [];
    const age = letters.firstFitting(ages, DETAIL, noteRoom);
    const note = age || rest;
    const height = FOOT_HEIGHT * this.controlScale;
    const noteTop = top + (height - letters.heightOf(DETAIL)) / 2;
    const label = note && !age ? seeAllName : this.seeAllCount;
    return [
      note && this.line(note, DETAIL, this.left, noteTop, noteRoom),
      seeAllName && this.footButton(top, height, label),
    ];
  }

  footButton(top, height, label) {
    const { url, label: says } = this.state.seeAll;
    const width = Math.min(this.seeAllWidth(label), this.room);
    const left = this.right - width;
    const areaLeft = Math.max(TAP_EDGE, left - this.drift(left) - 4);
    const areaWidth = this.width - TAP_EDGE - areaLeft;
    const area = box(areaLeft, top - FOOT_AIR, areaWidth, this.height - top);
    const { plate: colour, ink } = this.colours;
    const plate = this.plate(label, QUIET_BUTTON, box(left, top, width, height), {
      colour,
      ink,
    });
    return this.tapArea(area, url, says, plate);
  }
}

// %% wide: one task beside the robot

// What shows beside the first task, the fullest first. Without the button for all tasks the
// robot goes too, so that the words have all the room.
const WIDE_PLANS = [{ hasRest: true, hasSeeAll: true }, { hasSeeAll: true }, {}];

class WideLayout extends Layout {
  constructor(ctx) {
    super(ctx);
    this.plan = this.planFrom(WIDE_PLANS);
  }

  measured({ hasRest, hasSeeAll }) {
    const { first, letters, height } = this;
    if (hasRest && (height < FLAT || !this.next.length)) return null;
    const barParts = this.bar(hasRest ? this.seeAllName : hasSeeAll ? this.seeAllCount : "");
    const foot = hasRest ? this.foot - letters.heightOf(DETAIL) : this.foot;
    const ground = foot - (hasRest ? 5 : 4);
    const robot = hasSeeAll ? this.robotBeside(barParts, ground) : null;
    const wordsRoom = this.wordsRoomBefore(barParts, robot);
    const titleTop = this.top + this.pillHeight + 3;
    const sizes = (height < 190 ? [17, 16, 15, 14] : [20, 19, 18, 17, 16, 15]).map(title);
    const words = first?.title ?? this.empty.title;
    const heading = letters.fitted(words, sizes, wordsRoom, {
      height: foot - (hasRest ? GAP : 0) - titleTop,
    });
    const titleFoot = titleTop + letters.blockHeight(heading);
    const places = { foot, ground, titleTop, titleFoot, wordsRoom };
    return { ...places, hasRest, barParts, robot, heading, fits: !heading.isCramped };
  }

  // In a flat widget the robot stands before the logo, else under it. Null without room for it
  // beside the words.
  robotBeside(bar, ground) {
    const isFlat = this.height < FLAT;
    const right = isFlat ? bar.left - GAP : this.right;
    const top = isFlat ? TAP_EDGE : bar.foot;
    const share = this.height < 200 ? 0.3 : 0.38;
    const scale = this.robotScale(this.room * share, ground - top);
    if (scale < SMALLEST_SCALE) return null;
    const robot = this.robotBefore(right, ground, scale);
    return this.wordsRoomBefore(bar, robot) < LEAST_WORDS ? null : robot;
  }

  wordsRoomBefore(bar, robot) {
    return Math.min(robot?.reach ?? Infinity, bar.left) - 4 - this.left;
  }

  render() {
    const { left, plan, first, next } = this;
    const { hasRest, barParts, robot, heading } = plan;
    const { foot, ground, titleTop, titleFoot, wordsRoom } = plan;
    const target = this.targetOf(first) ?? (barParts.hasSeeAll ? null : this.state.seeAll);
    const head =
      hasRest || barParts.hasSeeAll
        ? this.headLine(this.leadsOf(first), target, wordsRoom)
        : this.countingHeadLine(target, wordsRoom);
    const words = [head.pieces, this.block(heading, left, titleTop, wordsRoom)];
    const rest = hasRest && this.restLine(next, this.room, this.agesUnsaidIn(head.text));
    return this.root(this.background(ground), [
      this.hills(ground, Math.max(titleFoot + 4, ground - 32)),
      robot && this.underTitle(robot),
      robot?.pieces(this.drawnColours),
      hasRest && this.line(rest, DETAIL, left, foot, this.room),
      this.wideArea(target, TAP_EDGE, titleFoot + GAP, words, barParts.left),
      barParts.pieces,
    ]);
  }

  headButtonLeft(besideWords) {
    return this.left + besideWords;
  }

  // What the robot says, or the kind words where no task stands.
  underTitle(robot) {
    const { titleFoot, wordsRoom } = this.plan;
    if (!this.first) {
      const lines = this.letters.lines(this.empty.message, PLAIN, wordsRoom, 3);
      const message = { style: PLAIN, lines };
      const hasRoom = titleFoot + this.letters.blockHeight(message) <= this.foot;
      return hasRoom && this.block(message, this.left, titleFoot, wordsRoom);
    }
    if (!this.scene.line) return [];
    const top = titleFoot + GAP;
    const room = Math.min(wordsRoom, robot.tail(false).x - this.left - 2);
    const foot = this.plan.foot - 2;
    if (top + this.speechHeight(room - SPEECH_SIDE) > foot) return [];
    const place = box(this.left - SPEECH_SIDE, top, room + SPEECH_SIDE, foot - top);
    return this.speech(robot, place, false);
  }
}

// %% the insight: one fact about the work, at the foot of a large widget

// Its button stands only beside the whole fact and the whole tip, which say what it opens.
class Insight {
  constructor(layout, { hasSun }) {
    const { letters, left, room, state } = layout;
    Object.assign(this, { layout, hasSun });
    this.textLeft = left + (hasSun ? 2 * SUN_RADIUS + 14 : 0);
    const { number, text, tip, button } = state.insight;
    const fact = hasSun ? text : [number, text].filter(Boolean).join(" ");
    const tipStyle = hasSun ? PLAIN : DETAIL;
    const wholeRoom = left + room - this.textLeft;
    const buttonWidth = layout.pillWidth(button, room / 3);
    const besideButton = wholeRoom - buttonWidth - 10;
    this.hasButton = !!button && !!tip && this.isWhole(fact, tip, tipStyle, besideButton);
    this.room = this.hasButton ? besideButton : wholeRoom;
    this.buttonWidth = buttonWidth;
    this.blocks = [{ style: LEAD, lines: letters.lines(fact, LEAD, this.room, 2) }];
    if (this.hasButton)
      this.blocks.push({
        style: tipStyle,
        lines: letters.lines(tip, tipStyle, this.room, MOST_TIP_LINES),
      });
    this.textHeight = this.blocks.reduce((sum, one) => sum + letters.blockHeight(one), 0);
    this.sunHeight = hasSun ? 2 * (SUN_RADIUS + SUN_RAY) : 0;
    this.content = Math.max(this.textHeight, this.sunHeight, layout.pillHeight);
    this.height = BAND_TOP + this.content + FREE_FOOT;
  }

  isWhole(fact, tip, tipStyle, room) {
    const { letters } = this.layout;
    return (
      room >= LEAST_NAME_ROOM * letters.fontScale &&
      letters.isWhole(fact, LEAD, room, 2) &&
      letters.isWhole(tip, tipStyle, room, MOST_TIP_LINES)
    );
  }

  sun(middle) {
    const { layout } = this;
    const reach = SUN_RADIUS + SUN_RAY;
    const place = box(layout.left - SUN_RAY, middle - reach, 2 * reach, 2 * reach);
    const { number } = layout.state.insight;
    const width = 2 * SUN_RADIUS - 8;
    const style = layout.letters.fits(number, title(20), width) ? title(20) : title(13);
    const look = { colour: layout.colours.onSun, alignment: Alignment.Center };
    const top = middle - layout.letters.heightOf(style) / 2;
    const text = layout.letters.cut(number, style, width);
    return [
      drawing(place, sunForms(layout.drawnColours)),
      layout.line(text, style, layout.left + 4, top, width, look),
    ];
  }

  pieces(top) {
    const { layout, blocks, textLeft, room, buttonWidth } = this;
    const { button } = layout.state.insight;
    const middle = top + BAND_TOP + this.content / 2;
    const textTop = middle - this.textHeight / 2;
    const tipTop = textTop + layout.letters.blockHeight(blocks[0]);
    const words = [
      layout.block(blocks[0], textLeft, textTop, room),
      blocks[1] && layout.block(blocks[1], textLeft, tipTop, room),
    ];
    const sun = this.hasSun && this.sun(middle);
    if (!this.hasButton) return [sun, words];
    const pillLeft = layout.right - buttonWidth;
    const plate = layout.pill(button, pillLeft, middle - layout.pillHeight / 2, buttonWidth);
    const task = { title: layout.state.insight.tip, button };
    return layout.taskArea(task, top + BAND_TOP - 2, layout.height, [sun, words, plate]);
  }
}

// %% tall and large: the next tasks in rows under the first one

// What shows, the fullest first: how many rows, in how many lines their names stand, the
// insight, and whether the robot says its line. The first that has room is taken.
const PLANS = [
  { rows: 4, nameLines: 2, insight: "sunny", hasSpeech: true },
  { rows: 4, nameLines: 2, insight: "slim", hasSpeech: true },
  { rows: 3, nameLines: 2, insight: "slim", hasSpeech: true },
  { rows: 4, nameLines: 2, hasSpeech: true },
  { rows: 3, nameLines: 2, hasSpeech: true },
  { rows: 3, nameLines: 2 },
  { rows: 3, nameLines: 1 },
  { rows: 2, nameLines: 2 },
  { rows: 2, nameLines: 1 },
  { rows: 1, nameLines: 2 },
  { rows: 1, nameLines: 1 },
  { rows: 0, nameLines: 1 },
];

class ListLayout extends Layout {
  constructor(ctx) {
    super(ctx);
    this.isNarrow = this.width < 250;
    this.barParts = this.bar(this.seeAllName);
    this.head = this.headOf(this.first);
    this.rowsByLines = [1, 2].map(most => this.rowsIn(most));
    this.insights = this.insightsOf();
    this.plan = this.planFrom(PLANS);
  }

  // %% the first task

  headOf(task) {
    const { letters, room, isNarrow } = this;
    const sizes = isNarrow ? [17, 16, 15, 14] : [20, 19, 18, 17, 16, 15];
    const styles = (task ? sizes : [22, 20, 18, 17, 16]).map(title);
    const heading = letters.fitted(task?.title ?? this.empty.title, styles, room, {
      most: task ? 2 : 1,
    });
    const oneLine = !isNarrow && letters.fits(heading.lines.join(" "), title(22), room);
    const top = this.barParts.foot;
    const block = oneLine ? { style: title(22), lines: [heading.lines.join(" ")] } : heading;
    const detail = task ? this.detailUnderHead(task) : this.messageUnderHead();
    const detailTop = top + letters.blockHeight(block);
    const foot = detailTop + letters.blockHeight(detail);
    const buttonHeight = task?.button ? this.pillHeight + 2 * GAP : 0;
    return { block, top, detail, detailTop, foot, buttonHeight };
  }

  get lead() {
    const room = this.barParts.left - this.left - 4;
    return this.letters.firstFitting(this.leadsOf(this.first), LEAD, room);
  }

  // What the first line has no room for stands in small letters under the name.
  detailUnderHead({ time }) {
    const ages = this.agesUnsaidIn(this.lead);
    const when = this.lead.includes(time) ? "" : time;
    const texts = [...ages.map(age => joined(age, when)), ...ages, when];
    const text = this.letters.firstFitting(texts, DETAIL, this.room);
    return { style: DETAIL, lines: text ? [text] : [] };
  }

  messageUnderHead() {
    const lines = this.letters.lines(this.empty.message, PLAIN, this.room, 4);
    return { style: PLAIN, lines };
  }

  headPieces() {
    const { head, left, room, letters, first } = this;
    const leadTop = this.barParts.middle - letters.heightOf(LEAD) / 2;
    const leadRoom = this.barParts.left - left;
    const words = [
      this.block(head.block, left, head.top, room),
      this.block(head.detail, left, head.detailTop, room),
      ...this.pill(first?.button, left, head.foot + GAP, this.firstPillWidth, true),
    ];
    return [
      this.lead && this.line(this.lead, LEAD, left, leadTop, leadRoom),
      this.taskArea(first, head.top, head.foot + head.buttonHeight, words),
    ];
  }

  // %% the rows

  // The rows' buttons are equally wide. In a narrow widget the row itself is the button.
  get pillColumn() {
    if (this.isNarrow) return 0;
    const most = Math.max(0, ...this.next.slice(0, 4).map(task => this.pillWidth(task.button)));
    const width = Math.min(most, this.room / 3);
    return this.room - width - 10 >= LEAST_NAME_ROOM * this.letters.fontScale ? width : 0;
  }

  // In one size for all rows, the largest in which every name is whole.
  rowsIn(most) {
    const { letters, height } = this;
    const nameRoom = this.room - (this.pillColumn ? this.pillColumn + 10 : 0);
    const sizes = this.isNarrow || height < 480 ? [14, 13] : [16, 15, 14];
    const styles = sizes.map(taskName);
    const tasks = this.next.slice(0, 4);
    const isWhole = style =>
      tasks.every(task => letters.isWhole(task.title, style, nameRoom, most));
    const style = styles.find(isWhole) ?? styles.at(-1);
    return tasks.map(task => this.rowOf(task, style, nameRoom, most));
  }

  rowOf(task, style, nameRoom, most) {
    const { letters } = this;
    const name = { style, lines: letters.lines(task.title, style, nameRoom, most) };
    const detail = letters.firstFitting(
      [joined(task.place, task.time), task.time, task.place],
      DETAIL,
      nameRoom,
    );
    const textHeight = letters.blockHeight(name) + (detail ? letters.heightOf(DETAIL) : 0);
    const least = (SMALLEST_TAP * this.height) / (this.height - MISSING_HEIGHT) - GAP;
    const content = Math.max(textHeight, this.pillColumn ? this.pillHeight : least);
    return { task, name, detail, nameRoom, textHeight, content, height: content + GAP };
  }

  // The row's content stands at its top, and its air below it.
  rowPieces(row, top, air) {
    const { task, name, detail, nameRoom, textHeight, content } = row;
    const { left, right, letters, pillColumn } = this;
    const textTop = top + (content - textHeight) / 2;
    const detailTop = textTop + letters.blockHeight(name);
    const pillTop = top + (content - this.pillHeight) / 2;
    const words = [
      this.block(name, left, textTop, nameRoom),
      detail && this.line(detail, DETAIL, left, detailTop, nameRoom),
      pillColumn && this.pill(task.button, right - pillColumn, pillTop, pillColumn),
    ];
    return this.taskArea(task, top, top + row.height + air, words);
  }

  // %% what has room

  insightsOf() {
    if (this.isNarrow || !this.state.insight) return {};
    return {
      sunny: new Insight(this, { hasSun: true }),
      slim: new Insight(this, { hasSun: false }),
    };
  }

  // A plan with its heights, or null where it asks for more than the file has.
  measured(plan) {
    const insight = plan.insight && this.insights[plan.insight];
    if (plan.insight && !insight) return null;
    const rows = this.rowsByLines[plan.nameLines - 1].slice(0, plan.rows);
    const hidden = this.next.slice(rows.length);
    const rowsHeight = rows.reduce((sum, row) => sum + row.height, 0);
    const restHeight = hidden.length ? this.letters.heightOf(DETAIL) + 4 : 0;
    const under = GROUND_AIR + rowsHeight + restHeight + (insight?.height ?? FREE_FOOT);
    const stage = this.height - under - this.head.foot;
    const needed = this.neededStage(stage, plan.hasSpeech);
    return { ...plan, insight, rows, hidden, stage, needed, fits: stage >= needed };
  }

  // What the first button, the robot and its speech need between name and ground.
  neededStage(stage, hasSpeech) {
    const { buttonHeight } = this.head;
    if (!hasSpeech) return this.isNarrow ? buttonHeight + 55 : Math.max(buttonHeight, 60);
    if (this.isNarrow) return buttonHeight + this.speechHeight(this.room) + 80;
    const room = this.speechRoom(this.sideScale(stage));
    return room < 90 ? Infinity : buttonHeight + this.speechHeight(room);
  }

  // The scale of the robot beside the words, and beside the first button.
  sideScale(stage) {
    const besideButton = this.room - this.firstPillWidth - GAP;
    const width = besideButton * (this.robotWidth / (this.robotWidth + FIGURE.left));
    return this.robotScale(Math.min(this.room * 0.52, width), stage - 4);
  }

  get firstPillWidth() {
    return this.pillWidth(this.first?.button, this.room * (this.isNarrow ? 1 : 0.6));
  }

  speechRoom(scale) {
    const robotLeft = this.right - this.robotWidth * scale;
    return robotLeft - FIGURE.left * scale - this.left - SPEECH_SIDE - 4;
  }

  // %% all of it

  render() {
    const { plan, head } = this;
    const { rows, hidden, insight, stage } = plan;
    const spare = Math.max(0, stage - this.bestStage(plan));
    const air = rows.length ? Math.min(12, spare / (rows.length + 1)) : 0;
    const ground = head.foot + stage - air * rows.length;
    let top = ground + GROUND_AIR;
    const rowPieces = rows.map(row => {
      const pieces = this.rowPieces(row, top, air);
      top += row.height + air;
      return pieces;
    });
    const rest = hidden.length ? this.restLine(hidden, this.room) : "";
    const band = insight ? this.height - insight.height : 0;
    return this.root(this.background(ground, band), [
      this.hills(ground, Math.max(head.foot + 4, ground - 46), band),
      this.isNarrow ? this.robotUnder(ground) : this.robotBeside(ground),
      rowPieces,
      rest && this.line(rest, DETAIL, this.left, top, this.room),
      insight?.pieces(band),
      this.headPieces(),
      this.barParts.pieces,
    ]);
  }

  // More height than this goes into the air between the rows.
  bestStage({ needed }) {
    const share = this.isNarrow ? 0.92 : 0.52;
    const robot = this.robotScale(this.room * share, Infinity) * FIGURE.height;
    return Math.max(needed, robot + (this.isNarrow ? this.head.buttonHeight : 0)) + 10;
  }

  get talks() {
    return this.plan.hasSpeech && !!this.scene.line;
  }

  get headFoot() {
    return this.head.foot + this.head.buttonHeight;
  }

  robotBeside(ground) {
    const scale = this.sideScale(ground - this.head.foot);
    const robot = this.robotBefore(this.right, ground, scale);
    return this.talking(robot, this.speechRoom(scale), ground + 4, false);
  }

  robotUnder(ground) {
    const speechHeight = this.talks ? this.speechHeight(this.room) : 0;
    const scale = this.robotScale(this.room * 0.92, ground - this.headFoot - speechHeight);
    const robot = this.robotInMiddle(ground, scale);
    return this.talking(robot, this.room, robot.ground - FIGURE.height * scale, true);
  }

  // The robot, and what it says between the first task and that foot.
  talking(robot, width, foot, isOver) {
    if (robot.scale < SMALLEST_SCALE) return null;
    const { left, headFoot: top } = this;
    const place = box(left - SPEECH_SIDE, top, width + 2 * SPEECH_SIDE, foot - top);
    return [this.talks && this.speech(robot, place, isOver), robot.pieces(this.drawnColours)];
  }
}

// %% the widget

function layoutFor(ctx) {
  const { width, height } = ctx;
  if (height >= (width < 250 ? 280 : 250)) return new ListLayout(ctx);
  return width < 300 ? new SmallLayout(ctx) : new WideLayout(ctx);
}

widget = {
  initialState: { ...stateOf({ tasks: [] }), builtAt: 0 },
  refreshMinutes: 60,
  settings: {
    colours: {
      title: "Colours",
      type: "list",
      choices: Object.keys(PALETTES),
      default: "Sea glass",
    },
    light: {
      title: "Light or dark",
      type: "list",
      choices: Object.values(LIGHTS),
      default: LIGHTS.PHONE,
    },
  },
  async load(ctx) {
    Object.assign(ctx.state, await readSite());
  },
  // The robot does something else at each of the hours.
  timeline({ now, timeZone }) {
    const nextHour = Math.ceil((now + 1) / HOUR) * HOUR;
    const starts = Array.from({ length: 24 }, (_, i) => nextHour + i * HOUR);
    const hours = HOURS.map(({ from }) => from);
    const clockAt = clockOf(timeZone);
    return starts
      .filter(at => hours.includes(clockAt(at).hour))
      .map(at => ({ at: at + 1000, state: {} }));
  },
  render: ctx => layoutFor(ctx).render(),
  lockScreen: {
    circular({ state }) {
      const { length } = state.tasks;
      const label = length + (length === 1 ? " task" : " tasks");
      return Box(
        M.fillMaxSize().padding(4).semantics({ contentDescription: label }),
        { contentAlignment: Alignment.Center },
        Column(
          M.padding(6),
          { horizontalAlignment: Alignment.CenterHorizontally },
          Icon("checklist", M.size(16)),
          Text(String(length), { fontSize: 20, fontWeight: FontWeight.Bold, lineHeight: 22 }),
        ),
      );
    },
    rectangular({ state, width, height, fontScale }) {
      const [task] = state.tasks;
      const style = title(width < 150 ? 12 : 14);
      const words = task?.title ?? emptyWords(state).title;
      const letters = new Letters(fontScale);
      const room = width - 34;
      const lead = letters.firstFitting([task?.time], DETAIL, room) || "Now";
      const lines = letters.lines(words, style, room, 2);
      return Column(
        M.fillMaxSize().padding({ horizontal: 16, vertical: height < 62 ? 3 : 6 }),
        { verticalArrangement: Arrangement.Center },
        Text(lead, { fontSize: DETAIL.size, lineHeight: 14, maxLines: 1 }),
        Text(lines.join("\n"), {
          fontSize: style.size,
          lineHeight: style.size * 1.2,
          fontWeight: style.weight,
          maxLines: 2,
          overflow: TextOverflow.Ellipsis,
        }),
      );
    },
  },
};
