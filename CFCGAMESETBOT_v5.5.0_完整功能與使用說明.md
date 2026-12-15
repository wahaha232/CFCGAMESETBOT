# CFCGAMESETBOT v5.5.0 — 完整功能與操作使用說明書（含全系統自動化流程）

> **版本**：`v5.5.0` Official Portable Release  
> **官方 GitHub**：https://github.com/wahaha232/CFCGAMESETBOT  
> **官方發行版下載**：https://github.com/wahaha232/CFCGAMESETBOT/releases/tag/v5.5.0  
> **適用系統**：Windows 10 / 11 (x64) 攜帶版（免安裝、解壓即用）

---

## 一、系統總覽與核心設計理念

**CFCGAMESETBOT** 是一套專為切爾西（Chelsea FC）打造的自動化影音製作與發布控制台，整合本機 `ComfyUI` ＋ **MiniMax 開源媒體類模型**（`MiniMax-H3-Image`、`MiniMax-H3-FL2VA`、`MiniMax-Music-3`）與 **英國腔女體育主播配音**，將「資料抓取 → 權重篩選 → 體育新聞編排 → AI Agent 自動校稿 → 60 分鐘內混合動靜產片 → YouTube 自動排程上架」全部自動化。

### 核心設計原則
1. **媒體模型統一鎖定本機 MiniMax（零 API 費用）**：生圖用 `MiniMax-H3-Image`、生片用 `MiniMax-H3-FL2VA (4-step Turbo)`、配樂用 `MiniMax-Music-3`，不需付費 MiniMax API Key。
2. **雙時區顯示＋影片統一英國當地時間**：介面頂部即時顯示「**英國當地時間 (GMT/BST) ＋ 台北時間**」，所有影片內之賽程時間與日報時間戳記統一以 **UK Local Time (`Europe/London`)** 為準。
3. **YouTube 營利安全防呆**：全自動濾除真實俱樂部隊徽、球衣贊助商（Nike / Three / Adidas 等）與電視台 Logo，改採原創切爾西藍白新聞主播台與白板火柴人視覺。
4. **整部影片 55 分鐘內完工（Hybrid 混合動靜引擎）**：僅對關鍵鏡頭（開場、Top 1 頭條／關鍵進球、結尾，預設 2 幕動態（白板火柴人＋Pillow 圖文分離卡））呼叫 GPU 動態擴散，其餘段落由 MiniMax 高畫質圖＋Ken Burns 緩慢運鏡＋英國女主播配音快速合成（約 8 秒／段），RTX 3060 12GB 全程穩定在 **45～55 分鐘內完工**。

---

## 二、攜帶版資料夾結構

```text
G:\CFCGAMESETBOT\
├── CFCGAMESETBOT_v5.5.0.exe                  # 主程式執行檔（雙擊即開）
├── version.json                              # 雲端更新版本清單（綁定 GitHub Releases）
├── CHANGELOG.md                              # 版本更新紀錄
├── README.md                                 # 專案簡介
├── CFCGAMESETBOT_v5.5.0_完整程式碼.txt        # 全專案原始碼彙整檔
├── CFCGAMESETBOT_v5.5.0_完整功能與使用說明.md  # 本說明書
├── core\                                     # 所有核心程式與資源
│   ├── CFCGAMESETBOT.cs                      # Windows 桌面 UI 原始碼 (C# WinForms)
│   ├── app_icon.ico                          # 專屬應用程式圖示
│   ├── chelsea_auto_watcher.py               # 雙模式自動監控與比賽日判定核心
│   ├── build_storyboard.py                   # 比賽日戰報抓取與分鏡生成器
│   ├── build_daily_report.py                 # 每日日報抓取、Top 5 加權與體育新聞主播台分鏡
│   ├── ai_proofreader.py                     # AI Agent 自動校稿引擎
│   ├── run_chelsea_minimax.ps1               # 100% MiniMax ComfyUI 混合動靜產片主控腳本
│   ├── render_static_clip.py                 # 靜態段 Ken Burns 緩慢運鏡＋英國女主播配音合成
│   ├── assemble_chelsea_video.py             # FFmpeg＋Pillow 賽後／日報成片封裝與字幕疊加
│   ├── url_to_video_pipeline.py              # 手動貼新聞連結 → 自動抓文產片引擎
│   ├── media_studio_runner.py                # AI 媒體工作室（生圖/生片/修圖/I2V/配樂）執行器
│   ├── stickman_animator.py                  # 極速火柴人產片引擎（免顯卡約 2 分鐘）
│   ├── youtube_uploader.py                   # YouTube Data API v3 自動排程上傳工具
│   ├── install_task_scheduler.ps1            # Windows 工作排程器一鍵註冊／移除腳本
│   ├── yt_bgm_to_midi_and_mix.py             # 隊歌人聲分離、轉 MIDI 與 Sidechain 混音工具
│   └── gen_pl_bgm_minimax_music3.ps1         # MiniMax-Music-3 英超純器樂墊樂生成器
├── data\
│   ├── sources.json                          # 可自訂之英國權威媒體＋社群記者名單
│   ├── templates\                            # 提示詞與模型設定範本 (.tpl)
│   ├── daily_reports\                        # 每日日報 .txt、分鏡 .json 與 AI QA 校稿報告
│   ├── match_reports\                        # 比賽日戰報存檔與 inbox 自動監控資料夾
│   ├── bgm\                                  # 背景音樂與分離後之純音樂／MIDI 檔
│   └── history.tsv                           # 歷史產出紀錄表
└── output\                                   # 所有最終成品（MP4 影片／PNG 圖片／MP3 音訊）
```

