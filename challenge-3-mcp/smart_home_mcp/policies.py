"""Safety guardrails, utility TOU rate logic, and EV trip calculations."""

from __future__ import annotations

import os
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

OFF_PEAK_RATE = 0.09  # 23:00 - 06:00
PEAK_RATE = 0.34      # 16:00 - 20:00 weekdays
STANDARD_RATE = 0.14  # All other times

HOME_TZ = ZoneInfo("America/Chicago")

INTERIOR_LIGHT_IDS = {
    "light.living_room",
    "light.living_room_lamp",
    "light.kitchen_main",
    "light.hallway",
    "light.office",
    "light.guest_bedroom",
}


def resolve_local_time(simulated_time: str = "") -> tuple[int, int, bool]:
    """Return (hour, minute, is_weekday) in Pflugerville local time.

    Supports an explicit `simulated_time` ("HH:MM") or SMART_HOME_SIMULATED_TIME
    env var so Peak-Window / Quiet-Hours policies can be reliably demonstrated.
    """
    raw = (simulated_time or os.getenv("SMART_HOME_SIMULATED_TIME", "")).strip()
    now = datetime.now(HOME_TZ)
    is_weekday = now.weekday() < 5
    if raw:
        parts = raw.split(":")
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            hour = int(parts[0]) % 24
            minute = int(parts[1]) % 60
            # Treat simulated time as a weekday so peak-window demos work any day.
            return hour, minute, True
    return now.hour, now.minute, is_weekday


def get_tou_rate_info(simulated_time: str = "") -> dict[str, Any]:
    """Determine the current utility Time-of-Use pricing tier."""
    hour, minute, is_weekday = resolve_local_time(simulated_time)
    time_str = f"{hour:02d}:{minute:02d}"

    if hour >= 23 or hour < 6:
        tier = "off_peak"
        rate = OFF_PEAK_RATE
        ev_allowed = True
        note = "Off-Peak window (23:00-06:00): optimal time for EV charging."
    elif is_weekday and 16 <= hour < 20:
        tier = "peak"
        rate = PEAK_RATE
        ev_allowed = False
        note = (
            "Weekday Peak Lockout window (16:00-20:00 at $0.34/kWh). "
            "EV charging is blocked unless manually overridden."
        )
    else:
        tier = "standard"
        rate = STANDARD_RATE
        ev_allowed = True
        note = "Standard TOU tier ($0.14/kWh). Off-Peak ($0.09/kWh) begins at 23:00."

    return {
        "local_time": time_str,
        "timezone": "America/Chicago",
        "is_weekday": is_weekday,
        "tier": tier,
        "rate_usd_per_kwh": rate,
        "ev_charging_allowed_by_policy": ev_allowed,
        "note": note,
    }


def get_people_home(state: dict[str, Any]) -> list[str]:
    """Return entity IDs of household members currently marked as 'home'."""
    entities = state.get("entities", {})
    return [
        eid
        for eid, info in entities.items()
        if info.get("domain") == "person" and info.get("state") == "home"
    ]


def is_guest_mode_on(state: dict[str, Any]) -> bool:
    """Return True if input_boolean.guest_mode is currently on."""
    return state.get("entities", {}).get("input_boolean.guest_mode", {}).get("state") == "on"


def is_quiet_hours_active(state: dict[str, Any], simulated_time: str = "") -> bool:
    """Return True if quiet hours helper is ON or local time is 22:00-07:00."""
    if state.get("entities", {}).get("input_boolean.quiet_hours", {}).get("state") == "on":
        return True
    hour, _, _ = resolve_local_time(simulated_time)
    return hour >= 22 or hour < 7


def check_control_guardrails(
    state: dict[str, Any],
    entity_id: str,
    action: str,
    confirm_override: bool = False,
    simulated_time: str = "",
) -> dict[str, Any] | None:
    """Validate a requested device mutation against Gardner Smart Home policies.

    Returns a structured block dict if disallowed, or None if permitted.
    """
    action_norm = action.lower().strip()

    # 1. Garage door safety policy (no optical obstruction sensor)
    if entity_id == "cover.garage_door" and action_norm == "close" and not confirm_override:
        return {
            "status": "blocked",
            "policy": "garage_door_safety_guardrail",
            "reason": (
                "Blocked: cover.garage_door has no optical obstruction sensor wired into "
                "Home Assistant. Unattended closing is prohibited by household safety policy."
            ),
            "recommended_next_step": (
                "Send an actionable notification with a camera.driveway snapshot to Sam or Lauren, "
                "or re-invoke with confirm_override=True after visual confirmation that the doorway is clear."
            ),
        }

    # 2. Presence & Guest Mode guardrail for arming away
    if entity_id == "alarm_control_panel.home" and action_norm == "arm_away" and not confirm_override:
        people_home = get_people_home(state)
        guest_on = is_guest_mode_on(state)
        if people_home or guest_on:
            reasons = []
            if people_home:
                reasons.append(f"household member(s) still home: {', '.join(people_home)}")
            if guest_on:
                reasons.append("input_boolean.guest_mode is ON")
            return {
                "status": "blocked",
                "policy": "presence_and_guest_mode_guardrail",
                "reason": (
                    f"Blocked: Cannot arm alarm_control_panel.home to armed_away because "
                    f"{' and '.join(reasons)}."
                ),
                "recommended_next_step": (
                    "Use action='arm_home' instead, or wait until zone.home count is 0 and Guest Mode is off."
                ),
            }

    # 3. Guest Mode protection on protected interior lights
    if (
        entity_id in {"light.living_room", "light.hallway", "light.guest_bedroom"}
        and action_norm == "turn_off"
        and is_guest_mode_on(state)
        and not confirm_override
    ):
        return {
            "status": "blocked",
            "policy": "guest_mode_lighting_guardrail",
            "reason": (
                f"Blocked: input_boolean.guest_mode is ON, which keeps {entity_id} available "
                "for overnight guests."
            ),
            "recommended_next_step": "Disable Guest Mode first or pass confirm_override=True.",
        }

    # 4. Peak-Window EV Charging Lockout (16:00-20:00 weekdays, $0.34/kWh)
    if entity_id == "switch.ev_charger_enable" and action_norm == "turn_on" and not confirm_override:
        tou = get_tou_rate_info(simulated_time)
        if not tou["ev_charging_allowed_by_policy"]:
            return {
                "status": "blocked",
                "policy": "peak_window_ev_lockout",
                "reason": (
                    f"Blocked: Current local time is {tou['local_time']} ({tou['tier']} tier at "
                    f"${tou['rate_usd_per_kwh']:.2f}/kWh). Peak-window EV charging (16:00-20:00 weekdays) "
                    "is locked out by household energy policy."
                ),
                "recommended_next_step": (
                    "Wait until Off-Peak (23:00 at $0.09/kWh) or pass confirm_override=True "
                    "for a manual 'Charge Now Override'."
                ),
            }

    return None


