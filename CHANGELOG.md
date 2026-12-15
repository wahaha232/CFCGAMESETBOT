# CFCGAMESETBOT 版本變更紀錄 (CHANGELOG)

## v5.7.0 (2026-12-16) — Photorealistic Folded Newspaper + Anchor-Free Scenario Library
- **📰 擬真摺疊實體報紙底圖（`bg_newspaper_realistic.png`）**：以 Nano Banana 3 擬真攝影棚空白摺疊報紙為底，結合真實油墨正片疊底（Multiply）讓頭條、內文與史丹福橋浮水印自然貼合紙張纖維與中央摺痕。
- **🎨 僅片頭／片尾出現女主播 ＋ 新聞純情境示意圖庫**：新增 5 張無主播純情境白板火柴人底圖（`scene_transfer_signing`、`scene_injury_medical`、`scene_tactics_whiteboard`、`scene_var_referee`、`scene_training_cobham`，共 12 組主題映射），新聞播報段落不再重複出現女主播。
- **🌐 擴充倫敦／英國媒體與 X (Twitter) 切爾西記者名單（`data\sources.json`）**：新增 Evening Standard、Football.London、Metro、Independent、Daily Mail 與 12 位切爾西主力記者 X 帳號追蹤。

## v5.6.0 (2026-12-16) — The Chelsea Daily Chronicle (Broadsheet Newspaper Edition)
- **英倫頭版報紙樣式（《THE CHELSEA DAILY CHRONICLE》）＋ 史丹福橋浮水印**：
  - 右側新聞字卡與第 7 幕英超即時積分榜全面升級為象牙白英倫報紙頭版排版（經典雙線報頭、`Georgia Bold` 頭條襯線體、`Georgia Italic` 記者署名欄、切爾西藍欄目條），並於報紙內頁疊入淡雅手繪 **史丹福橋球場線稿浮水印**（`data\daily_assets\bg_stamford_bridge.png`），頁尾與進度條完全零重疊。

