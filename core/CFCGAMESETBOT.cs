using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows.Forms;

namespace CFCGameSetBot
{
    public class MainForm : Form
    {
        private const string AppVersion = "5.7.0";
        private readonly string ProjectRoot;
        private readonly string CoreDir;
        private readonly string DataDir;
        private readonly string TemplatesDir;
        private const string PythonExe = @"G:\ComfyUI\python_embeded\python.exe";
        private readonly string WatcherPy;
        private readonly string StudioPy;
        private readonly string StickmanPy;
        private readonly string YoutubePy;
        private readonly string UrlPipePy;
        private readonly string InstallPs1;
        private readonly string InboxDir;
        private readonly string OutputDir;
        private readonly string ArchiveDir;
        private readonly string DailyDir;
        private readonly string IconPath;
        private readonly string YtConfigPath;
        private readonly string ProofConfigPath;
        private readonly string VersionJsonPath;
        private readonly string HistoryTsvPath;

        // Palette (Chelsea Dark Broadcast Studio)
        private readonly Color BgDark = Color.FromArgb(12, 18, 32);
        private readonly Color PanelBg = Color.FromArgb(20, 29, 50);
        private readonly Color InputBg = Color.FromArgb(14, 21, 38);
        private readonly Color ChelseaBlue = Color.FromArgb(3, 70, 148);
        private readonly Color AccentCyan = Color.FromArgb(108, 171, 221);
        private readonly Color AccentGold = Color.FromArgb(255, 215, 80);
        private readonly Color AccentGreen = Color.FromArgb(28, 138, 92);
        private readonly Color DangerRed = Color.FromArgb(185, 48, 58);
        private readonly Color TextLight = Color.FromArgb(240, 245, 255);

        // Shared controls
        private Label lblStatus;
        private Label lblClocks;
        private Timer clockTimer;
        private RichTextBox rtbLog;
        private NotifyIcon trayIcon;
        private Process watcherProc;
        private Process workerProc;

        // Tab 1: Auto Center
        private CheckBox chkTelegram;
        private Button btnToggleWatch;
        private TextBox txtReportInput;
        private TextBox txtManualUrl;
        private ComboBox cmbUrlEngine;

        // Tab 2: AI Media Studio (Prompt -> Image / Video / Audio)
        private ComboBox cmbTemplates;
        private ComboBox cmbTaskType;
        private ComboBox cmbModel;
        private TextBox txtStudioPrompt;
        private TextBox txtRefFile;
        private NumericUpDown numWidth, numHeight, numFrames, numSteps, numDuration;
        private CheckBox chkStudioAudio;

        // Tab 3: YouTube API & Scheduled Upload
        private TextBox txtYtSecrets, txtYtTags, txtYtVideoFile, txtYtTitle, txtYtPublishAt;
        private TextBox txtDailyFetchTime, txtDailyBuildTime, txtYtDailyTime;
        private CheckBox chkSkipMatchday;
        private ComboBox cmbYtPrivacy;

        // Tab 4: Cloud Update & Settings
        private TextBox txtUpdateUrl, txtComfyPort, txtGeminiKey;
        private ComboBox cmbProofProvider, cmbLocalModel, cmbCloudModel;
        private TextBox txtLocalEndpoint, txtCloudProofKey;
        private Label lblVersionInfo;

        // Tab 5: History
        private DataGridView dgvHistory;

        public MainForm()
        {
            ProjectRoot = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
            CoreDir = Path.Combine(ProjectRoot, "core");
            DataDir = Path.Combine(ProjectRoot, "data");
            TemplatesDir = Path.Combine(DataDir, "templates");
            WatcherPy = Path.Combine(CoreDir, "chelsea_auto_watcher.py");
            StudioPy = Path.Combine(CoreDir, "media_studio_runner.py");
            StickmanPy = Path.Combine(CoreDir, "stickman_animator.py");
            YoutubePy = Path.Combine(CoreDir, "youtube_uploader.py");
            UrlPipePy = Path.Combine(CoreDir, "url_to_video_pipeline.py");
            InstallPs1 = Path.Combine(CoreDir, "install_task_scheduler.ps1");
            InboxDir = Path.Combine(DataDir, "match_reports", "inbox");
            OutputDir = Path.Combine(ProjectRoot, "output");
            ArchiveDir = Path.Combine(DataDir, "match_reports", "archive");
            DailyDir = Path.Combine(DataDir, "daily_reports");
            IconPath = Path.Combine(CoreDir, "app_icon.ico");
            YtConfigPath = Path.Combine(DataDir, "youtube_config.json");
            ProofConfigPath = Path.Combine(DataDir, "proofreader_config.json");
            VersionJsonPath = Path.Combine(ProjectRoot, "version.json");
            HistoryTsvPath = Path.Combine(DataDir, "history.tsv");

            Text = "CFCGAMESETBOT v" + AppVersion + " | Chelsea MiniMax Broadcast Studio (Portable)";
            Size = new Size(1120, 790);
            MinimumSize = new Size(980, 680);
            StartPosition = FormStartPosition.CenterScreen;
            BackColor = BgDark;
            ForeColor = TextLight;
            Font = new Font("Microsoft JhengHei UI", 9.5f);

            Directory.CreateDirectory(CoreDir);
            Directory.CreateDirectory(DataDir);
            Directory.CreateDirectory(TemplatesDir);
            Directory.CreateDirectory(InboxDir);
            Directory.CreateDirectory(OutputDir);
            Directory.CreateDirectory(ArchiveDir);
            Directory.CreateDirectory(DailyDir);

            if (File.Exists(IconPath))
            {
                try { Icon = new Icon(IconPath); } catch { }
            }

            SetupSystemTray();
            BuildUI();
            StartDualClock();
            LoadSavedConfigs();
            RefreshTemplateList();
            LoadHistoryTable();

            Resize += MainForm_Resize;
            FormClosing += MainForm_FormClosing;
            AppendLog("CFCGAMESETBOT v" + AppVersion + " (攜帶版) 已啟動。路徑：" + ProjectRoot, AccentCyan);
        }

        private void SetupSystemTray()
        {
            var menu = new ContextMenuStrip();
            menu.Items.Add("顯示主視窗 (v" + AppVersion + ")", null, (s, e) => RestoreFromTray());
            menu.Items.Add("開啟成品 output 資料夾", null, (s, e) => Process.Start("explorer.exe", OutputDir));
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add("結束 CFCGAMESETBOT", null, (s, e) => { trayIcon.Visible = false; Application.Exit(); });

            trayIcon = new NotifyIcon
            {
                Icon = Icon ?? SystemIcons.Application,
                Text = "CFCGAMESETBOT v" + AppVersion + " (雙擊還原)",
                ContextMenuStrip = menu,
                Visible = true
            };
            trayIcon.DoubleClick += (s, e) => RestoreFromTray();
        }

        private void MainForm_Resize(object sender, EventArgs e)
        {
            if (WindowState == FormWindowState.Minimized)
            {
                Hide();
                trayIcon.ShowBalloonTip(2000, "CFCGAMESETBOT v" + AppVersion, "已最小化至右下角工具列圖示，雙擊即可還原。", ToolTipIcon.Info);
            }
        }

        private void RestoreFromTray()
        {
            Show();
            WindowState = FormWindowState.Normal;
            Activate();
        }

        private void BuildUI()
        {
            // Header
            var header = new Panel { Dock = DockStyle.Top, Height = 64, BackColor = ChelseaBlue };
            var lblTitle = new Label
            {
                Text = "CFCGAMESETBOT  v" + AppVersion + "  —  切爾西 AI 媒體製作與自動播報中心",
                Font = new Font("Microsoft JhengHei UI", 13.5f, FontStyle.Bold),
                ForeColor = Color.White,
                AutoSize = true,
                Location = new Point(16, 10)
            };
            var lblSub = new Label
            {
                Text = "預設 MiniMax 媒體類模型 | 獨立產圖/修圖/影片/音訊 (免耗 Gemini Token) | YouTube API 排程上傳 | 系統匣常駐",
                Font = new Font("Microsoft JhengHei UI", 8.6f),
                ForeColor = Color.FromArgb(205, 228, 255),
                AutoSize = true,
                Location = new Point(18, 38)
            };
            lblStatus = new Label
            {
                Text = "● 狀態：待機中",
                Font = new Font("Microsoft JhengHei UI", 9.5f, FontStyle.Bold),
                ForeColor = AccentGold,
                AutoSize = true,
                Anchor = AnchorStyles.Top | AnchorStyles.Right,
                Location = new Point(880, 10)
            };
            lblClocks = new Label
            {
                Text = "UK: --:--:--  |  台北: --:--:--",
                Font = new Font("Consolas", 9.2f, FontStyle.Bold),
                ForeColor = Color.FromArgb(220, 240, 255),
                AutoSize = true,
                Anchor = AnchorStyles.Top | AnchorStyles.Right,
                Location = new Point(775, 38)
            };
            header.Controls.AddRange(new Control[] { lblTitle, lblSub, lblStatus, lblClocks });

            // Main Tabs
            var tabs = new TabControl { Dock = DockStyle.Top, Height = 465, Font = new Font("Microsoft JhengHei UI", 9.5f, FontStyle.Bold) };
            tabs.TabPages.Add(BuildTabAutoCenter());
            tabs.TabPages.Add(BuildTabMediaStudio());
            tabs.TabPages.Add(BuildTabYouTube());
            tabs.TabPages.Add(BuildTabHistory());
            tabs.TabPages.Add(BuildTabCloudSettings());

            // Bottom Live Console
            var logWrap = new Panel { Dock = DockStyle.Fill, Padding = new Padding(10, 4, 10, 10), BackColor = BgDark };
            var logCard = new Panel { Dock = DockStyle.Fill, BackColor = PanelBg, Padding = new Padding(10) };
            var logHdr = new Panel { Dock = DockStyle.Top, Height = 26 };
            var lblLog = new Label { Text = "即時執行日誌 (Live Console)", Font = new Font("Microsoft JhengHei UI", 9.5f, FontStyle.Bold), ForeColor = AccentCyan, AutoSize = true, Location = new Point(0, 2) };
            var btnClr = MakeMiniBtn("清除日誌", Color.FromArgb(48, 60, 88), 80);
            btnClr.Anchor = AnchorStyles.Top | AnchorStyles.Right;
            btnClr.Location = new Point(logHdr.Width - 84, 0);
            btnClr.Click += (s, e) => rtbLog.Clear();
            logHdr.Controls.AddRange(new Control[] { lblLog, btnClr });

            rtbLog = new RichTextBox
            {
                Dock = DockStyle.Fill,
                ReadOnly = true,
                BackColor = Color.FromArgb(9, 13, 22),
                ForeColor = Color.FromArgb(215, 232, 250),
                BorderStyle = BorderStyle.None,
                Font = new Font("Consolas", 9.2f)
            };
            logCard.Controls.Add(rtbLog);
            logCard.Controls.Add(logHdr);
            logWrap.Controls.Add(logCard);

            Controls.Add(logWrap);
            Controls.Add(tabs);
            Controls.Add(header);
        }

