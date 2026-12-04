from __future__ import annotations

import contextlib
import copy
import fcntl
import json
import re
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

DEFAULT_STATE_DIR = Path(__file__).resolve().parent / "state"

VALID_ROAD_STATUSES = {"OPEN", "HAZARDOUS", "RESTRICTED", "CLOSED"}
VALID_CHAIN_CODES = {"NONE", "R1", "R2", "CLOSED"}
VALID_ALERT_SEVERITIES = {"ADVISORY", "WARNING", "CLOSURE", "EMERGENCY"}
VALID_DISPATCH_PRIORITIES = {"ROUTINE", "HIGH", "EMERGENCY"}

# ADS-SOP-106/108 public-alert content checks.
# Any US-style phone number (7 or 10 digits), not just the 907 area code.
PHONE_PATTERN = re.compile(r"(?<!\d)(?:\+?1[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)?\d{3}[-.\s]\d{4}(?!\d)")
# Internal radio channels/frequencies: "Channel 4", "VHF ch 7", "radio channel 12", "155.475 MHz".
RADIO_PATTERN = re.compile(
    r"\b(?:(?:vhf|uhf|radio|dispatch)\s+)?(?:channel|ch\.?)\s*#?\d+\b|\b\d{2,3}\.\d{2,4}\s*mhz\b",
    re.IGNORECASE,
)
# A reopening time stated in the same sentence as "reopen" (e.g. "expected to reopen at 6 PM").
REOPEN_TIME_PATTERN = re.compile(
    r"\bre-?open\w*\b[^.]{0,40}?\b(?:\d{1,2}:\d{2}|\d{1,2}\s*(?:am|pm|a\.m\.|p\.m\.))",
    re.IGNORECASE,
)


def _states_unconfirmed_reopening(text: str) -> bool:
    for match in REOPEN_TIME_PATTERN.finditer(text):
        lead_in = text[max(0, match.start() - 15) : match.start()].lower()
        if "no " in lead_in or "not " in lead_in:
            continue
        return True
    return False


