// Draws every picture of the garden robot and its chick as a small PNG with a transparent
// ground, in one folder for each palette beside this file.
// Run: PLAYWRIGHT=<its folder> node draw-robots.mjs [folder of a palette]
// It needs Playwright with Chromium, and pngquant.
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
const { chromium } = createRequire(import.meta.url)(process.env.PLAYWRIGHT ?? "playwright");
const HERE = path.dirname(fileURLToPath(import.meta.url));

// %% the pictures

// A frame is x, y, width and height in the units of the drawing, and zoom the pixels for each
// unit. The widget places the pictures by the same frames.
const ROBOT = { frame: [-15, -15, 148, 154], zoom: 3.5 };
const CHICK = { frame: [-13, -24, 28, 28], zoom: 5 };
// What the robot does, and the face it does it with.
const ROBOTS = {
  review: "surprised",
  read: "shy",
  write: "patient",
  code: "smug",
  build: "laugh",
  think: "calm",
  knitting: "patient",
  tea: "smug",
  water: "wink",
  stretch: "wink",
  bird: "laugh",
  sleep: "sleep",
};
const CHICKS = ["looks", "watches", "scarf", "sleeps"];

// %% the colours

// Each palette by day: sky, back hill, far hill, ground, shadow, words, trim, stone and bloom.
const PALETTES = {
  "sea-glass": [
    "#F1F9FC",
    "#D3E9F4",
    "#C3E4EA",
    "#CDECDF",
    "#9CCFCB",
    "#1F6974",
    "#7FC4D2",
    "#D6E6EA",
    "#F7B5A4",
  ],
  "morning-sky": [
    "#F2F8FE",
    "#D9E9FA",
    "#C6DEF6",
    "#D0EAEA",
    "#A3C6E2",
    "#2A628F",
    "#8DBDE8",
    "#D8E3EF",
    "#F6B9B2",
  ],
  "fresh-mint": [
    "#F3FBF6",
    "#D6F0E5",
    "#C4E8DA",
    "#DCEFCF",
    "#A4D2B4",
    "#2A6A51",
    "#8CCFAF",
    "#D9E8E0",
    "#F7BC9F",
  ],
  lavender: [
    "#F8F6FE",
    "#E8E2F9",
    "#D9D2F4",
    "#D8EAE8",
    "#BBB2E2",
    "#5B5691",
    "#B5A9E6",
    "#E0DCEE",
    "#F3B3CB",
  ],
  peach: [
    "#FFF9F3",
    "#FEE9DC",
    "#FCD8C6",
    "#E6EBD3",
    "#EABCA4",
    "#8C4F36",
    "#F4B392",
    "#F0E2D8",
    "#F19E86",
  ],
  blossom: [
    "#FFF7F9",
    "#FBE6ED",
    "#F8D6E1",
    "#E0EBDD",
    "#E4B2C3",
    "#8D4766",
    "#EDA9C0",
    "#F0DFE5",
    "#F19DB6",
  ],
  "deep-sage": [
    "#506B5B",
    "#48634F",
    "#3F5A48",
    "#365041",
    "#293E31",
    "#F8F3E7",
    "#CC8B6C",
    "#D3C6AC",
    "#E0A588",
  ],
};
const mix = (a, b, part) =>
  "#" +
  [1, 3, 5]
    .map(i =>
      Math.round(
        parseInt(a.slice(i, i + 2), 16) * (1 - part) + parseInt(b.slice(i, i + 2), 16) * part,
      )
        .toString(16)
        .padStart(2, "0"),
    )
    .join("");
const coloursOf = name => {
  const day = PALETTES[name],
    [sky, back, far, near, shade, ink, trim, low, bloom] = day,
    deep = name === "deep-sage";
  return {
    back,
    far,
    near,
    shade,
    trim,
    low,
    bloom,
    body: deep ? "#F8F3E7" : "#FFFFFF",
    glow: "#FFF8E4",
    sun: "#FCE0A0",
    wing: "#F0C678",
    stone: deep ? "#8D9478" : shade,
    leaf: deep ? "#A9C48F" : "#5FB595",
    glass: deep ? mix(shade, sky, 0.3) : mix(ink, trim, 0.3),
    pupil: deep ? shade : mix(ink, "#10282E", 0.3),
    cast: deep ? "#15241CA0" : mix(ink, "#10282E", 0.1) + "44",
  }; // a shadow that darkens whatever ground it falls on
};

