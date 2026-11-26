// Ask Contoso: the Windows app. A plain window (WPF, .NET Framework 4.8, nothing to install) that asks the file
// agent on the file server and shows the answer with the file and the page. Signed in with Windows: the request
// carries the person's Kerberos ticket, as Explorer does for the shares. No browser anywhere.
//
//   AskContoso.exe                              ask across everything the person may open
//   AskContoso.exe "\\fs1\Projects\...\Drawings" ask inside that folder (Explorer's right-click: "Ask Contoso about this folder")
//   AskContoso.exe "\\fs1\...\Scan_0042.pdf"     ask about one file
//   AskContoso.exe --here                        the folder of the Explorer window in front (the Ctrl+Alt+A shortcut)
//   --url http://fs1:8080                        the file agent (default: HKLM\SOFTWARE\Contoso\Ask Contoso\Url, else http://fs1:8080)
//
// Built by client\build.ps1 with the C# compiler that ships in Windows (C# 5: no string interpolation here).
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Net.Http;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Shapes;
using Microsoft.Win32;

static class Program
{
    [STAThread]
    static void Main(string[] args)
    {
        var app = new Application();
        app.ShutdownMode = ShutdownMode.OnMainWindowClose;
        var w = new MainWindow(args);
        app.Run(w);
    }
}

// --- JSON, loosely: dictionaries, lists, strings and numbers, as the agent sends them --------------------------------
static class J
{
    static readonly JavaScriptSerializer ser = new JavaScriptSerializer { MaxJsonLength = int.MaxValue };
    public static object Parse(string s) { return ser.DeserializeObject(s); }
    public static string Stringify(object o) { return ser.Serialize(o); }
    public static Dictionary<string, object> D(object o) { return (o as Dictionary<string, object>) ?? new Dictionary<string, object>(); }
    public static object[] L(object o) { return (o as object[]) ?? new object[0]; }
    public static object G(Dictionary<string, object> d, string k) { object v; return d != null && d.TryGetValue(k, out v) ? v : null; }
    public static string S(Dictionary<string, object> d, string k) { var v = G(d, k); return v == null ? "" : Convert.ToString(v, CultureInfo.InvariantCulture); }
    public static double N(Dictionary<string, object> d, string k) { var v = G(d, k); try { return v == null ? 0 : Convert.ToDouble(v, CultureInfo.InvariantCulture); } catch { return 0; } }
    public static bool B(Dictionary<string, object> d, string k) { var v = G(d, k); return v is bool && (bool)v; }
}

// --- the file agent -----------------------------------------------------------------------------------------------------
class Api
{
    public readonly string Url;
    readonly HttpClient http;

    public Api(string url)
    {
        Url = url.TrimEnd('/');
        // UseDefaultCredentials: the signed-in person's Windows identity, Negotiate (Kerberos to fs1), no password anywhere
        var h = new HttpClientHandler { UseDefaultCredentials = true, PreAuthenticate = true };
        http = new HttpClient(h);
        http.Timeout = TimeSpan.FromSeconds(900);
    }

    public async Task<Dictionary<string, object>> Get(string path)
    {
        var r = await http.GetAsync(Url + path);
        var body = await r.Content.ReadAsStringAsync();
        return Reply(r, body);
    }

    public async Task<Dictionary<string, object>> Post(string path, object payload)
    {
        var content = new StringContent(J.Stringify(payload), Encoding.UTF8, "application/json");
        var r = await http.PostAsync(Url + path, content);
        var body = await r.Content.ReadAsStringAsync();
        return Reply(r, body);
    }

    static Dictionary<string, object> Reply(HttpResponseMessage r, string body)
    {
        Dictionary<string, object> d = null;
        try { d = J.D(J.Parse(body)); } catch { }
        if (!r.IsSuccessStatusCode)
        {
            var msg = d != null && d.ContainsKey("error") ? J.S(d, "error") : ((int)r.StatusCode + " " + r.ReasonPhrase);
            if ((int)r.StatusCode == 401) msg = "Windows sign-in did not happen (" + msg + ")";
            throw new Exception(msg);
        }
        return d ?? new Dictionary<string, object>();
    }
}

