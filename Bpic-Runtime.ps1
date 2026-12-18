#requires -Version 7.0
# Isolated process environment. Do not change the caller's global numerical settings.
function Invoke-BpicPython {
    param([string]$PythonPath,[string[]]$Parameters)
    $start = [System.Diagnostics.ProcessStartInfo]::new()
    $start.FileName = $PythonPath
    $start.WorkingDirectory = $PSScriptRoot
    $start.UseShellExecute = $false
    foreach ($key in @('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','BLIS_NUM_THREADS','VECLIB_MAXIMUM_THREADS')) {
        $start.Environment[$key] = '1'
    }
    $start.Environment['PYTHONPYCACHEPREFIX'] = [System.IO.Path]::Combine([System.IO.Path]::GetTempPath(), 'bpic-' + [System.Guid]::NewGuid().ToString('N'))
    foreach ($item in $Parameters) { $start.ArgumentList.Add($item) }
    $process = [System.Diagnostics.Process]::Start($start)
    try {
        $process.WaitForExit()
        if ($process.ExitCode -ne 0) { throw "BPIC process exited with code $($process.ExitCode)" }
    }
    finally { $process.Dispose() }
}