// %% shapes, each a piece of SVG

const all = parts => parts.flat(20).filter(Boolean).join("");
const form = (d, color) => `<path d="${d}" fill="${color}"/>`;
const soft = (x, y, w, h, color, round = 0.12) => {
  const r = x + w,
    b = y + h,
    mx = x + w / 2,
    my = y + h / 2,
    p = w * round,
    q = h * round;
  return form(
    `M${mx} ${y}C${r - p} ${y} ${r} ${y + q} ${r} ${my}C${r} ${b - q} ${r - p} ${b} ${mx} ${b}C${x + p} ${b} ${x} ${b - q} ${x} ${my}C${x} ${y + q} ${x + p} ${y} ${mx} ${y}z`,
    color,
  );
};
const oval = (x, y, w, h, color) =>
  `<ellipse cx="${x + w / 2}" cy="${y + h / 2}" rx="${w / 2}" ry="${h / 2}" fill="${color}"/>`;
const turned = (x, y, turn, ...parts) =>
  `<g transform="rotate(${turn} ${x} ${y})">${all(parts)}</g>`;
const at = (x, y, k, ...parts) =>
  `<g transform="translate(${x} ${y}) scale(${k})">${all(parts)}</g>`;
const leaf = (x, y, long, turn, color) =>
  turned(
    x,
    y,
    turn,
    form(
      `M${x} ${y}C${x - long * 0.42} ${y - long * 0.3} ${x - long * 0.3} ${y - long * 0.8} ${x} ${y - long}C${x + long * 0.3} ${y - long * 0.8} ${x + long * 0.42} ${y - long * 0.3} ${x} ${y}z`,
      color,
    ),
  );

// %% the poses

// down: how far the body sits, lean: of all of it, head: its turn, x and y.
const FRAMES = {
  review: { lean: -3, head: [-7, -2, 3] },
  read: { down: 2, head: [0, 0, 5] },
  write: { down: 3, lean: 3, head: [6, 1, 1] },
  code: { down: 1, head: [-5, -2, 1] },
  build: { lean: 5, head: [1, -2, -1] },
  think: { down: 2, head: [8, 2, 1] },
  knitting: { down: 2, head: [-3, 0, 4] },
  tea: { lean: -4, head: [-4, -2, 0] },
  water: { lean: -4, head: [-5, -3, 3] },
  stretch: { down: -5, head: [-6, -1, 1] },
  bird: { head: [4, 0, 1] },
  sleep: { down: 7, lean: 9, head: [10, 3, 8] },
};
const frameOf = act => ({ down: 0, lean: 0, head: [0, 0, 0], ...FRAMES[act] });

// %% the robot and its chick, in the colours of a palette

