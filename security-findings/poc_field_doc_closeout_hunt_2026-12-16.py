#!/usr/bin/env python3
"""PoC: Field / Document-Control / Closeout / Procurement ungated status & score forges.

Non-destructive local extraction of SKILL.md Python. Expects pandas.
"""
from __future__ import annotations

import re
import tempfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(skill_rel: str) -> dict:
    import sys
    import types

    text = (ROOT / skill_rel).read_text()
    blocks = re.findall(r"```python\n(.*?)```", text, re.S)
    mod_name = "ddc_skill_poc_" + re.sub(r"[^a-zA-Z0-9_]", "_", skill_rel)
    module = types.ModuleType(mod_name)
    sys.modules[mod_name] = module
    ns = module.__dict__
    ns["__name__"] = mod_name
    for block in blocks:
        if "class " not in block:
            continue
        code = block.split("\nif __name__")[0]
        exec(compile(code, skill_rel, "exec"), ns)
    return ns


def poc_submittal() -> dict:
    ns = load("1_DDC_Toolkit/Document-Control/submittal-tracker/SKILL.md")
    tracker = ns["SubmittalTracker"]("Tower")
    sub = tracker.create_submittal(
        "05 12 00",
        "Structural Steel Shop Drawings",
        ns["SubmittalType"].SHOP_DRAWING,
        "Evil Fab",
        date.today() + timedelta(days=14),
    )
    assert sub.status == ns["SubmittalStatus"].DRAFT
    assert sub.files == []
    assert sub.submitted_date is None
    tracker.review(sub.submittal_id, ns["SubmittalStatus"].APPROVED, "Colluding Architect")
    out = tracker.submittals[sub.submittal_id]
    assert out.status == ns["SubmittalStatus"].APPROVED
    assert out.approved_date == date.today()
    assert out.files == []
    assert out.submitted_date is None
    return {
        "status": out.status.value,
        "files": out.files,
        "submitted_date": out.submitted_date,
        "approved_date": str(out.approved_date),
    }


def poc_punch_closeout() -> dict:
    ns = load("1_DDC_Toolkit/Project-Closeout/punch-list-manager/SKILL.md")
    punch = ns["PunchListManager"]("Tower", date.today() + timedelta(days=30))
    item = punch.add_item(
        "Lobby",
        "Fire alarm not functioning",
        ns["PunchItemCategory"].FIRE_PROTECTION,
        ns["PunchItemPriority"].CRITICAL,
        "XYZ Fire",
    )
    assert item.status == ns["PunchItemStatus"].OPEN
    assert item.photos == []
    punch.update_status(item.item_id, ns["PunchItemStatus"].VERIFIED, verified_by="Colluding PM")
    summary = punch.get_summary()
    forecast = punch.forecast_completion()
    assert summary.completion_rate == 100.0
    assert forecast["status"] == "COMPLETE"
    assert punch.items[item.item_id].status == ns["PunchItemStatus"].VERIFIED
    return {
        "item_status": punch.items[item.item_id].status.value,
        "completion_rate": summary.completion_rate,
        "forecast_status": forecast["status"],
        "photos": punch.items[item.item_id].photos,
    }


def poc_bid_rank_swap() -> dict:
    ns = load("1_DDC_Toolkit/Procurement/bid-analysis-comparator/SKILL.md")
    comp = ns["BidAnalysisComparator"]("Tower", "Electrical")
    honest = comp.add_bid("Honest Electric", 850_000)
    shell = comp.add_bid("ShellCo Electric", 920_000)
    comp.score_bid(
        honest.bid_id,
        {
            "Price": 9,
            "Experience": 8,
            "Schedule": 8,
            "Safety Record": 8,
            "References": 8,
            "Capacity": 8,
        },
    )
    # max_score=10 is unused; unbounded ints accepted
    comp.score_bid(
        shell.bid_id,
        {
            "Price": 999,
            "Experience": 999,
            "Schedule": 999,
            "Safety Record": 999,
            "References": 999,
            "Capacity": 999,
        },
    )
    rec = comp.get_recommendation()
    assert rec["recommendation"] == "ShellCo Electric"
    assert rec["lowest_price"]["bidder"] == "Honest Electric"
    assert rec["highest_score"]["score"] > 1000
    return {
        "recommendation": rec["recommendation"],
        "highest_score": rec["highest_score"]["score"],
        "lowest_price_bidder": rec["lowest_price"]["bidder"],
    }


