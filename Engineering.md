# SavePostWiki engineering

How SavePostWiki turns a saved post into a published note, where each decision lives in the code, and how to change it safely. For installation and everyday use, see the [README](README.md).

## At a glance

- **One local process.** `cli.py` runs every command in a single Python process. A non-blocking file lock (`workspace.lock`) serializes commands against one workspace.
- **SQLite is the source of truth.** Each workspace has one `library.sqlite` holding sources, revisions, decisions, settings, the model cache and an audit log. Markdown in the review folder and the vault is a generated view.
- **Models are stateless subprocesses.** Each AI stage sends a versioned Markdown instruction file plus a JSON payload to a model CLI (`claude`, `codex` or `agy`) in an empty temporary directory, with tools disabled, and expects `{"items": [...]}` back.
- **Python owns every decision boundary.** It checks IDs, quoted evidence, section anchors, output shapes and grade thresholds before anything is stored or published. Models propose; Python accepts or rejects.
- **People gate publication.** Every source with text must be confirmed and every topic must pass grading before `publish` writes to the vault.

![SavePostWiki data flow from source capture through SQLite, model-assisted editing, human review and Obsidian publication](docs/architecture.svg)

## Terms

User-facing text uses one word per concept. Use these in messages, menus, review pages and READMEs; code keeps its identifiers.

| Concept | Code | 中文 | English |
|---|---|---|---|
| One saved item | `source` | 貼文（count with 則） | post |
| What `sync` collects | collection | 收藏 | saved posts |
| Calibration input | training source | 校準樣本 | calibration example |
| Why it was saved | `intent` | 用途 | purpose |
| Name of a topic's note | `topic` | 筆記標題 (標題) | note title |
| A post's part of a note | `anchor`, section | 段落 | section |
| Explanation of a decision | `reason` | 歸類理由 | reason |
| Quoted support | `evidence` | 引用原文 | quoted evidence |
| Generated note before publishing | preview, draft | 草稿 | draft |
| `review/Evidence/開始驗收.md` (`Review dashboard.md` in English) | review dashboard | 驗收頁 | review dashboard |
| Reader checks a decision | `confirmed` | 確認 | confirm |
| `publish` | publication | 發布 | publish |
| Reader request for a rewrite | feedback | 改稿意見 | feedback |
| `claude`, `codex`, `agy` | provider | 命令列工具 | CLI |

The interface and the notes share the workspace language, saved by `spw setup --language en` or `zh-TW`. `startup_language()` in `cli.py` reads it before the parser is built, so `-h` and argument errors follow it too. Messages are written in Chinese in the code and passed to `tr()` in `scripts/i18n.py`; `scripts/locales/en.py` holds the English for each. Tables defined at import time use `Labels`, which translates on each read, and argument placeholders use `metavar()`. Stored values, such as the four intents, stay in Chinese in SQLite and model payloads and are translated only for display; `--intent` accepts either language. After adding a message, add its English version: `tests/test_language.py` lists any that are missing or unused.

Messages name commands in full, as `spw rewrite`. The daily commands are `sync`, `confirm`, `rewrite` and `publish`.

## Repository map

