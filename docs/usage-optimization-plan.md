# Usage reporting implementation plan

**Status:** Phase 1 verified locally · Phase 2 planned · **Baseline verified:** 2026-12-14 · **Scope:** One SavePostWiki workspace.

| Milestone | Reader question | Status | Completion evidence |
|---|---|---|---|
| Phase 1 — Usage summary and route comparison | Which stage consumes the most reported tokens, and which model and effort were requested? | Verified locally, 2026-12-15 | `python3 -m unittest discover -s tests`; [fixed usage fixture](../tests/test_usage.py). Working tree, pending commit. |
| Phase 2 — Run attribution and quality comparisons | What made this run expensive, and would a different prompt, model or effort improve the outcome? | Planned | Pending |

Check an item after its acceptance test passes. When a milestone ships, record the date, commit and verification command or fixture in the table above. Phase 1 commands are available. Phase 2 commands are proposed.

## Baseline before Phase 1

The CLI and the Obsidian evidence report both call the same Markdown renderer. The model-call audit already records UTC time, role, requested route, source/topic references and local cache hits, plus provider usage, request ID and reported model when available. The current summary groups by role and model, merging different effort settings. Historical events do not reliably identify the CLI invocation, reason for rewriting, prompt component sizes or the resulting grade. See [telemetry](../scripts/models/telemetry.py), [inference cache](../scripts/storage/library.py), [preview generation](../scripts/notes/writing.py) and [CLI](../cli.py).

## Phase 1 — Make existing receipts useful

**Deliverable:** A read-only terminal report backed by existing audit data. Keep the detailed Markdown report in Obsidian. Share normalization and aggregation between the two renderers so equivalent selections yield identical totals.

| Command | Output |
|---|---|
| `python3 cli.py usage` | Workspace, exact UTC interval (last 7 days), known tokens, recorded remote calls, receipt coverage and local cache hit rate. Rank stages by known usage. |
| `python3 cli.py usage --days 30` | Same report over the preceding 30 days. Accept positive integers. |
| `python3 cli.py usage --stage grade` | Within the stage, group by provider, requested model and requested effort. Show calls, input/output totals and averages, coverage and local hits per configuration. Support classify, learn, inspire, synthesize and grade, with readable labels. |
| `python3 cli.py usage --stage grade --details` | Apply the same filters to individual events. Show timestamp, outcome, requested route, reported model, topic or batch, raw counters and request ID when present. |

### Metric rules

- Count a remote attempt once per recorded non-hit event, including recorded failures. Label totals as recorded activity because older or interrupted calls may lack events. A batch with five source IDs still counts once.
- Normalize provider counters explicitly. Use comparable input/output fields for the stage ranking. Expose cached-input and reasoning subsets separately where supplied; adding them to inclusive totals would double-count. Keep unmapped fields in details.
- Show missing usage as unknown and explicit zero as zero. Show coverage alongside each stage and route. For an average, divide by the number of calls reporting that metric. Define the ranking share over comparable known totals; if the denominator is zero, display a dash.
- Local cache hit rate is local hits divided by local hits plus recorded remote attempts. A whole-preview reuse bypasses this lookup. Provider-side cached input is a token measure with a different denominator.
- Keep requested effort `default` as its own category. Report provider-returned model identifiers separately. Historical routes with missing fields go into an unknown group. Effort labels from different providers need separate rows.

### Implementation checklist

- [x] Add filtered audit reads and provider-specific counter normalization in telemetry.
- [x] Implement shared stage/route aggregates, a concise CLI renderer and a detailed evidence renderer. Keep the existing evidence report's full-history scope explicit.
- [x] Wire the three options into the CLI and add examples to both READMEs.
- [x] Test date boundaries, invalid flags, empty history, missing/partial receipts, explicit zeros, failed calls, multi-source batches, cache-only stages, and the same model at two efforts.
- [x] Verify one synthetic fixture by hand: two remote grading attempts (one reports 100 input and 20 output; one has no receipt) and one local hit must show 120 known tokens, coverage 1/2 and local hit rate 1/3. Assign different efforts to the attempts and verify two route rows.

**Exit criterion:** A reader can identify the highest known-usage stage and compare route configurations without reading request JSON. Opening usage makes no model calls and does not change workspace state.

## Phase 2 — Explain consumption and test improvements

**Dependency:** Phase 1 aggregation and metric tests pass. Add optional telemetry fields going forward; retain Phase 1 reporting for older workspaces and label unavailable historical detail explicitly.

- [ ] Assign a run ID to each relevant CLI invocation. Propagate it into concurrent topic workers, model calls, cache hits and whole-preview reuse events. Record command, trigger (initial draft, material change, reader feedback or failed-grade revision), outcome and elapsed time. Ensure partial and failed runs remain inspectable.
- [ ] Add `python3 cli.py usage --last-run` for the latest relevant workflow invocation. Running usage twice should inspect the same workflow. Show model calls avoided by local hits and the topics that reused an entire preview separately.
- [ ] Record the path and digest of the role instructions actually loaded, plus input sizes for instructions, source materials, references, examples, draft and feedback as applicable. Store lengths and identifiers; avoid persisting extra copies of prompts, post text or credentials. Label character counts as characters and tokenizer estimates as estimates.
- [ ] Connect calls to a specific topic/draft version, its grade and any later human acceptance. Keep shared batch costs separate unless an allocation method is displayed. Record failed or unapproved drafts so comparisons expose unsuccessful work.
- [ ] Extend stage detail with top runs/topics, calls per topic, input composition, repeats and rewrite reasons. Example: if grading input is mostly source material, inspect duplicate material before shortening the rubric. If the same draft is repeatedly rewritten, inspect the failed dimension first.
- [ ] Run paired comparisons on fixed synthetic or consented fixtures. For writers, hold sources, instructions and grader fixed while varying model or effort. For a skill edit, hold the route fixed. Report sample size, tokens across all attempts per accepted topic, pass rate and rewrite count. Mark missing receipts and human judgments.
- [ ] For graders, compare the same frozen drafts to human-labeled errors. Report missed errors and false alarms alongside tokens per draft. Higher pass rate alone cannot establish a better grader. Separate cold-cache comparisons from ordinary cached workspace activity.
- [ ] Test overlapping topic workers, interrupted runs, unchanged previews, attribution to the correct prompt version and reading older audit records. Verify reports omit private source text and API credentials.

**Exit criterion:** From one expensive run, a reader can identify the stage, distinguish prompt size from repeated calls, locate the relevant instruction version, and compare a proposed change on the same inputs with both usage and quality evidence.
