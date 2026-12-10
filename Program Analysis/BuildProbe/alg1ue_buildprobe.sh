#!/bin/bash
# Algorithm 1 (trace-based dynamic callback recovery) for UE5 — BUILD context, macOS/Linux.
#
# UBT.PreBuildSteps()/PostBuildSteps() run as literal shell commands that UnrealBuildTool (UBT)
# invokes for a plugin's build. UBT always runs as its own process (dotnet UnrealBuildTool.dll,
# or a native UnrealBuildTool binary), separate from the Editor, so this script IS the callback
# body: wiring it into a plugin's PreBuildSteps/PostBuildSteps (see ../Alg1UEBuildProbe.uplugin)
# is how we observe the RT3DE (here, UBT) invoking it during routine build processing, satisfying
# the same "automatically invoked, externally supplied implementation" definition Algorithm 1 uses
# for in-process stack-trace capture — just recorded as a process-ancestry chain instead of a
# native call stack, since PreBuildSteps/PostBuildSteps cross a process boundary that a stack walk
# inside the Editor (or inside UBT itself, without patching UBT's source) cannot see.
#
# Usage: alg1ue_buildprobe.sh <PREBUILD|POSTBUILD> <PluginDir>

set -u

CONTEXT="${1:-BUILD}"
PLUGIN_DIR="${2:-$(cd "$(dirname "$0")/.." && pwd)}"
LOG_FILE="$(dirname "$0")/alg1ue_trace.log"

case "$CONTEXT" in
    PREBUILD)  METHOD="PreBuildSteps" ;;
    POSTBUILD) METHOD="PostBuildSteps" ;;
    *)         METHOD="$CONTEXT" ;;
esac

timestamp() {
    date -u +"%Y-%m-%dT%H:%M:%SZ"
}

process_name() {
    # $1 = pid. Works on both BSD ps (macOS) and GNU ps (Linux).
    ps -p "$1" -o comm= 2>/dev/null | sed 's/^[[:space:]]*//;s/[[:space:]]*$//'
}

parent_pid() {
    ps -p "$1" -o ppid= 2>/dev/null | sed 's/^[[:space:]]*//;s/[[:space:]]*$//'
}

emit() {
    local line="[Alg1UE][${CONTEXT}] $1"
    echo "$line"
    echo "$(timestamp) $line" >> "$LOG_FILE"
}

emit "shell.$$"

pid=$$
depth=0
max_depth=12
while [ "$depth" -lt "$max_depth" ]; do
    ppid="$(parent_pid "$pid")"
    if [ -z "$ppid" ] || [ "$ppid" = "0" ] || [ "$ppid" = "$pid" ]; then
        break
    fi
    name="$(process_name "$ppid")"
    if [ -z "$name" ]; then
        break
    fi
    emit "${name}.${ppid}"
    # UnrealBuildTool runs either as a native "UnrealBuildTool" binary or as
    # "dotnet" hosting UnrealBuildTool.dll (its command line carries the DLL name).
    if [[ "$name" == *UnrealBuildTool* ]]; then
        emit "UBT.$METHOD"
        break
    fi
    if [[ "$name" == "dotnet" ]]; then
        cmdline="$(ps -p "$ppid" -o args= 2>/dev/null)"
        if [[ "$cmdline" == *UnrealBuildTool* ]]; then
            emit "UBT.$METHOD"
            break
        fi
    fi
    pid="$ppid"
    depth=$((depth + 1))
done

exit 0