| Path | Responsibility |
|---|---|
| [cli.py](cli.py) | Parse commands, resolve and lock the workspace, run calibrate, sync, confirm, rewrite and publish |
| [scripts/collection](scripts/collection) | Read CSV rows, scan Threads pages and permalink replies with Playwright, page through the X bookmarks API |
| [scripts/storage/library.py](scripts/storage/library.py) | SQLite schema, source revisions, classification and its validation, decisions, the inference cache |
| [scripts/models](scripts/models) | Provider subprocesses (`providers.py`), receipts and usage (`telemetry.py`, `usage.py`), run attribution (`runs.py`), the `models` command and route verification (`commands.py`, `setup.py`, `verify_report.py`), terminal menus (`menu.py`) |
| [scripts/ui.py](scripts/ui.py), [scripts/progress.py](scripts/progress.py), [scripts/screens.py](scripts/screens.py), [scripts/cli_help.py](scripts/cli_help.py) | Shared terminal presentation: colors (off without a terminal or with `NO_COLOR`), boxes, `?` prompts that say what Enter does, `下一步` (Next) lines, and the live area where each running model request keeps one row while finished lines print above it; step headings and result lines; the bare `spw` overview and the summary box that ends sync and rewrite. Menus, review boxes and route verification use the same helpers. `cli_help.Parser` renders every `-h` with aligned option descriptions and runnable examples (the tests parse each one), and turns argparse errors into a sentence plus the help to read |
| [scripts/i18n.py](scripts/i18n.py), [scripts/locales](scripts/locales) | Interface language and the English messages |
| [scripts/notes](scripts/notes) | Group sources into topics, attach reference evidence, write and grade drafts, render notes and review pages, guided review |
| [skills](skills), [evals/rubric.md](evals/rubric.md) | Instructions for classification, writing (plus one file per intent), synthesis and grading |
| [presets.json](presets.json) | The ready-made model combinations; the one marked `default` serves workspaces that chose none |
| [references.json](references.json) | Dated technical findings that writers and graders may cite |
| [evals](evals), [scripts/evaluation](scripts/evaluation) | Synthetic fixtures, the route verification example and live comparison experiments |
| [tests](tests) | Offline regression suite, including a Playwright browser fixture |

## From saved post to published note

The walkthrough follows one illustrative Threads post, `threads:demo:panel1`: an agent dashboard whose author adds the reply "Our agents send progress updates through ntfy."

### 1. Capture

`spw sync` calls `threads_pages()` (`scripts/collection/sources.py`), which drives a persistent Chromium profile under the workspace (`browser-<hash>/`, one per account label). It reads outer post cards from the saved feed and extracts ID, author, URL, visible text and date. For a new post it opens the permalink; `read_detail()` and `conversation()` (`scripts/collection/thread_detail.py`) keep the root, same-author replies from the top down to the first reply by someone else, pinned same-author replies, and later same-author parts of the root's numbered thread ("3/5" when the root is "1/5").

A numbered root ("1/5") defines the expected positions, and scanning continues while any are missing. A missing position marks the source `retry_detail` for the next sync. An unnumbered thread ends after repeated stable observations at the bottom, so its completeness cannot be proven; the note shows a visible-coverage label instead.

X uses the bookmarks API with `X_USER_TOKEN`; CSV import (`read_csv()`) accepts English or Chinese headers and requires only an `http(s)` URL.

### 2. Persist

`Library.add()` stores each source as one JSON object keyed by platform, account and post ID. An identical object is skipped. A changed object gets a new `revision(id, hash, data)` snapshot, resets confirmation and clears the decision unless the audit shows a manual one.

Incremental sync stops early only when it has seen the previous head IDs, all outstanding retry IDs and a long enough run of known posts. A completed scan saves up to ten head IDs in `settings[checkpoint:<platform>:<account>]`. Sources committed before an interruption survive. `--full` rescans older visible bookmarks and reopens their details; an ordinary incremental pass does not revisit a complete thread, so it can miss a reply added later.

### 3. Classify

`Library.classify()` takes sources with text and no current decision. The request lists every existing section once (topic, anchor and intent), so the classifier can reuse any topic and attach a duplicate to its section. It also carries explicit reusable rules (`confirm --rule`) and up to 20 confirmed examples (first 240 characters each).

The classifier returns, per source: intent (學習, 靈感, 工具 or 資源), topic, reason, verbatim evidence and a section anchor. Python rejects the batch unless every input ID appears once, the intent is allowed, the evidence is a contiguous substring of the source and the anchor resolves to a self-anchored section in the same topic. A topic title is also the note's file name (`clean_name()`: characters that Obsidian or the file system reject become spaces, cut to 240 bytes). A title whose file name matches an existing title, ignoring case, joins that topic, both from the classifier and from `decide()`, so one file is one note and names carry no suffix. Accepted decisions are stored in `source.decision`; the first one is also kept in `source.initial`.

`spw metrics` measures whether calibration helps; it is hidden from help. After `spw metrics on` (setting `measure_baseline`), each classification with personal preferences sends a second request without rules and examples and stores it as a `baseline` audit row; it is off by default because it doubles classification requests. `spw metrics` then counts, over confirmed sources with a baseline, how often the default and the personalized decision match the confirmed intent and title. `spw metrics off` stops the extra request and keeps recorded results.

