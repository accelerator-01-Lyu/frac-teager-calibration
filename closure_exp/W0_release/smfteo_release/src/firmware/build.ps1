# build.ps1 -- cross-compile the Q15 fixed-point path for Cortex-M4 and report
# measured segment sizes. T4-1 (G5).
#
# Toolchain resolution:
#   1. $env:ARM_GCC_BIN  -- directory containing arm-none-eabi-gcc.exe;
#   2. arm-none-eabi-gcc on PATH.
#
# Every reported byte comes from arm-none-eabi-size on the compiled objects /
# linked ELF. No analytical footprint estimate is substituted for a measured
# segment size. Stack usage comes from `-fstack-usage` static analysis and is
# labelled as such; no on-device stack high-water mark has been measured, and
# no cycle/energy figure is reported (no Renode/QEMU available).

$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $here

$cross = "arm-none-eabi-"
$gcc = $null

$candidates = @()
if ($env:ARM_GCC_BIN) { $candidates += (Join-Path $env:ARM_GCC_BIN ($cross + "gcc.exe")) }
if (Get-Command ($cross + "gcc.exe") -ErrorAction SilentlyContinue) {
    $candidates += (Get-Command ($cross + "gcc.exe")).Source
}
foreach ($c in $candidates) {
    if ($c -and (Test-Path $c)) { $gcc = $c; break }
}

if (-not $gcc) {
    $marker = Join-Path $here "TOOLCHAIN_BLOCKED.txt"
    @(
        "status: blocked-on-toolchain",
        "arm-none-eabi-gcc not found; set ARM_GCC_BIN to the unpacked xpack bin directory.",
        "No .text/.data/.bss sizes have been measured. Analytical estimates must NOT be reported as cross-compiled footprint.",
        "blocked_at: $(Get-Date -Format o)"
    ) | Set-Content -Encoding UTF8 $marker
    Write-Warning "arm-none-eabi-gcc not found; wrote $marker"
    exit 2
}

$bin = Split-Path $gcc
$size = Join-Path $bin ($cross + "size.exe")

$audit = Join-Path $here "report"
New-Item -ItemType Directory -Force -Path $audit | Out-Null

$report = New-Object System.Collections.Generic.List[string]
function Emit([string]$line) { $report.Add($line); Write-Host $line }

$toolchainVer = (& $gcc --version | Select-Object -First 1).Trim()

# Source SHA256 for the reconciliation record.
$srcHash = [ordered]@{}
foreach ($src in @("ftq_detector.c", "ftq_tables.c", "ftq_fixed.h")) {
    $h = (Get-FileHash -Algorithm SHA256 $src).Hash.ToLower()
    $srcHash[$src] = $h
}

Emit "=== T4-1 cross-compile footprint report (double-check build) ==="
Emit "generated: $(Get-Date -Format o)"
Emit "toolchain: $gcc"
Emit "toolchain_version: $toolchainVer"
Emit "source_sha256: $($srcHash | ConvertTo-Json -Compress)"
Emit ""

$baseFlags = "-mcpu=cortex-m4 -mthumb -std=c99 -Wall -Wextra -ffreestanding -fno-strict-aliasing -D FTQ_CORTEX_M4 -nostdlib"
$opts = @("-Os", "-O2")
$summary = [ordered]@{
    task = "T4-1"
    group = "G5"
    toolchain = $gcc
    toolchain_version = $toolchainVer
    opt_flags = $baseFlags
    build_time = (Get-Date -Format o)
    source_sha256 = $srcHash
    note = "Segment bytes measured by arm-none-eabi-size on compiled objects and linked ELF. Stack usage is -fstack-usage static analysis; no on-device measurement, no cycle/energy figure (no Renode/QEMU)."
    optimizations = [ordered]@{}
}

function Parse-SizeA([string[]]$sizeA) {
    $sections = [ordered]@{ ".text" = 0; ".rodata" = 0; ".data" = 0; ".bss" = 0 }
    foreach ($line in $sizeA) {
        if ($line -match '^\s*(\.text|\.rodata|\.data|\.bss)\s+(\d+)\s+') {
            $sections[$Matches[1]] += [int]$Matches[2]
        }
    }
    return $sections
}

