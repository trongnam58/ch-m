[CmdletBinding()]
param(
    [ValidateSet('Compare','Routing','Language','Pilot','Report','Demo')]
    [string]$Mode='Demo',
    [ValidateSet('dev','external')][string]$Split='dev',
    [string]$Python="$env:USERPROFILE/.venvs/nsai-loan-311/Scripts/python.exe",
    [string]$HomeDir='results/loan/workflow_v61',
    [string]$Inputs='results/loan/workflow_v60/inputs',
    [string]$ReportDir='research/iciit2027/v61',
    [ValidateRange(1,8)][int]$Workers=7,
    [ValidateSet('R12','R15','R17','R20','R21')][string]$Rule='R17',
    [switch]$Interactive
)
$ErrorActionPreference='Stop'
Push-Location $PSScriptRoot
try {
    $options = @('-B','-X','utf8','-m')
    if ($Mode -in @('Compare','Routing')) {
        $module = if ($Mode -eq 'Compare') {'v61.run'} else {'v61.routing'}
        $options += @($module,'--inputs',$Inputs,'--split',$Split,'--workers',$Workers,'--out',$HomeDir)
    } elseif ($Mode -in @('Language','Pilot')) {
        $module = if ($Mode -eq 'Language') {'v61.slots'} else {'v61.language'}
        $options += @($module,'--split',$Split,'--out',$HomeDir)
        if ($Interactive) { $options += '--interactive' }
    } elseif ($Mode -eq 'Report') {
        $options += @('v61.report',$HomeDir,$ReportDir)
    } else {
        $options += @('v61','--inputs',$Inputs,'--out',$HomeDir,'--rule',$Rule)
    }
    & $Python @options
    if ($LASTEXITCODE -ne 0) { throw "v6.1 exited with code $LASTEXITCODE" }
} finally {
    Pop-Location
}
