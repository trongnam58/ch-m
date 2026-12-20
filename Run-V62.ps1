[CmdletBinding()]
param(
    [ValidateSet('Compare','Scope','QA','Report','Demo','Test')][string]$Mode='Demo',
    [ValidateSet('dev','external')][string]$Split='dev',
    [string]$Python="$env:USERPROFILE/.venvs/nsai-loan-311/Scripts/python.exe",
    [string]$HomeDir='results/loan/workflow_v62',
    [string]$Inputs='results/loan/workflow_v60/inputs',
    [string]$ReportDir='research/iciit2027/v62',
    [ValidateRange(1,8)][int]$Workers=7,
    [switch]$Interactive
)
$ErrorActionPreference='Stop'
$originalPath=$env:PYTHONPATH
Push-Location $PSScriptRoot
try {
    $deps='results/loan/workflow_v62/deps'
    if (Test-Path -LiteralPath $deps) {
        $env:PYTHONPATH=((Resolve-Path -LiteralPath $deps).Path + [IO.Path]::PathSeparator + $originalPath)
    }
    $options=@('-B','-X','utf8','-m')
    switch ($Mode) {
        'Compare' { $options+=@('v62.run','--inputs',$Inputs,'--split',$Split,'--workers',$Workers,'--out',$HomeDir) }
        'Scope' { $options+=@('v62.scope','--inputs',$Inputs,'--out',(Join-Path $HomeDir 'scope.json')) }
        'QA' {
            $options+=@('v62.qa','--out',(Join-Path $HomeDir 'qa'))
            if ($Interactive) { $options+='--interactive' }
        }
        'Report' { $options+=@('v62.report',$HomeDir,$ReportDir) }
        'Demo' { $options+=@('v62','--inputs',$Inputs) }
        'Test' {
            $tmp=Join-Path $env:TEMP ('iciit27-v62-'+[guid]::NewGuid().ToString('N'))
            $options+=@('pytest','-q','v62/test_v62.py','v61/test_v61.py','v60/test_v60.py','v55/tests','-p','no:cacheprovider','--basetemp',$tmp,'--tb=short')
        }
    }
    & $Python @options
    if ($LASTEXITCODE -ne 0) { throw "v6.2 exited with code $LASTEXITCODE" }
} finally {
    $env:PYTHONPATH=$originalPath
    Pop-Location
}
