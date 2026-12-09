// Picture2SVG Official Windows Setup Installer (Dark Studio Theme, Bilingual EN/ZH)
// Compiles with built-in Windows .NET csc.exe into a single self-contained Picture2SVG-Setup.exe.

using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Windows.Forms;

[assembly: AssemblyTitle("Picture2SVG Setup")]
[assembly: AssemblyProduct("Picture2SVG")]
[assembly: AssemblyDescription("Picture2SVG Windows Installer")]
[assembly: AssemblyVersion("0.9.2.2")]

namespace Picture2SVGSetup
{
    public class SetupForm : Form
    {
        private bool isZh = false;
        private Label lblTitle;
        private Label lblSub;
        private Label lblDesc;
        private Label lblDirTitle;
        private TextBox txtDir;
        private Button btnBrowse;
        private CheckBox chkDesktop;
        private CheckBox chkStartMenu;
        private CheckBox chkLaunch;
        private ProgressBar progBar;
        private Label lblStatus;
        private Button btnInstall;
        private Button btnLang;
        private Button btnCancel;

        public SetupForm()
        {
            this.Text = "Picture2SVG Setup";
            this.Size = new Size(600, 440);
            this.FormBorderStyle = FormBorderStyle.FixedDialog;
            this.MaximizeBox = false;
            this.StartPosition = FormStartPosition.CenterScreen;
            this.BackColor = Color.FromArgb(11, 15, 25);
            this.ForeColor = Color.FromArgb(226, 232, 240);
            this.Font = new Font("Segoe UI", 9.5f, FontStyle.Regular);

            try {
                this.Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            } catch {}

            // Header Panel
            Panel header = new Panel();
            header.Dock = DockStyle.Top;
            header.Height = 84;
            header.BackColor = Color.FromArgb(17, 23, 38);
            this.Controls.Add(header);

            PictureBox picLogo = new PictureBox();
            picLogo.Size = new Size(52, 52);
            picLogo.Location = new Point(22, 16);
            picLogo.SizeMode = PictureBoxSizeMode.Zoom;
            try {
                picLogo.Image = Icon.ExtractAssociatedIcon(Application.ExecutablePath).ToBitmap();
            } catch {}
            header.Controls.Add(picLogo);

            lblTitle = new Label();
            lblTitle.Location = new Point(86, 16);
            lblTitle.Size = new Size(360, 28);
            lblTitle.Font = new Font("Segoe UI", 15f, FontStyle.Bold);
            lblTitle.ForeColor = Color.FromArgb(248, 250, 252);
            header.Controls.Add(lblTitle);

            lblSub = new Label();
            lblSub.Location = new Point(88, 46);
            lblSub.Size = new Size(380, 22);
            lblSub.Font = new Font("Segoe UI", 9f, FontStyle.Bold);
            lblSub.ForeColor = Color.FromArgb(56, 189, 248);
            header.Controls.Add(lblSub);

            btnLang = new Button();
            btnLang.Size = new Size(92, 30);
            btnLang.Location = new Point(474, 26);
            btnLang.FlatStyle = FlatStyle.Flat;
            btnLang.BackColor = Color.FromArgb(23, 32, 51);
            btnLang.ForeColor = Color.FromArgb(147, 197, 253);
            btnLang.FlatAppearance.BorderColor = Color.FromArgb(38, 53, 84);
            btnLang.Font = new Font("Segoe UI", 9f, FontStyle.Bold);
            btnLang.Click += (s, e) => { isZh = !isZh; ApplyLanguage(); };
            header.Controls.Add(btnLang);

            // Body controls
            lblDesc = new Label();
            lblDesc.Location = new Point(24, 98);
            lblDesc.Size = new Size(540, 52);
            lblDesc.ForeColor = Color.FromArgb(148, 163, 184);
            this.Controls.Add(lblDesc);

            lblDirTitle = new Label();
            lblDirTitle.Location = new Point(24, 156);
            lblDirTitle.Size = new Size(400, 22);
            lblDirTitle.Font = new Font("Segoe UI", 9.5f, FontStyle.Bold);
            lblDirTitle.ForeColor = Color.FromArgb(226, 232, 240);
            this.Controls.Add(lblDirTitle);

            string defaultDir = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "Programs", "Picture2SVG");

            txtDir = new TextBox();
            txtDir.Location = new Point(24, 182);
            txtDir.Size = new Size(442, 28);
            txtDir.BackColor = Color.FromArgb(19, 27, 46);
            txtDir.ForeColor = Color.FromArgb(241, 245, 249);
            txtDir.BorderStyle = BorderStyle.FixedSingle;
            txtDir.Text = defaultDir;
            this.Controls.Add(txtDir);

