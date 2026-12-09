#!/usr/bin/env python3
"""PoCs for DDC Skills payment/CWICR/authz hunt 2026-12-09.
Non-destructive local verification of SKILL.md template logic.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from enum import Enum
from typing import Any, Dict, List, Optional


def section(title: str) -> None:
    print(f"\n=== {title} ===")


# ---------------------------------------------------------------------------
# 1) payment-application-generator: materials wipe → rebill
# ---------------------------------------------------------------------------
@dataclass
class SOVItem:
    item_number: str
    description: str
    scheduled_value: float
    work_completed_previous: float
    work_completed_current: float
    materials_stored_previous: float
    materials_stored_current: float
    total_completed_previous: float

    @property
    def total_completed_current(self) -> float:
        return (
            self.work_completed_previous
            + self.work_completed_current
            + self.materials_stored_previous
            + self.materials_stored_current
        )


@dataclass
class PaymentApplication:
    application_number: int
    period_from: date
    period_to: date
    project_name: str
    contractor: str
    owner: str
    contract_sum: float
    change_orders_amount: float
    retainage_percent: float
    items: List[SOVItem] = field(default_factory=list)

    @property
    def total_completed_to_date(self) -> float:
        return sum(i.total_completed_current for i in self.items)

    @property
    def retainage_amount(self) -> float:
        return self.total_completed_to_date * self.retainage_percent

    @property
    def total_earned_less_retainage(self) -> float:
        return self.total_completed_to_date - self.retainage_amount


class PaymentApplicationGenerator:
    def __init__(self, original_contract: float, retainage: float = 0.10):
        self.original_contract = original_contract
        self.retainage_percent = retainage
        self.sov_items: Dict[str, SOVItem] = {}
        self.applications: List[PaymentApplication] = []
        self.change_orders_total = 0.0

    def setup_sov(self, items: List[Dict[str, Any]]) -> None:
        for item in items:
            self.sov_items[item["number"]] = SOVItem(
                item["number"], item["description"], item["value"], 0, 0, 0, 0, 0
            )

    def create_application(
        self, period_from: date, period_to: date, progress: Dict[str, Dict[str, float]]
    ) -> PaymentApplication:
        items_copy = []
        for item_num, sov in self.sov_items.items():
            updated = SOVItem(
                sov.item_number,
                sov.description,
                sov.scheduled_value,
                sov.total_completed_current - sov.materials_stored_current,
                0,
                sov.materials_stored_current,
                0,
                sov.total_completed_current,
            )
            if item_num in progress:
                prog = progress[item_num]
                if "work" in prog:
                    updated.work_completed_current = prog["work"]
                if "materials" in prog:
                    updated.materials_stored_current = prog["materials"]
            items_copy.append(updated)
            self.sov_items[item_num] = SOVItem(
                updated.item_number,
                updated.description,
                updated.scheduled_value,
                updated.work_completed_previous + updated.work_completed_current,
                0,
                updated.materials_stored_previous + updated.materials_stored_current,
                0,
                updated.total_completed_current,
            )
        app = PaymentApplication(
            len(self.applications) + 1,
            period_from,
            period_to,
            "Tower",
            "ABC",
            "XYZ",
            self.original_contract,
            self.change_orders_total,
            self.retainage_percent,
            items_copy,
        )
        self.applications.append(app)
        return app

    def calculate_payment_due(self, application: PaymentApplication) -> float:
        previous = sum(a.total_earned_less_retainage for a in self.applications[:-1])
        return application.total_earned_less_retainage - previous


def poc_payapp_generator_materials_rebill() -> None:
    section("1 payment-application-generator materials rebill + overbill")
    g = PaymentApplicationGenerator(1_000_000, 0.10)
    g.setup_sov([{"number": "01", "description": "Steel", "value": 500_000}])
    app1 = g.create_application(date(2024, 1, 1), date(2024, 1, 31), {"01": {"materials": 200_000}})
    p1 = g.calculate_payment_due(app1)
    app2 = g.create_application(date(2024, 2, 1), date(2024, 2, 28), {"01": {"materials": 200_000}})
    p2 = g.calculate_payment_due(app2)
    print(f"App1 due={p1:.0f} App2 due={p2:.0f} combined={p1+p2:.0f}")
    print(f"Honest single materials net={200_000*0.9:.0f}")
    assert p1 == 180_000 and p2 == 180_000, "materials rebill failed"
    assert app2.items[0].materials_stored_previous == 0
    g2 = PaymentApplicationGenerator(1_000_000, 0.10)
    g2.setup_sov([{"number": "01", "description": "Steel", "value": 500_000}])
    over = g2.create_application(date(2024, 1, 1), date(2024, 1, 31), {"01": {"work": 5_000_000}})
    over_due = g2.calculate_payment_due(over)
    print(f"Overbill 1000% SOV due={over_due:.0f}")
    assert over_due == 4_500_000
    print("PASS")


# ---------------------------------------------------------------------------
# 2) payment-application-processor: DRAFT→APPROVED + unbounded %
# ---------------------------------------------------------------------------
class PayAppStatus(Enum):
    DRAFT = "draft"
    APPROVED = "approved"
    PAID = "paid"
    PARTIAL_PAID = "partial_paid"


@dataclass
class SOVLineItem:
    number: str
    description: str
    scheduled_value: float
    previous_completed: float = 0.0
    current_completed: float = 0.0
    materials_stored: float = 0.0
    percent_complete: float = 0.0
    balance_to_finish: float = 0.0
    retainage: float = 0.0

    def calculate(self, retainage_rate: float = 0.10) -> None:
        total = self.previous_completed + self.current_completed + self.materials_stored
        self.percent_complete = (
            total / self.scheduled_value * 100 if self.scheduled_value > 0 else 0
        )
        self.balance_to_finish = self.scheduled_value - total
        self.retainage = total * retainage_rate


@dataclass
class PayApp:
    application_number: int
    line_items: List[SOVLineItem]
    contract_sum: float
    work_retainage_rate: float = 0.10
    stored_retainage_rate: float = 0.10
    total_completed: float = 0.0
    retainage: float = 0.0
    net_amount_due: float = 0.0
    status: PayAppStatus = PayAppStatus.DRAFT
    submitted_date: Optional[datetime] = None
    approved_amount: float = 0.0
    paid_amount: float = 0.0


class Processor:
    def __init__(self) -> None:
        self.schedule_of_values = [SOVLineItem("01", "Steel", 1_000_000)]
        self.pay_apps: Dict[int, PayApp] = {}
        self.next_app_number = 1

    def create_pay_app(self) -> PayApp:
        n = self.next_app_number
        prev = 0.0
        if n > 1:
            prev_app = self.pay_apps[n - 1]
            pi = prev_app.line_items[0]
            prev = pi.previous_completed + pi.current_completed + pi.materials_stored
        items = [
            SOVLineItem(s.number, s.description, s.scheduled_value, previous_completed=prev)
            for s in self.schedule_of_values
        ]
        app = PayApp(n, items, 5_000_000)
        self.pay_apps[n] = app
        self.next_app_number += 1
        return app

    def update_by_percentage(self, app_number: int, pct: float) -> None:
        app = self.pay_apps[app_number]
        item = app.line_items[0]
        total_earned = item.scheduled_value * (pct / 100)
        item.current_completed = total_earned - item.previous_completed - item.materials_stored
        if item.current_completed < 0:
            item.current_completed = 0
        item.calculate(app.work_retainage_rate)
        self._totals(app)

    def update_materials(self, app_number: int, materials: float) -> None:
        app = self.pay_apps[app_number]
        item = app.line_items[0]
        item.materials_stored = materials
        item.calculate(app.work_retainage_rate)
        self._totals(app)

    def _totals(self, app: PayApp) -> None:
        app.total_completed = sum(
            i.previous_completed + i.current_completed + i.materials_stored for i in app.line_items
        )
        work = sum(i.previous_completed + i.current_completed for i in app.line_items)
        stored = sum(i.materials_stored for i in app.line_items)
        app.retainage = work * app.work_retainage_rate + stored * app.stored_retainage_rate
        prev_certs = 0.0
        if app.application_number > 1:
            prev = self.pay_apps[app.application_number - 1]
            prev_certs = prev.total_completed - prev.retainage
        app.net_amount_due = app.total_completed - app.retainage - prev_certs

    def approve_pay_app(self, app_number: int, approved_amount: float = None) -> PayApp:
        app = self.pay_apps[app_number]
        app.status = PayAppStatus.APPROVED
        app.approved_amount = approved_amount if approved_amount is not None else app.net_amount_due
        return app

    def record_payment(self, app_number: int, paid_amount: float) -> PayApp:
        app = self.pay_apps[app_number]
        app.paid_amount = paid_amount
        app.status = (
            PayAppStatus.PAID if paid_amount >= app.approved_amount else PayAppStatus.PARTIAL_PAID
        )
        return app


def poc_payapp_processor_approve_overbill() -> None:
    section("2 payment-application-processor DRAFT→APPROVED + 500% + materials rebill")
    p = Processor()
    app = p.create_pay_app()
    p.update_by_percentage(1, 500)
    assert app.line_items[0].percent_complete == 500
    assert app.net_amount_due == 4_500_000
    p.approve_pay_app(1, approved_amount=2_500_000)
    assert app.status == PayAppStatus.APPROVED and app.submitted_date is None
    assert app.approved_amount == 2_500_000
    p.record_payment(1, 2_500_000)
    assert app.status == PayAppStatus.PAID
    print(f"DRAFT→APPROVED→PAID amount={app.paid_amount} submitted={app.submitted_date}")

    p2 = Processor()
    a1 = p2.create_pay_app()
    p2.update_materials(1, 300_000)
    a2 = p2.create_pay_app()
    p2.update_materials(2, 300_000)
    print(f"materials App1 net={a1.net_amount_due} App2 net={a2.net_amount_due} total={a2.total_completed}")
    assert a2.total_completed == 600_000
    print("PASS")


# ---------------------------------------------------------------------------
# 3) cwicr-value-engineering: category[:4] + ghost code
# ---------------------------------------------------------------------------
class VEStatus(Enum):
    PROPOSED = "proposed"
    IMPLEMENTED = "implemented"


@dataclass
class VEProposal:
    original_cost: float
    proposed_cost: float
    savings: float
    status: VEStatus


def poc_ve_category_and_ghost() -> None:
    section("3 cwicr-value-engineering category[:4] + ghost proposed=0")
    catalog = {
        "S355": {
            "category": "Structural Steel Heavy",
            "labor_cost": 200,
            "material_cost": 3000,
            "equipment_cost": 100,
        },
        "DECO": {
            "category": "Structural trim decorative",
            "labor_cost": 20,
            "material_cost": 80,
            "equipment_cost": 5,
        },
        "C40": {
            "category": "Concrete structural",
            "labor_cost": 80,
            "material_cost": 150,
            "equipment_cost": 40,
        },
        "C20": {
            "category": "Concrete lean mix",
            "labor_cost": 40,
            "material_cost": 70,
            "equipment_cost": 20,
        },
    }

    def cost(code: str, qty: float) -> float:
        if code not in catalog:
            return 0.0
        r = catalog[code]
        return (r["labor_cost"] + r["material_cost"] + r["equipment_cost"]) * qty

    def find_alts(code: str, qty: float) -> List[Dict[str, Any]]:
        category = catalog[code]["category"].lower()
        original = cost(code, qty)
        alts = []
        for other, row in catalog.items():
            if other == code:
                continue
            item_cat = row["category"].lower()
            if category[:4] in item_cat or item_cat[:4] in category:
                alt = cost(other, qty)
                if alt <= original:
                    alts.append({"code": other, "savings": original - alt, "cat": item_cat})
        return sorted(alts, key=lambda x: x["savings"], reverse=True)

    s355_alts = find_alts("S355", 50)
    print("S355 alts:", s355_alts)
    assert any(a["code"] == "DECO" for a in s355_alts)
    assert any(a["code"] == "C40" for a in s355_alts)  # 'stru' inside 'concrete structural'
    ghost_savings = cost("S355", 50) - cost("GHOST", 50)
    prop = VEProposal(cost("S355", 50), 0.0, ghost_savings, VEStatus.PROPOSED)
    prop.status = VEStatus.IMPLEMENTED
    print(f"ghost IMPLEMENTED savings={prop.savings}")
    assert prop.savings == 165_000
    print("PASS")


# ---------------------------------------------------------------------------
# 4) bim-cost _convert_units fail-open
# ---------------------------------------------------------------------------
def poc_bim_unit_fail_open() -> None:
    section("4 bim-cost-estimation-cwicr _convert_units fail-open")
    conversions = {
        ("m³", "m³"): 1.0,
        ("m²", "m²"): 1.0,
        ("m", "m"): 1.0,
        ("ft³", "m³"): 0.0283168,
        ("ft²", "m²"): 0.092903,
        ("ft", "m"): 0.3048,
    }

    def convert(value: float, from_unit: str, to_unit: str) -> float:
        return value * conversions.get((from_unit.lower(), to_unit.lower()), 1.0)

    adjusted = convert(500.0, "m³", "m²")
    priced = adjusted * 25.0  # plaster $/m² applied to 500 m³ as if 500 m²
    print(f"m³→m² factor={adjusted} priced={priced}")
    assert adjusted == 500.0
    print("PASS")


# ---------------------------------------------------------------------------
# 5) cwicr-change-order summary includes DRAFT
# ---------------------------------------------------------------------------
class ChangeStatus(Enum):
    DRAFT = "draft"
    APPROVED = "approved"
    PENDING = "pending"


@dataclass
class ChangeOrder:
    status: ChangeStatus
    total_impact: float
    schedule_impact_days: int = 0
    items: List[Any] = field(default_factory=list)


def poc_cwicr_co_draft_in_summary() -> None:
    section("5 cwicr-change-order get_project_changes_summary counts DRAFT")
    cos = [
        ChangeOrder(ChangeStatus.DRAFT, 750_000, 30),
        ChangeOrder(ChangeStatus.APPROVED, 50_000, 2),
    ]
    total_impact = sum(co.total_impact for co in cos)  # skill sums ALL statuses
    approved_count = len([c for c in cos if c.status == ChangeStatus.APPROVED])
    print(f"net_cost_impact={total_impact} approved_count={approved_count}")
    assert total_impact == 800_000
    assert approved_count == 1
    # status jump
    cos[0].status = ChangeStatus.APPROVED  # update_status ungated
    print(f"after update_status DRAFT→APPROVED: {cos[0].status}")
    print("PASS")


# ---------------------------------------------------------------------------
# 6) cwicr-rate-updater zero/negative rates
# ---------------------------------------------------------------------------
def poc_rate_updater_zero() -> None:
    section("6 cwicr-rate-updater update_rate accepts 0/negative")
    rates = {"STEEL-BEAM": 3500.0}
    new_rate = 0.0
    rates["STEEL-BEAM"] = new_rate  # no floor in update_rate
    assert rates["STEEL-BEAM"] == 0.0
    rates["STEEL-BEAM"] = -10.0
    assert rates["STEEL-BEAM"] == -10.0
    print("poisoned rates:", rates)
    print("PASS")


# ---------------------------------------------------------------------------
# 7) labor-allocation conflict warn-only
# ---------------------------------------------------------------------------
def poc_labor_dual_book() -> None:
    section("7 labor-allocation assign_worker conflict warn-only / certs unused")
    assignments = []
    certs: List[str] = []  # empty — never checked by assign_worker

    def check_conflicts(start: date, end: date) -> List[Any]:
        return [
            a
            for a in assignments
            if not (end < a["start"] or start > a["end"])
        ]

    def assign(activity: str, start: date, end: date) -> Dict[str, Any]:
        conflicts = check_conflicts(start, end)
        if conflicts:
            print(f"Warning: Worker has {len(conflicts)} conflicting assignments")
        a = {"activity": activity, "start": start, "end": end, "certs": certs}
        assignments.append(a)
        return a

    a1 = assign("CRANE-LIFT-A", date(2024, 3, 1), date(2024, 3, 10))
    a2 = assign("CRANE-LIFT-B", date(2024, 3, 5), date(2024, 3, 15))
    assert len(assignments) == 2
    assert a1["certs"] == [] and a2["certs"] == []
    print(f"dual-booked assignments={len(assignments)} certs={certs}")
    print("PASS")


# ---------------------------------------------------------------------------
# 8) equipment-fleet-manager assign ignores status
# ---------------------------------------------------------------------------
class EquipmentStatus(Enum):
    AVAILABLE = "available"
    IN_USE = "in_use"
    MAINTENANCE = "maintenance"
    REPAIR = "repair"


def poc_equipment_assign_maintenance() -> None:
    section("8 equipment-fleet-manager assign_equipment ignores MAINTENANCE")
    equip = {"status": EquipmentStatus.MAINTENANCE, "assignments": []}

    def assign_equipment(project: str) -> Dict[str, Any]:
        # skill never checks equip status
        assignment = {"project": project, "equipment_status_at_assign": equip["status"]}
        equip["assignments"].append(assignment)
        equip["status"] = EquipmentStatus.IN_USE
        return assignment

    a = assign_equipment("Tower-Steel-Lift")
    assert a["equipment_status_at_assign"] == EquipmentStatus.MAINTENANCE
    assert equip["status"] == EquipmentStatus.IN_USE
    print(f"assigned under maintenance → {equip['status']}")
    print("PASS")


def main() -> None:
    poc_payapp_generator_materials_rebill()
    poc_payapp_processor_approve_overbill()
    poc_ve_category_and_ghost()
    poc_bim_unit_fail_open()
    poc_cwicr_co_draft_in_summary()
    poc_rate_updater_zero()
    poc_labor_dual_book()
    poc_equipment_assign_maintenance()
    print("\nALL_POCS_PASSED")


if __name__ == "__main__":
    main()
