# W9 G4 contamination redo: build shared pools once, then three hidden background levels.
$ErrorActionPreference = "Stop"
$root = "D:\SCI_Agent_Workspace\15_Closure_Exp\W9_g4"
$py = "D:\SCI_Agent_Workspace\15_Closure_Exp\W9_g4\py310\python.exe"
$scripts = Join-Path $root "scripts"
$logs = Join-Path $root "results\logs"
New-Item -ItemType Directory -Force $logs | Out-Null
$launcherLog = Join-Path $logs "launcher.log"
$pools = Join-Path $logs "pools.npz"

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

# 1) shared pools (sequential, hidden)
$setupOut = Join-Path $logs "setup.out.log"
$setupErr = Join-Path $logs "setup.err.log"
$setupArg = "`"$(Join-Path $scripts 'setup_pools.py')`" --n-null 20000 --n-h1 5000 --null-seed 2026122801 --target-seed 2026122811 --out `"$pools`""
$sp = Start-Process -FilePath $py -ArgumentList $setupArg -WorkingDirectory $scripts `
    -WindowStyle Hidden -PassThru -RedirectStandardOutput $setupOut -RedirectStandardError $setupErr
Log ("started setup pid={0}" -f $sp.Id)
$sp.WaitForExit()
Log ("setup exit code={0}" -f $sp.ExitCode)

# 2) three contamination levels, concurrent
$specs = @(
    @{ name = "part_c000"; contam = "0.0";   conSeed = "2026122821" },
    @{ name = "part_c001"; contam = "0.001"; conSeed = "2026122822" },
    @{ name = "part_c010"; contam = "0.01";  conSeed = "2026122823" }
)

$procs = @()
foreach ($s in $specs) {
    $outJson = Join-Path $logs ("{0}.json" -f $s.name)
    $out = Join-Path $logs ("{0}.out.log" -f $s.name)
    $err = Join-Path $logs ("{0}.err.log" -f $s.name)
    $argList = @(
        "`"$(Join-Path $scripts 'run_level.py')`"",
        "--pools", "`"$pools`"",
        "--contam", $s.contam,
        "--contam-seed", $s.conSeed,
        "--out", "`"$outJson`""
    ) -join " "
    $p = Start-Process -FilePath $py -ArgumentList $argList -WorkingDirectory $scripts `
        -WindowStyle Hidden -PassThru -RedirectStandardOutput $out -RedirectStandardError $err
    $procs += $p
    Log ("started {0} pid={1}" -f $s.name, $p.Id)
}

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
