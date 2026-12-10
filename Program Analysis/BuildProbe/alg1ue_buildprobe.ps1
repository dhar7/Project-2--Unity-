# Algorithm 1 (trace-based dynamic callback recovery) for UE5 -- BUILD context, Windows.
# Invoked by alg1ue_buildprobe.bat from a plugin's PreBuildSteps/PostBuildSteps. Walks the
# process-ancestry chain (the OS-level analogue of a call stack across the Editor/UBT process
# boundary) to confirm UnrealBuildTool is the invoker, in the same spirit and log format as the
# native stack walk used for the import context in alg1ue.cpp.
param(
    [string]$Context = "BUILD"
)

$Method = switch ($Context) {
    "PREBUILD"  { "PreBuildSteps" }
    "POSTBUILD" { "PostBuildSteps" }
    default     { $Context }
}

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$LogFile = Join-Path $ScriptDir "alg1ue_trace.log"

function Emit([string]$Line) {
    $Full = "[Alg1UE][$Context] $Line"
    Write-Output $Full
    $Stamp = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    Add-Content -Path $LogFile -Value "$Stamp $Full"
}

Emit "process.$PID"

$currentId = $PID
$depth = 0
$maxDepth = 12
while ($depth -lt $maxDepth) {
    $proc = Get-CimInstance Win32_Process -Filter "ProcessId=$currentId" -ErrorAction SilentlyContinue
    if (-not $proc) { break }
    $parentId = $proc.ParentProcessId
    if (-not $parentId -or $parentId -eq 0 -or $parentId -eq $currentId) { break }

    $parent = Get-CimInstance Win32_Process -Filter "ProcessId=$parentId" -ErrorAction SilentlyContinue
    if (-not $parent) { break }

    Emit "$($parent.Name).$parentId"

    # UnrealBuildTool.exe (native) or dotnet.exe hosting UnrealBuildTool.dll.
    if ($parent.Name -match "UnrealBuildTool") {
        Emit "UBT.$Method"
        break
    }
    if ($parent.Name -match "^dotnet" -and $parent.CommandLine -match "UnrealBuildTool") {
        Emit "UBT.$Method"
        break
    }

    $currentId = $parentId
    $depth++
}
