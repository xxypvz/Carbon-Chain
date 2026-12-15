"""chemistry 单元测试：颜色工具、溶液混色、温度偏移与数据表完整性。"""

from __future__ import annotations

import pytest
from src.modules import chemistry as chem
from src.modules.config_store import DEFAULT_SETTINGS


def _dist(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    return sum((x - y) ** 2 for x, y in zip(a, b, strict=False)) ** 0.5


def test_hex_to_rgb_and_clamp() -> None:
    assert chem.hex_to_rgb("#3FA0FF") == (63, 160, 255)
    assert chem.hex_to_rgb("3fa0ff") == (63, 160, 255)
    assert chem.clamp_color((-5, 128, 300)) == (0, 128, 255)


def test_lerp_darken_lighten() -> None:
    assert chem.lerp_color((0, 0, 0), (255, 255, 255), 0.0) == (0, 0, 0)
    assert chem.lerp_color((0, 0, 0), (255, 255, 255), 1.0) == (255, 255, 255)
    assert chem.lerp_color((0, 0, 0), (255, 255, 255), 2.0) == (255, 255, 255)
    mid = chem.lerp_color((0, 0, 0), (200, 100, 50), 0.5)
    assert mid == (100, 50, 25)
    assert chem.darken((100, 200, 50), 0.5) == (50, 100, 25)
    assert chem.lighten((0, 0, 0), 1.0) == (255, 255, 255)


def test_data_tables() -> None:
    assert len(chem.SKINS) == 14
    assert len({s["id"] for s in chem.SKINS}) == 14
    assert set(chem.SKIN_BY_ID) == {s["id"] for s in chem.SKINS}
    for skin_id in ("p4", "ch4", "co2", "nh3", "c60", "mno4"):
        assert skin_id in chem.SKIN_BY_ID
    assert len(chem.REAGENTS) == 12
    assert len({r["id"] for r in chem.REAGENTS}) == 12
    assert set(chem.REAGENT_BY_ID) == {r["id"] for r in chem.REAGENTS}
    assert len(chem.OPPONENT_IONS) == 17
    strong = {ion for ion, data in chem.OPPONENT_IONS.items() if data["strong"]}
    assert strong == {"MnO4", "Cr2O7", "VOL"}
    volatile = {ion for ion, data in chem.OPPONENT_IONS.items() if data.get("volatile")}
    assert volatile == {"VOL"}
    assert "VOL" not in chem.OPPONENT_ION_ORDER
    assert chem.redox_role("VOL") is None
    active = {ion for ion, data in chem.OPPONENT_IONS.items() if data.get("active")}
    assert active == {
        "ClO",
        "S2O8",
        "act_MnO4",
        "act_Cr2O7",
        "act_Na",
        "act_K",
        "Mg",
        "S2",
        "SO3",
    }
    assert set(chem.OPPONENT_ION_ORDER) <= set(chem.OPPONENT_IONS)
    assert len(chem.OPPONENT_ION_ORDER) >= 4
    assert set(chem.HAZARD_COLORS) >= {
        "Na",
        "K",
        "Na2O",
        "K2O",
        "P4",
        "Mg",
        "Na2O2",
        "NG",
        "Mn2O7",
        "CrO3",
        "HE",
        "CO2",
        "BR2",
        "FUEL",
        "SO2",
        "H2S",
        "CO",
    }
    for badge in ("HE", "CO2", "BR2", "FUEL", "SO2", "H2S", "CO"):
        rgb = chem.HAZARD_COLORS[badge]
        assert len(rgb) == 3 and all(0 <= c <= 255 for c in rgb)


def test_mix_solution_color_pure_water() -> None:
    empty = chem.mix_solution_color({})
    assert empty == chem.darken(chem.WATER_COLOR, chem.BRIGHTNESS_DAMP)
    zeros = chem.mix_solution_color({r["id"]: 0 for r in chem.REAGENTS})
    assert zeros == empty


def test_mix_solution_color_shifts_toward_reagent() -> None:
    water = chem.mix_solution_color({})
    cuso4 = chem.REAGENT_BY_ID["cuso4"]["color"]
    weak = chem.mix_solution_color({"cuso4": 1})
    strong = chem.mix_solution_color({"cuso4": 5})
    assert _dist(strong, cuso4) < _dist(weak, cuso4) < _dist(water, cuso4)
    assert strong[2] > water[2]  # 硫酸铜使蓝色通道升高


def test_mix_solution_color_ignores_bad_values() -> None:
    water = chem.mix_solution_color({})
    assert (
        chem.mix_solution_color({"cuso4": None, "fecl3": "bad", "kmno4": -2}) == water
    )


def test_cold_and_heat_factor_ranges() -> None:
    assert chem.cold_factor(25.0, 20.0) == 0.0
    assert chem.cold_factor(20.0, 20.0) == 0.0
    assert chem.cold_factor(0.0, 20.0) == 1.0
    assert chem.cold_factor(-10.0, 20.0) == 1.0
    assert 0.0 < chem.cold_factor(10.0, 20.0) < 1.0

    assert chem.heat_factor(25.0, 60.0) == 0.0
    assert chem.heat_factor(60.0, 60.0) == 0.0
    assert chem.heat_factor(100.0, 60.0) == 1.0
    assert chem.heat_factor(130.0, 60.0) == 1.0
    assert 0.0 < chem.heat_factor(80.0, 60.0) < 1.0


def test_shift_color_for_temperature() -> None:
    base = (80, 80, 80)
    assert chem.shift_color_for_temperature(base, 40.0, 20.0, 60.0) == base

    cold = chem.shift_color_for_temperature(base, 0.0, 20.0, 60.0)
    assert _dist(cold, chem.COLD_TINT) < _dist(base, chem.COLD_TINT)
    assert cold[2] > base[2]

    hot = chem.shift_color_for_temperature(base, 100.0, 20.0, 60.0)
    assert _dist(hot, chem.HOT_TINT) < _dist(base, chem.HOT_TINT)
    assert hot[0] > hot[2]

    mild_cold = chem.shift_color_for_temperature(base, 10.0, 20.0, 60.0)
    assert _dist(mild_cold, base) < _dist(cold, base)


def test_redox_scale_roles_ranks_and_labels() -> None:
    assert chem.redox_role("MnO4") == "oxidizer"
    assert chem.redox_role("act_MnO4") == "oxidizer"
    assert chem.redox_role("Na") == "reducer"
    assert chem.redox_role("act_K") == "reducer"
    assert chem.redox_role("K") == "reducer"
    assert chem.redox_role("SO4") is None
    assert chem.redox_role("unknown") is None

    # 活性越强 rank 越大：同角色内相邻两项差 1
    oxidizer_ranks = [chem.redox_rank(ion) for ion in chem.REDOX_OXIDIZERS]
    assert oxidizer_ranks == list(range(len(chem.REDOX_OXIDIZERS), 0, -1))
    reducer_ranks = [chem.redox_rank(ion) for ion in chem.REDOX_REDUCERS]
    assert reducer_ranks == list(range(len(chem.REDOX_REDUCERS), 0, -1))
    assert chem.redox_rank("OX") > chem.redox_rank("S2O8") > chem.redox_rank("MnO4")
    assert chem.redox_rank("MnO4") == 6
    assert chem.redox_rank("act_MnO4") == chem.redox_rank("MnO4")
    assert chem.redox_rank("ClO") == 5
    assert chem.redox_rank("K") == 6
    assert chem.redox_rank("SO3") == 2
    assert chem.redox_rank("H") == 1
    assert chem.redox_rank("SO4") == 0
    assert chem.redox_rank("unknown") == 0

    assert chem.redox_label("act_MnO4") == "MnO₄⁻"
    assert chem.redox_label("MnO4") == "MnO₄⁻"
    assert chem.redox_label("S2O8") == "S₂O₈²⁻"
    assert chem.redox_label("Na") == "Na⁺"
    assert chem.redox_label("H") == "H"
    assert chem.redox_label("SO4") == chem.OPPONENT_IONS["SO4"]["label"]
    assert chem.redox_label("act_K") == "K⁺"
    assert chem.redox_label("ZZ") == "ZZ"


def test_parse_formula_and_parse_term() -> None:
    assert chem.parse_formula("C6H5NO2") == {"C": 6, "H": 5, "N": 1, "O": 2}
    assert chem.parse_formula("CH3COOC2H5") == {"C": 4, "H": 8, "O": 2}
    assert chem.parse_formula("H2SO4") == {"H": 2, "S": 1, "O": 4}
    assert chem.parse_formula("NaCl") == {"Na": 1, "Cl": 1}
    assert chem.parse_formula(" C3H7 ") == {"C": 3, "H": 7}
    with pytest.raises(ValueError):
        chem.parse_formula("")
    with pytest.raises(ValueError):
        chem.parse_formula("c6")
    with pytest.raises(ValueError):
        chem.parse_formula("C6!")
    with pytest.raises(ValueError):
        chem.parse_formula("C6 H5")

    assert chem.parse_term("2NaCl") == (2, {"Na": 1, "Cl": 1})
    assert chem.parse_term("CH3OH") == (1, {"C": 1, "H": 4, "O": 1})
    assert chem.parse_term("3H2O") == (3, {"H": 2, "O": 1})
    assert chem.parse_term("2H2O")[1] == {"H": 2, "O": 1}


def test_default_equations_are_balanced_and_mirror_combos() -> None:
    equations = DEFAULT_SETTINGS["equations"]
    assert len(equations) == 12
    ids = [eq["id"] for eq in equations]
    assert len(set(ids)) == 12
    for eq in equations:
        assert eq["reactants"], eq["id"]
        assert eq["products"], eq["id"]
        assert eq["quality"] in ("basic", "advanced", "precise"), eq["id"]
        assert chem.equation_balanced(eq["reactants"], eq["products"]), eq["id"]
        assert isinstance(eq["text"], str) and eq["text"], eq["id"]

    combo_ids = set(DEFAULT_SETTINGS["reactions"]["kinds"])
    basic_ids = {eq["id"] for eq in equations if not eq.get("assembly")}
    assembly_ids = {eq["id"] for eq in equations if eq.get("assembly")}
    assert basic_ids == combo_ids
    assert assembly_ids == {
        "esterify",
        "nacl2",
        "saponify",
        "hydrogenate",
        "sulfuric",
    }

    assert chem.equation_balanced({"Na": 1, "Cl": 1}, ["NaCl"]) is True
    assert chem.equation_balanced({"Na": 2, "Cl": 1}, ["NaCl"]) is False
    assert chem.equation_balanced({"C2H3": 1, "MnO4": 1}, ["C2H3O2", "MnO2"]) is True
    assert chem.equation_balanced({"CH3": 1, "OH": 1}, ["C2H5OH"]) is False