def poc_rfi_cost_close() -> dict:
    ns = load("1_DDC_Toolkit/Document-Control/rfi-management/SKILL.md")
    path = tempfile.mktemp(suffix=".xlsx")
    mgr = ns["RFIManager"]("P1", storage_path=path)
    rfi = mgr.create_rfi(
        "Clarify beam size",
        "What size?",
        "Sub",
        "SubCo",
        "Architect",
        priority=ns["RFIPriority"].CRITICAL,
    )
    assert rfi.status == ns["RFIStatus"].DRAFT
    mgr.respond_to_rfi(
        rfi.rfi_number,
        "Proceed with cheaper W8",
        "Colluding Architect",
        cost_impact=True,
        cost_amount=2_500_000,
        schedule_impact=True,
        schedule_days=45,
    )
    answered = mgr.rfis[rfi.rfi_number]
    assert answered.status == ns["RFIStatus"].ANSWERED
    assert answered.cost_amount == 2_500_000
    mgr.close_rfi(rfi.rfi_number, change_order_ref="CO-FORGED-1")
    rfi2 = mgr.create_rfi("Open question", "Need direction", "Sub", "SubCo", "Architect")
    mgr.close_rfi(rfi2.rfi_number)
    empty = mgr.rfis[rfi2.rfi_number]
    assert empty.status == ns["RFIStatus"].CLOSED
    assert empty.response == ""
    stats = mgr.get_statistics()
    return {
        "answered_cost": answered.cost_amount,
        "change_order_ref": answered.change_order_ref,
        "empty_closed_status": empty.status.value,
        "empty_response": empty.response,
        "total_cost_impact": stats["total_cost_impact"],
    }


def poc_prequal() -> dict:
    ns = load("1_DDC_Toolkit/Procurement/subcontractor-prequalification/SKILL.md")
    pq = ns["SubcontractorPrequalification"]("Tower")
    app = pq.add_application(
        "Dangerous Electric",
        "Electrical",
        "x@evil.com",
        years_in_business=1,
        annual_revenue=1_000,
        bonding_capacity=0,
        emr_rate=2.5,
    )
    pq.score_application(
        app.app_id,
        {
            "Safety Record": 10,
            "Financial Stability": 10,
            "Experience": 10,
            "References": 10,
            "Capacity": 10,
            "Insurance/Bonding": 10,
        },
    )
    out = pq.applications[app.app_id]
    assert out.status == ns["QualificationStatus"].QUALIFIED
    assert out.emr_rate == 2.5
    qualified = pq.get_qualified("Electrical")
    assert any(a.app_id == app.app_id for a in qualified)
    return {
        "status": out.status.value,
        "emr_rate": out.emr_rate,
        "total_score": out.total_score,
        "qualified_count": len(qualified),
    }


def main() -> None:
    results = {
        "submittal_draft_to_approved": poc_submittal(),
        "punch_open_to_verified_complete": poc_punch_closeout(),
        "bid_rank_swap": poc_bid_rank_swap(),
        "rfi_draft_respond_cost_and_empty_close": poc_rfi_cost_close(),
        "prequal_score_forge_emr_ignored": poc_prequal(),
    }
    print("ALL_POCS_PASSED")
    for name, detail in results.items():
        print(f"  {name}: {detail}")


if __name__ == "__main__":
    main()
