# Test Fixtures

Directory layout for Day 1+ evaluation fixtures:

- `docbook/` — Sample DocBook/DAPS HTML trees and corresponding `docbuild` `.md` + `llms.txt` outputs.
- `antora/` — Sample Antora HTML trees and corresponding `docbuild` `.md` + `llms.txt` outputs.
- `broken/` — Deliberate edge-case fixtures (missing admonitions, dropped tables, leaked `DOCBUILDMDIMG`/`DOCBUILDMDTBL` tokens, duplicate `llms.txt` entries, broken links).
