# IBM — how to run

## 1. Prerequisites

### macOS

```sh
python3 --version
python3 -m pip install --user pytest
```

### Windows PowerShell

```powershell
py -3 --version
py -3 -m pip install --user pytest
```

### Linux

```sh
python3 --version
python3 -m pip install --user pytest
```

## 2. Install the three engines

`generate_sample_traces.py` drives real installs of Unity, Godot, and Unreal Engine through
`algorithm3_unity/`, `algorithm3_godot/`, and `algorithm3_ue5/`. Install all three before running it.

### 2a. Unity 6000.0.32f1

#### macOS

```sh
curl -fsSL https://unity.com/install.sh | bash
$HOME/.unity/bin/unity install 6000.0.32f1 --architecture arm64 --yes
```

Use `--architecture x86_64` on an Intel Mac. This installs to
`/Applications/Unity/Hub/Editor/6000.0.32f1/Unity.app/Contents/MacOS/Unity`, the exact path
`algorithm3_unity/probe_harness.py` and `algorithm3_unity/capture_real_trace.py` expect in their
`UNITY_BIN` constant.

#### Windows PowerShell

```powershell
irm https://unity.com/install.ps1 | iex
unity install 6000.0.32f1 --architecture arm64 --yes
```

This installs to `C:\Program Files\Unity\Hub\Editor\6000.0.32f1\Editor\Unity.exe`. Edit the
`UNITY_BIN` constant near the top of `algorithm3_unity/probe_harness.py` and
`algorithm3_unity/capture_real_trace.py` to that path before running either script on Windows.

#### Linux

```sh
curl -fsSL https://unity.com/install.sh | bash
$HOME/.unity/bin/unity install 6000.0.32f1 --architecture x86_64 --yes
```

This installs to `$HOME/Unity/Hub/Editor/6000.0.32f1/Editor/Unity`. Edit the `UNITY_BIN` constant
near the top of `algorithm3_unity/probe_harness.py` and `algorithm3_unity/capture_real_trace.py`
to that path before running either script on Linux.

### 2b. Godot

#### macOS

```sh
brew install --cask godot
godot --version
```

#### Windows PowerShell

```powershell
winget install --id GodotEngine.GodotEngine -e
godot --version
```

If `godot` is not on PATH, add its install directory to PATH.

#### Linux

```sh
sudo snap install godot --classic
godot --version
```

`algorithm3_godot/probe_harness.py` calls `godot` directly from PATH on every OS — no path edit
needed.

### 2c. Unreal Engine 5.6

#### macOS

```sh
xcode-select --install
git clone --depth 1 --branch 5.6 https://github.com/EpicGames/UnrealEngine.git "$HOME/UnrealEngine"
cd "$HOME/UnrealEngine"
./Setup.command
./GenerateProjectFiles.command
make
```

`algorithm3_ue5/probe_harness.py` hardcodes `UE_ROOT = "/Users/Shared/Epic Games/UE_5.6"`. After
building, either move/symlink the built `$HOME/UnrealEngine` tree to
`/Users/Shared/Epic Games/UE_5.6`, or edit `UE_ROOT` in `algorithm3_ue5/probe_harness.py` to
`$HOME/UnrealEngine`.

Unreal Engine 5.6 on macOS also needs one local engine config edit before it will compile against
recent Xcode versions — see "Local engine config change" in `algorithm3_ue5/README.md` for the
exact patch.

#### Windows PowerShell

```powershell
git clone --depth 1 --branch 5.6 https://github.com/EpicGames/UnrealEngine.git "$HOME\UnrealEngine"
Set-Location "$HOME\UnrealEngine"
.\Setup.bat
.\GenerateProjectFiles.bat
```

