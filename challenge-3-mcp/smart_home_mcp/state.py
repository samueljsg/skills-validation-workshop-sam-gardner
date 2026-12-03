"""Persistent JSON state store and append-only audit log for Gardner Smart Home."""

from __future__ import annotations

import copy
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
STATE_DIR = Path(os.getenv("SMART_HOME_STATE_DIR", PROJECT_ROOT / "state"))
STATE_FILE = STATE_DIR / "home_state.json"
ACTION_LOG_FILE = STATE_DIR / "action_log.jsonl"

HOME_LOCATION: dict[str, Any] = {
    "property_name": "Gardner Smart Home",
    "city": "Pflugerville",
    "state": "TX",
    "country": "US",
    "postal_code": "78660",
    "display_address": "Pflugerville, TX 78660",
    "latitude": 30.4394,
    "longitude": -97.6200,
    "timezone": "America/Chicago",
    "residents": ["person.sam", "person.lauren"],
}


def build_default_state() -> dict[str, Any]:
    """Return a fresh, realistic baseline state for Sam and Lauren's smart home."""
    return {
        "home_location": copy.deepcopy(HOME_LOCATION),
        "ev": {
            "vehicle_name": "Tesla Model Y Long Range",
            "battery_pct": 38,
            "battery_capacity_kwh": 75.0,
            "epa_range_miles": 300.0,
            "efficiency_mi_per_kwh": 4.0,
            "plugged_in": True,
            "charger_max_kw": 11.5,
            "charger_amps": 48,
            "breaker": "Breakers #14 / #16 (60A 240V)",
        },
        "entities": {
            # Household members (person)
            "person.sam": {
                "domain": "person",
                "area": "home",
                "friendly_name": "Sam",
                "state": "away",
                "attributes": {"notify_service": "notify.mobile_app_sam"},
            },
            "person.lauren": {
                "domain": "person",
                "area": "home",
                "friendly_name": "Lauren",
                "state": "home",
                "attributes": {"notify_service": "notify.mobile_app_lauren"},
            },
            # System modes (input_boolean)
            "input_boolean.guest_mode": {
                "domain": "input_boolean",
                "area": "home",
                "friendly_name": "Guest Mode",
                "state": "off",
                "attributes": {"description": "Pauses auto-arming and away thermostat setbacks"},
            },
            "input_boolean.vacation_mode": {
                "domain": "input_boolean",
                "area": "home",
                "friendly_name": "Vacation Mode",
                "state": "off",
                "attributes": {"description": "Eco climate, randomized lighting, away water valve"},
            },
            "input_boolean.movie_mode": {
                "domain": "input_boolean",
                "area": "living_room",
                "friendly_name": "Movie Mode",
                "state": "off",
                "attributes": {"description": "Dims living room to 10%, closes blinds"},
            },
            "input_boolean.quiet_hours": {
                "domain": "input_boolean",
                "area": "home",
                "friendly_name": "Quiet Hours",
                "state": "off",
                "attributes": {"schedule": "22:00-07:00"},
            },
            # Security, locks, covers, alarm
            "lock.front_door": {
                "domain": "lock",
                "area": "entryway",
                "friendly_name": "Front Door Lock (Schlage Encode Plus)",
                "state": "locked",
                "attributes": {"battery_pct": 84},
            },
            "lock.back_door": {
                "domain": "lock",
                "area": "exterior",
                "friendly_name": "Back Door Lock (Yale Assure Lock 2)",
                "state": "unlocked",
                "attributes": {"battery_pct": 76},
            },
            "lock.garage_entry_door": {
                "domain": "lock",
                "area": "mudroom",
                "friendly_name": "Garage Entry Door Lock (Yale Assure Lock 2)",
                "state": "locked",
                "attributes": {"battery_pct": 91},
            },
            "cover.garage_door": {
                "domain": "cover",
                "area": "garage",
                "friendly_name": "Garage Door Opener (Chamberlain + ratgdo)",
                "state": "open",
                "attributes": {
                    "ip": "192.168.1.45",
                    "optical_obstruction_sensor": False,
                    "safety_policy": "Must not auto-close unattended; requires visual check via camera.driveway",
                },
            },
            "cover.living_room_blinds": {
                "domain": "cover",
                "area": "living_room",
                "friendly_name": "Living Room Motorized Blinds (Lutron Serena)",
                "state": "open",
                "attributes": {"position_pct": 100},
            },
            "alarm_control_panel.home": {
                "domain": "alarm_control_panel",
                "area": "home",
                "friendly_name": "Home Security Alarm (Konnected)",
                "state": "disarmed",
                "attributes": {"supported_modes": ["disarmed", "armed_home", "armed_away"]},
            },
            # Outdoor lighting
            "light.front_porch": {
                "domain": "light",
                "area": "exterior",
                "friendly_name": "Front Porch Light",
                "state": "off",
                "attributes": {"brightness_pct": 0, "breaker": "#5"},
            },
            "light.garage_coach_lights": {
                "domain": "light",
                "area": "exterior",
                "friendly_name": "Garage Coach Lights",
                "state": "off",
                "attributes": {"brightness_pct": 0, "breaker": "#5"},
            },
            "light.driveway_floodlight": {
                "domain": "light",
                "area": "exterior",
                "friendly_name": "Driveway Floodlight",
                "state": "off",
                "attributes": {"brightness_pct": 0, "breaker": "#7"},
            },
            "light.back_patio_string": {
                "domain": "light",
                "area": "exterior",
                "friendly_name": "Back Patio String Lights",
                "state": "off",
                "attributes": {"brightness_pct": 0, "breaker": "#7"},
            },
            # Indoor lighting
            "light.living_room": {
                "domain": "light",
                "area": "living_room",
                "friendly_name": "Living Room Recessed Lights (Lutron Caseta)",
                "state": "on",
                "attributes": {"brightness_pct": 75},
            },
            "light.living_room_lamp": {
                "domain": "light",
                "area": "living_room",
                "friendly_name": "Living Room Floor Lamp",
                "state": "on",
                "attributes": {"brightness_pct": 60},
            },
            "light.kitchen_main": {
                "domain": "light",
                "area": "kitchen",
                "friendly_name": "Kitchen Overhead Lights",
                "state": "on",
                "attributes": {"brightness_pct": 80},
            },
            "light.hallway": {
                "domain": "light",
                "area": "hallway",
                "friendly_name": "Hallway Overhead Light",
                "state": "off",
                "attributes": {"brightness_pct": 0},
            },
            "light.office": {
                "domain": "light",
                "area": "office",
                "friendly_name": "Sam's Office Light",
                "state": "off",
                "attributes": {"brightness_pct": 0},
            },
            "light.guest_bedroom": {
                "domain": "light",
                "area": "guest_bedroom",
                "friendly_name": "Guest Bedroom Light",
                "state": "off",
                "attributes": {"brightness_pct": 0},
            },
            "light.garage_overhead": {
                "domain": "light",
                "area": "garage",
                "friendly_name": "Garage Shop Lights",
                "state": "on",
                "attributes": {"brightness_pct": 100},
            },
            # HVAC & Climate
            "climate.main_thermostat": {
                "domain": "climate",
                "area": "hallway",
                "friendly_name": "Main Thermostat (Ecobee Premium + Carrier Heat Pump)",
                "state": "cool",
                "attributes": {
                    "current_temperature_f": 76,
                    "target_temperature_f": 74,
                    "humidity_pct": 48,
                },
            },
            "climate.office_minisplit": {
                "domain": "climate",
                "area": "office",
                "friendly_name": "Office Mini-Split (Mitsubishi ESPHome)",
                "state": "off",
                "attributes": {
                    "current_temperature_f": 75,
                    "target_temperature_f": 72,
                },
            },
            # Energy, Solar & EV
            "sensor.solar_production_w": {
                "domain": "sensor",
                "area": "exterior",
                "friendly_name": "Enphase IQ8M Solar Production",
                "state": "4820",
                "attributes": {"unit": "W", "array_kw": 8.4},
            },
            "sensor.grid_import_w": {
                "domain": "sensor",
                "area": "garage",
                "friendly_name": "Emporia Vue 3 Net Grid Power",
                "state": "-1650",
                "attributes": {"unit": "W", "note": "Negative means exporting surplus to grid"},
            },
            "sensor.ev_charger_power_w": {
                "domain": "sensor",
                "area": "garage",
                "friendly_name": "Tesla Wall Connector Power",
                "state": "0",
                "attributes": {"unit": "W", "ip": "192.168.1.49"},
            },
            "switch.ev_charger_enable": {
                "domain": "switch",
                "area": "garage",
                "friendly_name": "EV Charger Enable (Tesla Wall Connector Gen 3)",
                "state": "off",
                "attributes": {
                    "off_peak_window": "23:00-06:00 ($0.09/kWh)",
                    "peak_lockout_window": "16:00-20:00 weekdays ($0.34/kWh)",
                },
            },
            # Plumbing & safety sensors
            "valve.main_water_shutoff": {
                "domain": "valve",
                "area": "basement",
                "friendly_name": "Moen Flo Main Water Shutoff",
                "state": "open",
                "attributes": {"mode": "home", "flow_gpm": 0.0},
            },
            "binary_sensor.kitchen_sink_leak": {
                "domain": "binary_sensor",
                "area": "kitchen",
                "friendly_name": "Kitchen Under-Sink Leak Sensor",
                "state": "dry",
                "attributes": {"device_class": "moisture"},
            },
            "binary_sensor.laundry_leak": {
                "domain": "binary_sensor",
                "area": "laundry",
                "friendly_name": "Laundry Floor Leak Sensor",
                "state": "dry",
                "attributes": {"device_class": "moisture"},
            },
        },
    }


