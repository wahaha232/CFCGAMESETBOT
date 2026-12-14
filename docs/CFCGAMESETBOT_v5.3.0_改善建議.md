# CFCGAMESETBOT v5.3.0 改善建議

- 審查日期：2026-12-14
- 來源：GitHub `wahaha232/CFCGAMESETBOT`（main，v5.3.0）
- 範圍：`CFCGAMESETBOT_v5.3.0_完整功能與使用說明.md`、`CFCGAMESETBOT_v5.3.0_完整程式碼.txt`
- 備註：彙整檔 `完整程式碼.txt` 已逐段比對 `core/`、`data/` 原始檔，內容完全一致，以下行號以 `core/` 原始檔為準。
- 本次只讀程式碼，**沒有實際執行**（需要 G:\ComfyUI、GPU 與 YouTube 授權），以下問題皆由閱讀程式碼判斷。

---

## 總評

功能架構完整（ESPN 偵測 → 分鏡 → 校稿 → ComfyUI 產片 → 上傳），v5.3.0 也確實補了 GPU 鎖、QA 閘門、SSRF 防護等。
但有幾個地方**讓 v5.3.0 宣稱的保護實際上沒生效**，以及**每日三段排程的串接是斷的**，這兩類最該先修。

---

## P0：會讓保護失效或上傳錯片（建議先修）

### P0-1 QA 閘門可被繞過：校稿失敗或跳過時，manifest 預設寫 `QA_PASS`
- 位置：`core/run_chelsea_minimax.ps1:115`、`:311`
- 現況：
  - 校稿程式回傳非 0 → 只印 `[WARN]` 繼續產片。
  - 寫 manifest 時，若分鏡裡沒有 `meta.qa_status`（校稿失敗、或用 `-SkipProofread`），**預設填 `QA_PASS`**。
  - `youtube_uploader.py --upload-latest` 只認 `QA_PASS`，所以沒校稿的片也會被自動上架。
- 建議：預設值改成 `QA_UNCHECKED`；校稿非 0 時直接寫 `QA_FAIL`；上傳端只接受 `QA_PASS`（現有邏輯已是如此）。

### P0-2 校稿「通過」的門檻太寬，等於幾乎永遠 `QA_PASS`
- 位置：`core/ai_proofreader.py:250-259`
- 現況：只有出現 `WARNING` 字樣才算 `QA_WARN`；LLM 潤稿失敗、LLM 改寫內容（例如改了比分、球員名）都不會擋。報告最後一行固定寫 `READY FOR BROADCAST RENDER`。
- 建議：
  1. 加「事實一致性」檢查：比分、進球球員、時間等數字與 ESPN 原始資料比對，不一致就 `QA_FAIL`。
  2. LLM 潤稿後比對數字與專有名詞是否被改動，有改動就退回原稿並標記。
  3. `Result` 行依狀態輸出，不要固定寫 READY。
  4. `--fix` 用了 `store_true` 又 `default=True`（`:276`），永遠無法關閉，改成 `--no-fix`。

### P0-3 每日三段排程的串接是斷的
- 位置：`core/CFCGAMESETBOT.cs:996-1007`
- 現況：
  - 第 1 段「抓消息」= `--mode daily-report --dry-run`；第 2 段「製作」= `--mode daily-report`，**會重新抓一次新聞並覆寫同名檔**。第 1 段的結果完全沒被用到，兩次抓到的 Top 5 也可能不同。
  - 第 3 段 18:00 上傳不會等第 2 段完成。說明書寫產片 55～110 分鐘，16:00 開始可能 18:00 還沒做完 → 當天沒上傳；或 `--upload-latest` 撿到**另一支還沒上傳過的片**（例如手動貼網址做的測試片、比賽戰報），因為它不分任務類型。
- 建議：
  1. 第 2 段改成「讀第 1 段產生的分鏡直接產片」（新增 `--from-storyboard` 或 `--build-only`）。
  2. manifest 加 `job_type`（daily / match / url / studio），上傳排程只挑「今天的 daily」或明確的 job_id。
  3. 更穩的做法：產片成功後直接接著上傳（同一個流程），排程時間只當作「最晚發布時間」用 `publishAt`。

### P0-4 GPU 鎖只有監控程式在用，其他入口都不檢查
- 位置：`core/chelsea_auto_watcher.py:65-85`；`url_to_video_pipeline.py:240-247`、`media_studio_runner.py`、`run_chelsea_minimax.ps1` 本身都沒有取鎖。
- 現況：手動貼網址、AI 媒體工作室、或直接跑 `run_chelsea_minimax.ps1`，都會在監控程式產片時**同時再開一個 ComfyUI**，12GB 顯卡很可能爆顯存；而且都用 port 8189，第二個 ComfyUI 綁不到 port 會直接結束。
- 建議：把取鎖／釋放鎖移進 `run_chelsea_minimax.ps1`（或抽成共用模組），所有入口一律經過；UI 若偵測到鎖存在，按鈕直接提示「GPU 使用中」。

