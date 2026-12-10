@echo off
rem Algorithm 1 (trace-based dynamic callback recovery) for UE5 -- BUILD context, Windows.
rem See alg1ue_buildprobe.sh for why this probe is the callback body instead of a C++ stack walk:
rem UBT.PreBuildSteps()/PostBuildSteps() run inside UnrealBuildTool.exe, always a separate process
rem from the Editor, so only something invoked *as* that step can observe it running.
rem
rem Usage: alg1ue_buildprobe.bat <PREBUILD|POSTBUILD> <PluginDir>

setlocal
set "CONTEXT=%~1"
if "%CONTEXT%"=="" set "CONTEXT=BUILD"
set "SCRIPT_DIR=%~dp0"

powershell -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT_DIR%alg1ue_buildprobe.ps1" -Context "%CONTEXT%"
exit /b 0
