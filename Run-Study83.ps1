#requires -Version 7.0
[CmdletBinding()]
param(
    [ValidateSet('Ready','Audit','DevReport','D4Report','PilotCheck','Readers','Adjudicate','Seal','Score','PilotReport')]
    [string]$Mode = 'Ready',
    [string]$Python = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe",
    [string]$GoldSha256
)
$ErrorActionPreference = 'Stop'
$home83 = Join-Path $env:USERPROFILE 'BPIC83-private'
$plan83 = Join-Path $home83 'grant.json'
$run83 = Join-Path $home83 'round01'
if ($Mode -eq 'Score') {
    if ($GoldSha256 -cnotmatch '^[0-9a-f]{64}$') { throw 'Supply the saved gold_sha256.' }
} elseif ($GoldSha256) { throw 'GoldSha256 is only used with Score.' }

function Invoke-Bpic83Module {
    param([string[]]$Parameters)
    & $Python -B -X utf8 -u -m @Parameters
    if ($LASTEXITCODE -ne 0) { throw "BPIC83 failed ($LASTEXITCODE). Preserve all receipts." }
}

Push-Location -LiteralPath $PSScriptRoot
try {
    Invoke-Bpic83Module @('research.bpic83.check')
    switch ($Mode) {
        'Ready' {
            $proof = Get-Content -LiteralPath (Join-Path $home83 'verified-v83.json') -Raw | ConvertFrom-Json
            & ./Run-V83.ps1 -Python $Python -Mode Ready -LockSha256 $proof.source_sha256 -DevSha256 $proof.manifest
        }
        'Audit' { Invoke-Bpic83Module @('research.bpic83.audit') }
        'DevReport' { Invoke-Bpic83Module @('research.bpic83.report') }
        'D4Report' { Invoke-Bpic83Module @('research.bpic83.report','--completed-d4') }
        'PilotCheck' { Invoke-Bpic83Module @('research.bpic83.pilot','check',$plan83) }
        'Readers' { Invoke-Bpic83Module @('v83.study','prepare','--grant',$plan83,'--root',$run83) }
        'Adjudicate' { Invoke-Bpic83Module @('v83.study','adjudicate','--root',$run83) }
        'Seal' { Invoke-Bpic83Module @('v83.study','seal','--root',$run83) }
        'Score' { Invoke-Bpic83Module @('v83.study','score','--root',$run83,'--gold-sha256',$GoldSha256) }
        'PilotReport' { Invoke-Bpic83Module @('research.bpic83.pilot','report',$run83) }
    }
} finally { Pop-Location }
