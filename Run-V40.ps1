# Local convenience commands for the frozen BPIC2017 v4.0 release
[CmdletBinding()]
param(
    [ValidateSet('Check','Preflight','Heldout','VerifyHeldout','VerifyStudy','Adjudicate','Seal','Score')]
    [string]$Mode = 'Preflight',
    [string]$Python = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe",
    [string]$GoldSHA256
)
$ErrorActionPreference = 'Stop'
$pin = '0bf62955603f4a5cd68983b30525f4e9d42a990d59e45b0b2334de062e47983e'
$design = '38887b170d30d656ec993f0a017da272fe29b8586fd15162f627596cb8d1786d'
$arguments = @('-X','utf8','-B','-m','v40','--lock-sha256',$pin)
$studyOptions = @('--design-sha256',$design)
$protocols = @('--review-protocols','results/loan/art8_pilot_v1/packet/protocol.json','results/loan/art8_holdout_v1/packet/protocol.json')

function Invoke-BpicV40Stage([string]$Stage, [string[]]$Options = @()) {
    & $Python @arguments $Stage @Options
    if ($LASTEXITCODE -ne 0) {
        throw "Stage $Stage exited with code $LASTEXITCODE"
    }
}

Push-Location -LiteralPath $PSScriptRoot
try {
    switch ($Mode) {
        'Check' { Invoke-BpicV40Stage 'check' }
        'Preflight' { Invoke-BpicV40Stage 'preflight' }
        'Heldout' {
            if (Test-Path -LiteralPath 'results/loan/workflow_v40/heldout_test') {
                throw 'Existing result detected. Use -Mode VerifyHeldout to verify it.'
            }
            Invoke-BpicV40Stage 'heldout-test' $protocols
            Invoke-BpicV40Stage 'verify-heldout' $protocols
            Write-Output 'Verified results in results/loan/workflow_v40/heldout_test'
        }
        'VerifyHeldout' { Invoke-BpicV40Stage 'verify-heldout' $protocols }
        'VerifyStudy' { Invoke-BpicV40Stage 'verify-study' $studyOptions }
        'Adjudicate' { Invoke-BpicV40Stage 'human-adjudicate' $studyOptions }
        'Seal' { Invoke-BpicV40Stage 'human-seal' $studyOptions }
        'Score' {
            if ($GoldSHA256 -notmatch '^[a-fA-F0-9]{64}$') {
                throw 'Supply -GoldSHA256 with the digest returned by -Mode Seal.'
            }
            Invoke-BpicV40Stage 'human-score' ($studyOptions + @('--gold-sha256',$GoldSHA256.ToLowerInvariant()))
        }
    }
}
finally {
    Pop-Location
}
