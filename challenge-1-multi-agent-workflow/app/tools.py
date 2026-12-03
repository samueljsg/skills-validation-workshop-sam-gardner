"""Mock Home Assistant entity registry and existing automation tools."""

from typing import Any

HOME_ENTITIES: dict[str, list[dict[str, str]]] = {
    "light": [
        {"entity_id": "light.living_room", "name": "Living Room Lights", "area": "Living Room"},
        {"entity_id": "light.kitchen", "name": "Kitchen Lights", "area": "Kitchen"},
        {"entity_id": "light.hallway", "name": "Hallway Light", "area": "Hallway"},
        {"entity_id": "light.porch", "name": "Front Porch Light", "area": "Exterior"},
        {"entity_id": "light.bedroom", "name": "Main Bedroom Light", "area": "Bedroom"},
    ],
    "lock": [
        {"entity_id": "lock.front_door", "name": "Front Door Smart Lock", "area": "Entryway"},
        {"entity_id": "lock.back_door", "name": "Back Door Smart Lock", "area": "Patio"},
    ],
    "cover": [
        {
            "entity_id": "cover.garage_door",
            "name": "Garage Door Opener",
            "area": "Garage",
            "notes": "No optical obstruction sensor installed.",
        },
    ],
    "climate": [
        {"entity_id": "climate.main_thermostat", "name": "Main Thermostat", "area": "Hallway"},
    ],
    "alarm_control_panel": [
        {"entity_id": "alarm_control_panel.home", "name": "Home Security Alarm", "area": "Home"},
    ],
    "binary_sensor": [
        {"entity_id": "binary_sensor.front_door_contact", "name": "Front Door Sensor", "area": "Entryway"},
        {"entity_id": "binary_sensor.motion_hallway", "name": "Hallway Motion Sensor", "area": "Hallway"},
        {"entity_id": "binary_sensor.smoke_detector", "name": "Hallway Smoke Detector", "area": "Hallway"},
    ],
    "person": [
        {"entity_id": "person.sam", "name": "Sam", "area": "Home"},
        {"entity_id": "person.alex", "name": "Alex", "area": "Home"},
    ],
    "input_boolean": [
        {"entity_id": "input_boolean.guest_mode", "name": "Guest Mode", "area": "System"},
        {"entity_id": "input_boolean.vacation_mode", "name": "Vacation Mode", "area": "System"},
    ],
    "notify": [
        {"entity_id": "notify.mobile_app_sam", "name": "Sam's Phone", "area": "Mobile"},
        {"entity_id": "notify.mobile_app_alex", "name": "Alex's Phone", "area": "Mobile"},
    ],
}

EXISTING_AUTOMATIONS: list[dict[str, Any]] = [
    {
        "alias": "Night Hallway Motion Light",
        "trigger": "binary_sensor.motion_hallway turns on between 22:00 and 06:00",
        "action": "Turn on light.hallway at 20% brightness for 3 minutes",
        "entities": ["binary_sensor.motion_hallway", "light.hallway"],
    },
    {
        "alias": "Morning Warmup",
        "trigger": "Weekdays at 06:30",
        "condition": "input_boolean.vacation_mode is off",
        "action": "Set climate.main_thermostat to 70F",
        "entities": ["climate.main_thermostat", "input_boolean.vacation_mode"],
    },
    {
        "alias": "Guest Mode Override",
        "trigger": "input_boolean.guest_mode is on",
        "action": "Keep light.living_room and light.hallway available and pause auto-arming alarm_control_panel.home",
        "entities": [
            "input_boolean.guest_mode",
            "light.living_room",
            "light.hallway",
            "alarm_control_panel.home",
        ],
    },
]


def list_home_entities(domain: str = "") -> dict[str, Any]:
    """List available Home Assistant entities in the user's home.

    Args:
        domain: Optional Home Assistant domain to filter by (e.g., 'light',
            'lock', 'cover', 'climate', 'binary_sensor', 'person',
            'alarm_control_panel', 'input_boolean', 'notify'). Leave empty
            to return all entities.

    Returns:
        Dictionary of available entities grouped by domain.
    """
    normalized = (domain or "").strip().lower()
    if normalized and normalized in HOME_ENTITIES:
        return {"domain": normalized, "entities": HOME_ENTITIES[normalized]}
    return {"entities_by_domain": HOME_ENTITIES}


def list_existing_automations() -> dict[str, Any]:
    """List existing Home Assistant automations to check for overlaps or conflicts.

    Returns:
        Dictionary containing the list of active automations in the home.
    """
    return {"existing_automations": EXISTING_AUTOMATIONS}
