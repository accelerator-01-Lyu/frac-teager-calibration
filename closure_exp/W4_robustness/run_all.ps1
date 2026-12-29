# W4 batch launcher: three hidden background jobs, log handshake, memory guard.
$ErrorActionPreference = "Stop"
$root = "D:\SCI_Agent_Workspace\15_Closure_Exp\W4_robustness"
$py = "D:\新建文件夹 (3)\python.exe"
$scripts = Join-Path $root "scripts"
$logs = Join-Path $root "results\logs"
New-Item -ItemType Directory -Force $logs | Out-Null
$launcherLog = Join-Path $logs "launcher.log"

function Log($msg) {
    "$(Get-Date -Format o) $msg" | Out-File $launcherLog -Append -Encoding utf8
}

# memory guard: wait until >=1.5 GB free
$os = Get-CimInstance Win32_OperatingSystem
$freeMB = [int]($os.FreePhysicalMemory / 1024)
Log ("free physical memory: {0} MB" -f $freeMB)
while ($freeMB -lt 1500) {
    Start-Sleep -Seconds 20
    $os = Get-CimInstance Win32_OperatingSystem
    $freeMB = [int]($os.FreePhysicalMemory / 1024)
    Log ("waiting for memory, free {0} MB" -f $freeMB)
}

$jobs = @("run_impulsive", "run_device", "run_frame_len")
$procs = @()
foreach ($j in $jobs) {
    $out = Join-Path $logs "$j.out.log"
    $err = Join-Path $logs "$j.err.log"
    $arg = "`"$(Join-Path $scripts "$j.py")`""
    $p = Start-Process -FilePath $py -ArgumentList $arg -WorkingDirectory $scripts `
        -WindowStyle Hidden -PassThru -RedirectStandardOutput $out -RedirectStandardError $err
    $procs += $p
    Log ("started {0} pid={1}" -f $j, $p.Id)
}

# handshake: poll alive count every 15 s
$alive = $procs.Count
while ($alive -gt 0) {
    Start-Sleep -Seconds 15
    $alive = @($procs | Where-Object { -not $_.HasExited }).Count
    $mem = ($procs | Where-Object { -not $_.HasExited } |
        ForEach-Object { [int]($_.WorkingSet64 / 1MB) } | Measure-Object -Sum).Sum
    Log ("alive={0} working-set={1} MB" -f $alive, $mem)
}
foreach ($p in $procs) { Log ("exit pid={0} code={1}" -f $p.Id, $p.ExitCode) }
Log "all jobs finished"
