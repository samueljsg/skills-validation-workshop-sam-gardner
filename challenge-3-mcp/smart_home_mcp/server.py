"""Custom FastMCP server exposing Gardner Smart Home live telemetry & controls."""

from __future__ import annotations

import json
from typing import Any

from mcp.server.fastmcp import FastMCP

from smart_home_mcp.policies import (
    INTERIOR_LIGHT_IDS,
    calculate_ev_trip_readiness,
    check_control_guardrails,
    get_people_home,
    get_tou_rate_info,
    is_guest_mode_on,
    is_quiet_hours_active,
)
from smart_home_mcp.state import (
    append_action_log,
    load_state,
    read_action_log,
    reset_state,
    save_state,
)

mcp = FastMCP("gardner-smart-home-mcp")


def _dump(payload: dict[str, Any] | list[Any]) -> str:
    return json.dumps(payload, indent=2)


# ---------------------------------------------------------------------------
# MCP Resources
# ---------------------------------------------------------------------------


@mcp.resource("smart-home://location")
def resource_home_location() -> str:
    """Home location coordinates and metadata for Pflugerville, TX."""
    state = load_state()
    return _dump(state["home_location"])


@mcp.resource("smart-home://policies")
def resource_home_policies() -> str:
    """Active Gardner Smart Home safety, presence, and energy policies."""
    return _dump(
        {
            "garage_door_safety": (
                "cover.garage_door has no optical obstruction sensor; unattended closing "
                "is blocked unless confirm_override=True after visual check via camera.driveway."
            ),
            "presence_and_guest_mode": (
                "Do not arm alarm_control_panel.home to armed_away or shut off guest-protected "
                "interior lights while person.sam or person.lauren is home or guest_mode is on."
            ),
            "ev_tou_charging": (
                "Off-Peak 23:00-06:00 ($0.09/kWh). Weekday Peak Lockout 16:00-20:00 ($0.34/kWh) "
                "blocks switch.ev_charger_enable unless confirm_override=True."
            ),
            "quiet_hours": (
                "22:00-07:00 or input_boolean.quiet_hours=on suppresses normal-priority notifications."
            ),
        }
    )


# ---------------------------------------------------------------------------
# MCP Tools — Read / Telemetry
# ---------------------------------------------------------------------------


@mcp.tool()
def get_home_location() -> str:
    """Return the Gardner Smart Home location, coordinates (Pflugerville, TX), and timezone.

    Use this before calling OpenStreetMap/OSRM routing or nearby-place tools so routes
    start or end at Sam and Lauren's home coordinates.
    """
    state = load_state()
    return _dump(state["home_location"])


@mcp.tool()
def list_entities(domain: str = "", area: str = "") -> str:
    """List live Gardner Smart Home entities, optionally filtered by domain and/or area.

    Args:
        domain: Optional Home Assistant domain (e.g. 'light', 'lock', 'cover', 'climate',
            'alarm_control_panel', 'sensor', 'switch', 'valve', 'person', 'input_boolean').
        area: Optional area name (e.g. 'garage', 'exterior', 'living_room', 'kitchen',
            'hallway', 'office', 'guest_bedroom', 'entryway', 'mudroom', 'basement', 'home').
    """
    state = load_state()
    domain_f = domain.strip().lower()
    area_f = area.strip().lower()
    results = []
    for entity_id, info in state["entities"].items():
        if domain_f and info.get("domain", "").lower() != domain_f:
            continue
        if area_f and info.get("area", "").lower() != area_f:
            continue
        results.append(
            {
                "entity_id": entity_id,
                "friendly_name": info["friendly_name"],
                "domain": info["domain"],
                "area": info["area"],
                "state": info["state"],
                "attributes": info.get("attributes", {}),
            }
        )
    return _dump({"count": len(results), "entities": results})


