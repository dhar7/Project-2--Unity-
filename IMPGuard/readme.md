# Run IMPGuard

Open a terminal in this `IMPGuard` folder. The setup commands below create a local Python environment, install every required Python module, and then run IMPGuard against `packages_scanned.numbers`. Python 3.11 or newer is recommended for Apple Numbers workbook support.

## macOS

Run these commands from `IMPGuard`:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python measure.py --packages-in packages_scanned.numbers
```

## Linux

Install Python 3, pip, and the venv module with your distribution’s package manager if they are missing. For Ubuntu or Debian:

```sh
sudo apt-get update
sudo apt-get install -y python3 python3-venv python3-pip
```

Then, from `IMPGuard`:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python measure.py --packages-in packages_scanned.numbers
```

## Windows PowerShell

Install Python 3.11 or newer if needed. Open PowerShell in `IMPGuard`, then run:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe measure.py --packages-in packages_scanned.numbers
```

The `.numbers` reader is installed from `requirements.txt`; no manual workbook export is required. IMPGuard reports packages and evidence in the terminal and writes the next available `suspicious_candidates.csv` output file.

## Run only against a CSV input

If you have a validated CSV instead, pass its path with `--packages-in`:

```sh
.venv/bin/python measure.py --packages-in packages_scanned.csv
```

On Windows PowerShell, use:

```powershell
.\.venv\Scripts\python.exe measure.py --packages-in packages_scanned.csv
```

If starting from the repository root, first enter this folder with `cd IMPGuard`.
