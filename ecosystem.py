from __future__ import annotations
import math
import os
from dataclasses import dataclass
import pandas as pd

import bw2data as bd
import bw2calc as bc


PROJECT_NAME = "bags_lca"
XLSX_OUT = "bags_lca_results.xlsx"

@dataclass
class Scores:
    cc_tote: float
    cc_plastic: float
    wu_tote: float
    wu_plastic: float

    @property
    def break_even_cc(self) -> float:
        return (self.cc_tote / self.cc_plastic) if self.cc_plastic else math.nan

    @property
    def break_even_wu(self) -> float:
        return (self.wu_tote / self.wu_plastic) if self.wu_plastic else math.nan

def ensure_project(name: str = PROJECT_NAME) -> None:
    bd.projects.set_current(name)

def ensure_biosphere() -> None:

    if "bags_biosphere" in bd.databases:
        return
    db = bd.Database("bags_biosphere")
    db.write({
        ("bags_biosphere", "co2_fossil"): {
            "name": "CO2, fossil",
            "unit": "kilogram",
            "type": "biosphere",
        },
        ("bags_biosphere", "water_blue"): {
            "name": "Water, blue",
            "unit": "liter",
            "type": "biosphere",
        },
    })

def ensure_technosphere() -> None:
    if "bagsdb" in bd.databases:
        return
    db = bd.Database("bagsdb")
    db.write({
        ("bagsdb", "electricity_kwh"): {
            "name": "Electricity, low voltage",
            "unit": "kilowatt hour",
            "type": "process",
            "exchanges": [
                {"input": ("bagsdb", "electricity_kwh"), "amount": 1.0, "type": "production"},
                {"input": ("bags_biosphere", "co2_fossil"), "amount": 0.4, "type": "biosphere"},
                {"input": ("bags_biosphere", "water_blue"), "amount": 0.5, "type": "biosphere"},
            ],
        },
        ("bagsdb", "cotton_kg"): {
            "name": "Cotton fabric",
            "unit": "kilogram",
            "type": "process",
            "exchanges": [
                {"input": ("bagsdb", "cotton_kg"), "amount": 1.0, "type": "production"},
                {"input": ("bagsdb", "electricity_kwh"), "amount": 5.0, "type": "technosphere"},
                {"input": ("bags_biosphere", "co2_fossil"), "amount": 1.5, "type": "biosphere"},
                {"input": ("bags_biosphere", "water_blue"), "amount": 1000.0, "type": "biosphere"},
            ],
        },
        ("bagsdb", "plastic_kg"): {
            "name": "Plastic (generic)",
            "unit": "kilogram",
            "type": "process",
            "exchanges": [
                {"input": ("bagsdb", "plastic_kg"), "amount": 1.0, "type": "production"},
                {"input": ("bagsdb", "electricity_kwh"), "amount": 2.0, "type": "technosphere"},
                {"input": ("bags_biosphere", "co2_fossil"), "amount": 2.0, "type": "biosphere"},
                {"input": ("bags_biosphere", "water_blue"), "amount": 20.0, "type": "biosphere"},
            ],
        },
        ("bagsdb", "tote_bag"): {
            "name": "Tote bag, cotton",
            "unit": "bag",
            "type": "process",
            "exchanges": [
                {"input": ("bagsdb", "tote_bag"), "amount": 1.0, "type": "production"},
                {"input": ("bagsdb", "cotton_kg"), "amount": 0.2, "type": "technosphere"},
                {"input": ("bagsdb", "electricity_kwh"), "amount": 0.5, "type": "technosphere"},
            ],
        },
        ("bagsdb", "plastic_bag"): {
            "name": "Plastic bag, single-use",
            "unit": "bag",
            "type": "process",
            "exchanges": [
                {"input": ("bagsdb", "plastic_bag"), "amount": 1.0, "type": "production"},
                {"input": ("bagsdb", "plastic_kg"), "amount": 0.015, "type": "technosphere"},
                {"input": ("bagsdb", "electricity_kwh"), "amount": 0.02, "type": "technosphere"},
            ],
        },
    })

def ensure_methods() -> None:
    cc_key = ("Bags LCA", "Climate change")
    if cc_key not in bd.methods:
        m = bd.Method(cc_key)
        m.register(unit="kg CO2-eq", description="Climate change (CO2 only, demo)")
        m.write([
            (("bags_biosphere", "co2_fossil"), 1.0),
            (("bags_biosphere", "water_blue"), 0.0),
        ])

    wu_key = ("Bags LCA", "Water use")
    if wu_key not in bd.methods:
        m = bd.Method(wu_key)
        m.register(unit="L-eq", description="Water use (blue water only, demo)")
        m.write([
            (("bags_biosphere", "co2_fossil"), 0.0),
            (("bags_biosphere", "water_blue"), 1.0),
        ])

def lca_score(func_unit: dict, method_key: tuple) -> float:
    lca = bc.LCA(func_unit, method_key)
    lca.lci()
    lca.lcia()
    return float(lca.score)

def run_model() -> Scores:
    fu_tote = {("bagsdb", "tote_bag"): 1.0}
    fu_plastic = {("bagsdb", "plastic_bag"): 1.0}

    cc_key = ("Bags LCA", "Climate change")
    wu_key = ("Bags LCA", "Water use")

    cc_tote = lca_score(fu_tote, cc_key)
    cc_plastic = lca_score(fu_plastic, cc_key)
    wu_tote = lca_score(fu_tote, wu_key)
    wu_plastic = lca_score(fu_plastic, wu_key)

    return Scores(cc_tote, cc_plastic, wu_tote, wu_plastic)