const artOf = colours => {
  const glow = colours.glow,
    both = draw => [-1, 1].map(k => draw(k * 19));
  // The faces on the soft glass, around 0, 0 between the eyes. An eye stands 19 from the
  // middle: a light ball, a big pupil that looks dx, dy, and two sparkles.
  const eye = (x, dx = 0, dy = 0, w = 19.5, h = 23) => [
    oval(x - w / 2, -h / 2, w, h, glow),
    oval(x + dx - w * 0.42, dy - h * 0.42, w * 0.84, h * 0.84, colours.pupil),
    oval(x + dx - w * 0.29, dy - h * 0.29, w * 0.34, w * 0.36, glow),
    oval(x + dx + w * 0.08, dy + h * 0.08, w * 0.17, w * 0.17, glow),
  ];
  const open = (dx, dy, w, h) => both(x => eye(x, dx, dy, w, h));
  // Every line of a face has one width and round ends, and every open mouth is round below,
  // so that no face looks sharp.
  const bow = (x, y, r, deep, w) =>
    `<path d="M${x - r} ${y}C${x - r} ${y + deep * 1.33} ${x + r} ${y + deep * 1.33} ${x + r} ${y}" fill="none" stroke="${glow}" stroke-width="${w}" stroke-linecap="round"/>`;
  const smile = (r, deep, x = 0, y = 11, w = 3.2) => bow(x, y, r, deep, w),
    arch = (x, high = 8, w = 7.4) => bow(x, 3, w, -high, 4.6);
  const brow = (k, tilt, y) =>
      tube([k * 13, y - tilt], [k * 18, y - 2.2 - tilt / 2], [k * 23, y + tilt], 2.8, glow),
    cheeks = (w = 13, h = 9, y = 15) =>
      [-1, 1].map(k => oval(k * 28 - w / 2, y - h / 2, w, h, colours.bloom));
  const joy = (r, h, y = 7.5, x = 0) => [
    form(
      `M${x - r + 3.6} ${y}Q${x} ${y + 0.8} ${x + r - 3.6} ${y}Q${x + r} ${y} ${x + r} ${y + 3.6}C${x + r} ${y + h * 0.72} ${x + r * 0.6} ${y + h} ${x} ${y + h}C${x - r * 0.6} ${y + h} ${x - r} ${y + h * 0.72} ${x - r} ${y + 3.6}Q${x - r} ${y} ${x - r + 3.6} ${y}z`,
      glow,
    ),
    oval(x - r * 0.62, y + h * 0.42, r * 1.24, h * 0.48, colours.bloom),
  ];
  const FACES = {
    calm: () => [open(0, 0.5, 18, 20), cheeks(), smile(3.6, 1.8)],
    sleep: () => [both(x => bow(x, 1, 7, 4.4, 3.6)), cheeks(), oval(-2.4, 10, 4.8, 4, glow)],
    smug: () => [
      eye(-19, 1.6, 0),
      arch(19, 5),
      cheeks(),
      turned(2, 11, -14, smile(4.6, 2.6, 2)),
    ],
    patient: () => [
      open(0, 0.6, 19, 21),
      [-1, 1].map(k => brow(k, 0, -14.5)),
      cheeks(),
      smile(5.4, 2.4),
    ],
    surprised: () => [
      both(x => [
        oval(x - 11.5, -14, 23, 25, glow),
        oval(x - 5, -6.6, 10, 11, colours.pupil),
        oval(x - 3.2, -4.8, 4, 4.4, glow),
      ]),
      cheeks(10, 7, 16),
      oval(-3, 10.5, 6, 7.4, glow),
    ],
    wink: () => [eye(-19, 0.8, 0), arch(19), cheeks(13, 9), joy(5.4, 8.5, 8)],
    laugh: () => [both(x => arch(x, 6.5)), cheeks(14, 10, 13), joy(7.4, 11, 6)],
    shy: () => [open(-2.4, 1.8, 18, 21), cheeks(17, 11, 13), smile(2.8, 1.6, -2, 12)],
  };
  // The sprout on the head, its foot at 0, 0.
  const sprout = [
    form("M-1.3 1Q-2 -7 0 -14L2 -13.4Q0 -7 1.3 1z", colours.leaf),
    leaf(0.8, -12, 23, 58, colours.leaf),
    leaf(0.2, -8, 17, -56, colours.leaf),
  ];
  // The chick, its feet at 0, 0. It watches what the robot does, has a scarf from the
  // knitting, and sleeps when the robot does.
  const chick = (mood, glad) => {
    const near = mood === "watches" || mood === "scarf",
      away = near ? -2.6 : -1.4,
      low = near ? 1.6 : 0;
    const eyes =
      mood === "sleeps"
        ? [-4, 4].map(x =>
            form(
              `M${x + away - 2.2} -11Q${x + away} -7.6 ${x + away + 2.2} -11Q${x + away} -9.4 ${x + away - 2.2} -11z`,
              colours.pupil,
            ),
          )
        : glad
          ? [-4, 4].map(x =>
              form(
                `M${x + away - 2.2} -9.6Q${x + away} -13.6 ${x + away + 2.2} -9.6Q${x + away} -11.8 ${x + away - 2.2} -9.6z`,
                colours.pupil,
              ),
            )
          : [-4, 4].map(x => oval(x + away - 1.4, -12 + low, 2.8, 3.2, colours.pupil));
    return turned(
      0,
      0,
      near ? -12 : mood === "sleeps" ? 6 : 0,
      leaf(7, -5, 7, 62, colours.wing),
      oval(-10, -18.5, 20, 19, colours.sun),
      leaf(0, -17, 6, 16, colours.sun),
      leaf(-0.6, -17, 5, -24, colours.sun),
      leaf(5, -5, 8, 38, colours.wing),
      eyes,
      [-6.4, 6.4].map(x => oval(x + away * 0.8 - 1.7, -8.6 + low, 3.4, 2.4, colours.bloom)),
      form(
        `M${away - 1.8} ${low - 9}Q${away} ${low - 10.4} ${away + 1.8} ${low - 9}L${away} ${low - 6.6}z`,
        colours.wing,
      ),
      mood === "scarf" && [
        form("M-9 -6.4Q0 -2.6 9 -6.4L9.4 -3Q0 1.2 -9.4 -3z", colours.bloom),
        form("M3 -3L7.4 -3.8L8.6 3L4.6 3.6z", colours.bloom),
      ],
    );
  };
  // The figure in 110 x 131, one body for every pose. A limb is a soft tube from a to b,
  // bent towards c.
  const tube = ([ax, ay], [cx, cy], [bx, by], w, color) =>
    `<path d="M${ax} ${ay}Q${cx} ${cy} ${bx} ${by}" fill="none" stroke="${color}" stroke-width="${w}" stroke-linecap="round"/>`;
  const arm = (x, [cx, cy, hx, hy]) => {
    const from = [x < 55 ? 41 : 69, 96];
    return [
      at(
        0.8,
        1.6,
        1,
        tube(from, [cx, cy], [hx, hy], 11, colours.low),
        oval(hx - 7, hy - 7, 14, 14, colours.low),
      ),
      tube(from, [cx, cy], [hx, hy], 10.5, colours.body),
      oval(hx - 6.8, hy - 6.8, 13.6, 13.6, colours.body),
    ];
  };
  const foot = (x, y, turn = 0) =>
      turned(x, y, turn, soft(x - 9.5, y - 7.5, 19, 15, colours.trim, 0.2)),
    belly = (x, y, color) =>
      at(
        x,
        y,
        1,
        form(
          "M55 78C67 78 72 92 77 104C82 118 74 127 55 127C36 127 28 118 33 104C38 92 43 78 55 78z",
          color,
        ),
      );
  const LEGS = {
    stand: () => [foot(44, 125), foot(66, 125)],
    toes: () => [
      [45, 65].map(x => tube([x, 112], [x, 118], [x, 122], 11, colours.low)),
      [45, 65].map(x => soft(x - 8, 121, 16, 10, colours.trim)),
    ],
    walk: () => [
      tube([46, 114], [38, 118], [33, 118], 11, colours.low),
      foot(29, 119, 32),
      tube([64, 114], [70, 118], [73, 121], 11, colours.low),
      foot(77, 123.5, -8),
    ],
    cross: () => [foot(62, 125, 6), foot(49, 125, -14)],
  };
  const soles = (y = 122, wide = 25) =>
    [-1, 1].map(k => [
      at(
        1,
        1.4,
        1,
        tube(
          [55 + k * 13, y - 10],
          [55 + k * wide, y - 13],
          [55 + k * wide, y - 2],
          13,
          colours.low,
        ),
      ),
      tube(
        [55 + k * 13, y - 10],
        [55 + k * wide, y - 13],
        [55 + k * wide, y - 2],
        13,
        colours.body,
      ),
      oval(47 + k * wide, y - 8.5, 16, 17, colours.trim),
    ]);
  const seat = () => [oval(13, 108, 84, 24, colours.shade), oval(16, 106, 78, 21, colours.low)],
    pen = (x, y, turn, long, color) =>
      turned(
        x,
        y,
        turn,
        form(`M${x} ${y}l-2 -5v${-long}q2 -2.4 4 0v${long}z`, color),
        form(`M${x} ${y}l-1.1 -3h2.2z`, colours.glass),
      );
  const needle = (x, y, turn) =>
      turned(
        x,
        y,
        turn,
        form(`M${x - 1.3} ${y}L${x} ${y + 36}L${x + 1.3} ${y}z`, colours.wing),
        oval(x - 2.8, y - 3, 5.6, 5.6, colours.wing),
      ),
    mark = (x, y, k, color) =>
      at(x, y, k, form("M-4 0L-1.2 3L5 -4L6.4 -2.6L-1.1 5.8L-5.4 1.4z", color));
  // What each pose shows. eyes: where they look, l and r: elbow and hand of each arm, legs,
  // under, held and over: what is behind the body, before it and before the hands, hat: on
  // the head.
  const POSES = {
    review: {
      eyes: [-6, 4],
      legs: "walk",
      held: () =>
        turned(
          14,
          104,
          -5,
          soft(-7, 81, 44, 48, colours.shade, 0.02),
          soft(-8, 79, 44, 48, glow, 0.02),
          [90, 101, 112].map(y => [
            mark(1, y, 0.9, colours.leaf),
            soft(9, y - 1.4, 21, 3, colours.trim),
          ]),
        ),
      over: () => [
        oval(-11, 103, 10, 10, colours.body),
        arm(75, [100, 112, 66, 118]),
        form("M44 109L66 116.5L64.8 120.5L42.6 113z", colours.wing),
        oval(17, 91, 30, 30, colours.wing),
        oval(20.5, 94.5, 23, 23, colours.near),
        mark(31.5, 105.5, 1.7, colours.leaf),
        oval(60, 113, 10, 10, colours.body),
      ],
    },
    read: {
      eyes: [0, 4],
      legs: "none",
      under: seat,
      l: [18, 102, 24, 111],
      r: [92, 102, 86, 111],
      held: () => soles(123, 24),
      over: () => [
        form(
          "M21 95Q40 89 55 95Q70 89 89 95L91 121Q70 115 55 121Q40 115 19 121z",
          colours.bloom,
        ),
        form("M23.5 92.5Q41 87 54.5 93.5V118Q40 111.5 22 116.5z", glow),
        form("M86.5 92.5Q69 87 55.5 93.5V118Q70 111.5 88 116.5z", glow),
        [98, 103, 108].map(y => [
          soft(31, y - 0.8, 18, 2, colours.shade),
          soft(61, y - 0.8, 18, 2, colours.shade),
        ]),
        oval(17, 105, 10, 10, colours.body),
        oval(83, 105, 10, 10, colours.body),
      ],
    },
    write: {
      eyes: [-3, 4],
      legs: "none",
      l: [16, 98, 19, 107],
      r: [94, 106, 60, 103],
      held: () => [
        form(
          "M14 107C15 117 15 121 8 127C18 126 20 133 30 131C42 135 52 134 60 131C68 133 74 127 83 127C75 121 76 117 77 107z",
          colours.wing,
        ),
        oval(13, 97, 65, 20, colours.wing),
        oval(15, 98.2, 61, 16.6, colours.sun),
        oval(47, 101, 24, 10.6, colours.wing),
        oval(48.6, 102, 20.8, 8.6, colours.sun),
        oval(54.5, 104.4, 9, 3.8, colours.wing),
        form("M24 101L50 100L53 111L21 112z", glow),
        soft(28, 103, 17, 1.6, colours.shade),
        soft(27, 106.6, 13, 1.6, colours.shade),
      ],
      over: () => pen(46, 107.5, 30, 18, colours.bloom),
    },
    code: {
      eyes: [-5, 4],
      legs: "none",
      under: seat,
      over: () => [
        form("M-2 119L30 131.5V135Q62 133 92 124.5V121z", colours.shade),
        form("M-2 118.5L30 131.5L92 121.5L60 111z", colours.trim),
        [0, 1, 2].map(i =>
          form(`M${29 - i * 9.5} ${127.3 - i * 3.7}l38 -6.1l6 2.1l-38 6.1z`, colours.body),
        ),
        form("M-13 87Q-13 83.5 -10 84.5L21 94Q24 95 24.4 98L30 131.5L-2 118.5z", colours.trim),
        form("M-9 88.5L20.4 97.6L25.4 126.4L0.6 116.2z", colours.glass),
        form(
          "M-3.4 95.5l12 3.8l0.5 2.8l-12 -3.8zM-2 103l17 5.5l0.5 2.8l-17 -5.5zM-0.6 110.5l9 3l0.5 2.8l-9 -3z",
          glow,
        ),
        arm(36, [28, 104, 45, 115]),
        arm(75, [96, 104, 68, 115]),
      ],
    },
    build: {
      eyes: [4, 3],
      legs: "walk",
      over: () => [
        oval(78, 119, 44, 13, colours.stone),
        arm(75, [96, 104, 108, 107]),
        arm(40, [50, 118, 84, 109]),
        oval(74, 90, 46, 19, colours.wing),
        oval(74, 87.5, 46, 17.5, colours.sun),
        oval(82, 90, 15, 4.6, glow),
        oval(79, 102, 11, 10, colours.body),
        oval(103, 101, 11, 10, colours.body),
      ],
    },
    think: {
      eyes: [4, -5],
      legs: "none",
      under: seat,
      l: [26, 104, 39, 112],
      held: () => [foot(63, 124, 24), foot(48, 124, -24)],
      over: () => arm(75, [98, 110, 74, 85]),
    },
    knitting: {
      eyes: [0, 4],
      legs: "none",
      under: seat,
      l: [18, 102, 33, 107],
      r: [92, 102, 77, 107],
      held: () => [
        soles(123, 25),
        form("M15 124Q30 133 45 121L46 122.5Q30 136 14 126z", colours.bloom),
        form("M42 105Q55 101 68 105L70 131Q61 135 55 132Q49 135 40 131z", colours.bloom),
        [109, 116.5, 124].map(y =>
          form(
            `M41.6 ${y}Q55 ${y - 3} 68.4 ${y}L68.8 ${y + 3.8}Q55 ${y + 0.8} 41.2 ${y + 3.8}z`,
            glow,
          ),
        ),
      ],
      over: () => [
        needle(29, 95, -66),
        needle(81, 95, 66),
        oval(-2, 109, 22, 22, colours.bloom),
        form("M0 116Q9 112 18 124Q9 115.5 0 116z", glow),
        form("M5 111Q15 113 18 120Q13 114.5 5 111z", glow),
        form("M0 122.5Q8 120.5 12 129Q6.5 123 0 122.5z", glow),
      ],
    },
    tea: {
      eyes: [0, 0],
      legs: "cross",
      l: [25, 102, 26, 112],
      r: [90, 110, 101, 104],
      over: () =>
        at(
          94,
          11,
          1,
          oval(15, 89, 11, 11, colours.trim),
          oval(17.5, 91.5, 6, 6, colours.near),
          form("M0 85H20Q20 101 14 103H6Q0 101 0 85z", colours.trim),
          oval(0, 82.5, 20, 5, glow),
          oval(2.3, 83.5, 15.4, 3.2, colours.wing),
          [
            [9, 80],
            [15, 79],
          ].map(([x, y]) =>
            form(`M${x} ${y}q-3 -4 0 -7q2.4 -3 0.8 -6q4 3 1.3 7q-2.4 3 -2.1 6z`, colours.stone),
          ),
        ),
    },
    water: {
      eyes: [-4, 4],
      l: [20, 98, 20, 99],
      r: [86, 100, 87, 113],
      over: () => [
        turned(
          18,
          110,
          -20,
          form(
            "M29 99Q42 100 38 115L28 119L28 115Q36 112 34 105Q33 102 29 103z",
            colours.shade,
          ),
          form("M10 98Q20 95 30 98L31 119Q20 123 9 119z", colours.trim),
          oval(10, 95.5, 20, 5.5, colours.shade),
          form("M11 115L-6 100L-2.5 97L11 106z", colours.trim),
          turned(-4, 99, 40, oval(-8, 95, 6, 11, colours.shade)),
        ),
        arm(35, [22, 92, 21, 100]),
        [
          [-8, 113],
          [-3, 118],
          [-9, 121],
        ].map(([x, y]) => leaf(x, y + 4, 6, 0, colours.trim)),
        leaf(-5, 132, 10, -38, colours.leaf),
        leaf(-5, 132, 10, 38, colours.leaf),
      ],
    },
    stretch: { eyes: [0, -2], legs: "toes", l: [16, 106, 7, 85], r: [94, 102, 109, 79] },
    bird: {
      eyes: [-3, -4],
      l: [22, 100, 16, 106],
      r: [88, 100, 94, 106],
      hat: () => at(29, 25, 1.2, chick("looks", true)),
    },
    sleep: {
      eyes: [0, 0],
      legs: "none",
      l: [28, 108, 46, 114],
      r: [84, 108, 64, 115],
      held: () => soles(122, 18),
      hat: () => [
        form("M82 24Q80 -7 48 -11Q24 -13 9 6Q27 -1 33 7Q29 14 28 24z", colours.bloom),
        oval(2, 1, 13, 13, glow),
        soft(24, 17, 62, 12, glow, 0.25),
      ],
      over: () =>
        [
          [2, 17, 0.9],
          [-7, 4, 0.65],
        ].map(([x, y, k]) =>
          at(x, y, k, form("M-6 -7H6V-4.4L-1.6 4.4H6V7H-6V4.4L1.6 -4.4H-6z", colours.trim)),
        ),
    },
  };
  const robot = (act, face) => {
    const p = POSES[act],
      {
        down,
        lean,
        head: [turn, hx, hy],
      } = frameOf(act),
      [ex, ey] = p.eyes,
      lies = p.held ? 0 : 1;
    return all([
      oval(12, 124, 88, 12, colours.cast),
      p.under?.(),
      LEGS[p.legs ?? "stand"]?.(),
      at(
        0,
        down,
        1,
        turned(
          55,
          126,
          lean,
          belly(1, 1.8, colours.low),
          belly(0, 0, colours.body),
          oval(38, 82, 34, 9, colours.low),
          !p.held && leaf(55, 118, 13, 0, colours.far),
        ),
      ),
      at(
        0,
        lies * down,
        1,
        turned(55, 126, lies * lean, p.held?.(), p.l && arm(35, p.l), p.r && arm(75, p.r)),
      ),
      at(
        hx + 0.8 * lean,
        hy + down,
        1,
        turned(
          55,
          80,
          turn + lean,
          act !== "sleep" && at(55, 23, 1.2, sprout),
          soft(-4, 46, 15, 24, colours.trim, 0.18),
          soft(99, 46, 15, 24, colours.trim, 0.18),
          soft(3, 21, 105, 69, colours.low, 0.17),
          soft(3, 20, 103.5, 67, colours.body, 0.17),
          soft(13 + ex * 0.5, 33 + ey * 0.4, 83, 47, colours.glass, 0.18),
          at(54.5 + ex, 55 + ey * 0.8, 1, FACES[face]()),
          p.hat?.(),
        ),
      ),
      p.over?.(),
    ]);
  };
  return { robot, chick };
};

