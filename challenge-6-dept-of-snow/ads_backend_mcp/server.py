from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from ads_backend_mcp.store import ADSBackendStore

STATE_DIR = Path(os.getenv("ADS_STATE_DIR", "")) if os.getenv("ADS_STATE_DIR") else None
store = ADSBackendStore(state_dir=STATE_DIR)

mcp = FastMCP("ads-backend")


@mcp.tool()
def get_storm_status() -> dict[str, Any]:
    """Return active statewide storm levels, fleet availability counts, and closed segments."""
    return store.get_storm_status()


@mcp.tool()
def list_plow_units(
    district: str = "",
    status: str = "",
    equipment_class: str = "",
) -> list[dict[str, Any]]:
    """List snowplow fleet units filtered by district (anchorage, matsu, kenai, fairbanks), status, or equipment class."""
    return store.list_plow_units(
        district=district or None,
        status=status or None,
        equipment_class=equipment_class or None,
    )


@mcp.tool()
def get_depot_inventory(district: str = "") -> list[dict[str, Any]]:
    """Return sand, rock salt, and MgCl2 brine stock percentages and ADS-SOP-107 reorder alerts."""
    return store.get_depot_inventory(district=district or None)


@mcp.tool()
def dispatch_plow_unit(
    unit_id: str,
    segment_id: str,
    priority: str = "HIGH",
    supervisor_override: bool = False,
    supervisor_name: str = "",
    override_reason: str = "",
    allow_reassign: bool = False,
) -> dict[str, Any]:
    """Dispatch a plow unit to a highway segment after checking ADS-SOP-103 equipment and ADS-SOP-104 shift guardrails.

    Units already DEPLOYED elsewhere are blocked unless the operator explicitly confirmed the
    reassignment (allow_reassign=True). Only set supervisor_override when the operator named the
    supervisor and gave a life-safety reason.
    """
    return store.dispatch_plow_unit(
        unit_id=unit_id,
        segment_id=segment_id,
        priority=priority,
        supervisor_override=supervisor_override,
        supervisor_name=supervisor_name,
        override_reason=override_reason,
        allow_reassign=allow_reassign,
    )


@mcp.tool()
def list_road_segments(
    highway: str = "",
    district: str = "",
    status: str = "",
    segment_id: str = "",
) -> list[dict[str, Any]]:
    """List 511 highway segments with mileposts, lat/lon coordinates, chain laws, pavement temps, and visibility. Matches highway name, pass name, or segment_id."""
    return store.list_road_segments(
        highway=highway or None,
        district=district or None,
        status=status or None,
        segment_id=segment_id or None,
    )


@mcp.tool()
def update_road_status(
    segment_id: str,
    status: str,
    chain_requirement: str,
    reason: str,
    supervisor_approval: str = "",
) -> dict[str, Any]:
    """Update a highway segment status (OPEN, HAZARDOUS, RESTRICTED, CLOSED) and chain code (NONE, R1, R2, CLOSED)."""
    return store.update_road_status(
        segment_id=segment_id,
        status=status,
        chain_requirement=chain_requirement,
        reason=reason,
        supervisor_approval=supervisor_approval,
    )


@mcp.tool()
def publish_public_alert(
    segment_id: str,
    severity: str,
    headline: str,
    body: str,
    next_update_time: str,
    approved_by: str = "",
) -> dict[str, Any]:
    """Publish a 511 Alaska public alert (ADVISORY, WARNING, CLOSURE, EMERGENCY) per ADS-SOP-106."""
    return store.publish_public_alert(
        segment_id=segment_id,
        severity=severity,
        headline=headline,
        body=body,
        next_update_time=next_update_time,
        approved_by=approved_by,
    )


@mcp.tool()
def list_active_alerts(district: str = "") -> list[dict[str, Any]]:
    """List currently published 511 Alaska public alerts, optionally filtered by district."""
    return store.list_active_alerts(district=district or None)


@mcp.tool()
def get_operations_audit_log(limit: int = 20) -> list[dict[str, Any]]:
    """Read recent executed operations and blocked guardrail events from the CAD audit log."""
    return store.get_operations_audit_log(limit=limit)


@mcp.tool()
def reset_demo_state() -> dict[str, Any]:
    """Reset fleet, road statuses, alerts, and audit log back to the baseline winter storm scenario."""
    return store.reset()


@mcp.resource("ads://districts")
def districts_resource() -> str:
    return json.dumps(store.get_storm_status()["storm_status"], indent=2)


@mcp.resource("ads://guardrails")
def guardrails_resource() -> str:
    rules = {
        "ADS-SOP-103": "LIGHT-4X4 units cannot be dispatched to High-Hazard Mountain/Avalanche Zones.",
        "ADS-SOP-104": "12.0 hr standard shift cap (supervisor override up to 14.0 hrs for life-safety only); 14.0 hr hard cap.",
        "ADS-SOP-105": "Priority 1 highway closures require documented reason and named supervisor approval.",
        "ADS-SOP-106": "CLOSURE/EMERGENCY 511 alerts require supervisor/PIO approval and next_update_time; no phone numbers, radio channels, or unconfirmed reopening times.",
    }
    return json.dumps(rules, indent=2)


if __name__ == "__main__":
    mcp.run()