### P0-5 Windows 上的「鎖是否過期」判斷不可靠
- 位置：`core/chelsea_auto_watcher.py:55-62`
- 現況：用 `os.kill(pid, 0)` 判斷程序是否還活著。這在 Linux 可行，但 **Windows 上訊號 0 等於 `CTRL_C_EVENT`**，行為是送 Ctrl+C 給該程序群組，不是單純檢查；PID 也可能被重用。
- 建議：Windows 改用 `OpenProcess` / `psutil.pid_exists()` 加上比對程序啟動時間；或改用 OS 層級的檔案鎖（`msvcrt.locking`），程序死掉鎖自動釋放，就不需要判斷過期。

---

## P1：功能與說明不符、容易出事

### P1-1 ESPN 只查英超，盃賽與歐戰抓不到
- 位置：`core/build_storyboard.py:86`、`:118`；`chelsea_auto_watcher.py:180`
- 現況：網址固定 `soccer/eng.1`。歐冠／歐協聯、足總盃、聯賽盃的比賽**不會觸發賽後戰報**，「比賽日自動跳過日報」也判斷不到盃賽日。
- 建議：在 `sources.json` 加 `espn_leagues` 清單（`eng.1`、`uefa.champions`、`eng.fa`、`eng.league_cup` 等），逐一查詢後合併。

### P1-2 失敗的比賽會每 30 分鐘無限重試
- 位置：`core/chelsea_auto_watcher.py:150-155`
- 現況：`FAILED` 不記錄次數，若是素材或模型問題，會每 30 分鐘重跑一次完整產片，佔滿 GPU。
- 建議：`processed_matches.json` 記錄失敗次數與最後錯誤，超過 3 次就停並發 Telegram 通知。

### P1-3 Inbox 忙碌時每 30 秒重建一次分鏡
- 位置：`core/chelsea_auto_watcher.py:164-174`
- 現況：GPU 忙碌（BUSY）時，每輪都會重新 `build_from_txt_file` 再發現忙碌，archive 可能累積大量重複分鏡。
- 建議：先檢查鎖，有空再建分鏡；或分鏡建一次後記住路徑。

### P1-4 動態／靜態片段的快取沒比對 hash，改稿後會沿用舊片
- 位置：`core/run_chelsea_minimax.ps1:208-212`
- 現況：關鍵幀有 prompt hash 比對（v5.3.0 新增），但影音片段只檢查「檔案存在且 > 80KB」就跳過。日報 slug 以日期命名，同一天改稿重跑，**口白和畫面會是舊的**。
- 建議：片段也寫 `.hash`（vid_prompt + subtitle + 關鍵幀 hash + 參數），不符就重做。

### P1-5 Telegram 推播：可能送錯人、大檔必失敗、失敗也顯示成功
- 位置：`core/run_chelsea_minimax.ps1:45-56`、`:328-335`
- 現況：
  - chat_id 取 `state.json` 裡**第一個聊天室**，若有其他人傳過訊息給 bot，影片可能送到別人那裡。
  - Telegram Bot API `sendVideo` 有大小上限（一般 50MB），10 分鐘 1344×768 影片很可能超過，失敗不會被察覺。
  - `curl` 回應被 `Out-Null` 丟掉，最後固定印 `Sent video & report`。
  - `-F "caption=..."` 若內容以 `@` 或 `<` 開頭，curl 會當成檔案讀取，應改用 `--form-string`。
- 建議：chat_id 改為設定檔明確指定；超過上限時改送縮圖＋YouTube 連結，或先壓一支預覽版；檢查 curl 回傳的 `ok` 欄位；長文字報告分段發送。

### P1-6 排程只在「已登入」時執行，錯過時間不補跑
- 位置：`core/install_task_scheduler.ps1`、`CFCGAMESETBOT.cs:999`
- 現況：`Register-ScheduledTask` 沒指定 Principal，預設是互動登入使用者；也沒有 `-StartWhenAvailable`、`-WakeToRun`。電腦睡眠或登出時那一段就直接跳過。說明書 FAQ Q1「關閉程式仍會準時執行」只有在使用者已登入時成立。
- 建議：設定加上 `-StartWhenAvailable -WakeToRun`；FAQ 補充限制。

