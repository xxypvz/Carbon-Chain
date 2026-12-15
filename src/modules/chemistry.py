"""化学主题数据表与颜色计算（纯逻辑，不依赖 pygame）。

包含：皮肤（络合物/焰色/分子模型）配色、溶液调配药剂表、离子蛇离子数据、
危险品配色、底色混合与温度渐变偏移等纯函数。
"""

from __future__ import annotations

import re

RGB = tuple[int, int, int]

# 背景基底：蒸馏水的深色底
WATER_COLOR: RGB = (16, 22, 34)
WATER_UNITS: float = 6.0
BRIGHTNESS_DAMP: float = 0.85

COLD_TINT: RGB = (120, 170, 220)
HOT_TINT: RGB = (200, 90, 45)

# 14 套蛇头皮肤（均为分子空间填充模型，配色 + 结构见 sprites.MOLECULE_HEADS）
SKINS: list[dict[str, object]] = [
    {"id": "graphite", "color": (159, 176, 196)},
    {"id": "fe_phenol", "color": (176, 108, 245)},
    {"id": "fe_scn", "color": (240, 85, 90)},
    {"id": "cu_aqua", "color": (63, 160, 255)},
    {"id": "na_flame", "color": (255, 210, 63)},
    {"id": "k_flame", "color": (201, 160, 255)},
    {"id": "sr_flame", "color": (255, 90, 90)},
    {"id": "cu_flame", "color": (53, 208, 127)},
    {"id": "p4", "color": (240, 222, 138)},
    {"id": "ch4", "color": (176, 196, 214)},
    {"id": "co2", "color": (150, 215, 245)},
    {"id": "nh3", "color": (120, 160, 240)},
    {"id": "c60", "color": (92, 100, 116)},
    {"id": "mno4", "color": (190, 80, 210)},
]
SKIN_BY_ID: dict[str, dict[str, object]] = {s["id"]: s for s in SKINS}

# 12 种调配药剂（formula 为显示用化学式，名称在 i18n 中）
REAGENTS: list[dict[str, object]] = [
    {"id": "cuso4", "formula": "CuSO₄", "color": (30, 111, 217)},
    {"id": "fecl3", "formula": "FeCl₃", "color": (184, 134, 11)},
    {"id": "kmno4", "formula": "KMnO₄", "color": (142, 27, 122)},
    {"id": "k2cr2o7", "formula": "K₂Cr₂O₇", "color": (224, 112, 32)},
    {"id": "cocl2", "formula": "CoCl₂", "color": (224, 69, 123)},
    {"id": "pbi2", "formula": "PbI₂", "color": (232, 185, 35)},
    {"id": "feso4", "formula": "FeSO₄", "color": (88, 180, 140)},
    {"id": "niso4", "formula": "NiSO₄", "color": (60, 200, 130)},
    {"id": "k2cro4", "formula": "K₂CrO₄", "color": (240, 205, 50)},
    {"id": "i2", "formula": "I₂", "color": (150, 105, 50)},
    {"id": "br2", "formula": "Br₂", "color": (225, 95, 45)},
    {"id": "cucl2", "formula": "CuCl₂", "color": (40, 160, 130)},
]
REAGENT_BY_ID: dict[str, dict[str, object]] = {r["id"]: r for r in REAGENTS}

# 无机离子对手蛇的离子表：symbol 用于球面文字，strong=True 为强氧化性离子
# （其前方成键为“弱键”，玩家蛇头穿过弱键即可夺取该离子之后的尾段）
OPPONENT_IONS: dict[str, dict[str, object]] = {
    "Na": {"symbol": "Na", "label": "Na⁺", "color": (255, 205, 90), "strong": False},
    "K": {"symbol": "K", "label": "K⁺", "color": (201, 160, 255), "strong": False},
    "Cl": {"symbol": "Cl", "label": "Cl⁻", "color": (150, 230, 120), "strong": False},
    "NO3": {"symbol": "N", "label": "NO₃⁻", "color": (140, 205, 255), "strong": False},
    "SO4": {"symbol": "S", "label": "SO₄²⁻", "color": (240, 190, 90), "strong": False},
    "MnO4": {
        "symbol": "Mn",
        "label": "MnO₄⁻",
        "color": (200, 80, 190),
        "strong": True,
    },
    "Cr2O7": {
        "symbol": "Cr",
        "label": "Cr₂O₇²⁻",
        "color": (255, 140, 60),
        "strong": True,
    },
    # 第四批：活性氧化剂 / 还原剂（无尽活性梯度与氧化还原护盾对手）
    "ClO": {
        "symbol": "Cl",
        "label": "ClO⁻",
        "color": (130, 240, 220),
        "strong": False,
        "active": True,
    },
    "S2O8": {
        "symbol": "S",
        "label": "S₂O₈²⁻",
        "color": (255, 150, 80),
        "strong": False,
        "active": True,
    },
    "act_MnO4": {
        "symbol": "Mn",
        "label": "MnO₄⁻",
        "color": (200, 80, 190),
        "strong": False,
        "active": True,
    },
    "act_Cr2O7": {
        "symbol": "Cr",
        "label": "Cr₂O₇²⁻",
        "color": (255, 140, 60),
        "strong": False,
        "active": True,
    },
    "act_Na": {
        "symbol": "Na",
        "label": "Na⁺",
        "color": (255, 205, 90),
        "strong": False,
        "active": True,
    },
    "act_K": {
        "symbol": "K",
        "label": "K⁺",
        "color": (201, 160, 255),
        "strong": False,
        "active": True,
    },
    "Mg": {
        "symbol": "Mg",
        "label": "Mg²⁺",
        "color": (215, 222, 232),
        "strong": False,
        "active": True,
    },
    "S2": {
        "symbol": "S",
        "label": "S²⁻",
        "color": (250, 220, 90),
        "strong": False,
        "active": True,
    },
    "SO3": {
        "symbol": "S",
        "label": "SO₃²⁻",
        "color": (150, 220, 140),
        "strong": False,
        "active": True,
    },
    # 第五批：液相微粒（挥发性微粒段），不在常规循环顺序中
    "VOL": {
        "symbol": "微",
        "label": "微粒",
        "color": (255, 176, 92),
        "strong": True,
        "volatile": True,
    },
}
# 生成对手蛇时的离子循环顺序（保证强离子之后必有可用弱键）
OPPONENT_ION_ORDER: tuple[str, ...] = (
    "Na",
    "Cl",
    "MnO4",
    "NO3",
    "SO4",
    "Cr2O7",
    "K",
    "Cl",
)

