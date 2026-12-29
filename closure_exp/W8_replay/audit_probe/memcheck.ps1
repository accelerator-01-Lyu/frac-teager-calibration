$os = Get-CimInstance Win32_OperatingSystem
$free = $os.FreePhysicalMemory/1MB
$tot = $os.TotalVisibleMemorySize/1MB
Write-Output ("FreeGB={0:N1} TotalGB={1:N1}" -f $free, $tot)
$procs = Get-Process python -ErrorAction SilentlyContinue
if ($procs) {
  $sum = ($procs | Measure-Object WorkingSet64 -Sum).Sum/1MB
  Write-Output ("PythonProcs={0} SumMB={1:N0}" -f $procs.Count, $sum)
} else {
  Write-Output "PythonProcs=0"
}