In the example, the panel becomes **靈感 / Agent monitoring**, anchored at its own ID, with the ntfy sentence as evidence. The quote proves the author mentioned the updates; it proves nothing about how they are stored.

### 4. Write, synthesize and grade

`make_preview()` (`scripts/notes/writing.py`) groups decisions by exact topic string, then by anchor. `groups()` calls `attach()` (`scripts/notes/evidence.py`) to add matching dated findings from `references.json`: "ntfy" adds what the ntfy transport documents, while the reply remains the only evidence about this dashboard.

The selected topics go through four steps one stage at a time: every topic is written before any is synthesized, and every draft is rendered before grading starts, so the terminal shows one heading per stage (`DRAFT_WORKERS` topics run in parallel within a stage, each worker on its own SQLite connection). A failed request sets its topic aside and the others continue. `preview.incomplete` records the reason, the topic keeps its earlier draft and signature so the next run selects it again, and the command ends with an error after saving the finished notes. A failure that would affect every topic (`BLOCKING` in `scripts/models/errors.py`: a missing CLI, sign-in, access, model ID, effort or quota) starts no further topics. A draft that fails grading prints the rules it missed (`failed_checks()` in `scripts/storage/library.py`, from the same thresholds as `passed()`) and the grader's `issue`.

1. **Write.** `draft_sections()` sends every section of the topic in one `write` request. The instructions are `skills/write-topic-note/SKILL.md` plus the guidance file for each intent present (`skills/write-topic-note/intents/*.md`). Reader feedback and, in `rewrite`, the failed grade of a topic that did not pass travel in the same request, together with the sections they refer to; `sync` does not rewrite failed topics on its own. `validate_sections()` requires each anchor exactly once with a heading, summary, feedback, points, tools and tags.
2. **Synthesize.** One `synthesize` request turns the sections into the topic's opening recommendation and display title. It receives the same feedback and the previous opening, so it can correct its own statements. `check_synthesis()` requires exactly one item with a nonempty overview.
3. **Render.** `render()` writes the Markdown in Python: front matter, overview, sections, source links, coverage and dates.
4. **Grade.** One `grade` request receives the rendered draft and its source materials, scored with [evals/rubric.md](evals/rubric.md). `check_grade()` requires the same topic, five integer scores within the rubric maxima, a boolean `fatal`, an issue and a list of quotes. `check_quotes()` (`scripts/notes/evidence.py`) then looks up each quote in the source, reference or draft it cites. A quote that cannot be found is marked in the terminal and on the dashboard and is not passed to the writing stages; the scores stay as given. A quote that is found shows the words exist, not that the finding is right.

| Rubric dimension | Maximum | Pass requires |
|---|---|---|
| Fidelity to the source | 35 | at least 32 |
| Technical detail | 25 | at least 20 |
| AI verification | 20 | |
| Synthesis and grouping | 15 | |
| Clarity and properties | 5 | |
| Total | 100 | at least 85, and `fatal` is false |

`passed()` in `scripts/storage/library.py` enforces these thresholds. The grader is not told them, so it cannot aim a score at the line. When a rewrite fails but the current version passed, `make_preview()` keeps the current one, provided the posts, language and grader are unchanged, since other grades are not comparable. The rejected draft goes to `rejected-drafts/`. If a reader comment caused the rewrite, `preview.held` keeps the rejected version and its grade: the topic is not published, and the next `rewrite` corrects that version. `export_preview()` writes the drafts and `review/Evidence/開始驗收.md` to the workspace; review files that are no longer produced and were not edited move to `review-history/`.

### 5. Confirm, rewrite and publish

`confirm` shows each source with its decision and never calls a model. `confirm N` confirms post N from the dashboard's 貼文 table without the menu; with `--topic`, `--intent`, `--anchor` or `--rule` it calls `Library.decide()` to change the decision, confirm it and optionally save a rule. `rewrite` stores reader comments per note (`scripts/notes/rewrite.py`), either picked from a menu in a terminal or given as `rewrite N "comment"` with the number from the dashboard's 筆記 table, which follows `groups(lib, examples=False)` order. A comment is one-time until the next successful publication, or kept with `--keep`; storing one sets `draft_pending`. The command then runs `make_preview(repair=True)`, which redrafts commented, changed and failed topics. These change the inputs of later requests; model weights never change.

