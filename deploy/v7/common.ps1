#Requires -Version 5.1
$ErrorActionPreference = 'Stop'
$script:PackageRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
$script:PythonTools = Join-Path $script:PackageRoot 'scripts\v7_deploy.py'
$script:FileManifest = Join-Path $script:PackageRoot 'v7-manifest.json'
$script:TaskName = 'ALODBEBTC-Paper'

function Invoke-V7Python([string]$Python, [string[]]$Arguments) {
    & $Python @Arguments
    if ($LASTEXITCODE -ne 0) { throw "V7 Python step returned $LASTEXITCODE." }
}

function Get-V7Target([string]$Root) {
    $rootPath = (Resolve-Path -LiteralPath $Root).Path
    $task = Get-ScheduledTask -TaskPath '\' -TaskName $script:TaskName
    if ($task.Description -ne "ALODBEBTC paper-only | $rootPath") {
        throw 'The existing scheduled task does not match the repository-managed paper task.'
    }
    $actions = @($task.Actions)
    if ($actions.Count -ne 1) { throw 'Unexpected scheduled task actions.' }
    $action = $actions[0]
    $working = (Resolve-Path -LiteralPath $action.WorkingDirectory).Path
    $releases = (Resolve-Path -LiteralPath (Join-Path $rootPath 'releases')).Path
    if ((Split-Path -Parent $working) -ne $releases) {
        throw 'The Scheduled Task working directory is outside the release root.'
    }
    foreach ($path in @($rootPath, $releases, $working)) {
        if ((Get-Item -LiteralPath $path).Attributes -band [IO.FileAttributes]::ReparsePoint) {
            throw 'A deployment directory is a reparse point.'
        }
    }
    $state = Join-Path $rootPath 'state'
    $config = Join-Path $rootPath 'settings.toml'
    $log = Join-Path $state 'terminal.log'
    $expected = '-m alodbebtc --host 127.0.0.1 --port 3000 --data-dir "{0}" --config "{1}" --log-file "{2}"' -f $state, $config, $log
    if ($action.Arguments -cne $expected) {
        throw 'Scheduled Task arguments differ from the verified paper action. Local changes were preserved.'
    }
    $python = (Resolve-Path -LiteralPath $action.Execute).Path
    $ledger = Join-Path $state 'alodbebtc.sqlite3'
    if (-not (Test-Path -LiteralPath $ledger -PathType Leaf)) { throw 'The existing paper ledger is missing.' }
    $principal = $task.Principal.UserId
    if ($principal -ne 'S-1-5-19') {
        $principal = [Security.Principal.NTAccount]::new($principal).Translate([Security.Principal.SecurityIdentifier]).Value
    }
    if ($principal -ne 'S-1-5-19') {
        throw 'Unexpected task principal.'
    }
    $isQuantPackage = $false
    if (Test-Path -LiteralPath $script:FileManifest -PathType Leaf) {
        $isQuantPackage = (Get-Content -LiteralPath $script:FileManifest -Raw | ConvertFrom-Json).series -eq 'ALODBEBTC-QUANT-V1'
    }
    $journalName = if ($isQuantPackage) { 'quant-v1-deployment.json' } else { 'navy-deployment.json' }
    return [PSCustomObject]@{ Root = $rootPath; Task = $task; Action = $action; Active = $working;
        Releases = $releases; State = $state; Config = $config; Ledger = $ledger; Python = $python;
        Sources = (Join-Path $state 'v7-sources.toml'); Journal = (Join-Path $rootPath $journalName); Quant = $isQuantPackage }
}

function Test-V7Tree($Target, [string]$Release, [string]$Kind) {
    Invoke-V7Python $Target.Python @($script:PythonTools, 'tree', $Release, $script:FileManifest, $Kind)
}

function Get-V7Panel($Target, [switch]$V7) {
    $password = (Get-Content -LiteralPath (Join-Path $Target.State 'panel.password') -Raw).Trim()
    $authorization = 'Basic ' + [Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes("operator:$password"))
    $headers = @{Authorization = $authorization}
    $status = Invoke-RestMethod -Uri 'http://127.0.0.1:3000/api/health' -TimeoutSec 2
    if ($status.mode -cne 'paper') { throw 'Panel did not return paper mode.' }
    $reconciliation = Invoke-RestMethod -Uri 'http://127.0.0.1:3000/api/reconcile' -Headers $headers -TimeoutSec 5
    if ($reconciliation.etre.status -ne 'PASS' -or $reconciliation.bealod.status -ne 'PASS') {
        throw 'Legacy ledger reconciliation failed.'
    }
    if ($V7) {
        $payload = Invoke-RestMethod -Uri 'http://127.0.0.1:3000/api/v7/overview' -Headers $headers -TimeoutSec 8
        $report = $payload.data
        if ($report.mode -cne 'paper' -or $report.live_orders -ne $false -or @($report.markets.PSObject.Properties).Count -ne 4) {
            throw 'V7 market endpoint failed.'
        }
        foreach ($market in @('freqai', 'kaiser', 'bist', 'nasdaq')) {
            $item = $report.markets.$market
            if ($item.status -notin @('RUNNING', 'TRAINING', 'DOWNLOADING') -or
                $item.data_status -ne 'FRESH' -or -not $item.currency_verified -or $item.max_positions -lt 1) {
                throw "V7 market evidence is unavailable or inconsistent for $market."
            }
        }
        if ($Target.Quant) {
            $quant = Invoke-RestMethod -Uri 'http://127.0.0.1:3000/api/quant/overview' -Headers $headers -TimeoutSec 8
            if ($quant.data.execution.live_orders -ne $false -or @($quant.data.markets).Count -ne 6) {
                throw 'Quant market overview verification failed.'
            }
        }
        return $report
    }
}

function Set-V7Release($Target, [string]$Release) {
    $action = New-ScheduledTaskAction -Execute $Target.Action.Execute -Argument $Target.Action.Arguments -WorkingDirectory $Release
    Set-ScheduledTask -TaskPath '\' -TaskName $script:TaskName -Action $action | Out-Null
}

function Stop-V7Panel {
    $state = (Get-ScheduledTask -TaskPath '\' -TaskName $script:TaskName).State
    if ($state -eq 'Running') { Stop-ScheduledTask -TaskPath '\' -TaskName $script:TaskName }
    for ($attempt = 0; $attempt -lt 20; $attempt++) {
        if ((Get-ScheduledTask -TaskPath '\' -TaskName $script:TaskName).State -ne 'Running') { return }
        Start-Sleep -Milliseconds 500
    }
    throw 'The owned panel task did not stop.'
}

function Start-V7Panel($Target, [switch]$V7) {
    Start-ScheduledTask -TaskPath '\' -TaskName $script:TaskName
    for ($attempt = 0; $attempt -lt 20; $attempt++) {
        try { return Get-V7Panel $Target -V7:$V7 } catch {}
        Start-Sleep -Seconds 1
    }
    throw 'Panel startup verification failed on port 3000.'
}

function Save-V7Json([string]$Path, $Object) {
    $temp = "$Path.$([Guid]::NewGuid().ToString('N')).tmp"
    try {
        [IO.File]::WriteAllText($temp, ($Object | ConvertTo-Json -Depth 6), [Text.UTF8Encoding]::new($false))
        if (Test-Path -LiteralPath $Path) { [IO.File]::Replace($temp, $Path, $null) }
        else { [IO.File]::Move($temp, $Path) }
    } finally {
        if (Test-Path -LiteralPath $temp) { Remove-Item -LiteralPath $temp }
    }
}
