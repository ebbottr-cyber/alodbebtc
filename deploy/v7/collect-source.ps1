#Requires -Version 5.1
[CmdletBinding()]
param(
    [string]$Root = 'C:\ProgramData\ALODBEBTC',
    [string]$FreqaiRoot = 'C:\ALODBE-FREQAI',
    [string]$KaiserRoot = 'C:\ALODBE-KAISER',
    [string]$BistRoot = 'C:\ProgramData\ALODBEBTC-BIST',
    [string]$NasdaqRoot = 'C:\ProgramData\ALODBEBTC-NASDAQ',
    [string]$AcademyRoot = 'C:\ProgramData\ALODBEBTC-AI',
    [string]$OutputDirectory = $env:USERPROFILE,
    [switch]$InventoryOnly
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

$sourceExtensions = @('.py', '.ps1', '.psm1', '.js', '.mjs', '.cjs', '.ts', '.tsx', '.jsx', '.html', '.css', '.webmanifest')
$excludedDirs = '^(state|var|data|db|cache|logs?|models?|backups?|venv|env|node_modules|site-packages|__pycache__|dist|build|wheelhouse|results?|reports?|research|exports?|artifacts?|private|secrets?|wallets?|credentials?|releases|histor(?:y|ical))([._-]|$)'
$excludedNames = '(^|[._-])(secret|credential|wallet|password|passwd|token|private[_-]?key|backup|archive|dump)([._-]|$)'
$credentialMarkers = @'
(?ix)
-----BEGIN\s+(?:[\w-]+\s+)*PRIVATE\s+KEY-----
| \b(?:ghp_|gho_|ghu_|ghs_|github_pat_|sk_live_|sk-proj-|xox[baprs]-)[\w-]{16,}
| \b(?:api[_-]?key|api[_-]?secret|private[_-]?key|password|client[_-]?secret|access[_-]?token|refresh[_-]?token|wallet[_-]?seed|mnemonic)["']?\s*[:=]\s*(?:[bru]|fr|rf)?["'][^"'\r\n]{3,}
| \b(?:Authorization|Bearer)\s*[:=]?\s*[A-Za-z0-9._~-]{20,}
| [a-z][a-z0-9+.-]*://[^\s/:@"']+:[^\s/@"']+@
'@

function Get-PathDirectory([string]$Path) {
    if (-not $Path -or -not [IO.Path]::IsPathRooted($Path)) { return }
    $item = Get-Item -LiteralPath $Path -Force -ErrorAction SilentlyContinue
    if ($item -and $item.PSIsContainer) { return $item }
}

function Test-LocalDirectory($Directory) {
    while ($Directory) {
        if ($Directory.Attributes -band [IO.FileAttributes]::ReparsePoint) { return $false }
        $Directory = $Directory.Parent
    }
    return $true
}

function Write-ArchiveEntry($Archive, [string]$Name, [byte[]]$Buffer) {
    $entry = $Archive.CreateEntry($Name, [IO.Compression.CompressionLevel]::Optimal)
    $stream = $entry.Open()
    try { $stream.Write($Buffer, 0, $Buffer.Length) } finally { $stream.Dispose() }
}

function Add-SourceTree($Archive, $Start, [string]$Prefix) {
    $result = [ordered]@{ source = $Start.FullName; files = 0; bytes = 0; held_files = @(); limited = $false }
    $paths = [System.Collections.Generic.Queue[object]]::new()
    $paths.Enqueue([PSCustomObject]@{ Directory = $Start; Depth = 0; Relative = '' })
    $visited = 0
    while ($paths.Count -gt 0) {
        if (++$visited -gt 180 -or $result.files -ge 300 -or $result.bytes -ge 4MB) {
            $result.limited = $true
            break
        }
        $current = $paths.Dequeue()
        foreach ($item in Get-ChildItem -LiteralPath $current.Directory.FullName -Force -ErrorAction SilentlyContinue) {
            if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint -or $item.Name.StartsWith('.')) { continue }
            $relative = $current.Relative + $item.Name
            if ($item.PSIsContainer) {
                if ($current.Depth -lt 6 -and $item.Name -notmatch $excludedDirs -and $paths.Count -lt 180) {
                    $paths.Enqueue([PSCustomObject]@{ Directory = $item; Depth = $current.Depth + 1; Relative = "$relative/" })
                }
                continue
            }
            if ($item.Extension -notin $sourceExtensions -or $item.Name -match $excludedNames) { continue }
            if ($result.files -ge 300 -or $result.bytes -ge 4MB) { $result.limited = $true; break }
            if ($item.Length -gt 512KB) { $result.limited = $true; continue }
            try { $bytes = [IO.File]::ReadAllBytes($item.FullName) } catch [IO.IOException] { continue }
            if ($bytes.Length -gt 512KB -or ($bytes.Length + $result.bytes) -gt 4MB) {
                $result.limited = $true
                continue
            }
            $plain = [Text.Encoding]::UTF8.GetString($bytes)
            if ($plain.Contains([string][char]0) -or $plain -match $credentialMarkers) {
                if ($result.held_files.Count -lt 100) { $result.held_files += $relative }
                continue
            }
            Write-ArchiveEntry $Archive "$Prefix/$relative" $bytes
            $result.files++
            $result.bytes += $bytes.Length
        }
    }
    return [PSCustomObject]$result
}

