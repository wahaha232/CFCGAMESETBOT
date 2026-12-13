# CFCGAMESETBOT v5.3.0 — 切爾西全自動戰報・體育新聞日報・MiniMax AI 媒體產片系統

[![Release](https://img.shields.io/github/v/release/wahaha232/CFCGAMESETBOT?color=034694&label=Official%20Release)](https://github.com/wahaha232/CFCGAMESETBOT/releases/latest)

**CFCGAMESETBOT** 是一套專為切爾西（Chelsea FC）打造的 Windows 攜帶版（Portable）自動化影音控制台，整合本機 ComfyUI ＋ **MiniMax 媒體類模型**（`MiniMax-H3-Image`、`MiniMax-H3-FL2VA`、`MiniMax-Music-3`）與 **英國腔女體育主播配音**，涵蓋「比賽日賽後報導」、「非比賽日 10 分鐘體育新聞播報日報」、「手動貼新聞連結即時產片」、「AI 媒體工作室」與「YouTube API 自動排程上架」。

---

## 核心特色（v5.0.0 正式版）

- **📺 每日消息＝英國體育新聞播報室風格（10 分鐘 Top 5 精選）**
  - 依 **英國 Tier-1 公信力來源（BBC Sport、The Guardian、Sky Sports、The Telegraph、The Times、The Athletic、Evening Standard、David Ornstein、Matt Law）**、跨媒體熱度共識與切爾西核心主題自動加權評分，精選 **Top 5** 頭條。
  - 每則頭條自動抓取內文並展開為 **約 2 分鐘** 英國體育新聞主播台深度播報（共約 10 分鐘），搭配 **主播台＋右側 OTS 專題大螢幕＋底部跑馬燈＋`LIVE · LONDON` 角標**（無侵權隊徽與贊助商 Logo）。
  - 內建 **比賽日自動跳過（`--skip-matchday`）**：比賽日專心跑賽後報導（2 小時內上架 YT），非比賽日自動依三段排程（抓消息 → 製作影片 → 上架 YT）運作。
- **⚡ 混合動靜產片引擎（整部影片 120 分鐘內完工）**
  - 預設最多 **5 幕關鍵鏡頭**（日報：開場＋Top 1/3/5 示意圖新聞＋結尾；賽後：關鍵進球與撲救）呼叫 MiniMax-H3 FL2VA 生成動態影片，其餘文字重點卡／數據統計段落以 MiniMax-H3-Image ＋ Ken Burns 緩慢運鏡 ＋ 英國女主播配音快速合成（約 8 秒／段），RTX 3060 12GB 全程穩定在 **55～110 分鐘（120 分鐘內）完工**。
- **🤖 內建 AI Agent 自動校稿引擎（`core\ai_proofreader.py`）**
  - 產片前自動檢查並修正：英國當地時間一致、YouTube 無侵權隊徽／贊助商防呆、足球單球物理防呆、英文播報順稿與預計片長，並輸出 `*_QA_Report.txt`（支援零成本本機模式與選配 Gemini LLM 潤稿）。
- **⚽ 比賽日賽後自動戰報**
  - 自動偵測 ESPN 切爾西完賽，抓取數據、賽後訪問與下場賽程（影片內統一採用 **英國當地時間 GMT/BST**），自動產出動態火柴人／MiniMax 戰報影片。
- **🌐 英國權威媒體＋主流社群記者追蹤（可自訂）**
  - 透過 `data\sources.json` 自由增刪英國媒體 RSS、歐洲媒體、X／Bluesky 記者個人帳號、Reddit `r/chelseafc`、YouTube 官方頻道與 Threads／IG。
- **🔗 手動貼上新聞連結 → 一鍵產出媒體**
  - 在主頁貼上任一或多條新聞網址，按下「🚀 立即產出媒體」即可自動抓文並觸發 MiniMax 或極速火柴人產片。
- **✨ AI 媒體工作室 ＋ 範本系統 ＋ 歷史紀錄**
  - 獨立產圖／產片／產音訊、修圖與圖生影片，預設鎖定 MiniMax 媒體模型；支援 `.tpl` 範本一鍵套用與 `history.tsv` 產出紀錄雙擊開啟。
- **🕒 英國當地時間 (GMT/BST) ＋ 台北時間即時雙時區時鐘**
  - 視窗頂部即時顯示雙時區，方便對照排程；支援最小化至系統匣常駐與 GitHub 雲端自動更新。

---

## 攜帶版資料夾結構

```text
CFCGAMESETBOT\
├── CFCGAMESETBOT_v5.0.0.exe   # 主程式（免安裝，雙擊即開）
├── version.json               # 雲端更新版本資訊
├── CHANGELOG.md               # 版本變更紀錄
├── README.md
├── core\                      # 核心 Python / PowerShell / C# 原始碼與圖示
├── data\
│   ├── sources.json           # 可自訂之英國媒體與社群記者名單
│   ├── templates\             # 內建與自訂提示詞範本 (.tpl)
│   ├── daily_reports\         # 每日日報 .txt 與體育新聞分鏡 JSON
│   ├── match_reports\         # 比賽日戰報與 inbox 自動監控資料夾
│   └── history.tsv            # 產出歷史紀錄
└── output\                    # 最終成品 MP4 / 圖片 / 音訊
```

---

## 快速開始

1. 前往 [GitHub Releases](https://github.com/wahaha232/CFCGAMESETBOT/releases/latest) 下載 **`CFCGAMESETBOT_v5.0.0_Portable.zip`** 並解壓縮至任意資料夾（例如 `G:\CFCGAMESETBOT`）。
2. 雙擊 **`CFCGAMESETBOT_v5.0.0.exe`** 啟動控制台。
3. （選配）在「📺 YouTube API 與排程上傳」設定 `client_secrets.json` 與每日三段排程，按下「📅 一鍵寫入 Windows 自動排程」即可全自動無人值守運作。
