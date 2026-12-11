# SavePostWiki

[English](README.md) · 繁體中文

SavePostWiki 把社群收藏整理成繁體中文的 Obsidian 主題筆記。每篇筆記先整合各段材料，提出摘要與建議，再分段列出值得學習或留作靈感的細節。每段都保留原文連結，標出哪些說法有證據、哪些問題仍待查證。例如，錄音器動效與前端設計工具可以收進同一篇筆記，各自保留「靈感」與「學習」段落。

## 快速開始

在 macOS 或 Linux 上準備 Python 3.10 以上版本，從 SavePostWiki 專案根目錄執行指令。CSV 匯入只用到 Python 標準函式庫；若要使用預設模型進行分類、寫作與評分，請先安裝並登入 Codex 與 Antigravity CLI。送入模型的原文會傳給該角色設定的服務商。

準備含有 `url,author,date,text` 欄位的 CSV，或使用保留原始欄名的 Threads 匯出檔。將下方的 `~/saved.csv` 換成你的檔案路徑。

    python3 cli.py --help
    python3 cli.py --workspace ~/.save-post-wiki onboard --csv ~/saved.csv

首次校準最多採用十筆不同來源，缺額由標明為校準用的合成範例補足。在終端機中可逐筆確認分類，離開後指定同一個工作區即可繼續。SQLite 資料庫與試稿保存在私人工作區，預設為 `~/.save-post-wiki`。核准整批筆記時，再選擇要寫入哪個 Obsidian 筆記庫。

開啟工作區下的 `review/Evidence/開始驗收.md`，點選表格中的主題與段落，即可將試稿與原文對照。主題筆記位於 `Evidence` 的上一層；同層的 `Evidence/模型用量.md` 記錄請求使用的模型、服務商回報的資訊與 token 用量。

## 系統架構

![SavePostWiki 資料流：從來源擷取、SQLite 儲存、模型輔助編寫，到人工審閱與 Obsidian 發布](docs/architecture.svg)

整套流程由本機的 Python CLI 協調。Python 負責擷取、資料庫交易、模型呼叫、Markdown 產生與發布。SQLite 保存工作進度，讓下次執行可接續處理。AI skill 是納入版本控制的 Markdown 指令檔。每次需要模型判斷時，Python 讀取對應指令，連同 JSON 格式的材料交給指定的模型 CLI，再驗證回傳的結構化結果。

### 一篇 Threads 收藏如何成為筆記

1. **擷取串文。** 完成校準後，`sync --platform threads` 透過 Playwright，以該帳號專用的瀏覽器設定檔開啟收藏頁。遇到新貼文時，程式進入永久連結，保留主文，並從同作者回覆中挑出有編號、作者標記或置頂標記的續文。若主文標為「1/11」，程式會核對 1 到 11 是否齊全，缺號則標記為待重試。沒有總段數的串文，只能記錄實際可見的內容。
2. **保存來源與進度。** Python 以平台、帳號和貼文 ID 辨識來源。內容相同時沿用既有版本；內容變更時，依內容雜湊保存快照，並清除該筆的確認狀態。每次成功掃描會為該平台與帳號保存清單開頭最多十個 ID。增量掃描須遇齊這組 ID、掃到先前待補的來源，且連續遇到足夠多筆已知項目，才能提早停止。中斷前已寫入 SQLite 的原始資料會保留。
3. **決定收錄位置。** Python 比對原文與既有主題、索引名稱中重疊的相鄰字元對，選出最多五個候選分類。分類模型還會收到可重用的偏好規則及最多二十個已確認範例，並為每筆來源回傳收藏用途、主題、索引、段落錨點與原文依據。Python 核對來源 ID、引文與錨點後才存入決策。個人化校準透過 SQLite 累積範例與偏好，無須重新訓練模型。
4. **寫作與評分。** Python 先按主題分組，再依錨點決定段落。兩個不同的創意提示詞可在同篇各占一段，重複素材則可共用一段。系統依「學習」或「靈感」分派寫作任務，另由摘要角色整合各段建議。Python 產生 Markdown 後，將**完整試稿與來源材料**一併交給獨立評分模型。最多同時處理兩個主題，各自使用獨立的 SQLite 連線。
5. **驗收與發布。** 在私人驗收頁檢查試稿。用 `decide` 確認或更正分類，寫作意見用 `feedback` 記錄，再以 `review` 重新產生試稿。`repair` 會將未通過的評分意見交回寫作模型。發布前，程式檢查逐筆確認狀態、試稿指紋、待處理意見及各主題評分。通過後，真實來源的筆記才會寫入筆記庫的 `收藏知識庫/`。若新版會覆蓋人工修改，程式保留原檔，將建議版本放入私人工作區的 `conflicts/`。每個檔案各自以原子操作替換；多個檔案與 SQLite 之間沒有整批交易保證。

