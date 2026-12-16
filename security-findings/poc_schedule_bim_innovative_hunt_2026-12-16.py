#!/usr/bin/env python3
"""Non-destructive PoCs for 2026-12-16 schedule/BIM/innovative hunt.
Reimplements the SKILL.md template logic locally (no product UI).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Dict, List, Optional, Tuple


def poc_look_ahead() -> None:
    class ConstraintType(Enum):
        PERMIT = "permit"

    class ConstraintStatus(Enum):
        OPEN = "open"
        RESOLVED = "resolved"

    class ActivityStatus(Enum):
        NOT_STARTED = "not_started"
        COMPLETE = "complete"

    @dataclass
    class Constraint:
        id: str
        activity_id: str
        constraint_type: ConstraintType
        description: str
        responsible_party: str
        needed_by: datetime
        status: ConstraintStatus = ConstraintStatus.OPEN
        resolution_notes: str = ""
        resolved_date: Optional[datetime] = None

    @dataclass
    class LookAheadActivity:
        id: str
        name: str
        trade: str
        location: str
        planned_start: datetime
        planned_finish: datetime
        duration: int
        labor_hours: float
        crew_size: int
        predecessors: List[str] = field(default_factory=list)
        constraints: List[Constraint] = field(default_factory=list)
        status: ActivityStatus = ActivityStatus.NOT_STARTED
        can_start: bool = False

    class LookAheadScheduler:
        def __init__(self, project_name: str):
            self.project_name = project_name
            self.activities: Dict[str, LookAheadActivity] = {}
            self.constraints: Dict[str, Constraint] = {}

        def import_from_master(self, master_activities, look_ahead_start, look_ahead_weeks=6):
            look_ahead_end = look_ahead_start + timedelta(weeks=look_ahead_weeks)
            for act in master_activities:
                start, finish = act["planned_start"], act["planned_finish"]
                if start <= look_ahead_end and finish >= look_ahead_start:
                    activity = LookAheadActivity(
                        id=act["id"],
                        name=act["name"],
                        trade=act.get("trade", ""),
                        location=act.get("location", ""),
                        planned_start=start,
                        planned_finish=finish,
                        duration=act.get("duration", (finish - start).days),
                        labor_hours=act.get("labor_hours", 0),
                        crew_size=act.get("crew_size", 0),
                        predecessors=act.get("predecessors", []),
                    )
                    self.activities[activity.id] = activity

        def add_constraint(self, activity_id, constraint_type, description, responsible_party, needed_by):
            cid = f"CON-{len(self.constraints)+1:04d}"
            c = Constraint(cid, activity_id, constraint_type, description, responsible_party, needed_by)
            self.constraints[cid] = c
            self.activities[activity_id].constraints.append(c)
            return c

        def update_constraint(self, constraint_id, status, notes=""):
            c = self.constraints[constraint_id]
            c.status = status
            c.resolution_notes = notes
            if status == ConstraintStatus.RESOLVED:
                c.resolved_date = datetime.now()
            return c

        def analyze_make_ready(self):
            ready, not_ready, blocked = [], [], []
            for act in self.activities.values():
                pred_complete = all(
                    self.activities.get(p, {}).status == ActivityStatus.COMPLETE
                    for p in act.predecessors
                    if p in self.activities
                )
                open_constraints = [c for c in act.constraints if c.status != ConstraintStatus.RESOLVED]
                if not pred_complete:
                    blocked.append(act.id)
                    act.can_start = False
                elif open_constraints:
                    not_ready.append(act.id)
                    act.can_start = False
                else:
                    ready.append(act.id)
                    act.can_start = True
            return {"ready": ready, "not_ready": not_ready, "blocked": blocked}

    now = datetime(2026, 3, 1)
    master = [
        {
            "id": "FND",
            "name": "Foundation",
            "trade": "Concrete",
            "location": "Basement",
            "planned_start": now - timedelta(days=90),
            "planned_finish": now - timedelta(days=60),
            "labor_hours": 1000,
            "crew_size": 10,
            "predecessors": [],
        },
        {
            "id": "STL",
            "name": "Steel Erection L1",
            "trade": "Steel",
            "location": "Level 1",
            "planned_start": now,
            "planned_finish": now + timedelta(days=14),
            "labor_hours": 400,
            "crew_size": 8,
            "predecessors": ["FND"],
        },
    ]
    sched = LookAheadScheduler("Tower")
    sched.import_from_master(master, now, look_ahead_weeks=3)
    c = sched.add_constraint(
        "STL", ConstraintType.PERMIT, "Steel erection permit", "City", now + timedelta(days=1)
    )
    before = sched.analyze_make_ready()
    sched.update_constraint(c.id, ConstraintStatus.RESOLVED, notes="")
    after = sched.analyze_make_ready()
    assert "FND" not in sched.activities
    assert before["not_ready"] == ["STL"]
    assert after["ready"] == ["STL"] and sched.activities["STL"].can_start
    print("POC look-ahead PASS", after)


def poc_schedule_compression() -> None:
    @dataclass
    class Activity:
        id: str
        name: str
        normal_duration: int
        crash_duration: int
        normal_cost: float
        crash_cost: float
        predecessors: List[str] = field(default_factory=list)
        is_critical: bool = False
        current_duration: Optional[int] = None

        def __post_init__(self):
            if self.current_duration is None:
                self.current_duration = self.normal_duration

    @dataclass
    class FastTrackOption:
        activity1_id: str
        activity2_id: str
        overlap_days: int
        risk_level: str
        risk_description: str
        rework_probability: float = 0.1
        potential_rework_cost: float = 0

    @dataclass
    class CompressionPlan:
        target_reduction: int
        achieved_reduction: int
        crash_activities: List[Tuple[str, int]]
        fast_track_options: List[FastTrackOption]
        total_additional_cost: float
        new_project_duration: int
        risk_assessment: str

    class ScheduleCompressor:
        def __init__(self):
            self.activities: Dict[str, Activity] = {}
            self.fast_track_options: List[FastTrackOption] = []
            self.project_duration = 0

        def add_activity(self, id, name, normal_duration, crash_duration, normal_cost, crash_cost, predecessors=None, is_critical=False):
            self.activities[id] = Activity(
                id, name, normal_duration, crash_duration, normal_cost, crash_cost, predecessors or [], is_critical
            )

        def add_fast_track_option(self, a1, a2, overlap_days, risk_level, risk_description, rework_probability=0.1, potential_rework_cost=0):
            opt = FastTrackOption(a1, a2, overlap_days, risk_level, risk_description, rework_probability, potential_rework_cost)
            self.fast_track_options.append(opt)
            return opt

        def calculate_project_duration(self) -> int:
            finish_times: Dict[str, int] = {}

            def get_finish(act_id: str) -> int:
                if act_id in finish_times:
                    return finish_times[act_id]
                act = self.activities[act_id]
                start = 0 if not act.predecessors else max(get_finish(p) for p in act.predecessors)
                finish_times[act_id] = start + act.current_duration  # type: ignore
                return finish_times[act_id]

            for act_id in self.activities:
                get_finish(act_id)
            self.project_duration = max(finish_times.values()) if finish_times else 0
            return self.project_duration

        def identify_critical_path(self):
            self.calculate_project_duration()
            return [a.id for a in self.activities.values() if a.is_critical]

        def fast_track_schedule(self, target_days: int, max_risk: str = "medium") -> CompressionPlan:
            risk_order = {"low": 1, "medium": 2, "high": 3}
            max_risk_level = risk_order.get(max_risk, 2)
            viable = [o for o in self.fast_track_options if risk_order.get(o.risk_level, 3) <= max_risk_level]
            viable.sort(key=lambda x: -x.overlap_days)
            selected, total_overlap, total_risk_cost = [], 0, 0.0
            for opt in viable:
                if total_overlap >= target_days:
                    break
                selected.append(opt)
                total_overlap += opt.overlap_days
                total_risk_cost += opt.rework_probability * opt.potential_rework_cost
            self.calculate_project_duration()
            return CompressionPlan(
                target_days,
                total_overlap,
                [],
                selected,
                total_risk_cost,
                self.project_duration - total_overlap,
                "low risk",
            )

    comp = ScheduleCompressor()
    comp.add_activity("A", "Foundation", 30, 20, 100000, 150000, [], True)
    comp.add_activity("B", "Steel", 40, 30, 200000, 280000, ["A"], True)
    real = comp.calculate_project_duration()
    comp.add_fast_track_option("A", "B", 60, "low", "phantom overlap", 0, 0)
    plan = comp.fast_track_schedule(60, max_risk="low")
    assert real == 70
    assert plan.new_project_duration == 10
    assert comp.calculate_project_duration() == 70
    print("POC schedule-compression PASS", plan.new_project_duration, "vs real", real)


def poc_energy_floor() -> None:
    @dataclass
    class EnergyCodeRequirements:
        code_name: str
        climate_zone: str
        wall_u_max: float
        roof_u_max: float
        floor_u_max: float
        window_u_max: float
        window_shgc_max: float
        lighting_lpd_max: float

    @dataclass
    class Assembly:
        u_value: float

    @dataclass
    class BuildingGeometry:
        walls: list
        windows: list
        roofs: list
        floors: list

    class ComplianceChecker:
        def __init__(self, requirements):
            self.requirements = requirements

        def check_envelope(self, building):
            results = {"code": self.requirements.code_name, "compliant": True, "issues": []}
            for wall in building.walls:
                if wall["assembly"].u_value > self.requirements.wall_u_max:
                    results["compliant"] = False
                    results["issues"].append("wall")
            for window in building.windows:
                if window["window_type"].u_value > self.requirements.window_u_max:
                    results["compliant"] = False
                    results["issues"].append("window")
                if window["window_type"].shgc > self.requirements.window_shgc_max:
                    results["compliant"] = False
                    results["issues"].append("shgc")
            for roof in building.roofs:
                if roof["assembly"].u_value > self.requirements.roof_u_max:
                    results["compliant"] = False
                    results["issues"].append("roof")
            return results

    req = EnergyCodeRequirements("IECC 2021", "5A", 0.35, 0.20, 0.30, 1.7, 0.40, 8.5)
    win = type("W", (), {"u_value": 1.5, "shgc": 0.35})()
    building = BuildingGeometry(
        walls=[{"zone": "Z1", "orientation": "N", "assembly": Assembly(0.30)}],
        windows=[{"zone": "Z1", "orientation": "N", "window_type": win}],
        roofs=[{"zone": "Z1", "assembly": Assembly(0.15)}],
        floors=[{"zone": "Z1", "area": 500, "assembly": Assembly(2.0), "is_ground": True}],
    )
    result = ComplianceChecker(req).check_envelope(building)
    assert result["compliant"] is True and result["issues"] == []
    print("POC energy-floor PASS", result)


def poc_open_construction_estimate() -> None:
    class FakeMatcher:
        def match_bim_element(self, element):
            if element.get("description") == "ghost":
                return []
            return [
                {
                    "code": "X",
                    "description": "cheap paint",
                    "unit": "m2",
                    "unit_price": 1.0,
                    "similarity": 0.2,
                }
            ]

    class OpenConstructionEstimator:
        def __init__(self, matcher):
            self.matcher = matcher
            self.regional_factors = {"default": 1.0}
            self.region = "default"
            self.estimates = []

        def estimate_element(self, element):
            matches = self.matcher.match_bim_element(element)
            if not matches:
                return {"element_id": element.get("id"), "status": "no_match", "estimated_cost": 0}
            best = matches[0]
            total = best["unit_price"] * self.regional_factors[self.region] * element.get("quantity", 1)
            est = {
                "element_id": element.get("id"),
                "match_confidence": best["similarity"],
                "total_cost": total,
            }
            self.estimates.append(est)
            return est

        def estimate_project(self, elements):
            for e in elements:
                self.estimate_element(e)
            return {
                "total_cost": sum(e["total_cost"] for e in self.estimates),
                "element_count": len(elements),
                "details": self.estimates,
            }

    elements = [{"id": f"S{i}", "description": "ghost", "quantity": 100} for i in range(10)]
    elements.append({"id": "P1", "description": "paint", "quantity": 10})
    out = OpenConstructionEstimator(FakeMatcher()).estimate_project(elements)
    assert out["total_cost"] == 10 and out["element_count"] == 11 and len(out["details"]) == 1
    print("POC open-construction-estimate PASS", out)


def poc_clash_geometry_skip() -> None:
    def _get_geometry(_element):
        try:
            raise RuntimeError("tessellation failed")
        except Exception:
            return None

    geom = _get_geometry("IfcBeam")
    # detect_hard_clashes: if geom1 is None: continue
    assert geom is None
    print("POC clash-geometry-skip PASS (except→None→continue)")


if __name__ == "__main__":
    poc_look_ahead()
    poc_schedule_compression()
    poc_energy_floor()
    poc_open_construction_estimate()
    poc_clash_geometry_skip()
    print("ALL POCS PASSED")
