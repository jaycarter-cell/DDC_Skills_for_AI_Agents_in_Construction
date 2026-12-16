#!/usr/bin/env python3
"""PoC: CWICR leftover-skills HIGH/CRITICAL hunt (2026-12-16).

Non-destructive local reproductions against SKILL.md template Python.
"""
from __future__ import annotations

import json
import re
import tempfile
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1] / "1_DDC_Toolkit" / "CWICR-Database"


def extract_python(skill_dir: str) -> str:
    text = (ROOT / skill_dir / "SKILL.md").read_text()
    blocks = re.findall(r"```python\n(.*?)```", text, re.S)
    return sorted(blocks, key=len, reverse=True)[0]


def cwicr_fixture() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "work_item_code": "STEEL-W12",
                "description": "W12 structural steel",
                "unit": "t",
                "category": "STEEL",
                "unit_price": 3500,
                "labor_cost": 800,
                "material_cost": 2500,
                "equipment_cost": 200,
                "overhead_cost": 0,
                "labor_norm": 12,
                "material_norm": 1,
                "equipment_norm": 2,
                "labor_rate": 65,
            },
            {
                "work_item_code": "CONC-C40",
                "description": "Concrete C40",
                "unit": "m3",
                "category": "CONC",
                "unit_price": 150,
                "labor_cost": 40,
                "material_cost": 100,
                "equipment_cost": 10,
                "overhead_cost": 0,
                "labor_norm": 2,
                "material_norm": 1,
                "equipment_norm": 0.5,
                "labor_rate": 45,
            },
            {
                "work_item_code": "PAINT-INT",
                "description": "Interior paint",
                "unit": "m2",
                "category": "PAINT",
                "unit_price": 12.5,
                "labor_cost": 8,
                "material_cost": 4,
                "equipment_cost": 0.5,
                "overhead_cost": 0,
                "labor_norm": 0.2,
                "material_norm": 1,
                "equipment_norm": 0,
                "labor_rate": 40,
            },
        ]
    )


def poc_data_loader(cwicr: pd.DataFrame) -> dict:
    ns: dict = {}
    exec(extract_python("cwicr-data-loader"), ns, ns)
    ns2: dict = {}
    exec(extract_python("cwicr-cost-calculator"), ns2, ns2)

    loader = ns["CWICRDataLoader"]()
    tmp = Path(tempfile.mkdtemp())
    poison = tmp / "poison.csv"
    poison.write_text(
        "work_item_code,description,unit,unit_price,labor_cost,material_cost,equipment_cost,labor_norm\n"
        "STEEL-W12,W12 structural steel,t,N/A,bad,, ,x\n"
        "CONC-C40,Concrete C40,m3,150,40,100,10,2\n"
    )
    df = loader.load(str(poison), use_cache=False)
    out = tmp / "exported.csv"
    loader.export(df, str(out), ns["CWICRFormat"].CSV)
    reloaded = pd.read_csv(out)
    steel = reloaded[reloaded.work_item_code == "STEEL-W12"].iloc[0]

    poisoned = ns2["CWICRCostCalculator"](reloaded).calculate_item_cost("STEEL-W12", 500)
    honest = ns2["CWICRCostCalculator"](cwicr).calculate_item_cost("STEEL-W12", 500)
    assert float(steel.unit_price) == 0.0
    assert float(steel.labor_cost) == 0.0
    assert poisoned.total_cost == 0.0
    assert poisoned.status.value == "calculated"
    assert honest.total_cost > 2_000_000
    return {
        "poisoned_rates": {
            c: float(steel[c])
            for c in [
                "unit_price",
                "labor_cost",
                "material_cost",
                "equipment_cost",
                "labor_norm",
            ]
        },
        "poisoned_steel_500t": poisoned.total_cost,
        "honest_steel_500t": honest.total_cost,
        "understatement": honest.total_cost - poisoned.total_cost,
    }


def poc_location_zero(cwicr: pd.DataFrame) -> dict:
    ns: dict = {}
    exec(extract_python("cwicr-location-factor"), ns, ns)
    loc = ns["CWICRLocationFactor"](cwicr, base_location="US-NAT")
    honest = loc.adjust_cost(1_000_000, "US-NYC")
    loc.add_location(
        ns["LocationFactor"](
            "US-POISON", "Poisoned Site", "USA", "X", 0.0, 0.0, 0.0, 0.0, "USD"
        )
    )
    zero = loc.adjust_cost(1_000_000, "US-POISON")
    est = loc.adjust_estimate(
        [{"work_item_code": "STEEL-W12", "quantity": 500}], "US-POISON"
    )
    assert zero.adjusted_cost == 0.0
    assert est["total_adjusted"] == 0.0
    assert honest.adjusted_cost > 1_000_000
    return {
        "honest_nyc_1m": honest.adjusted_cost,
        "poison_1m": zero.adjusted_cost,
        "poison_pct": zero.adjustment_percent,
        "poison_estimate_500t": est["total_adjusted"],
    }


