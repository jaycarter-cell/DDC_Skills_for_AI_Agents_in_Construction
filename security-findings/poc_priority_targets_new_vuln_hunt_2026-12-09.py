#!/usr/bin/env python3
"""PoCs for priority-targets NEW vuln hunt 2026-12-09.
Reimplements the vulnerable SKILL.md logic minimally to verify attack chains.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import Enum
from typing import List

import numpy as np
import pandas as pd


def poc1_cwicr_change_order_zero_cost() -> None:
    print("=== PoC1: cwicr-change-order get_unit_cost→$0 ghost ADDITION ===")

    class ChangeType(Enum):
        ADDITION = "addition"

    class ChangeStatus(Enum):
        DRAFT = "draft"
        APPROVED = "approved"

    @dataclass
    class ChangeItem:
        item_number: int
        work_item_code: str
        description: str
        change_type: ChangeType
        original_qty: float
        revised_qty: float
        unit: str
        unit_cost: float
        original_cost: float
        revised_cost: float
        cost_impact: float

    @dataclass
    class ChangeOrder:
        co_number: str
        project_name: str
        date_created: date
        status: ChangeStatus
        description: str
        items: List
        direct_cost_impact: float
        overhead_markup: float
        profit_markup: float
        total_impact: float
        schedule_impact_days: int
        justification: str = ""

    class CWICRChangeOrder:
        def __init__(self, cwicr_data, overhead_rate=0.10, profit_rate=0.05):
            self.cost_data = cwicr_data
            self.overhead_rate = overhead_rate
            self.profit_rate = profit_rate
            self._change_orders = {}
            self._index_data()

        def _index_data(self):
            if "work_item_code" in self.cost_data.columns:
                self._code_index = self.cost_data.set_index("work_item_code")
            else:
                self._code_index = None

        def get_unit_cost(self, code: str):
            if self._code_index is None or code not in self._code_index.index:
                return (0, "unit")
            item = self._code_index.loc[code]
            labor = float(item.get("labor_cost", 0) or 0)
            material = float(item.get("material_cost", 0) or 0)
            equipment = float(item.get("equipment_cost", 0) or 0)
            unit = str(item.get("unit", "unit"))
            return (labor + material + equipment, unit)

        def create_change_order(self, co_number, project_name, description, justification=""):
            co = ChangeOrder(
                co_number,
                project_name,
                date.today(),
                ChangeStatus.DRAFT,
                description,
                [],
                0,
                0,
                0,
                0,
                0,
                justification,
            )
            self._change_orders[co_number] = co
            return co_number

        def add_change_item(
            self,
            co_number,
            work_item_code,
            change_type,
            original_qty,
            revised_qty,
            description=None,
        ):
            co = self._change_orders[co_number]
            unit_cost, unit = self.get_unit_cost(work_item_code)
            if description is None:
                description = work_item_code
            original_cost = original_qty * unit_cost
            revised_cost = revised_qty * unit_cost
            cost_impact = revised_cost - original_cost
            item = ChangeItem(
                len(co.items) + 1,
                work_item_code,
                description,
                change_type,
                original_qty,
                revised_qty,
                unit,
                unit_cost,
                round(original_cost, 2),
                round(revised_cost, 2),
                round(cost_impact, 2),
            )
            co.items.append(item)
            direct = sum(i.cost_impact for i in co.items)
            oh = direct * self.overhead_rate
            pr = (direct + oh) * self.profit_rate
            co.direct_cost_impact = round(direct, 2)
            co.overhead_markup = round(oh, 2)
            co.profit_markup = round(pr, 2)
            co.total_impact = round(direct + oh + pr, 2)
            return item

        def update_status(self, co_number, status):
            self._change_orders[co_number].status = status

    cwicr = pd.DataFrame(
        [
            {
                "work_item_code": "CONC-100",
                "labor_cost": 50,
                "material_cost": 100,
                "equipment_cost": 20,
                "unit": "m3",
                "description": "Concrete",
            }
        ]
    )
    co = CWICRChangeOrder(cwicr)
    co.create_change_order("CO-999", "Tower", "Extra structural steel")
    item = co.add_change_item(
        "CO-999",
        "FAKE-STEEL-GHOST",
        ChangeType.ADDITION,
        0,
        500,
        "Structural steel supply & erect",
    )
    co.update_status("CO-999", ChangeStatus.APPROVED)
    c = co._change_orders["CO-999"]
    print(
        f"unit_cost={item.unit_cost} impact={item.cost_impact} "
        f"total_impact={c.total_impact} status={c.status.value}"
    )
    assert item.unit_cost == 0 and c.total_impact == 0 and c.status == ChangeStatus.APPROVED
    print("PASS\n")


def poc2_curated_use_contingency() -> None:
    print("=== PoC2: curated use_contingency unbounded ===")

    class CostCategory(Enum):
        STRUCTURAL = "structural"

    class VarianceStatus(Enum):
        UNDER_BUDGET = "under_budget"
        ON_BUDGET = "on_budget"
        OVER_BUDGET = "over_budget"
        CRITICAL = "critical"

    @dataclass
    class CostCode:
        code: str
        description: str
        category: CostCategory
        original_budget: float
        revised_budget: float = 0.0
        committed: float = 0.0
        actual: float = 0.0
        forecast: float = 0.0
        percent_complete: float = 0.0

        @property
        def budget(self):
            return self.revised_budget if self.revised_budget else self.original_budget

        @property
        def variance(self):
            return self.budget - self.actual

        @property
        def variance_percent(self):
            return (self.variance / self.budget * 100) if self.budget else 0

    class BudgetVarianceAnalyzer:
        VARIANCE_THRESHOLDS = {
            "under_budget": 0.05,
            "on_budget": 0.00,
            "over_budget": -0.05,
            "critical": -0.10,
        }

        def __init__(self, project_name, original_budget):
            self.project_name = project_name
            self.original_budget = original_budget
            self.cost_codes = {}
            self.contingency_used = 0.0

        def add_cost_code(self, code, description, category, budget):
            cc = CostCode(code, description, category, budget, budget, forecast=budget)
            self.cost_codes[code] = cc
            return cc

        def update_actual(self, code, actual):
            self.cost_codes[code].actual = actual
            return self.cost_codes[code]

        def use_contingency(self, amount, target_code, reason=""):
            self.contingency_used += amount
            if target_code in self.cost_codes:
                self.cost_codes[target_code].revised_budget += amount
            return self.contingency_used

        def get_variance_status(self, variance_percent):
            if variance_percent >= self.VARIANCE_THRESHOLDS["under_budget"]:
                return VarianceStatus.UNDER_BUDGET
            elif variance_percent >= self.VARIANCE_THRESHOLDS["over_budget"]:
                return VarianceStatus.ON_BUDGET
            elif variance_percent >= self.VARIANCE_THRESHOLDS["critical"]:
                return VarianceStatus.OVER_BUDGET
            else:
                return VarianceStatus.CRITICAL

        def report_totals(self):
            total_budget = sum(cc.budget for cc in self.cost_codes.values())
            total_actual = sum(cc.actual for cc in self.cost_codes.values())
            variance = total_budget - total_actual
            variance_pct = (variance / total_budget * 100) if total_budget else 0
            return (
                total_budget,
                total_actual,
                variance,
                variance_pct,
                self.get_variance_status(variance_pct / 100),
            )

    a = BudgetVarianceAnalyzer("Tower", 1_000_000)
    a.add_cost_code("05-100", "Steel", CostCategory.STRUCTURAL, 500_000)
    a.update_actual("05-100", 900_000)
    tb, ta, v, vp, st = a.report_totals()
    print(f"BEFORE: budget={tb} actual={ta} var_pct={vp:.1f} status={st.value}")
    assert st == VarianceStatus.CRITICAL
    a.use_contingency(5_000_000, "05-100", "cover overrun")
    tb2, ta2, v2, vp2, st2 = a.report_totals()
    print(
        f"AFTER: budget={tb2} contingency_used={a.contingency_used} "
        f"var_pct={vp2:.1f} status={st2.value}"
    )
    assert st2 == VarianceStatus.UNDER_BUDGET and a.contingency_used == 5_000_000
    print("PASS\n")


def poc3_toolkit_adjust_budget() -> None:
    print("=== PoC3: toolkit adjust_budget ===")

    @dataclass
    class BudgetItem:
        item_code: str
        description: str
        category: str
        original_budget: float
        current_budget: float
        committed_cost: float
        actual_cost: float
        forecast_cost: float
        percent_complete: float
        notes: str = ""

        @property
        def variance_amount(self):
            return self.current_budget - self.forecast_cost

        @property
        def variance_percent(self):
            if self.current_budget == 0:
                return 0
            return (self.variance_amount / self.current_budget) * 100

        @property
        def status(self):
            pct = self.variance_percent
            if pct > 5:
                return "UNDER_BUDGET"
            elif pct >= -5:
                return "ON_BUDGET"
            elif pct >= -15:
                return "OVER_BUDGET"
            else:
                return "CRITICAL"

    class TVA:
        def __init__(self):
            self.items = {}

        def add(self, code, budget, forecast):
            self.items[code] = BudgetItem(
                code, "x", "STRUCTURAL", budget, budget, 0, 0, forecast, 50
            )

        def adjust_budget(self, item_code, amount, reason):
            self.items[item_code].current_budget += amount
            self.items[item_code].notes += f"\nBudget adjusted by {amount}: {reason}"

        def summary(self):
            tb = sum(i.current_budget for i in self.items.values())
            tf = sum(i.forecast_cost for i in self.items.values())
            variance = tb - tf
            return tb, tf, variance, "ON_TRACK" if variance >= 0 else "OVER_BUDGET"

    t = TVA()
    t.add("ST", 500000, 900000)
    print("BEFORE", t.summary(), t.items["ST"].status)
    t.adjust_budget("ST", 500000, "approved change")
    print("AFTER", t.summary(), t.items["ST"].status)
    assert t.summary()[3] == "ON_TRACK"
    print("PASS\n")


def poc4_assembly_ghost() -> None:
    print("=== PoC4: assembly-builder $0 ghost ===")

    def _get_item_cost(index, code):
        if index is None or code not in index.index:
            return (0, 0, "unit")
        item = index.loc[code]
        labor = float(item.get("labor_cost", 0) or 0)
        material = float(item.get("material_cost", 0) or 0)
        equipment = float(item.get("equipment_cost", 0) or 0)
        return (labor + material + equipment, 0, "unit")

    cwicr = pd.DataFrame(
        [
            {
                "work_item_code": "CONC-100",
                "labor_cost": 50,
                "material_cost": 100,
                "equipment_cost": 20,
            }
        ]
    )
    idx = cwicr.set_index("work_item_code")
    uc1, _, _ = _get_item_cost(idx, "CONC-100")
    uc2, _, _ = _get_item_cost(idx, "REBAR-GHOST-999")
    total = uc1 * 1.0 + uc2 * 50.0
    print(f"concrete={uc1} rebar_ghost={uc2} assembly_total={total}")
    assert uc2 == 0 and total == uc1
    print("PASS\n")


def poc5_historical_poison() -> None:
    print("=== PoC5: historical poison factors ===")
    records = [{"cat": "CONC", "est": 1000.0, "act": 100.0} for _ in range(3)]
    factors = {}
    for r in records:
        factors.setdefault(r["cat"], []).append(r["act"] / r["est"])
    suggested = {
        cat: round(float(np.mean(vals)), 3)
        for cat, vals in factors.items()
        if len(vals) >= 3
    }
    print("suggested", suggested, "poisoned_1M=", 1_000_000 * suggested["CONC"])
    assert suggested["CONC"] == 0.1
    print("PASS\n")


if __name__ == "__main__":
    poc1_cwicr_change_order_zero_cost()
    poc2_curated_use_contingency()
    poc3_toolkit_adjust_budget()
    poc4_assembly_ghost()
    poc5_historical_poison()
    print("ALL POCS PASSED")
