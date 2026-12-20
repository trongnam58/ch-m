[CmdletBinding()]
param(
    [ValidateSet('Baseline','Compare','Language','Sensitivity','Report','Demo')]
    [string]$Mode='Demo',
    [ValidateSet('dev','external')][string]$Split='dev',
    [string]$Python="$env:USERPROFILE/.venvs/nsai-loan-311/Scripts/python.exe",
    [string]$HomeDir='results/loan/workflow_v60',
    [string]$Inputs='results/loan/workflow_v60/inputs',
    [string]$ReportDir='research/iciit2027/v60',
    [ValidateRange(1,8)][int]$Workers=6,
    [ValidateSet('R12','R15','R17','R20','R21')][string]$Rule='R15',
    [switch]$Interactive
)
$ErrorActionPreference='Stop'
Push-Location $PSScriptRoot
try {
    $options = @('-B','-X','utf8','-m')
    if ($Mode -in @('Baseline','Compare')) {
        $options += @('v60.run',$Mode.ToLowerInvariant(),'--data', (Join-Path $Inputs 'bpic2017_events.parquet'),
            '--public',(Join-Path $Inputs 'benchmark_items.json'),'--split',$Split,
            '--workers',$Workers,'--out',$HomeDir)
    } elseif ($Mode -eq 'Language') {
        $options += @('v60.language',(Join-Path $HomeDir $Split))
        if ($Interactive) { $options += '--interactive' }
    } elseif ($Mode -eq 'Sensitivity') {
        $options += @('v60.sensitivity',$HomeDir)
    } elseif ($Mode -eq 'Report') {
        $options += @('v60.report',$HomeDir,$ReportDir)
    } else {
        $options += @('v60','--home',$HomeDir,'--rule',$Rule)
    }
    & $Python @options
    if ($LASTEXITCODE -ne 0) { throw "v6.0 exited with code $LASTEXITCODE" }
} finally {
    Pop-Location
}