def build_tables(scores: Scores) -> dict[str, pd.DataFrame]:
    results = pd.DataFrame({
        "Indicator": ["Climate change (kg CO2-eq)", "Water use (L-eq)"],
        "Tote bag, cotton (per bag)": [scores.cc_tote, scores.wu_tote],
        "Plastic bag, single-use (per bag)": [scores.cc_plastic, scores.wu_plastic],
        "Break-even uses (Tote/Plastic)": [scores.break_even_cc, scores.break_even_wu],
    })

    processes = pd.DataFrame([
        # Electricity
        {"process": "Electricity, low voltage", "unit": "kWh",
         "input_process": None, "input_amount": 0.0, "biosphere_flow": "CO2, fossil", "biosphere_amount": 0.4, "biosphere_unit": "kg"},
        {"process": "Electricity, low voltage", "unit": "kWh",
         "input_process": None, "input_amount": 0.0, "biosphere_flow": "Water, blue", "biosphere_amount": 0.5, "biosphere_unit": "L"},
        # Cotton fabric
        {"process": "Cotton fabric", "unit": "kg",
         "input_process": "Electricity, low voltage", "input_amount": 5.0, "biosphere_flow": "CO2, fossil", "biosphere_amount": 1.5, "biosphere_unit": "kg"},
        {"process": "Cotton fabric", "unit": "kg",
         "input_process": "Electricity, low voltage", "input_amount": 0.0, "biosphere_flow": "Water, blue", "biosphere_amount": 1000.0, "biosphere_unit": "L"},
        # Plastic
        {"process": "Plastic (generic)", "unit": "kg",
         "input_process": "Electricity, low voltage", "input_amount": 2.0, "biosphere_flow": "CO2, fossil", "biosphere_amount": 2.0, "biosphere_unit": "kg"},
        {"process": "Plastic (generic)", "unit": "kg",
         "input_process": "Electricity, low voltage", "input_amount": 0.0, "biosphere_flow": "Water, blue", "biosphere_amount": 20.0, "biosphere_unit": "L"},
        # Tote bag
        {"process": "Tote bag, cotton", "unit": "bag",
         "input_process": "Cotton fabric", "input_amount": 0.2, "biosphere_flow": "CO2, fossil", "biosphere_amount": 0.0, "biosphere_unit": "kg"},
        {"process": "Tote bag, cotton", "unit": "bag",
         "input_process": "Electricity, low voltage", "input_amount": 0.5, "biosphere_flow": "Water, blue", "biosphere_amount": 0.0, "biosphere_unit": "L"},
        # Plastic bag
        {"process": "Plastic bag, single-use", "unit": "bag",
         "input_process": "Plastic (generic)", "input_amount": 0.015, "biosphere_flow": "CO2, fossil", "biosphere_amount": 0.0, "biosphere_unit": "kg"},
        {"process": "Plastic bag, single-use", "unit": "bag",
         "input_process": "Electricity, low voltage", "input_amount": 0.02, "biosphere_flow": "Water, blue", "biosphere_amount": 0.0, "biosphere_unit": "L"},
    ])

    methods = pd.DataFrame({
        "flow": ["CO2, fossil", "Water, blue"],
        "unit": ["kg", "L"],
        "Climate change (kg CO2-eq)": [1.0, 0.0],
        "Water use (L-eq)": [0.0, 1.0],
    })

    elec_co2, elec_water = 0.4, 0.5
    cotton_elec, cotton_co2, cotton_water = 5.0, 1.5, 1000.0
    plastic_elec, plastic_co2, plastic_water = 2.0, 2.0, 20.0
    tote_cotton, tote_elec = 0.2, 0.5
    pbag_plastic, pbag_elec = 0.015, 0.02

    tote_elec_total = tote_elec + tote_cotton * cotton_elec
    tote_co2_total = (tote_cotton * cotton_co2) + (tote_elec_total * elec_co2)
    tote_water_total = (tote_cotton * cotton_water) + (tote_elec_total * elec_water)

    pbag_elec_total = pbag_elec + pbag_plastic * plastic_elec
    pbag_co2_total = (pbag_plastic * plastic_co2) + (pbag_elec_total * elec_co2)
    pbag_water_total = (pbag_plastic * plastic_water) + (pbag_elec_total * elec_water)

    biosphere_totals = pd.DataFrame({
        "Flow": ["CO2, fossil", "Water, blue"],
        "Unit": ["kg", "L"],
        "Tote bag, cotton (per bag)": [tote_co2_total, tote_water_total],
        "Plastic bag, single-use (per bag)": [pbag_co2_total, pbag_water_total],
    })

    return {
        "method_scores": results,
        "processes": processes,
        "methods": methods,
        "biosphere_totals": biosphere_totals,
    }

def export_excel(tabs: dict[str, pd.DataFrame], path: str = XLSX_OUT) -> str:
    with pd.ExcelWriter(path, engine="xlsxwriter") as writer:
        for name, df in tabs.items():
            df.to_excel(writer, sheet_name=name[:31], index=False)
    return os.path.abspath(path)

def main() -> None:
    ensure_project()
    ensure_biosphere()
    ensure_technosphere()
    ensure_methods()

    scores = run_model()

    print("\n=== LCA results (per 1 bag) ===")
    print(f"Climate change (kg CO2-eq): tote = {scores.cc_tote:.6g}, plastic = {scores.cc_plastic:.6g}")
    print(f"Water use (L-eq)          : tote = {scores.wu_tote:.6g}, plastic = {scores.wu_plastic:.6g}")
    print(f"Break-even uses (climate) : {scores.break_even_cc:.3f}")
    print(f"Break-even uses (water)   : {scores.break_even_wu:.3f}")

    tabs = build_tables(scores)
    out_path = export_excel(tabs, XLSX_OUT)
    print(f"\nWrote Excel → {out_path}")

if __name__ == "__main__":
    main()