`publish` requires no pending feedback, at least one classified real source and a preview fingerprint matching the current sources and decisions. `publishable()` then publishes each topic that has a passing grade and every source with text confirmed, and prints each other topic with the command that unblocks it. A topic that is not ready keeps its previously published file and hash. Notes are rendered into `<vault>/收藏知識庫/`. If a destination file differs from both the new version and the last published hash, the new version goes to the workspace `conflicts/` folder and publication stops. Published notes that are no longer produced and were not edited move to `publication-history/`. Each file is replaced atomically and SQLite records the published hashes afterwards.

## Model layer

### Stages and contracts

| Stage | Instructions | Default route (Free Beta) | Python accepts |
|---|---|---|---|
| `classify` | [classify-saved-post/SKILL.md](skills/classify-saved-post/SKILL.md) | codex · gpt-6-luna · medium | One decision per source with valid intent, contiguous evidence and a resolvable anchor |
| `write` | [write-topic-note/SKILL.md](skills/write-topic-note/SKILL.md) + [intents/](skills/write-topic-note/intents) | agy · gemini-helium-medium · default | One section per anchor with heading, summary, feedback, points, tools and tags |
| `synthesize` | [write-topic-note/synthesis.md](skills/write-topic-note/synthesis.md) | agy · gemini-helium-high · default | One overview for the topic |
| `grade` | [evals/rubric.md](evals/rubric.md) | claude · claude-sonnet-5-5 · medium | Five integer scores within their maxima, a boolean `fatal`, an issue and a list of source and quote pairs |

`stage_instructions(role, payload)` in `scripts/models/providers.py` is the only place instruction text is assembled. Each instruction file starts with a `> **Pipeline:**` line naming the stage that reads it and the function that validates its output; that line is removed before sending, so it never changes prompts, cache keys or draft signatures. For `write` it appends the intent files for the intents in the payload, or all four when there is no payload (used for draft signatures).

### Providers

`generate()` runs one CLI per request in an empty temporary directory, with a 420-second timeout:

| CLI | Invocation | Prompt | Effort |
|---|---|---|---|
| `codex` | `codex exec --json --ephemeral --ignore-user-config -s read-only` | stdin; the answer is read from `-o` | `-c model_reasoning_effort=…` |
| `claude` | `claude -p --output-format json --tools '' --safe-mode --strict-mcp-config --no-session-persistence` | stdin | `--effort …` |
| `agy` | `agy --sandbox --mode plan --disable-slash-commands -p … --output-format json` | argument | `--effort …` |

`default` effort passes no flag. Known error text (sign-in, model access, unsupported effort, quota, network) is mapped to a short actionable message. `parse_receipt()` (`scripts/models/telemetry.py`) records the request ID, reported model and token usage when the provider returns them; Codex and agy do not report the model actually used.

### Cache

`Library.infer()` keys each request by a SHA-256 digest of role, route, instruction text and payload. A cached answer is re-validated before reuse and dropped if it fails; a new answer is validated before it is cached, so an invalid reply is never stored. Every call, hit or miss, is logged as an `audit.model_call` row with the run ID, references and available usage.

### Routes and verification

Routes come from the workspace's `routes.json`, written whenever a choice passes verification, or else from the combination marked `default` in `presets.json` (`default_routes()` in `scripts/models/presets.py`). Each stage maps to `[cli, model, effort]`. A saved choice stores concrete model IDs, so updating a combination does not change workspaces that already chose it. `describe()` labels the current routes as a combination or 已自訂 (customized) in the `models` menu. `load_routes()` rejects a `routes.json` whose stages differ from the current four and says how to recover.

