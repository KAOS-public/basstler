# A plan site that is not being built

Part of `/setup-personal-notes` step 8, for a `plan_site_builds` row that is
`needs-setup`. Pass on what the row says, with its link, then by what it says:

- The latest build failed: read that run's log and name the failing step.
- The daily build stopped: if the page the row names says the workflow is turned
  off, the user presses **Enable workflow** there. Otherwise open the latest run
  of the build the row links and name what stopped it.
- It never built, or has no workflow: run step 8's publication command and pass on
  the steps it prints.
