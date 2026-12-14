# Architecture and verification

The application runs as a local process. SQLite is the source of truth for revisions, review decisions and receipts. Markdown is a generated view. A file lock serializes user-facing operations for a workspace. A bounded pool handles independent topics; each worker opens its own database connection.

| Boundary | Responsibility |
|---|---|
| cli.py | Workspace defaults, optional calibration, incremental sync and approval |
| scripts/collection | Parse source pages, follow pagination and compute thread coverage |
| scripts/storage | Persist source revisions, user decisions, cache and checkpoint state |
| scripts/models | Invoke configured CLIs and record their reported usage |
| scripts/notes | Prepare evidence, render typed properties, write topic drafts and review reports |
| scripts/evaluation, evals | Exercise the classifier on synthetic pairs and define the independent writing rubric |
| skills | Specify the inputs, outputs and editorial decisions used in model turns |

## CLI lifecycle

Setup records the default workspace under the user configuration directory; a per-command workspace override takes precedence. Calibration sources carry a training flag and separate IDs in SQLite. Confirmed samples and explicit rules influence collection classification. Review never invokes a provider. Restarting review clears collection confirmations only. One-time feedback survives regeneration and failed approvals; successful publication archives it through the audit trail. Persistent feedback remains available by topic. Test the full flow with the offline command fixture in tests/test_commands.py.

## Regression evidence

The ci.fullstack permalink initially exposed only the root link. On a later read it exposed 11 distinct timed permalinks. On the hydrated DOM the existing outer-card selector found all 11. The initial pilot's author-badge filter also omitted unbadged numbered posts. Later support for numbers alone did not prevent early termination. Posts from the Obsidian author carried explicit author markers and were visible during capture. A root denominator now establishes the expected ordinal set. Seeing the final number or briefly reaching the bottom is insufficient. A bounded scan that misses an ordinal returns partial coverage for retry. Unnumbered discussions still have no provable denominator.

## Automated coverage

- **Source parsing:** local Chromium card parsing, nested cards, scroll target, same-author and pinned replies, numbered continuations, missing or duplicate middle positions, delayed replies after reaching the bottom, and X pagination.
- **Storage and sync:** source revisions, per-user preference isolation, resumable decisions, initial collection, overlapping head checkpoints, interrupted collection, and uncalibrated sync choices.
- **Publishing:** required confirmations, stale or failed drafts, repeat approval, example exclusion, preservation of manually edited notes and the private conflict draft.
- **Output contracts:** valid Obsidian tags, provider receipt fields, and an offline trainer-to-publication integration test covering synthesis, typed properties, deduplication between tags and properties, Evidence migration and exclusion from published output.
- **Prompt changes:** compare results using the same fixtures, model and effort. Record which classification or scored dimension changed and inspect the source evidence for that case. Passing structural tests establishes compatibility; a quality improvement needs behavioral evidence.
- **Model behavior:** synthetic source pairs exercise grouping, separating intents and merging duplicate sources. Model-backed checks consume quota and are separate from the deterministic suite. Manual review on ten personal sources calibrates preferences; it does not estimate population-level accuracy.

## Next tests before distributing externally

1. **Recovery and consistency:** inject a crash between two vault file writes and before SQLite commit. Verify a retry produces a consistent approved set, including renamed or removed topics. Publication currently uses atomic writes per file rather than a transaction spanning files and SQLite.
2. **Platform contracts:** maintain anonymized DOM fixtures across languages, lazy loading, sort orders and collapsed reply branches; test login expiry, a removed post, cursor loops, rate limiting and unavailable X credentials. A periodic authorized live smoke test complements offline fixtures.
3. **Provider resilience:** simulate malformed JSON, timeouts, quota errors and a provider upgrade. Assert completed work is reused, failures retain available receipts, and a retry is attributed exactly once.
4. **Editorial quality:** evaluate unseen topics against human labels for missing technical details, incorrect merges and whether a recommendation adds value over a recap. Include a deliberately bad draft that puts speculative design in section feedback. Track disagreement with the judge and changes across skill versions.

Keep these boundaries inside one deployable application until measurements show a need for a separate worker or service. The most valuable next split is publication into an explicit, resumable operation with a durable manifest.
