# SavePostWiki

[English](README.md) · 繁體中文

SavePostWiki 把你在 Threads、X 或 LinkedIn 收藏的貼文，整理成少量的 Obsidian 主題筆記，可選繁體中文或英文。相關的貼文會收進同一篇筆記。每篇筆記開頭先給建議，再為每則貼文保留一段，附上原文連結、值得留下的細節，以及還需要查證的地方。在你確認並執行 `spw publish` 之前，不會有任何內容寫進筆記庫。

整個流程在你的電腦上執行，收藏內容存在本機的工作區。只有正在分類、撰寫或評分的內容，會送給你選擇的 AI 命令列工具：Claude Code、Codex 或 Antigravity。

## 運作方式

四個指令把一則收藏變成發布的筆記：

```text
  spw sync           spw confirm        spw rewrite        spw publish
+--------------+   +--------------+   +--------------+   +--------------+
| 收集收藏     |   | 確認每則貼文 |   | 依你的意見   |   | 把通過的筆記 |
| 分類貼文     |-->| 的用途和     |-->| 或評分結果   |-->| 發布到       |
| 寫草稿並評分 |   | 筆記標題     |   | 重寫筆記     |   | Obsidian     |
+--------------+   +--------------+   +--------------+   +--------------+
  呼叫模型           不呼叫模型         呼叫模型           不呼叫模型
```

- **`spw sync`** 收集收藏（Threads 和 X 直接從帳號讀取，LinkedIn 或其他來源用 CSV 檔匯入），為每則貼文分類用途和筆記標題，每個主題寫一篇草稿，再對照原文評分。用途有四種：學習（做法或觀點）、靈感（創作參考或經歷）、工具（想試用）、資源（清單或課程，之後查閱）。
- **`spw confirm`** 列出每則貼文和 AI 的分類，由你確認或修改。
- **`spw rewrite`** 依你的意見重寫筆記，也會重寫貼文有變動或評分未通過的筆記。
- **`spw publish`** 把評分通過、且貼文都已確認的筆記發布到筆記庫。

發布前可以反覆確認和重寫；執行 `spw publish` 之前，筆記庫不會有任何變動。

## 開始之前

