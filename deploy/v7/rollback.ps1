#Requires -Version 5.1
#Requires -RunAsAdministrator
[CmdletBinding()]
param([string]$Root = 'C:\ProgramData\ALODBEBTC')
. (Join-Path $PSScriptRoot 'common.ps1')

$rootPath = (Resolve-Path -LiteralPath $Root).Path
$lock = [Threading.Mutex]::new($false, 'Global\ALODBEBTC-V7-Deployment')
$held = $false
try {
    try { $held = $lock.WaitOne(0) } catch [Threading.AbandonedMutexException] { $held = $true }
    if (-not $held) { throw 'A V7 deployment is already running.' }
    $target = Get-V7Target $rootPath
    $journal = Get-Content -LiteralPath $target.Journal -Raw | ConvertFrom-Json
    if ($target.Active -eq $journal.Before -and $journal.Status -eq 'Reverted') {
        Test-V7Tree $target $target.Active 'base'
        Get-V7Panel $target | Out-Null
        return
    }
    if ($target.Active -ne $journal.After -or (Split-Path -Parent $journal.Before) -ne $target.Releases) {
        throw 'The rollback journal does not match the active Scheduled Task.'
    }
    Test-V7Tree $target $target.Active 'v7'
    Test-V7Tree $target $journal.Before 'base'
    $snapshot = Join-Path $target.State "v7-rollback-$([Guid]::NewGuid().ToString('N')).sqlite3"
    Invoke-V7Python $target.Python @($script:PythonTools, 'backup', $target.Ledger, $snapshot)
    try {
        Stop-V7Panel
        Set-V7Release $target $journal.Before
        Start-V7Panel $target | Out-Null
        $journal.Status = 'Reverted'
        Save-V7Json $target.Journal $journal
    } catch {
        Stop-V7Panel
        Set-V7Release $target $target.Active
        Start-V7Panel $target -V7 | Out-Null
        throw
    }
} finally {
    if ($held) { $lock.ReleaseMutex() }
    $lock.Dispose()
}
