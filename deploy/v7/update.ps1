#Requires -Version 5.1
#Requires -RunAsAdministrator
[CmdletBinding()]
param([string]$Root = 'C:\ProgramData\ALODBEBTC', [switch]$Apply)
. (Join-Path $PSScriptRoot 'common.ps1')

if (-not $Apply) {
    & (Join-Path $PSScriptRoot 'verify.ps1') -Root $Root
    return
}

$rootPath = (Resolve-Path -LiteralPath $Root).Path
$lock = [Threading.Mutex]::new($false, 'Global\ALODBEBTC-V7-Deployment')
$held = $false
try {
    try { $held = $lock.WaitOne(0) } catch [Threading.AbandonedMutexException] { $held = $true }
    if (-not $held) { throw 'A V7 deployment is already running.' }
    $target = Get-V7Target $rootPath
    if (Test-Path -LiteralPath $target.Journal) {
        $previous = Get-Content -LiteralPath $target.Journal -Raw | ConvertFrom-Json
        if ($target.Active -eq $previous.After -and $previous.Status -eq 'Applied') {
            Test-V7Tree $target $target.Active 'v7'
            Get-V7Panel $target -V7
            return
        }
        if ($target.Active -ne $previous.Before -or $previous.Status -eq 'Pending') {
            throw 'Deployment journal and Scheduled Task disagree. Verify the active release first.'
        }
    }
    Test-V7Tree $target $target.Active 'base'
    Test-V7Tree $target $script:PackageRoot 'v7'
    if (-not (Test-Path -LiteralPath $target.Sources -PathType Leaf)) {
        throw 'The verified VPS market source mappings are missing.'
    }
    Get-V7Panel $target | Out-Null
    foreach ($previousJournal in @('v7-deployment.json','navy-deployment.json')) {
        $previousV7 = Join-Path $target.Root $previousJournal
        if (Test-Path -LiteralPath $previousV7 -PathType Leaf) {
            $old = Get-Content -LiteralPath $previousV7 -Raw | ConvertFrom-Json
            if ($old.Status -eq 'Pending') { throw 'The previous deployment journal is pending.' }
        }
    }
    $machine = Get-CimInstance Win32_OperatingSystem
    if ($machine.FreePhysicalMemory -lt (3GB / 1KB) -or
        $machine.FreePhysicalMemory / $machine.TotalVisibleMemorySize -le 0.15) {
        throw 'Available RAM is below the deployment threshold.'
    }
    $databasePaths = [ordered]@{
        'alodbebtc.sqlite3' = $target.Ledger
        'freqai-paper.sqlite3' = 'C:\ALODBE-FREQAIreqai-paper.sqlite3'
        'kaiser.sqlite3' = 'C:\ALODBE-KAISER\data\kaiser.sqlite3'
        'bist-history.sqlite3' = 'C:\ProgramData\ALODBEBTC-BIST\historyist.sqlite3'
        'bist-paper.sqlite3' = 'C:\ProgramData\ALODBEBTC-BIST\stateist_paper.sqlite3'
        'nasdaq-history.sqlite3' = 'C:\ProgramData\ALODBEBTC-NASDAQ\history\nasdaq_history.sqlite3'
        'nasdaq-engine.sqlite3' = 'C:\ProgramData\ALODBEBTC-NASDAQ\auto-paper-pilot\engine.sqlite3'
    }
    $quantArchive = Join-Path $target.State 'quant-research.sqlite3'
    if ($target.Quant -and (Test-Path -LiteralPath $quantArchive -PathType Leaf)) {
        $databasePaths['quant-research.sqlite3'] = $quantArchive
    }
    $backupBytes = 0L
    foreach ($source in $databasePaths.Values) {
        $item = Get-Item -LiteralPath $source
        if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw 'Unexpected SQLite backup source.'
        }
        $backupBytes += $item.Length
        $wal = Get-Item -LiteralPath "$source-wal" -ErrorAction SilentlyContinue
        if ($wal) { $backupBytes += $wal.Length }
    }
    $drive = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($target.Root))
    if ($drive.AvailableFreeSpace -lt (5GB + $backupBytes)) { throw 'Insufficient space for all online backups.' }

    $id = [Guid]::NewGuid().ToString('N')
    $folder = Join-Path $target.State ("v7-backup-$id")
    New-Item -ItemType Directory -Path $folder | Out-Null
    foreach ($component in @('alodbebtc', 'etre')) {
        Copy-Item -LiteralPath (Join-Path $target.Active $component) -Destination $folder -Recurse
    }
    $taskIndex = 0
    Get-ScheduledTask | Where-Object {
        $_.TaskName -match 'ALODBEBTC|FREQAI|KAISER|BIST|NASDAQ|AKADEMI|ACADEMY'
    } | ForEach-Object {
        $taskIndex++
        Export-ScheduledTask -TaskName $_.TaskName -TaskPath $_.TaskPath |
            Set-Content -LiteralPath (Join-Path $folder ("task-$taskIndex.xml")) -Encoding Unicode
    }
    Copy-Item -LiteralPath $target.Config -Destination $folder
    Copy-Item -LiteralPath $target.Sources -Destination $folder
    $release = Join-Path $target.Releases "v7-$id"
    New-Item -ItemType Directory -Path $release | Out-Null
    foreach ($component in @('alodbebtc', 'etre')) {
        Copy-Item -LiteralPath (Join-Path $script:PackageRoot $component) -Destination $release -Recurse
    }
    Test-V7Tree $target $release 'v7'
    $wheelhouse = Join-Path $script:PackageRoot 'wheelhouse'
    $requirements = Join-Path $PSScriptRoot 'requirements-windows.txt'
    Invoke-V7Python $target.Python @('-m', 'pip', '--disable-pip-version-check', 'install', '--no-index',
        '--require-hashes', '--no-deps', '--find-links', $wheelhouse, '--target', $release, '-r', $requirements)
    if ($target.Quant) {
        $quantRequirements = Join-Path $script:PackageRoot 'deploy\requirements-quant-ccxt-win312.lock.txt'
        $quantWheelhouse = Join-Path $wheelhouse 'quant'
        Invoke-V7Python $target.Python @('-m', 'pip', '--disable-pip-version-check', 'install', '--no-index',
            '--require-hashes', '--no-deps', '--find-links', $quantWheelhouse, '--target', $release, '-r', $quantRequirements)
    }
    Push-Location -LiteralPath $release
    try {
        if ($target.Quant) {
            Invoke-V7Python $target.Python @('-c', 'import ccxt; assert ccxt.__version__ == "4.5.98"')
        }
        Invoke-V7Python $target.Python @('-m', 'alodbebtc', '--data-dir', $target.State, '--config', $target.Config, '--check')
        Invoke-V7Python $target.Python @('-m', 'alodbebtc.navy_preflight', $target.Sources)
    } finally { Pop-Location }
    foreach ($entry in $databasePaths.GetEnumerator()) {
        Invoke-V7Python $target.Python @($script:PythonTools, 'backup', $entry.Value, (Join-Path $folder $entry.Key))
    }
    if ((Get-V7Target $rootPath).Active -ne $target.Active) { throw 'Active release changed during staging.' }
    Get-V7Panel $target | Out-Null

    $state = @{ Before = $target.Active; After = $release; Backup = $folder; Status = 'Pending' }
    Save-V7Json $target.Journal $state
    try {
        Stop-V7Panel
        Set-V7Release $target $release
        $result = Start-V7Panel $target -V7
        $state.Status = 'Applied'
        Save-V7Json $target.Journal $state
        $result
    } catch {
        Stop-V7Panel
        Set-V7Release $target $target.Active
        Start-V7Panel $target | Out-Null
        $state.Status = 'Reverted'
        Save-V7Json $target.Journal $state
        throw
    }
} finally {
    if ($held) { $lock.ReleaseMutex() }
    $lock.Dispose()
}