### P1-7 排程腳本和說明書不一致
- `install_task_scheduler.ps1` 沒有 `-SkipDailyOnMatchday` 參數（說明書第五節第 4 項有寫），日報固定 08:00，且沒有 YouTube 上傳排程；UI 的「每日三段排程」卻是另一組工作名稱（`ChelseaDaily_*`）。兩套排程可能同時存在、各跑各的。
- 建議：統一成一個排程安裝程式，UI 只呼叫它；說明書更新參數表。

### P1-8 YouTube 上傳的穩定性
- 位置：`core/youtube_uploader.py`
- 現況：
  - `next_chunk()` 沒有重試，網路瞬斷或 5xx 就整支失敗。
  - Token 失效時會呼叫 `run_local_server` 開瀏覽器等授權，在排程背景執行會一直卡住直到 4 小時逾時。
  - Google Cloud OAuth 應用若停在「測試中」狀態，refresh token 約 7 天就失效，自動上傳會每週壞一次。
  - manifest 有 `privacy`，但上傳時沒採用；說明欄固定一句話。
- 建議：加指數退避重試；排程模式（非互動）遇到需要授權時直接失敗並發 Telegram 通知；說明書提醒把 OAuth 應用發布為正式版；標題、說明、標籤改由 manifest 帶入。

### P1-9 UI 執行 Python 時中文日誌可能變亂碼
- 位置：`core/CFCGAMESETBOT.cs:1209-1214`
- 現況：UI 以 UTF-8 讀取子程序輸出，但沒設定 `PYTHONIOENCODING` / `PYTHONUTF8`。繁中 Windows 上 Python 輸出到管線時預設用 cp950，中文日誌會變亂碼，遇到 cp950 無法編碼的字元（如部分符號）甚至可能讓 print 拋錯。
- 建議：`psi.EnvironmentVariables["PYTHONUTF8"] = "1";`

### P1-10 UI 沒有防重複執行
- 位置：`core/CFCGAMESETBOT.cs:1205-1240`
- 現況：每次按按鈕都開新程序，`workerProc` 只記最後一個；連按兩次會同時跑兩條產片線。沒有「停止目前工作」的按鈕。
- 建議：執行中鎖定相關按鈕，加「停止」按鈕（連同 ComfyUI 子程序一起結束）。

---

## P2：安全性與維護性

### P2-1 PowerShell 指令組字串，路徑有空格就會壞
- 位置：`core/CFCGAMESETBOT.cs:1000-1008`
- 現況：`-Command "..."` 內又包含 `"`，Windows 參數解析會把這些引號吃掉。目前路徑（`G:\CFCGAMESETBOT`）沒空格所以剛好能動，搬到 `D:\My Tools\...` 就會註冊出錯的排程。
- 建議：改用 `-EncodedCommand`（Base64 UTF-16），或把排程邏輯全部放進 `install_task_scheduler.ps1`，用參數傳時間。

### P2-2 金鑰以明文存放、從命令列傳遞
- `data/proofreader_config.json` 的 `cloud_api_key` 明文儲存（已在 `.gitignore`，這點正確）。
- 媒體工作室用 `--gemini-key "<key>"` 傳給 Python（`CFCGAMESETBOT.cs:1019`），在工作管理員的命令列看得到。
- Gemini 金鑰放在網址查詢字串（`ai_proofreader.py:149`），發生錯誤時容易出現在例外訊息或日誌。
- 建議：金鑰改用 Windows DPAPI（`ProtectedData`）加密存放，或只用環境變數；子程序用環境變數傳遞；Gemini 改用 `x-goog-api-key` 標頭。

### P2-3 更新檔下載沒有驗證
- 位置：`core/CFCGAMESETBOT.cs:1025-1060`
- 現況：只比對版本號就下載 zip，沒有 SHA-256 或簽章驗證；`new Version("5.3.1-beta")` 這類格式會拋錯（有 catch，但會顯示「更新檢查失敗」）。
- 建議：`version.json` 加 `sha256` 欄位，下載後比對；版本號解析容錯。

### P2-4 SSRF 防護可被轉址繞過
- 位置：`core/url_to_video_pipeline.py:43-61`
- 現況：只驗證第一個網址的 IP，`urlopen` 會自動跟隨轉址到內網位址；DNS 也可能在驗證後改變。個人工具風險不高，但 CHANGELOG 宣稱已防護。
- 建議：自訂 `HTTPRedirectHandler`，每次轉址都重新驗證。

### P2-5 寫入狀態檔非原子操作
- `processed_matches.json`、`youtube_uploaded.json` 直接覆寫，寫到一半斷電會變成空檔；讀取失敗時會「靜默重置」，可能導致**同一支片重複上傳**。
- 建議：先寫 `.tmp` 再 `os.replace()`；讀取失敗時停止並通知，不要當成空狀態。

