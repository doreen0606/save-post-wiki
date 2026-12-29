# SavePostWiki

English · [繁體中文](README.zh-TW.md)

SavePostWiki turns the posts you saved on Threads, X or LinkedIn into a small set of Obsidian topic notes, in Traditional Chinese or English. Related posts share one note. Each note opens with a recommendation, then keeps one section per post with its source link, the useful details and what still needs checking. Nothing reaches your vault until you confirm it and run `spw publish`.

Everything runs on your computer. Your posts stay in a local workspace. Only the material being sorted, written or graded is sent to the AI command-line tool you choose: Claude Code, Codex or Antigravity.

## How it works

Four commands take a saved post to a published note:

```text
  spw sync              spw confirm           spw rewrite           spw publish
+-----------------+   +-----------------+   +-----------------+   +-----------------+
| collect posts   |   | check each      |   | redo notes you  |   | copy ready      |
| sort by topic   |   | post's purpose  |   | commented on or |   | notes to your   |
| write and grade |-->| and note title  |-->| that failed     |-->| Obsidian vault  |
| draft notes     |   |                 |   | grading         |   |                 |
+-----------------+   +-----------------+   +-----------------+   +-----------------+
  uses AI models        no AI requests        uses AI models        no AI requests
```

- **`spw sync`** collects your saved posts (Threads and X from your account, LinkedIn or anything else from a CSV file), sorts each by purpose and note title, writes one draft note per topic and grades it against the original posts. The purposes are Learning (a method or viewpoint), Inspiration (a creative reference or experience), Tool (something to try) and Resource (a list or course for later).
- **`spw confirm`** shows each post with the AI's decision so you can confirm or correct it.
- **`spw rewrite`** rewrites the notes you commented on, plus any whose posts changed or that failed grading.
- **`spw publish`** copies the notes that passed grading and whose posts you all confirmed to your vault.

Confirm and rewrite as often as you like before publishing; nothing reaches your vault until `spw publish`.

## Before you start