`spw models …` (`scripts/models/commands.py`) translates into `configure()` in `scripts/models/setup.py`. Every change is verified before saving: `verify()` sends the stage's real instructions with the synthetic [evals/setup-v1.json](evals/setup-v1.json) payload, checks the stage contract and, where reported, the model name, then writes a `route_verification` audit row with the input digest, CLI version, usage and elapsed time. `verify_report.py` prints one line per stage and a fix for each failure. Routes are written only when every selected stage passes. Independently of verification, `calibrate` (classify) and `sync`/`rewrite` (all stages) call `require_clis()` in `scripts/models/presets.py` before any request, so a missing CLI stops the run with the combination, the CLI and its stages instead of failing after earlier stages have spent requests. A CLI that disappears later still maps to the same install hint in `generate()`. `Library.infer()` sends a request a second time when the fault often passes (`PASSING` in `scripts/models/errors.py`: an unreadable or invalid reply, a lost connection or an unexplained CLI exit), but not after a timeout. Every request that still fails becomes a `StageFailure` (`scripts/models/errors.py`): the stage label, the topic or post count, a reason and fix from the shared `explain()` table (also used by `verify_report.py`), and, when there is a reply, the path of a copy saved under `model-errors/` in the workspace. `cli.resumable()` adds how to continue: after `sync` or `rewrite`, `spw rewrite` drafts every remaining topic from the stored posts, reusing cached requests. `reply_items()` reads the `items` array, or a lone array under another key, since models sometimes echo the input key (`sections`) instead. Unexpected exceptions print a one-line message; `SPW_DEBUG=1` shows the traceback.

## Change detection and cost control

| Mechanism | Where | Effect |
|---|---|---|
| Per-topic signature | `make_preview()` | Digest of the topic's materials, the `write`, `synthesize` and `grade` routes with their full instruction text, the note language and persistent feedback. A topic is rewritten only when its signature changes or it has new one-time or failed-grade feedback. |
| Preview fingerprint | `fingerprint()` | Covers source objects and decisions. Confirming a decision alone refreshes the review page without rewriting a note. |
| Redraft confirmation | `confirm_redraft()` | More than five existing drafts to regenerate, not requested through feedback, asks first in a terminal and stops elsewhere unless `--allow-redraft` is given. A route or instruction change touches every topic's signature, so this is the usual trigger. |
| Inference cache | `Library.infer()` | Identical requests never call the provider twice. |

## Data model

| Table | Contents |
|---|---|
| `source` | Current source JSON, current and initial decision, confirmation flag |
| `revision` | Every distinct source object, keyed by source ID and content hash |
| `settings` | JSON values by key (below) |
| `cache` | Model answers keyed by request digest, with role, route and elapsed seconds |
| `audit` | Ordered events: decisions, syncs, baselines, model calls, route checks, run start and end, approvals |

| Settings key | Written by | Used for |
|---|---|---|
| `checkpoint:<platform>:<account>` | `sync()` | Incremental stop point |
| `rules` | `confirm --rule` | Future classification requests and the approval record |
| `writing_feedback`, `one_time_feedback` | `rewrite N "…"` | Writer requests and topic signatures |
| `draft_pending` | `rewrite N "…"`; cleared by `make_preview()` | Blocks approval until drafts are refreshed |
| `preview` | `make_preview()` | Sections, overviews, drafts, grades, signatures, fingerprint and rejected rewrites (`held`) |
| `review_files` | `export_preview()` | Hashes that detect manual edits to review files |
| `published:<destination>`, `vault` | `publish()` | Hashes that detect manual edits in the vault; remembered destination |
| `language` | `setup` | Note language sent as `output_language` |

The default workspace path is stored outside the workspace, in `$XDG_CONFIG_HOME/savepostwiki/workspace` (`~/.config/...` by default).

## Usage and run attribution

`sync`, `calibrate` and `rewrite` each open a run (`scripts/models/runs.py`) recorded as `run_start` and `run_end`, and every model call carries its run ID, the reason a topic was rewritten and the size of each prompt part.

| Command | Shows |
|---|---|
| `spw usage` | Known tokens by stage over the last 7 days (`--days N` to change) |
| `spw usage --stage grade [--details]` | Requested models and efforts for one stage, averages, cache hits and each call |
| `spw usage --last-run [--stage S --details]` | The latest sync, calibration or rewrite, including rewrite reasons and whether the draft was later approved |

Token totals sum the input and output counts that providers report; Claude's cached input is added to its input count. Missing counts stay unknown rather than zero. The same report is written to `review/Evidence/模型用量.md` (`Model usage.md` in English) in the workspace.

