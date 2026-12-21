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

    $id = [Guid]::NewGuid().ToString('N')
    $folder = Join-Path $target.State ("v7-backup-$id")
    New-Item -ItemType Directory -Path $folder | Out-Null
    Invoke-V7Python $target.Python @($script:PythonTools, 'backup', $target.Ledger, (Join-Path $folder 'alodbebtc.sqlite3'))
    Export-ScheduledTask -TaskName $script:TaskName -TaskPath '\' | Set-Content -LiteralPath (Join-Path $folder 'panel-task.xml') -Encoding Unicode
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
    Push-Location -LiteralPath $release
    try {
        Invoke-V7Python $target.Python @('-m', 'alodbebtc', '--data-dir', $target.State, '--config', $target.Config, '--check')
        Invoke-V7Python $target.Python @('-m', 'alodbebtc.v7_preflight', $target.Sources)
    } finally { Pop-Location }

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