Open `UE5.sln` in Visual Studio 2022 (with the Desktop development with C++ and Game development
with C++ workloads installed), select `Development Editor` / `Win64`, and build the `UE5` target.
Then edit `algorithm3_ue5/probe_harness.py`: set `UE_ROOT = "C:\\Users\\<you>\\UnrealEngine"`,
`BUILD_SH` to `f"{UE_ROOT}\\Engine\\Build\\BatchFiles\\Build.bat"`, and `UNREAL_EDITOR_CMD` to
`f"{UE_ROOT}\\Engine\\Binaries\\Win64\\UnrealEditor-Cmd.exe"`. Update every `"Mac"` platform
argument passed to `BUILD_SH` in that file (and in `algorithm3_ue5/capture_real_trace.py`) to
`"Win64"`.

#### Linux

```sh
git clone --depth 1 --branch 5.6 https://github.com/EpicGames/UnrealEngine.git "$HOME/UnrealEngine"
cd "$HOME/UnrealEngine"
./Setup.sh
./GenerateProjectFiles.sh
make
```

Edit `algorithm3_ue5/probe_harness.py`: set `UE_ROOT = f"{os.environ['HOME']}/UnrealEngine"`,
`BUILD_SH` to `f"{UE_ROOT}/Engine/Build/BatchFiles/Linux/Build.sh"`, and `UNREAL_EDITOR_CMD` to
`f"{UE_ROOT}/Engine/Binaries/Linux/UnrealEditor-Cmd"`. Update every `"Mac"` platform argument
passed to `BUILD_SH` in that file (and in `algorithm3_ue5/capture_real_trace.py`) to `"Linux"`.

## 3. Install Android support (required for Godot export probing)

`algorithm3_godot/probe_harness.py` exercises a real Android Gradle export, so the Android SDK,
a matching JDK, and Godot's export templates must be installed first.

### macOS

```sh
brew install openjdk@17
mkdir -p "$HOME/Library/Android/sdk/cmdline-tools"
curl -L -o /tmp/cmdline-tools.zip "https://dl.google.com/android/repository/commandlinetools-mac-11076708_latest.zip"
unzip -q /tmp/cmdline-tools.zip -d "$HOME/Library/Android/sdk/cmdline-tools"
mv "$HOME/Library/Android/sdk/cmdline-tools/cmdline-tools" "$HOME/Library/Android/sdk/cmdline-tools/latest"

export ANDROID_HOME="$HOME/Library/Android/sdk"
yes | "$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager" --licenses
"$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager" "platform-tools" "platforms;android-36" "build-tools;36.1.0"

keytool -genkey -v -keystore "$HOME/.android/debug.keystore" -storepass android -alias androiddebugkey -keypass android -keyalg RSA -keysize 2048 -validity 10000

GODOT_VERSION="$(godot --version | sed -E 's/\.official.*//')"
curl -L -o /tmp/godot_templates.tpz "https://github.com/godotengine/godot/releases/download/${GODOT_VERSION%.stable}-stable/Godot_v${GODOT_VERSION%.stable}-stable_export_templates.tpz"
mkdir -p "$HOME/Library/Application Support/Godot/export_templates/$GODOT_VERSION"
unzip -j /tmp/godot_templates.tpz "templates/*" -d "$HOME/Library/Application Support/Godot/export_templates/$GODOT_VERSION"
```

Then open Godot once (`godot --editor`), go to Editor > Editor Settings > Export > Android, and
set "Android Sdk Path" to `$HOME/Library/Android/sdk` and "Java Sdk Path" to the output of
`brew --prefix openjdk@17`. Quit Godot to save `~/Library/Application Support/Godot/editor_settings-<version>.tres`.

### Windows PowerShell