// --- where Explorer was: a UNC path for the agent -----------------------------------------------------------------------
static class Where
{
    [DllImport("mpr.dll", CharSet = CharSet.Unicode)]
    static extern int WNetGetConnection(string localName, StringBuilder remoteName, ref int length);
    delegate bool EnumProc(IntPtr h, IntPtr l);
    [DllImport("user32.dll")]
    static extern bool EnumWindows(EnumProc f, IntPtr l);
    [DllImport("user32.dll")]
    static extern bool IsWindowVisible(IntPtr h);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern int GetClassName(IntPtr h, StringBuilder s, int n);

    // X:\folder on a mapped drive -> \\server\share\folder; a UNC path as it is; a local path as it is (the agent says no)
    public static string Unc(string path)
    {
        var p = (path ?? "").Trim().Trim('"');
        if (p.Length >= 2 && p[1] == ':')
        {
            try
            {
                if (new DriveInfo(p.Substring(0, 2)).DriveType == DriveType.Network)
                {
                    var sb = new StringBuilder(1024); int n = sb.Capacity;
                    if (WNetGetConnection(p.Substring(0, 2), sb, ref n) == 0)
                        return sb.ToString().TrimEnd('\\') + p.Substring(2);
                }
            }
            catch { }
        }
        return p;
    }

    // The folder shown by the Explorer window nearest the front: top-level windows come in z-order, the first one of
    // Explorer's class is it, and Shell.Application knows which folder each Explorer window shows.
    public static string ExplorerInFront()
    {
        try
        {
            long top = 0;
            var cls = new StringBuilder(64);
            EnumWindows((h, l) =>
            {
                if (!IsWindowVisible(h)) return true;
                cls.Length = 0; GetClassName(h, cls, cls.Capacity);
                if (cls.ToString() != "CabinetWClass") return true;
                top = h.ToInt64(); return false;
            }, IntPtr.Zero);
            if (top == 0) return null;
            dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("Shell.Application"));
            dynamic wins = shell.Windows();
            int n = Convert.ToInt32(wins.Count);
            for (int i = 0; i < n; i++)
            {
                try
                {
                    dynamic w = wins.Item(i);
                    if (w == null || Convert.ToInt64(w.HWND) != top) continue;
                    string url = Convert.ToString(w.LocationURL);
                    if (string.IsNullOrEmpty(url)) continue;
                    return new Uri(url).LocalPath;
                }
                catch { }
            }
        }
        catch { }
        return null;
    }
}

// --- the window --------------------------------------------------------------------------------------------------------
class MainWindow : Window
{
    static readonly Brush BG = Hex("#f6f7f9"), CARD = Hex("#ffffff"), INK = Hex("#1d2330"), MUTE = Hex("#6b7280"), LINE = Hex("#e5e7eb"),
                          ACCENT = Hex("#2f5bea"), OK = Hex("#11845b"), OKBG = Hex("#e7f6ee"), NO = Hex("#b42318"), NOBG = Hex("#fdecea"),
                          SOFT = Hex("#eef2ff"), AMBERBG = Hex("#fff7ed"), AMBER = Hex("#9a3412");
    static readonly FontFamily UI = new FontFamily("Segoe UI"), MONO = new FontFamily("Consolas");
    static readonly Dictionary<string, string> DEPT = new Dictionary<string, string> {
        { "Projects", "#2f5bea" }, { "Marketing", "#b4237a" }, { "Sales", "#0e7c66" }, { "HR", "#b45309" }, { "Finance", "#6d28d9" },
        { "Legal", "#334155" }, { "Executive", "#111827" }, { "IT", "#0369a1" } };
    static readonly string[] EXAMPLES = {
        "Hey, where is that blueprint that was referring to speakers?", "What minimum margin did the board approve for the Ashdod bid?",
        "Where is the drawing of the CCTV camera layout?", "Can I fly business class?",
        "\u05D0\u05D9\u05E4\u05D4 \u05D0\u05D9\u05E9\u05D5\u05E8 \u05D4\u05D4\u05E2\u05E1\u05E7\u05D4 \u05E9\u05DC \u05D7\u05E0\u05D4 \u05E8\u05D5\u05D6\u05DF?",
        "\u0643\u0645 \u062C\u0647\u0627\u0632 X200 \u0637\u0644\u0628\u062A \u0627\u0644\u062C\u0644\u064A\u0644 \u0644\u0644\u0645\u0646\u062A\u062C\u0627\u062A \u0627\u0644\u0637\u0627\u0632\u062C\u0629\u061F" };

