<!-- BEGIN-PR-PROGRESS -->
PR #440 (feature, release:minor): the local plan site's page updates the site itself to a newer release (Update button, token and Origin protected) and gives the plugin's update commands.

Plan:
- Update button installs into environments/plan-site with uv, then moves the service from a process outliving the restart; plugin commands with copy buttons.

Done:
- Implemented and tested in 66169a05; plan_site suite (732 passed), ruff, code-rules pass locally; Windows detach checked with a throwaway task; draft PR opened.

Next:
- CI; a real click on the installed service; review.
<!-- END-PR-PROGRESS -->
