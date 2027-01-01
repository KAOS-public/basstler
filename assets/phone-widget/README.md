# The pictures of the phone widget

The widget in `plugin/skills/phone-widget/widget/` shows a garden robot and its chick.
Every installed widget reads these pictures from their address on `main`:

    https://raw.githubusercontent.com/KAOS-public/basstler/main/assets/phone-widget/<palette>/<picture>.png

**Never move, rename or delete this folder or a picture in it.** Installed widgets keep
the address they were made with, and would lose their robot.

- One folder for each palette. In it, one picture for each thing the robot does, such as
  `water.png`, and one for each mood of the chick, such as `chick-scarf.png`.
- `draw-robots.mjs` draws them all again. It needs Node, Playwright with Chromium, and
  `pngquant`. Its frames are the widget's `ROBOT_FRAME` and `CHICK_FRAME`.
