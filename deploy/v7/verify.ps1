#Requires -Version 5.1
[CmdletBinding()]
param([string]$Root = 'C:\ProgramData\ALODBEBTC', [switch]$Inventory)
. (Join-Path $PSScriptRoot 'common.ps1')

if ($Inventory) {
    $tasks = @(Get-ScheduledTask | Where-Object {
        $_.TaskName -match 'ALODBEBTC|FREQAI|KAISER|BIST|NASDAQ|AKADEMI|ACADEMY'
    } | ForEach-Object {
        $task = $_
        foreach ($action in @($task.Actions)) {
            [PSCustomObject]@{ Name = $task.TaskName; Path = $task.TaskPath; State = $task.State;
                Executable = $action.Execute; WorkingDirectory = $action.WorkingDirectory }
        }
    })
    $processes = @(Get-Process -Name 'python*', 'node*', 'freqtrade*' -ErrorAction SilentlyContinue |
        Sort-Object WorkingSet64 -Descending | Select-Object -First 40 Name, Id, WorkingSet64, PrivateMemorySize64)
    $machine = Get-CimInstance Win32_OperatingSystem
    $usage = 100 * (1 - $machine.FreePhysicalMemory / $machine.TotalVisibleMemorySize)
    [PSCustomObject]@{ Tasks = $tasks; Processes = $processes; PhysicalRamPercent = [Math]::Round($usage, 2);
        PanelPort = @(Get-NetTCPConnection -LocalPort 3000 -State Listen -ErrorAction SilentlyContinue |
            Select-Object LocalAddress, LocalPort, OwningProcess) } | ConvertTo-Json -Depth 5
    return
}

$target = Get-V7Target $Root
$isV7 = $false
if (Test-Path -LiteralPath $target.Journal) {
    $journal = Get-Content -LiteralPath $target.Journal -Raw | ConvertFrom-Json
    $isV7 = $target.Active -eq $journal.After
}
$kind = if ($isV7) { 'v7' } else { 'base' }
Test-V7Tree $target $target.Active $kind
$panel = Get-V7Panel $target -V7:$isV7
[PSCustomObject]@{ ActiveRelease = $target.Active; Port = 3000; PaperPanel = 'PASS';
    MatchedSource = $kind; MarketMappingsPresent = (Test-Path -LiteralPath $target.Sources -PathType Leaf);
    Markets = $panel }