@mcp.tool()
def get_security_status() -> str:
    """Return consolidated security posture: locks, garage door, alarm, leaks, and presence."""
    state = load_state()
    entities = state["entities"]

    locks = {
        eid: info["state"]
        for eid, info in entities.items()
        if info["domain"] == "lock"
    }
    leaks = {
        eid: info["state"]
        for eid, info in entities.items()
        if info["domain"] == "binary_sensor"
    }
    people = {
        eid: info["state"]
        for eid, info in entities.items()
        if info["domain"] == "person"
    }
    modes = {
        eid: info["state"]
        for eid, info in entities.items()
        if info["domain"] == "input_boolean"
    }

    alerts = []
    for eid, lock_state in locks.items():
        if lock_state != "locked":
            alerts.append(f"{eid} is {lock_state}")
    if entities["cover.garage_door"]["state"] != "closed":
        alerts.append(
            "cover.garage_door is open (note: no optical obstruction sensor; "
            "requires visual check via camera.driveway before closing)"
        )
    for eid, leak_state in leaks.items():
        if leak_state != "dry":
            alerts.append(f"LEAK DETECTED at {eid}: {leak_state}")

    return _dump(
        {
            "alarm_state": entities["alarm_control_panel.home"]["state"],
            "garage_door_state": entities["cover.garage_door"]["state"],
            "main_water_valve": entities["valve.main_water_shutoff"]["state"],
            "locks": locks,
            "leak_sensors": leaks,
            "presence": people,
            "modes": modes,
            "attention_items": alerts,
        }
    )


@mcp.tool()
def get_energy_and_ev_status(simulated_time: str = "") -> str:
    """Return live Enphase solar, grid import/export, Tesla Wall Connector, EV SoC, and TOU tier.

    Args:
        simulated_time: Optional 24h local time 'HH:MM' (e.g. '17:30') to evaluate TOU policy.
    """
    state = load_state()
    entities = state["entities"]
    ev = state["ev"]
    tou = get_tou_rate_info(simulated_time)
    current_range_mi = round(
        ev["battery_capacity_kwh"] * (ev["battery_pct"] / 100.0) * ev["efficiency_mi_per_kwh"],
        1,
    )

    return _dump(
        {
            "solar_production_w": int(entities["sensor.solar_production_w"]["state"]),
            "grid_import_w": int(entities["sensor.grid_import_w"]["state"]),
            "ev_charger_enabled": entities["switch.ev_charger_enable"]["state"] == "on",
            "ev_charger_power_w": int(entities["sensor.ev_charger_power_w"]["state"]),
            "ev": {
                **ev,
                "estimated_range_miles": current_range_mi,
            },
            "utility_tou": tou,
        }
    )


# ---------------------------------------------------------------------------
# MCP Tools — Write / Policy-Enforced Controls
# ---------------------------------------------------------------------------


