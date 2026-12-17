# Local launcher. The archived release also supports the direct Python commands in v39/README.md.
[CmdletBinding()]
param(
    [ValidateSet('Check','Preflight','Heldout','VerifyHeldout')]
    [string]$Mode = 'Preflight',
    [string]$Python = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
)
$ErrorActionPreference = 'Stop'
$pin = 'ddb10377950d5e6fff3491ada90c26d2ce8a5586f0600dd03601a1a8027419c0'
$arguments = @('-X','utf8','-B','-m','v39','--lock-sha256',$pin)
$protocols = @('--review-protocols','results/loan/art8_pilot_v1/packet/protocol.json','results/loan/art8_holdout_v1/packet/protocol.json')
function Invoke-BpicV39Stage([string]$Stage, [string[]]$Options = @()) {
    & $Python @arguments $Stage @Options
    if ($LASTEXITCODE -ne 0) {
        throw "Stage $Stage exited with code $LASTEXITCODE"
    }
}
Push-Location -LiteralPath $PSScriptRoot
try {
    switch ($Mode) {
        'Check' { Invoke-BpicV39Stage 'check' }
        'Preflight' { Invoke-BpicV39Stage 'preflight' }
        'Heldout' {
            if (Test-Path -LiteralPath 'results/loan/workflow_v39/heldout_test') {
                throw 'Existing result detected. Use -Mode VerifyHeldout to verify it.'
            }
            Invoke-BpicV39Stage 'heldout-test' $protocols
            Invoke-BpicV39Stage 'verify-heldout' $protocols
            Write-Output 'Verified results in results/loan/workflow_v39/heldout_test'
        }
        'VerifyHeldout' {
            Invoke-BpicV39Stage 'verify-heldout' $protocols
        }
    }
}
finally {
    Pop-Location
}
