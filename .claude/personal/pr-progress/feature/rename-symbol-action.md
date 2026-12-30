**Plan**
- Land the symbol rename and the import relocation, with their two commands, on today's main.

**Done**
- Merged main at 405c44db4 and ported the code to the rules distribution (symbol_rename.py, import_relocation.py).
- CI passes at 405c44db4; Windows and the lowest versions are skipped while the PR is a draft.
- Description rewritten, `release:minor` set.

**Next**
- Review of the port; then out of draft, which runs Windows and the lowest versions.