---

## 三、介面五大分頁功能詳解

雙擊 `CFCGAMESETBOT_v5.5.0.exe` 開啟後，頂部常駐 **英國當地時間 (GMT/BST) ＋ 台北時間** 即時雙時區時鐘，按最小化可縮至右下角 **系統匣圖示 (System Tray)** 常駐背景。

### 1. 「🏠 主控制台」分頁
- **自動化監控控制**：
  - 勾選/切換「自動監控 ESPN 完賽＋`inbox\` 丟檔」、「傳送 Telegram 通知」。
  - 一鍵啟動／停止背景監控，下方即時滾動顯示執行日誌。
- **快捷產片操作**：
  - **立即執行每日消息（英國體育新聞 Top 5）**：手動抓取最新英國媒體與社群消息並產生 10 分鐘體育新聞分鏡與文字檔。
  - **立即測試賽後戰報（Dry Run）**：僅抓最新一場比賽數據與訪談產生分鏡，不佔 GPU。
  - **極速火柴人產片（免顯卡）**：約 2 分鐘內快速生成動態火柴人預覽片。
- **🔗 手動貼上新聞連結 → 立即產出媒體**：
  - 直接貼上 1 條或多條新聞網址（每行一個網址），選擇引擎（預設 **MiniMax 媒體模型** 或 **極速火柴人**），按下 **「🚀 立即產出媒體」** 即可自動抓取內文、建檔並產出成品影片。

### 2. 「✨ AI 媒體工作室」分頁（免消耗 Gemini Token）
- **獨立產出類型**：支援單獨產出 **圖片**、**影片**、**音訊（配樂／配音）**。
- **提示詞修圖與圖生影片**：載入任一參考圖片即可用文字提示詞直接修圖（Image Edit）或圖生影片（I2V）。
- **模型下拉選單（預設鎖定 MiniMax）**：`MiniMax-H3-Image`、`MiniMax-H3-FL2VA`、`MiniMax-Music-3`、`Edge-TTS UK`（可選配 `Nano Banana 3 / Gemini API`）。
- **範本管理列（`.tpl`）**：可將目前所有參數與提示詞存成範本，下次一鍵套用；內建 3 組切爾西專用預設範本。

### 3. 「📺 YouTube API 與排程上傳」分頁
- **YouTube API 設定**：匯入 Google Cloud `client_secrets.json`、設定預設影片隱私狀態（公開／不公開／私人）與頻道標籤。
- **每日三段獨立排程（台灣時間設定，自動對照英國當地時間）**：
  1. **每日抓消息時間**（預設 `15:30` 台北 ＝ 英國 `07:30 GMT`）
  2. **開始製作影片時間**（預設 `16:00` 台北）
  3. **自動上架 YouTube 時間**（預設 `18:00` 台北 ＝ 英國 `10:00 GMT`）
- **切爾西比賽日自動跳過每日消息（`--skip-matchday`，預設已勾選）**：當天有切爾西比賽時自動跳過日報、全力製作比賽日賽後報導。
- **一鍵寫入 Windows 自動排程**：寫入後即使關閉程式視窗，Windows 工作排程器仍會準時無人值守執行。

### 4. 「📜 歷史紀錄」分頁
- 自動記錄每次產圖、產片、日報、YouTube 上傳之時間、類型、狀態與檔案路徑（儲存在 `data\history.tsv`）。
- **雙擊任一列** 即可直接開啟對應成品檔案或資料夾。

### 5. 「☁️ 雲端更新與系統設定」分頁
- **檢查雲端更新**：連線至 GitHub `version.json` 比對最新版本，有新版時一鍵開啟下載。
- **一鍵編輯自訂消息來源（`data\sources.json`）**：隨時增刪英國媒體 RSS、歐洲媒體關鍵字、X／Bluesky 記者個人帳號、Reddit 子版、YouTube 頻道與 Threads／IG 關鍵字。

---

## 四、全系統六大完整運作流程

### 流程 1：比賽日「賽後報導」全自動流程（目標：完賽後 2 小時內上架 YT）
```text
[1] ESPN 完賽自動偵測 (chelsea_auto_watcher.py --mode poll-espn)
      │  每 30 分鐘檢查切爾西最新比賽狀態，確認終場哨響（Completed）
      ▼