        private TabPage BuildTabAutoCenter()
        {
            var page = new TabPage("🎬 戰報與日報自動中心") { BackColor = BgDark, Padding = new Padding(8) };
            var split = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 2, RowCount = 1, BackColor = BgDark };
            split.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 380));
            split.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));

            var left = new Panel { Dock = DockStyle.Fill, BackColor = PanelBg, Padding = new Padding(12), Margin = new Padding(0, 0, 8, 0) };
            chkTelegram = new CheckBox { Text = "成片後自動推播至 Telegram", Checked = true, ForeColor = TextLight, Dock = DockStyle.Top, Height = 26 };

            btnToggleWatch = MakeBtn("▶ 啟動雙模式自動監控 (ESPN + Inbox)", ChelseaBlue);
            btnToggleWatch.Click += (s, e) => ToggleWatcher();

            var btnEspn = MakeBtn("⚡ 抓取最新切爾西比賽 (.txt + 分鏡)", Color.FromArgb(35, 72, 128));
            btnEspn.Click += (s, e) => RunWatcherOneShot("--mode poll-espn --once --dry-run", "ESPN 最新比賽抓取");

            var rowDaily = MakeTwoColRow(
                MakeBtn("📰 產今日日報 (.txt)", Color.FromArgb(38, 90, 148), 34, (s, e) => RunDaily(false)),
                MakeBtn("🎥 日報拍 MiniMax 片", Color.FromArgb(148, 78, 25), 34, (s, e) => RunDaily(true))
            );
            var btnStick = MakeBtn("🏃 動態火柴人極速產片 (免顯卡)", AccentGreen);
            btnStick.Click += (s, e) => RunStickmanPick();

            var btnImp = MakeBtn("📄 匯入 .txt 立即產 MiniMax 影片", Color.FromArgb(32, 95, 130));
            btnImp.Click += (s, e) => ImportTxtAndRun();

            var rowDir = MakeTwoColRow(
                MakeBtn("📂 開啟 inbox", Color.FromArgb(46, 58, 86), 32, (s, e) => Process.Start("explorer.exe", InboxDir)),
                MakeBtn("🎬 開啟 output", Color.FromArgb(46, 58, 86), 32, (s, e) => Process.Start("explorer.exe", OutputDir))
            );
            var rowSched = MakeTwoColRow(
                MakeBtn("📅 安裝開機排程", Color.FromArgb(28, 108, 78), 32, (s, e) => RunSched(false)),
                MakeBtn("🗑 移除排程", Color.FromArgb(115, 45, 55), 32, (s, e) => RunSched(true))
            );

            left.Controls.Add(rowSched);
            left.Controls.Add(rowDir);
            left.Controls.Add(btnImp);
            left.Controls.Add(btnStick);
            left.Controls.Add(rowDaily);
            left.Controls.Add(btnEspn);
            left.Controls.Add(btnToggleWatch);
            left.Controls.Add(chkTelegram);

            var right = new Panel { Dock = DockStyle.Fill, BackColor = PanelBg, Padding = new Padding(12) };

            // Top URL-to-Media quick bar inside Right Panel
            var urlBar = new Panel { Dock = DockStyle.Top, Height = 96, BackColor = Color.FromArgb(16, 26, 48), Padding = new Padding(8) };
            var lblUrl = new Label { Text = "🔗 手動貼上新聞連結（可貼多個連結，空白或換行分隔）→ 一鍵自動抓文＋產片：", ForeColor = AccentCyan, AutoSize = true, Location = new Point(8, 6) };
            txtManualUrl = new TextBox { Location = new Point(8, 28), Width = 440, BackColor = InputBg, ForeColor = TextLight, BorderStyle = BorderStyle.FixedSingle, Text = "https://..." };
            cmbUrlEngine = new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList, Location = new Point(456, 27), Width = 175, BackColor = InputBg, ForeColor = TextLight };
            cmbUrlEngine.Items.AddRange(new object[] { "MiniMax 媒體模型", "極速火柴人 (2分鐘)" });
            cmbUrlEngine.SelectedIndex = 0;
            var btnUrlGo = MakeMiniBtn("🚀 立即產出媒體", AccentGreen, 145);
            btnUrlGo.Height = 30; btnUrlGo.Location = new Point(8, 58);
            btnUrlGo.Click += (s, e) => RunManualUrlPipeline(false);
            var btnUrlDry = MakeMiniBtn("📋 僅抓文與分鏡", ChelseaBlue, 130);
            btnUrlDry.Height = 30; btnUrlDry.Location = new Point(162, 58);
            btnUrlDry.Click += (s, e) => RunManualUrlPipeline(true);
            urlBar.Controls.AddRange(new Control[] { lblUrl, txtManualUrl, cmbUrlEngine, btnUrlGo, btnUrlDry });

            var lbl = new Label { Text = "或直接貼上賽後戰報／日報文字：", ForeColor = AccentGold, Dock = DockStyle.Top, Height = 24, Padding = new Padding(0, 4, 0, 0) };
            txtReportInput = new TextBox
            {
                Multiline = true, ScrollBars = ScrollBars.Vertical, Dock = DockStyle.Fill,
                BackColor = InputBg, ForeColor = TextLight, BorderStyle = BorderStyle.FixedSingle,
                Font = new Font("Microsoft JhengHei UI", 9.5f),
                Text = "在此貼上切爾西賽後摘要、賽後訪問、整場數據與賽程預告..."
            };
            var btnPaste = MakeBtn("🚀 存成 .txt 並觸發 MiniMax 產片", Color.FromArgb(20, 115, 190), 36, (s, e) => SavePasteAndRun());
            btnPaste.Dock = DockStyle.Bottom;
            right.Controls.Add(txtReportInput);
            right.Controls.Add(btnPaste);
            right.Controls.Add(lbl);
            right.Controls.Add(urlBar);

            split.Controls.Add(left, 0, 0);
            split.Controls.Add(right, 1, 0);
            page.Controls.Add(split);
            return page;
        }

        private TabPage BuildTabMediaStudio()
        {
            var page = new TabPage("✨ AI 媒體工作室 (圖/影/音 · 省Token)") { BackColor = BgDark, Padding = new Padding(10) };
            var card = new Panel { Dock = DockStyle.Fill, BackColor = PanelBg, Padding = new Padding(14) };

            var lblTop = new Label { Text = "輸入提示詞即可獨立產出「圖片 / 影片 / 音訊」或「修改現有圖片/影片」，預設使用本機 MiniMax 媒體類模型，完全不消耗 Gemini Token！", ForeColor = AccentGold, AutoSize = true, Location = new Point(14, 10) };

            // Row 0: Template Save / Apply Bar
            var lblTpl = new Label { Text = "範本管理：", ForeColor = AccentCyan, AutoSize = true, Location = new Point(14, 42) };
            cmbTemplates = new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList, Location = new Point(92, 38), Width = 340, BackColor = InputBg, ForeColor = TextLight };
            var btnApplyTpl = MakeMiniBtn("📥 套用範本", ChelseaBlue, 105);
            btnApplyTpl.Location = new Point(442, 37);
            btnApplyTpl.Click += (s, e) => ApplySelectedTemplate();
            var btnSaveTpl = MakeMiniBtn("💾 儲存目前設定為範本", AccentGreen, 170);
            btnSaveTpl.Location = new Point(555, 37);
            btnSaveTpl.Click += (s, e) => SaveCurrentAsTemplate();
            var btnDelTpl = MakeMiniBtn("🗑 刪除", DangerRed, 72);
            btnDelTpl.Location = new Point(733, 37);
            btnDelTpl.Click += (s, e) => DeleteSelectedTemplate();

            // Row 1: Task Type + Model Selector
            var lblType = new Label { Text = "產出類型：", AutoSize = true, Location = new Point(14, 78) };
            cmbTaskType = new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList, Location = new Point(92, 74), Width = 190, BackColor = InputBg, ForeColor = TextLight };
            cmbTaskType.Items.AddRange(new object[] { "🖼️ 圖片生成 / 修圖 (Image)", "🎞️ 影片生成 / 修片 (Video)", "🎵 音訊 / 配樂 / 旁白 (Audio)" });
            cmbTaskType.SelectedIndex = 0;

            var lblMod = new Label { Text = "使用模型：", AutoSize = true, Location = new Point(305, 78) };
            cmbModel = new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList, Location = new Point(385, 74), Width = 320, BackColor = InputBg, ForeColor = TextLight };

            chkStudioAudio = new CheckBox { Text = "影片同時生成原生音效/語音 (H3 Audio VAE)", Checked = true, ForeColor = AccentCyan, AutoSize = true, Location = new Point(725, 77) };

            // Row 2: Reference image/video for Edit or I2V
            var lblRef = new Label { Text = "參考圖 (修圖/圖生影選填)：", AutoSize = true, Location = new Point(14, 114) };
            txtRefFile = new TextBox { Location = new Point(190, 110), Width = 620, BackColor = InputBg, ForeColor = TextLight, BorderStyle = BorderStyle.FixedSingle };
            var btnPickRef = MakeMiniBtn("瀏覽檔案...", ChelseaBlue, 96);
            btnPickRef.Location = new Point(820, 108);
            btnPickRef.Click += (s, e) =>
            {
                using (var dlg = new OpenFileDialog { Filter = "圖片/影片|*.png;*.jpg;*.jpeg;*.webp;*.mp4|所有檔案|*.*" })
                {
                    if (dlg.ShowDialog() == DialogResult.OK) txtRefFile.Text = dlg.FileName;
                }
            };
            var btnClrRef = MakeMiniBtn("清除", Color.FromArgb(65, 72, 92), 62);
            btnClrRef.Location = new Point(924, 108);
            btnClrRef.Click += (s, e) => txtRefFile.Text = "";

            // Row 3: Dimensions / Frames / Steps / Duration
            var lblW = new Label { Text = "寬度：", AutoSize = true, Location = new Point(14, 148) };
            numWidth = new NumericUpDown { Minimum = 256, Maximum = 2048, Increment = 32, Value = 1344, Location = new Point(62, 145), Width = 76, BackColor = InputBg, ForeColor = TextLight };
            var lblH = new Label { Text = "高度：", AutoSize = true, Location = new Point(150, 148) };
            numHeight = new NumericUpDown { Minimum = 256, Maximum = 2048, Increment = 32, Value = 768, Location = new Point(198, 145), Width = 76, BackColor = InputBg, ForeColor = TextLight };
            var lblF = new Label { Text = "影片幀數 (24fps)：", AutoSize = true, Location = new Point(290, 148) };
            numFrames = new NumericUpDown { Minimum = 25, Maximum = 362, Increment = 17, Value = 73, Location = new Point(412, 145), Width = 72, BackColor = InputBg, ForeColor = TextLight };
            var lblS = new Label { Text = "步數：", AutoSize = true, Location = new Point(500, 148) };
            numSteps = new NumericUpDown { Minimum = 4, Maximum = 30, Value = 6, Location = new Point(548, 145), Width = 60, BackColor = InputBg, ForeColor = TextLight };
            var lblD = new Label { Text = "音樂秒數：", AutoSize = true, Location = new Point(626, 148) };
            numDuration = new NumericUpDown { Minimum = 15, Maximum = 240, Value = 90, Location = new Point(702, 145), Width = 68, BackColor = InputBg, ForeColor = TextLight };

            cmbTaskType.SelectedIndexChanged += (s, e) => RefreshStudioModels();
            RefreshStudioModels();

            // Row 4: Prompt Textbox
            var lblP = new Label { Text = "提示詞 Prompt（若要修圖/圖生影，可用 <Picture 1> 指稱上方參考圖）：", AutoSize = true, Location = new Point(14, 180) };
            txtStudioPrompt = new TextBox
            {
                Multiline = true, ScrollBars = ScrollBars.Vertical,
                Location = new Point(14, 202), Size = new Size(1040, 160),
                Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right,
                BackColor = InputBg, ForeColor = TextLight, BorderStyle = BorderStyle.FixedSingle,
                Font = new Font("Consolas", 10f),
                Text = "Minimalist 2D hand-drawn whiteboard dot-grid stickman illustration of Chelsea scoring a winning goal at Stamford Bridge, bold black-ink lines, flat royal-blue jersey, 16:9."
            };

            // Row 5: Action buttons
            var btnRunStudio = MakeMiniBtn("🚀 立即產出媒體 (儲存至 output\\studio)", AccentGreen, 320);
            btnRunStudio.Height = 38;
            btnRunStudio.Location = new Point(14, 372);
            btnRunStudio.Click += (s, e) => RunMediaStudio();

            var btnOpenStudio = MakeMiniBtn("📂 開啟 studio 成品資料夾", Color.FromArgb(46, 58, 86), 210);
            btnOpenStudio.Height = 38;
            btnOpenStudio.Location = new Point(350, 372);
            btnOpenStudio.Click += (s, e) => { Directory.CreateDirectory(Path.Combine(OutputDir, "studio")); Process.Start("explorer.exe", Path.Combine(OutputDir, "studio")); };

            card.Controls.AddRange(new Control[] {
                lblTop, lblTpl, cmbTemplates, btnApplyTpl, btnSaveTpl, btnDelTpl,
                lblType, cmbTaskType, lblMod, cmbModel, chkStudioAudio,
                lblRef, txtRefFile, btnPickRef, btnClrRef,
                lblW, numWidth, lblH, numHeight, lblF, numFrames, lblS, numSteps, lblD, numDuration,
                lblP, txtStudioPrompt, btnRunStudio, btnOpenStudio
            });
            page.Controls.Add(card);
            return page;
        }

        private void RefreshTemplateList()
        {
            if (cmbTemplates == null) return;
            cmbTemplates.Items.Clear();
            Directory.CreateDirectory(TemplatesDir);
            foreach (var f in Directory.GetFiles(TemplatesDir, "*.tpl"))
            {
                cmbTemplates.Items.Add(Path.GetFileNameWithoutExtension(f));
            }
            if (cmbTemplates.Items.Count > 0) cmbTemplates.SelectedIndex = 0;
        }

        private void SaveCurrentAsTemplate()
        {
            string name = PromptSimpleDialog("儲存範本", "請輸入範本名稱（例如：切爾西白板進球生圖）：", "自訂範本_" + DateTime.Now.ToString("MMdd_HHmm"));
            if (string.IsNullOrWhiteSpace(name)) return;
            foreach (char c in Path.GetInvalidFileNameChars()) name = name.Replace(c, '_');

            string file = Path.Combine(TemplatesDir, name + ".tpl");
            var sb = new StringBuilder();
            sb.AppendLine("TASK_INDEX=" + cmbTaskType.SelectedIndex);
            sb.AppendLine("MODEL=" + (cmbModel.SelectedItem ?? ""));
            sb.AppendLine("REF_FILE=" + txtRefFile.Text.Trim());
            sb.AppendLine("WIDTH=" + (int)numWidth.Value);
            sb.AppendLine("HEIGHT=" + (int)numHeight.Value);
            sb.AppendLine("FRAMES=" + (int)numFrames.Value);
            sb.AppendLine("STEPS=" + (int)numSteps.Value);
            sb.AppendLine("DURATION=" + (int)numDuration.Value);
            sb.AppendLine("WITH_AUDIO=" + (chkStudioAudio.Checked ? "1" : "0"));
            sb.AppendLine("---PROMPT---");
            sb.Append(txtStudioPrompt.Text);
            File.WriteAllText(file, sb.ToString(), new UTF8Encoding(false));

            RefreshTemplateList();
            int idx = cmbTemplates.Items.IndexOf(name);
            if (idx >= 0) cmbTemplates.SelectedIndex = idx;
            AppendLog("已儲存範本：「" + name + "」(" + file + ")", Color.LightGreen);
        }

        private void ApplySelectedTemplate()
        {
            if (cmbTemplates.SelectedItem == null) { AppendLog("目前沒有可套用的範本。", AccentGold); return; }
            string name = cmbTemplates.SelectedItem.ToString();
            string file = Path.Combine(TemplatesDir, name + ".tpl");
            if (!File.Exists(file)) return;

            string raw = File.ReadAllText(file, Encoding.UTF8);
            string[] parts = raw.Split(new[] { "---PROMPT---" }, 2, StringSplitOptions.None);
            string header = parts[0];
            string prompt = parts.Length > 1 ? parts[1].TrimStart('\r', '\n') : "";

            string model = "";
            foreach (string ln in header.Split(new[] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries))
            {
                int eq = ln.IndexOf('=');
                if (eq <= 0) continue;
                string k = ln.Substring(0, eq).Trim();
                string v = ln.Substring(eq + 1).Trim();
                int iv;
                if (k == "TASK_INDEX" && int.TryParse(v, out iv) && iv >= 0 && iv < cmbTaskType.Items.Count) cmbTaskType.SelectedIndex = iv;
                else if (k == "MODEL") model = v;
                else if (k == "REF_FILE") txtRefFile.Text = v;
                else if (k == "WIDTH" && int.TryParse(v, out iv)) numWidth.Value = Math.Max(numWidth.Minimum, Math.Min(numWidth.Maximum, iv));
                else if (k == "HEIGHT" && int.TryParse(v, out iv)) numHeight.Value = Math.Max(numHeight.Minimum, Math.Min(numHeight.Maximum, iv));
                else if (k == "FRAMES" && int.TryParse(v, out iv)) numFrames.Value = Math.Max(numFrames.Minimum, Math.Min(numFrames.Maximum, iv));
                else if (k == "STEPS" && int.TryParse(v, out iv)) numSteps.Value = Math.Max(numSteps.Minimum, Math.Min(numSteps.Maximum, iv));
                else if (k == "DURATION" && int.TryParse(v, out iv)) numDuration.Value = Math.Max(numDuration.Minimum, Math.Min(numDuration.Maximum, iv));
                else if (k == "WITH_AUDIO") chkStudioAudio.Checked = (v == "1");
            }
            if (!string.IsNullOrEmpty(model) && cmbModel.Items.Contains(model)) cmbModel.SelectedItem = model;
            txtStudioPrompt.Text = prompt;
            AppendLog("已套用範本：「" + name + "」", AccentCyan);
        }

        private void DeleteSelectedTemplate()
        {
            if (cmbTemplates.SelectedItem == null) return;
            string name = cmbTemplates.SelectedItem.ToString();
            if (MessageBox.Show("確定刪除範本「" + name + "」？", "刪除範本", MessageBoxButtons.YesNo) != DialogResult.Yes) return;
            string file = Path.Combine(TemplatesDir, name + ".tpl");
            if (File.Exists(file)) File.Delete(file);
            RefreshTemplateList();
            AppendLog("已刪除範本：「" + name + "」", Color.Orange);
        }

        private string PromptSimpleDialog(string title, string labelText, string defaultValue)
        {
            using (var f = new Form { Text = title, Width = 440, Height = 160, FormBorderStyle = FormBorderStyle.FixedDialog, StartPosition = FormStartPosition.CenterParent, MaximizeBox = false, MinimizeBox = false, BackColor = PanelBg, ForeColor = TextLight })
            {
                var lbl = new Label { Text = labelText, Left = 16, Top = 16, AutoSize = true };
                var tb = new TextBox { Text = defaultValue, Left = 16, Top = 42, Width = 390, BackColor = InputBg, ForeColor = TextLight, BorderStyle = BorderStyle.FixedSingle };
                var ok = MakeMiniBtn("確定儲存", AccentGreen, 100);
                ok.Left = 200; ok.Top = 80; ok.DialogResult = DialogResult.OK;
                var cancel = MakeMiniBtn("取消", Color.FromArgb(65, 72, 92), 90);
                cancel.Left = 312; cancel.Top = 80; cancel.DialogResult = DialogResult.Cancel;
                f.Controls.AddRange(new Control[] { lbl, tb, ok, cancel });
                f.AcceptButton = ok; f.CancelButton = cancel;
                return f.ShowDialog(this) == DialogResult.OK ? tb.Text.Trim() : "";
            }
        }

        private void RefreshStudioModels()
        {
            cmbModel.Items.Clear();
            if (cmbTaskType.SelectedIndex == 0)
            {
                cmbModel.Items.AddRange(new object[] { "MiniMax-H3-Image (本機預設 · 免費)", "Nano Banana 3 / Gemini Image (API)" });
                numWidth.Value = 1344; numHeight.Value = 768; numSteps.Value = 6;
            }
            else if (cmbTaskType.SelectedIndex == 1)
            {
                cmbModel.Items.AddRange(new object[] { "MiniMax-H3-FL2VA 4-Step Turbo (本機預設 · 免費)" });
                numWidth.Value = 864; numHeight.Value = 480; numSteps.Value = 4;
            }
            else
            {
                cmbModel.Items.AddRange(new object[] { "MiniMax-Music-3 (本機預設 · 純器樂/配樂)", "Edge-TTS UK Female (en-GB-SoniaNeural · 免費)", "Edge-TTS UK Female (en-GB-LibbyNeural · 免費)" });
            }
            cmbModel.SelectedIndex = 0;
        }

        private TabPage BuildTabYouTube()
        {
            var page = new TabPage("📺 YouTube API 與排程上傳") { BackColor = BgDark, Padding = new Padding(10) };
            var card = new Panel { Dock = DockStyle.Fill, BackColor = PanelBg, Padding = new Padding(16) };

            var lbl1 = new Label { Text = "YouTube Data API v3 設定（請於 Google Cloud Console 下載 OAuth client_secrets.json）", ForeColor = AccentGold, AutoSize = true, Location = new Point(16, 12) };

            var lblSec = new Label { Text = "client_secrets.json 路徑：", AutoSize = true, Location = new Point(16, 48) };
            txtYtSecrets = new TextBox { Location = new Point(195, 44), Width = 620, BackColor = InputBg, ForeColor = TextLight, BorderStyle = BorderStyle.FixedSingle };
            var btnPickSec = MakeMiniBtn("選擇 JSON...", ChelseaBlue, 100);
            btnPickSec.Location = new Point(825, 42);
            btnPickSec.Click += (s, e) => { using (var d = new OpenFileDialog { Filter = "JSON|*.json" }) { if (d.ShowDialog() == DialogResult.OK) txtYtSecrets.Text = d.FileName; } };

            var lblPriv = new Label { Text = "預設隱私狀態：", AutoSize = true, Location = new Point(16, 86) };
            cmbYtPrivacy = new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList, Location = new Point(130, 82), Width = 160, BackColor = InputBg, ForeColor = TextLight };
            cmbYtPrivacy.Items.AddRange(new object[] { "unlisted", "private", "public" });
            cmbYtPrivacy.SelectedIndex = 0;

            var lblTags = new Label { Text = "預設標籤 (逗號分隔)：", AutoSize = true, Location = new Point(315, 86) };
            txtYtTags = new TextBox { Location = new Point(468, 82), Width = 457, BackColor = InputBg, ForeColor = TextLight, BorderStyle = BorderStyle.FixedSingle, Text = "Chelsea,Chelsea FC,Premier League,Football,Highlights,CFC" };

            var btnSaveYt = MakeMiniBtn("💾 儲存 YouTube API 設定", AccentGreen, 200);
            btnSaveYt.Height = 34; btnSaveYt.Location = new Point(16, 122);
            btnSaveYt.Click += (s, e) => SaveYtConfig();

            var btnAuthYt = MakeMiniBtn("🔑 測試 / 進行 Google OAuth2 授權", ChelseaBlue, 250);
            btnAuthYt.Height = 34; btnAuthYt.Location = new Point(230, 122);
            btnAuthYt.Click += (s, e) => { SaveYtConfig(); RunProcess(PythonExe, string.Format("\"{0}\" --auth", YoutubePy), "YouTube OAuth2 授權"); };

            // Manual / Scheduled Single Upload
            var sep1 = new Label { Text = "─── 單支影片上傳 / 指定時間定時公開 (publishAt) ───", ForeColor = AccentCyan, AutoSize = true, Location = new Point(16, 174) };
            var lblVid = new Label { Text = "選擇影片 (.mp4)：", AutoSize = true, Location = new Point(16, 208) };
            txtYtVideoFile = new TextBox { Location = new Point(145, 204), Width = 670, BackColor = InputBg, ForeColor = TextLight, BorderStyle = BorderStyle.FixedSingle };
            var btnPickVid = MakeMiniBtn("瀏覽 MP4...", ChelseaBlue, 100);
            btnPickVid.Location = new Point(825, 202);
            btnPickVid.Click += (s, e) => { using (var d = new OpenFileDialog { InitialDirectory = OutputDir, Filter = "MP4|*.mp4" }) { if (d.ShowDialog() == DialogResult.OK) { txtYtVideoFile.Text = d.FileName; txtYtTitle.Text = Path.GetFileNameWithoutExtension(d.FileName).Replace("_", " "); } } };

            var lblT = new Label { Text = "影片標題：", AutoSize = true, Location = new Point(16, 244) };
            txtYtTitle = new TextBox { Location = new Point(145, 240), Width = 420, BackColor = InputBg, ForeColor = TextLight, BorderStyle = BorderStyle.FixedSingle };
            var lblPub = new Label { Text = "指定公開時間 (選填 ISO)：", AutoSize = true, Location = new Point(580, 244) };
            txtYtPublishAt = new TextBox { Location = new Point(750, 240), Width = 220, BackColor = InputBg, ForeColor = TextLight, BorderStyle = BorderStyle.FixedSingle, Text = "" };

            var btnUpNow = MakeMiniBtn("⬆️ 立即上傳至 YouTube (含定時公開設定)", Color.FromArgb(195, 42, 42), 310);
            btnUpNow.Height = 36; btnUpNow.Location = new Point(16, 280);
            btnUpNow.Click += (s, e) => UploadYoutubeNow();

            // Daily 3-Stage Schedule (Fetch -> Build -> Upload YT)
            var sep2 = new Label { Text = "─── 非比賽日：每日切爾西日報三段自動排程 (本機時間 HH:mm，對應英國早報 07:30 GMT = 台灣 15:30) ───", ForeColor = AccentCyan, AutoSize = true, Location = new Point(16, 326) };
            chkSkipMatchday = new CheckBox { Text = "切爾西比賽日自動跳過每日消息（僅在非比賽日產日報，比賽日專心產賽後戰報）", Checked = true, ForeColor = AccentGold, AutoSize = true, Location = new Point(16, 348) };
            var lblF1 = new Label { Text = "1.抓取消息：", AutoSize = true, Location = new Point(16, 378) };
            txtDailyFetchTime = new TextBox { Location = new Point(102, 374), Width = 68, BackColor = InputBg, ForeColor = TextLight, BorderStyle = BorderStyle.FixedSingle, Text = "15:30" };

            var lblF2 = new Label { Text = "2.製作影片：", AutoSize = true, Location = new Point(182, 378) };
            txtDailyBuildTime = new TextBox { Location = new Point(268, 374), Width = 68, BackColor = InputBg, ForeColor = TextLight, BorderStyle = BorderStyle.FixedSingle, Text = "16:00" };

            var lblDt = new Label { Text = "3.上架 YT：", AutoSize = true, Location = new Point(348, 378) };
            txtYtDailyTime = new TextBox { Location = new Point(428, 374), Width = 68, BackColor = InputBg, ForeColor = TextLight, BorderStyle = BorderStyle.FixedSingle, Text = "18:00" };

            var btnRegYtTask = MakeMiniBtn("📅 註冊三段每日排程", AccentGreen, 180);
            btnRegYtTask.Height = 32; btnRegYtTask.Location = new Point(512, 372);
            btnRegYtTask.Click += (s, e) => RegisterYoutubeDailySchedule(false);
            var btnDelYtTask = MakeMiniBtn("🗑 移除每日三段排程", DangerRed, 165);
            btnDelYtTask.Height = 32; btnDelYtTask.Location = new Point(702, 372);
            btnDelYtTask.Click += (s, e) => RegisterYoutubeDailySchedule(true);

            card.Controls.AddRange(new Control[] {
                lbl1, lblSec, txtYtSecrets, btnPickSec, lblPriv, cmbYtPrivacy, lblTags, txtYtTags, btnSaveYt, btnAuthYt,
                sep1, lblVid, txtYtVideoFile, btnPickVid, lblT, txtYtTitle, lblPub, txtYtPublishAt, btnUpNow,
                sep2, chkSkipMatchday, lblF1, txtDailyFetchTime, lblF2, txtDailyBuildTime, lblDt, txtYtDailyTime, btnRegYtTask, btnDelYtTask
            });
            page.Controls.Add(card);
            return page;
        }

        private TabPage BuildTabHistory()
        {
            var page = new TabPage("📜 歷史紀錄") { BackColor = BgDark, Padding = new Padding(10) };
            var card = new Panel { Dock = DockStyle.Fill, BackColor = PanelBg, Padding = new Padding(12) };

            var topBar = new Panel { Dock = DockStyle.Top, Height = 38 };
            var lbl = new Label { Text = "任務執行與產出歷史紀錄（雙擊任一列可直接開啟成品檔案）", ForeColor = AccentGold, AutoSize = true, Location = new Point(2, 8) };
            var btnRefresh = MakeMiniBtn("🔄 重新載入", ChelseaBlue, 100);
            btnRefresh.Anchor = AnchorStyles.Top | AnchorStyles.Right;
            btnRefresh.Location = new Point(topBar.Width - 335, 4);
            btnRefresh.Click += (s, e) => LoadHistoryTable();

            var btnOpenOut = MakeMiniBtn("📂 開啟 output", Color.FromArgb(46, 58, 86), 115);
            btnOpenOut.Anchor = AnchorStyles.Top | AnchorStyles.Right;
            btnOpenOut.Location = new Point(topBar.Width - 228, 4);
            btnOpenOut.Click += (s, e) => Process.Start("explorer.exe", OutputDir);

            var btnClear = MakeMiniBtn("🗑 清除紀錄", DangerRed, 105);
            btnClear.Anchor = AnchorStyles.Top | AnchorStyles.Right;
            btnClear.Location = new Point(topBar.Width - 106, 4);
            btnClear.Click += (s, e) =>
            {
                if (MessageBox.Show("確定要清除全部歷史紀錄？", "確認", MessageBoxButtons.YesNo) == DialogResult.Yes)
                {
                    if (File.Exists(HistoryTsvPath)) File.Delete(HistoryTsvPath);
                    LoadHistoryTable();
                }
            };
            topBar.Controls.AddRange(new Control[] { lbl, btnRefresh, btnOpenOut, btnClear });

            dgvHistory = new DataGridView
            {
                Dock = DockStyle.Fill,
                ReadOnly = true,
                AllowUserToAddRows = false,
                AllowUserToDeleteRows = false,
                SelectionMode = DataGridViewSelectionMode.FullRowSelect,
                MultiSelect = false,
                RowHeadersVisible = false,
                AutoSizeColumnsMode = DataGridViewAutoSizeColumnsMode.Fill,
                BackgroundColor = InputBg,
                GridColor = Color.FromArgb(40, 55, 85),
                BorderStyle = BorderStyle.None,
                EnableHeadersVisualStyles = false
            };
            dgvHistory.ColumnHeadersDefaultCellStyle.BackColor = ChelseaBlue;
            dgvHistory.ColumnHeadersDefaultCellStyle.ForeColor = Color.White;
            dgvHistory.ColumnHeadersDefaultCellStyle.Font = new Font("Microsoft JhengHei UI", 9.2f, FontStyle.Bold);
            dgvHistory.DefaultCellStyle.BackColor = InputBg;
            dgvHistory.DefaultCellStyle.ForeColor = TextLight;
            dgvHistory.DefaultCellStyle.SelectionBackColor = Color.FromArgb(30, 88, 165);
            dgvHistory.DefaultCellStyle.SelectionForeColor = Color.White;

            dgvHistory.Columns.Add("Time", "時間");
            dgvHistory.Columns.Add("Task", "任務類型");
            dgvHistory.Columns.Add("Status", "狀態");
            dgvHistory.Columns.Add("Detail", "摘要 / 輸出檔案");
            dgvHistory.Columns[0].FillWeight = 16;
            dgvHistory.Columns[1].FillWeight = 22;
            dgvHistory.Columns[2].FillWeight = 12;
            dgvHistory.Columns[3].FillWeight = 50;

            dgvHistory.CellDoubleClick += (s, e) =>
            {
                if (e.RowIndex < 0) return;
                string detail = Convert.ToString(dgvHistory.Rows[e.RowIndex].Cells[3].Value ?? "");
                if (File.Exists(detail)) Process.Start(new ProcessStartInfo(detail) { UseShellExecute = true });
                else if (Directory.Exists(detail)) Process.Start("explorer.exe", detail);
                else Process.Start("explorer.exe", OutputDir);
            };

            card.Controls.Add(dgvHistory);
            card.Controls.Add(topBar);
            page.Controls.Add(card);
            return page;
        }

        private void AddHistoryRecord(string task, string status, string detail)
        {
            try
            {
                Directory.CreateDirectory(DataDir);
                string cleanDetail = (detail ?? "").Replace("\t", " ").Replace("\r", " ").Replace("\n", " ");
                string line = string.Format("{0}\t{1}\t{2}\t{3}", DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss"), task, status, cleanDetail);
                File.AppendAllText(HistoryTsvPath, line + Environment.NewLine, Encoding.UTF8);
                if (IsHandleCreated) BeginInvoke(new Action(LoadHistoryTable));
            }
            catch { }
        }

        private void LoadHistoryTable()
        {
            if (dgvHistory == null) return;
            dgvHistory.Rows.Clear();
            if (!File.Exists(HistoryTsvPath))
            {
                string existingMp4 = Path.Combine(OutputDir, "MCI_3_3_CHE_12Scenes_5Min_MiniMaxH3_EN_UK.mp4");
                if (File.Exists(existingMp4))
                {
                    AddHistoryRecord("12幕 7分鐘 MiniMax-H3 戰報", "完成", existingMp4);
                    return;
                }
                return;
            }
            string[] lines = File.ReadAllLines(HistoryTsvPath, Encoding.UTF8);
            for (int i = lines.Length - 1; i >= 0; i--)
            {
                if (string.IsNullOrWhiteSpace(lines[i])) continue;
                string[] parts = lines[i].Split('\t');
                if (parts.Length >= 4) dgvHistory.Rows.Add(parts[0], parts[1], parts[2], parts[3]);
            }
        }

        private TabPage BuildTabCloudSettings()
        {
            var page = new TabPage("☁️ 雲端更新與系統設定") { BackColor = BgDark, Padding = new Padding(10) };
            var card = new Panel { Dock = DockStyle.Fill, BackColor = PanelBg, Padding = new Padding(16) };

            lblVersionInfo = new Label { Text = "目前安裝版本：v" + AppVersion + "（每次改版自動遞增語意版本號）", Font = new Font("Microsoft JhengHei UI", 11f, FontStyle.Bold), ForeColor = AccentGold, AutoSize = true, Location = new Point(16, 16) };

            var lblUp = new Label { Text = "雲端更新 Manifest URL (version.json)：", AutoSize = true, Location = new Point(16, 62) };
            txtUpdateUrl = new TextBox { Location = new Point(265, 58), Width = 620, BackColor = InputBg, ForeColor = TextLight, BorderStyle = BorderStyle.FixedSingle };

            var btnCheckUp = MakeMiniBtn("🔄 檢查並套用雲端更新", ChelseaBlue, 210);
            btnCheckUp.Height = 36; btnCheckUp.Location = new Point(16, 98);
            btnCheckUp.Click += (s, e) => CheckCloudUpdate();

            var lblPort = new Label { Text = "本機 ComfyUI Port：", AutoSize = true, Location = new Point(16, 164) };
            txtComfyPort = new TextBox { Location = new Point(165, 160), Width = 90, BackColor = InputBg, ForeColor = TextLight, BorderStyle = BorderStyle.FixedSingle, Text = "8189" };

            var lblGem = new Label { Text = "選填 Gemini API Key (僅供 Nano Banana 3 使用)：", AutoSize = true, Location = new Point(16, 206) };
            txtGeminiKey = new TextBox { Location = new Point(325, 202), Width = 460, BackColor = InputBg, ForeColor = TextLight, BorderStyle = BorderStyle.FixedSingle, UseSystemPasswordChar = true };

            var btnOpenChangelog = MakeMiniBtn("📜 查看版本紀錄 (CHANGELOG.md)", Color.FromArgb(48, 60, 88), 240);
            btnOpenChangelog.Height = 36; btnOpenChangelog.Location = new Point(16, 256);
            btnOpenChangelog.Click += (s, e) => Process.Start("notepad.exe", Path.Combine(ProjectRoot, "CHANGELOG.md"));

            var btnEditSources = MakeMiniBtn("📡 自訂日報消息來源 (sources.json)", AccentGreen, 260);
            btnEditSources.Height = 36; btnEditSources.Location = new Point(275, 256);
            btnEditSources.Click += (s, e) => Process.Start("notepad.exe", Path.Combine(DataDir, "sources.json"));

            var btnMinTray = MakeMiniBtn("🔽 最小化至右下角工具列圖示", Color.FromArgb(40, 88, 140), 235);
            btnMinTray.Height = 36; btnMinTray.Location = new Point(552, 256);
            btnMinTray.Click += (s, e) => { WindowState = FormWindowState.Minimized; };

            // AI Proofreader Engine Settings (Cloud / Local Model Selector)
            var sepPrf = new Label { Text = "─── 🤖 AI 校稿引擎設定（可切換雲端模型或本地模型，並指定本地模型名稱） ───", ForeColor = AccentCyan, Font = new Font("Microsoft JhengHei UI", 9.5f, FontStyle.Bold), AutoSize = true, Location = new Point(16, 312) };

            var lblProv = new Label { Text = "校稿引擎模式：", AutoSize = true, Location = new Point(16, 348) };
            cmbProofProvider = new ComboBox { Location = new Point(125, 344), Width = 285, DropDownStyle = ComboBoxStyle.DropDownList, BackColor = InputBg, ForeColor = TextLight };
            cmbProofProvider.Items.AddRange(new object[] {
                "本地規則（0成本免模型 · 預設）",
                "本地 AI 模型（Ollama / LM Studio）",
                "雲端 AI 模型（Gemini / OpenAI）"
            });
            cmbProofProvider.SelectedIndex = 0;

            var lblLocEp = new Label { Text = "本地 API 位址：", AutoSize = true, Location = new Point(428, 348) };
            txtLocalEndpoint = new TextBox { Location = new Point(535, 344), Width = 250, BackColor = InputBg, ForeColor = TextLight, BorderStyle = BorderStyle.FixedSingle, Text = "http://127.0.0.1:11434" };

            var lblLocM = new Label { Text = "選擇本地模型：", AutoSize = true, Location = new Point(16, 386) };
            cmbLocalModel = new ComboBox { Location = new Point(125, 382), Width = 310, DropDownStyle = ComboBoxStyle.DropDown, BackColor = InputBg, ForeColor = TextLight };
            cmbLocalModel.Items.AddRange(new object[] { "qwen2.5:7b", "qwen2.5:14b", "llama3.1:8b", "gemma2:9b", "deepseek-r1:8b" });
            cmbLocalModel.Text = "qwen2.5:7b";

            var btnScanLoc = MakeMiniBtn("🔄 掃描本地模型 (Ollama / LM Studio / GGUF)", ChelseaBlue, 310);
            btnScanLoc.Height = 28; btnScanLoc.Location = new Point(448, 381);
            btnScanLoc.Click += (s, e) => ScanLocalProofModels();

            var lblCldM = new Label { Text = "選擇雲端模型：", AutoSize = true, Location = new Point(16, 424) };
            cmbCloudModel = new ComboBox { Location = new Point(125, 420), Width = 220, DropDownStyle = ComboBoxStyle.DropDown, BackColor = InputBg, ForeColor = TextLight };
            cmbCloudModel.Items.AddRange(new object[] { "gemini-2.0-flash", "gemini-2.5-flash", "gemini-2.5-pro", "gpt-4o-mini", "gpt-4o" });
            cmbCloudModel.Text = "gemini-2.0-flash";

            var lblCldK = new Label { Text = "雲端 API Key (留空則沿用上方 Gemini Key)：", AutoSize = true, Location = new Point(360, 424) };
            txtCloudProofKey = new TextBox { Location = new Point(640, 420), Width = 245, BackColor = InputBg, ForeColor = TextLight, BorderStyle = BorderStyle.FixedSingle, UseSystemPasswordChar = true };

            var btnSaveProof = MakeMiniBtn("💾 儲存 AI 校稿引擎設定", AccentGreen, 220);
            btnSaveProof.Height = 34; btnSaveProof.Location = new Point(16, 460);
            btnSaveProof.Click += (s, e) => SaveProofConfig();

            card.Controls.AddRange(new Control[] {
                lblVersionInfo, lblUp, txtUpdateUrl, btnCheckUp, lblPort, txtComfyPort, lblGem, txtGeminiKey, btnOpenChangelog, btnEditSources, btnMinTray,
                sepPrf, lblProv, cmbProofProvider, lblLocEp, txtLocalEndpoint, lblLocM, cmbLocalModel, btnScanLoc, lblCldM, cmbCloudModel, lblCldK, txtCloudProofKey, btnSaveProof
            });
            page.Controls.Add(card);
            return page;
        }

        private Button MakeBtn(string text, Color bg, int h = 36, EventHandler onClick = null)
        {
            var b = new Button { Text = text, Dock = DockStyle.Top, Height = h, FlatStyle = FlatStyle.Flat, BackColor = bg, ForeColor = Color.White, Font = new Font("Microsoft JhengHei UI", 9.2f, FontStyle.Bold), Cursor = Cursors.Hand, Margin = new Padding(0, 3, 0, 3) };
            b.FlatAppearance.BorderSize = 0;
            if (onClick != null) b.Click += onClick;
            return b;
        }

        private Button MakeMiniBtn(string text, Color bg, int w)
        {
            var b = new Button { Text = text, Width = w, Height = 28, FlatStyle = FlatStyle.Flat, BackColor = bg, ForeColor = Color.White, Font = new Font("Microsoft JhengHei UI", 9f, FontStyle.Bold), Cursor = Cursors.Hand };
            b.FlatAppearance.BorderSize = 0;
            return b;
        }

        private TableLayoutPanel MakeTwoColRow(Button b1, Button b2)
        {
            var t = new TableLayoutPanel { Dock = DockStyle.Top, Height = b1.Height + 6, ColumnCount = 2, Padding = new Padding(0, 3, 0, 3) };
            t.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 50));
            t.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 50));
            b1.Dock = DockStyle.Fill; b2.Dock = DockStyle.Fill;
            t.Controls.Add(b1, 0, 0); t.Controls.Add(b2, 1, 0);
            return t;
        }

        private void LoadSavedConfigs()
        {
            try
            {
                if (File.Exists(VersionJsonPath))
                {
                    string vj = File.ReadAllText(VersionJsonPath, Encoding.UTF8);
                    var m = Regex.Match(vj, "\"update_url\"\\s*:\\s*\"([^\"]+)\"");
                    if (m.Success) txtUpdateUrl.Text = m.Groups[1].Value;
                }
                if (File.Exists(YtConfigPath))
                {
                    string yj = File.ReadAllText(YtConfigPath, Encoding.UTF8);
                    var mSec = Regex.Match(yj, "\"client_secrets\"\\s*:\\s*\"([^\"]*)\"");
                    var mPriv = Regex.Match(yj, "\"privacy\"\\s*:\\s*\"([^\"]*)\"");
                    var mTags = Regex.Match(yj, "\"default_tags\"\\s*:\\s*\"([^\"]*)\"");
                    var mTime = Regex.Match(yj, "\"schedule_time\"\\s*:\\s*\"([^\"]*)\"");
                    var mFetch = Regex.Match(yj, "\"daily_fetch_time\"\\s*:\\s*\"([^\"]*)\"");
                    var mBuild = Regex.Match(yj, "\"daily_build_time\"\\s*:\\s*\"([^\"]*)\"");
                    if (mSec.Success) txtYtSecrets.Text = mSec.Groups[1].Value.Replace("\\\\", "\\");
                    if (mPriv.Success && cmbYtPrivacy.Items.Contains(mPriv.Groups[1].Value)) cmbYtPrivacy.SelectedItem = mPriv.Groups[1].Value;
                    if (mTags.Success) txtYtTags.Text = mTags.Groups[1].Value;
                    if (mTime.Success) txtYtDailyTime.Text = mTime.Groups[1].Value;
                    if (mFetch.Success) txtDailyFetchTime.Text = mFetch.Groups[1].Value;
                    if (mBuild.Success) txtDailyBuildTime.Text = mBuild.Groups[1].Value;
                }
                if (File.Exists(ProofConfigPath))
                {
                    string pj = File.ReadAllText(ProofConfigPath, Encoding.UTF8);
                    var mProv = Regex.Match(pj, "\"provider\"\\s*:\\s*\"([^\"]*)\"");
                    var mLocM = Regex.Match(pj, "\"local_model\"\\s*:\\s*\"([^\"]*)\"");
                    var mLocE = Regex.Match(pj, "\"local_endpoint\"\\s*:\\s*\"([^\"]*)\"");
                    var mCldM = Regex.Match(pj, "\"cloud_model\"\\s*:\\s*\"([^\"]*)\"");
                    var mCldK = Regex.Match(pj, "\"cloud_api_key\"\\s*:\\s*\"([^\"]*)\"");
                    if (mProv.Success && cmbProofProvider != null)
                    {
                        string pv = mProv.Groups[1].Value;
                        cmbProofProvider.SelectedIndex = pv == "local_llm" ? 1 : (pv == "cloud_llm" ? 2 : 0);
                    }
                    if (mLocM.Success && cmbLocalModel != null) cmbLocalModel.Text = mLocM.Groups[1].Value;
                    if (mLocE.Success && txtLocalEndpoint != null) txtLocalEndpoint.Text = mLocE.Groups[1].Value;
                    if (mCldM.Success && cmbCloudModel != null) cmbCloudModel.Text = mCldM.Groups[1].Value;
                    if (mCldK.Success && txtCloudProofKey != null) txtCloudProofKey.Text = mCldK.Groups[1].Value;
                }
            }
            catch { }
        }

        private void ScanLocalProofModels()
        {
            // P2-10: Clearly separate API-ready models from disk-only GGUF files
            int apiFound = 0;
            int ggufFound = 0;
            string ep = txtLocalEndpoint.Text.Trim().TrimEnd('/');
            try
            {
                using (var wc = new WebClient { Encoding = Encoding.UTF8 })
                {
                    string url = ep.EndsWith("/v1") ? (ep + "/models") : (ep + "/api/tags");
                    string body = wc.DownloadString(url);
                    foreach (Match m in Regex.Matches(body, "\"(?:name|id)\"\\s*:\\s*\"([^\"]+)\""))
                    {
                        string modelName = m.Groups[1].Value;
                        if (!cmbLocalModel.Items.Contains(modelName))
                        {
                            cmbLocalModel.Items.Insert(0, modelName);
                            apiFound++;
                        }
                    }
                }
            }
            catch { }

            string[] scanDirs = { @"G:\MINI MAX", @"G:\ComfyUI\ComfyUI\models\text_encoders", @"G:\ComfyUI\ComfyUI\models\LLM" };
            foreach (string d in scanDirs)
            {
                if (!Directory.Exists(d)) continue;
                try
                {
                    foreach (string f in Directory.GetFiles(d, "*.gguf", SearchOption.AllDirectories))
                    {
                        string fn = Path.GetFileName(f);
                        if (fn.IndexOf("qwen", StringComparison.OrdinalIgnoreCase) >= 0 ||
                            fn.IndexOf("llama", StringComparison.OrdinalIgnoreCase) >= 0 ||
                            fn.IndexOf("gemma", StringComparison.OrdinalIgnoreCase) >= 0 ||
                            fn.IndexOf("deepseek", StringComparison.OrdinalIgnoreCase) >= 0)
                        {
                            string tagged = "[磁碟GGUF-需先啟動Server] " + fn;
                            if (!cmbLocalModel.Items.Contains(tagged))
                            {
                                cmbLocalModel.Items.Add(tagged);
                                ggufFound++;
                            }
                        }
                    }
                }
                catch { }
            }
            if (cmbLocalModel.Items.Count > 0 && apiFound > 0) cmbLocalModel.SelectedIndex = 0;
            AppendLog("掃描完成：API 已載入模型 " + apiFound + " 個｜磁碟 GGUF（需先啟動相容 Server）" + ggufFound + " 個。", AccentCyan);
        }

        private void SaveProofConfig()
        {
            string prov = cmbProofProvider.SelectedIndex == 1 ? "local_llm" : (cmbProofProvider.SelectedIndex == 2 ? "cloud_llm" : "local_rules");
            string cldKey = string.IsNullOrWhiteSpace(txtCloudProofKey.Text) ? txtGeminiKey.Text.Trim() : txtCloudProofKey.Text.Trim();
            Func<string, string> esc = v => (v ?? "").Replace("\\", "\\\\").Replace("\"", "\\\"");
            string json = "{\n" +
                "  \"provider\": \"" + esc(prov) + "\",\n" +
                "  \"cloud_model\": \"" + esc(cmbCloudModel.Text.Trim()) + "\",\n" +
                "  \"cloud_api_key\": \"" + esc(cldKey) + "\",\n" +
                "  \"cloud_base_url\": \"\",\n" +
                "  \"local_model\": \"" + esc(cmbLocalModel.Text.Trim()) + "\",\n" +
                "  \"local_endpoint\": \"" + esc(txtLocalEndpoint.Text.Trim()) + "\"\n}";
            File.WriteAllText(ProofConfigPath, json, new UTF8Encoding(false));
            AppendLog("已儲存 AI 校稿引擎設定（模式：" + prov + "｜本地：" + cmbLocalModel.Text.Trim() + "｜雲端：" + cmbCloudModel.Text.Trim() + "）", Color.LightGreen);
        }

        private void SaveYtConfig()
        {
            string escSec = txtYtSecrets.Text.Trim().Replace("\\", "\\\\").Replace("\"", "\\\"");
            string escTags = txtYtTags.Text.Trim().Replace("\"", "\\\"");
            string json = "{\n" +
                "  \"client_secrets\": \"" + escSec + "\",\n" +
                "  \"privacy\": \"" + cmbYtPrivacy.SelectedItem + "\",\n" +
                "  \"category_id\": \"17\",\n" +
                "  \"default_tags\": \"" + escTags + "\",\n" +
                "  \"daily_fetch_time\": \"" + txtDailyFetchTime.Text.Trim() + "\",\n" +
                "  \"daily_build_time\": \"" + txtDailyBuildTime.Text.Trim() + "\",\n" +
                "  \"schedule_time\": \"" + txtYtDailyTime.Text.Trim() + "\"\n}";
            File.WriteAllText(YtConfigPath, json, new UTF8Encoding(false));
            AppendLog("已儲存 YouTube API 設定至 " + YtConfigPath, Color.LightGreen);
        }

        private void UploadYoutubeNow()
        {
            SaveYtConfig();
            if (!File.Exists(txtYtVideoFile.Text))
            {
                MessageBox.Show("請先選擇要上傳的 .mp4 影片！", "提示", MessageBoxButtons.OK, MessageBoxIcon.Information);
                return;
            }
            string pub = string.IsNullOrWhiteSpace(txtYtPublishAt.Text) ? "" : string.Format(" --publish-at \"{0}\"", txtYtPublishAt.Text.Trim());
            string args = string.Format("\"{0}\" --video \"{1}\" --title \"{2}\" --privacy \"{3}\"{4}",
                YoutubePy, txtYtVideoFile.Text, txtYtTitle.Text.Replace("\"", ""), cmbYtPrivacy.SelectedItem, pub);
            RunProcess(PythonExe, args, "YouTube 上傳");
        }

        private void RegisterYoutubeDailySchedule(bool uninstall)
        {
            SaveYtConfig();
            string tFetch = txtDailyFetchTime.Text.Trim();
            string tBuild = txtDailyBuildTime.Text.Trim();
            string tUpload = txtYtDailyTime.Text.Trim();
            string tg = chkTelegram.Checked ? " --telegram" : "";
            string skipMd = (chkSkipMatchday != null && chkSkipMatchday.Checked) ? " --skip-matchday" : "";
            string ps = uninstall
                ? "Unregister-ScheduledTask -TaskName 'ChelseaDaily_1_Fetch','ChelseaDaily_2_Build','ChelseaDaily_3_UploadYT','ChelseaAutoYouTubeUpload' -Confirm:$false -ErrorAction SilentlyContinue; Write-Host '已移除每日三段排程 (抓消息/製作/上架YT)'"
                : string.Format(
                    "$s=New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 4);" +
                    "$a1=New-ScheduledTaskAction -Execute '{0}' -Argument '\"{1}\" --mode daily-report --once --dry-run{8}' -WorkingDirectory '{2}';" +
                    "Register-ScheduledTask -TaskName 'ChelseaDaily_1_Fetch' -Action $a1 -Trigger (New-ScheduledTaskTrigger -Daily -At '{4}') -Settings $s -Force | Out-Null;" +
                    "$a2=New-ScheduledTaskAction -Execute '{0}' -Argument '\"{1}\" --mode daily-report --once --build-only{7}{8}' -WorkingDirectory '{2}';" +
                    "Register-ScheduledTask -TaskName 'ChelseaDaily_2_Build' -Action $a2 -Trigger (New-ScheduledTaskTrigger -Daily -At '{5}') -Settings $s -Force | Out-Null;" +
                    "$a3=New-ScheduledTaskAction -Execute '{0}' -Argument '\"{3}\" --upload-latest --job-type daily --non-interactive' -WorkingDirectory '{2}';" +
                    "Register-ScheduledTask -TaskName 'ChelseaDaily_3_UploadYT' -Action $a3 -Trigger (New-ScheduledTaskTrigger -Daily -At '{6}') -Settings $s -Force | Out-Null;" +
                    "Write-Host '已註冊每日三段排程：1) {4} 抓取英國權威消息 -> 2) {5} 讀取第1段分鏡製作影片 -> 3) {6} 上架 daily 驗證影片（比賽日自動跳過）'",
                    PythonExe, WatcherPy, ProjectRoot, YoutubePy, tFetch, tBuild, tUpload, tg, skipMd);
            string encoded = Convert.ToBase64String(Encoding.Unicode.GetBytes(ps));
            RunProcess("powershell.exe", "-ExecutionPolicy Bypass -EncodedCommand " + encoded, uninstall ? "移除每日三段排程" : "註冊每日三段排程");
        }

        private void RunMediaStudio()
        {
            string task = cmbTaskType.SelectedIndex == 0 ? "image" : (cmbTaskType.SelectedIndex == 1 ? "video" : "audio");
            string prompt = txtStudioPrompt.Text.Trim().Replace("\"", "\\\"");
            if (string.IsNullOrWhiteSpace(prompt)) { MessageBox.Show("請輸入提示詞！"); return; }
            string model = cmbModel.SelectedItem.ToString();
            string refArg = string.IsNullOrWhiteSpace(txtRefFile.Text) ? "" : string.Format(" --ref-file \"{0}\"", txtRefFile.Text.Trim());
            string audioArg = (task == "video" && chkStudioAudio.Checked) ? " --with-audio" : "";
            string args = string.Format("\"{0}\" --task {1} --model \"{2}\" --prompt \"{3}\" --width {4} --height {5} --length {6} --steps {7} --duration {8} --port {9}{10}{11}",
                StudioPy, task, model, prompt, (int)numWidth.Value, (int)numHeight.Value, (int)numFrames.Value, (int)numSteps.Value, (int)numDuration.Value, txtComfyPort.Text.Trim(), refArg, audioArg);
            RunProcess(PythonExe, args, "AI 媒體工作室 (" + task + ")");
        }

        private void CheckCloudUpdate()
        {
            string url = txtUpdateUrl.Text.Trim();
            if (string.IsNullOrWhiteSpace(url) || url.Contains("YOUR_USER"))
            {
                AppendLog("請先在上方填入你自己的 GitHub / 雲端 version.json 網址再進行檢查。", AccentGold);
                return;
            }
            try
            {
                ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12;
                using (var wc = new WebClient { Encoding = Encoding.UTF8 })
                {
                    string remoteJson = wc.DownloadString(url);
                    var mVer = Regex.Match(remoteJson, "\"version\"\\s*:\\s*\"([^\"]+)\"");
                    var mDl = Regex.Match(remoteJson, "\"download_url\"\\s*:\\s*\"([^\"]+)\"");
                    if (!mVer.Success) { AppendLog("雲端 version.json 格式錯誤。", Color.OrangeRed); return; }
                    string remoteVer = mVer.Groups[1].Value;
                    string cleanRemote = Regex.Match(remoteVer, @"^\d+\.\d+\.\d+").Value;
                    string cleanLocal = Regex.Match(AppVersion, @"^\d+\.\d+\.\d+").Value;
                    if (!string.IsNullOrEmpty(cleanRemote) && new Version(cleanRemote) > new Version(cleanLocal))
                    {
                        AppendLog("發現雲端新版本 v" + remoteVer + "（目前 v" + AppVersion + "）！", Color.LightGreen);
                        if (mDl.Success && MessageBox.Show("發現新版本 v" + remoteVer + "，是否立即下載更新包？", "雲端更新", MessageBoxButtons.YesNo) == DialogResult.Yes)
                        {
                            string zipDest = Path.Combine(ProjectRoot, "update_v" + remoteVer + ".zip");
                            wc.DownloadFile(mDl.Groups[1].Value, zipDest);
                            AppendLog("已下載更新包至：" + zipDest + "，請解壓覆蓋並重啟程式。", Color.LightGreen);
                        }
                    }
                    else
                    {
                        AppendLog("目前 v" + AppVersion + " 已是最新版本（雲端版本：v" + remoteVer + "）。", AccentCyan);
                    }
                }
            }
            catch (Exception ex) { AppendLog("雲端更新檢查失敗：" + ex.Message, Color.OrangeRed); }
        }

        private void ToggleWatcher()
        {
            if (watcherProc != null && !watcherProc.HasExited)
            {
                try { watcherProc.Kill(); } catch { }
                watcherProc = null;
                btnToggleWatch.Text = "▶ 啟動雙模式自動監控 (ESPN + Inbox)";
                btnToggleWatch.BackColor = ChelseaBlue;
                SetStatus("待機中", AccentGold);
                AppendLog("已停止雙模式自動監控。", Color.Orange);
                return;
            }
            string tg = chkTelegram.Checked ? " --telegram" : "";
            watcherProc = RunProcess(PythonExe, string.Format("\"{0}\" --mode all{1}", WatcherPy, tg), "雙模式自動監控", true);
            if (watcherProc != null)
            {
                btnToggleWatch.Text = "⏹ 停止雙模式自動監控";
                btnToggleWatch.BackColor = DangerRed;
                SetStatus("雙模式監控中", Color.LightGreen);
            }
        }

        private void RunWatcherOneShot(string pyArgs, string label)
        {
            RunProcess(PythonExe, string.Format("\"{0}\" {1}", WatcherPy, pyArgs), label);
        }

        private void RunDaily(bool buildVideo)
        {
            string tg = chkTelegram.Checked ? " --telegram" : "";
            string dry = buildVideo ? "" : " --dry-run";
            var p = RunProcess(PythonExe, string.Format("\"{0}\" --mode daily-report --once{1}{2}", WatcherPy, dry, tg), buildVideo ? "今日日報 MiniMax 產片" : "今日日報抓取");
            if (!buildVideo && p != null)
            {
                p.Exited += (s, e) =>
                {
                    string todayTxt = Path.Combine(DailyDir, DateTime.Now.ToString("yyyyMMdd") + "_Chelsea_Daily_Report.txt");
                    if (File.Exists(todayTxt)) BeginInvoke(new Action(() => txtReportInput.Text = File.ReadAllText(todayTxt, Encoding.UTF8)));
                };
            }
        }

        private void RunStickmanPick()
        {
            using (var dlg = new OpenFileDialog { InitialDirectory = ArchiveDir, Filter = "分鏡 JSON (*_storyboard.json)|*_storyboard.json" })
            {
                if (dlg.ShowDialog() != DialogResult.OK) return;
                string stem = Path.GetFileNameWithoutExtension(dlg.FileName).Replace("_storyboard", "");
                string outMp4 = Path.Combine(OutputDir, stem + "_Stickman_EN_UK.mp4");
                RunProcess(PythonExe, string.Format("\"{0}\" --storyboard \"{1}\" --output \"{2}\"", StickmanPy, dlg.FileName, outMp4), "動態火柴人極速產片");
            }
        }

        private void ImportTxtAndRun()
        {
            using (var dlg = new OpenFileDialog { Filter = "文字檔 (*.txt)|*.txt" })
            {
                if (dlg.ShowDialog() != DialogResult.OK) return;
                string dest = Path.Combine(InboxDir, Path.GetFileName(dlg.FileName));
                File.Copy(dlg.FileName, dest, true);
                AppendLog("已匯入戰報至 inbox：" + dest, AccentCyan);
                if (watcherProc == null || watcherProc.HasExited)
                    RunWatcherOneShot("--mode watch-inbox --once" + (chkTelegram.Checked ? " --telegram" : ""), "Inbox MiniMax 產片");
            }
        }

        private void RunManualUrlPipeline(bool dryRun)
        {
            string urls = txtManualUrl.Text.Trim();
            if (string.IsNullOrWhiteSpace(urls) || urls == "https://...")
            {
                MessageBox.Show("請先貼上至少一個新聞網址（http:// 或 https://）！", "提示", MessageBoxButtons.OK, MessageBoxIcon.Information);
                return;
            }
            string engine = cmbUrlEngine.SelectedIndex == 1 ? "stickman" : "minimax";
            string tg = chkTelegram.Checked ? " --telegram" : "";
            string dry = dryRun ? " --dry-run" : "";
            string args = string.Format("\"{0}\" --urls \"{1}\" --engine {2}{3}{4}", UrlPipePy, urls.Replace("\"", ""), engine, tg, dry);
            RunProcess(PythonExe, args, dryRun ? "手動連結抓文與分鏡" : "手動連結自動產片 (" + engine + ")");
        }

        private void SavePasteAndRun()
        {
            string content = txtReportInput.Text.Trim();
            if (string.IsNullOrWhiteSpace(content) || content.StartsWith("在此貼上切爾西")) { MessageBox.Show("請先貼上戰報文字！"); return; }
            string dest = Path.Combine(InboxDir, "manual_" + DateTime.Now.ToString("yyyyMMdd_HHmmss") + ".txt");
            File.WriteAllText(dest, content, new UTF8Encoding(false));
            AppendLog("已存檔至 inbox：" + dest, AccentCyan);
            if (watcherProc == null || watcherProc.HasExited)
                RunWatcherOneShot("--mode watch-inbox --once" + (chkTelegram.Checked ? " --telegram" : ""), "手動戰報 MiniMax 產片");
        }

        private void RunSched(bool uninstall)
        {
            string flags = uninstall ? "-Uninstall" : (chkTelegram.Checked ? "-WithTelegram" : "");
            RunProcess("powershell.exe", string.Format("-ExecutionPolicy Bypass -File \"{0}\" {1}", InstallPs1, flags), uninstall ? "移除排程" : "安裝排程");
        }

        private void StartDualClock()
        {
            UpdateDualClock();
            clockTimer = new Timer { Interval = 1000 };
            clockTimer.Tick += (s, e) => UpdateDualClock();
            clockTimer.Start();
        }

        private void UpdateDualClock()
        {
            if (lblClocks == null) return;
            try
            {
                DateTime utc = DateTime.UtcNow;
                TimeZoneInfo ukTz = TimeZoneInfo.FindSystemTimeZoneById("GMT Standard Time");
                TimeZoneInfo twTz = TimeZoneInfo.FindSystemTimeZoneById("Taipei Standard Time");
                DateTime ukNow = TimeZoneInfo.ConvertTimeFromUtc(utc, ukTz);
                DateTime twNow = TimeZoneInfo.ConvertTimeFromUtc(utc, twTz);
                string ukAbbr = ukTz.IsDaylightSavingTime(ukNow) ? "BST" : "GMT";
                lblClocks.Text = string.Format("UK({0}): {1:MM/dd HH:mm:ss}  |  台北: {2:MM/dd HH:mm:ss}", ukAbbr, ukNow, twNow);
            }
            catch
            {
                lblClocks.Text = "台北: " + DateTime.Now.ToString("MM/dd HH:mm:ss");
            }
        }

        private void SetStatus(string text, Color col)
        {
            if (InvokeRequired) { BeginInvoke(new Action(() => SetStatus(text, col))); return; }
            lblStatus.Text = "● 狀態：" + text;
            lblStatus.ForeColor = col;
        }

        private void AppendLog(string line, Color? col = null)
        {
            if (string.IsNullOrEmpty(line)) return;
            if (InvokeRequired) { BeginInvoke(new Action(() => AppendLog(line, col))); return; }
            rtbLog.SelectionStart = rtbLog.TextLength;
            rtbLog.SelectionLength = 0;
            rtbLog.SelectionColor = col ?? Color.FromArgb(215, 232, 250);
            rtbLog.AppendText("[" + DateTime.Now.ToString("HH:mm:ss") + "] " + line + Environment.NewLine);
            rtbLog.ScrollToCaret();
        }

        private Process RunProcess(string fileName, string arguments, string label, bool isWatcher = false)
        {
            // P1-10: Prevent overlapping worker runs from double-clicks
            if (!isWatcher && workerProc != null && !workerProc.HasExited)
            {
                AppendLog("目前已有任務執行中，請等待結束後再啟動「" + label + "」。", AccentGold);
                MessageBox.Show("目前已有任務正在執行中，請等待該任務完成後再啟動新任務。", "任務執行中", MessageBoxButtons.OK, MessageBoxIcon.Information);
                return null;
            }
            try
            {
                var psi = new ProcessStartInfo
                {
                    FileName = fileName, Arguments = arguments, WorkingDirectory = ProjectRoot,
                    UseShellExecute = false, RedirectStandardOutput = true, RedirectStandardError = true,
                    CreateNoWindow = true, StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8
                };
                // P1-9: Force UTF-8 on Python child pipes (prevents cp950 mojibake on zh-TW Windows)
                psi.EnvironmentVariables["PYTHONUTF8"] = "1";
                psi.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
                // P2-2: Pass Gemini API Key via environment variable instead of process command line
                if (txtGeminiKey != null && !string.IsNullOrWhiteSpace(txtGeminiKey.Text))
                    psi.EnvironmentVariables["GEMINI_API_KEY"] = txtGeminiKey.Text.Trim();
                var p = new Process { StartInfo = psi, EnableRaisingEvents = true };
                p.OutputDataReceived += (s, e) => { if (e.Data != null) AppendLog(e.Data); };
                p.ErrorDataReceived += (s, e) => { if (e.Data != null) AppendLog(e.Data, Color.FromArgb(255, 165, 145)); };
                p.Exited += (s, e) =>
                {
                    AppendLog(string.Format("「{0}」結束 (ExitCode={1})", label, p.ExitCode), p.ExitCode == 0 ? Color.LightGreen : Color.OrangeRed);
                    AddHistoryRecord(label, p.ExitCode == 0 ? "成功" : "失敗(" + p.ExitCode + ")", OutputDir);
                    if (isWatcher)
                    {
                        BeginInvoke(new Action(() =>
                        {
                            btnToggleWatch.Text = "▶ 啟動雙模式自動監控 (ESPN + Inbox)";
                            btnToggleWatch.BackColor = ChelseaBlue;
                            SetStatus("待機中", AccentGold);
                        }));
                    }
                };
                p.Start();
                p.BeginOutputReadLine();
                p.BeginErrorReadLine();
                if (!isWatcher) workerProc = p;
                AppendLog("已啟動「" + label + "」...", AccentGold);
                return p;
            }
            catch (Exception ex) { AppendLog("啟動失敗 (" + label + ")：" + ex.Message, Color.OrangeRed); return null; }
        }

        private void MainForm_FormClosing(object sender, FormClosingEventArgs e)
        {
            if (trayIcon != null) trayIcon.Visible = false;
            if (watcherProc != null && !watcherProc.HasExited) { try { watcherProc.Kill(); } catch { } }
        }

        [STAThread]
        public static void Main()
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            try
            {
                Application.Run(new MainForm());
            }
            catch (Exception ex)
            {
                MessageBox.Show("啟動錯誤：\n" + ex.ToString(), "CFCGAMESETBOT v" + AppVersion, MessageBoxButtons.OK, MessageBoxIcon.Error);
            }
        }
    }
}