```powershell
winget install --id Microsoft.OpenJDK.17 -e
New-Item -ItemType Directory -Force "$env:LOCALAPPDATA\Android\Sdk\cmdline-tools"
Invoke-WebRequest "https://dl.google.com/android/repository/commandlinetools-win-11076708_latest.zip" -OutFile "$env:TEMP\cmdline-tools.zip"
Expand-Archive "$env:TEMP\cmdline-tools.zip" -DestinationPath "$env:LOCALAPPDATA\Android\Sdk\cmdline-tools"
Rename-Item "$env:LOCALAPPDATA\Android\Sdk\cmdline-tools\cmdline-tools" "latest"

$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
& "$env:ANDROID_HOME\cmdline-tools\latest\bin\sdkmanager.bat" --licenses
& "$env:ANDROID_HOME\cmdline-tools\latest\bin\sdkmanager.bat" "platform-tools" "platforms;android-36" "build-tools;36.1.0"

keytool -genkey -v -keystore "$env:USERPROFILE\.android\debug.keystore" -storepass android -alias androiddebugkey -keypass android -keyalg RSA -keysize 2048 -validity 10000

$godotVersion = (godot --version) -replace '\.official.*',''
Invoke-WebRequest "https://github.com/godotengine/godot/releases/download/$($godotVersion.TrimEnd('.stable'))-stable/Godot_v$($godotVersion.TrimEnd('.stable'))-stable_export_templates.tpz" -OutFile "$env:TEMP\godot_templates.tpz"
New-Item -ItemType Directory -Force "$env:APPDATA\Godot\export_templates\$godotVersion"
Expand-Archive "$env:TEMP\godot_templates.tpz" -DestinationPath "$env:TEMP\godot_templates"
Copy-Item "$env:TEMP\godot_templates\templates\*" "$env:APPDATA\Godot\export_templates\$godotVersion"
```

Then open Godot once, go to Editor > Editor Settings > Export > Android, and set "Android Sdk
Path" to `%LOCALAPPDATA%\Android\Sdk` and "Java Sdk Path" to the JDK 17 install directory. Quit
Godot to save `%APPDATA%\Godot\editor_settings-<version>.tres`.

### Linux

```sh
sudo apt-get update
sudo apt-get install -y openjdk-17-jdk unzip
mkdir -p "$HOME/Android/Sdk/cmdline-tools"
curl -L -o /tmp/cmdline-tools.zip "https://dl.google.com/android/repository/commandlinetools-linux-11076708_latest.zip"
unzip -q /tmp/cmdline-tools.zip -d "$HOME/Android/Sdk/cmdline-tools"
mv "$HOME/Android/Sdk/cmdline-tools/cmdline-tools" "$HOME/Android/Sdk/cmdline-tools/latest"

export ANDROID_HOME="$HOME/Android/Sdk"
yes | "$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager" --licenses
"$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager" "platform-tools" "platforms;android-36" "build-tools;36.1.0"

keytool -genkey -v -keystore "$HOME/.android/debug.keystore" -storepass android -alias androiddebugkey -keypass android -keyalg RSA -keysize 2048 -validity 10000

GODOT_VERSION="$(godot --version | sed -E 's/\.official.*//')"
curl -L -o /tmp/godot_templates.tpz "https://github.com/godotengine/godot/releases/download/${GODOT_VERSION%.stable}-stable/Godot_v${GODOT_VERSION%.stable}-stable_export_templates.tpz"
mkdir -p "$HOME/.local/share/godot/export_templates/$GODOT_VERSION"
unzip -j /tmp/godot_templates.tpz "templates/*" -d "$HOME/.local/share/godot/export_templates/$GODOT_VERSION"
```

Then open Godot once (`godot --editor`), go to Editor > Editor Settings > Export > Android, and
set "Android Sdk Path" to `$HOME/Android/Sdk` and "Java Sdk Path" to the JDK 17 install path
(e.g. `/usr/lib/jvm/java-17-openjdk-amd64`). Quit Godot to save
`~/.config/godot/editor_settings-<version>.tres`.

## 4. Run it

From the `IBM` folder, on any OS:

```sh
cd IBM
python3 generate_sample_traces.py
python3 build_ibm.py
python3 -m pytest tests/
```

```powershell
cd IBM
py -3 generate_sample_traces.py
py -3 build_ibm.py
py -3 -m pytest tests/
```

To run one engine's probe directly instead of the full `generate_sample_traces.py` sweep, see
`algorithm3_unity/README.md`, `algorithm3_godot/README.md`, and `algorithm3_ue5/README.md`.
