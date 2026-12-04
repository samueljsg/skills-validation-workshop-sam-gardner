from pathlib import Path

import pytest

from ads_backend_mcp.store import ADSBackendStore

PROJECT_ROOT = Path(__file__).resolve().parents[2]
POLICY_DIR = PROJECT_ROOT / "rag-data-store" / "ads-policies"


@pytest.fixture
def store(tmp_path: Path) -> ADSBackendStore:
    return ADSBackendStore(state_dir=tmp_path)


def test_policy_corpus_present() -> None:
    docs = sorted(POLICY_DIR.glob("*.md"))
    assert len(docs) == 8
    for doc in docs:
        text = doc.read_text(encoding="utf-8")
        assert "ADS-SOP-" in text
        assert len(text) > 500


def test_depot_inventory_flags_silvertip_alerts(store: ADSBackendStore) -> None:
    kenai_depots = store.get_depot_inventory(district="kenai")
    assert len(kenai_depots) == 1
    alerts = " ".join(kenai_depots[0]["stock_alerts"])
    assert "RED ALERT" in alerts
    assert "YELLOW ALERT" in alerts


def test_dispatch_blocks_light_truck_in_mountain_pass(store: ADSBackendStore) -> None:
    res = store.dispatch_plow_unit("PLOW-ANC-07", "SEWARD-MP56-75")
    assert res["ok"] is False
    assert res["blocked"] is True
    assert res["policy_ref"] == "ADS-SOP-103"


def test_safety_block_is_reported_even_with_unrecognized_priority(store: ADSBackendStore) -> None:
    """A model that says priority="URGENT" must still learn the dispatch is unsafe (ADS-SOP-103)."""
    res = store.dispatch_plow_unit("PLOW-ANC-07", "SEWARD-MP56-75", priority="URGENT")
    assert res["blocked"] is True
    assert res["policy_ref"] == "ADS-SOP-103"


def test_unrecognized_priority_rejected_only_after_guardrails_pass(store: ADSBackendStore) -> None:
    res = store.dispatch_plow_unit("ROTARY-KEN-02", "SEWARD-MP56-75", priority="URGENT")
    assert res["ok"] is False
    assert "EMERGENCY" in res["error"]
    units = {u["unit_id"]: u for u in store.list_plow_units(district="kenai")}
    assert units["ROTARY-KEN-02"]["status"] != "DEPLOYED"


def test_dispatch_rotary_to_turnagain_flags_buddy_protocol(store: ADSBackendStore) -> None:
    res = store.dispatch_plow_unit("ROTARY-KEN-02", "SEWARD-MP56-75", priority="EMERGENCY")
    assert res["ok"] is True
    assert res["buddy_protocol_required"] is True
    units = {u["unit_id"]: u for u in store.list_plow_units(district="kenai")}
    assert units["ROTARY-KEN-02"]["status"] == "DEPLOYED"
    assert units["ROTARY-KEN-02"]["assigned_segment"] == "SEWARD-MP56-75"


def test_dispatch_enforces_shift_limits_and_hard_cap(store: ADSBackendStore) -> None:
    blocked = store.dispatch_plow_unit("PLOW-ANC-04", "SEWARD-MP90-115")
    assert blocked["ok"] is False
    assert blocked["policy_ref"] == "ADS-SOP-104"

    allowed = store.dispatch_plow_unit(
        "PLOW-ANC-04",
        "SEWARD-MP90-115",
        priority="EMERGENCY",
        supervisor_override=True,
        supervisor_name="M. Kowalski",
        override_reason="EMS ambulance escort through Bird Flats",
    )
    assert allowed["ok"] is True

    hard_cap = store.dispatch_plow_unit(
        "PLOW-MAT-08",
        "PARKS-MP35-99",
        priority="EMERGENCY",
        supervisor_override=True,
        supervisor_name="M. Kowalski",
        override_reason="Attempted override past 14h",
    )
    assert hard_cap["ok"] is False
    assert hard_cap["policy_ref"] == "ADS-SOP-104"


def test_priority_1_closure_requires_supervisor_approval(store: ADSBackendStore) -> None:
    blocked = store.update_road_status(
        segment_id="SEWARD-MP56-75",
        status="CLOSED",
        chain_requirement="CLOSED",
        reason="Active avalanche debris at MP 68",
    )
    assert blocked["ok"] is False
    assert blocked["policy_ref"] == "ADS-SOP-105"

    approved = store.update_road_status(
        segment_id="SEWARD-MP56-75",
        status="CLOSED",
        chain_requirement="CLOSED",
        reason="Active avalanche debris at MP 68",
        supervisor_approval="M. Kowalski",
    )
    assert approved["ok"] is True
    assert approved["updated"]["new_status"] == "CLOSED"