def load_state(state_file: Path | None = None) -> dict[str, Any]:
    """Load persisted state from disk, initializing defaults on first run."""
    path = state_file or STATE_FILE
    if not path.exists():
        state = build_default_state()
        save_state(state, path)
        return state
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_state(state: dict[str, Any], state_file: Path | None = None) -> None:
    """Persist smart home state atomically to JSON."""
    path = state_file or STATE_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    with tmp_path.open("w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)
    tmp_path.replace(path)


def append_action_log(
    entry: dict[str, Any],
    log_file: Path | None = None,
) -> dict[str, Any]:
    """Append a timestamped audit entry to action_log.jsonl."""
    path = log_file or ACTION_LOG_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        **entry,
    }
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")
    return record


def read_action_log(
    limit: int = 10,
    log_file: Path | None = None,
) -> list[dict[str, Any]]:
    """Read the most recent audit log entries (newest first)."""
    path = log_file or ACTION_LOG_FILE
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    entries = [json.loads(line) for line in lines if line.strip()]
    return list(reversed(entries[-max(1, limit) :]))


def reset_state(
    state_file: Path | None = None,
    log_file: Path | None = None,
) -> dict[str, Any]:
    """Reset the smart home to baseline state and clear the action log."""
    state = build_default_state()
    save_state(state, state_file)
    log_path = log_file or ACTION_LOG_FILE
    if log_path.exists():
        log_path.unlink()
    return state