            btnBrowse = new Button();
            btnBrowse.Location = new Point(476, 180);
            btnBrowse.Size = new Size(90, 29);
            btnBrowse.FlatStyle = FlatStyle.Flat;
            btnBrowse.BackColor = Color.FromArgb(30, 41, 59);
            btnBrowse.ForeColor = Color.FromArgb(226, 232, 240);
            btnBrowse.FlatAppearance.BorderColor = Color.FromArgb(51, 65, 85);
            btnBrowse.Click += OnBrowse;
            this.Controls.Add(btnBrowse);

            chkDesktop = new CheckBox();
            chkDesktop.Location = new Point(26, 224);
            chkDesktop.Size = new Size(520, 24);
            chkDesktop.Checked = true;
            chkDesktop.ForeColor = Color.FromArgb(203, 213, 225);
            this.Controls.Add(chkDesktop);

            chkStartMenu = new CheckBox();
            chkStartMenu.Location = new Point(26, 252);
            chkStartMenu.Size = new Size(520, 24);
            chkStartMenu.Checked = true;
            chkStartMenu.ForeColor = Color.FromArgb(203, 213, 225);
            this.Controls.Add(chkStartMenu);

            chkLaunch = new CheckBox();
            chkLaunch.Location = new Point(26, 280);
            chkLaunch.Size = new Size(520, 24);
            chkLaunch.Checked = true;
            chkLaunch.ForeColor = Color.FromArgb(56, 189, 248);
            chkLaunch.Font = new Font("Segoe UI", 9.5f, FontStyle.Bold);
            this.Controls.Add(chkLaunch);

            progBar = new ProgressBar();
            progBar.Location = new Point(24, 316);
            progBar.Size = new Size(542, 14);
            progBar.Minimum = 0;
            progBar.Maximum = 100;
            progBar.Value = 0;
            this.Controls.Add(progBar);

            lblStatus = new Label();
            lblStatus.Location = new Point(24, 334);
            lblStatus.Size = new Size(542, 20);
            lblStatus.ForeColor = Color.FromArgb(148, 163, 184);
            this.Controls.Add(lblStatus);

            btnInstall = new Button();
            btnInstall.Location = new Point(336, 358);
            btnInstall.Size = new Size(134, 34);
            btnInstall.FlatStyle = FlatStyle.Flat;
            btnInstall.BackColor = Color.FromArgb(37, 99, 235);
            btnInstall.ForeColor = Color.White;
            btnInstall.FlatAppearance.BorderColor = Color.FromArgb(56, 189, 248);
            btnInstall.Font = new Font("Segoe UI", 10f, FontStyle.Bold);
            btnInstall.Click += OnInstall;
            this.Controls.Add(btnInstall);

            btnCancel = new Button();
            btnCancel.Location = new Point(478, 358);
            btnCancel.Size = new Size(88, 34);
            btnCancel.FlatStyle = FlatStyle.Flat;
            btnCancel.BackColor = Color.FromArgb(30, 41, 59);
            btnCancel.ForeColor = Color.FromArgb(203, 213, 225);
            btnCancel.FlatAppearance.BorderColor = Color.FromArgb(51, 65, 85);
            btnCancel.Click += (s, e) => this.Close();
            this.Controls.Add(btnCancel);

            ApplyLanguage();
        }

        private void ApplyLanguage()
        {
            if (isZh)
            {
                this.Text = "Picture2SVG 安装向导 v0.9.2.2";
                lblTitle.Text = "Picture2SVG 安装向导";
                lblSub.Text = "AI 矢量重绘与分层工作台 · 基于 Baidu Unlimited-SVG";
                btnLang.Text = "中文 / EN";
                lblDesc.Text = "请选择安装目录。安装完成后首次启动软件，将通过新手引导教程指引您在「设置」中根据硬件配置从官方仓库下载运行环境 (CPU / NVIDIA CUDA) 与模型权重。";
                lblDirTitle.Text = "安装目录 (Installation Directory):";
                btnBrowse.Text = "浏览...";
                chkDesktop.Text = "创建桌面快捷方式 (Desktop Shortcut)";
                chkStartMenu.Text = "创建开始菜单快捷方式 (Start Menu Shortcut)";
                chkLaunch.Text = "安装完成后立即启动 Picture2SVG（进入新手配置教程）";
                lblStatus.Text = "准备就绪，点击「立即安装」开始。";
                btnInstall.Text = "立即安装";
                btnCancel.Text = "取消";
            }
            else
            {
                this.Text = "Picture2SVG Setup Wizard v0.9.2.2";
                lblTitle.Text = "Picture2SVG Setup Wizard";
                lblSub.Text = "AI Vectorizer & Layer Studio · Powered by Baidu Unlimited-SVG";
                btnLang.Text = "EN / 中文";
                lblDesc.Text = "Select an installation folder. On first launch, an interactive onboarding tutorial will guide you to download the official PyTorch runtime (CPU or NVIDIA CUDA) and model weights in Settings.";
                lblDirTitle.Text = "Installation Directory:";
                btnBrowse.Text = "Browse...";
                chkDesktop.Text = "Create Desktop Shortcut";
                chkStartMenu.Text = "Create Start Menu Shortcut";
                chkLaunch.Text = "Launch Picture2SVG after installation (Start Onboarding Guide)";
                lblStatus.Text = "Ready to install.";
                btnInstall.Text = "Install Now";
                btnCancel.Text = "Cancel";
            }
        }

