# temp_aufraeumen_lib.ps1 - Bibliothek des Temp-Aufraeumers (Ticket #3516, E1). NUR Funktionen, keine Test-Eingriffe.
# Wird von scripts/temp_aufraeumen.ps1 per Dot-Sourcing geladen; die Tests laden sie ebenso in einem eigenen pwsh-Lauf und
# veraendern den Zustand ZWISCHEN den Funktionsaufrufen selbst (Zeitstempel, Junction, ACL). Die Zugriffszeit-Erkennung
# (Get-ZugriffszeitWert) ist eine eigene Funktion, die der Test ersetzt.
# Regeln: Alter 7 Tage an der juengsten Datei der Einheit (Hans' Wort 11.12., Ticket-Kommentar 7606542074); keine
# Mengen-Schwelle, keine Stoppuhr; Lebenszeichen alle 100.000 Dateien. Sitzungsschutz wird unmittelbar vor jeder
# Sitzungseinheit neu geprueft: jede bekannte Verlaufs-Fundstelle direkt neu gelesen. Der C#-Verzeichnisindex wird nach
# max(0,25 s; 1,5 x kleinste der letzten 5 Aufbaudauern) ab Aufbaubeginn erneuert (VerlaufMaxAlterSek, 0 = immer).
# Restfenster neuer Verlaufsdateien ist durch den Abstand begrenzt, meist sofort durch den Meldedienst.
# Auch nach langsamem Aufbau: zu alte Auskunft schuetzt; hoechstens 3 Aufbauten je Einheit.
# Je physischer Wurzel zwei Beobachter (Namen/Rechte, je 64 KB); Aufbau mit hoechstens 8 Faeden, nie mehr als Kerne.
# Wurzeln werden physisch dedupliziert; rohe Verweise und verschwundene Projektordner bleiben Schutz-Belege.
# Aufbaufehler schuetzen bis zum fehlerfreien Aufbau; Fehler beim Loeschstart und verlorene/umgebogene Verweise
# schuetzen bis zum Ende. Prozessliste neu geholt, wenn der Schnappschuss aelter als
# 60 s ist (Wert 60 s: Abwaegung Laufzeit Get-CimInstance ca. 1 s je Abruf gegen ca. 23.000 Einheiten je Lauf). Restfenster:
# ein in diesen <= 60 s neu gestarteter Prozess ohne Verlaufsaenderung wird nicht gesehen. TempRoot und alle uebergeordneten
# Pfad-Teile duerfen kein Reparse-Punkt sein (sonst Abbruch); vor jedem Loeschen wird der konkrete Pfad physisch geprueft.
# Kompatibel mit Windows PowerShell 5.1 und PowerShell 7.

