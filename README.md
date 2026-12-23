# GK-995W Studio

Custom Windows desktop suite for the **Xtrike Me GK-995W** 68-key wireless/wired mechanical keyboard, styled in a dark ASUS ROG Armoury Crate theme.

## Features & Connection Modes

| Connection Mode | Hardware ID | Supported Features |
|---|---|---|
| **Wired USB-C** | `0x5566:0x000A` (Interface 2, `0xFF00`, 64B) | Full hardware RGB (`55 01 -> 55 05 -> 55 06 -> 55 02`), bidirectional Fn-key brightness/speed sync, Reactive Audio/Ambient Sync, Idle Sleep Dimmer, Key Remap, Fn Layers, Macros, Game Mode, Per-App Profiles, System Tray |
| **2.4GHz Dongle** | `0xA8A6:0x3353` (`GK-995W-RF`) | Key Remap, Fn Layers, Macros, Game Mode, Per-App Auto-Profiles, Suite Profiles, System Tray *(hardware RGB is wired-only; dongle does not implement `55 05`/`55 06`)* |
| **Bluetooth** | Windows Bluetooth HID | Key Remap, Fn Layers, Macros, Game Mode, Per-App Auto-Profiles, Suite Profiles, System Tray, and read-only Windows Bluetooth Battery `%` (when paired/active) |

> **Hardware Safety Guarantee:** GK-995W Studio uses **only** the verified 64-byte RGB lighting/status commands on Interface 2 (`55 01`, `55 05`, `55 06`, `55 02`). It contains **no** firmware-flash, bootloader, DFU, ISP, IAP, factory-reset, or `send_feature_report` commands.

---

## Option A: Quick Install (Standalone `.exe` — Recommended)

No Python installation is required to run the packaged app.

1. Double-click **`GK-995W Studio`** on your Desktop, or run:
   ```text
   d:\experimentkey\gk995w_studio\dist\GK-995W Studio.exe
   ```
2. If Windows Defender SmartScreen appears on first launch (because the `.exe` is unsigned), click **More info** → **Run anyway**.
3. The app starts with no console window and minimizes to the Windows System Tray when you close the window or click **To Tray**.

---

## Option B: Error-Free Install from Source (Python on Windows)

Follow these steps if you want to run or modify the Python source code directly:

### 1. Install Python 3.10+ (Windows 64-bit)
- Download Python from [python.org](https://www.python.org/downloads/windows/).
- During installation, make sure to check:
  - **Add python.exe to PATH**
  - **tcl/tk and IDLE** (included by default in the standard installer, required by CustomTkinter)

### 2. Create a Virtual Environment & Install Dependencies
Open **PowerShell** inside `d:\experimentkey\gk995w_studio` and run:

```powershell
cd d:\experimentkey\gk995w_studio
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

> **Note:** If PowerShell blocks `Activate.ps1` with an execution policy error, run:
> ```powershell
> Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
> .\.venv\Scripts\Activate.ps1
> ```

### 3. Launch from Source
```powershell
python main.py
```

---

## Option C: Rebuilding the Standalone `.exe`

1. **Close any running instance** of `GK-995W Studio.exe` (including from the Windows System Tray, or via PowerShell) so PyInstaller can overwrite the `.exe` without a `PermissionError`:
   ```powershell
   Stop-Process -Name "GK-995W Studio" -Force -ErrorAction SilentlyContinue
   ```
2. *(Optional)* Regenerate the ROG-themed icon:
   ```powershell
   python generate_icon.py
   ```
3. Build the single-file windowed executable using `python -m PyInstaller` (using `python -m` avoids `Scripts` PATH errors):
   ```powershell
   python -m PyInstaller --noconfirm --clean --onefile --windowed `
     --name "GK-995W Studio" `
     --icon "assets\app_icon.ico" `
     --add-data "assets\app_icon.ico;assets" `
     --collect-all customtkinter `
     --hidden-import hid `
     --hidden-import pystray._win32 `
     --hidden-import pycaw.pycaw `
     --hidden-import comtypes `
     --hidden-import comtypes.stream `
     main.py
   ```
4. The built executable will be created at:
   ```text
   d:\experimentkey\gk995w_studio\dist\GK-995W Studio.exe
   ```

---

## Data, Profiles & Logs Location

All user data is stored locally in:
```text
%APPDATA%\GK995WStudio\
├── profiles.json   # Saved lighting, remap, macro, and Game Mode profiles
├── settings.json   # Auto-sync, invert speed, idle dimmer, and per-app rules
└── app.log         # Startup, connection mode, and error diagnostics
```

---

## Troubleshooting Common Errors

- **`PermissionError: [WinError 5] Access is denied` when building:**
  `GK-995W Studio.exe` is still running in the System Tray. Right-click its tray icon → **Exit** (or run `Stop-Process -Name "GK-995W Studio" -Force`) before rebuilding.
- **`'pyinstaller' is not recognized`:**
  Always invoke it via `python -m PyInstaller ...` instead of bare `pyinstaller`.
- **`ModuleNotFoundError: No module named 'hid'` or `'customtkinter'`:**
  Ensure you activated `.venv` (or installed into the same `python` you use to run `main.py`) and ran `python -m pip install -r requirements.txt`.
- **`RGB WIRED-ONLY` shown on 2.4GHz Dongle or Bluetooth:**
  This is expected behavior. The `GK-995W-RF` (`0xA8A6:0x3353`) dongle does not respond to the wired `55 01 / 55 05 / 55 06` RGB protocol. Plug in the USB-C cable for hardware RGB control and Reactive Sync; Key Remaps, Macros, Game Mode, and Profiles work in all three modes.
- **Key remaps stuck / want to revert immediately:**
  Toggle **Pause Remaps** in the bottom-left sidebar or System Tray, or click **Reset Remaps** to clear all bindings.