[2] 數據・訪談・賽程抓取 (build_storyboard.py)
      │  抓取整場比分、進球時間與方式、全場技術統計、雙方主帥賽後訪問、下場賽程（UK 當地時間）
      │  產出 data\match_reports\archive\YYYYMMDD_*.txt 與 *_storyboard.json
      ▼
[3] AI Agent 自動校稿 (ai_proofreader.py --fix)
      │  檢查：UK 時間一致 / 無隊徽贊助商侵權 / 足球單球物理防呆 / 英文主播順稿
      │  產出 *_QA_Report.txt
      ▼
[4] MiniMax 混合動靜產片 (run_chelsea_minimax.ps1，55 分鐘內完工)
      │  • Phase 1：MiniMax-H3-Image 產出所有關鍵幀（~12–16 分鐘）
      │  • Phase 2：關鍵進球/開場/結尾 3 幕用 MiniMax-H3 FL2VA 生成動態（~18–24 分鐘）；
      │             其餘數據/訪談/賽程幕用 Ken Burns＋英國女記者 TTS 合成（~8 秒/幕）
      │  • Phase 3：混入英超純器樂或無聲人聲隊歌 BGM（Sidechain 自動壓低墊樂音量）
      │  • Phase 4：assemble_chelsea_video.py 疊加比分角標、數據表、賽程卡與字幕輸出 MP4
      ▼
[5] 自動發布與通知
      │  YouTube API 自動上傳排程 ＋ Telegram 推播成品影片與文字戰報
```

---

### 流程 2：非比賽日「10 分鐘英國體育新聞日報」三段排程流程
```text
[階段 A · 抓消息] (預設台北 15:30 ＝ 英國 07:30 GMT)
  1. 檢查當天是否為切爾西比賽日（--skip-matchday）：若為比賽日則自動跳過。
  2. 依據 data\sources.json 抓取三大來源：
     • 英國 Tier-1 權威媒體（BBC Sport、The Guardian、Sky Sports、Telegraph、Times、Athletic、Evening Standard）
     • 歐洲權威媒體（Marca、L'Équipe、Gazzetta、Bild、UEFA）
     • 主流社群與記者個人帳號（X、Bluesky 個人時間軸、Reddit r/chelseafc、YouTube 官方頻道、Threads/IG）
  3. 權重評分演算法篩選 Top 5：
     • Tier-1 來源 +40 分 / Tier-2 +30 分 / 社群熱議 +20 分
     • 跨媒體共識熱度（多家同時報導）最高 +30 分
     • 切爾西核心主題（傷病/轉會/主帥/主力/積分）+18 分；青訓雜訊 -35 分
  4. 自動抓取 Top 5 文章內文，撰寫每則 ~2 分鐘之英國體育新聞主播稿（總長 ~10 分鐘）：
     • Top 1、3、5 設為「主播台＋右側 OTS 主題示意圖」
     • Top 2、4 設為「主播台＋右側全版體育新聞重點文字卡」
     • 動態分配：開場＋Top 1/3/5 示意圖新聞＋結尾（共 5 幕）= 動態；Top 2/4 文字重點卡 = 靜態運鏡

[階段 B · 校稿與產片] (預設台北 16:00，55 分鐘內完工)
  1. ai_proofreader.py 自動校稿並輸出 *_QA_Report.txt
  2. run_chelsea_minimax.ps1 執行混合動靜產片，成品輸出至 output\

[階段 C · 上架 YouTube] (預設台北 18:00 ＝ 英國 10:00 GMT)
  1. youtube_uploader.py 自動讀取最新日報成品，套用標題、英國時間標記與標籤自動發布。