    readonly Api api;
    string scope;                       // the UNC path asked about, or null
    bool scopeBad;                      // a path the agent does not have (a local folder)
    string model = "gemma4:e4b-it-qat";
    bool busy;
    Border idbar, scopeBar;
    TextBlock idAv, idName, idRole, idPc, idAccess, scopeText, scopeSide, status;
    TextBox q;
    Button go;
    WrapPanel chips;
    StackPanel results;

    public MainWindow(string[] args)
    {
        string url = null, path = null, first = null; bool here = false;
        for (int i = 0; i < args.Length; i++)
        {
            if (args[i] == "--url" && i + 1 < args.Length) url = args[++i];
            else if (args[i] == "--ask" && i + 1 < args.Length) first = args[++i];      // ask this at once (tests, filming)
            else if (args[i] == "--here") here = true;
            else if (!args[i].StartsWith("--")) path = args[i];
        }
        double zoom = 1.0;
        try
        {
            using (var k = Registry.LocalMachine.OpenSubKey(@"SOFTWARE\Contoso\Ask Contoso"))
            {
                if (k != null)
                {
                    if (url == null) url = k.GetValue("Url") as string;
                    double z; if (double.TryParse(Convert.ToString(k.GetValue("Zoom")), NumberStyles.Float, CultureInfo.InvariantCulture, out z) && z > 0.5 && z < 3) zoom = z;
                }
            }
        }
        catch { }
        for (int i = 0; i + 1 < args.Length; i++) if (args[i] == "--zoom") double.TryParse(args[i + 1], NumberStyles.Float, CultureInfo.InvariantCulture, out zoom);
        if (string.IsNullOrEmpty(url)) url = Environment.GetEnvironmentVariable("ASKCONTOSO_URL");
        if (string.IsNullOrEmpty(url)) url = "http://fs1:8080";
        api = new Api(url);
        if (path == null && here) path = Where.ExplorerInFront();
        if (path != null) scope = Where.Unc(path);

        Title = "Ask Contoso";
        var area = SystemParameters.WorkArea;
        Width = Math.Min(880 * zoom, area.Width - 40); Height = Math.Min(780 * zoom, area.Height - 40); MinWidth = 560; MinHeight = 440;
        Background = BG; FontFamily = UI; FontSize = 15; Foreground = INK;
        WindowStartupLocation = WindowStartupLocation.CenterScreen;
        UseLayoutRounding = true;
        TextOptions.SetTextFormattingMode(this, TextFormattingMode.Display);
        var content = (FrameworkElement)Build();
        if (zoom != 1.0) content.LayoutTransform = new ScaleTransform(zoom, zoom);      // the filmed demo: bigger text
        Content = content;
        Loaded += async (s, e) => { q.Focus(); await SignIn(); if (first != null) { q.Text = first; await Ask(first); } };
    }

