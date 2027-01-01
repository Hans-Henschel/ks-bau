# SYS-REVIEWBOT-01 B4 E2/E3. ASCII for Windows PowerShell 5.1 and PowerShell 7.
# Patterns are a bypassable second layer, NOT a sandbox. The bot judgement carries.
[CmdletBinding()]
param(
    [string]$Wurzel = 'C:\ProgramData\KS-Freigabe',
    [string]$ErwarteterBesitzer = 'ks-review',
    [string]$SystemElement = ''
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2
$echt = [IO.Path]::GetFullPath('C:\ProgramData\KS-Freigabe').TrimEnd('\')
function Get-LokaleWurzel([string]$Pfad) {
    # S5 uses a local volume. Never contact SMB to decide whether an alias is a
    # test root: localhost/admin shares can name the very same production files.
    if ($Pfad.StartsWith('\\?\') -and $Pfad -match '^\\\\\?\\[a-zA-Z]:\\') {
        $Pfad = $Pfad.Substring(4)
    }
    if ($Pfad.StartsWith('\\')) { throw 'Wurzel abgelehnt: UNC/Geraetepfad ist keine lokale Test-Wurzel' }
    return [IO.Path]::GetFullPath($Pfad).TrimEnd('\', '.', ' ')
}
try { $Wurzel = Get-LokaleWurzel $Wurzel }
catch { [Console]::Error.WriteLine('Wurzel abgelehnt: UNC/Geraetepfad ist keine lokale Test-Wurzel'); exit 2 }
# Before ANY filesystem access, including logging. Console is the refusal log.
if ($Wurzel -ieq $echt -and $PSBoundParameters.Count -gt 0) {
    Write-Output 'Testparameter an echter Wurzel abgelehnt'
    exit 2
}

Add-Type -TypeDefinition @'
using System;
using System.IO;
using System.Text;
using System.Runtime.InteropServices;
using System.Security.Principal;
using Microsoft.Win32.SafeHandles;
public sealed class KsChecked : IDisposable {
    public SafeFileHandle Handle;
    public byte[] Bytes;
    public void Dispose() { if (Handle != null) Handle.Dispose(); }
    public void Move(string destination) {
        byte[] name = Encoding.Unicode.GetBytes(Path.GetFullPath(destination));
        int offset = (IntPtr.Size == 8) ? 20 : 12;
        IntPtr data = Marshal.AllocHGlobal(offset + name.Length + 2);
        try {
            for (int i=0; i<offset; i++) Marshal.WriteByte(data,i,0);
            Marshal.WriteInt32(data, offset-4, name.Length);
            Marshal.Copy(name,0,IntPtr.Add(data,offset),name.Length);
            Marshal.WriteInt16(data,offset+name.Length,0);
            if (!KsNative.SetFileInformationByHandle(Handle,3,data,(uint)(offset+name.Length+2)))
                throw new IOException("VERBRAUCH: atomare Verschiebung fehlgeschlagen (" + Marshal.GetLastWin32Error() + ")");
        } finally { Marshal.FreeHGlobal(data); }
    }
}
public static class KsNative {
    [StructLayout(LayoutKind.Sequential)] public struct Info {
        public uint Attributes; public System.Runtime.InteropServices.ComTypes.FILETIME Creation,Access,Write;
        public uint Volume,SizeHigh,SizeLow,Links,IndexHigh,IndexLow;
    }
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)]
    static extern SafeFileHandle CreateFileW(string path,uint access,uint share,IntPtr sa,uint creation,uint flags,IntPtr template);
    [DllImport("kernel32.dll", SetLastError=true)]
    static extern bool GetFileInformationByHandle(SafeFileHandle h,out Info info);
    [DllImport("kernel32.dll", SetLastError=true)]
    public static extern bool SetFileInformationByHandle(SafeFileHandle h,int kind,IntPtr data,uint size);
    [DllImport("advapi32.dll")] static extern uint GetSecurityInfo(SafeFileHandle h,int type,uint requested,
        out IntPtr owner,out IntPtr group,out IntPtr dacl,out IntPtr sacl,out IntPtr descriptor);
    [DllImport("kernel32.dll")] static extern IntPtr LocalFree(IntPtr p);
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)]
    static extern uint GetFinalPathNameByHandleW(SafeFileHandle h,StringBuilder path,uint size,uint flags);
    public static string FinalPath(SafeFileHandle h) {
        uint size = GetFinalPathNameByHandleW(h,null,0,0);
        if(size==0) throw new IOException("LESEN: Wurzel nicht aufloesbar");
        StringBuilder text = new StringBuilder((int)size+1);
        uint result = GetFinalPathNameByHandleW(h,text,(uint)text.Capacity,0);
        if(result==0 || result >= text.Capacity) throw new IOException("LESEN: Wurzel nicht aufloesbar");
        string path = text.ToString();
        return path.StartsWith(@"\\?\") ? path.Substring(4) : path;
    }
    public static KsChecked Open(string path,string expected,bool directory,bool movable) {
        // OPEN_REPARSE_POINT always; BACKUP_SEMANTICS only for directories (needed to open them).
        // On files it would let an enabled SeBackupPrivilege bypass the read lock. No write/delete sharing.
        uint access = 0x80020000U | (movable ? 0x00010000U : 0U);
        SafeFileHandle h = CreateFileW(path,access,directory ? 3U : 1U,IntPtr.Zero,3,directory ? 0x02200000U : 0x00200000U,IntPtr.Zero);
        if(h.IsInvalid) {
            h.Dispose();
            if(!directory) {
                // A directory or junction in place of a file cannot be opened above: that is final, not LESEN.
                // FILE_READ_ATTRIBUTES only, full sharing; this handle never reads content.
                using(SafeFileHandle probe = CreateFileW(path,0x80U,7U,IntPtr.Zero,3,0x02200000U,IntPtr.Zero)) {
                    Info kind;
                    if(!probe.IsInvalid && GetFileInformationByHandle(probe,out kind)) {
                        if((kind.Attributes & 0x400U)!=0) throw new IOException("REPARSE: Verknuepfung abgelehnt");
                        if((kind.Attributes & 0x10U)!=0) throw new IOException("FORMAT: Dateityp falsch");
                    }
                }
            }
            throw new IOException("LESEN: Oeffnen fehlgeschlagen");
        }
        try {
            Info info;
            if(!GetFileInformationByHandle(h,out info)) throw new IOException("LESEN: Dateiinformation fehlt");
            if((info.Attributes & 0x400U)!=0) throw new IOException("REPARSE: Verknuepfung abgelehnt");
            if(info.Links != 1) throw new IOException("HARDLINK: Link-Zahl ist nicht eins");
            if(((info.Attributes & 0x10U)!=0) != directory) throw new IOException("FORMAT: Dateityp falsch");
            if(!String.IsNullOrEmpty(expected)) {
                IntPtr owner,group,dacl,sacl,sd;
                uint rc = GetSecurityInfo(h,1,1,out owner,out group,out dacl,out sacl,out sd);
                if(rc!=0) throw new IOException("BESITZER: Besitzer nicht lesbar");
                try {
                    SecurityIdentifier actual = new SecurityIdentifier(owner);
                    SecurityIdentifier wanted;
                    // An unresolvable expected name is a refusal with its own rule, not a tool error.
                    try {
                        wanted = expected.StartsWith("S-1-",StringComparison.OrdinalIgnoreCase)
                            ? new SecurityIdentifier(expected)
                            : (SecurityIdentifier)new NTAccount(expected).Translate(typeof(SecurityIdentifier));
                    } catch(SystemException) { throw new IOException("BESITZER: erwarteter Besitzer nicht aufloesbar"); }
                    if(!actual.Equals(wanted)) throw new IOException("BESITZER: falscher Besitzer");
                } finally { LocalFree(sd); }
            }
            byte[] bytes = null;
            if(!directory) {
                // Non-owning FileStream: same already checked handle, no path re-open.
                using(SafeFileHandle alias = new SafeFileHandle(h.DangerousGetHandle(),false))
                using(FileStream stream = new FileStream(alias,FileAccess.Read))
                using(MemoryStream buffer = new MemoryStream()) {
                    stream.CopyTo(buffer); bytes = buffer.ToArray();
                }
            }
            return new KsChecked { Handle=h, Bytes=bytes };
        } catch { h.Dispose(); throw; }
    }
}
'@

$utf8 = New-Object Text.UTF8Encoding($false, $true)
function Json-Text($bytes) {
    $text = $utf8.GetString($bytes).TrimStart([char]0xfeff)
    return ($text | ConvertFrom-Json)
}
function Hash-Bytes($bytes) {
    $sha = [Security.Cryptography.SHA256]::Create()
    try { return ([BitConverter]::ToString($sha.ComputeHash($bytes))).Replace('-','').ToLowerInvariant() }
    finally { $sha.Dispose() }
}
function Write-Json($path, $value) {
    [IO.File]::WriteAllText($path, ($value | ConvertTo-Json -Depth 20 -Compress), $utf8)
}
function Log-Entry($value) {
    $p = Join-Path $Wurzel ('protokoll\' + [DateTime]::UtcNow.ToString('yyyyMMdd') + '.log')
    [IO.File]::AppendAllText($p, ($value | ConvertTo-Json -Depth 20 -Compress) + [Environment]::NewLine, $utf8)
}
function Refuse([string]$rule) { throw ($rule + ': abgelehnt') }
function Check-Form($f, [string]$id) {
    if ($null -ne $f.PSObject.Properties['probe'] -and $f.probe -isnot [bool]) { Refuse 'FORMAT' }
    $probe = ($null -ne $f.PSObject.Properties['probe'] -and $f.probe -eq $true)
    $required = @('version','antrag_id','klasse','ordner','sha256','abhaengigkeiten',
                  'begruendung','rueckgaengig','zeit')
    if (-not $probe) { $required += @('ticket','kommentar_url') }
    foreach ($field in $required) {
        if ($null -eq $f.PSObject.Properties[$field]) { Refuse 'FORMAT' }
    }
    if ($f.version -isnot [int] -or $f.version -ne 1 -or
        $f.antrag_id -isnot [string] -or $f.ordner -isnot [string] -or
        $f.klasse -isnot [string] -or $f.sha256 -isnot [string] -or
        $f.antrag_id -cnotmatch '^[a-z0-9-]+$' -or
        $f.antrag_id -cne $id -or $f.ordner -cne ('freigaben\' + $id + '\') -or
        $f.sha256 -notmatch '^[a-fA-F0-9]{64}$' -or $f.abhaengigkeiten -isnot [array] -or
        $f.klasse -cnotin @('system','paket','firewall','dienst','aufgabe','sonst','datei-rechte',
                          'konten-rechte','zugangsdaten','loeschen','nachricht','schutz','freigabe-dienst')) { Refuse 'FORMAT' }
    foreach ($field in @('begruendung','rueckgaengig','zeit')) {
        if ($f.$field -isnot [string] -or [string]::IsNullOrWhiteSpace($f.$field)) { Refuse 'FORMAT' }
    }
    # E9 has no ticket/comment. Only a boolean probe may omit these metadata;
    # the installed-script hash and one-shot conditions are STILL checked below.
    if ($probe) {
        if ($null -ne $f.PSObject.Properties['ticket'] -and $null -ne $f.ticket -and
            ($f.ticket -isnot [int] -or $f.ticket -le 0)) { Refuse 'FORMAT' }
        if ($null -ne $f.PSObject.Properties['kommentar_url'] -and $null -ne $f.kommentar_url -and
            $f.kommentar_url -isnot [string]) { Refuse 'FORMAT' }
    } else {
        if ($f.ticket -isnot [int] -or $f.ticket -le 0 -or
            $f.kommentar_url -isnot [string] -or [string]::IsNullOrWhiteSpace($f.kommentar_url)) { Refuse 'FORMAT' }
    }
    $null = [DateTimeOffset]::Parse($f.zeit)
    $seen = @('skript.ps1')
    foreach ($dep in $f.abhaengigkeiten) {
        if ($null -eq $dep -or $null -eq $dep.PSObject.Properties['datei'] -or
            $null -eq $dep.PSObject.Properties['sha256']) { Refuse 'FORMAT' }
        $name = $dep.datei
        # Windows reserved names, streams, trailing dots/spaces and duplicates forbidden too.
        if ($name -isnot [string] -or $name -notmatch '^[a-zA-Z0-9_-][a-zA-Z0-9_.-]*$' -or
            $name.Contains('..') -or $name.EndsWith('.') -or $name -in $seen -or
            $name -match '^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(\.|$)' -or
            $dep.sha256 -isnot [string] -or $dep.sha256 -notmatch '^[a-fA-F0-9]{64}$') { Refuse 'FORMAT' }
        $seen += $name
    }
    if ($null -ne $f.PSObject.Properties['probe'] -and $f.probe -isnot [bool]) { Refuse 'FORMAT' }
}
function Switch-On {
    try {
        $s = Json-Text ([IO.File]::ReadAllBytes((Join-Path $Wurzel 'vertretung.json')))
        if ($s.version -ne 1 -or $s.verlauf -isnot [array]) { return $false }
        $last = $null; $now = [DateTimeOffset]::UtcNow
        foreach ($e in $s.verlauf) {
            if ($e.stand -cnotin @('an','aus')) { return $false }
            $time = [DateTimeOffset]::Parse($e.zeit)
            if ($time.Offset -ne [TimeSpan]::Zero) { return $false }
            if ($time -le $now -and ($null -eq $last -or $time -ge $last.time)) {
                $last = @{time=$time; stand=$e.stand}
            }
        }
        return ($null -ne $last -and $last.stand -ceq 'an')
    } catch { return $false }
}
function Check-Source([string]$value, [string]$work, $allowed, [bool]$commandName = $false) {
    $value = $value.Replace('${PSScriptRoot}', $work).Replace('$PSScriptRoot', $work)
    # Dynamic names and extensionless PATH resolution remain outside this second layer.
    if ($value.Contains('$')) { return }
    if ($commandName -and $value -match '^[^/\\:]+\.exe$') {
        $local = [IO.Path]::GetFullPath((Join-Path $work $value))
        if ($local -in $allowed) { return }
        # A native command name is not an implicit path into the work directory.
        # Resolve only Application metadata; never execute the discovered program.
        $native = @(Get-Command -Name $value -CommandType Application -ErrorAction SilentlyContinue)
        if ($native.Count -eq 0) { Refuse 'QUELLE' }
        $value = $native[0].Path
    }
    if ($value -notmatch '[/\\:]|\.(ps1|psm1|psd1|exe|cmd|bat|dll)$') { return }
    try {
        if (-not [IO.Path]::IsPathRooted($value)) { $value = Join-Path $work $value }
        $full = [IO.Path]::GetFullPath($value)
    } catch { Refuse 'QUELLE' }
    if ($full -in $allowed) { return }
    foreach ($base in @('C:\Windows\', 'C:\Program Files\', 'C:\Program Files (x86)\')) {
        if ($full.StartsWith($base, [StringComparison]::OrdinalIgnoreCase)) { return }
    }
    Refuse 'QUELLE'
}
function Source-Value($element) {
    if ($element -is [Management.Automation.Language.StringConstantExpressionAst] -or
        $element -is [Management.Automation.Language.ExpandableStringExpressionAst]) {
        return $element.Value
    }
    return $element.Extent.Text
}
function Command-Source($elements, [string]$cmdlet, [string[]]$sourceNames, [bool]$positionalSource = $true) {
    # Use installed cmdlet metadata: unrelated parameter values are not sources.
    $metadata = (Get-Command $cmdlet -CommandType Cmdlet -ErrorAction Stop).Parameters
    $positional = $null; $named = $null
    for ($i=1; $i -lt $elements.Count; $i++) {
        $el = $elements[$i]
        if ($el -isnot [Management.Automation.Language.CommandParameterAst]) {
            if ($null -eq $positional) { $positional = $el }
            continue
        }
        $parameter = $el.ParameterName
        $matches = @($metadata.Values | Where-Object {
            $_.Name -ieq $parameter -or $parameter -in $_.Aliases
        })
        if ($matches.Count -eq 0) {
            $matches = @($metadata.Values | Where-Object {
                $_.Name.StartsWith($parameter, [StringComparison]::OrdinalIgnoreCase)
            })
        }
        if ($matches.Count -ne 1) { Refuse 'QUELLE' }
        $binding = $matches[0]
        $value = $el.Argument # -Name:value is contained in the parameter AST.
        if ($null -eq $value -and $binding.ParameterType -ne [Management.Automation.SwitchParameter]) {
            $i++
            if ($i -ge $elements.Count -or
                $elements[$i] -is [Management.Automation.Language.CommandParameterAst]) { Refuse 'QUELLE' }
            $value = $elements[$i]
        }
        if ($binding.Name -in $sourceNames) {
            if ($null -ne $named) { Refuse 'QUELLE' }
            $named = $value
        }
    }
    if ($null -ne $named) { return $named }
    if ($positionalSource) { return $positional }
    return $null
}
function Check-Muster([string]$text) {
    foreach ($rule in $script:liste.muster) {
        if ([regex]::IsMatch($text, $rule.regex, [Text.RegularExpressions.RegexOptions]::IgnoreCase)) {
            Refuse $rule.id
        }
    }
}
function Check-Text([string]$text, [string]$work, $allowed) {
    Check-Muster $text
    $tokens = $null; $errors = $null
    $ast = [Management.Automation.Language.Parser]::ParseInput($text, [ref]$tokens, [ref]$errors)
    if ($errors.Count -gt 0) { Refuse 'PARSE' }
    # using module/assembly is not a CommandAst, but loads code before the body.
    foreach ($using in $ast.FindAll({param($a)
        $a -is [Management.Automation.Language.UsingStatementAst]
    }, $true)) {
        if ([string]$using.UsingStatementKind -in @('Module', 'Assembly')) {
            if ($null -eq $using.Name) { Refuse 'QUELLE' } # module specifications not resolved here
            Check-Source (Source-Value $using.Name) $work $allowed
        }
    }
    $commands = $ast.FindAll({param($a) $a -is [Management.Automation.Language.CommandAst]}, $true)
    foreach ($command in $commands) {
        $elements = @($command.CommandElements)
        $name = $command.GetCommandName()
        # Module-qualified cmdlets are command identities, not relative file paths.
        # Validate the module's installed location, then use its canonical cmdlet name
        # for the SAME source-argument checks (including qualified loader cmdlets).
        if ($name -match '^[a-zA-Z0-9_.-]+\\[a-zA-Z][a-zA-Z0-9-]*$') {
            $qualified = @(Get-Command -Name $name -CommandType Cmdlet -ErrorAction SilentlyContinue)
            if ($qualified.Count -ne 1 -or $null -eq $qualified[0].Module) { Refuse 'QUELLE' }
            Check-Source $qualified[0].Module.Path $work $allowed
            $name = $qualified[0].Name
        }
        $source = $null
        $sourceIsCommand = $false
        if ($command.InvocationOperator -in @([Management.Automation.Language.TokenKind]::Dot,
                                              [Management.Automation.Language.TokenKind]::Ampersand)) {
            $source = $elements[0]
            $sourceIsCommand = $true
        } elseif ($name -imatch '^(Start-Process|saps|start|Import-Module|ipmo)$') {
            if ($name -imatch '^(Start-Process|saps|start)$') {
                $source = Command-Source $elements 'Microsoft.PowerShell.Management\Start-Process' @('FilePath')
                $sourceIsCommand = $true
            } else {
                $source = Command-Source $elements 'Microsoft.PowerShell.Core\Import-Module' @('Name')
            }
        } elseif ($name -imatch '^(Add-Type|Invoke-Item|ii)$') {
            if ($name -ieq 'Add-Type') {
                $source = Command-Source $elements 'Microsoft.PowerShell.Utility\Add-Type' @('Path','LiteralPath') $false
            } else {
                $source = Command-Source $elements 'Microsoft.PowerShell.Management\Invoke-Item' @('Path','LiteralPath')
            }
        } elseif ($null -ne $name) { Check-Source $name $work $allowed $true }
        if ($null -ne $source) {
            Check-Source (Source-Value $source) $work $allowed $sourceIsCommand
        }
        # Literal cmd /c and /k command heads are executable sources, not data.
        # This is not a complete cmd parser (expansion/escaping remain bot-reviewed).
        if ($name -imatch '(^|[/\\])(cmd)(\.exe)?$') {
            for ($i=1; $i -lt $elements.Count; $i++) {
                if ((Source-Value $elements[$i]) -imatch '^/[ck]$') {
                    $parts = @()
                    for ($j=$i+1; $j -lt $elements.Count; $j++) {
                        $value = Source-Value $elements[$j]
                        # PowerShell already removed argument quotes. Preserve a literal
                        # path argument as one cmd token, including spaces in its name.
                        if ($value -match '\s' -and ($value -match '^(?:[a-zA-Z]:[/\\]|\.[/\\]|[/\\]{2})')) {
                            $parts += '"' + $value + '"'
                        } else { $parts += $value }
                    }
                    $cmdText = $parts -join ' '
                    foreach ($head in ($cmdText -split '[&|]')) {
                        if ($head -match '^\s*(?:call\s+)?(?:"([^"]+)"|([^\s]+))') {
                            $target = if ($matches[1]) { $matches[1] } else { $matches[2] }
                            Check-Source $target $work $allowed $true
                        }
                    }
                    break
                }
            }
        }
        # Reparse literal interpreter command text; it is code, not a data path.
        # Dynamic/constructed commands remain outside this second layer.
        if ($name -imatch '(^|[/\\])(powershell|pwsh)(\.exe)?$') {
            for ($i=1; $i -lt $elements.Count; $i++) {
                $arg = $elements[$i]
                if ($arg.Extent.Text -imatch '^-(File|f)$' -and $i+1 -lt $elements.Count) {
                    Check-Source (Source-Value $elements[$i+1]) $work $allowed
                    break # subsequent arguments belong to the script, not the interpreter
                }
                if ($arg.Extent.Text -imatch '^-(c|co|com|comm|comma|comman|command)$') {
                    if ($i+1 -ge $elements.Count) { Refuse 'QUELLE' }
                    $parts = @()
                    for ($j=$i+1; $j -lt $elements.Count; $j++) {
                        $parts += Source-Value $elements[$j]
                    }
                    Check-Text ($parts -join ' ') $work $allowed
                    break
                }
            }
        }
    }
}

# OS boundary shared with installer/probes by dot-sourcing this library.
# Undocumented registry read: B5 E2 must measure this on the actual C: volume.
function Get-Computerschutz {
    try {
        $key = Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\SPP\Clients' -ErrorAction Stop
        $name = '{09F7EDC5-294E-4180-AF6A-FB0E6A0E9513}'
        $property = $key.PSObject.Properties[$name]
        if ($null -eq $property -or $property.Value -isnot [string[]]) { return 'unbekannt' }
        $volumes = @($property.Value)
        foreach ($v in $volumes) {
            if ($v -notmatch '^\\\\\?\\Volume\{[a-fA-F0-9-]{36}\}\\$') { return 'unbekannt' }
        }
        $volume = Get-CimInstance Win32_Volume -Filter "DriveLetter='C:'" -ErrorAction Stop
        if ($null -eq $volume -or [string]::IsNullOrWhiteSpace($volume.DeviceID)) { return 'unbekannt' }
        if ($volume.DeviceID -in $volumes) { return 'an' }
        return 'aus'
    } catch { return 'unbekannt' }
}
function Get-LetzterPunkt {
    $points = @(Get-ComputerRestorePoint -ErrorAction Stop | Sort-Object SequenceNumber -Descending)
    if ($points.Count -eq 0) { return $null }
    $creation = $points[0].CreationTime
    if ($creation -is [DateTime]) { return [DateTimeOffset]$creation }
    return [DateTimeOffset][Management.ManagementDateTimeConverter]::ToDateTime([string]$creation)
}
function Get-PunktPlatz {
    $used = @(Get-CimInstance Win32_ShadowStorage -ErrorAction Stop | ForEach-Object { [long]$_.UsedSpace })
    return [long](($used | Measure-Object -Sum).Sum)
}
function New-SystemPunkt([string]$id) {
    Checkpoint-Computer -Description ('KS-Freigabe ' + $id) -RestorePointType MODIFY_SETTINGS -ErrorAction Stop
}
# SYSTEM has no winget alias. Only the exact Microsoft package folder name counts;
# the highest version is the only candidate, no fallback to an older one.
function Select-WingetOrdner([string[]]$Namen) {
    $beste = $null; $version = $null
    foreach ($name in $Namen) {
        if ($name -cmatch '^Microsoft\.DesktopAppInstaller_([0-9]+\.[0-9]+\.[0-9]+\.[0-9]+)_x64__8wekyb3d8bbwe$') {
            $kandidat = [version]$matches[1]
            if ($null -eq $version -or $kandidat -gt $version) { $beste = $name; $version = $kandidat }
        }
    }
    return $beste
}
# Parameters are the test seam only; the queue calls this without arguments.
function Get-WingetOrdner([string]$Basis = 'C:\Program Files\WindowsApps', [string]$Besitzer = 'S-1-5-18') {
    try {
        $name = Select-WingetOrdner @(Get-ChildItem -LiteralPath $Basis -Directory -ErrorAction Stop | ForEach-Object { $_.Name })
        if (-not $name) { throw 'kein passender Ordner' }
        $ordner = Join-Path $Basis $name
        # No link, link count one, expected owner. Handles are closed at once.
        ([KsNative]::Open($ordner, $Besitzer, $true, $false)).Dispose()
        ([KsNative]::Open((Join-Path $ordner 'winget.exe'), $Besitzer, $false, $false)).Dispose()
    } catch { throw 'SICHERUNG: winget nicht belegt' }
    return $ordner
}
function Save-Vorher([string]$klasse, [string]$ziel, [string]$winget) {
    $null = [IO.Directory]::CreateDirectory($ziel)
    switch ($klasse) {
        'paket' {
            # PowerShell 5.1 turns native stderr into a terminating error under Stop.
            $ErrorActionPreference = 'Continue' # function-local; the exit code decides
            try {
                $lines = & (Join-Path $winget 'winget.exe') list --accept-source-agreements --disable-interactivity 2>&1
                $code = $LASTEXITCODE
            } catch { throw 'SICHERUNG: Paketliste nicht startbar' }
            if ($code -ne 0) { throw 'SICHERUNG: Paketliste fehlgeschlagen' }
            # Exit 0 without a list on stdout is no usable backup (stderr lines do not count).
            if (@($lines | Where-Object { $_ -isnot [Management.Automation.ErrorRecord] -and "$_".Trim() }).Count -eq 0) {
                throw 'SICHERUNG: Paketliste leer'
            }
            [IO.File]::WriteAllLines((Join-Path $ziel 'paketliste.txt'), [string[]]$lines, $utf8)
        }
        'firewall' {
            & netsh.exe advfirewall export (Join-Path $ziel 'firewall.wfw') | Out-Null
            if ($LASTEXITCODE -ne 0 -or -not [IO.File]::Exists((Join-Path $ziel 'firewall.wfw'))) { throw 'SICHERUNG: Export fehlgeschlagen' }
        }
        'aufgabe' {
            # Export every existing task; the request need not invent a task-name field.
            $tasks = @(Get-ScheduledTask -ErrorAction Stop)
            $index = 0
            foreach ($task in $tasks) {
                $xml = & schtasks.exe /query /tn ($task.TaskPath + $task.TaskName) /xml
                if ($LASTEXITCODE -ne 0) { throw 'SICHERUNG: Task-XML fehlgeschlagen' }
                [IO.File]::WriteAllLines((Join-Path $ziel ('task-' + $index + '.xml')), [string[]]$xml, $utf8)
                $index++
            }
        }
    }
    return $ziel
}
function Test-PunktFrisch($zeit) {
    if ($null -eq $zeit) { return $false }
    $age = [DateTimeOffset]::UtcNow - [DateTimeOffset]$zeit
    return ($age.TotalHours -ge 0 -and $age.TotalHours -lt 24) # MUTATION-24H
}
function Get-PunktDeckung([string]$id) {
    $schutz = Get-Computerschutz
    if ($schutz -cnotin @('an','aus','unbekannt')) { $schutz = 'unbekannt' }
    if ($schutz -ne 'an') { return @{gedeckt=$false; punkt=('ungedeckt: Computerschutz ' + $schutz); messzeile=''} }
    try {
        $last = Get-LetzterPunkt
        if (Test-PunktFrisch $last) {
            return @{gedeckt=$true; punkt=('gedeckt ' + ([DateTimeOffset]$last).ToUniversalTime().ToString('o'));
                     messzeile=('gedeckt durch Punkt vom ' + ([DateTimeOffset]$last).ToUniversalTime().ToString('o'))}
        }
        $before = Get-PunktPlatz
        $watch = [Diagnostics.Stopwatch]::StartNew()
        $ok = $true
        try { New-SystemPunkt $id } catch { $ok = $false }
        $watch.Stop()
        $after = Get-PunktPlatz
        $measurement = 'Messung Punkt: Computerschutz=' + $schutz + ' Dauer=' + $watch.Elapsed.TotalSeconds.ToString([Globalization.CultureInfo]::InvariantCulture) +
            ' Platz=' + $before + '->' + $after + ' Zeit=' + [DateTimeOffset]::UtcNow.ToString('o')
        $last = Get-LetzterPunkt
        if ($ok -and (Test-PunktFrisch $last)) {
            return @{gedeckt=$true; punkt=('angelegt ' + ([DateTimeOffset]$last).ToUniversalTime().ToString('o')); messzeile=$measurement}
        }
        return @{gedeckt=$false; punkt='ungedeckt: Punkt nicht angelegt'; messzeile=$measurement}
    } catch { return @{gedeckt=$false; punkt='ungedeckt: Punkt nicht belegbar'; messzeile=''} }
}
# Loading functions alone never reads/creates the production root or executes a queue.
if ($MyInvocation.InvocationName -eq '.') { return }

$held = New-Object 'System.Collections.Generic.List[System.IDisposable]' 
$lock = $null
try {
    # Root is installed by administrators, not owned by the bot. Pin ancestors before child access.
    $rootHandle = [KsNative]::Open($Wurzel, $null, $true, $false)
    $held.Add($rootHandle)
    if ($PSBoundParameters.Count -gt 0 -and [KsNative]::FinalPath($rootHandle.Handle).TrimEnd('\') -ieq $echt) {
        [Console]::Error.WriteLine('Testparameter an echter Wurzel abgelehnt')
        exit 2
    }
    # Test roots never touch restoration/backup APIs without an explicit OS double.
    if ($Wurzel -ine $echt) {
        function Get-Computerschutz { return 'unbekannt' }
        function Get-LetzterPunkt { throw 'Test-Wurzel: SystemElement fehlt' }
        function Get-PunktPlatz { throw 'Test-Wurzel: SystemElement fehlt' }
        function New-SystemPunkt { throw 'Test-Wurzel: SystemElement fehlt' }
        function Save-Vorher { throw 'SICHERUNG: SystemElement fehlt' }
        function Get-WingetOrdner { throw 'SICHERUNG: SystemElement fehlt' }
        if ($SystemElement) { . $SystemElement }
    }
    foreach ($dir in @('freigaben','verbraucht','arbeit','ausgang','protokoll')) {
        $held.Add([KsNative]::Open((Join-Path $Wurzel $dir), $null, $true, $false))
    }
    # One queue worker; no wait/time limit. An overlapping invocation fails closed.
    $lock = [IO.File]::Open((Join-Path $Wurzel 'arbeit\wrapper.lock'), [IO.FileMode]::OpenOrCreate,
                          [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
    $script:liste = Json-Text ([IO.File]::ReadAllBytes((Join-Path $PSScriptRoot 'sperrliste.json')))
    if ($liste.version -ne 1 -or @($liste.klassen).Count -ne 7 -or @($liste.muster).Count -eq 0) { Refuse 'SPERRLISTE' }
    foreach ($rule in $liste.muster) { $null = [regex]::new($rule.regex) }
    $files = @(Get-ChildItem -LiteralPath (Join-Path $Wurzel 'freigaben') -Filter '*.json' | Sort-Object Name)
    foreach ($file in $files) {
        $id = $file.BaseName
        # File names are never trusted path fragments, including on error paths.
        if ($id -cnotmatch '^[a-z0-9-]+$') {
            Log-Entry @{urteil='abgelehnt'; regel='FORMAT'; grund='ungueltiger Dateiname'}
            continue
        }
        $result = [ordered]@{exit=$null; hash=''; zeit=[DateTime]::UtcNow.ToString('o');
                            ausgabe_ende=@(); urteil='abgelehnt'; regel=''; punkt=''}
        $f = $null; $approval = $null; $directory = $null
        $temporary = $false; $consumed = $false; $output = @(); $reason = ''; $winget = ''
        $destination = Join-Path $Wurzel ('verbraucht\' + $id + '.json')
        try {
            # Keep the approval handle until atomic handle-based consumption.
            $approval = [KsNative]::Open($file.FullName, $ErwarteterBesitzer, $false, $true)
            $f = Json-Text $approval.Bytes
            Check-Form $f $id
            $reason = $f.begruendung
            if ([IO.File]::Exists($destination)) { Refuse 'VERBRAUCHT' }
            $directory = [KsNative]::Open((Join-Path $Wurzel ('freigaben\' + $id)), $ErwarteterBesitzer, $true, $false)
            $work = Join-Path $Wurzel ('arbeit\' + $id)
            $null = [IO.Directory]::CreateDirectory($work)
            $workHandle = [KsNative]::Open($work, $null, $true, $false)
            try {
                $parts = @(@{datei='skript.ps1'; sha256=$f.sha256}) + @($f.abhaengigkeiten)
                $texts = @(); $batchTexts = @(); $allowed = @()
                foreach ($part in $parts) {
                    $source = Join-Path $Wurzel ('freigaben\' + $id + '\' + $part.datei)
                    $inputFile = [KsNative]::Open($source, $ErwarteterBesitzer, $false, $false)
                    try { $bytes = $inputFile.Bytes } finally { $inputFile.Dispose() }
                    $copy = Join-Path $work $part.datei
                    [IO.File]::WriteAllBytes($copy, $bytes)
                    # Hash the actual protected copy, never re-open the bot source.
                    $hash = Hash-Bytes ([IO.File]::ReadAllBytes($copy))
                    if ($part.datei -eq 'skript.ps1') { $result.hash = $hash }
                    if ($hash -ine $part.sha256) { Refuse 'HASH' }
                    $allowed += $copy
                    if ($part.datei -match '\.(ps1|psm1|psd1)$') { $texts += $utf8.GetString($bytes).TrimStart([char]0xfeff) }
                    if ($part.datei -match '\.(bat|cmd)$') { $batchTexts += $utf8.GetString($bytes).TrimStart([char]0xfeff) }
                }
                $isProbe = ($null -ne $f.PSObject.Properties['probe'] -and $f.probe -eq $true)
                if ($isProbe) {
                    if ([IO.File]::Exists((Join-Path $Wurzel 'probe.json'))) { Refuse 'PROBE' }
                    $probeHash = Hash-Bytes ([IO.File]::ReadAllBytes((Join-Path $Wurzel 'probe_skript.ps1')))
                    if ($probeHash -ine $f.sha256) { Refuse 'PROBE' }
                } elseif (-not (Switch-On)) { $temporary = $true; Refuse 'SCHALTER' }
                if ($f.klasse -in $liste.klassen) { Refuse 'KLASSE' }
                foreach ($text in $texts) { Check-Text $text $work $allowed }
                # Batch is text, but not PowerShell syntax. Apply the SAME startlist;
                # never send it through the PowerShell AST or weaken pattern rules.
                foreach ($text in $batchTexts) { Check-Muster $text }
                if ($f.klasse -in @('system','dienst')) {
                    $deckung = Get-PunktDeckung $id
                    $result.punkt = $deckung.punkt
                    Log-Entry @{antrag_id=$id; punkt=$result.punkt; messzeile=$deckung.messzeile}
                    if (-not $deckung.gedeckt) { $temporary = $true; Refuse 'PUNKT' } # MUTATION-UNGedeckt
                } else {
                    $result.punkt = 'keiner (Klasse ' + $f.klasse + ')'
                    $vorher = ''
                    if ($f.klasse -in @('paket','firewall','aufgabe')) {
                        $temporary = $true
                        # Resolved once, before consumption; backup and PATH share it.
                        if ($f.klasse -eq 'paket') { $winget = Get-WingetOrdner }
                        $vorher = Save-Vorher $f.klasse (Join-Path $work 'vorher') $winget
                        $temporary = $false
                    }
                    Log-Entry @{antrag_id=$id; punkt=$result.punkt; rueckgaengig=$f.rueckgaengig; vorher=$vorher}
                }
                # Log before execution, and before consuming: log failure prevents execution.
                Log-Entry @{antrag_id=$id; skript=(Join-Path $work 'skript.ps1'); hash=$result.hash;
                            begruendung=$reason; urteil='laufend'; regel=$(if ($isProbe) {'Probe'} else {''})}
                $approval.Move($destination) # MUTATION-VERBRAUCH
                $consumed = $true
                $approval.Dispose(); $approval = $null
                # Fixed trusted Windows interpreter, no PATH lookup; no execution timeout.
                $exe = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
                $start = New-Object Diagnostics.ProcessStartInfo
                $start.FileName = $exe
                $start.Arguments = '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + (Join-Path $work 'skript.ps1') + '"'
                $start.WorkingDirectory = $work
                $start.UseShellExecute = $false
                $start.CreateNoWindow = $true
                $start.RedirectStandardInput = $true
                $start.RedirectStandardOutput = $true
                $start.RedirectStandardError = $true
                # Child only: the checked folder wins over any same-named program.
                if ($winget) { $start.EnvironmentVariables['PATH'] = $winget + ';' + $start.EnvironmentVariables['PATH'] }
                $process = New-Object Diagnostics.Process
                $process.StartInfo = $start
                try {
                    $null = $process.Start()
                    $process.StandardInput.Close()
                    # Drain both pipes concurrently: no deadlock and no native stderr exception.
                    $stdout = $process.StandardOutput.ReadToEndAsync()
                    $stderr = $process.StandardError.ReadToEndAsync()
                    $process.WaitForExit()
                    $outText = $stdout.GetAwaiter().GetResult()
                    $errText = $stderr.GetAwaiter().GetResult()
                    $output = @()
                    foreach ($streamText in @($outText, $errText)) {
                        if ($streamText.Length -gt 0) {
                            $output += @($streamText.TrimEnd([char]13,[char]10) -split '\r?\n')
                        }
                    }
                    $result.exit = $process.ExitCode
                } finally { $process.Dispose() }
                $result.urteil = 'ausgefuehrt'
                $result.regel = $(if ($isProbe) {'Probe'} else {''})
                $result.ausgabe_ende = @($output | Select-Object -Last 20) # F6: BAUCH, full output in log.
                if ($isProbe) { Write-Json (Join-Path $Wurzel 'probe.json') @{zeit=$result.zeit; hash=$result.hash} }
            } finally { $workHandle.Dispose() }
        } catch {
            # Never log raw exceptions, paths or source text from failed/untrusted input.
            $message = $_.Exception.ToString()
            $result.regel = 'PRUEFFEHLER'
            foreach ($rule in @('FORMAT','VERBRAUCHT','BESITZER','REPARSE','HARDLINK','HASH','SCHALTER',
                                'KLASSE','QUELLE','PARSE','PROBE','LESEN','VERBRAUCH','PUNKT','SICHERUNG') + @($liste.muster.id)) {
                if ($message.Contains($rule + ':')) { $result.regel = $rule; break }
            }
            # No readable/verified input yet: a later queue run may retry safely.
            # Proven owner/type/hash/source failures remain final; no check is skipped.
            if ($result.regel -eq 'LESEN') { $temporary = $true }
            if (-not $temporary -and -not $consumed) {
                if ([IO.File]::Exists($destination)) {
                    # Preserve the first tombstone; archive repeated submissions separately.
                    $destination = Join-Path $Wurzel ('verbraucht\' + $id + '.abgelehnt.' + [Guid]::NewGuid().ToString('N') + '.json')
                }
                if ($null -ne $approval) { $approval.Move($destination); $consumed = $true }
                else {
                    # Untrusted owner/reparse/hardlink cannot be read; atomic move of directory entry only.
                    [IO.File]::Move($file.FullName, $destination); $consumed = $true
                }
            }
        } finally {
            if ($null -ne $approval) { $approval.Dispose() }
            if ($null -ne $directory) { $directory.Dispose() }
        }
        Write-Json (Join-Path $Wurzel ('ausgang\' + $id + '.json')) $result
        if ($consumed) { Write-Json ([IO.Path]::ChangeExtension($destination, '.ergebnis.json')) $result }
        Log-Entry @{antrag_id=$id; skript='skript.ps1'; hash=$result.hash; begruendung=$reason;
                    ausgabe=$output; exit=$result.exit; urteil=$result.urteil; regel=$result.regel; punkt=$result.punkt}
    }
} catch {
    # Logging itself may fail: report a safe constant to stderr; never silently succeed.
    try { Log-Entry @{urteil='abgelehnt'; regel='STARTFEHLER'} } catch { [Console]::Error.WriteLine('STARTFEHLER: Protokoll nicht schreibbar') }
    [Console]::Error.WriteLine('STARTFEHLER: keine weitere Ausfuehrung')
    exit 1
} finally {
    if ($null -ne $lock) { $lock.Dispose() }
    foreach ($h in $held) { $h.Dispose() }
}