```

---

### 流程 3：手動貼上新聞連結 → 立即產出媒體流程
1. 在「主控制台」下方文字框貼上 1～N 條新聞網址。
2. 選擇產片引擎：**MiniMax 媒體模型（預設，混合動靜 ≤120 分鐘）** 或 **極速火柴人（2 分鐘）**。
3. 按下 **「🚀 立即產出媒體」** → `url_to_video_pipeline.py` 自動抓文 → 產出英國時間 `.txt` 與分鏡 `.json` → AI Agent 校稿 → 自動產片輸出至 `output\` 並寫入「歷史紀錄」。

---

### 流程 4：AI Agent 自動校稿流程（`core\ai_proofreader.py`）
每次產片前自動執行（亦可手動命令執行）：
- **規則 1（時區校正）**：自動將影片口白中誤植的 `Taiwan time` / `Taipei time` / `UTC+8` 修正為 `UK local time`。
- **規則 2（YouTube 營利無侵權）**：偵測並移除 `Nike`、`Three`、`Adidas`、`Sky Sports logo`、`BBC logo` 等商標詞，補上無隊徽無贊助商指令。
- **規則 3（足球單球防呆）**：對進球、射門、角球、撲救等動作畫面強制補上 `strictly ONLY ONE single football in the entire frame`。
- **規則 4（主播口白清理與時長估算）**：移除網址與異常標點，依英國主播每分鐘 ~141 字估算總片長並輸出 `*_QA_Report.txt`。
- **進階選項（LLM 深度潤稿）**：可在「☁️ 雲端更新與系統設定」自由切換 **本地規則（0 成本）**、**本地 AI 模型（Ollama / LM Studio / GGUF，可掃描並自選模型）** 或 **雲端 AI 模型（Gemini / OpenAI）**，設定自動儲存在 `data\proofreader_config.json`。

---

### 流程 5：AI 媒體工作室與範本套用流程
1. 切換至「✨ AI 媒體工作室」分頁。
2. 於頂部範本列選擇既有 `.tpl` 範本並按「套用」（或自行輸入提示詞、選擇 MiniMax 模型與解析度）。
3. 選擇模式：**生圖 / 圖片修改（載入底圖） / 圖生影片（I2V） / 獨立配樂或配音**。
4. 按下執行 → 成品自動存於 `output\` 並自動登錄於「📜 歷史紀錄」。

---

### 流程 6：雲端自動更新流程
1. 切換至「☁️ 雲端更新與系統設定」分頁，點擊「檢查雲端更新」。
2. 程式抓取 `https://raw.githubusercontent.com/wahaha232/CFCGAMESETBOT/main/version.json` 比對版本號。
3. 若發現新版，點擊下載最新 `CFCGAMESETBOT_vX.Y.Z_Portable.zip` 覆蓋更新即可（個人設定 `data\sources.json` 與 `data\templates\` 可直接保留）。

---

## 五、常用進階指令（PowerShell 參考）

```powershell
# 1. 手動執行一次每日日報抓取＋AI Agent 自動校稿
& "G:\ComfyUI\python_embeded\python.exe" "G:\CFCGAMESETBOT\core\build_daily_report.py"
& "G:\ComfyUI\python_embeded\python.exe" "G:\CFCGAMESETBOT\core\ai_proofreader.py" --storyboard "G:\CFCGAMESETBOT\data\daily_reports\YYYYMMDD_Chelsea_Daily_storyboard.json" --fix

# 2. 手動執行混合動靜產片（預設 3 幕動態＋其餘靜態，≤120 分鐘）
powershell -ExecutionPolicy Bypass -File "G:\CFCGAMESETBOT\core\run_chelsea_minimax.ps1" -Storyboard "G:\CFCGAMESETBOT\data\daily_reports\YYYYMMDD_Chelsea_Daily_storyboard.json"

# 3. 若想全部鏡頭皆為動態（會超過 60 分鐘，視需求使用）
powershell -ExecutionPolicy Bypass -File "G:\CFCGAMESETBOT\core\run_chelsea_minimax.ps1" -Storyboard "<storyboard.json>" -AllDynamic

# 4. 一鍵註冊／移除 Windows 自動排程（含比賽日自動跳過日報）
powershell -ExecutionPolicy Bypass -File "G:\CFCGAMESETBOT\core\install_task_scheduler.ps1" -WithTelegram -SkipDailyOnMatchday
powershell -ExecutionPolicy Bypass -File "G:\CFCGAMESETBOT\core\install_task_scheduler.ps1" -Uninstall
```

---

## 六、常見問題與排除（FAQ）

- **Q1：一定要把 `CFCGAMESETBOT_v5.5.0.exe` 開著才會自動跑嗎？**  
  不需要。只要在「YouTube API 與排程上傳」分頁按過一次 **「📅 一鍵寫入 Windows 自動排程」**，Windows 工作排程器就會在指定時間自動於背景執行所有流程；想即時監控進度時再開啟 UI（或最小化到系統匣）即可。
- **Q2：如何新增或修改想追蹤的英國記者個人社群帳號？**  
  在「☁️ 雲端更新與系統設定」按「開啟自訂消息來源」，編輯 `data\sources.json` 中的 `x_journalist_handles`（X 帳號）與 `bluesky_handles`（Bluesky 帳號），存檔即生效。
- **Q3：本機 RTX 3060 12GB 產片會不會爆顯存？**  
  `run_chelsea_minimax.ps1` 已內建 `--lowvram` 與斷點續傳機制（已生成的圖片或影片片段不會重複計算），加上混合動靜模式，可穩定在 60 分鐘內完成。