# 第四批：氧化还原活性顺序（越靠前活性越强，rank 越大）
REDOX_OXIDIZERS: tuple[str, ...] = (
    "OX",
    "S2O8",
    "F",
    "MnO4",
    "ClO",
    "Cl",
    "Cr2O7",
    "Br",
    "I",
)
REDOX_REDUCERS: tuple[str, ...] = ("K", "Na", "Mg", "S2", "SO3", "H")
REDOX_LABELS: dict[str, str] = {
    "OX": "OX",
    "S2O8": "S₂O₈²⁻",
    "F": "F",
    "MnO4": "MnO₄⁻",
    "ClO": "ClO⁻",
    "Cl": "Cl",
    "Cr2O7": "Cr₂O₇²⁻",
    "Br": "Br",
    "I": "I",
    "K": "K⁺",
    "Na": "Na⁺",
    "Mg": "Mg²⁺",
    "S2": "S²⁻",
    "SO3": "SO₃²⁻",
    "H": "H",
}


def _redox_key(ion_id: str) -> str:
    """去掉活性对手离子的 act_ 前缀。"""
    return ion_id[4:] if ion_id.startswith("act_") else ion_id


def redox_role(ion_id: str) -> str | None:
    """返回离子在氧化还原活性表中的角色：oxidizer / reducer / None。"""
    key = _redox_key(ion_id)
    if key in REDOX_OXIDIZERS:
        return "oxidizer"
    if key in REDOX_REDUCERS:
        return "reducer"
    return None


def redox_rank(ion_id: str) -> int:
    """离子活性等级：越强 rank 越大，不在活性表中为 0。"""
    key = _redox_key(ion_id)
    if key in REDOX_OXIDIZERS:
        return len(REDOX_OXIDIZERS) - REDOX_OXIDIZERS.index(key)
    if key in REDOX_REDUCERS:
        return len(REDOX_REDUCERS) - REDOX_REDUCERS.index(key)
    return 0


def redox_label(ion_id: str) -> str:
    """离子在护盾/提示中显示的名称。"""
    key = _redox_key(ion_id)
    if key in REDOX_LABELS:
        return REDOX_LABELS[key]
    info = OPPONENT_IONS.get(ion_id) or OPPONENT_IONS.get(key)
    if info:
        return str(info["label"])
    return key


_FORMULA_TOKEN = re.compile(r"([A-Z][a-z]?)(\d*)")
_LEADING_COEFF = re.compile(r"^(\d+)")


def parse_formula(formula: str) -> dict[str, int]:
    """解析化学式（如 C6H5NO2、CH3COOC2H5）为各元素原子数。"""
    atoms: dict[str, int] = {}
    pos = 0
    text = formula.strip()
    for match in _FORMULA_TOKEN.finditer(text):
        if match.start() != pos:
            raise ValueError(f"无法解析化学式: {formula!r}")
        element = match.group(1)
        count = int(match.group(2)) if match.group(2) else 1
        atoms[element] = atoms.get(element, 0) + count
        pos = match.end()
    if pos != len(text) or not atoms:
        raise ValueError(f"无法解析化学式: {formula!r}")
    return atoms


def parse_term(term: str) -> tuple[int, dict[str, int]]:
    """解析产物项：可带前置整数系数，如 '2NaCl' -> (2, {'Na':1,'Cl':1})。"""
    text = term.strip()
    match = _LEADING_COEFF.match(text)
    coeff = int(match.group(1)) if match else 1
    formula = text[match.end() :] if match else text
    return coeff, parse_formula(formula)