### 專案目錄

| 位置 | 職責 |
|---|---|
| [cli.py](cli.py) | 解析指令、鎖定工作區，協調校準、同步、審閱與發布 |
| [scripts/collection](scripts/collection) | 讀取 CSV、擷取 Threads 收藏與永久連結中的回覆，以及分頁讀取 X 書籤 API |
| [scripts/storage/library.py](scripts/storage/library.py) | 管理 SQLite、來源版本、分類驗證、使用者決策及模型結果快取 |
| [scripts/models](scripts/models) | 以子程序執行 Codex 或 agy，解析回應並記錄服務商提供的用量資訊 |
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

## 常用指令

每次都用相同的工作區，並將 `--workspace PATH` 放在子指令之前。例如，確認第 1 筆的完整指令為 `python3 cli.py --workspace ~/.save-post-wiki decide 1`。

| 目的 | 子指令與參數 |
|---|---|
| 確認已審閱的項目 | `decide 1` |
| 更換主題或收藏用途 | `decide 2 --topic "介面動效" --intent 靈感` |
| 將偏好套用至未來類似案例 | 在 `decide` 加上 `--rule "你的偏好"` |
| 請模型修稿 | 先執行 `feedback 2 "你的修改意見"`，再執行 `review` |
| 查看整批試稿或重寫評分未通過的主題 | `review` 或 `repair` |
| 將已驗收的筆記發布至指定筆記庫 | `approve --vault ~/Documents/MyVault` |
| 重新校準、查看分類指標或模型用量 | `calibrate`、`metrics`、`usage` |

## 再次擷取收藏

- **Threads**：先安裝 Python 套件 `playwright`，再執行 `python3 -m playwright install chromium` 安裝瀏覽器。執行 `sync --platform threads --account local`，在專用瀏覽器設定檔登入。主文有總段數時會核對缺號；無總段數時，涵蓋範圍以實際可見內容為限。
- **X**：將具備書籤、貼文與使用者讀取權限的使用者權杖設為環境變數 `X_USER_TOKEN`。將下方的 `USER_ID` 換成 X 使用者 ID，再執行 `sync --platform x --account USER_ID`。
- **LinkedIn**：準備含有貼文網址與原文的 CSV，執行 `sync --platform linkedin --csv ~/saved-linkedin.csv`。

首次完整掃描會持續翻頁，直到資料來源結束或抵達可見頁面底部。後續掃描會比對上次清單開頭的 ID。若收藏順序變動，可加上 `--full` 重新核對。掃描中斷時，先前已寫入的原始資料與上次成功的檢查點仍會保留。

## 自訂與驗證

將 [routes.json](routes.json) 複製到私人工作區，即可覆寫角色配置。每個角色對應一個三元素陣列，依序指定 CLI、模型識別碼與推理強度。例如，評分角色預設使用 Codex、GPT-6.2-Astra 與 medium 強度。用量報告分別列出程式請求的模型設定與服務商實際回報的欄位。

若要調整編寫方式，請查看[分類 skill](skills/classify-saved-post/SKILL.md)、[寫作 skill](skills/write-topic-note/SKILL.md) 與[評分規準](evals/rubric.md)。[references.json](references.json) 中附有日期的參考資料僅支援其明列的主張。證據不足之處會保留在筆記中，供讀者判斷。

    python3 -m unittest discover -s tests
    python3 -m scripts.evaluation.eval_pairs

第一行執行離線測試；安裝 Playwright 與 Chromium 後，也會測試本機瀏覽器頁面。第二行會實際呼叫模型，使用合成材料進行比較。各元件的測試範圍與待驗證項目見[架構與驗證](Engineering.md)。
