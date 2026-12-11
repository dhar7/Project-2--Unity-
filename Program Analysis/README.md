# Program Analysis setup and execution

Run the commands in Sections 4–7 with the terminal’s current directory set to this `Program Analysis` folder. First complete the matching engine installation steps in Sections 1–3; those steps install the required editors, SDKs, and command-line tools before any script is run. Relative paths below are based on the repository layout: `Program Analysis`, `Attack_Database`, and `IMPGuard` are sibling folders. Unity and Unreal callbacks must be copied into their host project’s supported source folders before running.

## 1. Install Unity

Unity Editor installation is managed by Unity Hub. The Unity CLI can install editor versions from the terminal after the CLI is installed.

### macOS

1. Install Unity Hub from the official download page: https://unity.com/download.
2. Install the Unity CLI:

```sh
curl -fsSL https://unity.com/install.sh | bash
```

3. Install the project’s editor version:

```sh
$HOME/.unity/bin/unity install 6000.0.32f1 --architecture arm64 --yes
```

Use `--architecture x86_64` for an Intel Mac.

### Windows PowerShell

1. Download and install Unity Hub from https://unity.com/download.
2. Install the Unity CLI:

```powershell
irm https://unity.com/install.ps1 | iex
```

3. Install the Editor:

```powershell
unity install 6000.0.32f1 --architecture arm64 --yes
```

Use `--architecture x86_64` on an Intel/AMD Windows computer if the CLI asks for an architecture.

### Linux

1. Install Unity Hub from https://unity.com/download.
2. Install the Unity CLI:

```sh
curl -fsSL https://unity.com/install.sh | bash
```

3. Install the Editor:

```sh
$HOME/.unity/bin/unity install 6000.0.32f1 --architecture x86_64 --yes
```

Unity Hub/Editor Linux support and availability depend on the release. Consult the Unity download page if that editor version is not offered for Linux.

## 2. Install Unreal Engine

Epic does not provide a supported cross-platform terminal command that installs the binary Unreal Engine distribution. The source build is available from Epic’s GitHub repository after linking an Epic account to GitHub and accepting Epic’s repository invitation. The source build steps below are terminal driven.

### macOS

1. Install Xcode and command line tools:

```sh
xcode-select --install
```

2. Link your Epic account to GitHub, accept access to EpicGames/UnrealEngine, and clone the repository:

```sh
git clone --depth 1 --branch 5.6 https://github.com/EpicGames/UnrealEngine.git "$HOME/UnrealEngine"
cd "$HOME/UnrealEngine"
```

3. Download dependencies and generate project files:

```sh
./Setup.command
./GenerateProjectFiles.command
```

4. Build the editor:

```sh
make
```

### Windows PowerShell

1. Install Visual Studio 2022 with the Desktop development with C++ and Game development with C++ workloads, plus the Windows 10/11 SDK.
2. Link your Epic account to GitHub, accept Epic’s repository invitation, and clone:

```powershell
git clone --depth 1 --branch 5.6 https://github.com/EpicGames/UnrealEngine.git "$HOME\UnrealEngine"
Set-Location "$HOME\UnrealEngine"
```

3. Download dependencies and generate the Visual Studio solution:

```powershell
.\Setup.bat
.\GenerateProjectFiles.bat
```

4. Build from Visual Studio by opening `UE5.sln`, selecting `Development Editor` and `Win64`, and building the UE5 target.

### Linux

1. Install Git, Clang, CMake, Python 3, and the compiler/toolchain dependencies listed in Epic’s Linux requirements: https://dev.epicgames.com/documentation/unreal-engine/linux-development-requirements-for-unreal-engine.
2. Link your Epic account to GitHub, accept Epic’s repository invitation, and clone:

```sh
git clone --depth 1 --branch 5.6 https://github.com/EpicGames/UnrealEngine.git "$HOME/UnrealEngine"
cd "$HOME/UnrealEngine"
```

3. Download dependencies, generate project files, and compile:

```sh
./Setup.sh
./GenerateProjectFiles.sh
make
```

Epic’s official install instructions describe the Launcher route for binary engine builds and the source route for builds from source: https://dev.epicgames.com/documentation/unreal-engine/install-unreal-engine.

## 3. Install Godot

Godot is a standalone editor. Use the platform package manager or download the archive from https://godotengine.org/download/.

### macOS

```sh
brew install --cask godot
godot --version
```

### Windows PowerShell

```powershell
winget install --id GodotEngine.GodotEngine -e
godot --version
```

If `godot` is not on PATH, launch the installed Godot executable from the Start menu or add its install directory to PATH.

### Linux

On systems with Snap installed:

```sh
sudo snap install godot --classic
godot --version
```

Alternatively, download and extract the Linux archive from https://godotengine.org/download/ and run its executable.

## 4. Run alg1unity.cs



### macOS

