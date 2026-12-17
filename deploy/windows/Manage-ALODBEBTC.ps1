#Requires -Version 5.1
#Requires -RunAsAdministrator
[CmdletBinding()]
param(
    [ValidateSet('Install', 'Update', 'Rollback')]
    [string]$Action = 'Install',
    [string]$Root = (Join-Path $env:ProgramData 'ALODBEBTC'),
    [string]$Python,
    [ValidateRange(1, 65535)]
    [int]$Port = 3000
)
$ErrorActionPreference = 'Stop'
$Root = [IO.Path]::GetFullPath($Root)
$TaskName = 'ALODBEBTC-Paper'
$Owner = "ALODBEBTC paper-only | $Root"
$Manifest = Join-Path $Root 'installation.json'
$State = Join-Path $Root 'state'
$Config = Join-Path $Root 'settings.toml'
$Package = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent

function Invoke-Checked([string]$Executable, [string[]]$Arguments) {
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Executable returned exit code $LASTEXITCODE" }
}

function Save-Manifest($Value) {
    $temp = "$Manifest.tmp"
    $Value | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $temp -Encoding UTF8
    if (Test-Path -LiteralPath $Manifest) {
        [IO.File]::Replace($temp, $Manifest, "$Manifest.previous")
    } else {
        [IO.File]::Move($temp, $Manifest)
    }
}

function Register-Terminal([string]$Release) {
    $log = Join-Path $State 'terminal.log'
    $arguments = "-m alodbebtc --host 127.0.0.1 --port $Port --data-dir `"$State`" --config `"$Config`" --log-file `"$log`""
    $taskAction = New-ScheduledTaskAction -Execute $Python -Argument $arguments -WorkingDirectory $Release
    $sid = [Security.Principal.SecurityIdentifier]::new('S-1-5-19')
    $account = $sid.Translate([Security.Principal.NTAccount]).Value
    $principal = New-ScheduledTaskPrincipal -UserId $account -LogonType ServiceAccount
    $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) `
        -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1) -StartWhenAvailable
    Register-ScheduledTask -TaskName $TaskName -Action $taskAction -Principal $principal `
        -Trigger (New-ScheduledTaskTrigger -AtStartup) -Settings $settings -Description $Owner -Force | Out-Null
}

function Start-And-Verify {
    Start-ScheduledTask -TaskName $TaskName
    $passwordFile = Join-Path $State 'panel.password'
    for ($attempt = 0; $attempt -lt 25; $attempt++) {
        Start-Sleep -Seconds 1
        try {
            if (-not (Test-Path -LiteralPath $passwordFile)) { continue }
            $password = (Get-Content -LiteralPath $passwordFile -Raw).Trim()
            $headers = @{ Authorization = 'Basic ' + [Convert]::ToBase64String(
                [Text.Encoding]::ASCII.GetBytes('operator:' + $password)) }
            $accounting = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/reconcile" -Headers $headers -TimeoutSec 2
            if ($accounting.bealod.status -eq 'PASS' -and $accounting.etre.status -eq 'PASS') { return }
        } catch { continue }
    }
    throw "ALODBEBTC did not pass its startup checks. See $State\terminal.log"
}

function Copy-StoppedLedger([string]$Target) {
    New-Item -ItemType Directory -Path $Target -Force | Out-Null
    $ledger = Join-Path $State 'alodbebtc.sqlite3'
    if (-not (Test-Path -LiteralPath $ledger)) { return }
    Copy-Item -LiteralPath $ledger -Destination (Join-Path $Target 'alodbebtc.sqlite3')
    if (Test-Path -LiteralPath "$ledger-wal") {
        Copy-Item -LiteralPath "$ledger-wal" -Destination (Join-Path $Target 'alodbebtc.sqlite3-wal')
    }
}

function Stop-OwnedTask {
    if ((Get-ScheduledTask -TaskName $TaskName).State -ne 'Running') { return }
    Stop-ScheduledTask -TaskName $TaskName
    for ($attempt = 0; $attempt -lt 20; $attempt++) {
        if ((Get-ScheduledTask -TaskName $TaskName).State -ne 'Running') { return }
        Start-Sleep -Seconds 1
    }
    throw 'The ALODBEBTC task did not stop.'
}

$existingTask = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($existingTask -and $existingTask.Description -ne $Owner) {
    throw 'A task already uses that name and does not belong to this installation.'
}
$previous = $null
if (Test-Path -LiteralPath $Manifest) {
    $previous = Get-Content -LiteralPath $Manifest -Raw | ConvertFrom-Json
}
if ($Action -eq 'Install' -and ($previous -or $existingTask)) {
    throw 'An ALODBEBTC installation already exists. Use Update or Rollback.'
}
if ($Action -ne 'Install' -and (-not $previous -or -not $existingTask)) {
    throw 'No managed ALODBEBTC installation was found.'
}
if ($previous) { $Port = $previous.Port }
if (-not $Python) {
    if ($previous) { $Python = $previous.Python }
    else { throw 'Supply the full path to system-wide Python 3.12+ with -Python.' }
}
$Python = (Resolve-Path -LiteralPath $Python).Path
Invoke-Checked $Python @('-c', 'import sys; sys.exit(sys.version_info < (3, 12))')