foreach ($opt in $opts) {
    Remove-Item -Force -ErrorAction SilentlyContinue *.su
    Emit "-----------------------------------------------------------------"
    Emit "optimization: $opt"
    $tag = $opt.TrimStart("-")
    $objs = @("ftq_detector_$tag.o", "ftq_tables_$tag.o")
    $elf = "firmware_$tag.elf"

    foreach ($src in @("ftq_detector.c", "ftq_tables.c")) {
        $obj = ($src -replace "\.c$", "_$tag.o")
        $cmd = "& `"$gcc`" $baseFlags $opt -fstack-usage -c $src -o $obj"
        Emit "+ $cmd"
        & $gcc $baseFlags.Split(" ") $opt -fstack-usage -c $src -o $obj
        if ($LASTEXITCODE -ne 0) { throw "gcc failed: $src ($opt)" }
    }

    $linkCmd = "& `"$gcc`" -mcpu=cortex-m4 -mthumb $opt -ffreestanding -fno-strict-aliasing -D FTQ_CORTEX_M4 -nostdlib -T fw.ld $($objs -join ' ') -o $elf -Wl,-e,ftq_detect_frame"
    Emit "+ $linkCmd"
    & $gcc -mcpu=cortex-m4 -mthumb $opt -ffreestanding -fno-strict-aliasing -D FTQ_CORTEX_M4 -nostdlib -T fw.ld $objs -o $elf "-Wl,-e,ftq_detect_frame"
    if ($LASTEXITCODE -ne 0) { throw "link failed: $elf" }

    Emit ""
    Emit "--- arm-none-eabi-size -A ($($objs -join ' ')) ---"
    $sizeObjs = & $size -A $objs
    $sizeObjs | ForEach-Object { Emit $_ }
    Emit ""
    Emit "--- arm-none-eabi-size -A $elf ---"
    $sizeA = & $size -A $elf
    $sizeA | ForEach-Object { Emit $_ }
    Emit ""
    Emit "--- arm-none-eabi-size $elf (Berkeley) ---"
    $sizeB = & $size $elf
    $sizeB | ForEach-Object { Emit $_ }

    $sec = Parse-SizeA $sizeObjs
    $text = $sec[".text"]; $rodata = $sec[".rodata"]; $data = $sec[".data"]; $bss = $sec[".bss"]
    $flashTotal = $text + $rodata + $data
    $staticRam = $data + $bss

    $stackFuncs = [ordered]@{}
    foreach ($su in Get-ChildItem -Filter "*.su" -ErrorAction SilentlyContinue) {
        foreach ($suLine in Get-Content $su.FullName) {
            if ($suLine -match '^.*?:\d+:\d+:(.*?)\s+(\d+)\s+') {
                $fn = $Matches[1]; $bytes = [int]$Matches[2]
                $stackFuncs[$fn] = $bytes
            }
        }
    }
    $stackValues = @($stackFuncs.Values)
    $stackMax = 0; if ($stackValues.Count) { $stackMax = ($stackValues | Measure-Object -Maximum).Maximum }
    # Deepest chain: detect_frame (4128) -> frac_deriv (2088); fft leaf 72.
    $det = 0; $frac = 0; $fft = 0
    foreach ($k in $stackFuncs.Keys) {
        if ($k -match "ftq_detect_frame") { $det = $stackFuncs[$k] }
        elseif ($k -match "ftq_frac_deriv") { $frac = $stackFuncs[$k] }
        elseif ($k -match "ftq_fft") { $fft = $stackFuncs[$k] }
    }
    $deepestChain = $det + $frac
    $worstStacked = $det + $frac + $fft

    $summary.optimizations[$opt] = [ordered]@{
        elf = $elf
        text = $text
        rodata = $rodata
        data = $data
        bss = $bss
        flash_total = $flashTotal
        static_ram = $staticRam
        stack_high_water = $deepestChain
        stack_static_per_function = $stackFuncs
        stack_deepest_chain = $deepestChain
        stack_worst_stacked = $worstStacked
        stack_note = "-fstack-usage static analysis; caller-provided buffers excluded; on-device stack high-water not measured"
    }
    Emit ""
}

$report | Set-Content -Encoding UTF8 (Join-Path $here "size_report.txt")

$jsonPath = Join-Path $audit "rev_t4_footprint.json"
if (-not (Test-Path $audit)) { New-Item -ItemType Directory -Force -Path $audit | Out-Null }
$json = $summary | ConvertTo-Json -Depth 8
Set-Content -Encoding UTF8 $jsonPath $json
Emit ""
Emit "footprint summary: $jsonPath"
Emit "size report: $(Join-Path $here 'size_report.txt')"
