#Requires -Version 5.1
#Requires -RunAsAdministrator
[CmdletBinding()]
param(
    [ValidateSet('Verify', 'Inventory', 'Apply', 'Rollback')]
    [string]$Action = 'Verify',
    [string]$Root = 'C:\ProgramData\ALODBEBTC',
    [string]$Python = 'C:\Python312\python.exe'
)

$ErrorActionPreference = 'Stop'
$repo = 'https://codeload.github.com/ebbottr-cyber/alodbebtc/zip'
$candidate = 'b21c607b010f6e030cb20e13eba0d43b5ac2e696'
$baseline = 'f767bf387abfa77efa6902b1cdb2e7e1b662f342'
$stage = Join-Path ([IO.Path]::GetTempPath()) ('ALODBEBTC-V7-' + [guid]::NewGuid().ToString('N'))

function Receive-VerifiedFile([string]$Url, [string]$Destination, [string]$Digest) {
    Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 45 -OutFile $Destination
    if ((Get-FileHash -LiteralPath $Destination -Algorithm SHA256).Hash -ne $Digest) {
        throw "SHA256 verification failed for $(Split-Path -Leaf $Destination)."
    }
    Unblock-File -LiteralPath $Destination
}

function Get-SourceTree([string]$Revision, [string]$Digest) {
    $archive = Join-Path $stage "$Revision.zip"
    Receive-VerifiedFile "$repo/$Revision" $archive $Digest
    Expand-Archive -LiteralPath $archive -DestinationPath $stage
    return (Resolve-Path -LiteralPath (Join-Path $stage "alodbebtc-$Revision")).Path
}

New-Item -Path $stage -ItemType Directory | Out-Null
try {
    $package = Get-SourceTree $candidate 'a5180a521bea2e6fce23bd56b0a2195bad36beb681f9daf866c5b265ce7385c0'
    $deployment = Join-Path $package 'deploy/v7'
    if ($Action -eq 'Inventory') {
        & (Join-Path $deployment 'verify.ps1') -Root $Root -Inventory
        return
    }

    $base = Get-SourceTree $baseline 'c46866d1142f5cf7b0d0a7c936357fda5ad1c6b024e9f534fb59aeb2377b9496'
    $pythonExe = (Resolve-Path -LiteralPath $Python).Path
    $builder = Join-Path $stage 'manifest.py'
    @'
import json
import sys
from pathlib import Path

base, package = map(Path, sys.argv[1:3])
sys.path.insert(0, str(package / "scripts"))
from v7_deploy import enumerate_runtime

manifest = {
    "series": "ALODBEBTC-V7-UNIFIED-AI",
    "status": "REVIEW_CANDIDATE",
    "commit": sys.argv[3],
    "baseline_commit": sys.argv[4],
    "base": dict(enumerate_runtime(base)),
    "v7": dict(enumerate_runtime(package)),
}
(package / "v7-manifest.json").write_text(
    json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
'@ | Set-Content -LiteralPath $builder -Encoding ASCII
    & $pythonExe $builder $base $package $candidate $baseline
    if ($LASTEXITCODE -ne 0) { throw 'Could not build the verified deployment manifest.' }

    switch ($Action) {
        'Verify' { & (Join-Path $deployment 'verify.ps1') -Root $Root }
        'Rollback' { & (Join-Path $deployment 'rollback.ps1') -Root $Root }
        'Apply' {
            $wheel = 'psutil-7.2.2-cp37-abi3-win_amd64.whl'
            $wheelhouse = Join-Path $package 'wheelhouse'
            New-Item -Path $wheelhouse -ItemType Directory | Out-Null
            $wheelSource = 'https://files.pythonhosted.org/packages/b4/90/e2159492b5426be0c1fef7acba807a03511f97c5f86b3caeda6ad92351a7'
            Receive-VerifiedFile "$wheelSource/$wheel" (Join-Path $wheelhouse $wheel) 'eb7e81434c8d223ec4a219b5fc1c47d0417b12be7ea866e24fb5ad6e84b3d988'
            & (Join-Path $deployment 'install.ps1') -Root $Root -Apply
        }
    }
} finally {
    Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue
}