if (-not ('KsTmpWalk' -as [type])) {
Add-Type -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
// Die Ereignis-Threads fuehren keine PowerShell aus und lesen keine Verlaufsdateien.
public sealed class KsVerlaufMeldedienst : IDisposable {
  private readonly Dictionary<string, FileSystemWatcher[]> watchers =
    new Dictionary<string, FileSystemWatcher[]>(StringComparer.OrdinalIgnoreCase);
  // Wurzeldateien sind keine Projekte. Namen vor dem Verschwinden merken,
  // denn File.Exists liefert fuer geloeschte/umbenannte Dateien stets false.
  private readonly HashSet<string> rootFiles = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
  private readonly object namesSync = new object();
  private int dirty, restart;
  public bool Dirty { get { return Interlocked.CompareExchange(ref dirty, 0, 0) != 0; } }
  private void Mark() { Interlocked.Exchange(ref dirty, 1); }
  private static string Relative(string root, string path) {
    string prefix = root.TrimEnd('\\', '/') + Path.DirectorySeparatorChar;
    return path.StartsWith(prefix, StringComparison.OrdinalIgnoreCase) ? path.Substring(prefix.Length) : "";
  }
  private void NameEvent(string root, string path, bool removed) {
    string rel = Relative(root, path);
    string[] parts = rel.Split(new char[] { '\\', '/' }, StringSplitOptions.RemoveEmptyEntries);
    if (parts.Length == 1) {
      lock (namesSync) {
        if (removed && rootFiles.Remove(path)) return;
        if (!removed && File.Exists(path)) { rootFiles.Add(path); return; }
        rootFiles.Remove(path);
      }
      // Unbestimmbare Namen konservativ als Projekt behandeln.
      Mark();
    } else if (parts.Length == 2 && !Directory.Exists(path) &&
               String.Equals(Path.GetExtension(path), ".jsonl", StringComparison.OrdinalIgnoreCase)) Mark();
  }
  private void RenameEvent(string root, RenamedEventArgs e) {
    lock (namesSync) {
      if (rootFiles.Remove(e.OldFullPath)) {
        string rel = Relative(root, e.FullPath);
        if (rel.Length > 0 && rel.IndexOfAny(new char[] { '\\', '/' }) < 0) rootFiles.Add(e.FullPath);
        else NameEvent(root, e.FullPath, false);
        return;
      }
    }
    NameEvent(root, e.OldFullPath, true);
    NameEvent(root, e.FullPath, false);
  }
  private void RightsEvent(string root, string path) {
    string rel = Relative(root, path);
    if (rel.Length > 0 && rel.IndexOfAny(new char[] { '\\', '/' }) < 0 && !File.Exists(path)) Mark();
  }
  public void AddRoot(string root) {
    if (watchers.ContainsKey(root)) return;
    FileSystemWatcher names = null, rights = null;
    try {
      names = new FileSystemWatcher(root); rights = new FileSystemWatcher(root);
      foreach (FileSystemWatcher w in new FileSystemWatcher[] { names, rights }) {
        w.IncludeSubdirectories = true;
        w.InternalBufferSize = 64 * 1024;
        w.Error += delegate { Mark(); Interlocked.Exchange(ref restart, 1); };
      }
      names.NotifyFilter = NotifyFilters.FileName | NotifyFilters.DirectoryName;
      names.Created += delegate(object s, FileSystemEventArgs e) { NameEvent(root, e.FullPath, false); };
      names.Deleted += delegate(object s, FileSystemEventArgs e) { NameEvent(root, e.FullPath, true); };
      names.Renamed += delegate(object s, RenamedEventArgs e) { RenameEvent(root, e); };
      rights.NotifyFilter = NotifyFilters.Security;
      rights.Changed += delegate(object s, FileSystemEventArgs e) { RightsEvent(root, e.FullPath); };
      lock (namesSync) {
        names.EnableRaisingEvents = true; rights.EnableRaisingEvents = true;
        foreach (string file in Directory.EnumerateFiles(root)) rootFiles.Add(file);
      }
      watchers.Add(root, new FileSystemWatcher[] { names, rights });
    } catch { if (names != null) names.Dispose(); if (rights != null) rights.Dispose(); throw; }
  }
  public void BeginBuild() {
    // Vor dem Aufbau zuruecksetzen: waehrenddessen eintreffende Ereignisse bleiben erhalten.
    Interlocked.Exchange(ref dirty, 0);
    if (Interlocked.Exchange(ref restart, 0) != 0) Dispose();
    // Update-Verlauf startet die Beobachter VOR der jeweiligen Wurzelabfrage neu.
  }
  public void Dispose() {
    foreach (FileSystemWatcher[] pair in watchers.Values)
      foreach (FileSystemWatcher w in pair) w.Dispose();
    watchers.Clear();
    lock (namesSync) { rootFiles.Clear(); }
  }
}
public class KsFInfo { public string Path; public long Len; public long Ticks; public long ATicks; }
public class KsDInfo { public string Path; public long Ticks; }
// Der Index entsteht vollstaendig in C#: keine PowerShell-Schleife ueber Projektordner/Dateien.
public class KsVerlaufIndex {
  public Dictionary<string, List<KsFInfo>> Files = new Dictionary<string, List<KsFInfo>>(StringComparer.OrdinalIgnoreCase);
  public Dictionary<string, string> RawRoots = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
  public HashSet<string> Dirs = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
  public HashSet<string> Roots = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
  public List<string> Errors = new List<string>();
  public int Queries;
  private readonly object sync = new object();
  // FinalPath kuerzt auch Laufwerks-Wurzeln; X: waere laufwerksrelativ statt absolut.
  public static string RootPath(string path) {
    return path != null && path.Length == 2 &&
      ((path[0] >= 'A' && path[0] <= 'Z') || (path[0] >= 'a' && path[0] <= 'z')) && path[1] == ':'
      ? path + @"\" : path;
  }
  // Nur Platzhalter-Stufen auflisten: feste Zwischenordner duerfen das
  // Auflisten verweigern, solange der Zielordner direkt erreichbar ist.
  public static List<string> FindRoots(string pattern, List<string> errors) {
    List<string> candidates = new List<string>();
    try {
      string root = Path.GetPathRoot(pattern);
      candidates.Add(String.IsNullOrEmpty(root) ? Directory.GetCurrentDirectory() : root);
      string[] parts = pattern.Substring(root.Length).Split(new char[] { '\\', '/' }, StringSplitOptions.RemoveEmptyEntries);
      foreach (string part in parts) {
        List<string> next = new List<string>();
        foreach (string path in candidates) {
          if (part.IndexOfAny(new char[] { '*', '?' }) < 0) {
            next.Add(Path.Combine(path, part));
            continue;
          }
          try {
            if ((File.GetAttributes(path) & FileAttributes.Directory) != 0)
              foreach (string dir in Directory.EnumerateDirectories(path, part)) next.Add(dir);
          } catch (FileNotFoundException) {
          } catch (DirectoryNotFoundException) {
          } catch (Exception e) { errors.Add("Verlauf-Abfrage fehlgeschlagen (" + path + "): " + e.Message); }
        }
        candidates = next;
      }
      List<string> found = new List<string>();
      foreach (string path in candidates) {
        try {
          if ((File.GetAttributes(path) & FileAttributes.Directory) != 0) found.Add(path);
        } catch (FileNotFoundException) {
        } catch (DirectoryNotFoundException) {
        } catch (Exception e) { errors.Add("Verlauf-Abfrage fehlgeschlagen (" + path + "): " + e.Message); }
      }
      return found;
    } catch (Exception e) { errors.Add("Verlauf-Abfrage fehlgeschlagen (" + pattern + "): " + e.Message); }
    return new List<string>();
  }
  public void AddRoot(string raw) {
    string final = RootPath(KsTmpWalk.FinalPath(raw));
    RawRoots[raw] = final;
    if (final == null) Errors.Add("Verlauf-Endpfad nicht bestimmbar: " + raw);
    string root = final ?? RootPath(raw);
    if (!Roots.Add(root)) return;
    try {
      Parallel.ForEach(Directory.EnumerateDirectories(root),
        new ParallelOptions { MaxDegreeOfParallelism = Math.Min(8, Environment.ProcessorCount) }, delegate(string d) {
        try {
          lock (sync) { Dirs.Add(d); Queries++; }
          List<KsFInfo> found = new List<KsFInfo>();
          foreach (FileInfo fi in new DirectoryInfo(d).EnumerateFiles("*.jsonl")) {
            if (!fi.Exists) throw new IOException("Verlaufsdatei verschwunden: " + fi.FullName);
            // Index-Zeit nur vorlaeufig; Reason(..., fresh: true) liest vor dem Loeschen neu.
            found.Add(new KsFInfo { Path = fi.FullName, Len = fi.Length, Ticks = fi.LastWriteTimeUtc.Ticks });
          }
          lock (sync) {
            foreach (KsFInfo f in found) {
              string id = Path.GetFileNameWithoutExtension(f.Path);
              List<KsFInfo> list;
              if (!Files.TryGetValue(id, out list)) { list = new List<KsFInfo>(); Files.Add(id, list); }
              list.Add(f);
            }
          }
        } catch (Exception e) { lock (sync) { Errors.Add("Verlauf-Ordner nicht lesbar (" + d + "): " + e.Message); } }
      });
    } catch (AggregateException e) {
      foreach (Exception inner in e.Flatten().InnerExceptions)
        Errors.Add("Verlauf-Abfrage fehlgeschlagen (" + raw + "): " + inner.Message);
    } catch (Exception e) { Errors.Add("Verlauf-Abfrage fehlgeschlagen (" + raw + "): " + e.Message); }
  }
  public string Lost(KsVerlaufIndex old) {
    if (old == null || Errors.Count > 0) return null;
    foreach (KeyValuePair<string, string> r in old.RawRoots) {
      string target;
      if (!RawRoots.TryGetValue(r.Key, out target) || target == null ||
          !String.Equals(target, r.Value, StringComparison.OrdinalIgnoreCase))
        return "Verlauf-Wurzel fehlt oder Endpfad geaendert/nicht bestimmbar: " + r.Key;
    }
    // Eine fehlgeschlagene Aufzaehlung belegt kein Verschwinden. Bis zur
    // vollstaendigen Abfrage bleiben die bekannten Ordner als Vergleich erhalten.
    if (Errors.Count == 0)
      foreach (string d in old.Dirs) if (!Dirs.Contains(d)) return "Verlauf-Projekt-Ordner verschwunden: " + d;
    return null;
  }
  // Bekannte Fundstellen nicht vergessen, wenn sie zwischen zwei Aufbauten verschwinden.
  public void KeepFiles(KsVerlaufIndex old) {
    if (old == null) return;
    if (Errors.Count > 0) {
      Dirs.UnionWith(old.Dirs);
      foreach (KeyValuePair<string, string> r in old.RawRoots) RawRoots[r.Key] = r.Value;
    }
    foreach (KeyValuePair<string, List<KsFInfo>> entry in old.Files) {
      List<KsFInfo> list;
      if (!Files.TryGetValue(entry.Key, out list)) { list = new List<KsFInfo>(); Files.Add(entry.Key, list); }
      HashSet<string> paths = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
      foreach (KsFInfo f in list) paths.Add(f.Path);
      foreach (KsFInfo f in entry.Value) if (paths.Add(f.Path)) list.Add(f);
    }
  }
  public bool ContainsKey(string id) { return Files.ContainsKey(id); }
  public int Count { get { return Files.Count; } }
  public string Reason(string id, long cutoff, bool fresh) {
    List<KsFInfo> list;
    if (!Files.TryGetValue(id, out list)) return "";
    bool active = false;
    foreach (KsFInfo f in list) {
      long ticks = f.Ticks;
      if (fresh) {
        try {
          // GetLastWriteTime alleine liefert bei fehlenden Dateien einen Scheinwert.
          FileInfo fi = new FileInfo(f.Path); fi.Refresh();
          if (!fi.Exists) return "fehler";
          // Oeffnen prueft auch Leserechte; kein Inhalt muss kopiert werden.
          using (FileStream stream = new FileStream(f.Path, FileMode.Open, FileAccess.Read,
                   FileShare.ReadWrite | FileShare.Delete)) { ticks = fi.LastWriteTimeUtc.Ticks; }
        } catch { return "fehler"; }
      }
      if (ticks >= cutoff) active = true;
    }
    return active ? "verlauf" : "";
  }
}
public class KsTmpWalk {
  public List<KsFInfo> Files = new List<KsFInfo>();
  public List<KsDInfo> Dirs = new List<KsDInfo>();
  public int Reparse = 0; public int ScanSkipped = 0;
  public long MaxTicks = 0;
  public void Scan(string root) {
    Stack<string> st = new Stack<string>(); st.Push(root);
    while (st.Count > 0) {
      string d = st.Pop();
      DirectoryInfo di = new DirectoryInfo(d);
      IEnumerable<FileSystemInfo> en;
      try { en = di.EnumerateFileSystemInfos(); } catch { ScanSkipped++; continue; }
      try {
        foreach (FileSystemInfo e in en) {
          if ((e.Attributes & FileAttributes.ReparsePoint) != 0) { Reparse++; continue; }
          if ((e.Attributes & FileAttributes.Directory) != 0) {
            KsDInfo k = new KsDInfo(); k.Path = e.FullName; k.Ticks = e.LastWriteTimeUtc.Ticks; Dirs.Add(k); st.Push(e.FullName);
          } else {
            FileInfo f = (FileInfo)e; long t = f.LastWriteTimeUtc.Ticks; long l = 0;
            try { l = f.Length; } catch {}
            KsFInfo x = new KsFInfo(); x.Path = f.FullName; x.Len = l; x.Ticks = t; x.ATicks = f.LastAccessTimeUtc.Ticks;
            Files.Add(x);
            if (t > MaxTicks) MaxTicks = t;
          }
        }
      } catch { ScanSkipped++; }
    }
  }
  [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
  static extern IntPtr CreateFile(string n, uint acc, uint share, IntPtr sec, uint disp, uint flags, IntPtr tmpl);
  [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
  static extern uint GetFinalPathNameByHandle(IntPtr h, StringBuilder sb, uint len, uint flags);
  [DllImport("kernel32.dll", SetLastError = true)]
  static extern bool CloseHandle(IntPtr h);
  // Aufgeloester Endpfad (folgt allen Junctions/Symlinks); null bei Fehler.
  public static string FinalPath(string p) {
    IntPtr h = CreateFile(p, 0, 7, IntPtr.Zero, 3, 0x02000000, IntPtr.Zero);
    if (h == new IntPtr(-1)) return null;
    try {
      StringBuilder sb = new StringBuilder(4096);
      uint n = GetFinalPathNameByHandle(h, sb, 4096, 0);
      if (n == 0 || n >= 4096) return null;
      string r = sb.ToString();
      if (r.StartsWith(@"\\?\UNC\")) r = @"\\" + r.Substring(8);
      else if (r.StartsWith(@"\\?\")) r = r.Substring(4);
      return r.TrimEnd('\\');
    } finally { CloseHandle(h); }
  }
  public static bool DelFile(string p) {
    try { try { File.SetAttributes(p, FileAttributes.Normal); } catch {} File.Delete(p); return true; } catch { return false; }
  }
  public static bool DelDir(string p) { try { Directory.Delete(p, false); return true; } catch { return false; } }
}
'@
}

function Log([string]$s) {
  $l = "{0:yyyy-MM-dd HH:mm:ss} [{1}] {2}" -f (Get-Date), $script:mode, $s
  Add-Content -Path $script:Protokoll -Value $l
  Write-Host $l
}

function Test-Verboten([string]$p) {
  foreach ($f in $script:forbidden) { if ($p.StartsWith($f, [StringComparison]::OrdinalIgnoreCase)) { return $f } }
  return $null
}
function Check-Path([string]$p) {
  if (-not $p.StartsWith($script:tempRoot + '\', [StringComparison]::OrdinalIgnoreCase)) { throw "ABBRUCH: Pfad ausserhalb der Wurzel: $p" }
  $v = Test-Verboten $p
  if ($v) { throw "ABBRUCH: verbotene Wurzel '$v' in: $p" }
}
function GA([string]$p) { try { return [IO.File]::GetAttributes($p) } catch { return $null } }
function Test-Reparse($a) { return ($null -eq $a) -or (($a -band [IO.FileAttributes]::ReparsePoint) -ne 0) }

# Setzt die Konfiguration (Skript-Variablen des Aufrufers) und prueft Wurzel: verboten / Reparse / aufgeloester Endpfad.
function Initialize-TempAufraeumen {
  param(
    [switch]$Ausfuehren,
    [Parameter(Mandatory)][string]$TempRoot,
    [Parameter(Mandatory)][string[]]$VerlaufWurzeln,
    [Parameter(Mandatory)][string]$Protokoll,
    [string]$PytestOrdner = "pytest-of-$env:USERNAME",
    [int]$ProzessMaxAlterSek = 60,
    [ValidateRange(0, [double]::MaxValue)][double]$VerlaufMaxAlterSek = 0.25
  )
  $script:mode = if ($Ausfuehren) { 'ECHT' } else { 'PROBE' }
  $script:Ausfuehren = [bool]$Ausfuehren
  $script:TAGE = 7
  $script:Protokoll = $Protokoll
  $script:VerlaufWurzeln = $VerlaufWurzeln
  $script:PytestOrdner = $PytestOrdner
  $script:ProzessMaxAlterSek = $ProzessMaxAlterSek
  $script:VerlaufMaxAlterSek = $VerlaufMaxAlterSek
  foreach ($pat in $VerlaufWurzeln) {
    if ($pat -notmatch '[\\/][*]$') { throw "ABBRUCH: Verlaufs-Muster muss auf \\* oder /* enden: $pat" }
  }
  $script:verlaufMeldedienst = $null
  $script:verlaufLetzteZahlen = $null
  $script:gemeldeteFehler = New-Object 'System.Collections.Generic.HashSet[string]'
  $script:verlauf = $null
  $script:verlaufDauern = New-Object 'System.Collections.Generic.List[double]'
  $script:verlaufVerlust = $false
  $script:verlaufStartFehler = $false
  $script:verlaufNeuaufbauten = 0
  $script:verlaufLaengsteDauer = 0.0
  $script:verlaufGroesstesAlter = 0.0
  $script:verlaufGroessterAbstand = 0.0
  $script:verlaufZuAlt = 0
  $script:guidExact = '^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$'
  $script:guidFind = [regex]'[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}'

  $logDir = Split-Path -Parent $Protokoll
  if ($logDir -and -not (Test-Path -LiteralPath $logDir)) { [void](New-Item -ItemType Directory -Path $logDir -Force) }

  $script:tempRoot = [IO.Path]::GetFullPath($TempRoot).TrimEnd('\')
  $home_ = [Environment]::GetFolderPath('UserProfile')
  if ($script:tempRoot.Length -lt 4 -or $script:tempRoot -match '^[A-Za-z]:$') { throw "ABBRUCH: Temp-Wurzel unzulaessig: $($script:tempRoot)" }
  $script:forbidden = @("$home_\.claude\projects", "$home_\AppData\Roaming\orca\claude-profiles", "$home_\.local\share\opencode",
                        "$home_\tools\langfuse", "$home_\AppData\Local\Docker", "$home_\AppData\Local\Packages")
  $v = Test-Verboten $script:tempRoot
  if ($v) { throw "ABBRUCH: verbotene Wurzel '$v' in: $($script:tempRoot)" }

  # Physische Pruefung der Wurzel selbst: weder TempRoot noch ein uebergeordneter Pfad-Teil darf ein Reparse-Punkt sein.
  $cur = $script:tempRoot
  while ($cur -and ($cur.Length -gt 3)) {
    $a = $null; try { $a = [IO.File]::GetAttributes($cur) } catch { throw "ABBRUCH: Temp-Wurzel/Pfad-Teil nicht lesbar: $cur" }
    if (($a -band [IO.FileAttributes]::ReparsePoint) -ne 0) { throw "ABBRUCH: Temp-Wurzel oder Pfad-Teil ist ein Reparse-Punkt: $cur (Wurzel: $($script:tempRoot))" }
    $cur = [IO.Path]::GetDirectoryName($cur)
  }
  $script:tempFinal = [KsTmpWalk]::FinalPath($script:tempRoot)
  if (-not $script:tempFinal) { throw "ABBRUCH: aufgeloester Endpfad der Temp-Wurzel nicht bestimmbar: $($script:tempRoot)" }
  if ($script:tempFinal -ine $script:tempRoot) { throw "ABBRUCH: Temp-Wurzel loest zu anderem Pfad auf (Reparse-Punkt/Alias): $($script:tempRoot) -> $($script:tempFinal)" }

  $cutoff = (Get-Date).ToUniversalTime().AddDays(-$script:TAGE)
  $script:cutTicks = $cutoff.Ticks
  Log "Start Modus=$($script:mode) Grenze(UTC)=$($cutoff.ToString('s')) Temp=$($script:tempRoot)"
  $script:freiVor = $null
  try { $script:freiVor = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($script:tempRoot)).AvailableFreeSpace; Log ("Laufwerk frei vorher: {0:N1} GB" -f ($script:freiVor/1GB)) } catch { Log "Laufwerk frei: nicht lesbar ($_)" }
  $script:wurzelOk = $false
  $script:frischZaehler = @{ Geweckt = 0; Reparse = 0; Schutz = 0 }
}

# ---- Sitzungsschutz: Verlauf <uuid>.jsonl und laufende Prozesse -------------------------------------------------------
function Get-VerlaufAlter {
  return ([Diagnostics.Stopwatch]::GetTimestamp() - $script:verlaufBeginn) / [double][Diagnostics.Stopwatch]::Frequency
}
function Get-VerlaufAbstand {
  param([double]$Wert, [double[]]$Dauern)
  if ($Wert -eq 0) { return 0.0 }
  $kleinste = [double]::PositiveInfinity
  for ($i = [Math]::Max(0, $Dauern.Count - 5); $i -lt $Dauern.Count; $i++) {
    $kleinste = [Math]::Min($kleinste, $Dauern[$i])
  }
  if ([double]::IsPositiveInfinity($kleinste)) { return $Wert }
  return [Math]::Max($Wert, 1.5 * $kleinste)
}
# Eigene Systemgrenze: der Test ersetzt nur den Start, nicht den Schutz.
function Start-VerlaufMeldedienst { return (New-Object KsVerlaufMeldedienst) }
function Stop-VerlaufMeldedienst {
  if ($null -ne $script:verlaufMeldedienst) {
    $script:verlaufMeldedienst.Dispose()
    $script:verlaufMeldedienst = $null
  }
}
function Log-FehlerEinmal([string]$s) {
  if ($script:gemeldeteFehler.Add($s)) { Log $s }
}
function Update-Verlauf {
  $script:verlaufBeginn = [Diagnostics.Stopwatch]::GetTimestamp()
  if ($null -ne $script:verlaufMeldedienst) { $script:verlaufMeldedienst.BeginBuild() }
  $neu = New-Object KsVerlaufIndex
  foreach ($pat in $script:VerlaufWurzeln) {
    # Wurzel-Suche in C#: nur Platzhalter-Stufen auflisten.
    $wurzelMuster = [KsVerlaufIndex]::RootPath(($pat -replace '[\\/][*]$', ''))
    try {
      foreach ($r in [KsVerlaufIndex]::FindRoots($wurzelMuster, $neu.Errors)) {
        if ($null -ne $script:verlaufMeldedienst) {
          $ziel = [KsVerlaufIndex]::RootPath([KsTmpWalk]::FinalPath($r))
          if ($ziel) {
            try { $script:verlaufMeldedienst.AddRoot($ziel) }
            catch {
              Log-FehlerEinmal "Verlauf-Meldedienst nicht startbar: $($_.Exception.Message); weiter nur mit Abstand"
              Stop-VerlaufMeldedienst
            }
          }
        }
        $neu.AddRoot($r)
      }
    }
    catch { $neu.Errors.Add("Verlauf-Abfrage fehlgeschlagen ($pat): $($_.Exception.Message)") }
  }
  $verlust = $neu.Lost($script:verlauf)
  if ($verlust) {
    $script:verlaufVerlust = $true
    Log-FehlerEinmal "$verlust; alle restlichen Einheiten geschuetzt"
  }
  $neu.KeepFiles($script:verlauf)
  $script:verlauf = $neu
  $script:verlaufFehler = $neu.Errors.Count -gt 0
  foreach ($fehler in $neu.Errors) { Log-FehlerEinmal $fehler }
  $dauer = ([Diagnostics.Stopwatch]::GetTimestamp() - $script:verlaufBeginn) / [double][Diagnostics.Stopwatch]::Frequency
  $script:verlaufDauern.Add($dauer)
  if ($script:verlaufDauern.Count -gt 5) { $script:verlaufDauern.RemoveAt(0) }
  $script:verlaufNeuaufbauten++
  $script:verlaufLaengsteDauer = [Math]::Max($script:verlaufLaengsteDauer, $dauer)
  $zahlen = "Wurzeln={0} Ordner-Abfragen={1}" -f $neu.Roots.Count, $neu.Queries
  if ($zahlen -ne $script:verlaufLetzteZahlen) {
    Log "Verlauf-Neuaufbau: $zahlen"
    $script:verlaufLetzteZahlen = $zahlen
  }
}
function Update-Schutz {
  Update-Verlauf
  Update-Prozesse
}
# Prozess-UUIDs neu holen (Restfenster siehe Kopf).
function Update-Prozesse {
  $script:prozIds = New-Object 'System.Collections.Generic.HashSet[string]'
  $script:prozFehler = $false
  try {
    foreach ($p in @(Get-CimInstance -ClassName Win32_Process -Property CommandLine -ErrorAction Stop)) {
      if ($p.CommandLine) { foreach ($m in $script:guidFind.Matches($p.CommandLine)) { [void]$script:prozIds.Add($m.Value.ToLowerInvariant()) } }
    }
  } catch { $script:prozFehler = $true; Log-FehlerEinmal "Prozess-Abfrage fehlgeschlagen: $($_.Exception.Message)" }
  $script:prozZeit = [DateTime]::UtcNow
}

# Schutzgrund einer Sitzungs-UUID aus dem Schnappschuss ('' = ungeschuetzt). Abfragefehler = geschuetzt (fail-closed).
function Get-Schutzgrund([string]$name) {
  if ($script:prozFehler -or $script:verlaufFehler -or $script:verlaufVerlust -or $script:verlaufStartFehler) { return 'fehler' }
  if ($name -notmatch $script:guidExact) { return '' }
  if ($script:prozIds.Contains($name)) { return 'prozess' }
  return $script:verlauf.Reason($name, $script:cutTicks, $false)
}

# Unmittelbar vor dem Loeschen einer Sitzungseinheit: Verlaufsdatei-Zeitstempel direkt neu lesen (kein Zwischenspeicher),
# Meldemarke oder abgelaufener Abstand: Index sofort neu aufbauen; Schreiben bekannter Dateien braucht keinen Aufbau.
# Prozess-Schnappschuss neu holen, wenn aelter als ProzessMaxAlterSek. Fehler = geschuetzt (fail-closed).
function Get-SchutzgrundFrisch([string]$name) {
  if ($name -notmatch $script:guidExact) { return '' }
  if (([DateTime]::UtcNow - $script:prozZeit).TotalSeconds -gt $script:ProzessMaxAlterSek) { Update-Prozesse }
  $aufbauten = 0
  # Wert 0 erzwingt den ersten Aufbau, nicht eine unerfuellbare Altersgrenze von 0 s.
  $grenzWert = if ($script:VerlaufMaxAlterSek -eq 0) { 0.25 } else { $script:VerlaufMaxAlterSek }
  while ($true) {
    $abstand = Get-VerlaufAbstand -Wert $grenzWert -Dauern $script:verlaufDauern.ToArray()
    $script:verlaufGroessterAbstand = [Math]::Max($script:verlaufGroessterAbstand, $abstand)
    $alter = Get-VerlaufAlter
    $geaendert = $null -ne $script:verlaufMeldedienst -and $script:verlaufMeldedienst.Dirty
    if (-not $geaendert -and $alter -le $abstand -and
        -not ($script:VerlaufMaxAlterSek -eq 0 -and $aufbauten -eq 0)) { break }
    if ($aufbauten -ge 3) {
      $script:verlaufZuAlt++
      return 'zu-alt'
    }
    Update-Verlauf
    $aufbauten++
  }
  $script:verlaufGroesstesAlter = [Math]::Max($script:verlaufGroesstesAlter, $alter)
  if ($script:prozFehler -or $script:verlaufFehler -or $script:verlaufVerlust -or $script:verlaufStartFehler) { return 'fehler' }
  if ($script:prozIds.Contains($name)) { return 'prozess' }
  return $script:verlauf.Reason($name, $script:cutTicks, $true)
}

# ---- Zugriffszeit (nur fuer Temp\opencode) ----------------------------------------------------------------------------
# Liefert den fsutil-Wert disablelastaccess (0..3) oder $null (nicht lesbar). Eigene Funktion: der Test ersetzt sie.
function Get-ZugriffszeitWert {
  try {
    $o = (& fsutil behavior query disablelastaccess 2>&1 | Out-String)
    if ($LASTEXITCODE -eq 0) { $m = [regex]::Match($o, '=\s*(\d+)'); if ($m.Success) { return [int]$m.Groups[1].Value } }
  } catch { }
  return $null
}

# ---- Einheiten sammeln ---------------------------------------------------------------------------------------------------
# Einheit = Ordner: loeschbar, wenn die juengste Datei aelter als die Grenze ist und der Scan vollstaendig war.
function Add-TreeUnit([string]$name, [string]$path) {
  try {
    $w = New-Object KsTmpWalk; $w.Scan($path)
    $script:stat[$name].Reparse += $w.Reparse
    if ($w.ScanSkipped -gt 0) { $script:stat[$name].Schutz_Fehler++; return }
    $max = if ($w.Files.Count -gt 0) { $w.MaxTicks } else { (Get-Item -LiteralPath $path -Force).LastWriteTimeUtc.Ticks }
    if ($max -lt $script:cutTicks) { $script:posten[$name].Add(@{ Path = $path; Walk = $w; Kind = 'tree' }) } else { $script:stat[$name].Zu_jung++ }
  } catch { $script:stat[$name].Schutz_Fehler++ }
}
function Add-FileUnit([string]$name, [string]$path) {
  try {
    $fi = [IO.FileInfo]::new($path)
    if ($fi.LastWriteTimeUtc.Ticks -lt $script:cutTicks) {
      $w = New-Object KsTmpWalk
      $x = New-Object KsFInfo; $x.Path = $path; $x.Len = $fi.Length; $x.Ticks = $fi.LastWriteTimeUtc.Ticks
      $w.Files.Add($x)
      $script:posten[$name].Add(@{ Path = $path; Walk = $w; Kind = 'tree' })
    } else { $script:stat[$name].Zu_jung++ }
  } catch { $script:stat[$name].Schutz_Fehler++ }
}

# Sammelt alle loeschbaren Einheiten in $script:posten (nichts wird geloescht). Zaehler in $script:stat.
function Invoke-Sammeln {
  $atimeWert = Get-ZugriffszeitWert
  $script:atimeAktiv = ($atimeWert -eq 0 -or $atimeWert -eq 2)
  Log ("Zugriffszeit (fsutil disablelastaccess): {0} -> {1}" -f $(if ($null -eq $atimeWert) { 'nicht lesbar' } else { $atimeWert }), $(if ($script:atimeAktiv) { 'aktiv' } else { 'NICHT aktiv: in Temp\opencode wird nichts geloescht' }))

  Update-Schutz
  Log ("Sitzungsschutz: Verlaufsdateien={0} Verlauf-Fehler={1}; Prozess-UUIDs={2} Prozess-Fehler={3}" -f $script:verlauf.Count, $script:verlaufFehler, $script:prozIds.Count, $script:prozFehler)

  $script:posten = [ordered]@{}; $script:stat = @{}
  foreach ($n in 'E1a-Temp-claude', 'E1b-Temp-opencode', 'E1c-Temp-rest', 'E1d-pytest') {
    $script:posten[$n] = New-Object System.Collections.Generic.List[object]
    $script:stat[$n] = @{ Zu_jung = 0; Schutz_Verlauf = 0; Schutz_Prozess = 0; Schutz_Fehler = 0; Reparse = 0; Opencode_jung = 0; Atime_inaktiv = 0 }
  }
  $tempRoot = $script:tempRoot

  # E1a: Temp\claude\<hash>\<uuid>; die Wurzel selbst wird vor dem Aufzaehlen auf Reparse geprueft
  $cl = Join-Path $tempRoot 'claude'
  $script:cl = $cl
  $stichprobe = New-Object System.Collections.Generic.List[string]
  $script:clOk = $false
  if (Test-Path -LiteralPath $cl) {
    if (Test-Reparse (GA $cl)) { $script:stat['E1a-Temp-claude'].Reparse++; Log "Wurzel $cl ist ein Reparse-Punkt (oder nicht lesbar): wird nicht verfolgt, E1a ausgesetzt" }
    else { $script:clOk = $true }
  }
  if ($script:clOk) {
    foreach ($proj in [IO.Directory]::EnumerateDirectories($cl)) {
      if (Test-Reparse (GA $proj)) { continue }
      foreach ($ses in [IO.Directory]::EnumerateDirectories($proj)) {
        if (Test-Reparse (GA $ses)) { continue }
        $name = [IO.Path]::GetFileName($ses).ToLowerInvariant()
        if ($name -match $script:guidExact) { $stichprobe.Add($name) }
        $g = Get-Schutzgrund $name
        if ($g -eq 'fehler') { $script:stat['E1a-Temp-claude'].Schutz_Fehler++; continue }
        if ($g -eq 'prozess') { $script:stat['E1a-Temp-claude'].Schutz_Prozess++; continue }
        if ($g -eq 'verlauf') { $script:stat['E1a-Temp-claude'].Schutz_Verlauf++; continue }
        Add-TreeUnit 'E1a-Temp-claude' $ses
      }
    }
  }
  # Messweg Zuordnung UUID <-> Verlauf: 20 Zufallsordner, Trefferquote ins Protokoll
  if ($stichprobe.Count -gt 0) {
    $zufall = @($stichprobe | Get-Random -Count ([Math]::Min(20, $stichprobe.Count)))
    $treffer = @($zufall | Where-Object { $script:verlauf.ContainsKey($_) }).Count
    Log ("Stichprobe Verlauf-Zuordnung: {0} von {1} Zufallsordnern haben eine <uuid>.jsonl" -f $treffer, $zufall.Count)
  }
  Log "Scan E1a fertig: Einheiten=$($script:posten['E1a-Temp-claude'].Count)"

  # E1b: Temp\opencode, nur Dateien; LastWrite UND LastAccess aelter als die Grenze. Zugriffszeit inaktiv: gar nichts
  # loeschen (auch keine leeren Ordner); die Dateien zaehlen im eigenen Zaehler Atime_inaktiv, nicht als Schutz-Fehler.
  $oc = Join-Path $tempRoot 'opencode'
  if ((Test-Path -LiteralPath $oc) -and -not (Test-Reparse (GA $oc))) {
    $w = New-Object KsTmpWalk; $w.Scan($oc)
    $script:stat['E1b-Temp-opencode'].Reparse += $w.Reparse
    $old = New-Object System.Collections.Generic.List[object]
    if ($script:atimeAktiv) {
      foreach ($f in $w.Files) { if ($f.Ticks -lt $script:cutTicks -and $f.ATicks -lt $script:cutTicks) { $old.Add($f) } else { $script:stat['E1b-Temp-opencode'].Opencode_jung++ } }
    } else { $script:stat['E1b-Temp-opencode'].Atime_inaktiv = $w.Files.Count; $w.Dirs.Clear() }
    $script:posten['E1b-Temp-opencode'].Add(@{ Path = $oc; Walk = $w; Kind = 'files'; Old = $old })
  }
  Log "Scan E1b fertig"

  # E1c: Temp-Rest; E1d: pytest-of-<Benutzer> (fest, Plan: pytest-of-hansh)
  $ausgenommen = @('claude', 'opencode')
  foreach ($e in [IO.Directory]::EnumerateFileSystemEntries($tempRoot)) {
    $n = [IO.Path]::GetFileName($e)
    if ($ausgenommen -contains $n) { continue }
    $attr = GA $e
    if (Test-Reparse $attr) { continue }
    $istDir = ($attr -band [IO.FileAttributes]::Directory) -ne 0
    if ($n -ieq $script:PytestOrdner) {
      if (-not $istDir) { continue }
      foreach ($e2 in [IO.Directory]::EnumerateFileSystemEntries($e)) {
        $a2 = GA $e2
        if (Test-Reparse $a2) { continue }
        if (($a2 -band [IO.FileAttributes]::Directory) -ne 0) { Add-TreeUnit 'E1d-pytest' $e2 } else { Add-FileUnit 'E1d-pytest' $e2 }
      }
      continue
    }
    if ($istDir) { Add-TreeUnit 'E1c-Temp-rest' $e } else { Add-FileUnit 'E1c-Temp-rest' $e }
  }
  Log "Scan E1c/E1d fertig: Einheiten rest=$($script:posten['E1c-Temp-rest'].Count) pytest=$($script:posten['E1d-pytest'].Count)"
}

# ---- Summen + Pfad-Pruefung (Probe-Ausgabe) ----------------------------------------------------------------------------------
function Write-Probe {
  $sum = 0L
  foreach ($name in $script:posten.Keys) {
    $cnt = 0L; $bytes = 0L
    foreach ($u in $script:posten[$name]) {
      Check-Path $u.Path
      $files = if ($u.Kind -eq 'files') { $u.Old } else { $u.Walk.Files }
      foreach ($f in $files) { $cnt++; $bytes += $f.Len }
    }
    foreach ($u in $script:posten[$name]) {
      $files = if ($u.Kind -eq 'files') { $u.Old } else { $u.Walk.Files }
      $i = 0; foreach ($f in $files) { if (($i++ % 200) -eq 0) { Check-Path $f.Path } }
    }
    $s = $script:stat[$name]
    $sum += $bytes
    Log ("Probe {0}: Einheiten={1} Dateien={2} GB={3:N2} Reparse-uebersprungen={4} zu-jung={5} Schutz-Verlauf={6} Schutz-Prozess={7} Schutz-Fehler={8} opencode-jung={9} uebersprungen_zugriffszeit_inaktiv={10}" -f `
      $name, $script:posten[$name].Count, $cnt, ($bytes/1GB), $s.Reparse, $s.Zu_jung, $s.Schutz_Verlauf, $s.Schutz_Prozess, $s.Schutz_Fehler, $s.Opencode_jung, $s.Atime_inaktiv)
  }
  Log ("Probe SUMME = {0:N2} GB" -f ($sum/1GB))
}

# ---- Loeschen ------------------------------------------------------------------------------------------------------------------
# TempRoot selbst und alle Eltern bis zum Laufwerk: kein Reparse-Punkt, und der aufgeloeste Endpfad ist gleich dem beim
# Start aufgeloesten. Wird je Einheit neu bestimmt ($script:wurzelOk), nicht je Datei (Laufzeit).
function Test-Wurzel {
  $cur = $script:tempRoot
  while ($cur -and ($cur.Length -gt 3)) {
    if (Test-Reparse (GA $cur)) { return $false }
    $cur = [IO.Path]::GetDirectoryName($cur)
  }
  $fp = [KsTmpWalk]::FinalPath($script:tempRoot)
  return [bool]($fp -and ($fp -ieq $script:tempFinal))
}
# Physische Pruefung: kein Bestandteil des Pfads zwischen Temp-Wurzel und Ziel (Ziel eingeschlossen) ist ein Reparse-Punkt
# oder nicht lesbar; damit ist der aufgeloeste Endpfad der textuelle Pfad und liegt unter der geprueften Temp-Wurzel.
# Rueckgabe: 'ok' | 'reparse' (Reparse-Punkt oder nicht lesbar) | 'fehlt' (Pfad existiert nicht mehr - kein Reparse-Fall).
function Get-Physisch([string]$p) {
  if (-not $script:wurzelOk) { return 'reparse' }
  # Bei JEDEM Aufruf frisch: Attribute der Temp-Wurzel und ihrer Eltern-Teile (ein Abruf je Teil) - Reparse-Punkt/unlesbar -> 'reparse'.
  $w = $script:tempRoot
  while ($w -and ($w.Length -gt 3)) {
    if (Test-Reparse (GA $w)) { return 'reparse' }
    $w = [IO.Path]::GetDirectoryName($w)
  }
  $cur = $p
  while ($cur -and $cur.Length -gt $script:tempRoot.Length) {
    $a = GA $cur
    if ($null -eq $a) {
      if (-not ([IO.File]::Exists($cur) -or [IO.Directory]::Exists($cur))) { return 'fehlt' }
      return 'reparse'
    }
    if (Test-Reparse $a) { return 'reparse' }
    $cur = [IO.Path]::GetDirectoryName($cur)
  }
  return 'ok'
}
function Test-Physisch([string]$p) { return ((Get-Physisch $p) -eq 'ok') }
# Unmittelbar vor dem Loeschen einer Einheit: Alter/Sitzungsschutz erneut pruefen (frischer Scan).
# Rueckgabe: $null = loeschen verboten (Grund im Zaehler), sonst die frische Walk-Struktur.
function Get-Frisch($u, [string]$name) {
  $ph = Get-Physisch $u.Path
  if ($ph -eq 'fehlt') { return $null }
  if ($ph -ne 'ok') { $script:frischZaehler.Reparse++; return $null }
  if ($name -eq 'E1a-Temp-claude') {
    $g = Get-SchutzgrundFrisch ([IO.Path]::GetFileName($u.Path).ToLowerInvariant())
    if ($g) { $script:frischZaehler.Schutz++; return $null }
  }
  $w = New-Object KsTmpWalk
  if ((GA $u.Path) -band [IO.FileAttributes]::Directory) {
    $w.Scan($u.Path)
    if ($w.ScanSkipped -gt 0) { $script:frischZaehler.Schutz++; return $null }
    $max = if ($w.Files.Count -gt 0) { $w.MaxTicks } else { [IO.Directory]::GetLastWriteTimeUtc($u.Path).Ticks }
    if ($max -ge $script:cutTicks) { $script:frischZaehler.Geweckt++; return $null }
  } else {
    $fi = [IO.FileInfo]::new($u.Path)
    if ($fi.LastWriteTimeUtc.Ticks -ge $script:cutTicks) { $script:frischZaehler.Geweckt++; return $null }
    $x = New-Object KsFInfo; $x.Path = $u.Path; $x.Len = $fi.Length; $x.Ticks = $fi.LastWriteTimeUtc.Ticks
    $w.Files.Add($x)
  }
  return $w
}

# Loeschphase vorbereiten: frischer Schutz-Stand. Je Sitzungseinheit wird zusaetzlich neu gelesen (Get-SchutzgrundFrisch).
function Start-Loeschphase {
  # Erst der frische Loeschstart setzt den Vergleichsstand. Die Sammel-Liste
  # kann Minuten alt sein; seitdem regulaer entfernte Projekte sind kein Verlust.
  $script:verlauf = $null
  $script:verlaufVerlust = $false
  $script:verlaufNeuaufbauten = 0
  $script:verlaufLaengsteDauer = 0.0
  $script:verlaufGroesstesAlter = 0.0
  $script:verlaufGroessterAbstand = 0.0
  $script:verlaufZuAlt = 0
  Stop-VerlaufMeldedienst
  try { $script:verlaufMeldedienst = Start-VerlaufMeldedienst }
  catch { Log-FehlerEinmal "Verlauf-Meldedienst nicht startbar: $($_.Exception.Message); weiter nur mit Abstand" }
  try {
    Update-Schutz
    $script:verlaufStartFehler = $script:verlaufFehler
    Log "Loeschphase beginnt; Restfenster fuer neu gestartete Prozesse ohne Verlaufsaenderung: hoechstens $($script:ProzessMaxAlterSek) s"
  } catch { Stop-VerlaufMeldedienst; throw }
}

# Loescht einen Ordner nur, wenn er leer ist (ein Ordner mit Rest-Inhalt ist kein Fehler); Rueckgabe von DelDir wird ausgewertet:
# gescheitertes Loeschen -> Zaehler Fail und Protokollzeile mit Pfad.
function Remove-Leer([string]$p, $acc) {
  $ph = Get-Physisch $p
  if ($ph -eq 'fehlt') { return }
  if ($ph -ne 'ok') { $script:frischZaehler.Reparse++; return }
  try { $en = [IO.Directory]::EnumerateFileSystemEntries($p).GetEnumerator(); $leer = -not $en.MoveNext(); $en.Dispose() }
  catch { $acc.Fail++; Log "FEHLGESCHLAGEN Ordner (nicht lesbar): $p ($($_.Exception.Message))"; return }
  if (-not $leer) { return }
  if (-not [KsTmpWalk]::DelDir($p)) {
    if ([IO.Directory]::Exists($p)) { $acc.Fail++; Log "FEHLGESCHLAGEN Ordner loeschen: $p" }
  }
}

# Loescht eine Einheit. $acc = @{ F; B; Fail; Next } wird fortgeschrieben (Lebenszeichen alle 100.000 Dateien).
function Remove-Einheit($u, [string]$name, $acc) {
  $script:wurzelOk = Test-Wurzel
  if (-not $script:wurzelOk) { $script:frischZaehler.Reparse++; return }
  if ($u.Kind -eq 'files') {
    $ph = Get-Physisch $u.Path
    if ($ph -eq 'fehlt') { return }
    if ($ph -ne 'ok') { $script:frischZaehler.Reparse++; return }
    $files = $u.Old
    $dirs = @($u.Walk.Dirs | Sort-Object { $_.Path.Length } -Descending)
  } else {
    $fw = Get-Frisch $u $name
    if ($null -eq $fw) { return }
    $files = $fw.Files
    $dirs = @($fw.Dirs | Sort-Object { $_.Path.Length } -Descending)
  }
  foreach ($f in $files) {
    Check-Path $f.Path
    # Unmittelbar vor jedem Loeschen: kein Pfad-Teil zwischen Temp-Wurzel und Ziel ist ein Reparse-Punkt.
    $ph = Get-Physisch $f.Path
    if ($ph -eq 'fehlt') { continue }
    if ($ph -ne 'ok') { $script:frischZaehler.Reparse++; continue }
    if ($u.Kind -eq 'files') {   # opencode: Schreib- UND Zugriffszeit unmittelbar vor dem Loeschen erneut lesen
      try { $fi = [IO.FileInfo]::new($f.Path); if ($fi.LastWriteTimeUtc.Ticks -ge $script:cutTicks -or $fi.LastAccessTimeUtc.Ticks -ge $script:cutTicks) { $script:frischZaehler.Geweckt++; continue } } catch { continue }
    }
    if ([KsTmpWalk]::DelFile($f.Path)) { $acc.F++; $acc.B += $f.Len }
    elseif ([IO.File]::Exists($f.Path)) { $acc.Fail++; Log "FEHLGESCHLAGEN Datei loeschen (gesperrt/sonstig): $($f.Path)" }
    else { $acc.F++; $acc.B += $f.Len }
    if (($acc.F + $acc.Fail) -ge $acc.Next) {
      Log ('  Lebenszeichen {0}: Dateien geloescht={1} GB={2:N1} fehlgeschlagen={3}' -f $name, $acc.F, ($acc.B/1GB), $acc.Fail)
      $acc.Next += 100000
    }
  }
  # leere Ordner, tiefste zuerst; in Temp\opencode nur Ordner, die schon vor dem Lauf alt waren (Zugriffszeit inaktiv: $dirs leer)
  foreach ($d in $dirs) {
    if ($u.Kind -eq 'files' -and $d.Ticks -ge $script:cutTicks) { continue }
    Check-Path $d.Path
    Remove-Leer $d.Path $acc
  }
  # abschliessender Ordner-Loeschaufruf der Einheit (nur wenn die Einheit ein Ordner ist; eine Einzeldatei ist schon geloescht)
  if ($u.Kind -eq 'tree' -and [IO.Directory]::Exists($u.Path)) {
    $script:wurzelOk = Test-Wurzel
    Remove-Leer $u.Path $acc
  }
}

# Fuehrt die Loeschphase aus (nach Start-Loeschphase). Rueckgabe: geloeschte Bytes.
function Invoke-Loeschphase {
  try {
  $sumDel = 0L; $sumFail = 0L
  foreach ($name in $script:posten.Keys) {
    $acc = @{ F = 0L; B = 0L; Fail = 0L; Next = 100000L }
    $nUnit = 0
    foreach ($u in $script:posten[$name]) {
      $nUnit++
      Remove-Einheit $u $name $acc
      if (($nUnit % 200) -eq 0) { Log ("  Lebenszeichen {0}: Einheit {1}/{2} Dateien={3} GB={4:N1} fehlgeschlagen={5}" -f $name, $nUnit, $script:posten[$name].Count, $acc.F, ($acc.B/1GB), $acc.Fail) }
    }
    $script:wurzelOk = Test-Wurzel
    if ($name -eq 'E1a-Temp-claude' -and $script:clOk -and $script:wurzelOk -and -not (Test-Reparse (GA $script:cl))) {
      foreach ($proj in [IO.Directory]::EnumerateDirectories($script:cl)) { Remove-Leer $proj $acc }
    }
    $sumDel += $acc.B; $sumFail += $acc.Fail
    Log ("ECHT {0}: Einheiten={1} Dateien geloescht={2} GB={3:N2} fehlgeschlagen={4}" -f $name, $nUnit, $acc.F, ($acc.B/1GB), $acc.Fail)
    if ($name -eq 'E1a-Temp-claude') {
      Log ("Verlauf E1a: Neuaufbauten={0} LaengsteAufbaudauerSek={1:F6} GroesstesAlterSek={2:F6} GroessterAbstandSek={3:F6} ZuAlt={4}" -f $script:verlaufNeuaufbauten, $script:verlaufLaengsteDauer, $script:verlaufGroesstesAlter, $script:verlaufGroessterAbstand, $script:verlaufZuAlt)
    }
  }
  $z = $script:frischZaehler
  Log ("Nachpruefung vor dem Loeschen: wieder-aktiv(uebersprungen)={0} Reparse-Pfad(uebersprungen)={1} Schutz/Scan-Fehler(uebersprungen)={2}; Loeschen fehlgeschlagen gesamt={3}" -f $z.Geweckt, $z.Reparse, $z.Schutz, $sumFail)
  try {
    $freiNach = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($script:tempRoot)).AvailableFreeSpace
    Log ("Laufwerk frei nachher: {0:N1} GB (vorher {1:N1} GB, Differenz {2:N1} GB); geloescht laut Zaehlung {3:N1} GB" -f ($freiNach/1GB), ($script:freiVor/1GB), (($freiNach - $script:freiVor)/1GB), ($sumDel/1GB))
  } catch { Log "Laufwerk frei nachher: nicht lesbar ($_)" }
  } finally { Stop-VerlaufMeldedienst }
}
