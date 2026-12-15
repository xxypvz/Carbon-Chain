"""chemistry 单元测试：颜色工具、溶液混色、温度偏移与数据表完整性。"""

from __future__ import annotations

from src.modules import chemistry as chem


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
    assert len(chem.OPPONENT_IONS) == 7
    strong = {ion for ion, data in chem.OPPONENT_IONS.items() if data["strong"]}
    assert strong == {"MnO4", "Cr2O7"}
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