## v5.5.0 (2026-12-16) — British Editorial Animated Stickman Daily Release
- **固定 7 張精繪白板火柴人主播台底圖庫（`data\daily_assets\`）**：角色比例、馬尾、切爾西藍圍巾、主播台與點陣白板 100% 統一（`01_anchor_intro`、`02_anchor_news`、`03_topic_transfer`、`04_topic_injury`、`05_topic_tactics`、`06_league_table_fixtures`、`07_anchor_outro`），依新聞主題自動配對底圖，徹底根治 AI 現場畫崩與亂碼。
- **英倫典雅新聞字體（BBC / 《衛報》風格）**：大標題採 `Georgia Bold`、角標與英超積分榜數字採 `Bahnschrift`、內文條列與底部字幕採 `Segoe UI`；新聞字卡精準外推至 `x = 548`，與全套 7 張底圖保持 26px 純淨留白零重疊。
- **4 項局部即時動態效果（`core\render_daily_fast.py`）**：① 18 格即時語音聲波跳動條；② `LIVE · UK` 呼吸閃爍紅點＋新聞卡底緣平滑進度條；③ 新聞重點與積分榜分段依序浮現；④ 左側火柴人微幅呼吸律動＋底部逐句同步 ASS 字幕。
- **新增即時 ESPN 英超積分榜＋下場賽程幕**：自動抓取英超前 6 名＋切爾西（藍底金字高亮）與跨賽事下場賽程（UK 當地時間）。
- **極速產片與輕量化**：10 分鐘日報從 144 分鐘壓縮至 **~1 分 50 秒（提速 77 倍）**，成品僅 **~18 MB**（可直接由 Telegram 傳送完整 720p 影片）。

## v5.4.0 (2026-12-14) — Whiteboard Stickman Daily + P0/P1 Full Hardening Release
- **每日日報回歸「白板點陣火柴人體育新聞主播台」＋ 提速至 ~50 分鐘完工**：
  - `build_daily_report.py` 全面鎖定白板點陣手繪火柴人風格（禁止真人與 3D）；`run_chelsea_minimax.ps1` 預設 `1024×576 / 4 steps` ＋ `MaxDynamicShots = 2`（開場＋Top 1 動態，其餘靜態運鏡），總耗時從 156 分鐘壓縮至約 **45～55 分鐘**。
- **P0-1 / P0-2 QA 閘門嚴格化與 LLM 事實防漂移**：校稿跳過預設 `QA_UNCHECKED`、失敗標 `QA_FAIL` 阻擋自動上架；LLM 潤稿若改動任何比分／數字立即自動退回原稿；支援 `--no-fix` 乾跑與全品牌上下文商標濾除。
- **P0-3 每日三段排程真正串接**：第 2 段新增 `--build-only` 直接沿用第 1 段分鏡；Manifest 新增 `job_type`（`daily`/`match`/`url`），第 3 段上傳僅接受 `QA_PASS` 之 `daily` 正式片。
- **P0-4 / P0-5 統一原子 GPU 鎖＋Windows `OpenProcess`**：`run_chelsea_minimax.ps1` 統一取鎖防爆顯存，Python 改用 `OpenProcess` 安全檢查 PID 存活（不再誤送 `CTRL_C_EVENT`）。
- **P1 全數修正**：ESPN 補查歐冠／歐協聯／足總盃／聯賽盃（P1-1）；失敗比賽上限 3 次（P1-2）；Inbox 先檢鎖再建分鏡（P1-3）；影音片段加 `.clip.hash` 比對（P1-4）；Telegram 超過 48MB 自動改傳縮圖＋摘要並檢查 `ok` 回傳（P1-5）；排程加 `-StartWhenAvailable` 並統一 `install_task_scheduler.ps1`（P1-6/P1-7）；YouTube `next_chunk()` 指數退避重試＋`--non-interactive`（P1-8）；C# 補 `PYTHONUTF8=1` 防中文亂碼、防連點重複執行與 `-EncodedCommand`（P1-9/P1-10/P2-1）。
- **P2 資安與自動化**：Gemini Key 改用 `x-goog-api-key` 標頭與環境變數傳遞（P2-2）、SSRF 轉址逐跳重驗（P2-4）、狀態檔原子寫入（P2-5）、新增 GitHub Actions CI（`.github/workflows/ci.yml`，P2-7）。

## v5.3.0 (2026-12-14) — Production Hardening Release
- **P0-01 原子 GPU Lock 與明確狀態回傳（`chelsea_auto_watcher.py`）**：改用 `os.O_CREAT | os.O_EXCL` 原子鎖定＋過期死鎖自動復原；`trigger_comfyui_minimax` 明確回傳 `SUCCESS / BUSY / FAILED`，僅在 `SUCCESS` 時才標記比賽完成或搬移 Inbox 檔案，徹底杜絕忙碌漏產。
- **P0-02 YouTube Manifest 驗收上傳閘門（`youtube_uploader.py` / `run_chelsea_minimax.ps1`）**：每次正式產片自動寫入 `.manifest.json`（含 `job_id`、`video_sha256`、`qa_status`）；`--upload-latest` 與 `--job-id` 僅接受通過 `QA_PASS` 且雜湊吻合的正式成品，絕不誤傳測試片。
- **P1-03 正式時區換算（`ai_proofreader.py`）**：禁止直接替換 `Taiwan time` 標籤而不換算時差；對明確 `HH:MM` 透過 `Asia/Taipei` → `Europe/London` 正式換算，無時刻資訊則標記 `NEEDS_TIME_CHECK` 警告。
- **P1-04 切爾西主客隊數據精準綁定與中性訪談（`build_storyboard.py`）**：依 `home_abbr == CHE` 綁定切爾西控球／射門／射正數據（主場客場皆正確），無 RSS 訪談來源時改為中性播報不虛構台詞，並修正雙百分比符號。
- **P1-05 RSS 48 小時舊聞淘汰（`build_daily_report.py`）**：統一解析 `pubDate` 為 UTC 並過濾超過 48 小時之舊聞。
- **P1-06 ComfyUI 逾時保護 & P1-07 Prompt Hash 素材快取（`run_chelsea_minimax.ps1`）**：單工作逾時上限 30 分鐘與連續 HTTP 失敗中止防卡死；素材快取改核對 `prompt + 尺寸 + steps` SHA-256 雜湊。
- **P2-08 BGM 全片循環＋Sidechain Ducking（`assemble_chelsea_video.py`）**：背景音樂全程循環並於主播口播時自動閃避壓低。
- **P1-08 資安防外洩 & P1-09 URL SSRF 防護 & P2-10 模型清單分流**：`data/proofreader_config.json` 移出 Git（改附 `.example.json`）；手動 URL 封鎖內網／localhost 與 5MB 上限；UI 明確區分 API 已載入模型與 `[磁碟GGUF-需先啟動Server]`。

## v5.2.0 (2026-12-14)
- **AI 校稿引擎升級為「雲端模型／本地模型自由切換＋本地模型選擇器」**：
  - 在「☁️ 雲端更新與系統設定」分頁新增 **🤖 AI 校稿引擎設定** 區塊，支援三種模式切換：`本地規則（0成本免模型）`、`本地 AI 模型（Ollama / LM Studio）`、`雲端 AI 模型（Gemini / OpenAI）`。
  - 新增 **「🔄 掃描本地模型」** 按鈕，一鍵自動偵測本機 Ollama / LM Studio 已下載模型與 `G:\MINI MAX`／ComfyUI 本機 `.gguf` 模型供下拉選擇（亦支援手動輸入模型名稱），設定儲存於 `data\proofreader_config.json`。

## v5.1.0 (2026-12-14)
- **混合動靜產片預算升級為「120 分鐘內完工（預設 5 幕動態＋其餘靜態運鏡）」**：
  - `run_chelsea_minimax.ps1` 預設 `MaxDynamicShots` 由 3 提升至 **5 幕**，整部影片製作時間穩定控制在 **55～110 分鐘（120 分鐘內完工）**。
  - **每日英國體育新聞日報**：開場主播台＋Top 1/3/5 示意圖新聞＋結尾主播台（共 5 幕）全面採 **MiniMax-H3 FL2VA 動態影片**；Top 2/4 文字重點卡新聞採 **靜態 Ken Burns 緩慢運鏡＋英國女主播配音**，兼顧動態質感與 2 小時內完工效率。

## v5.0.0 (2026-12-14) — Official Portable Release
- **每日消息全面採用「英國體育新聞播報室（Sports News Broadcast Desk）」呈現**：英國腔女體育主播坐鎮倫敦藍白新聞主播台、右側大螢幕（OTS）即時顯示該則新聞視覺重點、底部新聞跑馬燈與 `LIVE · LONDON` 角標，播報稿全面改寫為 BBC Sport / Sky Sports News 風格串場與深度點評（無侵權隊徽與贊助商 Logo）。
- **混合動靜產片引擎（Hybrid Motion，整部影片壓縮至 60 分鐘內完工）**：僅對關鍵段落（開場主播台、Top 1 頭條／關鍵進球、結尾）呼叫 MiniMax-H3 FL2VA 生成動態影片，其餘段落自動以 MiniMax-H3-Image 高畫質圖＋FFmpeg 緩慢運鏡（Ken Burns）＋英國腔女主播配音快速合成（每段僅 ~8 秒），整部 10 分鐘日報／賽後片穩定在 **35～50 分鐘內完工**。
- **內建 AI Agent 自動校稿引擎（`core\ai_proofreader.py`）**：產片前自動巡檢英國當地時間一致性、YouTube 營利無侵權防呆（清除隊徽／贊助商 Logo）、足球單球物理防呆、英國主播口語順稿與字數時長估算，並產出 `*_QA_Report.txt`（亦可選配 `GEMINI_API_KEY` 進行進階 LLM 潤稿）。
- **每日日報升級為「Top 5 加權評分 × 每則 2 分鐘 = 10 分鐘」專業新聞架構**：依英國 Tier-1 公信力來源、跨媒體熱度共識與切爾西核心主題自動評分排序 Top 5，並自動抓取文章內文展開為 2 分鐘深度播報。
- **正式發行 GitHub Release ＋ 雲端自動更新串接完成**：`version.json` 已綁定 `wahaha232/CFCGAMESETBOT` 官方發行版。

## v4.7.0 (2026-12-14)
- **新增「切爾西比賽日自動跳過每日消息（`--skip-matchday`）」**：排程執行每日日報前會自動比對 ESPN 切爾西英國當地時間賽程；若當天是比賽日則自動跳過日報、專心跑比賽日賽後報導，非比賽日才自動執行三段日報排程（預設已勾選）。

## v4.6.0 (2026-12-14)
- **新增「手動貼上新聞連結 → 立即產出媒體」自動化流程（`core\url_to_video_pipeline.py`）**：在主頁直接貼上任一或多條新聞網址，按下「🚀 立即產出媒體」即可自動抓文、以英國當地時間歸檔 `.txt` 與分鏡 JSON，並自動觸發 **MiniMax 媒體模型（預設）** 或 **極速火柴人（2 分鐘）** 產片。
- **主流社群記者個人帳號追蹤（`data\sources.json`）**：新增 X、Bluesky 個人時間軸、Threads / Instagram 追蹤設定。

## v4.5.0 (2026-12-14)
- **介面頂部新增「英國當地時間 (GMT/BST) ＋ 台北時間」即時雙時區時鐘**：方便對照排程設定（自動切換英國夏令／冬令時間），同時所有影片內賽程與日報維持以英國當地時間為主。

## v4.4.0 (2026-12-14)
- **新增每日日報三段獨立排程（抓消息 → 製作影片 → 上架 YouTube）**：在「📺 YouTube API 與排程上傳」分頁可分別自訂每日抓取英國權威消息時間（預設 `15:30` = 英國 `07:30 GMT`）、開始製作影片時間（預設 `16:00`）、上架 YouTube 時間（預設 `18:00` = 英國 `10:00 GMT`），一鍵寫入 Windows 工作排程器。
- **全系統改為英國當地時間（Europe/London）與英國 Tier-1 公信力媒體優先**。

## v4.3.0 (2026-12-14)
- **新增自訂日報消息來源（`data\sources.json`）**：可自由增刪英國當地媒體 RSS、歐洲媒體關鍵字、Reddit 子版、Bluesky 搜尋詞、YouTube 頻道 ID 與 X 記者名單，並在「☁️ 雲端更新與系統設定」分頁新增一鍵開啟編輯按鈕。

## v4.2.0 (2026-12-13)
- **新增範本儲存與一鍵套用功能**：在「✨ AI 媒體工作室」分頁新增範本管理列（儲存目前全部設定與提示詞為 `.tpl` 範本、下次一鍵套用、刪除範本），存放於 `data\templates\` 隨攜帶版帶著走，並內建 3 組切爾西 MiniMax 預設範本。

## v4.1.0 (2026-12-13)
- **修復 v4.0.0 無法開啟問題**：修正 `RefreshStudioModels()` 初始化順序造成的啟動閃退，並加入啟動錯誤保護。
- **攜帶版（Portable）架構重整**：
  - 根目錄精簡為單一執行檔 `CFCGAMESETBOT_v4.1.0.exe` ＋ `version.json` / `CHANGELOG.md` / `README.md`。
  - 所有核心程式歸檔至 `core\`、資料與設定歸檔至 `data\`、成品統一在 `output\`、歷史素材歸檔至 `_archive\`，並清除無用舊檔；全路徑改為相對路徑，整個資料夾拷貝即用。
- **新增「📜 歷史紀錄」分頁**：自動紀錄每次產圖／產片／日報／YouTube 上傳狀態至 `data\history.tsv`，雙擊即可開啟成品檔案。

## v4.0.0 (2026-12-13)
- **全新現代分頁式 UI 與專屬應用程式圖示 (`app_icon.ico`)**：深色切爾西藍專業控制台。
- **最小化至系統匣工具列圖示 (System Tray)**：按最小化可縮至右下角工具列，右鍵選單支援快速開啟與停止監控。
- **新增「AI 媒體工作室」分頁（免消耗 Gemini Token）**：
  - 支援直接輸入提示詞獨立產出 **圖片 / 影片 / 音訊**。
  - 支援載入參考圖片進行**提示詞修圖（Image Edit）**或**圖生影片（I2V）**。
- **模型下拉選擇器（預設全部鎖定 MiniMax 媒體類模型）**：`MiniMax-H3-Image`、`MiniMax-H3-FL2VA`、`MiniMax-Music-3`，並支援 `Edge-TTS UK` 與選配 `Nano Banana 3 (Gemini API)`。
- **新增雲端更新機制**：支援自訂 JSON Manifest URL 檢查最新版本與一鍵下載更新。

## v3.0.0 (2026-12-13)
- 加入動態足球火柴人極速產片按鈕（免顯卡）。

## v2.0.0 (2026-12-13)
- 加入切爾西每日日報功能（英國／歐洲媒體＋YouTube／Reddit／Bluesky／X 社群）。

## v1.0.0 (2026-12-13)
- 初始版本：ESPN 完賽自動偵測＋Inbox 丟檔觸發本機 ComfyUI 100% MiniMax 產片。
