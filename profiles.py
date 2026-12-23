# -----------------------------------------------------------------------------
# Project : GK-995W Studio
# Author  : Daniyal Tariq
# Year    : 2026
# Desc    : Control software for the Xtrike Me GK-995W (Wired / 2.4GHz / BT)
# -----------------------------------------------------------------------------

"""
Local JSON profile and settings storage + resource/log path helpers
for GK-995W Studio.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
import os
from pathlib import Path
import sys
from typing import Any


def get_data_dir() -> Path:
    """Return %APPDATA%\\GK995WStudio (or ~/.gk995w_studio), creating it if needed."""
    appdata = os.environ.get("APPDATA")
    base = Path(appdata) if appdata else Path.home() / ".gk995w_studio"
    data_dir = base / "GK995WStudio" if appdata else base
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def get_profiles_path() -> Path:
    return get_data_dir() / "profiles.json"


def get_settings_path() -> Path:
    return get_data_dir() / "settings.json"


def get_log_path() -> Path:
    return get_data_dir() / "app.log"


def resource_path(rel_path: str) -> Path:
    """Resolve bundled asset path whether running from source or PyInstaller."""
    meipass = getattr(sys, "_MEIPASS", None)
    base = Path(meipass) if meipass else Path(__file__).resolve().parent
    return base / rel_path


@dataclass
class LightingProfile:
    name: str
    mode_id: int
    r: int
    g: int
    b: int
    brightness: int
    speed: int
    auto_color: bool
    remaps_base: dict[str, dict[str, str]] = field(default_factory=dict)
    remaps_layer2: dict[str, dict[str, str]] = field(default_factory=dict)
    layer_trigger_key: str = "CapsLock"
    layer_trigger_mode: str = "hold"
    macros: list[dict[str, Any]] = field(default_factory=list)
    game_mode: bool = False


DEFAULT_PROFILES: list[LightingProfile] = [
    LightingProfile("Cyber Sky", 0x06, 56, 189, 248, 255, 1, False),
    LightingProfile("Neon Purple", 0x06, 168, 85, 247, 255, 1, False),
    LightingProfile("Rainbow Wave", 0x00, 255, 0, 255, 255, 3, True),
]


class ProfileStore:
    """Reads and writes full suite profiles to a local JSON file."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or get_profiles_path()

    def load_all(self) -> list[LightingProfile]:
        if not self.path.exists():
            self._write_all(DEFAULT_PROFILES)
            return [LightingProfile(**asdict(p)) for p in DEFAULT_PROFILES]

        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            items = raw.get("profiles", []) if isinstance(raw, dict) else []
            profiles: list[LightingProfile] = []
            for item in items:
                if not isinstance(item, dict) or not item.get("name"):
                    continue
                profiles.append(
                    LightingProfile(
                        name=str(item["name"]).strip(),
                        mode_id=int(item.get("mode_id", 0x06)),
                        r=int(item.get("r", 56)),
                        g=int(item.get("g", 189)),
                        b=int(item.get("b", 248)),
                        brightness=int(item.get("brightness", 255)),
                        speed=max(1, min(5, int(item.get("speed", 1)))),
                        auto_color=bool(item.get("auto_color", False)),
                        remaps_base=dict(item.get("remaps_base") or {}),
                        remaps_layer2=dict(item.get("remaps_layer2") or {}),
                        layer_trigger_key=str(item.get("layer_trigger_key", "CapsLock")),
                        layer_trigger_mode=str(item.get("layer_trigger_mode", "hold")),
                        macros=list(item.get("macros") or []),
                        game_mode=bool(item.get("game_mode", False)),
                    )
                )
            return profiles
        except (OSError, ValueError, TypeError):
            return [LightingProfile(**asdict(p)) for p in DEFAULT_PROFILES]

    def save(self, profile: LightingProfile) -> list[LightingProfile]:
        clean_name = profile.name.strip()
        if not clean_name:
            raise ValueError("Profile name cannot be empty.")

        updated = LightingProfile(
            name=clean_name,
            mode_id=profile.mode_id,
            r=profile.r,
            g=profile.g,
            b=profile.b,
            brightness=profile.brightness,
            speed=profile.speed,
            auto_color=profile.auto_color,
            remaps_base=dict(profile.remaps_base),
            remaps_layer2=dict(profile.remaps_layer2),
            layer_trigger_key=profile.layer_trigger_key,
            layer_trigger_mode=profile.layer_trigger_mode,
            macros=list(profile.macros),
            game_mode=profile.game_mode,
        )

        profiles = self.load_all()
        replaced = False
        new_list: list[LightingProfile] = []
        for p in profiles:
            if p.name.lower() == clean_name.lower():
                new_list.append(updated)
                replaced = True
            else:
                new_list.append(p)
        if not replaced:
            new_list.append(updated)

        self._write_all(new_list)
        return new_list

    def delete(self, name: str) -> list[LightingProfile]:
        target = name.strip().lower()
        profiles = [p for p in self.load_all() if p.name.lower() != target]
        self._write_all(profiles)
        return profiles

    def _write_all(self, profiles: list[LightingProfile]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"profiles": [asdict(p) for p in profiles]}
        tmp_path = self.path.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp_path.replace(self.path)