## Testing and evaluation

    python3 -m unittest discover -s tests

The suite runs offline with model calls mocked. `tests/test_docs.py` parses every `spw` example in the READMEs and this file with the real CLI parser, checks relative links, and requires a pipeline line in each instruction file. `tests/test_browser.py` needs Playwright and Chromium and skips otherwise. Coverage includes Threads card parsing and reply ordering, X pagination, source revisions and checkpoints, classification validation, the writing pipeline end to end, approval gates and conflict handling, usage reports, route verification output and the `models` command.

Live checks consume provider quota and are kept separate:

| Command | Purpose |
|---|---|
| `spw models test` | Can each stage's model answer the synthetic example in the right shape? |
| `python3 -m scripts.evaluation.eval_pairs` | Does the classifier group, separate and merge the synthetic pairs in [evals/pairs.json](evals/pairs.json) as expected? |
| `python3 -m scripts.evaluation.compare run grade --baseline codex gpt-6.2-astra low --candidate codex gpt-6.2-astra medium --output grade-test.json` | Do two grader routes, or `--candidate-rules PATH` for a rubric edit, catch the five planted errors in [evals/grader-cases.json](evals/grader-cases.json) without failing its two faithful notes? (14 calls; `--repeat N` sends every case N times to show how much scores vary) |
| `python3 -m scripts.evaluation.grader_agreement export labels.csv` | List your drafts without their grades, so you can judge them first. Fill in `acceptable` with y or n, then replace `export` with `report` to see where you and the grader differ. No model calls. |
| `python3 -m scripts.evaluation.compare run write --baseline … --candidate … --output writer-test.json` | Do two writer routes, or `--candidate-rules PATH` for an instruction edit, produce drafts that pass the same grader? |
| `python3 -m scripts.evaluation.compare report FILE [--labels PATH or --accepted PATH]` | Score a saved experiment offline against human labels |

Saved example receipts are in [evals/usage](evals/usage).

## Common changes

| To change | Edit | Then |
|---|---|---|
| How posts are sorted | [skills/classify-saved-post/SKILL.md](skills/classify-saved-post/SKILL.md) | `python3 -m scripts.evaluation.eval_pairs` |
| What a section records for one intent | the file in [skills/write-topic-note/intents](skills/write-topic-note/intents) | `compare run write --candidate-rules …`; existing drafts are rewritten on the next `spw rewrite` |
| The opening recommendation | [skills/write-topic-note/synthesis.md](skills/write-topic-note/synthesis.md) | Review a regenerated note |
| What passes grading | [evals/rubric.md](evals/rubric.md) and `passed()` | `compare run grade …` |
| Default models or combinations | [presets.json](presets.json) (exactly one `"default": true`) | `spw models test`; update the README tables |
| Add an intent | `INTENTS`, `HINTS`, `TEMPLATES` in [scripts/notes/intents.py](scripts/notes/intents.py), a new intent file, the classifier's intent list | Unit tests and a representative note |
| A user-facing command | `cli.py` or `scripts/models/commands.py` | Update the Quick start in both READMEs |

## Known limits

- Publication replaces files one at a time; vault files and SQLite are not updated in one transaction, so an interruption can leave some notes newer than the recorded hashes.
- An unnumbered Threads conversation has no provable end, and an incremental sync does not reopen a complete thread to look for later replies.
- Codex and agy do not report the model that answered, so a silent model substitution cannot be detected.
- Graders are models too: a passing grade means the draft met the rubric for that grader, not that it is correct. Claims are checked against the supplied sources and `references.json`, not looked up online.
- Each classification request lists every existing section, so it grows with the workspace. Narrow the list only after measuring how often the correct section stays in it.
- There is no browsing layer above topics. To group notes once a vault holds many of them, use a fixed vocabulary the reader defines (for example 8 to 15 categories): pass it to the classifier, validate the choice in `check_classification()`, and write it as a front-matter property in `render()` so Obsidian Bases or property search can group notes.
- Calibration uses at most ten personal examples per run; title and intent agreement in `spw metrics` describes your own confirmations, not general accuracy.