    // --- layout ---
    UIElement Build()
    {
        var root = new Grid();
        root.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        root.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        root.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        root.RowDefinitions.Add(new RowDefinition { Height = new GridLength(1, GridUnitType.Star) });

        // who is asking: name, title, department and office from Active Directory, the PC, what they may open
        idbar = new Border { Background = ACCENT, Padding = new Thickness(22, 14, 22, 14) };
        var ig = new Grid();
        ig.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
        ig.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        ig.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
        var av = new Grid { Width = 54, Height = 54, Margin = new Thickness(0, 0, 16, 0) };
        av.Children.Add(new Ellipse { Fill = new SolidColorBrush(Color.FromArgb(56, 255, 255, 255)), Stroke = new SolidColorBrush(Color.FromArgb(140, 255, 255, 255)), StrokeThickness = 2 });
        idAv = new TextBlock { Foreground = Brushes.White, FontSize = 20, FontWeight = FontWeights.SemiBold, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
        av.Children.Add(idAv);
        ig.Children.Add(av);
        var who = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
        idName = new TextBlock { Foreground = Brushes.White, FontSize = 24, FontWeight = FontWeights.Bold, Text = "Ask Contoso" };
        idRole = new TextBlock { Foreground = new SolidColorBrush(Color.FromArgb(236, 255, 255, 255)), FontSize = 15, Text = "signing in with Windows\u2026" };
        who.Children.Add(idName); who.Children.Add(idRole);
        Grid.SetColumn(who, 1); ig.Children.Add(who);
        var side = new StackPanel { VerticalAlignment = VerticalAlignment.Center, HorizontalAlignment = HorizontalAlignment.Right };
        idPc = new TextBlock { Foreground = Brushes.White, FontSize = 14, FontWeight = FontWeights.Bold, TextAlignment = TextAlignment.Right };
        idAccess = new TextBlock { Foreground = new SolidColorBrush(Color.FromArgb(236, 255, 255, 255)), FontSize = 13, TextAlignment = TextAlignment.Right, TextWrapping = TextWrapping.Wrap, MaxWidth = 360 };
        side.Children.Add(idPc); side.Children.Add(idAccess);
        Grid.SetColumn(side, 2); ig.Children.Add(side);
        idbar.Child = ig;
        root.Children.Add(idbar);

        // where: the folder or file Explorer was in
        scopeBar = new Border { Background = SOFT, BorderBrush = LINE, BorderThickness = new Thickness(0, 0, 0, 1), Padding = new Thickness(22, 9, 22, 9), Visibility = Visibility.Collapsed };
        var sg = new Grid();
        sg.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        sg.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
        sg.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
        scopeText = new TextBlock { FontSize = 14, TextTrimming = TextTrimming.CharacterEllipsis, VerticalAlignment = VerticalAlignment.Center };
        sg.Children.Add(scopeText);
        scopeSide = new TextBlock { FontSize = 13, Foreground = MUTE, Margin = new Thickness(14, 0, 14, 0), VerticalAlignment = VerticalAlignment.Center };
        Grid.SetColumn(scopeSide, 1); sg.Children.Add(scopeSide);
        var whole = LinkButton("Whole server");
        whole.Click += (s, e) => { scope = null; scopeBad = false; scopeBar.Visibility = Visibility.Collapsed; chips.Visibility = Visibility.Visible; Title = "Ask Contoso"; };
        Grid.SetColumn(whole, 2); sg.Children.Add(whole);
        scopeBar.Child = sg;
        Grid.SetRow(scopeBar, 1); root.Children.Add(scopeBar);

        // the question
        var panel = new Border { Background = CARD, BorderBrush = LINE, BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(12), Margin = new Thickness(22, 18, 22, 0), Padding = new Thickness(14) };
        var ps = new StackPanel();
        var ask = new Grid();
        ask.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        ask.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
        q = new TextBox { FontSize = 18, Padding = new Thickness(12, 9, 12, 9), BorderBrush = LINE, BorderThickness = new Thickness(1), Background = CARD, VerticalContentAlignment = VerticalAlignment.Center };
        q.TextChanged += (s, e) => { q.FlowDirection = Dir(q.Text); };
        q.KeyDown += async (s, e) => { if (e.Key == Key.Enter) { e.Handled = true; await Ask(q.Text); } };
        ask.Children.Add(q);
        go = new Button { Content = "Ask", FontSize = 16, FontWeight = FontWeights.SemiBold, Foreground = Brushes.White, Background = ACCENT, BorderThickness = new Thickness(0), Padding = new Thickness(24, 0, 24, 0), Margin = new Thickness(10, 0, 0, 0), Cursor = Cursors.Hand };
        go.Template = FlatButton(10);
        go.Click += async (s, e) => { await Ask(q.Text); };
        Grid.SetColumn(go, 1); ask.Children.Add(go);
        ps.Children.Add(ask);
        status = new TextBlock { Foreground = MUTE, FontSize = 13, Margin = new Thickness(2, 8, 0, 0), Text = "" };
        ps.Children.Add(status);
        chips = new WrapPanel { Margin = new Thickness(0, 8, 0, 0) };
        foreach (var ex in EXAMPLES)
        {
            var c = new Button { Content = new TextBlock { Text = ex, FlowDirection = Dir(ex) }, FontSize = 13, Foreground = Hex("#374151"), Background = CARD, BorderBrush = LINE, BorderThickness = new Thickness(1), Padding = new Thickness(10, 4, 10, 4), Margin = new Thickness(0, 0, 8, 8), Cursor = Cursors.Hand };
            c.Template = FlatButton(999);
            var text = ex;
            c.Click += async (s, e) => { q.Text = text; await Ask(text); };
            chips.Children.Add(c);
        }
        ps.Children.Add(chips);
        panel.Child = ps;
        Grid.SetRow(panel, 2); root.Children.Add(panel);

        // the answers
        results = new StackPanel { Margin = new Thickness(22, 16, 22, 22) };
        var sv = new ScrollViewer { Content = results, VerticalScrollBarVisibility = ScrollBarVisibility.Auto };
        Grid.SetRow(sv, 3); root.Children.Add(sv);
        return root;
    }

    // --- sign-in: the badge --
    async Task SignIn()
    {
        for (int i = 0; i < 120; i++)
        {
            try
            {
                var info = await api.Get("/api/whoami" + (scope != null ? "?scope=" + Uri.EscapeDataString(scope) : ""));
                var card = J.D(J.G(info, "card"));
                string user = J.S(info, "user"), shortName = user.Contains("\\") ? user.Substring(user.IndexOf('\\') + 1) : user;
                string name = J.S(card, "name"); if (name == "") name = user;
                idName.Text = name;
                idAv.Text = Initials(name);
                var parts = new List<string>();
                foreach (var k in new[] { "title", "department", "office" }) if (J.S(card, k) != "") parts.Add(J.S(card, k));
                idRole.Text = string.Join(" \u00B7 ", parts);
                idPc.Text = "on " + Environment.MachineName + " \u00B7 signed in with Windows (" + J.S(info, "package") + ")";
                string dept = J.S(card, "department"), title = J.S(card, "title");
                string col = title.IndexOf("contractor", StringComparison.OrdinalIgnoreCase) >= 0 ? "#c2410c" : (DEPT.ContainsKey(dept) ? DEPT[dept] : "#2f5bea");
                idbar.Background = Hex(col);
                var models = J.L(J.G(info, "models"));
                if (models.Length > 0) model = J.S(J.D(models[0]), "id");
                if (J.B(info, "ready"))
                {
                    var where = new List<string>();
                    foreach (var sh in J.L(J.G(info, "shares"))) { var pair = J.L(sh); if (pair.Length == 2 && where.Count < 3) where.Add(pair[0] + " " + pair[1]); }
                    idAccess.Text = "can open " + J.N(info, "can_open") + " of " + J.N(info, "of_files") + " files" + (where.Count > 0 ? " (" + string.Join(" \u00B7 ", where) + ")" : "");
                    status.Text = "";
                    ShowScope(J.D(J.G(info, "scope")));
                    return;
                }
                status.Text = "the file agent is loading\u2026";
            }
            catch (Exception ex)
            {
                status.Text = "cannot reach the file server at " + api.Url + ": " + Root(ex).Message;
                idRole.Text = "not signed in";
            }
            await Task.Delay(1000);
        }
    }

    void ShowScope(Dictionary<string, object> sc)
    {
        if (scope == null) return;
        scopeBar.Visibility = Visibility.Visible;
        chips.Visibility = Visibility.Collapsed;
        scopeText.Inlines.Clear();
        if (sc.Count == 0 || J.S(sc, "error") != "")
        {
            scopeBad = true;
            scopeBar.Background = AMBERBG;
            scopeText.Foreground = AMBER;
            scopeText.Inlines.Add(new System.Windows.Documents.Run(scope + "  isn\u2019t on Contoso\u2019s file server, so the question goes to everything you can open."));
            scopeSide.Text = "";
            return;
        }
        scopeBad = false;
        bool isFile = J.B(sc, "is_file");
        string label = J.S(sc, "label");
        Title = "Ask Contoso \u00B7 " + label;
        scopeText.Inlines.Add(new System.Windows.Documents.Run(isFile ? "About this file:  " : "In this folder:  ") { Foreground = MUTE });
        scopeText.Inlines.Add(new System.Windows.Documents.Run(label) { FontWeight = FontWeights.SemiBold });
        scopeText.Inlines.Add(new System.Windows.Documents.Run("   " + J.S(sc, "path")) { Foreground = MUTE, FontFamily = MONO, FontSize = 12 });
        scopeSide.Text = isFile ? (J.N(sc, "can_open") > 0 ? "you may open it" : "Windows says you may not open it")
                                : J.N(sc, "files") + " files \u00B7 you may open " + J.N(sc, "can_open");
    }

    // --- the question --
    async Task Ask(string question)
    {
        question = (question ?? "").Trim();
        if (question == "" || busy) return;
        busy = true; go.IsEnabled = false;
        var wait = Card();
        var ws = (StackPanel)wait.Child;
        ws.Children.Add(QuestionRow(question, Pill("searching", MUTE, BG)));
        ws.Children.Add(new TextBlock { Text = scope != null && !scopeBad ? "Searching only the files you can open, in this " + (Title.Contains("\u00B7") ? "folder" : "place") + "\u2026" : "Searching only the files you can open\u2026", Foreground = MUTE, FontSize = 13 });
        ws.Children.Add(new ProgressBar { IsIndeterminate = true, Height = 4, Margin = new Thickness(0, 10, 0, 0), Foreground = ACCENT, BorderThickness = new Thickness(0), Background = LINE });
        results.Children.Insert(0, wait);
        var t0 = Stopwatch.StartNew();
        try
        {
            var payload = new Dictionary<string, object> { { "question", question }, { "model", model } };
            if (scope != null && !scopeBad) payload["scope"] = scope;
            var r = await api.Post("/api/ask", payload);
            results.Children.Remove(wait);
            results.Children.Insert(0, Answer(question, r, t0.Elapsed.TotalSeconds));
        }
        catch (Exception ex)
        {
            results.Children.Remove(wait);
            var err = Card();
            ((StackPanel)err.Child).Children.Add(QuestionRow(question, Pill("ERROR", NO, NOBG)));
            ((StackPanel)err.Child).Children.Add(new TextBlock { Text = Root(ex).Message, TextWrapping = TextWrapping.Wrap, Foreground = NO });
            results.Children.Insert(0, err);
        }
        finally { busy = false; go.IsEnabled = true; q.Focus(); q.SelectAll(); }
    }

    Border Answer(string question, Dictionary<string, object> r, double seenS)
    {
        bool found = J.B(r, "found");
        var card = Card();
        var s = (StackPanel)card.Child;
        s.Children.Add(QuestionRow(question, found ? Pill("FOUND", OK, OKBG) : Pill("NOT FOUND", NO, NOBG)));
        string answer = J.S(r, "answer");
        s.Children.Add(new TextBlock { Text = answer, FontSize = 17, TextWrapping = TextWrapping.Wrap, FlowDirection = Dir(answer), Margin = new Thickness(0, 2, 0, 0) });
        foreach (var co in J.L(J.G(r, "cited")))
        {
            var c = J.D(co);
            var cite = new Border { BorderBrush = LINE, BorderThickness = new Thickness(0, 1, 0, 0), Margin = new Thickness(0, 12, 0, 0), Padding = new Thickness(0, 10, 0, 0) };
            var cs = new StackPanel();
            string name = J.S(c, "name"), unc = J.S(c, "unc");
            cs.Children.Add(new TextBlock { Text = name, FontSize = 16, FontWeight = FontWeights.SemiBold, TextWrapping = TextWrapping.Wrap, FlowDirection = Dir(name) });
            cs.Children.Add(new TextBlock { Text = unc, FontFamily = MONO, FontSize = 12, Foreground = MUTE, TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 2, 0, 0) });
            string loc = J.S(c, "loc") + (J.S(c, "type") != "" ? " \u00B7 " + J.S(c, "type") : "");
            cs.Children.Add(new TextBlock { Text = loc, FontSize = 12, Foreground = MUTE });
            string snip = J.S(c, "snippet");
            if (snip != "")
                cs.Children.Add(new Border { Background = BG, CornerRadius = new CornerRadius(8), Padding = new Thickness(10, 7, 10, 7), Margin = new Thickness(0, 6, 0, 0),
                                             Child = new TextBlock { Text = snip, FontSize = 13, Foreground = Hex("#374151"), TextWrapping = TextWrapping.Wrap, FlowDirection = Dir(snip) } });
            var row = new WrapPanel { Margin = new Thickness(0, 8, 0, 0) };
            var open = SmallButton("Open");
            open.Click += (a, b) => { Try(() => Process.Start(new ProcessStartInfo(unc) { UseShellExecute = true })); };
            var show = SmallButton("Show in folder");
            show.Click += (a, b) => { Try(() => Process.Start("explorer.exe", "/select,\"" + unc + "\"")); };
            var copy = SmallButton("Copy path");
            copy.Click += (a, b) => { Try(() => Clipboard.SetText(unc)); ((TextBlock)copy.Content).Text = "Copied"; };
            row.Children.Add(open); row.Children.Add(show); row.Children.Add(copy);
            cs.Children.Add(row);
            cite.Child = cs;
            s.Children.Add(cite);
        }
        var t = J.D(J.G(r, "timings"));
        var sc = J.D(J.G(J.D(J.G(r, "pipeline")), "scope"));
        string meta = Fmt(J.N(t, "server_total_s")) + " on the file server (" + seenS.ToString("0.0", CultureInfo.InvariantCulture) + " s here) \u00B7 search " + Fmt(J.N(t, "search_s"))
                      + " \u00B7 reranker " + Fmt(J.N(t, "rerank_gpu_s")) + " and reader " + Fmt(J.N(t, "answer_gpu_s")) + " on the GPU box \u00B7 live check " + Fmt(J.N(t, "live_check_s"));
        if (sc.Count > 0) meta = "In " + J.S(sc, "label") + ": " + J.N(sc, "can_open") + " of " + J.N(sc, "files") + " files searched \u00B7 " + meta;
        s.Children.Add(new TextBlock { Text = meta, FontSize = 12, Foreground = MUTE, TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 10, 0, 0) });
        return card;
    }

    // --- pieces --
    static Border Card()
    {
        return new Border { Background = CARD, BorderBrush = LINE, BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(12), Padding = new Thickness(16), Margin = new Thickness(0, 0, 0, 14), Child = new StackPanel() };
    }

    static Grid QuestionRow(string question, Border pill)
    {
        var g = new Grid { Margin = new Thickness(0, 0, 0, 8) };
        g.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        g.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
        g.Children.Add(new TextBlock { Text = question, FontWeight = FontWeights.SemiBold, TextWrapping = TextWrapping.Wrap, FlowDirection = Dir(question), VerticalAlignment = VerticalAlignment.Center });
        pill.VerticalAlignment = VerticalAlignment.Center; pill.Margin = new Thickness(10, 0, 0, 0);
        Grid.SetColumn(pill, 1); g.Children.Add(pill);
        return g;
    }

    static Border Pill(string text, Brush fg, Brush bg)
    {
        return new Border { Background = bg, CornerRadius = new CornerRadius(999), Padding = new Thickness(10, 2, 10, 2),
                            Child = new TextBlock { Text = text, FontSize = 12, FontWeight = FontWeights.Bold, Foreground = fg } };
    }

    static Button SmallButton(string text)
    {
        var b = new Button { Content = new TextBlock { Text = text }, FontSize = 13, Background = CARD, BorderBrush = LINE, BorderThickness = new Thickness(1), Padding = new Thickness(10, 4, 10, 4), Margin = new Thickness(0, 0, 8, 0), Cursor = Cursors.Hand };
        b.Template = FlatButton(8);
        return b;
    }

    static Button LinkButton(string text)
    {
        var b = new Button { Content = new TextBlock { Text = text, TextDecorations = TextDecorations.Underline }, FontSize = 13, Foreground = ACCENT, Background = Brushes.Transparent, BorderThickness = new Thickness(0), Padding = new Thickness(4, 2, 4, 2), Cursor = Cursors.Hand, VerticalAlignment = VerticalAlignment.Center };
        b.Template = FlatButton(6);
        return b;
    }

    // A button that looks like the page's: flat, rounded, no Win32 bevel
    static ControlTemplate FlatButton(double radius)
    {
        var t = new ControlTemplate(typeof(Button));
        var border = new FrameworkElementFactory(typeof(Border));
        border.SetValue(Border.CornerRadiusProperty, new CornerRadius(radius));
        border.SetValue(Border.BackgroundProperty, new TemplateBindingExtension(Button.BackgroundProperty));
        border.SetValue(Border.BorderBrushProperty, new TemplateBindingExtension(Button.BorderBrushProperty));
        border.SetValue(Border.BorderThicknessProperty, new TemplateBindingExtension(Button.BorderThicknessProperty));
        border.SetValue(Border.PaddingProperty, new TemplateBindingExtension(Button.PaddingProperty));
        var cp = new FrameworkElementFactory(typeof(ContentPresenter));
        cp.SetValue(ContentPresenter.HorizontalAlignmentProperty, HorizontalAlignment.Center);
        cp.SetValue(ContentPresenter.VerticalAlignmentProperty, VerticalAlignment.Center);
        border.AppendChild(cp);
        t.VisualTree = border;
        var dim = new Trigger { Property = UIElement.IsEnabledProperty, Value = false };
        dim.Setters.Add(new Setter(UIElement.OpacityProperty, 0.5));
        t.Triggers.Add(dim);
        return t;
    }

    static FlowDirection Dir(string s)
    {
        foreach (var ch in s ?? "")
        {
            if ((ch >= '\u0590' && ch <= '\u08FF') || (ch >= '\uFB1D' && ch <= '\uFEFC')) return FlowDirection.RightToLeft;
            if (char.IsLetter(ch)) return FlowDirection.LeftToRight;
        }
        return FlowDirection.LeftToRight;
    }

    static string Initials(string name)
    {
        var sb = new StringBuilder();
        foreach (var w in name.Split(new[] { ' ', '.', '\\' }, StringSplitOptions.RemoveEmptyEntries)) { if (sb.Length < 2) sb.Append(char.ToUpperInvariant(w[0])); }
        return sb.ToString();
    }

    static string Fmt(double s)
    {
        return s < 0.1 ? (s * 1000).ToString("0", CultureInfo.InvariantCulture) + " ms" : s.ToString("0.00", CultureInfo.InvariantCulture) + " s";
    }

    static Exception Root(Exception ex) { while (ex.InnerException != null) ex = ex.InnerException; return ex; }
    static void Try(Action a) { try { a(); } catch (Exception ex) { MessageBox.Show(Root(ex).Message, "Ask Contoso"); } }
    static Brush Hex(string hex) { var b = (SolidColorBrush)new BrushConverter().ConvertFromString(hex); b.Freeze(); return b; }
}