@dataclass
class AppSettings:
    auto_sync_hw: bool = True
    invert_speed: bool = False
    app_rules: list[dict[str, str]] = field(default_factory=list)
    idle_dim_enabled: bool = False
    idle_minutes: int = 5
    idle_brightness: int = 0
    autostart_enabled: bool = False
    default_profile: str = ""
    hotkey_cycle_profile: str = "Ctrl+Alt+L"
    hotkey_toggle_gamemode: str = "Ctrl+Alt+G"
    theme: str = "dark"


class SettingsStore:
    """Persists global application settings to settings.json."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or get_settings_path()

    def load(self) -> AppSettings:
        if not self.path.exists():
            return AppSettings()
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return AppSettings()
            return AppSettings(
                auto_sync_hw=bool(raw.get("auto_sync_hw", True)),
                invert_speed=bool(raw.get("invert_speed", False)),
                app_rules=list(raw.get("app_rules") or []),
                idle_dim_enabled=bool(raw.get("idle_dim_enabled", False)),
                idle_minutes=max(1, min(120, int(raw.get("idle_minutes", 5)))),
                idle_brightness=max(0, min(255, int(raw.get("idle_brightness", 0)))),
                autostart_enabled=bool(raw.get("autostart_enabled", False)),
                default_profile=str(raw.get("default_profile", "")),
                hotkey_cycle_profile=str(raw.get("hotkey_cycle_profile", "Ctrl+Alt+L")),
                hotkey_toggle_gamemode=str(raw.get("hotkey_toggle_gamemode", "Ctrl+Alt+G")),
                theme="light" if str(raw.get("theme", "dark")).lower() == "light" else "dark",
            )
        except (OSError, ValueError, TypeError):
            return AppSettings()

    def save(self, settings: AppSettings) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self.path.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(asdict(settings), indent=2), encoding="utf-8")
        tmp_path.replace(self.path)


def export_backup(
    dest_path: Path, profile_store: ProfileStore, settings: AppSettings
) -> None:
    """Export all profiles and global settings to a single JSON backup file."""
    payload = {
        "version": "1.0.0",
        "profiles": [asdict(p) for p in profile_store.load_all()],
        "settings": asdict(settings),
    }
    dest_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def import_backup(
    src_path: Path, profile_store: ProfileStore, settings_store: SettingsStore
) -> tuple[list[LightingProfile], AppSettings]:
    """Import profiles and settings from a JSON backup file."""
    raw = json.loads(src_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Invalid backup JSON format.")

    raw_profiles = raw.get("profiles")
    if isinstance(raw_profiles, list):
        loaded_profs: list[LightingProfile] = []
        for item in raw_profiles:
            if not isinstance(item, dict) or not item.get("name"):
                continue
            loaded_profs.append(
                LightingProfile(
                    name=str(item["name"]).strip(),
                    mode_id=int(item.get("mode_id", 0x06)),
                    r=int(item.get("r", 255)),
                    g=int(item.get("g", 26)),
                    b=int(item.get("b", 45)),
                    brightness=int(item.get("brightness", 255)),
                    speed=max(1, min(5, int(item.get("speed", 1)))),
                    auto_color=bool(item.get("auto_color", False)),
                    remaps_base=dict(item.get("remaps_base") or {}),
                    remaps_layer2=dict(item.get("remaps_layer2") or {}),
                    layer_trigger_key=str(item.get("layer_trigger_key", "CapsLock")),
                    layer_trigger_mode=str(item.get("layer_trigger_mode", "hold")),
                    macros=list(item.get("macros") or []),
                    game_mode=bool(item.get("game_mode", False)),
                )
            )
        profile_store._write_all(loaded_profs)

    raw_settings = raw.get("settings")
    if isinstance(raw_settings, dict):
        settings = AppSettings(
            auto_sync_hw=bool(raw_settings.get("auto_sync_hw", True)),
            invert_speed=bool(raw_settings.get("invert_speed", False)),
            app_rules=list(raw_settings.get("app_rules") or []),
            idle_dim_enabled=bool(raw_settings.get("idle_dim_enabled", False)),
            idle_minutes=max(1, min(120, int(raw_settings.get("idle_minutes", 5)))),
            idle_brightness=max(0, min(255, int(raw_settings.get("idle_brightness", 0)))),
            autostart_enabled=bool(raw_settings.get("autostart_enabled", False)),
            default_profile=str(raw_settings.get("default_profile", "")),
            hotkey_cycle_profile=str(raw_settings.get("hotkey_cycle_profile", "Ctrl+Alt+L")),
            hotkey_toggle_gamemode=str(raw_settings.get("hotkey_toggle_gamemode", "Ctrl+Alt+G")),
            theme="light" if str(raw_settings.get("theme", "dark")).lower() == "light" else "dark",
        )
        settings_store.save(settings)

    return profile_store.load_all(), settings_store.load()