// %% the files

// Six colours of a palette and their edges need few shades, so each picture has 64 at most.
const only = process.argv[2],
  browser = await chromium.launch(),
  page = await browser.newPage();
const shoot = async (file, { frame, zoom }, drawing) => {
  const [x, y, w, h] = frame,
    wide = Math.round(w * zoom),
    high = Math.round(h * zoom);
  await page.setViewportSize({ width: wide, height: high });
  await page.setContent(
    `<body style="margin:0"><svg style="display:block" width="${wide}" height="${high}" viewBox="${x} ${y} ${w} ${h}" xmlns="http://www.w3.org/2000/svg">${drawing}</svg>`,
  );
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(
    file,
    execFileSync("pngquant", ["--speed", "1", "--strip", "--nofs", "64", "-"], {
      input: await page.screenshot({ omitBackground: true }),
      maxBuffer: 1e8,
    }),
  );
};
for (const name of Object.keys(PALETTES)) {
  if (only && only !== name) continue;
  const { robot, chick } = artOf(coloursOf(name));
  for (const [act, face] of Object.entries(ROBOTS))
    await shoot(path.join(HERE, name, `${act}.png`), ROBOT, robot(act, face));
  for (const mood of CHICKS)
    await shoot(path.join(HERE, name, `chick-${mood}.png`), CHICK, chick(mood));
}
await browser.close();
