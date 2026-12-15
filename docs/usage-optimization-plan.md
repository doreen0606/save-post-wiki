# Usage reporting implementation plan

**Status:** Phase 1 complete · Phase 1.5 implemented · External acceptance pending · Phase 2 implemented; human validation pending · **Baseline verified:** 2026-12-14 · **Scope:** One SavePostWiki workspace.

| Milestone | Reader question | Status | Completion evidence |
|---|---|---|---|
| Phase 1 — Usage summary and route comparison | Which stage consumes the most reported tokens, and which model and effort were requested? | Verified locally, 2026-12-15 | `python3 -m unittest discover -s tests`; [fixed usage fixture](../tests/test_usage.py). Commit `3677687`. |
| Phase 1.5 — Workspace model selection | Can my account run each stage with my chosen model and effort? | Implemented locally | Five successful default-stage checks on 2026-12-15; [fixed inputs](../evals/setup-v1.json) and [setup tests](../tests/test_model_setup.py). Independent tester pending. |
| Phase 2 — Run attribution and quality comparisons | What made this run expensive, and would a different prompt, model or effort improve the outcome? | Implemented; synthetic checks passed | [Run regression tests](../tests/test_runs.py), [writer receipt](../evals/usage/writer.json), [grader receipt](../evals/usage/grader.json). Human labels pending. |

Check an item after its acceptance test passes. When a milestone ships, record the date, commit and verification command or fixture in the table above. Phase 1 commands are available. Phase 1.5 commands are available. Phase 2 commands are available.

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

## Phase 1.5 — Select and verify models in setup

Schedule this after the Phase 1 usage report and before Phase 2 comparisons. Readers can already see which stage consumes tokens. They next need a repeatable way to change one stage and test account access. Phase 2 can then measure quality and usage for those known configurations.

### User flow

1. Run `python3 cli.py setup --models` to see the effective provider, model and effort for classification (`classify`), learning notes (`learn`), inspiration notes (`inspire`), topic synthesis (`synthesize`) and grading (`grade`). Start with workspace overrides or the shipped defaults. Support `--workspace PATH` after `setup`.
2. Select one or more stages. For example, change grading to `codex / gpt-6.2-astra / medium`. Offer supported adapters, provider-discovered choices when available, and manual model entry. Label shipped suggestions as examples. Display provider-specific effort choices and allow the provider default where supported.
3. Show a proposed diff, the number of live checks, and a notice that each uses the provider account and may consume tokens. Offer **Verify and save**, **Edit** and **Cancel**. Use only synthetic examples. Keep ordinary workspace, vault and language setup available offline.
4. Provide a repeatable command for scripts, for example `python3 cli.py setup --route grade codex gpt-6.2-astra medium --verify`. Offer `python3 cli.py setup --verify` to retest the active configuration after login, account or CLI changes. Print one result per stage and return a nonzero exit code if a requested check fails.

### What counts as verified

| Check | Evidence and user-visible outcome |
|---|---|
| Local prerequisites | Resolve the selected executable, record its version, and validate the stage, adapter and effort syntax. If missing, identify which CLI to install. |
| Live access and stage compatibility | Run one uncached synthetic fixture per selected stage through the production adapter, requested model, effort and stage instructions. Apply the same required output checks as the workflow. For grading, verify the five scores, their allowed ranges and the fatal flag. A valid low grade is a successful compatibility check. |
| Result | Show requested route, pass/fail and UTC time. Show actual model and token usage when returned. Flag an unexpected reported model for review before activation. When the provider omits the model ID, say that the requested route succeeded and the served model was unreported. |
| Recovery | Distinguish missing login, access denial, unsupported model or effort, temporary quota/network failures and malformed stage output when the provider supplies enough evidence. Otherwise report an unclassified failure. Give a retry or edit action and redact credentials from diagnostics. |

### Implementation and acceptance