@mcp.tool()
def control_entity(
    entity_id: str,
    action: str,
    value: str = "",
    confirm_override: bool = False,
    simulated_time: str = "",
) -> str:
    """Control a Gardner Smart Home entity with safety, presence, and TOU guardrails enforced.

    Args:
        entity_id: Exact Home Assistant entity ID (e.g. 'light.front_porch',
            'climate.main_thermostat', 'lock.back_door', 'cover.garage_door',
            'alarm_control_panel.home', 'switch.ev_charger_enable').
        action: Action to perform:
            - lights/switches: 'turn_on', 'turn_off' (optional brightness 0-100 in value)
            - locks: 'lock', 'unlock'
            - covers: 'open', 'close'
            - climate: 'set_temperature' (value='70'), 'set_mode' (value='cool'|'heat'|'off')
            - alarm: 'arm_home', 'arm_away', 'disarm'
            - valve: 'open', 'close'
        value: Optional parameter (e.g. temperature in F, brightness %, or climate mode).
        confirm_override: Explicit human confirmation override for blocked safety/cost policies.
        simulated_time: Optional 24h local time 'HH:MM' for testing TOU policy.
    """
    state = load_state()
    entities = state["entities"]
    if entity_id not in entities:
        return _dump({"status": "error", "reason": f"Unknown entity_id: {entity_id}"})

    blocked = check_control_guardrails(
        state=state,
        entity_id=entity_id,
        action=action,
        confirm_override=confirm_override,
        simulated_time=simulated_time,
    )
    if blocked is not None:
        append_action_log(
            {
                "tool": "control_entity",
                "entity_id": entity_id,
                "action": action,
                "result": "blocked",
                "policy": blocked["policy"],
                "reason": blocked["reason"],
            }
        )
        return _dump(blocked)

    entity = entities[entity_id]
    domain = entity["domain"]
    action_norm = action.strip().lower()
    prev_state = entity["state"]

    if domain == "light":
        if action_norm == "turn_on":
            entity["state"] = "on"
            brightness = int(value) if value.strip().isdigit() else 100
            entity["attributes"]["brightness_pct"] = max(1, min(100, brightness))
        elif action_norm == "turn_off":
            entity["state"] = "off"
            entity["attributes"]["brightness_pct"] = 0
        else:
            return _dump({"status": "error", "reason": f"Unsupported light action: {action}"})

    elif domain == "lock":
        if action_norm == "lock":
            entity["state"] = "locked"
        elif action_norm == "unlock":
            entity["state"] = "unlocked"
        else:
            return _dump({"status": "error", "reason": f"Unsupported lock action: {action}"})

    elif domain == "cover":
        if action_norm == "open":
            entity["state"] = "open"
        elif action_norm == "close":
            entity["state"] = "closed"
        else:
            return _dump({"status": "error", "reason": f"Unsupported cover action: {action}"})

    elif domain == "climate":
        if action_norm == "set_temperature":
            try:
                temp_f = int(float(value))
            except ValueError:
                return _dump({"status": "error", "reason": f"Invalid temperature value: {value}"})
            if not 58 <= temp_f <= 85:
                return _dump({"status": "error", "reason": "Temperature must be between 58F and 85F."})
            entity["attributes"]["target_temperature_f"] = temp_f
            if entity["state"] == "off":
                entity["state"] = "cool" if temp_f < entity["attributes"]["current_temperature_f"] else "heat"
        elif action_norm == "set_mode":
            mode = value.strip().lower()
            if mode not in {"cool", "heat", "auto", "off"}:
                return _dump({"status": "error", "reason": f"Unsupported climate mode: {value}"})
            entity["state"] = mode
        else:
            return _dump({"status": "error", "reason": f"Unsupported climate action: {action}"})

    elif domain == "alarm_control_panel":
        mapping = {"arm_home": "armed_home", "arm_away": "armed_away", "disarm": "disarmed"}
        if action_norm not in mapping:
            return _dump({"status": "error", "reason": f"Unsupported alarm action: {action}"})
        entity["state"] = mapping[action_norm]

    elif domain == "switch":
        if action_norm == "turn_on":
            entity["state"] = "on"
            if entity_id == "switch.ev_charger_enable" and state["ev"]["plugged_in"]:
                entities["sensor.ev_charger_power_w"]["state"] = "11500"
        elif action_norm == "turn_off":
            entity["state"] = "off"
            if entity_id == "switch.ev_charger_enable":
                entities["sensor.ev_charger_power_w"]["state"] = "0"
        else:
            return _dump({"status": "error", "reason": f"Unsupported switch action: {action}"})

    elif domain == "valve":
        if action_norm in {"open", "close"}:
            entity["state"] = "open" if action_norm == "open" else "closed"
        else:
            return _dump({"status": "error", "reason": f"Unsupported valve action: {action}"})
    else:
        return _dump({"status": "error", "reason": f"Entity {entity_id} ({domain}) is read-only."})

    save_state(state)
    append_action_log(
        {
            "tool": "control_entity",
            "entity_id": entity_id,
            "action": action_norm,
            "value": value,
            "confirm_override": confirm_override,
            "previous_state": prev_state,
            "new_state": entity["state"],
            "result": "executed",
        }
    )

    return _dump(
        {
            "status": "ok",
            "entity_id": entity_id,
            "previous_state": prev_state,
            "new_state": entity["state"],
            "attributes": entity["attributes"],
            "override_used": confirm_override,
        }
    )


