# SavePostWiki

English · [繁體中文](README.zh-TW.md)

Turn a collection of saved social posts into a smaller set of Obsidian topic notes in Traditional Chinese or English. Each note opens with a recommendation synthesized across its sections. Individual sections retain source links and distinguish verified claims from open questions. For example, a recorder animation and a front-end design tool can share a topic while keeping separate learning and inspiration sections.

## Glossary

**Workspace**: the local database and review drafts. **Obsidian vault**: the destination for published notes. **Calibration sample**: a source you label to teach classification. **Preview**: the generated draft you inspect before publication.

## Quick start

### 1. Set the workspace and vault

Install the short `spw` command once from the repository root (requires [uv](https://docs.astral.sh/uv/)):

    uv tool install -e .

Every `python3 cli.py …` command below can then be typed as `spw …` from any directory, for example `spw setup`. Run `spw` alone to see the commands and the suggested next step. Keep the checkout in place: the command reads its instructions and defaults from it.

From the repository root, use Python 3.10+ on macOS or Linux. Install and authenticate the Codex and Antigravity CLIs for the default routes. To use Claude instead, install and sign in to the Claude Code CLI (`claude`) and change the routes as shown under model setup. Model requests send the selected material to the configured provider.

    python3 cli.py setup --workspace ~/savepost-live-test --vault ~/Documents/MyVault --language zh-TW

This saves the workspace as the default for subsequent commands and the vault for this workspace. A one-command override goes before the subcommand. Without setup, the default workspace is ~/.save-post-wiki. Choose `--language zh-TW` (default) or `--language en`. To switch the current workspace, run `python3 cli.py setup --language en`, then `python3 cli.py revise` and inspect the new preview before approving. Stored topic identifiers, filenames and original quotations are preserved. Use python3 cli.py --help for the command list and python3 cli.py sync --help for collection options.

#### Choose models and effort (optional)

| Command | When to use it |
|---|---|
| `python3 cli.py setup --models` | Choose stage, tool, model and effort from menus: ↑↓ (or j/k) to move, Enter to confirm, q or Esc to go back (quits at the stage menu). The model menu also accepts a typed ID. Then select **檢查變更** (review changes) and **驗證並儲存** (verify and save), **重選** (choose again) or **取消** (cancel). Menu labels are in Traditional Chinese. When input or output is not a terminal, or `TERM=dumb`, typed prompts are used instead. |
| `python3 cli.py setup --route grade codex gpt-6.2-astra medium --verify` | Verify and save this grading model and effort. Repeat `--route` in the same command to change several stages together. |
| `python3 cli.py setup --route classify claude claude-sonnet-5-5 default --route learn claude claude-sonnet-5-5 medium --route inspire claude claude-sonnet-5-5 medium --route synthesize claude claude-sonnet-5-5 medium --route grade claude claude-sonnet-5-5 medium --verify` | Move all five stages to Claude. Makes five live requests that use your Claude plan or API quota and saves only if all pass. Takes effect for later commands in this workspace. Use full model IDs; aliases such as `sonnet` fail verification. Effort: `default`, `low`, `medium`, `high`, `xhigh`, `max`. |
| `python3 cli.py setup --verify` | Retest all five active stages after an account or CLI change. Saves nothing. Add `--verbose` for input digests, timestamps and full usage. |
| `python3 cli.py --workspace ~/test-workspace setup --verify` | Test another workspace for this invocation. |

The stages are `classify`, `learn`, `inspire`, `synthesize` and `grade`. Use `default` for the provider's default effort. Model suggestions depend on the installed CLI and local catalog. You can enter a model ID directly. To change only effort, repeat the current provider and model with the new effort.

The first interactive `setup` of a new workspace also asks for a model combination. Pick one, then choose **驗證並儲存** (verify and save): this makes five live requests using your plan quota and writes the routes only if all pass. **沿用目前設定** (keep current), q or Esc changes nothing and costs nothing; vault and language are already saved. Scripts and pipes are never asked. Later, `setup --models` offers the same combinations under **套用預設組合** (apply a preset), after which you can still adjust single stages.

| Combination | classify | learn, inspire | synthesize | grade | Needs |
|---|---|---|---|---|---|
| Claude | claude-haiku-5-5 · default | claude-sonnet-5-6 · medium | claude-sonnet-5-6 · medium | claude-opus-5-6 · medium | `claude` |
| Codex | gpt-6-luna · medium | gpt-6.2-sol · medium | gpt-6.2-sol · medium | gpt-6.2-astra · medium | `codex` with a Codex plan that includes these models |
| Free Beta | codex gpt-6-luna · medium | agy gemini-helium-medium · default | agy gemini-helium-high · default | claude-sonnet-5-5 · medium | `codex`, `agy`, `claude` |

When only one of the three CLIs is installed, the cursor starts on its combination. Free Beta uses lower-cost models and grades with a different provider from the writers. The combinations live in [presets.json](presets.json). Passing verification shows that a model is reachable and returns the expected shape, not that its notes are better.

Each selected stage sends one live request through your signed-in CLI using a built-in [synthetic example](evals/setup-v1.json), not your saved posts. The terminal shows one line per stage with its time, input and output tokens, and for grading the example draft's score out of 100. A failed stage names the reason and a command to fix it, and a final line says how many passed and whether settings changed. Routes are saved only when every selected stage passes. Passing shows that a model is reachable and answers in the expected shape, not that its notes are better. Each check is also recorded in the workspace audit. Plain workspace, vault and language setup works offline.

### 2. Calibrate preferences (optional)

| Source | Full command |
|---|---|
| Threads | `python3 cli.py calibrate` |
| Threads · work | `python3 cli.py calibrate --platform threads --account work` |
| X | `python3 cli.py calibrate --platform x --account USER_ID` |
| CSV · Threads | `python3 cli.py calibrate --csv ~/Downloads/saved.csv` |
| CSV · X | `python3 cli.py calibrate --platform x --account USER_ID --csv ~/Downloads/x.csv` |
| CSV · LinkedIn | `python3 cli.py calibrate --platform linkedin --csv ~/Downloads/linkedin.csv` |

On Threads, `work` is a local label. Playwright opens a persistent Chromium user-data directory under the workspace, `browser-<first 16 hash characters>/`, and reuses its cookies and login state. Check the signed-in account in that window. Your regular Chrome work profile is separate. Labels still share the workspace database.

For X, `USER_ID` is the numeric identifier used in the live API path, local source IDs, sync checkpoints and potentially model inputs. Your shell may retain the command. Reading private bookmarks also requires an authorized `X_USER_TOKEN`. Protect the workspace, browser session and token.

Confirm or edit up to ten distinct sources with text. Enter confirms, e edits the assignment and optional reusable rule, q saves progress. Run calibrate again to resume or supply another CSV to add examples. Samples stay out of drafts. Later sync can reuse a confirmed self-anchored assignment when its evidence is still present.


**CSV format.** Only the source URL is required, and it must be an `http` or `https` address. The reader accepts English or Chinese headers, and the Chinese header wins when both exist. Other columns, such as a sequence number, topic or summary, are ignored. Crawling Threads or X does not write a CSV; it stores sources directly in the workspace database, so a CSV is for LinkedIn, manual imports and tests.

| Meaning | English header | Chinese header | If missing |
|---|---|---|---|
| Source URL | `url` | `原文連結` | Error at that row |
| Post text | `text` | `收藏頁可見文字` | Marked as missing source text |
| Author | `author` | `作者` | Empty |
| Posted at | `date` | `發文時間（台北）` | Empty |
| Capture status | none | `擷取狀態` | "User-supplied text" when text exists |

To try the flow without personal data, use the synthetic file [evals/calibrate-threads-posts.csv](evals/calibrate-threads-posts.csv) in a scratch workspace. Put `--workspace` before the subcommand so the saved default workspace stays unchanged: `python3 cli.py --workspace /tmp/spw-test calibrate --csv evals/calibrate-threads-posts.csv`. Running `setup --workspace` instead saves that path as your default.

In a terminal, review (`calibrate`, `review`) lists the collection: ↑↓ to move and Enter to expand the full text, with the saved post and each same-author reply shown separately and the AI decision in a box. Choose 確認 (confirm) or 修改 (edit); editing picks the note title, intent, index and section from menus, and accepts a typed title or index. The four intents are 學習 (learn: methods and viewpoints), 靈感 (inspiration: creative references and experiences), 工具 (tool: something to try) and 資源 (resource: lists and courses to consult). 靈感 uses the inspiration writer; the other three use the learning writer. Claims are checked for fidelity to the source, not looked up online. The **index** is a broader category than the note title; publication writes an `索引-name.md` page listing its notes. The **section** keeps a post on its own or merges it into another with the same title and intent. Confirmed items can be reopened; after a change, others under that title need confirming again. To revisit calibration samples once all are confirmed, run `python3 cli.py calibrate --review`, which neither fetches nor calls a model. Without a terminal, typed prompts are used.

### 3. Sync bookmarks and generate drafts

Without preferences, sync asks for `y` to proceed, c to start calibration, or q to quit. After calibration, run sync again. To sync before calibrating without the question, use `python3 cli.py sync --skip-calibrate` (formerly `--yes`). Each subsequent sync uses the last successful platform/account checkpoint.

| Platform | Full command | Prerequisite |
|---|---|---|
| Threads | `python3 cli.py sync` | Default platform. Install Playwright and Chromium (below), sign in and confirm the saved page. |
| X | `python3 cli.py sync --platform x --account USER_ID` | Use your numeric X user ID and an authorized X_USER_TOKEN with bookmark, post and user read access. |
| LinkedIn | `python3 cli.py sync --platform linkedin --csv ~/Downloads/saved.csv` | Supply your CSV. |

To cap one run, add `--limit N` after `sync`, for example `python3 cli.py sync --limit 5`. It takes at most N saved posts not stored yet (including earlier failed reads); run it again for the next batch. A capped run does not move the incremental stop point. There is no limit by default. You still confirm the saved page in the browser, and the batch is sent to the models.

    python3 -m pip install playwright
    python3 -m playwright install chromium

On Threads, --account defaults to local. A label selects a browser profile and checkpoint; all labels in the workspace share preferences and review. Use python3 cli.py sync --full to rescan older visible bookmarks.

### 4. Review, revise and publish

Open review/Evidence/開始驗收.md in the workspace. Substitute item numbers from that page.

| Full command | When to use it |
|---|---|
| `python3 cli.py review` | Inspect current preview and confirm pending items interactively; no inference |
| `python3 cli.py review --restart` | Reset confirmation for every collection source; keep assignments and calibration samples |
| `python3 cli.py decide 3 --intent 靈感 --rule "展示介面歸為靈感"` | Correct one assignment and save an optional reusable rule |
| `python3 cli.py feedback 3 "請補上來源連結"` | Request one revision; keep the instruction until publication succeeds |
| `python3 cli.py feedback 3 "量測結果請附條件" --persistent` | Keep this instruction for future rewrites of this topic |
| `python3 cli.py revise` | Regenerate changed topics and grade them |
| `python3 cli.py revise --failed` | Also send failed grades back to the writer |
| `python3 cli.py revise --allow-redraft` | Regenerate many existing drafts without asking. Without this flag, more than five existing drafts to regenerate (for example after a model or instruction change) asks first in a terminal and stops elsewhere. `sync` accepts the same flag. |
| `python3 cli.py approve` | Publish reviewed, passing notes to the configured vault |
| `python3 cli.py approve --vault ~/Documents/MyVault` | Choose and remember the publication destination |
| `python3 cli.py metrics` | Compare reviewed classifications |
| `python3 cli.py usage` | Rank stages by known tokens over the last 7 days |
| `python3 cli.py usage --days 30` | Extend the rolling UTC window to 30 days |
| `python3 cli.py usage --stage grade` | Compare requested grading models and efforts, token averages and local hits |
| `python3 cli.py usage --stage grade --days 30 --details` | Inspect each grading attempt and cache hit in that window |
| `python3 cli.py usage --last-run` | Inspect the latest sync, calibration or revision, including partial runs, reused previews, rewrite reasons and later approval of the exact draft. |
| `python3 cli.py usage --last-run --stage grade --details` | Trace grading calls to the draft version, instruction file and SHA-256, elapsed seconds and input character counts. |

Coverage counts remote attempts reporting input or output tokens. Known tokens sum the available input and output counts. Partial receipts contribute only their known fields. Each average uses calls reporting that field. Provider cached input and reasoning are shown separately. Local hit rate counts hits out of recorded lookups, excluding whole-preview reuse. The Obsidian usage note retains the full recorded history.


Read-only usage queries keep the same last run until another workflow starts. Run IDs cover new activity. Shared classification batches have their own row. A local hit avoids a model call, while reusing a whole preview skips the lookup. Large source-material character counts suggest reviewing duplicated sources. Repeated calls on the same input suggest checking retries. Character counts measure text fields before serialization.

#### Compare two routes on fixed examples

| Full command | When to use it |
|---|---|
| `python3 -m scripts.evaluation.compare report evals/usage/grader.json` | Inspect the saved synthetic grader comparison offline. |
| `python3 -m scripts.evaluation.compare run grade --baseline codex gpt-6.2-astra low --candidate codex gpt-6.2-astra medium --output grade-test.json` | Live test of both efforts on the same original and deliberately altered draft (four calls). |
| `python3 -m scripts.evaluation.compare run learn --baseline codex gpt-6.2-sol low --candidate codex gpt-6.2-sol medium --output writer-test.json` | Compare writers on one source with the same grader (normally four calls). |

Run from the repo root. Live experiments consume provider tokens and require a new output filename. For a skill edit, use identical routes and add `--candidate-rules PATH`. Writers default to one attempt, with up to three optional `--max-rewrites` after failed grades. The local inference cache is bypassed. For human review, the writer receipt contains the synthetic drafts. Supply a JSON map of draft digest to approval boolean using `report writer-test.json --accepted PATH`. For graders, supply human error flags for `original` and `changed-badge` using `report grade-test.json --labels PATH`. Both reports work offline.

## System architecture

![SavePostWiki data flow from source capture through SQLite, model-assisted editing, human review and Obsidian publication](docs/architecture.svg)

Python runs the workflow on one machine. It owns collection, database transactions, model dispatch, Markdown rendering and publication. SQLite persists the workspace between CLI invocations. AI skills are versioned Markdown instructions that Python reads at inference time. The configured model CLI receives the instructions and a JSON payload, then returns structured items for Python to validate.

### Trace one saved thread

1. **Capture.** During sync, `python3 cli.py --workspace ~/.save-post-wiki sync --platform threads` opens the saved feed through Playwright using an account-specific persistent browser profile. For a new post it reads the permalink and keeps the root, the same-author replies from the top down to the first reply by someone else, and pinned same-author replies. A numbered root supplies the expected positions, and scanning continues while any are missing. Missing positions flag the source for retry. Unnumbered threads carry a visible-coverage limit.
2. **Persist.** Python identifies the source by platform, account and post identity. An unchanged record produces no new revision. A changed record gets a content-hashed snapshot and loses its confirmation. The next incremental scan uses up to ten head IDs per platform and account. Early stopping requires the previous head set, outstanding partial sources and enough consecutive known items. Raw rows already committed survive an interrupted scan.
3. **Choose a home.** For each pending source, Python ranks existing classifications by overlapping two-character sequences in the text and topic/index labels. The classifier sees up to five candidates, reusable rules and up to twenty confirmed examples. It returns intent, topic, index, section anchor and supporting text. Python checks source IDs, the quoted evidence and the anchor before saving the decision. Calibration updates examples and preferences in SQLite. It requires no model training job.
4. **Write and evaluate.** Python groups records by topic, then by section anchor. For example, two distinct creative prompts can occupy separate sections of one note, while duplicate materials can share an anchor. A writer handles each intent, synthesis produces one recommendation across the sections, and Python renders the Markdown. A separate grader receives the rendered draft **and its source materials**. Up to two topics run concurrently, each with its own SQLite connection.
5. **Review and publish.** Inspect the private dashboard, use `decide` to confirm or correct a classification, and use `feedback` followed by `revise` for editorial changes. `revise --failed` supplies the failing grade to the writer. Approval checks item confirmations, the preview fingerprint, pending feedback and every topic grade. It publishes real sources under `收藏知識庫/`. A conflicting manual edit causes the proposed version to be written to the private `conflicts/` directory. Files are replaced atomically one at a time. Publication across multiple files and SQLite is not a single transaction.

### Repository map

| Location | Responsibility |
|---|---|
| [cli.py](cli.py) | Parse commands, lock the workspace, orchestrate calibration, sync, review and approval |
| [scripts/collection](scripts/collection) | Read CSV rows, scan Threads pages and permalink replies, paginate the X bookmarks API |
| [scripts/storage/library.py](scripts/storage/library.py) | Manage SQLite, source revisions, classification validation, decisions and model-result caching |
| [scripts/models](scripts/models) | Launch Codex, agy or Claude as a subprocess, parse responses and record available usage receipts |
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

## Customize and verify

Copy [routes.json](routes.json) into a workspace to override model assignments. Each role maps to a three-element array in the order CLI, model identifier and reasoning effort. For example, the grade route selects Codex, GPT-6.2-Astra and medium effort. Inspect the usage report to distinguish the requested route from fields actually returned by the service. Read the [classification skill](skills/classify-saved-post/SKILL.md), [writing skill](skills/write-topic-note/SKILL.md), and [grading rubric](evals/rubric.md) to change editorial behavior. Dated reference facts in [references.json](references.json) support only the stated claims. Missing evidence stays visible to the reader.

    python3 -m unittest discover -s tests
    python3 -m scripts.evaluation.eval_pairs

The first command runs offline tests; install Playwright and Chromium to include the browser fixture. The second invokes a live model on synthetic material. See [architecture and verification](Engineering.md).