def equation_balanced(
    reactants: dict[str, int], products: list[str] | tuple[str, ...]
) -> bool:
    """按原子守恒校验方程式两端是否配平（反应物为基团 token: 系数）。"""
    left: dict[str, int] = {}
    for token, coeff in reactants.items():
        for element, count in parse_formula(token).items():
            left[element] = left.get(element, 0) + count * int(coeff)
    right: dict[str, int] = {}
    for term in products:
        coeff, atoms = parse_term(term)
        for element, count in atoms.items():
            right[element] = right.get(element, 0) + count * coeff
    return left == right


# 危险品 / 成对反应物件的徽章配色
HAZARD_COLORS: dict[str, RGB] = {
    "Na": (240, 240, 250),
    "K": (214, 182, 255),
    "Na2O": (232, 236, 244),
    "K2O": (222, 206, 250),
    "P4": (245, 225, 150),
    "Mg": (215, 222, 232),
    "Na2O2": (255, 210, 110),
    "Mn2O7": (96, 196, 128),
    "CrO3": (214, 72, 72),
    "NG": (240, 220, 140),
    "HE": (255, 204, 96),
    "MnO2": (140, 150, 168),
    "HCl": (190, 235, 210),
    "CO2": (198, 232, 248),
    "BR2": (225, 95, 45),
    "FUEL": (255, 186, 104),
    "SO2": (236, 222, 120),
    "H2S": (214, 226, 146),
    "CO": (200, 210, 220),
}


def hex_to_rgb(value: str) -> RGB:
    """把 #RRGGBB 字符串转为 (r, g, b)。"""
    text = value.lstrip("#")
    return (int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16))


def clamp_color(rgb: RGB) -> RGB:
    """把颜色通道夹到 0~255。"""
    return (
        max(0, min(255, int(rgb[0]))),
        max(0, min(255, int(rgb[1]))),
        max(0, min(255, int(rgb[2]))),
    )


def lerp_color(a: RGB, b: RGB, t: float) -> RGB:
    """两色线性插值，t=0 返回 a，t=1 返回 b。"""
    t = max(0.0, min(1.0, t))
    return clamp_color(
        (
            a[0] + (b[0] - a[0]) * t,
            a[1] + (b[1] - a[1]) * t,
            a[2] + (b[2] - a[2]) * t,
        )
    )


def darken(rgb: RGB, factor: float) -> RGB:
    """按比例压暗颜色（factor<1 变暗）。"""
    return clamp_color((rgb[0] * factor, rgb[1] * factor, rgb[2] * factor))


def lighten(rgb: RGB, amount: float) -> RGB:
    """向白色混合提亮，amount 为 0~1。"""
    return lerp_color(rgb, (255, 255, 255), amount)


def mix_solution_color(recipe: dict[str, int]) -> RGB:
    """按药剂用量把蒸馏水与各药剂做加权平均，得到深色调的溶液底色。"""
    total = WATER_UNITS
    r = WATER_COLOR[0] * WATER_UNITS
    g = WATER_COLOR[1] * WATER_UNITS
    b = WATER_COLOR[2] * WATER_UNITS
    for reagent in REAGENTS:
        try:
            amount = float(recipe.get(reagent["id"], 0) or 0)
        except (TypeError, ValueError):
            amount = 0.0
        amount = max(0.0, amount)
        if amount <= 0:
            continue
        color = reagent["color"]
        r += color[0] * amount
        g += color[1] * amount
        b += color[2] * amount
        total += amount
    return darken((r / total, g / total, b / total), BRIGHTNESS_DAMP)


def cold_factor(temp: float, comfort_min: float, temp_min: float = 0.0) -> float:
    """低于适宜下限的“偏冷程度”，0（不冷）~ 1（达到最低温）。"""
    span = max(1e-6, comfort_min - temp_min)
    return max(0.0, min(1.0, (comfort_min - temp) / span))


def heat_factor(temp: float, comfort_max: float, temp_max: float = 100.0) -> float:
    """高于适宜上限的“偏热程度”，0（不热）~ 1（达到最高温）。"""
    span = max(1e-6, temp_max - comfort_max)
    return max(0.0, min(1.0, (temp - comfort_max) / span))


def shift_color_for_temperature(
    rgb: RGB,
    temp: float,
    comfort_min: float,
    comfort_max: float,
    temp_min: float = 0.0,
    temp_max: float = 100.0,
) -> RGB:
    """按温度把底色连续偏移：偏冷转向冷色，偏热转向暖色并略加深。"""
    cold = cold_factor(temp, comfort_min, temp_min)
    heat = heat_factor(temp, comfort_max, temp_max)
    result = rgb
    if cold > 0.0:
        result = lerp_color(result, COLD_TINT, 0.5 * cold)
    if heat > 0.0:
        result = lerp_color(darken(result, 1.0 - 0.2 * heat), HOT_TINT, 0.5 * heat)
    return result