$task = Get-ScheduledTask -TaskPath '\' -TaskName 'ALODBEBTC-Paper'
$actions = @($task.Actions)
if ($actions.Count -ne 1) { throw 'Expected a single panel task action.' }
$project = Get-PathDirectory $Root
$active = Get-PathDirectory $actions[0].WorkingDirectory
if (-not $project -or -not $active -or -not $active.Parent -or
    $active.Parent.Name -ne 'releases' -or $active.Parent.Parent.FullName -ne $project.FullName -or
    -not (Test-LocalDirectory $active)) {
    throw 'The scheduled panel task does not point to a local release within the expected project root.'
}
$package = Get-PathDirectory (Join-Path $active.FullName 'alodbebtc')
if (-not $package -or -not (Test-LocalDirectory $package)) { throw 'The active alodbebtc source directory is unavailable.' }

$tasks = @(Get-ScheduledTask | Where-Object {
    $_.TaskName -match 'ALODBE|FREQAI|KAISER|BIST|NASDAQ|AKADEMI|ACADEMY'
} | Select-Object -First 50 | ForEach-Object {
    $record = $_
    foreach ($action in @($record.Actions)) {
        $flags = @([regex]::Matches([string]$action.Arguments,
            '(?<!\S)(?:--(?:config|data-dir|userdir|db-url|dry-run|host|port|log-file|freqaimodel)|-[mc]|-File)(?=[\s=]|$)') |
            ForEach-Object { $_.Value } | Sort-Object -Unique)
        [PSCustomObject]@{ name = $record.TaskName; path = $record.TaskPath; state = [string]$record.State;
            executable = [string]$action.Execute; working_directory = [string]$action.WorkingDirectory; known_flags = $flags }
    }
})

$roots = [ordered]@{
    panel = $package.FullName
    etre = (Join-Path $active.FullName 'etre')
    freqai = $FreqaiRoot
    kaiser = $KaiserRoot
    bist = $BistRoot
    nasdaq = $NasdaqRoot
    academy = $AcademyRoot
}
if ($InventoryOnly) {
    [ordered]@{
        generated_utc = [datetime]::UtcNow.ToString('o')
        active_release = $active.FullName
        scheduled_tasks = $tasks
        source_roots = $roots
        port_3000 = @(Get-NetTCPConnection -LocalPort 3000 -State Listen -ErrorAction SilentlyContinue |
            Select-Object LocalAddress, LocalPort, OwningProcess)
    } | ConvertTo-Json -Depth 7
    return
}
$output = Get-PathDirectory $OutputDirectory
if (-not $output -or -not (Test-LocalDirectory $output)) { throw 'The output directory is unavailable or redirected.' }
$zip = Join-Path $output.FullName ('ALODBEBTC-VPS-SOURCE-' + [guid]::NewGuid().ToString('N') + '.zip')
$writer = [IO.Compression.ZipFile]::Open($zip, [IO.Compression.ZipArchiveMode]::Create)
try {
    $summary = [ordered]@{}
    foreach ($name in $roots.Keys) {
        $folder = Get-PathDirectory $roots[$name]
        if ($folder -and (Test-LocalDirectory $folder)) {
            $prefix = if ($name -eq 'panel') { 'active-release/alodbebtc' } elseif ($name -eq 'etre') { 'active-release/etre' } else { $name }
            $summary[$name] = Add-SourceTree $writer $folder $prefix
            if ($name -in @('panel', 'etre')) { continue }
            $workingDirs = $tasks | ForEach-Object { $_.working_directory } | Where-Object {
                $_ -and $_.StartsWith($folder.FullName + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)
            } | Sort-Object -Unique | Select-Object -First 2
            $index = 0
            foreach ($workingDir in $workingDirs) {
                $working = Get-PathDirectory $workingDir
                if ($working -and (Test-LocalDirectory $working)) {
                    $index++
                    $label = "$name-task-$index"
                    $summary[$label] = Add-SourceTree $writer $working $label
                }
            }
        } else {
            $summary[$name] = @{ source = $roots[$name]; files = 0; reason = 'Directory unavailable or redirected' }
        }
    }
    $manifest = [ordered]@{ generated_utc = [datetime]::UtcNow.ToString('o'); active_release = $active.FullName;
        scheduled_tasks = $tasks; collected = $summary }
    Write-ArchiveEntry $writer 'inventory.json' ([Text.Encoding]::UTF8.GetBytes(($manifest | ConvertTo-Json -Depth 7)))
} finally {
    $writer.Dispose()
}
Write-Output $zip