        private void OnBrowse(object sender, EventArgs e)
        {
            using (FolderBrowserDialog fbd = new FolderBrowserDialog())
            {
                fbd.SelectedPath = txtDir.Text;
                fbd.Description = isZh ? "选择 Picture2SVG 安装目录" : "Select installation directory for Picture2SVG";
                if (fbd.ShowDialog() == DialogResult.OK && !string.IsNullOrWhiteSpace(fbd.SelectedPath))
                {
                    string p = fbd.SelectedPath;
                    if (!p.EndsWith("Picture2SVG", StringComparison.OrdinalIgnoreCase))
                        p = Path.Combine(p, "Picture2SVG");
                    txtDir.Text = p;
                }
            }
        }

        private static void CreateShortcut(string lnkPath, string targetExe, string workDir, string desc)
        {
            try
            {
                Type t = Type.GetTypeFromProgID("WScript.Shell");
                if (t == null) return;
                dynamic shell = Activator.CreateInstance(t);
                dynamic sc = shell.CreateShortcut(lnkPath);
                sc.TargetPath = targetExe;
                sc.WorkingDirectory = workDir;
                sc.Description = desc;
                sc.IconLocation = targetExe + ",0";
                sc.Save();
            }
            catch {}
        }

        private static void ExtractResource(string resName, string outPath)
        {
            using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream(resName))
            {
                if (s == null) throw new Exception("Missing payload resource: " + resName);
                using (FileStream fs = new FileStream(outPath, FileMode.Create, FileAccess.Write))
                {
                    byte[] buf = new byte[1024 * 256];
                    int r;
                    while ((r = s.Read(buf, 0, buf.Length)) > 0)
                        fs.Write(buf, 0, r);
                }
            }
        }

        private void OnInstall(object sender, EventArgs e)
        {
            string targetDir = txtDir.Text.Trim();
            if (string.IsNullOrEmpty(targetDir)) return;

            try
            {
                btnInstall.Enabled = false;
                btnBrowse.Enabled = false;
                progBar.Value = 10;
                lblStatus.Text = isZh ? "正在创建安装目录..." : "Creating installation directory...";
                Application.DoEvents();

                Directory.CreateDirectory(targetDir);

                string targetExe = Path.Combine(targetDir, "Picture2SVG.exe");
                progBar.Value = 35;
                lblStatus.Text = isZh ? "正在释放单文件主程序 Picture2SVG.exe..." : "Extracting single-file Picture2SVG.exe...";
                Application.DoEvents();

                ExtractResource("Picture2SVG.exe", targetExe);
                try { ExtractResource("LICENSE", Path.Combine(targetDir, "LICENSE.txt")); } catch {}
                try { ExtractResource("NOTICE", Path.Combine(targetDir, "NOTICE.txt")); } catch {}

                progBar.Value = 80;
                lblStatus.Text = isZh ? "正在创建快捷方式..." : "Creating shortcuts...";
                Application.DoEvents();

                if (chkDesktop.Checked)
                {
                    string desk = Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
                    CreateShortcut(Path.Combine(desk, "Picture2SVG.lnk"), targetExe, targetDir, "Picture2SVG — AI Vectorizer");
                }
                if (chkStartMenu.Checked)
                {
                    string sm = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), "Picture2SVG");
                    Directory.CreateDirectory(sm);
                    CreateShortcut(Path.Combine(sm, "Picture2SVG.lnk"), targetExe, targetDir, "Picture2SVG — AI Vectorizer");
                }

                progBar.Value = 100;
                lblStatus.Text = isZh ? "● 安装完成！" : "● Installation Complete!";
                Application.DoEvents();

                if (chkLaunch.Checked)
                {
                    ProcessStartInfo psi = new ProcessStartInfo(targetExe);
                    psi.WorkingDirectory = targetDir;
                    psi.UseShellExecute = true;
                    Process.Start(psi);
                }
                else
                {
                    MessageBox.Show(
                        isZh ? ("Picture2SVG 已成功安装至：\n" + targetDir) : ("Picture2SVG has been installed to:\n" + targetDir),
                        "Picture2SVG Setup", MessageBoxButtons.OK, MessageBoxIcon.Information);
                }
                this.Close();
            }
            catch (Exception ex)
            {
                btnInstall.Enabled = true;
                btnBrowse.Enabled = true;
                MessageBox.Show(ex.Message, "Install Error", MessageBoxButtons.OK, MessageBoxIcon.Error);
            }
        }

        [STAThread]
        public static void Main(string[] args)
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new SetupForm());
        }
    }
}