@mcp.tool()
def set_home_mode(
    mode: str,
    enabled: bool = True,
    confirm_override: bool = False,
) -> str:
    """Toggle a household mode helper or execute a multi-device scene with guardrails.

    Args:
        mode: One of:
            - Helpers: 'guest_mode', 'vacation_mode', 'movie_mode', 'quiet_hours'
            - Scenes: 'arriving_home', 'away_mode', 'night_lockdown'
        enabled: True to enable a helper mode, False to disable it (ignored for scenes).
        confirm_override: Explicit human confirmation override for blocked safety rules.
    """
    state = load_state()
    entities = state["entities"]
    mode_norm = mode.strip().lower()

    helper_map = {
        "guest_mode": "input_boolean.guest_mode",
        "vacation_mode": "input_boolean.vacation_mode",
        "movie_mode": "input_boolean.movie_mode",
        "quiet_hours": "input_boolean.quiet_hours",
    }

    if mode_norm in helper_map:
        eid = helper_map[mode_norm]
        entities[eid]["state"] = "on" if enabled else "off"
        extra_actions = []
        if mode_norm == "movie_mode" and enabled:
            entities["light.living_room"]["state"] = "on"
            entities["light.living_room"]["attributes"]["brightness_pct"] = 10
            entities["light.living_room_lamp"]["state"] = "off"
            entities["light.living_room_lamp"]["attributes"]["brightness_pct"] = 0
            entities["cover.living_room_blinds"]["state"] = "closed"
            extra_actions.append("Dimmed living room to 10%, turned off floor lamp, closed blinds.")
        save_state(state)
        append_action_log(
            {"tool": "set_home_mode", "mode": mode_norm, "enabled": enabled, "result": "executed"}
        )
        return _dump(
            {
                "status": "ok",
                "mode": mode_norm,
                "state": entities[eid]["state"],
                "side_effects": extra_actions,
            }
        )

    executed: list[str] = []
    blocked: list[dict[str, Any]] = []

    if mode_norm == "arriving_home":
        entities["light.front_porch"]["state"] = "on"
        entities["light.front_porch"]["attributes"]["brightness_pct"] = 100
        entities["light.garage_coach_lights"]["state"] = "on"
        entities["light.garage_coach_lights"]["attributes"]["brightness_pct"] = 100
        entities["climate.main_thermostat"]["state"] = "cool"
        entities["climate.main_thermostat"]["attributes"]["target_temperature_f"] = 71
        executed.extend(
            [
                "light.front_porch -> on (100%)",
                "light.garage_coach_lights -> on (100%)",
                "climate.main_thermostat -> cool @ 71F",
            ]
        )

    elif mode_norm == "night_lockdown":
        for lock_id in ("lock.front_door", "lock.back_door", "lock.garage_entry_door"):
            entities[lock_id]["state"] = "locked"
            executed.append(f"{lock_id} -> locked")

        entities["alarm_control_panel.home"]["state"] = "armed_home"
        executed.append("alarm_control_panel.home -> armed_home")

        if entities["cover.garage_door"]["state"] != "closed":
            garage_block = check_control_guardrails(
                state, "cover.garage_door", "close", confirm_override=confirm_override
            )
            if garage_block:
                blocked.append(garage_block)
            else:
                entities["cover.garage_door"]["state"] = "closed"
                executed.append("cover.garage_door -> closed (override confirmed)")

    elif mode_norm == "away_mode":
        people_home = get_people_home(state)
        guest_on = is_guest_mode_on(state)
        if (people_home or guest_on) and not confirm_override:
            reason_parts = []
            if people_home:
                reason_parts.append(f"people still home: {', '.join(people_home)}")
            if guest_on:
                reason_parts.append("guest_mode is ON")
            block = {
                "status": "blocked",
                "policy": "presence_and_guest_mode_guardrail",
                "reason": f"Blocked away_mode because {' and '.join(reason_parts)}.",
            }
            append_action_log({"tool": "set_home_mode", "mode": mode_norm, "result": "blocked", **block})
            return _dump(block)

        for lock_id in ("lock.front_door", "lock.back_door", "lock.garage_entry_door"):
            entities[lock_id]["state"] = "locked"
            executed.append(f"{lock_id} -> locked")
        for light_id in INTERIOR_LIGHT_IDS:
            entities[light_id]["state"] = "off"
            entities[light_id]["attributes"]["brightness_pct"] = 0
            executed.append(f"{light_id} -> off")
        entities["alarm_control_panel.home"]["state"] = "armed_away"
        executed.append("alarm_control_panel.home -> armed_away")
        entities["climate.main_thermostat"]["attributes"]["target_temperature_f"] = 78
        executed.append("climate.main_thermostat -> setback 78F")

        if entities["cover.garage_door"]["state"] != "closed":
            garage_block = check_control_guardrails(
                state, "cover.garage_door", "close", confirm_override=confirm_override
            )
            if garage_block:
                blocked.append(garage_block)
            else:
                entities["cover.garage_door"]["state"] = "closed"
                executed.append("cover.garage_door -> closed (override confirmed)")
    else:
        return _dump(
            {
                "status": "error",
                "reason": (
                    f"Unknown mode/scene '{mode}'. Valid helpers: guest_mode, vacation_mode, "
                    "movie_mode, quiet_hours. Valid scenes: arriving_home, away_mode, night_lockdown."
                ),
            }
        )

    save_state(state)
    append_action_log(
        {
            "tool": "set_home_mode",
            "mode": mode_norm,
            "executed_count": len(executed),
            "blocked_count": len(blocked),
            "result": "partial" if blocked else "executed",
        }
    )
    return _dump(
        {
            "status": "partial" if blocked else "ok",
            "scene": mode_norm,
            "executed": executed,
            "blocked": blocked,
        }
    )


