# BuildProbe: Algorithm 1 BUILD-context capture for UE5



## Running it

1. Copy this whole `BuildProbe` folder into a project's `Plugins/` directory, e.g.
   `MyProject/Plugins/Alg1UEBuildProbe/` (the `.uplugin` must sit at the top of that folder).
2. On macOS/Linux, mark the shell script executable (this bit is not preserved by zip/attachment
   transfer): `chmod +x Plugins/Alg1UEBuildProbe/alg1ue_buildprobe.sh`.
3. Enable the plugin for the project (Editor: Edit > Plugins > search "Alg1UE Build Probe", or add
   it to the `.uproject`'s `"Plugins"` list), then trigger an actual build of that project —
   either the Editor's "Build" action (C++ hot-reload/compile) or a full package via
   `RunUAT BuildCookRun`/`UnrealBuildTool Build ... -Project=...`. Any of these cause UBT to build
   the plugin's module set and therefore run its PreBuildSteps/PostBuildSteps, which is the only
   thing that was ever a faithful "BUILD" trigger here — a lighting build, which the old code
   used, does not go through UBT at all.
4. Read `alg1ue_trace.log` (or the build log) for the `[Alg1UE][...]` lines and confirm the
   `UBT.PreBuildSteps`/`UBT.PostBuildSteps` confirmation lines appear.

This keeps the import-side capture in `alg1ue.cpp` untouched (that one is legitimate in-process
capture) and only replaces the build-side capture with something that can actually see UBT invoke
the callback.