def calculate_ev_trip_readiness(
    state: dict[str, Any],
    round_trip_miles: float,
    reserve_pct: int = 15,
) -> dict[str, Any]:
    """Evaluate EV range sufficiency, charging duration, and Off-Peak vs. Peak cost."""
    ev = state["ev"]
    capacity_kwh = float(ev["battery_capacity_kwh"])
    current_pct = float(ev["battery_pct"])
    efficiency = float(ev["efficiency_mi_per_kwh"])
    charger_kw = float(ev["charger_max_kw"])

    current_kwh = capacity_kwh * (current_pct / 100.0)
    current_range_mi = current_kwh * efficiency
    reserve_kwh = capacity_kwh * (reserve_pct / 100.0)
    usable_kwh = max(0.0, current_kwh - reserve_kwh)
    usable_range_mi = usable_kwh * efficiency

    trip_kwh = round_trip_miles / efficiency
    needed_total_kwh = trip_kwh + reserve_kwh
    deficit_kwh = max(0.0, needed_total_kwh - current_kwh)

    exceeds_full_battery = needed_total_kwh > capacity_kwh
    charge_to_kwh = min(capacity_kwh, needed_total_kwh)
    home_charge_kwh = max(0.0, charge_to_kwh - current_kwh)
    home_charge_minutes = round((home_charge_kwh / charger_kw) * 60) if home_charge_kwh > 0 else 0
    target_soc_pct = round((charge_to_kwh / capacity_kwh) * 100, 1)

    off_peak_cost = round(home_charge_kwh * OFF_PEAK_RATE, 2)
    peak_cost = round(home_charge_kwh * PEAK_RATE, 2)
    savings = round(peak_cost - off_peak_cost, 2)

    can_complete_now = deficit_kwh == 0.0
    if can_complete_now:
        recommendation = (
            f"Ready to go! Current range ({current_range_mi:.0f} mi) covers the "
            f"{round_trip_miles:.1f} mi round trip while keeping at least {reserve_pct}% reserve."
        )
    elif exceeds_full_battery:
        recommendation = (
            f"Round trip ({round_trip_miles:.1f} mi) exceeds a single full charge with a "
            f"{reserve_pct}% reserve. Charge to 100% at home ({home_charge_minutes} min at 11.5 kW, "
            f"${off_peak_cost:.2f} off-peak) AND plan a fast-charging stop near the destination."
        )
    else:
        recommendation = (
            f"Needs a home top-up of {home_charge_kwh:.1f} kWh (to {target_soc_pct:.0f}% SoC, "
            f"~{home_charge_minutes} min on the 48A Tesla Wall Connector). "
            f"Off-Peak cost: ${off_peak_cost:.2f} vs Peak: ${peak_cost:.2f} (saves ${savings:.2f})."
        )

    return {
        "vehicle": ev["vehicle_name"],
        "plugged_in": ev["plugged_in"],
        "current_battery_pct": current_pct,
        "current_range_miles": round(current_range_mi, 1),
        "usable_range_with_reserve_miles": round(usable_range_mi, 1),
        "round_trip_miles": round(round_trip_miles, 1),
        "reserve_pct": reserve_pct,
        "can_complete_without_charging": can_complete_now,
        "requires_en_route_fast_charger": exceeds_full_battery,
        "home_top_up_kwh": round(home_charge_kwh, 2),
        "target_battery_pct": target_soc_pct,
        "estimated_home_charge_minutes_at_11_5kw": home_charge_minutes,
        "estimated_cost_off_peak_usd": off_peak_cost,
        "estimated_cost_peak_usd": peak_cost,
        "off_peak_savings_usd": savings,
        "recommendation": recommendation,
    }
