- **What an item records.** Before: a plan item recorded a model, `recommended_model: opus | sonnet | haiku`. Now: it records `difficulty: mechanical | routine | intricate | design | open-ended`, and the model is worked out from that. Any other difficulty (e.g. `hard`) is a validation problem on every item, new or already saved.

- **Difficulty becomes model and effort through a scale.** Before: one fixed ladder of three models, with no effort. Now there are two scales, each giving a model and an effort. In the order mechanical / routine / intricate / design / open-ended:
  - `standard`: Haiku medium / Sonnet medium / Sonnet high / Opus medium / Opus high
  - `max`: Opus medium / Opus high / Opus xhigh / Fable medium / Fable high

- **New commands and personal setting.** Before: no way to choose a ladder. Now: `basstler model-scale show` prints the scale in force with its choice per difficulty, and `basstler model-scale set standard|max` writes the choice to `_model-scale.yaml` in the plans directory of the notes branch and pushes it. With no file, `standard` applies. An unknown scale name in the file is an error, not a fallback. The subscription is not detected.

- **What a new item must have.** Before: saving a plan refused a new item without `recommended_model`, and `item_bootstrap record` refused one without `--recommended-model`. Now: both ask for a difficulty. A save still accepts a new item that has only a valid `recommended_model`. Items already in the saved plan may still have neither.

- **`item_bootstrap record` and `update` flags.** Before: `--recommended-model <alias>` wrote `recommended_model`. Now: `--difficulty <level>` writes `difficulty`. `--recommended-model` still works but writes the matching `difficulty` instead (`opus` writes `design`). Giving both flags, or an unknown level, is a usage error.

- **Old plans.** Before: `recommended_model` was used as the model itself. Now: when an item has no `difficulty`, it is read as one: `haiku` = mechanical, `sonnet` = routine, `opus` = design, `fable` = open-ended. If both are present, `difficulty` wins. On the `standard` scale an old item therefore keeps the same model, now with medium effort; on `max`, old haiku and sonnet items show Opus and old opus items show Fable.

- **`fable` is a known model.** Before: `recommended_model: fable` was rejected as an unknown alias. Now: it is accepted.

- **Picker on the plan page's action buttons.** Before: it listed the three models (Opus, Sonnet, Haiku) and preselected the item's `recommended_model`. Now: it lists one entry per scale for that item's difficulty, e.g. for a routine item `Standard: Sonnet · medium` and `Max: Opus · high`, and preselects the one from the plan owner's scale. A reader can no longer pick a model that neither scale chooses for that difficulty (e.g. Haiku for a routine item).

- **Items never judged.** Before: their button still had a picker, labelled `Model`, with nothing preselected. Now: they have no picker, only the button, which says `Copied!`.

- **Notice after copying a command.** Before: `Copied - run /model sonnet first`. Now: it also names the effort, `Copied - run /model sonnet and /effort medium first`. The copied command itself is unchanged.

- **Lists and reports.** Before: `manifest_tools unmodelled-items` and the session-start `recommended models` line named items lacking the `recommended_model` key, and the handover guide printed `Recommended model: ...`. Now: the first two keep their names but list items with neither a difficulty nor a recorded model, and the guide prints `Difficulty: ...` (for old items too, as the converted level).

- **Skills, hint and rules text.** Before: `/plan-recommend-models` judged a model, and `/plan-create` and `/add-plan-item` passed it on. Now: they judge and pass a difficulty, defined in the new `difficulty.md`; asked to judge a plan again, the skill covers every item that is not done. `/setup-personal-notes` asks about Claude Max and a new feature hint advertises `model-scale set max`. `AGENTS.md` gains a rule to change the class that does not fit rather than weaken the others, and a "Mutability" section (dataclasses frozen by default); neither has an automatic checker. The rules-file store was refactored onto a shared base with no intended change in behaviour.