- macOS or Linux with Python 3.10 or later
- [uv](https://docs.astral.sh/uv/), to install the `spw` command
- At least one AI command-line tool, installed and signed in: Claude Code (`claude`), Codex (`codex`) or Antigravity (`agy`)
- An Obsidian vault, or any folder for the finished notes

Menus, messages, help and notes are in Traditional Chinese or English, whichever you choose in `spw setup`. Until then the interface is in Chinese. This guide shows the English interface.

## Quick start

### 1. Install

    git clone https://github.com/doreen0606/save-post-wiki.git
    cd save-post-wiki
    uv tool install -e . --with-executables-from playwright
    playwright install chromium

The last line downloads the browser used to read Threads; run it again after reinstalling or upgrading `spw`, because each Playwright version needs its own browser build. Keep the folder after installing: `spw` reads its instructions from it. Without uv, install Playwright with `python3 -m pip install playwright`, then type `python3 cli.py` instead of `spw` from this folder.

Run `spw` on its own at any time to see where your workspace stands, the next command and every command:

```text
SavePostWiki  Turn saved posts into Obsidian topic notes

┌─ Status ────────────────────────────────────┐
│ Workspace    ~/.save-post-wiki              │
│ Saved posts  15, 12 to confirm              │
│ Drafts       12, 10 passed grading          │
│ Vault        ~/Documents/MyVault            │
└─────────────────────────────────────────────┘

Next  spw confirm  Confirm each post's classification

Commands
  Start  setup      Set the default workspace, vault and language
         models     Choose or test the model for each stage (opens a menu without an action)
         calibrate  Teach it your preferences with a few saved posts
  Daily  sync       Collect saved posts and write drafts
         …
```

### 2. Set up

    spw setup

Choose the language with ↑↓ first; the interface switches to it at once, and notes are written in it. Then answer two questions: where to keep the workspace, and the vault folder. Each says what pressing Enter does: use `~/.save-post-wiki`, and keep the vault you set before (or skip it for now). A box then shows what was saved. A new workspace then offers a [model combination](#choose-models). **Verify and save** sends one short test request per stage and saves the combination only if every stage answers. **Keep the current settings** skips the check and keeps the default, Free Beta.

```text
? 語言 / Language: English (en)
SavePostWiki setup  Two more questions; run spw setup again to change the answers

? Workspace: folder for saved posts, classifications and drafts
  Press Enter to use: ~/.save-post-wiki
  ›
? Obsidian vault: folder to publish notes to
  Press Enter to skip for now and give it later with spw publish --vault <path>
  › ~/Documents/MyVault

┌─ Setup complete ────────────────────────────┐
│ Workspace  ~/.save-post-wiki                │
│ Vault      ~/Documents/MyVault              │
│ Language   English (en)                     │
└─────────────────────────────────────────────┘
? Choose a model combination (↑↓ move, Enter select, q back)
  Claude
  Codex
❯ Free Beta (default)
```

To set up without questions, give the answers as options: `spw setup --workspace ~/spw --vault ~/Documents/MyVault --language en`. A new workspace then uses Free Beta, and setup prints the CLIs it needs, marking any that are missing. Without `--language`, setup keeps the workspace's language, or uses `zh-TW` in a new one.

### 3. Teach your preferences (optional)

    spw calibrate

Shows up to ten of your saved Threads posts with the purpose, note title and reason the AI suggests. Use ↑↓ and Enter to read each one, then choose **Confirm** or **Edit**. Your answers guide later sorting and are never published. Run it again any time to add examples. `spw confirm` uses the same screen:

```text
━━ Saved post ━━ https://www.threads.com/@dev/post/…
Our team changed how we review code: PRs stay under 300 lines, and
the author explains the risk in three sentences first.

┌─ AI decision ───────────────────────────────┐
│ Note title       Code review workflow       │
│ Purpose          Learning                   │
│ Reason           The author shares a        │
│                  concrete review practice   │
│                  and its results.           │
│ Quoted evidence  PRs stay under 300 lines   │
│ Status           To confirm                 │
└─────────────────────────────────────────────┘

? This post (↑↓ move, Enter select, q back)
❯ Confirm
  Edit
  Back to the list
```

### 4. Collect and draft

    spw sync

A Chromium window opens. Sign in to Threads there, then press Enter in the terminal; SavePostWiki opens your saved posts itself and keeps asking until you are signed in (type `q` to stop). SavePostWiki reads them, sorts them and writes a draft note per topic. Later runs read only posts saved since the last run. To try a small batch first, run `spw sync --limit 5`.

Each step has its own heading: collection, sorting and the three drafting stages. Collection lists each new post with its author and first words, so you can see how far it has read. Drafting then runs three stages, each with its own heading: Write, Synthesize and Grade. Each stage handles two topics at a time; every request in progress keeps one line at the bottom with its elapsed time, and each finished topic prints a line above them. A draft that fails grading lists the rules it missed and the grader's explanation; only drafts graded in this run are listed. A box at the end shows the new posts, how many drafts passed grading, how many posts wait for confirmation and where the dashboard is, followed by the next command. If a request for one topic fails, that topic shows `failed; the other topics continue` and the rest are still finished and saved; the box counts it as unfinished, and the command ends with the reason and `spw rewrite` to continue. The whole run looks like this:

```text
━━ Collect saved posts · Threads ━━
    1  @dev            Our team changed how w…
    2  @cafe           Saw a hand-lettered me…
    3  @term           A terminal tool worth …
✓ 3 saved posts seen, 3 new or updated (reached the --limit)

━━ Classify · 3 posts ━━
✓ 3 posts sorted into 3 topics

━━ Write · 3 topics, 2 at a time ━━
✓ [1/3] Code review workflow  2 sections
✓ [2/3] Hand-drawn branding   1 section
✓ [3/3] Terminal tools        1 section

━━ Synthesize · 3 topics ━━
✓ [1/3] Code review workflow
✓ [2/3] Terminal tools
✓ [3/3] Hand-drawn branding

━━ Grade · 3 topics ━━
✓ [1/3] Code review workflow  90 points
! [2/3] Hand-drawn branding   84 points, failed
      Total 84, needs 85
      Fidelity 30/35, needs 32
      Grader's note: The second section presents "extend it to the brand" as an adopted practice; the post only suggests it.
⠼ Grade  "Terminal tools"  claude-opus-5-5  12s

┌─ Sync complete ─────────────────────────────┐
│ New posts   3 posts                         │
│ Drafts      2 passed grading, 1 failed (    │
│             Hand-drawn branding; use spw    │
│             rewrite)                        │
│ To confirm  3 posts                         │
│ Dashboard   ~/.save-post-wiki/review/Eviden │
│             ce/Review dashboard.md          │
└─────────────────────────────────────────────┘

Next  spw confirm  Confirm the classifications, then run spw publish
```

### 5. Confirm

    spw confirm

Lists every post with the AI's decision, without calling any model. Confirm or edit each one as in calibration; editing can also save a rule for future sorting. When a topic has several unconfirmed posts, **Confirm all N unconfirmed posts** confirms them together. The drafts and a dashboard are in the workspace at `review/Evidence/Review dashboard.md`; its Posts table numbers each post and its Notes table numbers each note. Below them, each post lists the quotes its grade relies on; **quote not found** marks one that is missing from the text it cites, so check that grade yourself.

To confirm or correct one post without the list, give its post number:

    spw confirm 3
    spw confirm 3 --intent inspiration --rule "Save interface demos as inspiration"

### 6. Rewrite (optional)

    spw rewrite

Choose a note from the list, type what to change and whether to keep the request for every future rewrite, then pick **Start rewriting**. The notes you commented on, plus any whose posts changed or that failed grading, are rewritten and graded again. Your comments, a failed note's grade and the previous version go to both writing stages, `write` and `synthesize`, so the opening is corrected too. If a new version fails grading but the current one passed, the current one stays and the new one goes to the workspace's `rejected-drafts` folder. This applies while the posts, note language and grading model are unchanged; otherwise the new version replaces the old one. If it came from your comment, the note waits to be published until `spw rewrite` produces a version that passes.

```text
? Choose a note to change, or start rewriting (↑↓ move, Enter select, q back)
  Start rewriting: notes that changed or failed grading
  1. Code review workflow | 90 points
❯ 2. Hand-drawn branding | 84 points, failed
  3. Terminal tools | 90 points
  Leave without rewriting
? What should change in "Hand-drawn branding"?
  Press Enter to cancel and return to the list
  › Extending it to the brand is only the author's idea; do not call it adopted
? How long to use this feedback: This rewrite only
```

Without the list, give the note number from the dashboard's Notes table; `--keep` applies the request to every future rewrite:

    spw rewrite 2 "Name the author of the benchmark"
    spw rewrite 2 "Cite authors by name" --keep

### 7. Publish

    spw publish

Writes each note that passed grading and whose posts you have all confirmed to the `收藏知識庫` ("saved posts wiki") folder in your vault, which has the same name in both languages, then lists the notes still waiting and what to run for each (`spw rewrite` for a failed grade, an unfinished topic or a rewrite from your comment that failed grading, `spw confirm` for unconfirmed posts). A note published earlier keeps its old version until its new draft is ready. If you edited a published note by hand, your version stays and the new proposal goes to the workspace's `conflicts` folder.

```text
┌─ Published ─────────────────────────────────┐
│ Published  2 notes                          │
│ Location   ~/Documents/MyVault/收藏知識庫   │
└─────────────────────────────────────────────┘
! Not published: Terminal tools (1 post not confirmed; run spw confirm)

Next  spw confirm  Confirm each post's classification
```

## Everyday commands

| Command | What it does |
|---|---|
| `spw` | List the commands and the next step for your workspace: setup, sync, confirm, rewrite or publish |
| `spw sync` | Collect new saved posts and update the drafts |
| `spw confirm` | Confirm or correct each post's purpose and note title; makes no AI requests |
| `spw confirm 3 --intent inspiration --rule "Save interface demos as inspiration"` | Correct post 3 and keep a rule for future sorting |
| `spw rewrite` | Rewrite the notes you comment on in the list, plus those that changed or failed grading |
| `spw rewrite 2 "..."` | Rewrite note 2 with this request; add `--keep` to use it in every future rewrite |
| `spw publish` | Publish confirmed notes that passed grading |
| `spw usage` | See which stages used the most tokens in the last 7 days |
| `spw models` | Choose the AI model for each stage |
| `spw setup --language en` | Switch the interface to English at once, and write later drafts in English; use `zh-TW` for Chinese |
| `spw --workspace ~/other sync` | Put `--workspace PATH` before a command to use another workspace once |

Run any command with `--help` to see all its options.

## Other platforms and CSV files

| Source | Command | You also need |
|---|---|---|
| Threads | `spw sync` | Chromium (installed above) |
| A second Threads account | `spw sync --account work` | Sign in to that account in the window that opens. `work` is any label you choose. |
| X | `spw sync --platform x --account USER_ID` | Your numeric X user ID and an `X_USER_TOKEN` environment variable with bookmark, post and user read access |
| LinkedIn or any list | `spw sync --platform linkedin --csv ~/Downloads/saved.csv` | A CSV file (below) |

`calibrate` accepts the same options. Keep the workspace, browser profile and token private.

A CSV needs only a source URL column. English or Chinese headers both work; other columns are ignored. To try the whole flow without your own posts, use the synthetic [evals/calibrate-threads-posts.csv](evals/calibrate-threads-posts.csv) in a separate workspace: `spw --workspace /tmp/spw-test calibrate --csv evals/calibrate-threads-posts.csv`.

| Column | English header | Chinese header | If missing |
|---|---|---|---|
| Source URL (`http` or `https`) | `url` | `原文連結` | That row is rejected |
| Post text | `text` | `收藏頁可見文字` | Marked as missing text |
| Author | `author` | `作者` | Empty |
| Posted at | `date` | `發文時間（台北）` | Empty |

## Choose models

The work is split into four stages, and each can use its own CLI, model and reasoning effort:

| Stage | Does |
|---|---|
| `classify` | Gives each post a purpose, a note title and a section |
| `write` | Writes each section of a note |
| `synthesize` | Writes the note's opening recommendation |
| `grade` | Scores the draft against the original posts; only passing notes can be published |

Pick a ready-made combination. A workspace uses Free Beta until you choose another; your choice is saved in that workspace.

| Combination | classify | write | synthesize | grade | Needs |
|---|---|---|---|---|---|
| Claude | claude-haiku-5-5 · default | claude-sonnet-5-6 · medium | claude-sonnet-5-6 · medium | claude-opus-5-6 · medium | `claude` |
| Codex | gpt-6-luna · medium | gpt-6.2-sol · medium | gpt-6.2-sol · medium | gpt-6.2-astra · medium | `codex`, with a plan that includes these models |
| Free Beta | codex gpt-6-luna · medium | agy gemini-helium-medium · default | agy gemini-helium-high · default | claude-sonnet-5-5 · medium | `codex`, `agy` and `claude` |

| Command | What it does |
|---|---|
| `spw models` | Choose from menus, stage by stage, or apply a combination. The title shows the combination in use, or Customized. Use ↑↓ and Enter; q or Esc goes back. |
| `spw models preset claude` | Switch every stage to a combination: `claude`, `codex` or `beta` |
| `spw models set grade claude claude-opus-5-6 medium` | Change one stage: stage, CLI, full model ID and effort (`default`, `low`, `medium`, `high`, `xhigh` or `max`) |
| `spw models test` | Check that the current models still answer, for example after signing in again. Name stages to check only those: `spw models test grade`. |

Every change is checked first: each stage receives one built-in example (not your posts), and the new models are saved only when every checked stage answers correctly. `models test` changes nothing. The result looks like this:

    [1/4] Classify    codex · gpt-6-luna · medium           ✓ 6s  14.1k → 70 tokens
    [2/4] Write       agy · gemini-helium-medium · default  ✓ 8s  12.9k → 860 tokens
    [3/4] Synthesize  agy · gemini-helium-high · default    ✓ 20s  12.5k → 1.8k tokens
    [4/4] Grade       claude · claude-sonnet-5-5 · medium   ✓ 9s  3.2k → 648 tokens · example draft 88/100

    All passed (4/4 in 43s). The new settings are saved and used from now on.

A pass means the model is reachable and answers in the expected format, not that its notes are better.

## When SavePostWiki asks you something

| You see | What it means and what to do |
|---|---|
| A stage marked `✗` with `→` and a command | That model did not answer correctly. The line names the reason; run the suggested command after fixing it. Your saved models are unchanged. |
| `N topics with drafts need rewriting and grading` | Changing the language, a model or the writing instructions rewrites existing drafts, which costs requests. Type `y` to continue. Scheduled runs and AI agents must add `--allow-redraft` to `sync` or `rewrite`. |
| `The current … cannot run because these CLIs are not installed: agy (…)` | `calibrate`, `sync` and `rewrite` check that every model CLI they use is installed before sending anything. Install and sign in to the named CLI, or run `spw models` to switch to models you can use. |
| `Another spw command is using this workspace` | Another `spw` command, perhaps in another terminal or a scheduled run, is using this workspace. Wait for it to finish and run the command again. |
| `The Chromium that this Playwright version needs is missing` | The browser for the installed Playwright is missing, usually after installing or upgrading `spw`. Run `playwright install chromium`, then `spw sync` again. |
| sync asks `y`, `c` or `q` | No preferences yet. `y` sorts with the defaults, `c` starts calibration, `q` quits. To skip the question, use `spw sync --skip-calibrate`. |
| `These notes were edited by hand in the vault and were not replaced` | A published note was edited by hand, so it was not replaced. The new version is in the workspace's `conflicts` folder. To publish it, copy it over the note in your vault and run `spw publish` again; turn any edits you want to keep into a request with `spw rewrite`, giving the note number and what to change. |
| `Write failed (topic "…")` or another stage name with `failed` | A model request failed during `sync`, `rewrite` or `calibrate`. An unusable reply or lost connection is tried once more first. The message gives the reason, what to change and where the model's raw reply was saved (`model-errors` in the workspace). The other topics are still finished and saved; only a problem that affects all of them, such as sign-in or quota, stops the rest. Collected posts are kept too: run `spw rewrite` to continue with the unfinished topics without collecting again; finished requests are reused, not sent again. |

To switch an existing workspace to English, run `spw setup --language en`. The interface changes at once and no model is called. Existing drafts then have to be rewritten in the new language before you can publish: run `spw rewrite`, which uses AI requests for every topic, and check the new drafts. Titles, reasons and grades that a model already wrote stay in their original language until then.

## For developers

[Engineering.md](Engineering.md) explains the architecture, data model, model contracts and tests. In short: one Python process owns collection, a SQLite workspace, model calls and Markdown rendering. Each AI stage is a versioned Markdown instruction file sent with a JSON payload to a model CLI running as a subprocess, and Python validates every answer before it is saved.

![SavePostWiki data flow from source capture through SQLite, model-assisted editing, human review and Obsidian publication](docs/architecture.svg)

    python3 -m unittest discover -s tests

## License

[MIT](LICENSE)