- [x] Reuse the workspace `routes.json` format and existing route loader, including older workspaces' synthesis fallback. Keep existing hand-edited overrides. Under the workspace lock, validate the complete candidate configuration and atomically replace the workspace file only after all requested checks pass. Cancellation, interruption or any failed check preserves the previous active configuration.
- [x] Keep verification events distinct from collection and drafting. Record stage, requested route, CLI version, UTC time, result and available usage in a local diagnostic record. Keep credentials, provider output and personal posts out of that record. Display verification usage separately from production stage rankings.
- [x] Document one successful change and one failure-and-retry example in both READMEs. Test missing executable, inaccessible model, unsupported effort, timeout, malformed output, absent usage, cancellation, partial batch failure, workspace isolation and reloading the saved route in a fresh CLI process.
- [ ] For release acceptance, use a fresh workspace and a signed-in external tester's own CLI. Change grading alone, verify it with a synthetic draft, reopen setup and confirm the saved choice. Run a synthetic workflow and inspect its grading route with `python3 cli.py usage --stage grade --details`. Repeat with an inaccessible selection and confirm the working route survives.

A passing check establishes that the account ran that stage fixture at the recorded time. Editorial quality and comparative efficiency are evaluated in Phase 2.

## Phase 2 — Explain consumption and test improvements

**Dependency:** Phase 1 aggregation and metric tests pass. Add optional telemetry fields going forward; retain Phase 1 reporting for older workspaces and label unavailable historical detail explicitly.

- [x] Assign a run ID to each relevant CLI invocation. Propagate it into concurrent topic workers, model calls, cache hits and whole-preview reuse events. Record command, trigger (initial draft, material change, reader feedback or failed-grade revision), outcome and elapsed time. Ensure partial and failed runs remain inspectable.
- [x] Add `python3 cli.py usage --last-run` for the latest relevant workflow invocation. Running usage twice should inspect the same workflow. Show model calls avoided by local hits and the topics that reused an entire preview separately.
- [x] Record the path and digest of the role instructions actually loaded, plus input sizes for instructions, source materials, references, examples, draft and feedback as applicable. Store lengths and identifiers; avoid persisting extra copies of prompts, post text or credentials. Label character counts as characters and tokenizer estimates as estimates.
- [x] Connect calls to a specific topic/draft version, its grade and any later human acceptance. Keep shared batch costs separate unless an allocation method is displayed. Record failed or unapproved drafts so comparisons expose unsuccessful work.
- [x] Extend stage detail with top runs/topics, calls per topic, input composition, repeats and rewrite reasons. Example: if grading input is mostly source material, inspect duplicate material before shortening the rubric. If the same draft is repeatedly rewritten, inspect the failed dimension first.
- [x] Run paired comparisons on fixed synthetic or consented fixtures. For writers, hold sources, instructions and grader fixed while varying model or effort. For a skill edit, hold the route fixed. Report sample size, tokens across all attempts per accepted topic, pass rate and rewrite count. Mark missing receipts and human judgments.
- [ ] For graders, compare the same frozen drafts to human-labeled errors. Report missed errors and false alarms alongside tokens per draft. Higher pass rate alone cannot establish a better grader. Separate cold-cache comparisons from ordinary cached workspace activity.
- [x] Test overlapping topic workers, interrupted runs, unchanged previews, attribution to the correct prompt version and reading older audit records. Verify reports omit private source text and API credentials.

**Exit criterion:** From one expensive run, a reader can identify the stage, distinguish prompt size from repeated calls, locate the relevant instruction version, and compare a proposed change on the same inputs with both usage and quality evidence.

**Local verification, 2026-12-15.** The fixed writer pair used 42,973 and 42,961 known tokens including the fixed grader. Both passed with zero rewrites (one topic per arm). Human acceptance remains unknown. The two frozen grader cases used 42,844 and 42,836 known tokens across each pair. Both routes matched both synthetic fidelity labels. Independent human labels can be supplied offline. Each experiment bypassed the local cache; provider cache hits may still occur.