# ---------------------------------------------------------------------------
# MCP Tools — EV Trip Math, Notifications, Audit Log & Reset
# ---------------------------------------------------------------------------


@mcp.tool()
def evaluate_ev_trip_readiness(round_trip_miles: float, reserve_pct: int = 15) -> str:
    """Evaluate if the EV has enough charge for a round trip and compute charging time/cost.

    Args:
        round_trip_miles: Total round-trip driving distance in miles (e.g. from OSRM routing).
        reserve_pct: Minimum battery percentage reserve to arrive home with (default 15%).
    """
    if round_trip_miles <= 0:
        return _dump({"status": "error", "reason": "round_trip_miles must be greater than 0."})
    state = load_state()
    result = calculate_ev_trip_readiness(state, round_trip_miles, reserve_pct)
    return _dump(result)


@mcp.tool()
def send_household_notification(
    recipient: str,
    title: str,
    message: str,
    priority: str = "normal",
    actionable: bool = False,
) -> str:
    """Send a Home Assistant Companion App notification to Sam, Lauren, or both.

    Respects Quiet Hours (22:00-07:00 or input_boolean.quiet_hours=on) for normal-priority
    messages while always delivering critical/actionable safety alerts.

    Args:
        recipient: 'sam', 'lauren', or 'both'.
        title: Short notification title.
        message: Notification body text.
        priority: 'normal' or 'critical'.
        actionable: True to attach an interactive confirmation button (e.g. Close Garage Door).
    """
    state = load_state()
    recipient_norm = recipient.strip().lower()
    targets = {
        "sam": ["notify.mobile_app_sam"],
        "lauren": ["notify.mobile_app_lauren"],
        "both": ["notify.mobile_app_sam", "notify.mobile_app_lauren"],
    }.get(recipient_norm)
    if not targets:
        return _dump({"status": "error", "reason": "recipient must be 'sam', 'lauren', or 'both'."})

    quiet = is_quiet_hours_active(state)
    suppressed = quiet and priority.lower() != "critical" and not actionable
    delivery_status = "suppressed_quiet_hours" if suppressed else "delivered"

    record = append_action_log(
        {
            "tool": "send_household_notification",
            "targets": targets,
            "title": title,
            "message": message,
            "priority": priority,
            "actionable": actionable,
            "result": delivery_status,
        }
    )
    return _dump({"status": delivery_status, "notification": record})


@mcp.tool()
def get_action_log(limit: int = 10) -> str:
    """Return the most recent executed actions and blocked guardrail events."""
    entries = read_action_log(limit=limit)
    return _dump({"count": len(entries), "entries": entries})


@mcp.tool()
def reset_demo_state() -> str:
    """Reset Gardner Smart Home state and audit log to baseline for repeatable demos."""
    reset_state()
    return _dump({"status": "ok", "message": "Gardner Smart Home state and action log reset to baseline."})


if __name__ == "__main__":
    mcp.run()