- macOS 或 Linux，Python 3.10 以上
- [uv](https://docs.astral.sh/uv/)，用來安裝 `spw` 指令
- 至少一個已安裝並登入的 AI 命令列工具：Claude Code（`claude`）、Codex（`codex`）或 Antigravity（`agy`）
- 一個 Obsidian 筆記庫，或任何存放成品的資料夾

## 快速開始

### 1. 安裝

    git clone https://github.com/doreen0606/save-post-wiki.git
    cd save-post-wiki
    uv tool install -e . --with-executables-from playwright
    playwright install chromium

最後一行會下載讀取 Threads 用的瀏覽器；重新安裝或升級 `spw` 後要再執行一次，因為每個 Playwright 版本需要對應的瀏覽器版本。安裝後請保留這個資料夾，`spw` 會從這裡讀取說明檔。沒有 uv 時，先執行 `python3 -m pip install playwright`，之後在這個資料夾裡把 `spw` 換成 `python3 cli.py`。

任何時候單獨執行 `spw`，可以看到工作區目前的狀態、下一步和所有指令：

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
  開始  setup      設定預設工作區、筆記庫與語言
        models     選擇或測試各階段使用的模型（不帶動作時開啟選單）
        calibrate  用幾則收藏教它你的分類偏好
  日常  sync       收集收藏並產生草稿
        …
```

### 2. 設定

    spw setup

先用 ↑↓ 選擇語言，介面會立刻切換，筆記也會用這個語言撰寫。接著回答兩個問題：工作區放在哪裡，以及筆記庫資料夾。每一題都會寫出直接按 Enter 的結果：工作區使用 `~/.save-post-wiki`，筆記庫沿用之前的設定（或先略過）。完成後會用方框列出儲存的設定。新的工作區接著會請你選[模型組合](#選擇模型)。選「驗證並儲存」會對每個階段送出一次簡短的測試請求，全部回應正常才儲存；選「沿用目前設定」則跳過驗證，使用預設的 Free Beta。

```text
? 語言 / Language：繁體中文（zh-TW）
SavePostWiki 設定  還有兩個問題，之後可以再執行 spw setup 修改

? 工作區：收藏、分類和草稿存放的資料夾
  直接按 Enter 使用：~/.save-post-wiki
  ›
? Obsidian 筆記庫：發布筆記的資料夾
  直接按 Enter 先略過，發布時再用 spw publish --vault <路徑> 指定
  › ~/Documents/MyVault

┌─ 設定完成 ──────────────────────────────────┐
│ 工作區  ~/.save-post-wiki                   │
│ 筆記庫  ~/Documents/MyVault                 │
│ 語言    繁體中文（zh-TW）                   │
└─────────────────────────────────────────────┘
? 選擇模型組合（↑↓ 移動，Enter 確認，q 返回）
  Claude
  Codex
❯ Free Beta（預設）
```

不想逐題回答時，可以直接帶參數：`spw setup --workspace ~/spw --vault ~/Documents/MyVault --language zh-TW`。這樣建立的新工作區會使用 Free Beta，setup 會列出它需要的命令列工具，並標出尚未安裝的。省略 `--language` 時沿用工作區目前的語言，新工作區則使用 `zh-TW`。

### 3. 教它你的偏好（可略過）

    spw calibrate

列出最多十則你在 Threads 的收藏，附上 AI 建議的用途、筆記標題和歸類理由。用 ↑↓ 和 Enter 閱讀，再選「確認」或「修改」。你的答案會用來引導之後的分類，不會被發布。之後隨時可以再執行，補充更多範例。`spw confirm` 也是同樣的畫面：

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
? 這一則（↑↓ 移動，Enter 確認，q 返回）
❯ 確認
  修改
  返回目錄
```

### 4. 收集並產生草稿

    spw sync

會開啟一個 Chromium 視窗。在視窗裡登入 Threads，再回到終端機按 Enter；SavePostWiki 會自己打開收藏頁，還沒登入時會繼續等你（輸入 `q` 離開）。SavePostWiki 會讀取收藏、完成分類，並為每個主題寫一篇草稿。之後執行只會讀取上次之後新增的收藏。想先用少量試試看，執行 `spw sync --limit 5`。

每個步驟都有自己的標題：收集、分類，以及產生草稿的三個階段。收集時每則新貼文會列出作者和開頭幾個字，可以看出讀到哪裡。接著產生草稿，分成「寫筆記」、「主題整合」、「評分」三個階段，各有自己的標題。每個階段一次處理兩個主題：每個進行中的請求在畫面底部固定一行，顯示已等候的秒數；每完成一個主題，就在上方印出一行結果。評分未通過的草稿，會列出沒達到的門檻和模型的說明；只列這次評分的草稿。最後用方框列出新增的收藏、通過評分的草稿數、待確認的貼文數和驗收頁位置，接著是下一步的指令。某個主題的請求失敗時，會顯示「失敗，其他主題會繼續」，其餘主題照常完成並保存；這個方框會把它列為未完成，指令最後顯示失敗原因，並提示執行 `spw rewrite` 接續。整個過程如下：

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

### 5. 確認分類

    spw confirm

列出每則貼文和 AI 的分類，不會呼叫任何模型。和校準時一樣逐則確認或修改；修改時也可以記下一條之後分類會參考的規則。同一個主題有多則未確認的貼文時，可以選「確認「主題」全部 N 則」一次確認。草稿和驗收頁在工作區的 `review/Evidence/開始驗收.md`，驗收頁的「貼文」表格列出貼文編號，「筆記」表格列出筆記編號。表格下方會列出每則貼文評分所引用的原文；標示「找不到這段引文」時，代表被引用的內容裡沒有這句話，請自己核對那次評分。

不想從清單操作時，直接指定貼文編號：

    spw confirm 3
    spw confirm 3 --intent 靈感 --rule "介面展示歸為靈感"

### 6. 重寫筆記（可略過）

    spw rewrite

從清單選一篇筆記，輸入要怎麼改，再選這則意見只用這次或之後每次重寫都套用，最後選「開始重寫」。你給過意見的筆記，以及貼文有變動或評分未通過的筆記，會重寫並重新評分。你的意見、未通過的評分意見和上一版內容，會同時交給 `write` 和 `synthesize` 兩個寫作階段，所以開頭的建議也會一起修正。如果新版未通過評分，而原本的版本已通過，會保留原版，新版另存到工作區的 `rejected-drafts` 資料夾。這只適用於貼文、筆記語言和評分模型都沒有改變的情況；有改變時，新版會取代原版。如果這次是依你的意見重寫，這篇筆記會先不發布，等 `spw rewrite` 寫出通過評分的版本。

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

不想從清單操作時，用驗收頁「筆記」表格的編號；加上 `--keep` 會在之後每次重寫都套用：

    spw rewrite 2 "請註明測試數據的作者"
    spw rewrite 2 "引用時寫出作者名稱" --keep

### 7. 發布

    spw publish

把評分通過、且所有貼文都已確認的筆記寫進筆記庫的 `收藏知識庫` 資料夾，並列出還在等待的筆記與該執行的指令（評分未通過、上次沒有完成，或依你的意見重寫的新版未通過評分，用 `spw rewrite`；還有貼文未確認用 `spw confirm`）。之前發布過的筆記，在新草稿準備好之前會保留舊版。如果你手動改過已發布的筆記，會保留你的版本，新版放在工作區的 `conflicts` 資料夾。

```text
┌─ 發布完成 ──────────────────────────────────┐
│ 已發布  2 篇筆記                            │
│ 位置    ~/Documents/MyVault/收藏知識庫      │
└─────────────────────────────────────────────┘
! 未發布：終端機工具（還有 1 則貼文未確認，執行 spw confirm）

下一步  spw confirm  確認每則貼文的分類
```

## 常用指令

| 指令 | 用途 |
|---|---|
| `spw` | 列出指令，並依工作區狀態建議下一步：setup、sync、confirm、rewrite 或 publish |
| `spw sync` | 收集新的收藏並更新草稿 |
| `spw confirm` | 確認或修改每則貼文的用途和筆記標題，不會發出 AI 請求 |
| `spw confirm 3 --intent 靈感 --rule "介面展示歸為靈感"` | 修正第 3 則，並留下之後分類可沿用的規則 |
| `spw rewrite` | 從清單選筆記給意見後重寫，也會重寫有變動或未通過評分的筆記 |
| `spw rewrite 2 "..."` | 依這則意見重寫第 2 篇筆記；加 `--keep` 會在之後每次重寫都套用 |
| `spw publish` | 發布已確認且評分通過的筆記 |
| `spw usage` | 查看最近 7 天哪些階段用掉最多 tokens |
| `spw models` | 選擇各階段使用的 AI 模型 |
| `spw setup --language en` | 介面立刻改成英文，之後的草稿也用英文撰寫；改回中文用 `zh-TW` |
| `spw --workspace ~/other sync` | 在指令前加 `--workspace 路徑`，只在這次使用另一個工作區 |

任何指令加 `--help` 可以看到所有選項。

## 其他平台與 CSV 檔

| 來源 | 指令 | 另外需要 |
|---|---|---|
| Threads | `spw sync` | Chromium（上方已安裝） |
| 第二個 Threads 帳號 | `spw sync --account work` | 在開啟的視窗登入那個帳號。`work` 是你自訂的標籤。 |
| X | `spw sync --platform x --account USER_ID` | 你的 X 數字 ID，以及具備書籤、貼文與使用者讀取權限的環境變數 `X_USER_TOKEN` |
| LinkedIn 或任何清單 | `spw sync --platform linkedin --csv ~/Downloads/saved.csv` | 一個 CSV 檔（格式如下） |

`calibrate` 也接受相同的選項。請妥善保管工作區、瀏覽器設定檔和 token。

CSV 只需要原文連結這一欄，中英文欄名都可以，其他欄位會被忽略。想先用不含個人資料的檔案試整個流程，可以在另一個工作區使用合成的 [evals/calibrate-threads-posts.csv](evals/calibrate-threads-posts.csv)：`spw --workspace /tmp/spw-test calibrate --csv evals/calibrate-threads-posts.csv`。

| 欄位 | 英文欄名 | 中文欄名 | 缺少時 |
|---|---|---|---|
| 原文連結（`http` 或 `https`） | `url` | `原文連結` | 該列會被拒絕 |
| 貼文內容 | `text` | `收藏頁可見文字` | 標記為缺少原文 |
| 作者 | `author` | `作者` | 留空 |
| 發文時間 | `date` | `發文時間（台北）` | 留空 |

## 選擇模型

整個工作分成四個階段，每個階段可以用不同的命令列工具、模型和推理強度：

| 階段 | 負責 |
|---|---|
| `classify` | 為每則貼文決定用途、筆記標題和段落 |
| `write` | 撰寫筆記的每個段落 |
| `synthesize` | 撰寫筆記開頭的建議 |
| `grade` | 對照原文為草稿評分，只有通過的筆記能發布 |

可以直接選用現成的組合。工作區在你選擇之前使用 Free Beta，選擇後會記在該工作區。

| 組合 | classify | write | synthesize | grade | 需要 |
|---|---|---|---|---|---|
| Claude | claude-haiku-5-5 · default | claude-sonnet-5-6 · medium | claude-sonnet-5-6 · medium | claude-opus-5-6 · medium | `claude` |
| Codex | gpt-6-luna · medium | gpt-6.2-sol · medium | gpt-6.2-sol · medium | gpt-6.2-astra · medium | `codex`，且方案包含這些模型 |
| Free Beta | codex gpt-6-luna · medium | agy gemini-helium-medium · default | agy gemini-helium-high · default | claude-sonnet-5-5 · medium | `codex`、`agy`、`claude` |

| 指令 | 用途 |
|---|---|
| `spw models` | 用選單逐一選擇各階段，或套用組合。標題會顯示目前使用的組合，或「已自訂」。↑↓ 和 Enter 操作，q 或 Esc 返回。 |
| `spw models preset claude` | 所有階段改用某個組合：`claude`、`codex` 或 `beta` |
| `spw models set grade claude claude-opus-5-6 medium` | 只改一個階段：依序填階段、命令列工具、完整模型 ID 和 effort（`default`、`low`、`medium`、`high`、`xhigh` 或 `max`） |
| `spw models test` | 確認目前的模型還能正常回應，例如重新登入之後。加上階段名稱只測那幾個：`spw models test grade`。 |

每次變更都會先驗證：每個階段收到一份內建範例（不是你的收藏），全部回應正確才會儲存新模型。`models test` 不會變更任何設定。輸出如下：

    [1/4] 分類      codex · gpt-6-luna · medium           ✓ 6s  14.1k → 70 tokens
    [2/4] 寫筆記    agy · gemini-helium-medium · default  ✓ 8s  12.9k → 860 tokens
    [3/4] 主題整合  agy · gemini-helium-high · default    ✓ 20s  12.5k → 1.8k tokens
    [4/4] 評分      claude · claude-sonnet-5-5 · medium   ✓ 9s  3.2k → 648 tokens · 範例草稿 88/100

    全部通過（4/4，共 43 秒）。已儲存新設定，之後的指令都會使用。

通過代表模型能呼叫、回應格式正確，不代表筆記品質比較好。

## SavePostWiki 詢問你的時候

| 看到的訊息 | 意思與處理方式 |
|---|---|
| 某個階段標示 `✗`，下一行有 `→` 和指令 | 那個模型沒有正確回應。該行會說明原因，處理後執行建議的指令即可。已儲存的模型設定不會被改動。 |
| `N 個已有草稿的主題需要重新產生與評分` | 更換語言、模型或修改寫作規則後，既有草稿需要重寫，會消耗請求額度。輸入 `y` 繼續。排程或 AI agent 執行時，請在 `sync` 或 `rewrite` 加上 `--allow-redraft`。 |
| `目前的 … 需要 agy（…），但尚未安裝` | `calibrate`、`sync` 和 `rewrite` 送出任何請求前，會先確認要用到的命令列工具都已安裝。安裝並登入提到的命令列工具，或執行 `spw models` 改用你有權限的模型。 |
| `這個工作區正在被另一個 spw 指令使用` | 另一個 `spw` 指令（可能在其他終端機或排程中）正在使用這個工作區。等它結束後再執行一次。 |
| `找不到這個版本 Playwright 需要的 Chromium` | 目前安裝的 Playwright 缺少對應的瀏覽器，通常發生在剛安裝或升級 `spw` 之後。執行 `playwright install chromium`，再執行一次 `spw sync`。 |
| sync 詢問 `y`、`c` 或 `q` | 還沒有個人偏好。`y` 用預設方式分類，`c` 先開始校準，`q` 離開。不想被詢問時用 `spw sync --skip-calibrate`。 |
| `這些筆記在筆記庫裡被手動改過，沒有覆蓋` | 已發布的筆記被手動修改過，所以沒有被覆蓋，新版放在工作區的 `conflicts` 資料夾。要發布新版，把它複製到筆記庫覆蓋原檔，再執行一次 `spw publish`；想保留的修改，請執行 `spw rewrite`，選這篇筆記寫下要怎麼改。 |
| `寫筆記失敗（主題「…」）` 或其他階段名稱加上「失敗」 | `sync`、`rewrite` 或 `calibrate` 途中有一次模型請求失敗。回應無法使用或連線中斷時，會先自動重試一次。訊息會說明原因、該怎麼調整，以及模型原始回應存放的位置（工作區的 `model-errors`）。其他主題仍會完成並保存；只有會影響全部主題的問題（例如尚未登入或額度不足）才會停止其餘主題。已收集的貼文也會保留：執行 `spw rewrite` 就能接續未完成的主題，不會重新抓取收藏；已完成的請求會直接重用，不會再送出。 |

要把現有工作區改成英文，執行 `spw setup --language en`。介面會立刻切換，這一步不會呼叫模型。既有草稿要先用新語言重寫才能發布：執行 `spw rewrite`（每個主題都會用到 AI 請求），確認新草稿後再發布。模型先前寫的標題、理由和評語，在重寫之前會維持原本的語言。

## 開發者

[Engineering.md](Engineering.md) 說明架構、資料模型、模型契約與測試。簡單來說：一個 Python 程序負責收集、SQLite 工作區、模型呼叫和 Markdown 產生。每個 AI 階段都是一份有版本控管的 Markdown 指令檔，連同 JSON 資料交給以子程序執行的模型 CLI；Python 會驗證每一個回應，通過才儲存。

![SavePostWiki 資料流：從擷取來源、SQLite、模型輔助編輯、人工審閱到發布至 Obsidian](docs/architecture.svg)

    python3 -m unittest discover -s tests

## 授權

[MIT](LICENSE)
