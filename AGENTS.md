# SavePostWiki development

Run commands from this directory. Keep project documentation and code guidance in English; generated notes use the workspace language (zh-TW or en); preserve verbatim source evidence. Preserve the public CLI entry point in cli.py. The interface follows the same workspace language: pass every message through `tr()` and add its English version to scripts/locales/en.py.

- Collection belongs in scripts/collection, SQLite state in scripts/storage, provider calls and receipts in scripts/models, note rendering in scripts/notes, and offline or provider-backed evaluations in tests and scripts/evaluation.
- Run `python3 -m unittest discover -s tests` before reporting completion. Use the Playwright environment for DOM changes. Validate changed skill manifests and verify representative generated notes for editorial changes.
- Keep source snapshots and personal review results in the ignored workspace or pilot directory. Use synthetic fixtures for committed regressions.
- Document the steps from a supported input to a visible result in README.md. Check commands against cli.py. Exercise editorial changes with the synthetic fixtures and independent grading rubric.
- When changing user-visible collection, grading, feedback or publication rules, check docs/architecture.svg, the README entry points and the relevant regression fixtures together.

- Every user-facing CLI change must update the relevant Quick start stage in both README.md and README.zh-TW.md in the same change. Document complete runnable commands, flag placement, defaults, timing and side effects. Verify examples against the parser and exercise the changed entry point before marking the work complete.
