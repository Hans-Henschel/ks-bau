# S5/F7. Only append journal entries; the caller (B2) owns the UAC/journal UI.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][ValidateSet('an','aus')][string]$Stand,
    [string]$Wurzel = 'C:\ProgramData\KS-Freigabe'
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2
try {
    $datei = Join-Path $Wurzel 'vertretung.json'
    # Exclusive stream covers read/append/write, so concurrent writers cannot lose history.
    $stream = [IO.File]::Open($datei, [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
    try {
        $reader = New-Object IO.StreamReader($stream, (New-Object Text.UTF8Encoding($false,$true)), $true, 1024, $true)
        try { $text = $reader.ReadToEnd() } finally { $reader.Dispose() }
        if ($stream.Length -eq 0) { $data = [pscustomobject]@{version=1; verlauf=@()} }
        else {
            $data = $text | ConvertFrom-Json
            if ($data.version -ne 1 -or $data.verlauf -isnot [array]) { throw 'Schalter: ungueltiger Bestand' }
            foreach ($entry in $data.verlauf) {
                if ($entry.stand -cnotin @('an','aus') -or [DateTimeOffset]::Parse($entry.zeit).Offset -ne [TimeSpan]::Zero) { throw 'Schalter: ungueltiger Bestand' }
            }
        }
        $data.verlauf = @($data.verlauf) + @([ordered]@{zeit=[DateTimeOffset]::UtcNow.ToString('o'); stand=$Stand.ToLowerInvariant()})
        $bytes = (New-Object Text.UTF8Encoding($false)).GetBytes(($data | ConvertTo-Json -Depth 20 -Compress))
        $stream.Position = 0
        $stream.Write($bytes, 0, $bytes.Length)
        $stream.SetLength($bytes.Length)
        $stream.Flush($true)
    } finally { $stream.Dispose() }
} catch { Write-Error $_; exit 1 }