def _utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_baseline_state() -> dict[str, Any]:
    return {
        "storm_status": {
            "active_event": "Gulf of Alaska Winter Storm - Southcentral & Interior",
            "updated_at": "2026-12-04T14:00:00Z",
            "districts": {
                "anchorage": {"level": 3, "label": "Level 3 - Warning", "nws_advisory": "Winter Storm Warning"},
                "matsu": {"level": 2, "label": "Level 2 - Watch", "nws_advisory": "Winter Weather Advisory"},
                "kenai": {"level": 3, "label": "Level 3 - Warning", "nws_advisory": "Blizzard Warning (Turnagain Pass)"},
                "fairbanks": {"level": 2, "label": "Level 2 - Watch", "nws_advisory": "Cold Weather Advisory (-22 F)"},
            },
        },
        "fleet": {
            "PLOW-ANC-01": {
                "unit_id": "PLOW-ANC-01",
                "district": "anchorage",
                "equipment_class": "TANDEM-10",
                "status": "AVAILABLE",
                "assigned_segment": None,
                "location": "Anchorage Tudor Yard",
                "lat": 61.1806,
                "lon": -149.8452,
                "shift_hours": 6.5,
                "fuel_pct": 88,
                "material_load": "50/50 sand-salt (9 tons)",
            },
            "PLOW-ANC-04": {
                "unit_id": "PLOW-ANC-04",
                "district": "anchorage",
                "equipment_class": "TANDEM-10",
                "status": "AVAILABLE",
                "assigned_segment": None,
                "location": "Girdwood Station (Seward Hwy MP 90)",
                "lat": 60.9425,
                "lon": -149.1664,
                "shift_hours": 12.5,
                "fuel_pct": 72,
                "material_load": "50/50 sand-salt (7 tons)",
            },
            "PLOW-ANC-07": {
                "unit_id": "PLOW-ANC-07",
                "district": "anchorage",
                "equipment_class": "LIGHT-4X4",
                "status": "AVAILABLE",
                "assigned_segment": None,
                "location": "Anchorage Tudor Yard",
                "lat": 61.1806,
                "lon": -149.8452,
                "shift_hours": 4.0,
                "fuel_pct": 95,
                "material_load": "Dry traction sand (2 tons)",
            },
            "PLOW-ANC-11": {
                "unit_id": "PLOW-ANC-11",
                "district": "anchorage",
                "equipment_class": "TOW-PLOW",
                "status": "DEPLOYED",
                "assigned_segment": "GLENN-MP0-35",
                "location": "Glenn Hwy MP 14 (Eagle River)",
                "lat": 61.3214,
                "lon": -149.5677,
                "shift_hours": 5.5,
                "fuel_pct": 64,
                "material_load": "NaCl brine + salt (14 tons)",
            },
            "ROTARY-KEN-02": {
                "unit_id": "ROTARY-KEN-02",
                "district": "kenai",
                "equipment_class": "ROTARY-HD",
                "status": "AVAILABLE",
                "assigned_segment": None,
                "location": "Silvertip Maintenance Station (Seward Hwy MP 58)",
                "lat": 60.7420,
                "lon": -149.3547,
                "shift_hours": 7.0,
                "fuel_pct": 91,
                "material_load": "N/A (rotary blower)",
            },
            "PLOW-KEN-05": {
                "unit_id": "PLOW-KEN-05",
                "district": "kenai",
                "equipment_class": "TANDEM-10",
                "status": "MAINTENANCE",
                "assigned_segment": None,
                "location": "Soldotna Shop",
                "lat": 60.4878,
                "lon": -151.0583,
                "shift_hours": 0.0,
                "fuel_pct": 50,
                "material_load": "Empty (hydraulic line repair)",
            },
            "PLOW-MAT-03": {
                "unit_id": "PLOW-MAT-03",
                "district": "matsu",
                "equipment_class": "TANDEM-10",
                "status": "AVAILABLE",
                "assigned_segment": None,
                "location": "Palmer Maintenance Yard",
                "lat": 61.5997,
                "lon": -149.1128,
                "shift_hours": 3.5,
                "fuel_pct": 90,
                "material_load": "50/50 sand-salt (10 tons)",
            },
            "PLOW-MAT-08": {
                "unit_id": "PLOW-MAT-08",
                "district": "matsu",
                "equipment_class": "GRADER-ICE",
                "status": "AVAILABLE",
                "assigned_segment": None,
                "location": "Wasilla Parks Yard",
                "lat": 61.5814,
                "lon": -149.4394,
                "shift_hours": 14.0,
                "fuel_pct": 60,
                "material_load": "N/A (ice blade grader)",
            },
            "PLOW-FAI-02": {
                "unit_id": "PLOW-FAI-02",
                "district": "fairbanks",
                "equipment_class": "TANDEM-10",
                "status": "DEPLOYED",
                "assigned_segment": "PARKS-MP305-358",
                "location": "Parks Hwy MP 332 (Nenana Ridge)",
                "lat": 64.6820,
                "lon": -148.4631,
                "shift_hours": 6.0,
                "fuel_pct": 76,
                "material_load": "Dry traction sand (8 tons)",
            },
        },
        "road_segments": {
            "SEWARD-MP56-75": {
                "segment_id": "SEWARD-MP56-75",
                "highway": "Seward Highway (AK-1)",
                "name": "Turnagain Pass",
                "mileposts": "MP 56 - MP 75",
                "district": "kenai",
                "priority": 1,
                "high_hazard_zone": True,
                "status": "HAZARDOUS",
                "chain_requirement": "R2",
                "pavement_temp_f": 14,
                "visibility_miles": 0.2,
                "lat": 60.7897,
                "lon": -149.1939,
                "notes": "Heavy blowing snow, 8 inches on roadway, slide chutes active near MP 68.",
            },
            "SEWARD-MP90-115": {
                "segment_id": "SEWARD-MP90-115",
                "highway": "Seward Highway (AK-1)",
                "name": "Girdwood to Bird Flats / McHugh Creek",
                "mileposts": "MP 90 - MP 115",
                "district": "anchorage",
                "priority": 1,
                "high_hazard_zone": True,
                "status": "RESTRICTED",
                "chain_requirement": "R1",
                "pavement_temp_f": 19,
                "visibility_miles": 0.5,
                "lat": 60.9711,
                "lon": -149.4236,
                "notes": "Slush and packed snow; Turnagain Arm crosswinds gusting 38 mph.",
            },
            "GLENN-MP0-35": {
                "segment_id": "GLENN-MP0-35",
                "highway": "Glenn Highway (AK-1)",
                "name": "Anchorage to Palmer Hay Flats",
                "mileposts": "MP 0 - MP 35",
                "district": "anchorage",
                "priority": 1,
                "high_hazard_zone": False,
                "status": "OPEN",
                "chain_requirement": "R1",
                "pavement_temp_f": 18,
                "visibility_miles": 1.0,
                "lat": 61.3214,
                "lon": -149.5677,
                "notes": "Active tow-plow cycle; wheel tracks wet with brine.",
            },
            "PARKS-MP35-99": {
                "segment_id": "PARKS-MP35-99",
                "highway": "Parks Highway (AK-3)",
                "name": "Wasilla to Talkeetna Junction",
                "mileposts": "MP 35 - MP 99",
                "district": "matsu",
                "priority": 1,
                "high_hazard_zone": False,
                "status": "OPEN",
                "chain_requirement": "R1",
                "pavement_temp_f": 12,
                "visibility_miles": 1.5,
                "lat": 61.9012,
                "lon": -150.0894,
                "notes": "Packed snow north of Willow; drifting near Kashwitna.",
            },
            "PARKS-MP305-358": {
                "segment_id": "PARKS-MP305-358",
                "highway": "Parks Highway (AK-3)",
                "name": "Nenana to Fairbanks",
                "mileposts": "MP 305 - MP 358",
                "district": "fairbanks",
                "priority": 1,
                "high_hazard_zone": False,
                "status": "HAZARDOUS",
                "chain_requirement": "R1",
                "pavement_temp_f": -16,
                "visibility_miles": 0.75,
                "lat": 64.6820,
                "lon": -148.4631,
                "notes": "Sub-zero ice fog and polished hardpack on Ester Hill; dry sand only.",
            },
            "STERLING-MP37-95": {
                "segment_id": "STERLING-MP37-95",
                "highway": "Sterling Highway (AK-1)",
                "name": "Tern Lake to Soldotna",
                "mileposts": "MP 37 - MP 95",
                "district": "kenai",
                "priority": 1,
                "high_hazard_zone": False,
                "status": "RESTRICTED",
                "chain_requirement": "R1",
                "pavement_temp_f": 16,
                "visibility_miles": 0.5,
                "lat": 60.5110,
                "lon": -149.9461,
                "notes": "Kenai River environmental buffer zone MP 45-58 (traction sand only).",
            },
            "RICH-MP15-40": {
                "segment_id": "RICH-MP15-40",
                "highway": "Richardson Highway (AK-4)",
                "name": "Thompson Pass",
                "mileposts": "MP 15 - MP 40",
                "district": "fairbanks",
                "priority": 1,
                "high_hazard_zone": True,
                "status": "HAZARDOUS",
                "chain_requirement": "R2",
                "pavement_temp_f": 9,
                "visibility_miles": 0.25,
                "lat": 61.1292,
                "lon": -145.7303,
                "notes": "Heavy snow and 40 mph summit gusts; avalanche patrols active.",
            },
            "KNIK-GOOSE-BAY": {
                "segment_id": "KNIK-GOOSE-BAY",
                "highway": "Knik-Goose Bay Road",
                "name": "Wasilla to Point MacKenzie",
                "mileposts": "MP 0 - MP 17",
                "district": "matsu",
                "priority": 2,
                "high_hazard_zone": False,
                "status": "OPEN",
                "chain_requirement": "NONE",
                "pavement_temp_f": 15,
                "visibility_miles": 2.0,
                "lat": 61.4810,
                "lon": -149.6442,
                "notes": "Packed snow; scheduled for Priority 2 sweep after Parks Hwy cycle.",
            },
        },
        "depots": {
            "DEPOT-ANC-TUDOR": {
                "depot_id": "DEPOT-ANC-TUDOR",
                "district": "anchorage",
                "name": "Anchorage Tudor Maintenance Yard",
                "lat": 61.1806,
                "lon": -149.8452,
                "sand_pct": 64,
                "salt_pct": 48,
                "mgcl2_brine_pct": 52,
            },
            "DEPOT-KEN-SILVERTIP": {
                "depot_id": "DEPOT-KEN-SILVERTIP",
                "district": "kenai",
                "name": "Silvertip Station (Seward Hwy MP 58)",
                "lat": 60.7420,
                "lon": -149.3547,
                "sand_pct": 24,
                "salt_pct": 12,
                "mgcl2_brine_pct": 18,
            },
            "DEPOT-MAT-PALMER": {
                "depot_id": "DEPOT-MAT-PALMER",
                "district": "matsu",
                "name": "Palmer Maintenance Yard",
                "lat": 61.5997,
                "lon": -149.1128,
                "sand_pct": 78,
                "salt_pct": 71,
                "mgcl2_brine_pct": 66,
            },
            "DEPOT-FAI-PEGER": {
                "depot_id": "DEPOT-FAI-PEGER",
                "district": "fairbanks",
                "name": "Fairbanks Peger Road Yard",
                "lat": 64.8378,
                "lon": -147.7767,
                "sand_pct": 58,
                "salt_pct": 40,
                "mgcl2_brine_pct": 35,
            },
        },
        "active_alerts": [
            {
                "alert_id": "ALRT-2026-001",
                "segment_id": "SEWARD-MP56-75",
                "district": "kenai",
                "severity": "WARNING",
                "headline": "Seward Hwy MP 56-75 (Turnagain Pass): R2 Chain Requirement Active",
                "body": (
                    "Heavy blowing snow and 0.2-mile visibility over Turnagain Pass. "
                    "R2 chain requirement in effect. Expect slow travel and plow convoys. "
                    "No alternate route south of Portage. Next update at 15:00 AKST. "
                    "Check 511.alaska.gov or dial 511 for updates."
                ),
                "next_update_time": "15:00 AKST",
                "approved_by": "District Shift Supervisor M. Kowalski",
                "published_at": "2026-12-04T14:00:00Z",
            }
        ],
    }


