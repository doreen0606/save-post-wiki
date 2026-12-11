# SavePostWiki

English · [繁體中文](README.zh-TW.md)

Turn a collection of saved social posts into a smaller set of Traditional Chinese Obsidian topic notes. Each note opens with a recommendation synthesized across its sections. Individual sections retain source links and distinguish verified claims from open questions. For example, a recorder animation and a front-end design tool can share a topic while keeping separate learning and inspiration sections.

## Quick start

Open the standalone SavePostWiki checkout and run the commands below from its root. The CLI keeps SQLite state and review drafts in the private workspace (default `~/.save-post-wiki`). You choose the destination Obsidian vault when approving a batch. Use Python 3.10+ on macOS or Linux. Install and authenticate the Codex and Antigravity CLIs for the default model routes. CSV import requires only the Python standard library. The raw text supplied to a model leaves the device through its configured provider.

    python3 cli.py --help
    python3 cli.py --workspace ~/.save-post-wiki onboard --csv ~/saved.csv

Supply a CSV with columns `url,author,date,text` or the original Threads export headers. The trainer selects up to ten distinct sources and fills any remaining slots with labeled synthetic examples. In a terminal it guides you through each decision. You can quit and resume in the same workspace.

Open `review/Evidence/開始驗收.md` beneath the workspace, then follow a row to its topic and heading. Topic notes live one level above Evidence. The companion usage report lists provider receipts, model selections and token counters.

## System architecture

![SavePostWiki data flow from source capture through SQLite, model-assisted editing, human review and Obsidian publication](docs/architecture.svg)

Python runs the workflow on one machine. It owns collection, database transactions, model dispatch, Markdown rendering and publication. SQLite persists the workspace between CLI invocations. AI skills are versioned Markdown instructions that Python reads at inference time. The configured model CLI receives the instructions and a JSON payload, then returns structured items for Python to validate.

### Trace one saved thread

1. **Capture.** On an active workspace, `sync --platform threads` opens the saved feed through Playwright using an account-specific persistent browser profile. For a new post it reads the permalink, restricts cards to the same author and accepts the root, numbered continuations, and replies marked as author or pinned. A numbered root supplies the expected positions. Missing positions flag the source for retry. Unnumbered threads carry a visible-coverage limit.
2. **Persist.** Python identifies the source by platform, account and post identity. An unchanged record produces no new revision. A changed record gets a content-hashed snapshot and loses its confirmation. The next incremental scan uses up to ten head IDs per platform and account. Early stopping requires the previous head set, outstanding partial sources and enough consecutive known items. Raw rows already committed survive an interrupted scan.
3. **Choose a home.** For each pending source, Python ranks existing classifications by overlapping two-character sequences in the text and topic/index labels. The classifier sees up to five candidates, reusable rules and up to twenty confirmed examples. It returns intent, topic, index, section anchor and supporting text. Python checks source IDs, the quoted evidence and the anchor before saving the decision. Calibration updates examples and preferences in SQLite. It requires no model training job.
4. **Write and evaluate.** Python groups records by topic, then by section anchor. For example, two distinct creative prompts can occupy separate sections of one note, while duplicate materials can share an anchor. A writer handles each intent, synthesis produces one recommendation across the sections, and Python renders the Markdown. A separate grader receives the rendered draft **and its source materials**. Up to two topics run concurrently, each with its own SQLite connection.
5. **Review and publish.** Inspect the private dashboard, use `decide` to confirm or correct a classification, and use `feedback` followed by `review` for editorial changes. `repair` supplies the failing grade to the writer. Approval checks item confirmations, the preview fingerprint, pending feedback and every topic grade. It publishes real sources under `收藏知識庫/`. A conflicting manual edit causes the proposed version to be written to the private `conflicts/` directory. Files are replaced atomically one at a time. Publication across multiple files and SQLite is not a single transaction.

### Repository map

| Location | Responsibility |
|---|---|
| [cli.py](cli.py) | Parse commands, lock the workspace, orchestrate onboarding, sync, review and approval |
| [scripts/collection](scripts/collection) | Read CSV rows, scan Threads pages and permalink replies, paginate the X bookmarks API |
| [scripts/storage/library.py](scripts/storage/library.py) | Manage SQLite, source revisions, classification validation, decisions and model-result caching |
| [scripts/models](scripts/models) | Launch Codex or agy as a subprocess, parse responses and record available usage receipts |
| [skills](skills), [evals/rubric.md](evals/rubric.md) | Define classification, writing, synthesis and independent grading instructions |
| [scripts/notes](scripts/notes) | Attach matching reference evidence, group sections, normalize tags and render notes and review reports |
| [tests](tests), [scripts/evaluation](scripts/evaluation) | Exercise deterministic behavior and run separate provider-backed comparisons on synthetic pairs |

