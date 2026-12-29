# W1_consistency background-job launcher (hidden window, log-handshake).
# Starts two hidden python jobs concurrently: stage=e9 (bootstrap), stage=agg (evidence aggregation).
# Polls job processes and tails logs; writes RUN_LOG.txt entries.
$ErrorActionPreference = "Stop"
$dir = "D:\SCI_Agent_Workspace\15_Closure_Exp\W1_consistency"
$py  = "D:\新建文件夹 (3)\python.exe"
$free = (Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory
Write-Host ("FreePhysicalMemory KB = {0}" -f $free)
if ($free -lt 1500000) { Write-Host "Free memory <1.5 GB; waiting before launch."; Start-Sleep -Seconds 10 }

$logE9  = Join-Path $dir "job_e9.log"
$logAgg = Join-Path $dir "job_agg.log"

$pE9  = Start-Process -FilePath $py -ArgumentList "`"$dir\recompute.py`" e9"  -WindowStyle Hidden -PassThru -RedirectStandardOutput $logE9  -RedirectStandardError "$logE9.err"
$pAgg = Start-Process -FilePath $py -ArgumentList "`"$dir\recompute.py`" agg" -WindowStyle Hidden -PassThru -RedirectStandardOutput $logAgg -RedirectStandardError "$logAgg.err"

Write-Host ("launched PID e9={0} agg={1}" -f $pE9.Id, $pAgg.Id)

# poll until both exit
while (-not $pE9.HasExited -or -not $pAgg.HasExited) {
    Start-Sleep -Milliseconds 500
    $mem = Get-Process python -ErrorAction SilentlyContinue | Measure-Object WorkingSet64 -Sum
    Write-Host ("running python procs={0} WSsum_MB={1}" -f $mem.Count, [math]::Round($mem.Sum/1MB,1))
}
Write-Host ("e9 exit={0} agg exit={1}" -f $pE9.ExitCode, $pAgg.ExitCode)
Get-Content $logE9 -Tail 5
Get-Content $logAgg -Tail 5