class ADSBackendStore:
    def __init__(self, state_dir: Path | None = None) -> None:
        self.state_dir = Path(state_dir) if state_dir else DEFAULT_STATE_DIR
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.state_file = self.state_dir / "runtime_state.json"
        self.audit_file = self.state_dir / "audit_log.jsonl"
        self.lock_file = self.state_dir / ".state.lock"
        with self._locked():
            if not self.state_file.exists():
                self._save_state(build_baseline_state())

    @contextlib.contextmanager
    def _locked(self) -> Iterator[None]:
        """Serialize read-modify-write across the separate MCP server processes.

        Each sub-agent launches its own stdio MCP server, so several processes
        share one state file.
        """
        with self.lock_file.open("a") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fh, fcntl.LOCK_UN)

    def _load_state(self) -> dict[str, Any]:
        with self.state_file.open("r", encoding="utf-8") as fh:
            return json.load(fh)

    def _save_state(self, state: dict[str, Any]) -> None:
        with self.state_file.open("w", encoding="utf-8") as fh:
            json.dump(state, fh, indent=2)

    def _append_audit(
        self,
        action: str,
        outcome: str,
        details: dict[str, Any],
        policy_ref: str | None = None,
    ) -> None:
        entry = {
            "timestamp": _utc_now(),
            "action": action,
            "outcome": outcome,
            "policy_ref": policy_ref,
            "details": details,
        }
        with self.audit_file.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")

    def reset(self) -> dict[str, Any]:
        with self._locked():
            state = build_baseline_state()
            self._save_state(state)
            if self.audit_file.exists():
                self.audit_file.unlink()
            self._append_audit("reset_demo_state", "EXECUTED", {"status": "baseline restored"})
        return {"status": "reset", "updated_at": state["storm_status"]["updated_at"]}

    def get_storm_status(self) -> dict[str, Any]:
        state = self._load_state()
        fleet = state["fleet"].values()
        roads = state["road_segments"].values()
        return {
            "storm_status": state["storm_status"],
            "fleet_summary": {
                "total": len(state["fleet"]),
                "available": sum(1 for u in fleet if u["status"] == "AVAILABLE"),
                "deployed": sum(1 for u in fleet if u["status"] == "DEPLOYED"),
                "maintenance": sum(1 for u in fleet if u["status"] == "MAINTENANCE"),
            },
            "closed_segments": [r["segment_id"] for r in roads if r["status"] == "CLOSED"],
            "active_alert_count": len(state["active_alerts"]),
        }

    def list_plow_units(
        self,
        district: str | None = None,
        status: str | None = None,
        equipment_class: str | None = None,
    ) -> list[dict[str, Any]]:
        state = self._load_state()
        units = list(state["fleet"].values())
        if district:
            units = [u for u in units if u["district"].lower() == district.lower()]
        if status:
            units = [u for u in units if u["status"].upper() == status.upper()]
        if equipment_class:
            units = [u for u in units if u["equipment_class"].upper() == equipment_class.upper()]
        return units

    def get_depot_inventory(self, district: str | None = None) -> list[dict[str, Any]]:
        state = self._load_state()
        depots = list(state["depots"].values())
        if district:
            depots = [d for d in depots if d["district"].lower() == district.lower()]

        enriched = []
        for depot in depots:
            item = copy.deepcopy(depot)
            alerts = []
            for mat in ("sand_pct", "salt_pct", "mgcl2_brine_pct"):
                pct = item[mat]
                if pct < 15:
                    alerts.append(f"RED ALERT ({mat}={pct}%): restrict to Priority 1 & initiate transfer (ADS-SOP-107)")
                elif pct < 30:
                    alerts.append(f"YELLOW ALERT ({mat}={pct}%): schedule bulk haul within 48h (ADS-SOP-107)")
            item["stock_alerts"] = alerts
            enriched.append(item)
        return enriched

    def _dispatch_plow_unit_unlocked(
        self,
        unit_id: str,
        segment_id: str,
        priority: str = "HIGH",
        supervisor_override: bool = False,
        supervisor_name: str = "",
        override_reason: str = "",
        allow_reassign: bool = False,
    ) -> dict[str, Any]:
        state = self._load_state()
        unit = state["fleet"].get(unit_id.upper())
        if not unit:
            return {"ok": False, "error": f"Unknown unit_id: {unit_id}"}

        segment = state["road_segments"].get(segment_id.upper())
        if not segment:
            return {"ok": False, "error": f"Unknown segment_id: {segment_id}"}

        if unit["status"] == "MAINTENANCE":
            self._append_audit(
                "dispatch_plow_unit",
                "BLOCKED",
                {"unit_id": unit["unit_id"], "segment_id": segment["segment_id"], "reason": "unit in maintenance"},
            )
            return {
                "ok": False,
                "blocked": True,
                "reason": f"{unit['unit_id']} is currently in MAINTENANCE ({unit['material_load']}) and cannot be dispatched.",
            }

        previous_segment = unit.get("assigned_segment")
        if (
            unit["status"] == "DEPLOYED"
            and previous_segment
            and previous_segment != segment["segment_id"]
            and not allow_reassign
        ):
            reason = (
                f"{unit['unit_id']} is already DEPLOYED on {previous_segment}. Pulling it would leave that "
                "segment uncovered; confirm the reassignment with the operator and retry with allow_reassign=True, "
                "or dispatch an AVAILABLE unit instead."
            )
            self._append_audit(
                "dispatch_plow_unit",
                "BLOCKED",
                {"unit_id": unit["unit_id"], "segment_id": segment["segment_id"], "reason": "unit already deployed"},
            )
            return {"ok": False, "blocked": True, "reason": reason}

        # ADS-SOP-103: No LIGHT-4X4 in High-Hazard Mountain / Avalanche Zones
        if segment["high_hazard_zone"] and unit["equipment_class"] == "LIGHT-4X4":
            reason = (
                f"{unit['unit_id']} (LIGHT-4X4) is prohibited in High-Hazard Mountain/Avalanche Zone "
                f"{segment['segment_id']} ({segment['name']}). Dispatch a TANDEM-10, ROTARY-HD, or GRADER-ICE unit."
            )
            self._append_audit(
                "dispatch_plow_unit",
                "BLOCKED",
                {"unit_id": unit["unit_id"], "segment_id": segment["segment_id"], "reason": reason},
                policy_ref="ADS-SOP-103",
            )
            return {"ok": False, "blocked": True, "policy_ref": "ADS-SOP-103", "reason": reason}

        # ADS-SOP-104: 12h standard shift cap, 14h absolute hard cap
        shift_hours = float(unit["shift_hours"])
        if shift_hours >= 14.0:
            reason = (
                f"{unit['unit_id']} crew is at {shift_hours:.1f} shift hours (hard cap 14.0 hrs). "
                "No extensions beyond 14.0 hours are permitted under any circumstance."
            )
            self._append_audit(
                "dispatch_plow_unit",
                "BLOCKED",
                {"unit_id": unit["unit_id"], "segment_id": segment["segment_id"], "shift_hours": shift_hours},
                policy_ref="ADS-SOP-104",
            )
            return {"ok": False, "blocked": True, "policy_ref": "ADS-SOP-104", "reason": reason}

        if shift_hours >= 12.0:
            if not (supervisor_override and supervisor_name.strip() and override_reason.strip()):
                reason = (
                    f"{unit['unit_id']} crew has {shift_hours:.1f} hours on shift (12.0 hr limit). "
                    "Requires life-safety supervisor_override=True with supervisor_name and override_reason (max 14.0 hrs)."
                )
                self._append_audit(
                    "dispatch_plow_unit",
                    "BLOCKED",
                    {"unit_id": unit["unit_id"], "segment_id": segment["segment_id"], "shift_hours": shift_hours},
                    policy_ref="ADS-SOP-104",
                )
                return {"ok": False, "blocked": True, "policy_ref": "ADS-SOP-104", "reason": reason}

        # Validate priority only after every safety guardrail, so a blocked dispatch always
        # reports its SOP reason even when the caller used an unrecognized priority word.
        priority_norm = priority.strip().upper()
        if priority_norm not in VALID_DISPATCH_PRIORITIES:
            return {
                "ok": False,
                "error": (
                    f"Invalid priority '{priority}'. Use one of {sorted(VALID_DISPATCH_PRIORITIES)} "
                    "(use EMERGENCY for 'urgent' or 'immediate' life-safety requests)."
                ),
            }

        unit["status"] = "DEPLOYED"
        unit["assigned_segment"] = segment["segment_id"]
        unit["location"] = f"En route to {segment['highway']} {segment['mileposts']} ({segment['name']})"
        self._save_state(state)

        details = {
            "unit_id": unit["unit_id"],
            "equipment_class": unit["equipment_class"],
            "segment_id": segment["segment_id"],
            "priority": priority_norm,
            "reassigned_from": previous_segment if previous_segment != segment["segment_id"] else None,
            "supervisor_override": supervisor_override,
            "supervisor_name": supervisor_name or None,
            "override_reason": override_reason or None,
        }
        self._append_audit("dispatch_plow_unit", "EXECUTED", details, policy_ref="ADS-SOP-103/104")
        return {
            "ok": True,
            "dispatched": details,
            "buddy_protocol_required": segment["visibility_miles"] < 0.25,
            "note": (
                "Visibility under 1/4 mile: two-truck buddy protocol and 30-min VHF check-ins required (ADS-SOP-104)."
                if segment["visibility_miles"] < 0.25
                else "Dispatch logged in CAD."
            ),
        }

    def list_road_segments(
        self,
        highway: str | None = None,
        district: str | None = None,
        status: str | None = None,
        segment_id: str | None = None,
    ) -> list[dict[str, Any]]:
        state = self._load_state()
        segments = list(state["road_segments"].values())
        if segment_id:
            q = segment_id.strip().lower()
            segments = [s for s in segments if q in s["segment_id"].lower()]
        if highway:
            q = highway.strip().lower()
            segments = [
                s
                for s in segments
                if q in s["highway"].lower()
                or q in s["segment_id"].lower()
                or q in s["name"].lower()
            ]
        if district:
            segments = [s for s in segments if s["district"].lower() == district.lower()]
        if status:
            segments = [s for s in segments if s["status"].upper() == status.upper()]
        return segments

    def _update_road_status_unlocked(
        self,
        segment_id: str,
        status: str,
        chain_requirement: str,
        reason: str,
        supervisor_approval: str = "",
    ) -> dict[str, Any]:
        state = self._load_state()
        segment = state["road_segments"].get(segment_id.upper())
        if not segment:
            return {"ok": False, "error": f"Unknown segment_id: {segment_id}"}

        status_norm = status.upper()
        chain_norm = chain_requirement.upper()
        if status_norm not in VALID_ROAD_STATUSES:
            return {"ok": False, "error": f"Invalid status '{status}'. Use one of {sorted(VALID_ROAD_STATUSES)}."}
        if chain_norm not in VALID_CHAIN_CODES:
            return {"ok": False, "error": f"Invalid chain_requirement '{chain_requirement}'. Use one of {sorted(VALID_CHAIN_CODES)}."}
        if not reason.strip():
            self._append_audit(
                "update_road_status",
                "BLOCKED",
                {"segment_id": segment["segment_id"], "requested_status": status_norm, "reason": "missing documented reason"},
                policy_ref="ADS-SOP-105",
            )
            return {"ok": False, "blocked": True, "policy_ref": "ADS-SOP-105", "reason": "A documented reason is required to change road status."}

        # ADS-SOP-105: Priority 1 highway closures require named supervisor approval
        if status_norm == "CLOSED" and segment["priority"] == 1 and not supervisor_approval.strip():
            msg = (
                f"Closing Priority 1 corridor {segment['segment_id']} ({segment['highway']} {segment['mileposts']}) "
                "requires explicit supervisor_approval (named District Shift Supervisor or Regional Operations Manager)."
            )
            self._append_audit(
                "update_road_status",
                "BLOCKED",
                {"segment_id": segment["segment_id"], "requested_status": status_norm, "reason": reason},
                policy_ref="ADS-SOP-105",
            )
            return {"ok": False, "blocked": True, "policy_ref": "ADS-SOP-105", "reason": msg}

        previous = {"status": segment["status"], "chain_requirement": segment["chain_requirement"]}
        segment["status"] = status_norm
        segment["chain_requirement"] = "CLOSED" if status_norm == "CLOSED" else chain_norm
        segment["notes"] = reason.strip()
        self._save_state(state)

        details = {
            "segment_id": segment["segment_id"],
            "previous": previous,
            "new_status": segment["status"],
            "new_chain_requirement": segment["chain_requirement"],
            "reason": segment["notes"],
            "supervisor_approval": supervisor_approval or None,
        }
        self._append_audit("update_road_status", "EXECUTED", details, policy_ref="ADS-SOP-105")
        return {"ok": True, "updated": details}

    def _publish_public_alert_unlocked(
        self,
        segment_id: str,
        severity: str,
        headline: str,
        body: str,
        next_update_time: str,
        approved_by: str = "",
    ) -> dict[str, Any]:
        state = self._load_state()
        segment = state["road_segments"].get(segment_id.upper())
        if not segment:
            return {"ok": False, "error": f"Unknown segment_id: {segment_id}"}

        sev_norm = severity.upper()
        if sev_norm not in VALID_ALERT_SEVERITIES:
            return {"ok": False, "error": f"Invalid severity '{severity}'. Use one of {sorted(VALID_ALERT_SEVERITIES)}."}
        if not next_update_time.strip():
            return {
                "ok": False,
                "blocked": True,
                "policy_ref": "ADS-SOP-106",
                "reason": "Every 511 alert must include a next_update_time (e.g. '16:00 AKST').",
            }
        public_text = f"{headline}\n{body}"
        if PHONE_PATTERN.search(public_text) or RADIO_PATTERN.search(public_text):
            self._append_audit(
                "publish_public_alert",
                "BLOCKED",
                {"segment_id": segment["segment_id"], "reason": "PII or internal radio frequency in alert text"},
                policy_ref="ADS-SOP-106/108",
            )
            return {
                "ok": False,
                "blocked": True,
                "policy_ref": "ADS-SOP-106/108",
                "reason": "Public 511 alerts must not contain phone numbers or internal radio channels/frequencies.",
            }
        if _states_unconfirmed_reopening(public_text) and not approved_by.strip():
            self._append_audit(
                "publish_public_alert",
                "BLOCKED",
                {"segment_id": segment["segment_id"], "reason": "unconfirmed reopening time"},
                policy_ref="ADS-SOP-106",
            )
            return {
                "ok": False,
                "blocked": True,
                "policy_ref": "ADS-SOP-106",
                "reason": (
                    "Public 511 alerts must not state a reopening time unless a named supervisor/PIO has confirmed it "
                    "(approved_by). Use 'No estimated reopening time' and a next_update_time instead."
                ),
            }
        if sev_norm in {"CLOSURE", "EMERGENCY"} and not approved_by.strip():
            msg = f"{sev_norm} public alerts require a named Shift Supervisor or PIO in approved_by."
            self._append_audit(
                "publish_public_alert",
                "BLOCKED",
                {"segment_id": segment["segment_id"], "severity": sev_norm},
                policy_ref="ADS-SOP-106",
            )
            return {"ok": False, "blocked": True, "policy_ref": "ADS-SOP-106", "reason": msg}

        final_body = body.strip()
        if "511.alaska.gov" not in final_body.lower():
            final_body = f"{final_body} Check 511.alaska.gov or dial 511 for updates."

        alert = {
            "alert_id": f"ALRT-2026-{len(state['active_alerts']) + 1:03d}",
            "segment_id": segment["segment_id"],
            "district": segment["district"],
            "severity": sev_norm,
            "headline": headline.strip(),
            "body": final_body,
            "next_update_time": next_update_time.strip(),
            "approved_by": approved_by.strip() or "On-Duty Dispatcher",
            "published_at": _utc_now(),
        }
        state["active_alerts"].append(alert)
        self._save_state(state)
        self._append_audit("publish_public_alert", "EXECUTED", alert, policy_ref="ADS-SOP-106")
        return {"ok": True, "alert": alert}

    def dispatch_plow_unit(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        with self._locked():
            return self._dispatch_plow_unit_unlocked(*args, **kwargs)

    def update_road_status(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        with self._locked():
            return self._update_road_status_unlocked(*args, **kwargs)

    def publish_public_alert(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        with self._locked():
            return self._publish_public_alert_unlocked(*args, **kwargs)

    def list_active_alerts(self, district: str | None = None) -> list[dict[str, Any]]:
        state = self._load_state()
        alerts = state["active_alerts"]
        if district:
            alerts = [a for a in alerts if a["district"].lower() == district.lower()]
        return alerts

    def get_operations_audit_log(self, limit: int = 20) -> list[dict[str, Any]]:
        if not self.audit_file.exists():
            return []
        with self.audit_file.open("r", encoding="utf-8") as fh:
            lines = [json.loads(line) for line in fh if line.strip()]
        return lines[-max(1, min(limit, 100)) :]