if ($Action -eq 'Rollback') {
    $release = $previous.Previous
    if (-not $release) { throw 'No previous app release is available.' }
} else {
    if (-not (Test-Path -LiteralPath (Join-Path $Package 'alodbebtc\__main__.py'))) {
        throw 'Run this script from an extracted ALODBEBTC package.'
    }
    $release = Join-Path $Root ('releases\' + [Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $release -Force | Out-Null
    foreach ($entry in @('alodbebtc', 'etre', 'settings.toml')) {
        Copy-Item -LiteralPath (Join-Path $Package $entry) -Destination $release -Recurse
    }
    Invoke-Checked $Python @('-m', 'pip', 'install', '--no-index', '--no-deps', '--require-hashes',
        '--find-links', (Join-Path $Package 'wheelhouse'), '--target', $release,
        '-r', (Join-Path $Package 'requirements.txt'))
}

if (-not $previous -and (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)) {
    throw "Port $Port is already in use."
}

New-Item -ItemType Directory -Path $State -Force | Out-Null
if (-not (Test-Path -LiteralPath $Config)) {
    Copy-Item -LiteralPath (Join-Path $Package 'settings.toml') -Destination $Config
}
Invoke-Checked 'icacls.exe' @($Root, '/grant', '*S-1-5-19:(OI)(CI)RX')
$operatorSid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
Invoke-Checked 'icacls.exe' @($State, '/inheritance:r', '/grant:r',
    '*S-1-5-18:(OI)(CI)F', '*S-1-5-32-544:(OI)(CI)F', '*S-1-5-19:(OI)(CI)M',
    "*${operatorSid}:(OI)(CI)F")
Get-ChildItem -LiteralPath $State -File | ForEach-Object {
    Invoke-Checked 'icacls.exe' @($_.FullName, '/grant:r', "*${operatorSid}:F")
}

Push-Location $release
try {
    Invoke-Checked $Python @('-m', 'alodbebtc', '--data-dir', (Join-Path $release 'preflight'), '--config', $Config, '--check')
} finally { Pop-Location }

$backup = $null
$startedNew = $false
$scratch = Join-Path ([IO.Path]::GetTempPath()) ('alodbebtc-' + [Guid]::NewGuid().ToString('N'))
$snapshot = Join-Path $scratch 'pre-update'
if ($previous) { Stop-OwnedTask }
try {
    Copy-StoppedLedger $snapshot
    Push-Location $release
    try {
        Invoke-Checked $Python @('-m', 'alodbebtc', '--data-dir', $snapshot, '--config', $Config, '--check')
    } finally { Pop-Location }
    $database = Join-Path $snapshot 'alodbebtc.sqlite3'
    if ($previous -and (Test-Path -LiteralPath $database)) {
        $backupName = 'backup-' + [Guid]::NewGuid().ToString('N') + '.sqlite3'
        $flatCopy = Join-Path $scratch $backupName
        Push-Location $release
        try {
            Invoke-Checked $Python @('-m', 'alodbebtc', '--data-dir', $snapshot, '--config', $Config, '--backup', $flatCopy)
        } finally { Pop-Location }
        $backup = Join-Path $State $backupName
        Copy-Item -LiteralPath $flatCopy -Destination $backup
    }
    Register-Terminal $release
    $startedNew = $true
    Start-And-Verify
    Save-Manifest @{ Current = $release; Previous = $(if ($previous) { $previous.Current } else { $null });
        Port = $Port; Python = $Python; Backup = $backup }
} catch {
    if ($previous) {
        $restore = $previous.Current
        Stop-OwnedTask
        $compatible = -not $startedNew
        if ($startedNew) {
            $recover = Join-Path $scratch 'recovery-check'
            Copy-StoppedLedger $recover
            Push-Location $restore
            try {
                & $Python -m alodbebtc --data-dir $recover --config $Config --check
                $compatible = $LASTEXITCODE -eq 0
            } finally { Pop-Location }
        }
        if ($compatible) {
            Register-Terminal $restore
            Start-And-Verify
        } else {
            Write-Error -ErrorAction Continue "Existing database kept intact. Previous app cannot read the new schema. Backup: $backup"
        }
    } else {
        $failed = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
        if ($failed -and $failed.Description -eq $Owner) {
            Stop-OwnedTask
            Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        }
    }
    throw
} finally {
    if (Test-Path -LiteralPath $scratch) { Remove-Item -LiteralPath $scratch -Recurse -Force }
}
Write-Host "ALODBEBTC is listening on http://127.0.0.1:$Port"
Write-Host "User: operator. Password file: $State\panel.password"
