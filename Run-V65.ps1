[CmdletBinding()]
param(
    [ValidateSet('Import','CheckData','Live','Compare','Report','Demo','Test','Verify')][string]$Mode='Demo',
    [ValidateSet('dev','external')][string]$Split='dev',
    [string]$Python="$env:USERPROFILE/.venvs/nsai-loan-311/Scripts/python.exe",
    [string]$HomeDir='results/loan/workflow_v65',
    [string]$Inputs,
    [string]$Source,
    [string]$ReportDir='research/iciit2027/v65',
    [ValidateRange(1,8)][int]$Workers=7,
    [ValidatePattern('^[BCD][0-9]{2}$')][string]$Question='C25',
    [string]$Text,
    [switch]$Interactive,
    [switch]$Offline
)
$ErrorActionPreference='Stop'
$previous=$env:PYTHONPATH
Push-Location $PSScriptRoot
try {
    $deps='results/loan/workflow_v62/deps'
    if (Test-Path -LiteralPath $deps) {
        $env:PYTHONPATH=((Resolve-Path -LiteralPath $deps).Path + [IO.Path]::PathSeparator + $previous)
    }
    $options=@('-B','-X','utf8','-m')
    if (-not $Inputs) {
        $Inputs='data/interim/neuron_symbolic_MDE'
        if (-not (Test-Path -LiteralPath $Inputs)) { $Inputs='results/loan/workflow_v60/inputs' }
    }
    switch ($Mode) {
        'Import' {
            if (-not $Source) { throw 'Provide -Source with the local neuron_symbolic_MDE directory.' }
            $options+=@('v65.benchmark','--source',$Source)
        }
        'CheckData' { $options+=@('v65.benchmark') }
        'Compare' { $options+=@('v65.run','--inputs',$Inputs,'--split',$Split,'--workers',$Workers,'--out',$HomeDir) }
        'Live' {
            $options+=@('v65.live','--out',$HomeDir)
            if ($Offline) { $options+='--offline' }
            elseif ($Interactive) { $options+='--interactive' }
        }
        'Report' { $options+=@('v65.report','--out',$HomeDir,'--dest',$ReportDir) }
        'Verify' { $options+=@('v65.report','--dest',$ReportDir,'--verify') }
        'Demo' {
            $options+=@('v65','--dest',$ReportDir)
            if ($Text) { $options+=@('--text',$Text) }
            else { $options+=@('--question',$Question) }
        }
        'Test' {
            $tmp=Join-Path $env:TEMP ('iciit27-v65-'+[guid]::NewGuid().ToString('N'))
            $options+=@('pytest','-q','v65/test_v65.py','v64/test_v64.py','v63/test_v63.py','v62/test_v62.py','v61/test_v61.py','v60/test_v60.py','v55/tests','-p','no:cacheprovider','--basetemp',$tmp,'--tb=short')
        }
    }
    & $Python @options
    if ($LASTEXITCODE -ne 0) { throw "v6.5 exited with code $LASTEXITCODE" }
} finally {
    $env:PYTHONPATH=$previous
    Pop-Location
}