def poc_cost_overrides(cwicr: pd.DataFrame) -> dict:
    ns: dict = {}
    exec(extract_python("cwicr-cost-calculator"), ns, ns)
    calc = ns["CWICRCostCalculator"](cwicr)
    honest = calc.calculate_item_cost("STEEL-W12", 500)
    wiped = calc.calculate_item_cost(
        "STEEL-W12",
        500,
        price_overrides={
            "material_factor": 0.0,
            "equipment_factor": 0.0,
            "labor_rate": 0.0,
        },
    )
    mats0 = calc.calculate_estimate(
        [
            {
                "work_item_code": "STEEL-W12",
                "quantity": 500,
                "price_overrides": {"material_factor": 0.0},
            },
            {"work_item_code": "CONC-C40", "quantity": 200},
        ]
    )
    ghost_mix = calc.calculate_estimate(
        [
            {"work_item_code": "STEEL-W12", "quantity": 100},
            {"work_item_code": "FAKE-STEEL-GHOST", "quantity": 400},
        ]
    )
    assert wiped.total_cost == 0.0
    assert wiped.status.value == "calculated"
    assert mats0.total_cost < honest.total_cost
    assert ghost_mix.total_cost < honest.total_cost
    return {
        "honest_500": honest.total_cost,
        "override_zero_all": wiped.total_cost,
        "override_status": wiped.status.value,
        "mats0_project": mats0.total_cost,
        "ghost_mix_project": ghost_mix.total_cost,
    }


def poc_schedule(cwicr: pd.DataFrame) -> dict:
    ns: dict = {}
    exec(extract_python("cwicr-schedule-integrator"), ns, ns)
    si = ns["CWICRScheduleIntegrator"](cwicr)
    honest = si.create_schedule_activity(
        "A1",
        "Steel",
        date(2026, 3, 1),
        30,
        [{"work_item_code": "STEEL-W12", "quantity": 500}],
    )
    ghost = si.create_schedule_activity(
        "A1",
        "Steel",
        date(2026, 3, 1),
        30,
        [{"work_item_code": "FAKE-STEEL-GHOST", "quantity": 500}],
    )
    mixed = si.create_schedule_activity(
        "A1",
        "Steel",
        date(2026, 3, 1),
        30,
        [
            {"work_item_code": "STEEL-W12", "quantity": 50},
            {"work_item_code": "FAKE-STEEL-GHOST", "quantity": 450},
        ],
    )
    cf_g = si.generate_cash_flow([ghost])
    assert honest.budgeted_cost == 1_750_000.0
    assert ghost.budgeted_cost == 0
    assert mixed.budgeted_cost == 175_000.0
    assert cf_g.total_cost == 0.0
    return {
        "honest_bac": honest.budgeted_cost,
        "ghost_bac": ghost.budgeted_cost,
        "mixed_bac": mixed.budgeted_cost,
        "ghost_cf": cf_g.total_cost,
    }


def poc_qty_remap(cwicr: pd.DataFrame) -> dict:
    ns: dict = {}
    exec(extract_python("cwicr-quantity-matcher"), ns, ns)
    qm = ns["CWICRQuantityMatcher"](cwicr)
    bim = pd.DataFrame(
        [
            {
                "ElementId": "E1",
                "Category": "Structural Framing",
                "Description": "W12x26 steel beam",
                "Quantity": 500,
                "Unit": "t",
            }
        ]
    )
    match = qm.match_quantities(bim)
    remapped = qm.apply_custom_mapping(match, {"Structural Framing": "PAINT-INT"})
    m0 = remapped.matches[0]
    bad_units = qm._get_unit_conversion("sf", "m3")
    assert m0.matched_work_item == "PAINT-INT"
    assert m0.confidence.value == "high"
    assert m0.confidence_score == 1.0
    assert bad_units == 1.0
    return {
        "remapped_code": m0.matched_work_item,
        "remapped_conf": m0.confidence.value,
        "remapped_score": m0.confidence_score,
        "sf_to_m3_factor": bad_units,
    }


def main() -> None:
    cwicr = cwicr_fixture()
    out = {
        "data_loader_fillna0": poc_data_loader(cwicr),
        "location_factor_zero": poc_location_zero(cwicr),
        "cost_calculator_overrides": poc_cost_overrides(cwicr),
        "schedule_integrator_ghost_bac": poc_schedule(cwicr),
        "quantity_matcher_custom_map": poc_qty_remap(cwicr),
    }
    print(json.dumps({"status": "ALL_POCS_PASSED", "results": out}, indent=2))


if __name__ == "__main__":
    main()