### SQLite and filesystem boundaries

The checkout holds code and shared defaults. Each private workspace has its own `library.sqlite`. A nonblocking file lock serializes CLI operations against that workspace. Review drafts are generated from stored state. By default the review dashboard and usage report appear under `review/Evidence/` there.

| SQLite table | What survives a restart |
|---|---|
| `source` | Current source JSON, initial classification, current decision and confirmation flag |
| `revision` | Source snapshots keyed by source ID and content hash |
| `settings` | Calibration state, preferences, per-account checkpoints, preview fingerprints, feedback and published file hashes |
| `cache` | Model output keyed by a hash of role, route, instruction text and input payload |
| `audit` | Ordered events for decisions, syncs, approvals, model calls and comparison baselines |

### AI contracts and default routes

| Role | Instruction file | CLI, model and effort | Output used by Python |
|---|---|---|---|
| classify | [Classification skill](skills/classify-saved-post/SKILL.md) | codex · gpt-6.2-sol · default | Source-to-topic and section assignments |
| learn | [Writing skill](skills/write-topic-note/SKILL.md) | codex · gpt-6.2-sol · default | Learning points, technical details and feedback |
| inspire | [Writing skill](skills/write-topic-note/SKILL.md) | agy · gemini-4-hydrogen-medium · medium | Creative details and feedback |
| synthesize | [Synthesis instructions](skills/write-topic-note/synthesis.md) | codex · gpt-6.2-sol · default | One topic-level recommendation |
| grade | [Editorial rubric](evals/rubric.md) | codex · gpt-6.2-astra · medium | Five scores, fatal flag, evidence and issue |

The five score ceilings are 35 for fidelity, 25 for technical detail, 20 for AI verification, 15 for synthesis and grouping, and 5 for clarity. Passing requires at least 32 for fidelity, 20 for technical detail, 85 overall and a false fatal flag. To trace a result, open the usage report and match its source ID or topic to the role and request. A request covering several sources has one receipt. Missing token counts mean the provider did not report them. Cache hits are counted separately.

## Commands

Use the same `--workspace PATH` before the command on every invocation.

| Task | Command and arguments |
|---|---|
| Confirm the item you reviewed | `decide 1` |
| Move an item or update its intent | `decide 2 --topic "介面動效" --intent 靈感` |
| Apply a preference to future similar cases | Add `--rule "your preference"` to the decision |
| Request a writing revision | `feedback 2 "your comment"`, then `review` |
| Inspect a batch or repair failed grades | `review` or `repair` |
| Publish a reviewed batch | `approve --vault ~/Documents/MyVault` |
| Reopen calibration or inspect usage | `calibrate`, `metrics`, `usage` |

## Collect again

- **Threads**: install the `playwright` Python package and its browser with `python3 -m playwright install chromium`. Run `sync --platform threads --account local` and sign in to the dedicated browser profile. A numbered thread is checked against the denominator on its root; incomplete coverage is recorded. An unnumbered conversation can only establish visible coverage.
- **X**: set `X_USER_TOKEN` to an authorized user token with bookmark, post and user read access. Run `sync --platform x --account USER_ID`.
- **LinkedIn**: use `sync --platform linkedin --csv ~/saved-linkedin.csv` with user-provided URLs and text.

The first scan follows pages to the source end or visible bottom. Incremental runs compare IDs with the previous head batch. Use `--full` to reconcile reordered items. An interruption retains committed raw data and the previous successful checkpoint.

## Customize and verify

Copy [routes.json](routes.json) into a workspace to override model assignments. Each role maps to a three-element array in the order CLI, model identifier and reasoning effort. For example, the grade route selects Codex, GPT-6.2-Astra and medium effort. Inspect the usage report to distinguish the requested route from fields actually returned by the service. Read the [classification skill](skills/classify-saved-post/SKILL.md), [writing skill](skills/write-topic-note/SKILL.md), and [grading rubric](evals/rubric.md) to change editorial behavior. Dated reference facts in [references.json](references.json) support only the stated claims. Missing evidence stays visible to the reader.

    python3 -m unittest discover -s tests
    python3 -m scripts.evaluation.eval_pairs

The first command runs offline tests; install Playwright and Chromium to include the browser fixture. The second invokes a live model on synthetic material. See [architecture and verification](Engineering.md).
