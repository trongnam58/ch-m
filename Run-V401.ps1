#requires -Version 7.0
[CmdletBinding()]
param(
    [ValidateSet('Check','Preflight','ReserveIds','Heldout','VerifyHeldout','VerifyStudy','Adjudicate','Seal','Score')]
    [string]$Mode = 'Preflight',
    [string]$Python = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe",
    [string]$GoldSHA256,
    [ValidateSet('P001','P002','P003')][string[]]$Withdrawn,
    [ValidateSet('P004','P005')][string]$AbsentReader,
    [switch]$JudgeWithdrawn,
    [switch]$OneDrivePaused
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Bpic-Runtime.ps1')
$pin = 'f521b7407ece08bf5d298d734ee077a2783302480982f915df88163cdeaad41a'
$pilot = '36bcf18a41634658dd849debbf382e5bc65aec8394a7aea51cdf42337f183ce4'
$design = 'f57fe0d025b8142eeb6ff3ab6efb733411a1808105bd7d2f30e266506da353ff'
$main = @('-X','utf8','-B','-m','v401','--lock-sha256',$pin)
$study = @('-X','utf8','-B','-m','pilot401','--lock-sha256',$pilot)
$studyOptions = @('--design-sha256',$design)
Push-Location -LiteralPath $PSScriptRoot
try {
    if ($Mode -in @('Heldout','VerifyHeldout')) {
        $file = 'V4.0.1-cohort.json'
        if (!(Test-Path -LiteralPath $file -PathType Leaf)) { throw 'Missing approved sampling commitment. Heldout remains closed.' }
        git cat-file -e "HEAD:$file"
        if ($LASTEXITCODE -ne 0) { throw 'Commit the sampling record before opening heldout.' }
        git diff --quiet HEAD -- $file 'V4.0.1.md' 'v401'
        if ($LASTEXITCODE -ne 0) { throw 'Sampling record or preregistered files differ from HEAD.' }
        if ($PSScriptRoot -match 'OneDrive' -and !$OneDrivePaused) { throw 'Pause OneDrive first, then confirm with -OneDrivePaused.' }
        $digest = (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash.ToLowerInvariant()
        $options = @('--commitment-sha256',$digest,'--review-protocols','results/loan/art8_pilot_v1/packet/protocol.json','results/loan/art8_holdout_v1/packet/protocol.json')
        if ($Mode -eq 'Heldout') {
            if (Test-Path -LiteralPath 'results/loan/workflow_v401/heldout_test') { throw 'Existing run. Use -Mode VerifyHeldout.' }
            Invoke-BpicPython $Python ($main + @('heldout-test') + $options)
        }
        Invoke-BpicPython $Python ($main + @('verify-heldout') + $options)
        Write-Output 'Verified results in results/loan/workflow_v401/heldout_test. Resume OneDrive when finished.'
        return
    }
    switch ($Mode) {
        'Check' { Invoke-BpicPython $Python ($main + @('check')) }
        'Preflight' { Invoke-BpicPython $Python ($main + @('preflight')) }
        'ReserveIds' { Invoke-BpicPython $Python ($main + @('reserve-ids')) }
        'VerifyStudy' { Invoke-BpicPython $Python ($study + @('verify') + $studyOptions) }
        'Adjudicate' {
            if ($AbsentReader) { $studyOptions += @('--absent-reader',$AbsentReader) }
            Invoke-BpicPython $Python ($study + @('adjudicate') + $studyOptions)
        }
        'Seal' {
            if ($JudgeWithdrawn) { $studyOptions += @('--judge-withdrawn') }
            Invoke-BpicPython $Python ($study + @('seal') + $studyOptions)
        }
        'Score' {
            if ($GoldSHA256 -notmatch '^[a-fA-F0-9]{64}$') { throw 'Use the SHA-256 from Seal.' }
            if ($Withdrawn) { $studyOptions += @('--withdrawn') + $Withdrawn }
            Invoke-BpicPython $Python ($study + @('score') + $studyOptions + @('--gold-sha256',$GoldSHA256.ToLowerInvariant()))
        }
    }
}
finally { Pop-Location }
