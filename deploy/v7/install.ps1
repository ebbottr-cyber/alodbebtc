#Requires -Version 5.1
[CmdletBinding()]
param([string]$Root = 'C:\ProgramData\ALODBEBTC', [switch]$Apply)
$ErrorActionPreference = 'Stop'
& (Join-Path $PSScriptRoot 'update.ps1') -Root $Root -Apply:$Apply