```sh
mkdir -p "Assets/Editor"
cp alg1unity.cs "Assets/Editor/alg1unity.cs"
"/Applications/Unity/Hub/Editor/6000.0.32f1/Unity.app/Contents/MacOS/Unity" -batchmode -quit -projectPath "." -importAsset Assets/icon.png -logFile -
```

### Windows PowerShell

```powershell
New-Item -ItemType Directory -Force "Assets\Editor"
Copy-Item alg1unity.cs "Assets\Editor\alg1unity.cs"
& "$env:ProgramFiles\Unity\Hub\Editor\6000.0.32f1\Editor\Unity.exe" -batchmode -quit -projectPath "." -importAsset Assets\icon.png -logFile -
```

### Linux

```sh
mkdir -p "Assets/Editor"
cp alg1unity.cs "Assets/Editor/alg1unity.cs"
"$HOME/Unity/Hub/Editor/6000.0.32f1/Editor/Unity" -batchmode -quit -projectPath "." -importAsset Assets/icon.png -logFile -
```

## 5. Run alg1ue.cpp



### macOS



```sh
cp alg1ue.cpp /tmp/Alg1UE_Existing/Source/Alg1Test/alg1ue.cpp
python3 - <<'PYBUILD'
import json
import pathlib
import subprocess
import sys

config = pathlib.Path("/Users/Shared/Epic Games/UE_5.6/Engine/Config/Apple/Apple_SDK.json")
original = config.read_bytes()
data = json.loads(original)
data["MaxVersion"] = "26.9.0"
config.write_text(json.dumps(data, indent="\t") + "\n")
try:
    result = subprocess.run([
        "/Users/Shared/Epic Games/UE_5.6/Engine/Build/BatchFiles/Mac/Build.sh",
        "Alg1TestEditor", "Mac", "Development",
        "-Project=/tmp/Alg1UE_Existing/Alg1Test.uproject", "-WaitMutex"
    ])
finally:
    config.write_bytes(original)
sys.exit(result.returncode)
PYBUILD
"/Users/Shared/Epic Games/UE_5.6/Engine/Binaries/Mac/UnrealEditor-Cmd" /tmp/Alg1UE_Existing/Alg1Test.uproject -run=ImportAssets -importSettings=/tmp/Alg1UE_Existing/ImportSettings.json -dest=/Game/Alg1Fixture -unattended -nop4 -nosourcecontrol -nullrhi -stdout -FullStdOutLogOutput -nosound -notraceserver
```

### Windows PowerShell

```powershell
Copy-Item alg1ue.cpp "C:\path\to\MyProject\Source\MyProjectEditor\alg1ue.cpp"
& "$env:ProgramFiles\Epic Games\UE_5.6\Engine\Build\BatchFiles\Build.bat" MyProjectEditor Win64 Development -Project="C:\path\to\MyProject.uproject" -WaitMutex
```

### Linux

```sh
cp alg1ue.cpp /path/to/MyProject/Source/MyProjectEditor/alg1ue.cpp
"$UE_ROOT/Engine/Build/BatchFiles/Linux/Build.sh" MyProjectEditor Linux Development -Project="/path/to/MyProject.uproject" -WaitMutex
```

## 6. Run alg1godot.gd


### macOS

```sh
cp alg1godot.gd godot_probe_project/addons/alg1_extractor/alg1godot.gd
godot --headless --editor --path godot_probe_project --import
```

### Windows PowerShell

```powershell
Copy-Item alg1godot.gd "godot_probe_project\addons\alg1_extractor\alg1godot.gd"
godot --headless --editor --path godot_probe_project --import
```

### Linux

```sh
cp alg1godot.gd godot_probe_project/addons/alg1_extractor/alg1godot.gd
godot --headless --editor --path godot_probe_project --import
```

## 7. Run alg2.gd

`alg2.gd` scans a real Godot engine source checkout. Clone the Godot engine source tag matching the installed editor's `godot --version` output (for example `4.7.2-stable`) once, then point `GODOT_SOURCE` at it.

### macOS

```sh
git clone --depth 1 --branch 4.7.2-stable https://github.com/godotengine/godot.git ../../godot-source
GODOT_SOURCE="$(cd ../.. && pwd)/godot-source"
godot --headless --path godot_probe_project --script "$(pwd)/alg2.gd" -- "$GODOT_SOURCE"
```

### Windows PowerShell

```powershell
git clone --depth 1 --branch 4.7.2-stable https://github.com/godotengine/godot.git "..\..\godot-source"
$godotSource = (Resolve-Path "..\..\godot-source").Path
godot --headless --path godot_probe_project --script (Join-Path (Get-Location) "alg2.gd") -- $godotSource
```

### Linux

```sh
git clone --depth 1 --branch 4.7.2-stable https://github.com/godotengine/godot.git ../../godot-source
GODOT_SOURCE="$(cd ../.. && pwd)/godot-source"
godot --headless --path godot_probe_project --script "$(pwd)/alg2.gd" -- "$GODOT_SOURCE"
```
