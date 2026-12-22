#Requires -Version 5.1
[CmdletBinding()]
param([string]$Root = 'C:\ProgramData\ALODBEBTC', [switch]$Inventory)
$ErrorActionPreference = 'Stop'
& (Join-Path $PSScriptRoot 'deploy\v7\verify.ps1') -Root $Root -Inventory:$Inventory
