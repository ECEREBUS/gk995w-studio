# GK-995W Studio (`v1.0.0`)

Flagship Windows desktop suite for the **Xtrike Me GK-995W** 68-key mechanical keyboard, styled in a matte-dark **ASUS ROG Armoury Crate** theme with an interactive top-down 68-key visual keyboard.

## Feature Matrix by Connection Mode

| Feature | Wired USB-C (`0x5566:0x000A` IF2) | 2.4GHz Dongle (`0xA8A6:0x3353`) | Bluetooth (Windows HID) |
|---|:---:|:---:|:---:|
| **Hardware RGB (`55 01/05/06/02`)** | Full | Wired-only | Wired-only |
| **Fn-Key Brightness/Speed Sync** | Bidirectional (1.5s) | — | — |
| **Screen Eyedropper** | Yes (Solid RGB) | Preview only | Preview only |
| **Reactive RGB (Audio / Ambient / CPU Temp)** | Yes | — | — |
| **Idle Sleep Dimmer** | Yes | — | — |
| **Battery Indicator** | `CHARGING` | `N/A (2.4G)` | Native Windows BT `%` |
| **Key Remap & Fn Custom Layers** | Yes | Yes | Yes |
| **Macro Studio (Record / Hold / Toggle)** | Yes | Yes | Yes |
| **Game Mode (Win / Alt+Tab / Alt+Esc)** | Yes | Yes | Yes |
| **Per-App Auto-Profiles + Auto Restore** | Yes | Yes | Yes |
| **Global Hotkeys & OSD Toast** | Yes | Yes | Yes |
| **Export / Import JSON Backup** | Yes | Yes | Yes |
| **Auto-Start with Windows (OFF by default)** | Yes | Yes | Yes |
| **System Tray (`pystray`)** | Yes | Yes | Yes |

> **Hardware Safety Guarantee:** GK-995W Studio uses **only** the verified 64-byte RGB commands on Wired Interface 2 (`55 01`, `55 05`, `55 06`, `55 02`). It contains **no** firmware-flash, bootloader, DFU, ISP, IAP, factory-reset, or `send_feature_report` commands.

---

## Option A: Windows Installer (Recommended)

Run `release\GK-995W-Studio-Setup-1.0.0.exe` to install **GK-995W Studio**, Start Menu shortcuts, optional Desktop shortcut, and clean uninstaller.

## Option B: Standalone Portable `.exe`

Run `dist\GK-995W Studio.exe` directly with no Python installation required. If Windows SmartScreen appears, click **More info** → **Run anyway**.

## Option C: Install & Run from Source (Python 3.10+)

```powershell
cd d:\experimentkey\gk995w_studio
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python main.py
```

If PowerShell blocks `Activate.ps1`, run:
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

## Rebuilding `.exe` & Installer

1. Close any running `GK-995W Studio.exe` (including from the System Tray):
   ```powershell
   Stop-Process -Name "GK-995W Studio" -Force -ErrorAction SilentlyContinue
   ```
2. Build standalone `.exe`:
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
3. Compile Inno Setup installer:
   ```powershell
   & "C:\Program Files\Inno Setup 7\ISCC.exe" "installer.iss"
   ```

## Local Data Location
All settings, profiles, and logs are stored in `%APPDATA%\GK995WStudio\` (`profiles.json`, `settings.json`, `app.log`).

## Author
Created and maintained by **Daniyal Tariq** (2026).