### P2-6 路徑寫死
- `G:\ComfyUI`、`G:\AIMUSIC\...\ffmpeg.exe`、`G:\MINI MAX` 散落在 C#、PS1、Python 多處。換電腦就要改好幾個檔。
- 建議：集中到 `data/settings.json`（ComfyUI 根目錄、Python、FFmpeg、ComfyUI port），各程式統一讀取；啟動時做「環境檢查」頁，缺什麼直接列出來。

### P2-7 沒有 GitHub Actions 與資安檢查
- repo 沒有 `.github/workflows/`，`.exe` 直接提交在 repo 根目錄（且也放在 Releases）。
- 建議：
  1. 新增推送自動編譯 C#（`csc` / `dotnet build`）＋ Python 語法檢查（`python -m py_compile`）＋單元測試。
  2. 新增資安檢查 workflow（gitleaks、Semgrep、OSV-Scanner），發版前必須通過。
  3. `.exe` 從 repo 移除，只放 Releases；開啟 Dependabot。

### P2-8 程式碼重複與死碼
- `assemble_12scenes_5min.py`、`fix_scenes_03_09_and_bgm.ps1`、`run_daily_slot_experiment.ps1` 看起來是針對單場比賽（曼城 3-3）的一次性腳本，建議搬到 `tools/legacy/` 或刪除。
- 各 Python 檔都各自定義 `TZ_UK`、`PYTHON_EXE`、HTTP 抓取函式，建議抽成 `core/common.py`。
- C# 用 Regex 解析 JSON、字串串接產生 JSON（`CFCGAMESETBOT.cs:873`、`:950`、`:962`），內容含換行或特殊字元就會壞。建議改用 `System.Text.Json` / `DataContractJsonSerializer`。

---

## 內容與營利風險（非程式錯誤，但與「YouTube 營利安全」目標相關）

1. **逐字使用新聞內文**：`url_to_video_pipeline.py` 與日報流程直接截取 BBC、Guardian 等文章段落當口白與字幕。即使隊徽、Logo 都已移除，逐字朗讀他人文章仍可能被判定為重複使用內容或侵權。建議改為「摘要改寫＋標明出處」，並保留原文連結於說明欄。
2. **商標過濾只比對「X logo」**：`ai_proofreader.py:24-31` 只抓 `Nike logo`、`Three logo` 這種寫法，prompt 寫 `Nike kit`、`Three sponsor` 不會被移除，和說明書「濾除 Nike / Three / Adidas」不完全一致。建議改成品牌名單＋任何上下文都替換。
3. **口白截斷在句子中間**：`short_spoken()` 固定取前 22～24 個字，常會在句中切斷，英國主播口白聽起來不自然。建議以句號斷句，再控制長度。

> 以上第 1 點涉及著作權判斷，僅為技術面提醒，不構成法律建議；實際上架政策請以 YouTube 官方規範或諮詢專業人士為準。

---

## 文件一致性

| 項目 | 說明書／README | 實際程式 |
|---|---|---|
| 產片時間 | 第一節開頭寫「60 分鐘內」、同節第 4 點寫「120 分鐘內」、FAQ Q3 又寫「60 分鐘內」 | 預設 5 幕動態，目標 ≤120 分鐘 |
| 動態幕數 | 流程 1 寫「3 幕」 | `MaxDynamicShots = 5` |
| 檔名版本 | README 寫 `v5.0.0.exe`、`v5.0.0_Portable.zip` | 實際 v5.3.0 |
| 排程參數 | `-SkipDailyOnMatchday` | 腳本無此參數 |
| 歐洲媒體 | Marca、Gazzetta、Bild | `sources.json` 只有 UEFA、L'Équipe、kicker |
| Inbox 路徑 | `install_task_scheduler.ps1` 註解寫 `G:\ComfyUI\match_reports\inbox` | 實際是 `data\match_reports\inbox` |

建議版本號與檔名改由 `version.json` 單一來源產生，避免每次發版手改多處。

---

## 建議修正順序

1. **P0-1、P0-2**（QA 閘門真正生效）——改動小、效益最大。
2. **P0-3**（每日三段排程串接＋manifest 加 job_type）——避免上傳錯片。
3. **P0-4、P0-5**（統一 GPU 鎖）——避免爆顯存。
4. **P1-1**（盃賽／歐戰）、**P1-5**（Telegram）、**P1-8**（上傳重試）。
5. **P2-7**（GitHub Actions＋資安檢查）後，其餘 P2 逐步處理。
