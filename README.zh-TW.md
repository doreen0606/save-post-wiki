# SavePostWiki

[English](README.md) · 繁體中文

SavePostWiki 把社群收藏整理成繁體中文或英文的 Obsidian 主題筆記。每篇筆記先整合各段材料，提出摘要與建議，再分段列出值得學習或留作靈感的細節。每段都保留原文連結，標出哪些說法有證據、哪些問題仍待查證。例如，錄音器動效與前端設計工具可以收進同一篇筆記，各自保留「靈感」與「學習」段落。

## 詞彙表

**SavePostWiki 工作區**保存 SQLite 和預覽。**Obsidian 筆記庫**接收核准的文章。**校準樣本**是用來示範分類偏好的來源。**預覽**是發布前供人工審閱的草稿。

## 快速開始

### 1. 設定工作區與筆記庫

先在專案根目錄安裝一次短指令 `spw`（需要 [uv](https://docs.astral.sh/uv/)）：

    uv tool install -e .

之後下方所有 `python3 cli.py …` 指令都可以在任何目錄改打 `spw …`，例如 `spw setup`。只輸入 `spw` 會列出指令與建議的下一步。請保留專案資料夾，指令會從這裡讀取說明檔與預設值。

在 macOS 或 Linux 安裝 Python 3.10 以上版本，從專案根目錄執行。預設模型配置需要安裝並登入 Codex 與 Antigravity CLI。要改用 Claude，請安裝並登入 Claude Code CLI（`claude`），再依下方模型設定變更路線。模型請求會將選定的內容送給服務商。

    python3 cli.py setup --workspace ~/savepost-live-test --vault ~/Documents/MyVault --language zh-TW

此後省略工作區會使用 ~/savepost-live-test。單次覆寫可在子指令前加 --workspace PATH；未設定時使用 ~/.save-post-wiki。筆記庫依工作區保存，筆記語言可選 `zh-TW`（預設）或 `en`。切換現有工作區時，執行 `python3 cli.py setup --language en`，再執行 `python3 cli.py revise` 產生新版預覽，確認後再發布；既有分類主題識別、檔名與來源引文保留。可用 python3 cli.py --help 查指令，或用 python3 cli.py sync --help 查同步選項。

#### 選擇各階段的模型與推理強度（可略過）

| 完整指令 | 使用時機 |
|---|---|
| `python3 cli.py setup --models` | 用選單選擇階段、工具、模型和 effort：↑↓（或 j/k）移動，Enter 確認，q 或 Esc 返回（在階段選單則離開）。模型選單也可以自行輸入 ID。選完後按「檢查變更」，再選「驗證並儲存」、「重選」或「取消」。輸入或輸出不是終端機，或 `TERM=dumb` 時，改用文字輸入。 |
| `python3 cli.py setup --route grade codex gpt-6.2-astra medium --verify` | 驗證並儲存評分模型與推理強度。同一條指令可以重複使用 `--route`，一次變更多個階段。 |
| `python3 cli.py setup --route classify claude claude-sonnet-5-5 default --route learn claude claude-sonnet-5-5 medium --route inspire claude claude-sonnet-5-5 medium --route synthesize claude claude-sonnet-5-5 medium --route grade claude claude-sonnet-5-5 medium --verify` | 五個階段全部改用 Claude。會發出五次實際請求，使用你的 Claude 方案或 API 額度，全部通過才儲存，之後此工作區的指令都套用。模型請填完整 ID，`sonnet` 這類別名會驗證失敗。effort 可用 `default`、`low`、`medium`、`high`、`xhigh`、`max`。 |
| `python3 cli.py setup --verify` | 換帳號或更新 CLI 後，重新驗證目前五個階段，不會儲存任何變更。加 `--verbose` 可看 input digest、時間戳與完整 usage。 |
| `python3 cli.py --workspace ~/test-workspace setup --verify` | 僅本次查驗另一個工作區。 |

可選階段為 `classify`、`learn`、`inspire`、`synthesize`、`grade`。`default` 使用工具的預設推理強度。互動選單會顯示模型及 effort 建議，也可直接輸入模型 ID。只想改強度時，沿用原本工具與模型即可。

新工作區第一次在終端機執行 `setup` 時，也會詢問要用哪一組模型。選好後按「驗證並儲存」：會發出五次實際請求、使用你的方案額度，全部通過才寫入。選「沿用目前設定」、按 q 或 Esc 不會變更也不花額度，vault 和語言在詢問前就已儲存。腳本與管線輸入不會詢問。之後可在 `setup --models` 選「套用預設組合」，套用後仍可調整個別階段。

| 組合 | classify | learn、inspire | synthesize | grade | 需要 |
|---|---|---|---|---|---|
| Claude | claude-haiku-5-5 · default | claude-sonnet-5-6 · medium | claude-sonnet-5-6 · medium | claude-opus-5-6 · medium | `claude` |
| Codex | gpt-6-luna · medium | gpt-6.2-sol · medium | gpt-6.2-sol · medium | gpt-6.2-astra · medium | `codex`，且 Codex 方案包含這些模型 |
| Free Beta | codex gpt-6-luna · medium | agy gemini-helium-medium · default | agy gemini-helium-high · default | claude-sonnet-5-5 · medium | `codex`、`agy`、`claude` |

三個 CLI 只安裝其中一個時，游標預設停在對應的組合。Free Beta 使用較低成本的模型，並由不同服務商的模型評分。組合內容在 [presets.json](presets.json)。驗證通過只代表模型能呼叫、輸出格式正確，不代表筆記品質較好。

每個選定階段會用已登入的 CLI 送出一次實際請求，內容是內建的[合成範例](evals/setup-v1.json)，不含你的收藏。畫面每個階段一行，顯示花費秒數、輸入與輸出 tokens，評分階段另外顯示範例草稿的分數（滿分 100）。失敗的階段會說明原因並附上修正指令，最後一行說明幾個通過、設定有沒有變更。全部通過才會儲存路線。通過只代表模型能呼叫、回應格式正確，不代表筆記品質較好。每次驗證也會記錄在工作區 audit。單純設定工作區、筆記庫或語言可以離線進行。

### 2. 校準分類偏好（可略過）

| 來源 | 完整指令 |
|---|---|
| Threads | `python3 cli.py calibrate` |
| Threads · work | `python3 cli.py calibrate --platform threads --account work` |
| X | `python3 cli.py calibrate --platform x --account USER_ID` |
| CSV · Threads | `python3 cli.py calibrate --csv ~/Downloads/saved.csv` |
| CSV · X | `python3 cli.py calibrate --platform x --account USER_ID --csv ~/Downloads/x.csv` |
| CSV · LinkedIn | `python3 cli.py calibrate --platform linkedin --csv ~/Downloads/linkedin.csv` |

Threads 的 `work` 是本機代稱。Playwright 會在工作區內開啟並重用 `browser-<代稱雜湊前16碼>/` 的 Chromium 使用者資料（含 cookies 與登入狀態）。請在該視窗確認登入帳號；它不會自動使用你的日常 Chrome 工作設定檔。不同代稱仍共用工作區資料庫。

X 的 `USER_ID` 是數字識別碼。線上擷取時會出現在 API 路徑，並嵌入本機來源 ID、同步進度及可能送給模型的來源材料；含代號的命令也可能留下 shell 歷史。讀取私人書籤還需要有權限的 `X_USER_TOKEN`。請保護工作區、瀏覽器登入資料及 token。

從 CSV 挑最多十筆有文字的不同來源。Enter 確認，e 修改並可填可重用規則，q 保存離開。再次執行 calibrate 可接續，或給另一份 CSV 新增案例。樣本不會直接成為筆記；同步遇到同一來源且證據仍在時，可沿用已確認的獨立段落分類。


**CSV 格式。** 只有來源網址必填，且必須是 `http` 或 `https`。欄名可用英文或中文，兩者同時存在時以中文為準。序號、主題、摘要等其他欄位會被忽略。擷取 Threads 或 X 時不會產生 CSV，來源會直接存進工作區資料庫，所以 CSV 用於 LinkedIn、手動匯入與測試。

| 意義 | 英文欄名 | 中文欄名 | 缺少時 |
|---|---|---|---|
| 來源網址 | `url` | `原文連結` | 該列報錯 |
| 貼文文字 | `text` | `收藏頁可見文字` | 標示為待補原文 |
| 作者 | `author` | `作者` | 空白 |
| 發文時間 | `date` | `發文時間（台北）` | 空白 |
| 擷取狀態 | 無 | `擷取狀態` | 有文字時為「使用者提供的文字」 |

不想用個人資料試跑時，可在暫時的工作區使用合成檔 [evals/calibrate-threads-posts.csv](evals/calibrate-threads-posts.csv)。`--workspace` 要放在子指令前面，才不會改到已儲存的預設工作區：`python3 cli.py --workspace /tmp/spw-test calibrate --csv evals/calibrate-threads-posts.csv`。若改用 `setup --workspace`，該路徑會被存成預設工作區。

在終端機審閱時（`calibrate`、`review`）會顯示收藏目錄：↑↓ 移動、Enter 展開全文，收藏的貼文與每則同作者回覆分開顯示，AI 決策以框線標示。可選「確認」或「修改」；修改時用選單選擇筆記標題、用途、索引和段落，也能自行輸入標題與索引。用途有四種：**學習**（做法與觀點）、**靈感**（創作參考與經歷）、**工具**（想試用）、**資源**（清單與課程）。靈感由靈感寫作階段處理，其餘三種由學習寫作階段處理。AI 只核對草稿是否忠於原文，不會上網查證。**索引**是比筆記標題更大的分類，發布時產生列出各筆記的 `索引-名稱.md`。**段落**決定這則是自成一段，或併入同標題、同用途的另一則。已確認的項目可重新開啟修改；修改後，同標題的其他項目需重新確認。全部確認後要再修改校準樣本，執行 `python3 cli.py calibrate --review`，不抓取也不呼叫模型。非終端機時改用文字問答。

### 3. 同步收藏並產生草稿

無個人偏好時，sync 會詢問：`y` 直接同步、c 開始校準、q 離開。選校準後，完成時再執行 sync。不想被詢問、尚未校準也要同步時，使用 `python3 cli.py sync --skip-calibrate`（原 `--yes`）。後續同步沿用平台及帳號上次成功的進度。

| 平台 | 完整指令 | 使用條件 |
|---|---|---|
| Threads | `python3 cli.py sync` | 預設平台。安裝下方瀏覽器套件，登入並確認收藏頁。 |
| X | `python3 cli.py sync --platform x --account USER_ID` | 填入數字使用者 ID，設定具有書籤、貼文及使用者讀取權限的 X_USER_TOKEN。 |
| LinkedIn | `python3 cli.py sync --platform linkedin --csv ~/Downloads/saved.csv` | 提供自己的 CSV。 |

要限制一次處理的數量，加上 `--limit N`（放在 `sync` 後面），例如 `python3 cli.py sync --limit 5`。它只處理最多 N 筆尚未存過的收藏（含先前讀取失敗的），再次執行接著處理下一批；受限的執行不更新增量停止點。預設不限。仍需在瀏覽器確認收藏頁，並對這批資料呼叫模型。

    python3 -m pip install playwright
    python3 -m playwright install chromium

Threads 的 --account 預設 local，各代稱分別保存瀏覽器設定檔和進度，同工作區共用偏好與審閱。要重掃較早的可見收藏，可執行 python3 cli.py sync --full。

### 4. 人工審閱、改稿與發布

開啟工作區的 review/Evidence/開始驗收.md；下表編號請換成該頁的項目編號。

| 完整指令 | 使用時機 |
|---|---|
| `python3 cli.py review` | 人工檢查現有預覽，互動確認待審來源，不呼叫模型 |
| `python3 cli.py review --restart` | 重開整個工作區的收藏審閱，保留現行分類與校準樣本 |
| `python3 cli.py decide 3 --intent 靈感 --rule "展示介面歸為靈感"` | 修改單筆分類並選擇性保存通則 |
| `python3 cli.py feedback 3 "請補上來源連結"` | 提出本次改稿意見，成功核准發布後封存 |
| `python3 cli.py feedback 3 "量測結果請附條件" --persistent` | 同主題之後每次重寫都套用 |
| `python3 cli.py revise` | 依意見或資料變更重寫受影響的主題並評分 |
| `python3 cli.py revise --failed` | 一併將未通過的評分意見送回寫稿模型 |
| `python3 cli.py revise --allow-redraft` | 不詢問直接重新產生大量既有草稿。沒加這個旗標時，若超過五篇既有草稿需要重寫（例如換了模型或修改寫作規則），在終端機會先詢問，其他情況則停止並提示。`sync` 也接受這個旗標。 |
| `python3 cli.py approve` | 將已確認且通過評分的筆記發布到已設定的筆記庫 |
| `python3 cli.py approve --vault ~/Documents/MyVault` | 指定並保存本次發布的目的地 |
| `python3 cli.py metrics` | 比較已確認的分類結果 |
| `python3 cli.py usage` | 依已知 token 數排列最近 7 天的階段用量 |
| `python3 cli.py usage --days 30` | 將 UTC 查詢區間改為最近 30 天 |
| `python3 cli.py usage --stage grade` | 比較各評分模型與推理強度、平均用量及本機快取命中次數 |
| `python3 cli.py usage --stage grade --days 30 --details` | 查看該期間每筆評分呼叫與快取命中 |
| `python3 cli.py usage --last-run` | 查看最近一次同步、校準或修稿的用量、整份預覽重用、改稿原因、部分完成的結果及該草稿後來是否已核准。 |
| `python3 cli.py usage --last-run --stage grade --details` | 追查每筆評分的草稿版本、指令檔與 SHA-256、秒數及各輸入部分的字元數。 |

回報率計算有提供輸入或輸出 token 的遠端呼叫比例。已知用量只加總實際回報的輸入與輸出，各欄平均值只計入有回報該欄的呼叫。服務端快取輸入與推理 token 另外列出。本機命中率以有執行快取查詢的紀錄為分母，整份預覽直接重用時不計入。Obsidian 用量筆記保留完整歷史。


用量查詢為唯讀。下一次同步、校準或修稿開始之前，重複查詢都指向同一次執行。新執行才有執行 ID。共用分類批次獨立計算；本機快取命中省下一次模型呼叫，整份預覽重用則直接跳過查詢。若來源字元數高，可檢查是否有重複原文；若相同輸入重送多次，可先追查重試。字元數計量序列化前的文字欄位。

#### 用固定案例比較兩組設定

| 完整指令 | 使用時機 |
|---|---|
| `python3 -m scripts.evaluation.compare report evals/usage/grader.json` | 離線查看已保存的合成評分實驗。 |
| `python3 -m scripts.evaluation.compare run grade --baseline codex gpt-6.2-astra low --candidate codex gpt-6.2-astra medium --output grade-test.json` | 兩種 effort 各評同一份原稿與刻意寫錯的草稿，共四次呼叫。 |
| `python3 -m scripts.evaluation.compare run learn --baseline codex gpt-6.2-sol low --candidate codex gpt-6.2-sol medium --output writer-test.json` | 用同一來源及評分器比較寫作，通常共四次呼叫。 |

請在 repo 根目錄執行。實測會消耗 tokens，輸出須使用新檔名。比較 skill 修改時，指定相同模型與 effort，另加 `--candidate-rules PATH`。寫作預設只試一次，若允許未通過評分後再修稿，可用 `--max-rewrites` 設為 0 至 3 次。實驗會略過本機推論快取。收據保留合成草稿供人工驗收。可用 `report writer-test.json --accepted PATH` 讀取「草稿 digest 對應是否核准」的 JSON；評分器則用 `report grade-test.json --labels PATH` 讀取 `original` 和 `changed-badge` 是否含錯的布林值。這兩種報表皆可離線重算。

## 系統架構

![SavePostWiki 資料流：從來源擷取、SQLite 儲存、模型輔助編寫，到人工審閱與 Obsidian 發布](docs/architecture.svg)

整套流程由本機的 Python CLI 協調。Python 負責擷取、資料庫交易、模型呼叫、Markdown 產生與發布。SQLite 保存工作進度，讓下次執行可接續處理。AI skill 是納入版本控制的 Markdown 指令檔。每次需要模型判斷時，Python 讀取對應指令，連同 JSON 格式的材料交給指定的模型 CLI，再驗證回傳的結構化結果。

### 一篇 Threads 收藏如何成為筆記

1. **擷取串文。** 同步時，`python3 cli.py --workspace ~/.save-post-wiki sync --platform threads` 透過 Playwright，以該帳號專用的瀏覽器設定檔開啟收藏頁。遇到新貼文時，程式進入永久連結，保留主文、由上往下到第一則其他人留言之前的同作者回覆，以及同作者的置頂回覆。編號串文缺號時會繼續往下找。若主文標為「1/11」，程式會核對 1 到 11 是否齊全，缺號則標記為待重試。沒有總段數的串文，只能記錄實際可見的內容。
2. **保存來源與進度。** Python 以平台、帳號和貼文 ID 辨識來源。內容相同時沿用既有版本；內容變更時，依內容雜湊保存快照，並清除該筆的確認狀態。每次成功掃描會為該平台與帳號保存清單開頭最多十個 ID。增量掃描須遇齊這組 ID、掃到先前待補的來源，且連續遇到足夠多筆已知項目，才能提早停止。中斷前已寫入 SQLite 的原始資料會保留。
3. **決定收錄位置。** Python 比對原文與既有主題、索引名稱中重疊的相鄰字元對，選出最多五個候選分類。分類模型還會收到可重用的偏好規則及最多二十個已確認範例，並為每筆來源回傳收藏用途、主題、索引、段落錨點與原文依據。Python 核對來源 ID、引文與錨點後才存入決策。個人化校準透過 SQLite 累積範例與偏好，無須重新訓練模型。
4. **寫作與評分。** Python 先按主題分組，再依錨點決定段落。兩個不同的創意提示詞可在同篇各占一段，重複素材則可共用一段。系統依「學習」或「靈感」分派寫作任務，另由摘要角色整合各段建議。Python 產生 Markdown 後，將**完整試稿與來源材料**一併交給獨立評分模型。最多同時處理兩個主題，各自使用獨立的 SQLite 連線。
5. **驗收與發布。** 在私人驗收頁檢查試稿。用 `decide` 確認或更正分類，寫作意見用 `feedback` 記錄，再以 `revise` 重新產生試稿。`revise --failed` 會將未通過的評分意見交回寫作模型。發布前，程式檢查逐筆確認狀態、試稿指紋、待處理意見及各主題評分。通過後，真實來源的筆記才會寫入筆記庫的 `收藏知識庫/`。若新版會覆蓋人工修改，程式保留原檔，將建議版本放入私人工作區的 `conflicts/`。每個檔案各自以原子操作替換；多個檔案與 SQLite 之間沒有整批交易保證。

### 專案目錄

| 位置 | 職責 |
|---|---|
| [cli.py](cli.py) | 解析指令、鎖定工作區，協調校準、同步、審閱與發布 |
| [scripts/collection](scripts/collection) | 讀取 CSV、擷取 Threads 收藏與永久連結中的回覆，以及分頁讀取 X 書籤 API |
| [scripts/storage/library.py](scripts/storage/library.py) | 管理 SQLite、來源版本、分類驗證、使用者決策及模型結果快取 |
| [scripts/models](scripts/models) | 以子程序執行 Codex、agy 或 Claude，解析回應並記錄服務商提供的用量資訊 |
| [skills](skills)、[evals/rubric.md](evals/rubric.md) | 定義分類、寫作、摘要與獨立評分的指令 |
| [scripts/notes](scripts/notes) | 附上適用的參考依據、整理段落、統一標籤格式，產生筆記與驗收報告 |
| [tests](tests)、[scripts/evaluation](scripts/evaluation) | 測試可重現的程式行為；另以合成資料配對進行實際模型比較 |

### SQLite 與檔案各自保存什麼

專案目錄保存程式與共用預設值。每個私人工作區各有一份 `library.sqlite`。CLI 使用非阻塞的檔案鎖，防止兩個指令同時操作同一工作區。試稿由已保存的狀態產生，驗收頁與模型用量報告預設寫入 `review/Evidence/`。

| SQLite 資料表 | 重新啟動後仍保留的內容 |
|---|---|
| `source` | 目前的來源 JSON、初始分類、現行決策與確認狀態 |
| `revision` | 以來源 ID 與內容雜湊辨識的歷次快照 |
| `settings` | 校準狀態、偏好、各帳號的同步檢查點、試稿指紋、回饋與已發布檔案的雜湊 |
| `cache` | 模型輸出；快取鍵由角色、模型路由、指令文字與輸入資料共同計算 |
| `audit` | 依序記錄的決策、同步、核准、模型呼叫與分類比較基準 |

### AI 角色、指令與預設模型

| 角色 | 指令檔 | CLI、模型、推理強度 | Python 採用的輸出 |
|---|---|---|---|
| classify | [分類 skill](skills/classify-saved-post/SKILL.md) | codex · gpt-6.2-sol · default | 每筆來源所屬的主題與段落 |
| learn | [寫作 skill](skills/write-topic-note/SKILL.md) | codex · gpt-6.2-sol · default | 學習重點、技術細節與 AI 反饋 |
| inspire | [寫作 skill](skills/write-topic-note/SKILL.md) | agy · gemini-4-hydrogen-medium · medium | 值得保留的創意細節與 AI 反饋 |
| synthesize | [摘要指令](skills/write-topic-note/synthesis.md) | codex · gpt-6.2-sol · default | 整合整篇主題的建議 |
| grade | [寫作評分規準](evals/rubric.md) | codex · gpt-6.2-astra · medium | 五項分數、重大錯誤旗標、評分依據與問題說明 |

評分滿分為 100 分，涵蓋原文忠實度（35）、技術細節（25）、AI 查核（20）、整合與歸類（15）、清晰度（5）。通過條件須同時滿足：忠實度至少 32 分、技術細節至少 20 分、總分至少 85 分，且無重大錯誤。

要追查某篇筆記的用量，可在用量報告中依來源 ID 或主題找到對應角色與請求。同一個請求涵蓋數筆來源時，只計一筆。缺少 token 數字代表服務商未回報；快取命中另行計數。

## 自訂與驗證

將 [routes.json](routes.json) 複製到私人工作區，即可覆寫角色配置。每個角色對應一個三元素陣列，依序指定 CLI、模型識別碼與推理強度。例如，評分角色預設使用 Codex、GPT-6.2-Astra 與 medium 強度。用量報告分別列出程式請求的模型設定與服務商實際回報的欄位。

若要調整編寫方式，請查看[分類 skill](skills/classify-saved-post/SKILL.md)、[寫作 skill](skills/write-topic-note/SKILL.md) 與[評分規準](evals/rubric.md)。[references.json](references.json) 中附有日期的參考資料僅支援其明列的主張。證據不足之處會保留在筆記中，供讀者判斷。

    python3 -m unittest discover -s tests
    python3 -m scripts.evaluation.eval_pairs

第一行執行離線測試；安裝 Playwright 與 Chromium 後，也會測試本機瀏覽器頁面。第二行會實際呼叫模型，使用合成材料進行比較。各元件的測試範圍與待驗證項目見[架構與驗證](Engineering.md)。
