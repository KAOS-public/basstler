# Decisions on set B

Agreement: 47 of 62. Slowest: 3.8 s.

| label | program: patch | minor | major |
| --- | --- | --- | --- |
| patch | 38 | 1 | 0 |
| minor | 10 | 9 | 1 |
| major | 2 | 1 | 0 |

- #6: label patch, program minor, DISAGREES
  - adds the shipped template `hub.html` (src/basstler/templates/hub.html:1 in the head)
  - adds the shipped template `plan_cards_style.html` (src/basstler/templates/plan_cards_style.html:1 in the head)
- #16: label major, program patch, DISAGREES
- #17: label minor, program patch, DISAGREES
- #56: label minor, program major, DISAGREES
  - removes or renames the reusable workflow input `upstream-reviews.yml basstler_ref` (.github/workflows/upstream-reviews.yml:21 in the base)
- #57: label minor, program patch, DISAGREES
- #66: label major, program patch, DISAGREES
- #67: label patch, program patch, agrees
- #76: label patch, program patch, agrees
- #77: label minor, program patch, DISAGREES
- #86: label patch, program patch, agrees
- #87: label patch, program patch, agrees
- #96: label minor, program patch, DISAGREES
- #97: label minor, program patch, DISAGREES
- #106: label minor, program minor, agrees
  - adds the shipped template `site.css` (src/basstler/templates/site.css:1 in the head)
  - adds the shipped template `site_index.html` (src/basstler/templates/site_index.html:1 in the head)
  - adds the shipped template `site_layout.html` (src/basstler/templates/site_layout.html:1 in the head)
  - adds the shipped template `site_parts.html` (src/basstler/templates/site_parts.html:1 in the head)
  - adds the shipped template `site_plan.html` (src/basstler/templates/site_plan.html:1 in the head)
- #107: label patch, program patch, agrees
- #116: label minor, program minor, agrees
  - adds the shipped template `site_plan_draft_recheck.js` (src/basstler/templates/site_plan_draft_recheck.js:1 in the head)
- #117: label patch, program patch, agrees
- #126: label minor, program minor, agrees
  - adds the command group `basstler code-rules` (src/basstler/code_rules/command_line.py:44 in the head)
  - adds the code rule checker `MissingDocstringChecker` (src/basstler/code_rules/docstring_presence.py:56 in the head)
  - adds the code rule checker `ProseLengthChecker` (src/basstler/code_rules/prose_length.py:174 in the head)
  - adds the shipped template `agents.md.jinja` (src/basstler/templates/agents.md.jinja:1 in the head)
- #127: label patch, program patch, agrees
- #136: label patch, program patch, agrees
- #146: label patch, program patch, agrees
- #156: label minor, program patch, DISAGREES
- #157: label patch, program patch, agrees
- #166: label patch, program patch, agrees
- #167: label patch, program patch, agrees
- #177: label patch, program patch, agrees
- #187: label minor, program patch, DISAGREES
- #197: label patch, program patch, agrees
- #206: label patch, program patch, agrees
- #207: label patch, program patch, agrees
- #216: label minor, program patch, DISAGREES
- #217: label patch, program patch, agrees
- #236: label patch, program patch, agrees
- #237: label patch, program patch, agrees
- #246: label patch, program patch, agrees
- #247: label patch, program patch, agrees
- #256: label patch, program patch, agrees
- #257: label patch, program patch, agrees
- #267: label minor, program minor, agrees
  - adds the command group `basstler plan-handover` (src/basstler/plan/handover_command.py:35 in the head)
  - adds the shipped template `plan_handover_guide.md.jinja` (src/basstler/templates/plan_handover_guide.md.jinja:1 in the head)
- #276: label patch, program patch, agrees
- #277: label patch, program patch, agrees
- #286: label patch, program patch, agrees
- #287: label patch, program patch, agrees
- #296: label patch, program patch, agrees
- #297: label patch, program patch, agrees
- #327: label patch, program patch, agrees
- #336: label minor, program patch, DISAGREES
- #346: label minor, program minor, agrees
  - adds the command group `basstler plugin-updates` (packages/notes/src/basstler/setup/plugin_updates.py:184 in the head)
- #357: label patch, program patch, agrees
- #367: label minor, program minor, agrees
  - adds the hook `SessionStart setup.feature_tips` (plugin/hooks/hooks.json:15 in the head)
  - adds the playbook component `FeatureHint` (packages/core/src/basstler/playbook/feature_hint.py:13 in the head)
- #386: label minor, program minor, agrees
  - adds the configuration field `sources` (packages/plan/src/basstler/plan/model.py:424 in the head)
- #387: label minor, program minor, agrees
  - adds the hook `SessionStart review_comments` (plugin/hooks/hooks.json:23 in the head)
- #406: label minor, program patch, DISAGREES
- #407: label major, program minor, DISAGREES
  - adds the environment variable `BASSTLER_UPSTREAM_READ_TOKEN` (packages/reviews/src/basstler/upstream_reviews/environment.py:26 in the head)
  - adds the shipped template `upstream_reviews_mirror_workflow.yml` (packages/reviews/src/basstler/templates/upstream_reviews_mirror_workflow.yml:1 in the head)
- #417: label patch, program patch, agrees
- #426: label minor, program minor, agrees
  - adds the shipped template `plan_site_logon_task.xml` (packages/hub/src/basstler/templates/plan_site_logon_task.xml:1 in the head)
  - adds the shipped template `plan_site_start_menu_shortcut.url` (packages/hub/src/basstler/templates/plan_site_start_menu_shortcut.url:1 in the head)
- #436: label patch, program patch, agrees
- #437: label patch, program patch, agrees
- #506: label patch, program patch, agrees
- #507: label patch, program patch, agrees
- #516: label patch, program patch, agrees
- #517: label patch, program patch, agrees