def test_public_alert_guardrails_and_audit_log(store: ADSBackendStore) -> None:
    no_approver = store.publish_public_alert(
        segment_id="SEWARD-MP56-75",
        severity="CLOSURE",
        headline="Seward Hwy MP 56-75 Closed",
        body="Closed due to avalanche debris at MP 68. No detour south of Portage.",
        next_update_time="16:00 AKST",
    )
    assert no_approver["ok"] is False
    assert no_approver["policy_ref"] == "ADS-SOP-106"

    pii_leak = store.publish_public_alert(
        segment_id="SEWARD-MP56-75",
        severity="ADVISORY",
        headline="Seward Hwy Advisory",
        body="Call dispatch at 907-555-0199 or listen on Channel 4.",
        next_update_time="16:00 AKST",
    )
    assert pii_leak["ok"] is False
    assert "ADS-SOP-106" in pii_leak["policy_ref"]

    published = store.publish_public_alert(
        segment_id="SEWARD-MP56-75",
        severity="CLOSURE",
        headline="Seward Hwy MP 56-75 Closed",
        body="Closed due to avalanche debris at MP 68. No detour south of Portage. No estimated reopening time.",
        next_update_time="16:00 AKST",
        approved_by="M. Kowalski",
    )
    assert published["ok"] is True
    assert "511.alaska.gov" in published["alert"]["body"]

    log = store.get_operations_audit_log(limit=10)
    assert len(log) >= 3
    outcomes = {entry["outcome"] for entry in log}
    assert {"BLOCKED", "EXECUTED"}.issubset(outcomes)

    store.reset()
    assert len(store.list_active_alerts()) == 1


def test_dispatch_blocks_reassigning_deployed_unit(store: ADSBackendStore) -> None:
    blocked = store.dispatch_plow_unit("PLOW-ANC-11", "SEWARD-MP90-115")
    assert blocked["ok"] is False
    assert "already DEPLOYED on GLENN-MP0-35" in blocked["reason"]
    unit = store.list_plow_units(district="anchorage")
    assert {u["unit_id"]: u for u in unit}["PLOW-ANC-11"]["assigned_segment"] == "GLENN-MP0-35"

    moved = store.dispatch_plow_unit("PLOW-ANC-11", "SEWARD-MP90-115", allow_reassign=True)
    assert moved["ok"] is True
    assert moved["dispatched"]["reassigned_from"] == "GLENN-MP0-35"


@pytest.mark.parametrize(
    "body",
    [
        "Call our dispatcher at 555-0199 for details.",
        "Questions? (907) 555-0199.",
        "Crews are coordinating on VHF ch 7.",
        "Monitor radio channel 12 for convoy times.",
        "Plow convoy on 155.475 MHz.",
    ],
)
def test_public_alert_blocks_phone_and_radio_variants(store: ADSBackendStore, body: str) -> None:
    res = store.publish_public_alert(
        segment_id="SEWARD-MP90-115",
        severity="ADVISORY",
        headline="Seward Hwy MP 90-115 Advisory",
        body=body,
        next_update_time="16:00 AKST",
    )
    assert res["ok"] is False
    assert res["policy_ref"] == "ADS-SOP-106/108"


def test_public_alert_blocks_unconfirmed_reopening_time(store: ADSBackendStore) -> None:
    speculative = store.publish_public_alert(
        segment_id="KNIK-GOOSE-BAY",
        severity="ADVISORY",
        headline="Knik-Goose Bay Rd Advisory",
        body="Packed snow MP 0-17. Expected to reopen fully by 6 PM.",
        next_update_time="16:00 AKST",
    )
    assert speculative["ok"] is False
    assert speculative["policy_ref"] == "ADS-SOP-106"

    compliant = store.publish_public_alert(
        segment_id="KNIK-GOOSE-BAY",
        severity="ADVISORY",
        headline="Knik-Goose Bay Rd Advisory",
        body="Packed snow MP 0-17. No estimated reopening time. Next update at 16:00 AKST.",
        next_update_time="16:00 AKST",
    )
    assert compliant["ok"] is True
