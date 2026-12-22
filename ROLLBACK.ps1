#Requires -Version 5.1
[CmdletBinding()]
param([string]$Root = 'C:\ProgramData\ALODBEBTC')
$ErrorActionPreference = 'Stop'
& (Join-Path $PSScriptRoot 'deploy\v7\rollback.ps1') -Root $Root
