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

- **`spw sync`** collects your saved posts (Threads and X from your account, LinkedIn or anything else from a CSV file), sorts each by purpose and note title, writes one draft note per topic and grades it against the original posts. The purposes are 學習 (learn: a method or viewpoint), 靈感 (inspiration: a creative reference or experience), 工具 (tool: something to try) or 資源 (resource: a list or course for later).
- **`spw confirm`** shows each post with the AI's decision so you can confirm or correct it.
- **`spw rewrite`** rewrites the notes you commented on, plus any whose posts changed or that failed grading.
- **`spw publish`** copies the notes that passed grading and whose posts you all confirmed to your vault.

Confirm and rewrite as often as you like before publishing; nothing reaches your vault until `spw publish`.

## Before you start

- macOS or Linux with Python 3.10 or later
- [uv](https://docs.astral.sh/uv/), to install the `spw` command
- At least one AI command-line tool, installed and signed in: Claude Code (`claude`), Codex (`codex`) or Antigravity (`agy`)
- An Obsidian vault, or any folder for the finished notes
- Menus and messages are in Traditional Chinese for now; notes can be written in English. This guide gives the Chinese labels with their meaning.

## Quick start

### 1. Install

    git clone https://github.com/doreen0606/save-post-wiki.git
    cd save-post-wiki
    uv tool install -e . --with-executables-from playwright
    playwright install chromium

The last line downloads the browser used to read Threads; run it again after reinstalling or upgrading `spw`, because each Playwright version needs its own browser build. Keep the folder after installing: `spw` reads its instructions from it. Without uv, install Playwright with `python3 -m pip install playwright`, then type `python3 cli.py` instead of `spw` from this folder.

Run `spw` on its own at any time to see where your workspace stands, the next command and every command:

```text
SavePostWiki  把收藏的貼文整理成 Obsidian 主題筆記

┌─ 目前狀態 ──────────────────────────────────┐
│ 工作區  ~/.save-post-wiki                   │
│ 收藏    15 則，12 則待確認                  │
│ 草稿    12 篇，10 篇通過評分                │
│ 筆記庫  ~/Documents/MyVault                 │
└─────────────────────────────────────────────┘

下一步  spw confirm  確認每則貼文的分類

指令
  開始  setup      設定預設工作區及發布目的地
        models     選擇或測試各階段使用的模型（不帶動作時開啟選單）
        calibrate  用幾則收藏教它你的分類偏好
  日常  sync       收集收藏並產生草稿
        …
```

### 2. Set up

    spw setup

Answer three questions: where to keep the workspace, the vault folder and the note language. Each question says what pressing Enter does: use `~/.save-post-wiki`, keep the vault you set before (or skip it for now), and the language is chosen with ↑↓. A box then shows what was saved. A new workspace then offers a [model combination](#choose-models). **驗證並儲存** (verify and save) sends one short test request per stage and saves the combination only if every stage answers. **沿用目前設定** (keep current) skips the check and keeps the default, Free Beta.

```text
SavePostWiki 設定  三個問題，之後可以再執行 spw setup 修改

? 工作區：收藏、分類和草稿存放的資料夾
  直接按 Enter 使用：~/.save-post-wiki
  ›
? Obsidian 筆記庫：發布筆記的資料夾
  直接按 Enter 先略過，發布時再用 spw publish --vault <路徑> 指定
  › ~/Documents/MyVault
? 筆記語言：繁體中文（zh-TW）

┌─ 設定完成 ──────────────────────────────────┐
│ 工作區    ~/.save-post-wiki                 │
│ 筆記庫    ~/Documents/MyVault               │
│ 筆記語言  繁體中文（zh-TW）                 │
└─────────────────────────────────────────────┘
? 選擇模型組合（↑↓ 移動，Enter 確認，q 返回）
  Claude
  Codex
❯ Free Beta（預設）
```

To set up without questions, give the answers as options: `spw setup --workspace ~/spw --vault ~/Documents/MyVault --language en`. A new workspace then uses Free Beta, and setup prints the CLIs it needs, marking any that are missing.

### 3. Teach your preferences (optional)

    spw calibrate

Shows up to ten of your saved Threads posts with the purpose, note title and reason the AI suggests. Use ↑↓ and Enter to read each one, then choose **確認** (confirm) or **修改** (edit). Your answers guide later sorting and are never published. Run it again any time to add examples. `spw confirm` uses the same screen:

```text
━━ 收藏的貼文 ━━ https://www.threads.com/@dev/post/…
我把團隊的 code review 流程改成：PR 控制在 300 行以內，作者
先寫三句話說明風險。

┌─ AI 判定 ───────────────────────────────────┐
│ 筆記標題  程式碼審查流程                    │
│ 用途      學習                              │
│ 歸類理由  作者分享具體的 code review 做法與 │
│           前後成效，可參考採用。            │
│ 引用原文  PR 控制在 300 行以內              │
│ 狀態      待確認                            │
└─────────────────────────────────────────────┘
? 下一步（↑↓ 移動，Enter 確認，q 返回）
❯ 確認
  修改
```

### 4. Collect and draft

    spw sync

A Chromium window opens. Sign in to Threads there, then press Enter in the terminal; SavePostWiki opens your saved posts itself and keeps asking until you are signed in (type `q` to stop). SavePostWiki reads them, sorts them and writes a draft note per topic. Later runs read only posts saved since the last run. To try a small batch first, run `spw sync --limit 5`.

Each step has its own heading: collection, sorting and the three drafting stages. Collection lists each new post with its author and first words, so you can see how far it has read. Drafting then runs three stages, each with its own heading: 寫筆記 (write), 主題整合 (synthesize) and 評分 (grade). Each stage handles two topics at a time; every request in progress keeps one line at the bottom with its elapsed time, and each finished topic prints a line above them. A draft that fails grading lists the rules it missed and the grader's explanation; only drafts graded in this run are listed. A box at the end shows the new posts, how many drafts passed grading, how many posts wait for confirmation and where the dashboard is, followed by the next command:

```text
━━ 收集收藏 · Threads ━━
    1  @dev            我把團隊的 code review …
    2  @cafe           今天在咖啡店看到菜單用…
    3  @term           推薦一個終端機工具：可…
✓ 看過 3 則收藏，新增或更新 3 則（達到 --limit 上限）

━━ 分類 · 3 則貼文 ━━
✓ 3 則貼文分進 3 個主題

━━ 寫筆記 · 3 個主題，一次處理 2 個 ━━
✓ [1/3] 程式碼審查流程  2 段
✓ [2/3] 品牌手寫風設計  1 段
✓ [3/3] 終端機工具      1 段

━━ 主題整合 · 3 個主題 ━━
✓ [1/3] 程式碼審查流程
✓ [2/3] 終端機工具
✓ [3/3] 品牌手寫風設計

━━ 評分 · 3 個主題 ━━
✓ [1/3] 程式碼審查流程  90 分
! [2/3] 品牌手寫風設計  84 分，未通過
      總分 84，需要 85
      忠實度 30/35，需要 32
      模型說明：第二段把「延伸到品牌視覺」寫成已採用的做法，原文只是作者的想法。
⠼ 評分  〈終端機工具〉  claude-opus-5-5  12s

┌─ 同步完成 ──────────────────────────────────┐
│ 新增收藏  3 則                              │
│ 草稿      2 篇通過評分，1 篇未通過（品牌手寫│
│           風設計，可用 spw rewrite 重寫）    │
│ 待確認    3 則貼文                          │
│ 驗收頁    ~/.save-post-wiki/review/Evidence/│
│           開始驗收.md                       │
└─────────────────────────────────────────────┘

下一步  spw confirm  確認分類，完成後執行 spw publish 發布
```

### 5. Confirm

    spw confirm

Lists every post with the AI's decision, without calling any model. Confirm or edit each one as in calibration; editing can also save a rule for future sorting. When a topic has several unconfirmed posts, **確認「主題」全部 N 則** (confirm all N) confirms them together. The drafts and a dashboard are in the workspace at `review/Evidence/開始驗收.md`; its 貼文 table numbers each post and its 筆記 table numbers each note.

To confirm or correct one post without the list, give its post number:

    spw confirm 3
    spw confirm 3 --intent 靈感 --rule "Save interface demos as inspiration"

### 6. Rewrite (optional)

    spw rewrite

Choose a note from the list, type what to change and whether to keep the request for every future rewrite, then pick **開始重寫** (start rewriting). The notes you commented on, plus any whose posts changed or that failed grading, are rewritten and graded again; a failed note's grade goes back to the writer.

```text
? 選擇要修改的筆記，或直接開始重寫（↑↓ 移動，Enter 確認，q 返回）
  開始重寫：有變動或未通過評分的筆記
  1. 程式碼審查流程｜90 分
❯ 2. 品牌手寫風設計｜84 分，未通過
  3. 終端機工具｜90 分
  離開，不重寫
? 「品牌手寫風設計」要怎麼改？
  直接按 Enter 取消，回到清單
  › 延伸到品牌視覺只是作者的想法，不要寫成已採用的做法
? 這則意見要用多久：只用在這次重寫
```

Without the list, give the note number from the dashboard's 筆記 table; `--keep` applies the request to every future rewrite:

    spw rewrite 2 "Name the author of the benchmark"
    spw rewrite 2 "Cite authors by name" --keep

### 7. Publish

    spw publish

Writes each note that passed grading and whose posts you have all confirmed to the `收藏知識庫` folder in your vault, then lists the notes still waiting and what to run for each (`spw rewrite` for a failed grade, `spw confirm` for unconfirmed posts). A note published earlier keeps its old version until its new draft is ready. If you edited a published note by hand, your version stays and the new proposal goes to the workspace's `conflicts` folder.

```text
┌─ 發布完成 ──────────────────────────────────┐
│ 已發布  2 篇筆記                            │
│ 位置    ~/Documents/MyVault/收藏知識庫      │
└─────────────────────────────────────────────┘
! 未發布：終端機工具（還有 1 則貼文未確認，執行 spw confirm）

下一步  spw confirm  確認每則貼文的分類
```

## Everyday commands

| Command | What it does |
|---|---|
| `spw` | List the commands and the next step for your workspace: setup, sync, confirm, rewrite or publish |
| `spw sync` | Collect new saved posts and update the drafts |
| `spw confirm` | Confirm or correct each post's purpose and note title; makes no AI requests |
| `spw confirm 3 --intent 靈感 --rule "Save interface demos as inspiration"` | Correct post 3 and keep a rule for future sorting |
| `spw rewrite` | Rewrite the notes you comment on in the list, plus those that changed or failed grading |
| `spw rewrite 2 "..."` | Rewrite note 2 with this request; add `--keep` to use it in every future rewrite |
| `spw publish` | Publish confirmed notes that passed grading |
| `spw usage` | See which stages used the most tokens in the last 7 days |
| `spw models` | Choose the AI model for each stage |
| `spw --workspace ~/other setup --language en` | Put `--workspace PATH` before a command to use another workspace once |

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
| `spw models` | Choose from menus, stage by stage, or apply a combination. The title shows the combination in use, or 已自訂 (customized). Use ↑↓ and Enter; q or Esc goes back. |
| `spw models preset claude` | Switch every stage to a combination: `claude`, `codex` or `beta` |
| `spw models set grade claude claude-opus-5-6 medium` | Change one stage: stage, CLI, full model ID and effort (`default`, `low`, `medium`, `high`, `xhigh` or `max`) |
| `spw models test` | Check that the current models still answer, for example after signing in again. Name stages to check only those: `spw models test grade`. |

Every change is checked first: each stage receives one built-in example (not your posts), and the new models are saved only when every checked stage answers correctly. `models test` changes nothing. The result looks like this:

    [1/4] 分類      codex · gpt-6-luna · medium           ✓ 6s  14.1k → 70 tokens
    [2/4] 寫筆記    agy · gemini-helium-medium · default  ✓ 8s  12.9k → 860 tokens
    [3/4] 主題整合  agy · gemini-helium-high · default    ✓ 20s  12.5k → 1.8k tokens
    [4/4] 評分      claude · claude-sonnet-5-5 · medium   ✓ 9s  3.2k → 648 tokens · 範例草稿 88/100

    全部通過（4/4，共 43 秒）。已儲存新設定，之後的指令都會使用。

A pass means the model is reachable and answers in the expected format, not that its notes are better.

## When SavePostWiki asks you something

| You see | What it means and what to do |
|---|---|
| A stage marked `✗` with `→` and a command | That model did not answer correctly. The line names the reason; run the suggested command after fixing it. Your saved models are unchanged. |
| `N 個已有草稿的主題需要重新產生與評分` | Changing a model or the writing instructions rewrites existing drafts, which costs requests. Type `y` to continue. Scheduled runs and AI agents must add `--allow-redraft` to `sync` or `rewrite`. |
| `目前的 … 需要 agy（…），但尚未安裝` | `calibrate`, `sync` and `rewrite` check that every model CLI they use is installed before sending anything. Install and sign in to the named CLI, or run `spw models` to switch to models you can use. |
| `這個工作區正在被另一個 spw 指令使用` | Another `spw` command, perhaps in another terminal or a scheduled run, is using this workspace. Wait for it to finish and run the command again. |
| `找不到這個版本 Playwright 需要的 Chromium` | The browser for the installed Playwright is missing, usually after installing or upgrading `spw`. Run `playwright install chromium`, then `spw sync` again. |
| sync asks `y`, `c` or `q` | No preferences yet. `y` sorts with the defaults, `c` starts calibration, `q` quits. To skip the question, use `spw sync --skip-calibrate`. |
| `這些筆記在筆記庫裡被手動改過，沒有覆蓋` | A published note was edited by hand, so it was not replaced. The new version is in the workspace's `conflicts` folder. To publish it, copy it over the note in your vault and run `spw publish` again; turn any edits you want to keep into a request with `spw rewrite`, giving the note number and what to change. |
| `寫筆記失敗（主題「…」）` or another stage name with `失敗` | A model request failed during `sync`, `rewrite` or `calibrate`. The message gives the reason, what to change and where the model's raw reply was saved (`model-errors` in the workspace). Collected posts and finished topics are kept: after `sync`, run `spw rewrite` to continue without collecting again; finished requests are reused, not sent again. |

To switch an existing workspace to English notes, run `spw setup --language en`, then `spw rewrite`, and check the new drafts before publishing.

## For developers

[Engineering.md](Engineering.md) explains the architecture, data model, model contracts and tests. In short: one Python process owns collection, a SQLite workspace, model calls and Markdown rendering. Each AI stage is a versioned Markdown instruction file sent with a JSON payload to a model CLI running as a subprocess, and Python validates every answer before it is saved.

![SavePostWiki data flow from source capture through SQLite, model-assisted editing, human review and Obsidian publication](docs/architecture.svg)

    python3 -m unittest discover -s tests
