"""科学素养静态数据：118 元素、化学史事件与化学家收藏条件。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

PORTRAITS_DIR = Path(__file__).resolve().parents[2] / "assets" / "portraits"

CATEGORY_COLORS: dict[str, tuple[int, int, int]] = {
    "alkali": (244, 132, 116),
    "alkaline": (246, 178, 104),
    "transition": (148, 172, 220),
    "post_transition": (136, 196, 204),
    "metalloid": (184, 204, 118),
    "nonmetal": (96, 198, 164),
    "halogen": (112, 224, 148),
    "noble": (160, 150, 246),
    "lanthanide": (232, 160, 208),
    "actinide": (206, 124, 164),
    "unknown": (172, 176, 196),
}


@dataclass(frozen=True)
class ElementDef:
    z: int
    symbol: str
    zh: str
    en: str
    mass: int
    group: int
    period: int
    category: str

    @property
    def is_core(self) -> bool:
        return self.z in CORE_ELEMENTS


# Z, 符号, 中文名（超重元素字体常缺字，留空回退英文名）, 英文名,
# 质量数 A, 族(0=镧/锕系), 周期, 分类
_RAW_ELEMENTS: tuple[tuple[int, str, str, str, int, int, int, str], ...] = (
    (1, "H", "氢", "Hydrogen", 1, 1, 1, "nonmetal"),
    (2, "He", "氦", "Helium", 4, 18, 1, "noble"),
    (3, "Li", "锂", "Lithium", 7, 1, 2, "alkali"),
    (4, "Be", "铍", "Beryllium", 9, 2, 2, "alkaline"),
    (5, "B", "硼", "Boron", 11, 13, 2, "metalloid"),
    (6, "C", "碳", "Carbon", 12, 14, 2, "nonmetal"),
    (7, "N", "氮", "Nitrogen", 14, 15, 2, "nonmetal"),
    (8, "O", "氧", "Oxygen", 16, 16, 2, "nonmetal"),
    (9, "F", "氟", "Fluorine", 19, 17, 2, "halogen"),
    (10, "Ne", "氖", "Neon", 20, 18, 2, "noble"),
    (11, "Na", "钠", "Sodium", 23, 1, 3, "alkali"),
    (12, "Mg", "镁", "Magnesium", 24, 2, 3, "alkaline"),
    (13, "Al", "铝", "Aluminium", 27, 13, 3, "post_transition"),
    (14, "Si", "硅", "Silicon", 28, 14, 3, "metalloid"),
    (15, "P", "磷", "Phosphorus", 31, 15, 3, "nonmetal"),
    (16, "S", "硫", "Sulfur", 32, 16, 3, "nonmetal"),
    (17, "Cl", "氯", "Chlorine", 35, 17, 3, "halogen"),
    (18, "Ar", "氩", "Argon", 40, 18, 3, "noble"),
    (19, "K", "钾", "Potassium", 39, 1, 4, "alkali"),
    (20, "Ca", "钙", "Calcium", 40, 2, 4, "alkaline"),
    (21, "Sc", "钪", "Scandium", 45, 3, 4, "transition"),
    (22, "Ti", "钛", "Titanium", 48, 4, 4, "transition"),
    (23, "V", "钒", "Vanadium", 51, 5, 4, "transition"),
    (24, "Cr", "铬", "Chromium", 52, 6, 4, "transition"),
    (25, "Mn", "锰", "Manganese", 55, 7, 4, "transition"),
    (26, "Fe", "铁", "Iron", 56, 8, 4, "transition"),
    (27, "Co", "钴", "Cobalt", 59, 9, 4, "transition"),
    (28, "Ni", "镍", "Nickel", 58, 10, 4, "transition"),
    (29, "Cu", "铜", "Copper", 63, 11, 4, "transition"),
    (30, "Zn", "锌", "Zinc", 64, 12, 4, "transition"),
    (31, "Ga", "镓", "Gallium", 69, 13, 4, "post_transition"),
    (32, "Ge", "锗", "Germanium", 74, 14, 4, "metalloid"),
    (33, "As", "砷", "Arsenic", 75, 15, 4, "metalloid"),
    (34, "Se", "硒", "Selenium", 80, 16, 4, "nonmetal"),
    (35, "Br", "溴", "Bromine", 79, 17, 4, "halogen"),
    (36, "Kr", "氪", "Krypton", 84, 18, 4, "noble"),
    (37, "Rb", "铷", "Rubidium", 85, 1, 5, "alkali"),
    (38, "Sr", "锶", "Strontium", 88, 2, 5, "alkaline"),
    (39, "Y", "钇", "Yttrium", 89, 3, 5, "transition"),
    (40, "Zr", "锆", "Zirconium", 90, 4, 5, "transition"),
    (41, "Nb", "铌", "Niobium", 93, 5, 5, "transition"),
    (42, "Mo", "钼", "Molybdenum", 98, 6, 5, "transition"),
    (43, "Tc", "锝", "Technetium", 98, 7, 5, "transition"),
    (44, "Ru", "钌", "Ruthenium", 102, 8, 5, "transition"),
    (45, "Rh", "铑", "Rhodium", 103, 9, 5, "transition"),
    (46, "Pd", "钯", "Palladium", 106, 10, 5, "transition"),
    (47, "Ag", "银", "Silver", 107, 11, 5, "transition"),
    (48, "Cd", "镉", "Cadmium", 114, 12, 5, "transition"),
    (49, "In", "铟", "Indium", 115, 13, 5, "post_transition"),
    (50, "Sn", "锡", "Tin", 120, 14, 5, "post_transition"),
    (51, "Sb", "锑", "Antimony", 121, 15, 5, "metalloid"),
    (52, "Te", "碲", "Tellurium", 130, 16, 5, "metalloid"),
    (53, "I", "碘", "Iodine", 127, 17, 5, "halogen"),
    (54, "Xe", "氙", "Xenon", 132, 18, 5, "noble"),
    (55, "Cs", "铯", "Caesium", 133, 1, 6, "alkali"),
    (56, "Ba", "钡", "Barium", 138, 2, 6, "alkaline"),
    (57, "La", "镧", "Lanthanum", 139, 0, 6, "lanthanide"),
    (58, "Ce", "铈", "Cerium", 140, 0, 6, "lanthanide"),
    (59, "Pr", "镨", "Praseodymium", 141, 0, 6, "lanthanide"),
    (60, "Nd", "钕", "Neodymium", 142, 0, 6, "lanthanide"),
    (61, "Pm", "钷", "Promethium", 145, 0, 6, "lanthanide"),
    (62, "Sm", "钐", "Samarium", 152, 0, 6, "lanthanide"),
    (63, "Eu", "铕", "Europium", 153, 0, 6, "lanthanide"),
    (64, "Gd", "钆", "Gadolinium", 158, 0, 6, "lanthanide"),
    (65, "Tb", "铽", "Terbium", 159, 0, 6, "lanthanide"),
    (66, "Dy", "镝", "Dysprosium", 164, 0, 6, "lanthanide"),
    (67, "Ho", "钬", "Holmium", 165, 0, 6, "lanthanide"),
    (68, "Er", "铒", "Erbium", 166, 0, 6, "lanthanide"),
    (69, "Tm", "铥", "Thulium", 169, 0, 6, "lanthanide"),
    (70, "Yb", "镱", "Ytterbium", 174, 0, 6, "lanthanide"),
    (71, "Lu", "镥", "Lutetium", 175, 0, 6, "lanthanide"),
    (72, "Hf", "铪", "Hafnium", 180, 4, 6, "transition"),
    (73, "Ta", "钽", "Tantalum", 181, 5, 6, "transition"),
    (74, "W", "钨", "Tungsten", 184, 6, 6, "transition"),
    (75, "Re", "铼", "Rhenium", 187, 7, 6, "transition"),
    (76, "Os", "锇", "Osmium", 192, 8, 6, "transition"),
    (77, "Ir", "铱", "Iridium", 193, 9, 6, "transition"),
    (78, "Pt", "铂", "Platinum", 195, 10, 6, "transition"),
    (79, "Au", "金", "Gold", 197, 11, 6, "transition"),
    (80, "Hg", "汞", "Mercury", 202, 12, 6, "transition"),
    (81, "Tl", "铊", "Thallium", 205, 13, 6, "post_transition"),
    (82, "Pb", "铅", "Lead", 208, 14, 6, "post_transition"),
    (83, "Bi", "铋", "Bismuth", 209, 15, 6, "post_transition"),
    (84, "Po", "钋", "Polonium", 209, 16, 6, "post_transition"),
    (85, "At", "砹", "Astatine", 210, 17, 6, "halogen"),
    (86, "Rn", "氡", "Radon", 222, 18, 6, "noble"),
    (87, "Fr", "钫", "Francium", 223, 1, 7, "alkali"),
    (88, "Ra", "镭", "Radium", 226, 2, 7, "alkaline"),
    (89, "Ac", "锕", "Actinium", 227, 0, 7, "actinide"),
    (90, "Th", "钍", "Thorium", 232, 0, 7, "actinide"),
    (91, "Pa", "镤", "Protactinium", 231, 0, 7, "actinide"),
    (92, "U", "铀", "Uranium", 238, 0, 7, "actinide"),
    (93, "Np", "镎", "Neptunium", 237, 0, 7, "actinide"),
    (94, "Pu", "钚", "Plutonium", 244, 0, 7, "actinide"),
    (95, "Am", "镅", "Americium", 243, 0, 7, "actinide"),
    (96, "Cm", "锔", "Curium", 247, 0, 7, "actinide"),
    (97, "Bk", "锫", "Berkelium", 247, 0, 7, "actinide"),
    (98, "Cf", "锎", "Californium", 251, 0, 7, "actinide"),
    (99, "Es", "锿", "Einsteinium", 252, 0, 7, "actinide"),
    (100, "Fm", "镄", "Fermium", 257, 0, 7, "actinide"),
    (101, "Md", "钔", "Mendelevium", 258, 0, 7, "actinide"),
    (102, "No", "锘", "Nobelium", 259, 0, 7, "actinide"),
    (103, "Lr", "铹", "Lawrencium", 266, 0, 7, "actinide"),
    (104, "Rf", "", "Rutherfordium", 267, 4, 7, "transition"),
    (105, "Db", "", "Dubnium", 268, 5, 7, "transition"),
    (106, "Sg", "", "Seaborgium", 269, 6, 7, "transition"),
    (107, "Bh", "", "Bohrium", 270, 7, 7, "transition"),
    (108, "Hs", "", "Hassium", 269, 8, 7, "transition"),
    (109, "Mt", "", "Meitnerium", 278, 9, 7, "unknown"),
    (110, "Ds", "", "Darmstadtium", 281, 10, 7, "unknown"),
    (111, "Rg", "", "Roentgenium", 282, 11, 7, "unknown"),
    (112, "Cn", "", "Copernicium", 285, 12, 7, "unknown"),
    (113, "Nh", "", "Nihonium", 286, 13, 7, "unknown"),
    (114, "Fl", "", "Flerovium", 289, 14, 7, "unknown"),
    (115, "Mc", "", "Moscovium", 290, 15, 7, "unknown"),
    (116, "Lv", "", "Livermorium", 293, 16, 7, "unknown"),
    (117, "Ts", "", "Tennessine", 294, 17, 7, "unknown"),
    (118, "Og", "", "Oganesson", 294, 18, 7, "unknown"),
)

ELEMENTS: dict[int, ElementDef] = {row[0]: ElementDef(*row) for row in _RAW_ELEMENTS}

# 普通对局可收集的 36 个核心元素
CORE_ELEMENTS: tuple[int, ...] = (
    1,
    2,
    3,
    5,
    6,
    7,
    8,
    9,
    10,
    11,
    12,
    13,
    14,
    15,
    16,
    17,
    18,
    19,
    20,
    22,
    24,
    25,
    26,
    27,
    28,
    29,
    30,
    35,
    47,
    50,
    53,
    56,
    78,
    79,
    80,
    82,
)
CORE_SET = frozenset(CORE_ELEMENTS)
NONCORE_ELEMENTS: tuple[int, ...] = tuple(
    z for z in sorted(ELEMENTS) if z not in CORE_SET
)


def element(z: int) -> ElementDef | None:
    return ELEMENTS.get(int(z))


def element_display_name(z: int, lang: str = "zh") -> str:
    item = ELEMENTS.get(int(z))
    if item is None:
        return str(z)
    if lang == "zh" and item.zh:
        return item.zh
    return item.en


def layout_cell(z: int) -> tuple[int, int]:
    """返回周期表布局 (row, col)：0-6 为主表 7 行，7 为镧系，8 为锕系。"""
    if z == 1:
        return 0, 0
    if z == 2:
        return 0, 17
    if 3 <= z <= 4:
        return 1, z - 3
    if 5 <= z <= 10:
        return 1, z - 5 + 12
    if 11 <= z <= 12:
        return 2, z - 11
    if 13 <= z <= 18:
        return 2, z - 13 + 12
    if 19 <= z <= 36:
        return 3, z - 19
    if 37 <= z <= 54:
        return 4, z - 37
    if 55 <= z <= 56:
        return 5, z - 55
    if 57 <= z <= 71:
        return 7, z - 57 + 2
    if 72 <= z <= 86:
        return 5, z - 72 + 3
    if 87 <= z <= 88:
        return 6, z - 87
    if 89 <= z <= 103:
        return 8, z - 89 + 2
    if 104 <= z <= 118:
        return 6, z - 104 + 3
    return 0, 0


def group_label(z: int, lang: str = "zh") -> str:
    item = ELEMENTS.get(int(z))
    if item is None:
        return ""
    if item.group:
        return f"{item.group}"
    if lang == "zh":
        return "镧系" if 57 <= z <= 71 else "锕系"
    return "Lanthanide" if 57 <= z <= 71 else "Actinide"


@dataclass(frozen=True)
class HistoryEvent:
    id: str
    year: str
    title_zh: str
    title_en: str
    blurb_zh: str
    blurb_en: str
    elements: tuple[int, ...]
    required_hits: int = 2
    min_time: float = 30.0
    min_score: int = 12
    min_level: int = 2

    def title(self, lang: str = "zh") -> str:
        return self.title_zh if lang == "zh" else self.title_en

    def blurb(self, lang: str = "zh") -> str:
        return self.blurb_zh if lang == "zh" else self.blurb_en


HISTORY_EVENTS: tuple[HistoryEvent, ...] = (
    HistoryEvent(
        "boyle_1661",
        "1661",
        "《怀疑派化学家》出版",
        "The Sceptical Chymist",
        "波义耳出版《怀疑派化学家》，主张用实验检验炼金术旧说，"
        "把化学引向研究元素与化合物的独立科学。",
        "Robert Boyle publishes The Sceptical Chymist, arguing for experiment "
        "over alchemical dogma and helping establish chemistry as an "
        "independent science.",
        (1, 8, 36, 54, 86, 118, 37, 55, 87),
        2,
        30.0,
        12,
        2,
    ),
    HistoryEvent(
        "priestley_1774",
        "1774",
        "普利斯特利制得氧气",
        "Priestley isolates oxygen",
        "普利斯特利加热氧化汞得到一种助燃的气体，后来被拉瓦锡命名为氧气。",
        "Joseph Priestley heats mercury oxide and collects a gas that "
        "supports burning; Lavoisier later names it oxygen.",
        (7, 8, 31, 32, 33, 34, 49, 51, 52),
        2,
        30.0,
        14,
        2,
    ),
    HistoryEvent(
        "lavoisier_1789",
        "1789",
        "拉瓦锡确立质量守恒",
        "Lavoisier and conservation of mass",
        "拉瓦锡用定量实验证明化学反应前后物质总质量不变，并建立现代化学命名体系。",
        "Antoine Lavoisier shows by careful weighing that mass is conserved "
        "in chemical reactions and helps create modern chemical nomenclature.",
        (4, 8, 38, 48, 80, 81, 83, 84, 85),
        2,
        35.0,
        16,
        2,
    ),
    HistoryEvent(
        "wohler_1828",
        "1828",
        "维勒合成尿素",
        "Wöhler synthesizes urea",
        "维勒在实验室由无机物氰酸铵制得尿素，打破了有机物只能由生命产生的观念。",
        "Friedrich Wöhler prepares urea from ammonium cyanate in the lab, "
        "blurring the boundary between inorganic and organic chemistry.",
        (6, 7, 57, 58, 59, 60, 61, 62, 63, 64),
        2,
        35.0,
        16,
        2,
    ),
    HistoryEvent(
        "mendeleev_1869",
        "1869",
        "门捷列夫发表元素周期表",
        "Mendeleev's periodic table",
        "门捷列夫按原子量排列已知元素，留出空位并预言了类铝、类硼、类硅等未知元素。",
        "Dmitri Mendeleev arranges the elements by atomic weight, leaves "
        "gaps, and predicts undiscovered elements such as eka-aluminium and "
        "eka-silicon.",
        (1, 8, 21, 39, 40, 41, 43, 44, 45, 46),
        2,
        40.0,
        18,
        2,
    ),
    HistoryEvent(
        "curie_1898",
        "1898",
        "居里夫妇发现钋和镭",
        "The Curies discover polonium and radium",
        "居里夫妇从沥青铀矿中分离出放射性更强的新元素钋和镭，开创放射性研究。",
        "Marie and Pierre Curie isolate the new radioactive elements "
        "polonium and radium from pitchblende, founding the study of "
        "radioactivity.",
        (1, 8, 88, 89, 90, 91, 92, 93, 94),
        2,
        40.0,
        20,
        2,
    ),
    HistoryEvent(
        "haber_1909",
        "1909",
        "哈伯合成氨",
        "Haber–Bosch ammonia synthesis",
        "哈伯实现氮气与氢气在高温高压下合成氨，"
        "随后博施将其工业化，为化肥生产奠定基础。",
        "Fritz Haber synthesizes ammonia from nitrogen and hydrogen under "
        "high pressure, and Carl Bosch scales the process up for fertilizer "
        "production.",
        (1, 7, 26, 65, 66, 67, 68, 69, 70, 71),
        2,
        40.0,
        20,
        2,
    ),
    HistoryEvent(
        "moseley_1913",
        "1913",
        "莫塞莱确立原子序数",
        "Moseley measures atomic number",
        "莫塞莱用 X 射线光谱发现原子序数才是元素在周期表中的真正排序依据。",
        "Henry Moseley uses X-ray spectra to show that atomic number, not "
        "atomic weight, orders the elements.",
        (13, 29, 23, 42, 72, 73, 74, 75, 76, 77),
        2,
        45.0,
        22,
        2,
    ),
    HistoryEvent(
        "hou_1943",
        "1943",
        "侯德榜发明联合制碱法",
        "Hou's process for soda ash",
        "侯德榜改进索尔维法，将制碱与合成氨联合，提高食盐利用率并减少废液。",
        "Hou Debang combines soda production with ammonia synthesis, raising "
        "salt utilization and reducing waste.",
        (11, 17, 95, 96, 97, 98, 99, 100, 101, 102, 103),
        2,
        45.0,
        22,
        2,
    ),
    HistoryEvent(
        "miller_urey_1953",
        "1953",
        "米勒-尤里实验",
        "Miller–Urey experiment",
        "米勒与尤里在模拟原始地球大气的放电实验中得到了多种氨基酸，"
        "启发了生命起源研究。",
        "Stanley Miller and Harold Urey produce amino acids in a "
        "spark-discharge experiment simulating the early Earth atmosphere.",
        (1, 6, 7, 8, 104, 105, 106, 107, 108, 109, 110),
        2,
        45.0,
        24,
        2,
    ),
    HistoryEvent(
        "kroto_1985",
        "1985",
        "富勒烯 C60 的发现",
        "Discovery of buckminsterfullerene",
        "克鲁托、斯莫利与柯尔在激光蒸发石墨的实验中发现了由 60 个碳原子"
        "组成的笼状分子 C60。",
        "Harry Kroto, Richard Smalley and Robert Curl discover the cage-like "
        "carbon molecule C60 during laser vaporization of graphite.",
        (6, 111, 112, 113, 114, 115, 116, 117),
        2,
        50.0,
        26,
        2,
    ),
    HistoryEvent(
        "li_ion_2019",
        "2019",
        "锂离子电池获诺贝尔化学奖",
        "Nobel Prize for lithium-ion batteries",
        "古迪纳夫、惠廷厄姆与吉野彰因开发锂离子电池共享 2019 年"
        "诺贝尔化学奖，让便携电子设备成为可能。",
        "John Goodenough, Stanley Whittingham and Akira Yoshino share the "
        "2019 Nobel Prize in Chemistry for developing lithium-ion batteries.",
        (3, 25, 26, 27, 28),
        2,
        50.0,
        28,
        2,
    ),
)

EVENT_BY_ID: dict[str, HistoryEvent] = {e.id: e for e in HISTORY_EVENTS}


@dataclass(frozen=True)
class ChemistDef:
    id: str
    zh: str
    en: str
    years: str
    bio_zh: str
    bio_en: str
    portrait: str
    conditions: tuple[dict[str, Any], ...]

    def name(self, lang: str = "zh") -> str:
        return self.zh if lang == "zh" else self.en

    def bio(self, lang: str = "zh") -> str:
        return self.bio_zh if lang == "zh" else self.bio_en


def _cond(
    kind: str, targets: list[Any] | tuple[Any, ...], need: int = 1
) -> dict[str, Any]:
    return {"kind": kind, "targets": list(targets), "need": int(need)}


CHEMISTS: tuple[ChemistDef, ...] = (
    ChemistDef(
        "boyle",
        "罗伯特·波义耳",
        "Robert Boyle",
        "1627–1691",
        "近代化学奠基人之一，1661 年出版《怀疑派化学家》，提出以实验研究元素与化合物。",
        "A founder of modern chemistry whose 1661 book The Sceptical "
        "Chymist championed experiment and the idea of elements.",
        "boyle.jpg",
        (
            _cond("elements", [1, 8, 17], 2),
            _cond("quiz", ["p39"]),
            _cond("history", ["boyle_1661"]),
        ),
    ),
    ChemistDef(
        "priestley",
        "约瑟夫·普利斯特利",
        "Joseph Priestley",
        "1733–1804",
        "英国化学家，1774 年加热氧化汞制得氧气，还发现了氨、一氧化二氮等多种气体。",
        "English chemist who isolated oxygen in 1774 and discovered several "
        "gases including ammonia and nitrous oxide.",
        "priestley.jpg",
        (
            _cond("elements", [7, 8, 18], 2),
            _cond("quiz", ["p40"]),
            _cond("history", ["priestley_1774"]),
        ),
    ),
    ChemistDef(
        "lavoisier",
        "安托万·拉瓦锡",
        "Antoine Lavoisier",
        "1743–1794",
        "法国化学家，以定量实验确立质量守恒定律，"
        "并给氧气和氢气命名，被誉为现代化学之父。",
        "French chemist who established conservation of mass through "
        "quantitative experiments and named oxygen and hydrogen.",
        "lavoisier.jpg",
        (
            _cond("elements", [1, 8, 80], 2),
            _cond("quiz", ["p41"]),
            _cond("history", ["lavoisier_1789"]),
        ),
    ),
    ChemistDef(
        "davy",
        "汉弗莱·戴维",
        "Humphry Davy",
        "1778–1829",
        "英国化学家，用电解法分离出钾、钠、钙等活泼金属，"
        "并研究了一氧化二氮的麻醉作用。",
        "English chemist who isolated reactive metals such as potassium and "
        "sodium by electrolysis and studied nitrous oxide.",
        "davy.jpg",
        (
            _cond("elements", [11, 17, 19, 20], 2),
            _cond("equations", ["kcl", "nacl"], 1),
            _cond("quiz", ["p53"]),
        ),
    ),
    ChemistDef(
        "wohler",
        "弗里德里希·维勒",
        "Friedrich Wöhler",
        "1800–1882",
        "德国化学家，1828 年在实验室由无机物氰酸铵制得尿素，动摇了生命力论。",
        "German chemist who synthesized urea from ammonium cyanate in 1828, "
        "weakening the doctrine of vitalism.",
        "wohler.jpg",
        (
            _cond("elements", [6, 7, 8], 2),
            _cond("quiz", ["p42"]),
            _cond("history", ["wohler_1828"]),
        ),
    ),
    ChemistDef(
        "mendeleev",
        "德米特里·门捷列夫",
        "Dmitri Mendeleev",
        "1834–1907",
        "俄国化学家，1869 年发表元素周期表，并按周期律预言了多种未知元素的性质。",
        "Russian chemist who published the periodic table in 1869 and "
        "predicted the properties of undiscovered elements.",
        "mendeleev.jpg",
        (
            _cond("elements", [1, 8, 17, 19, 20], 3),
            _cond("quiz", ["p43"]),
            _cond("history", ["mendeleev_1869"]),
        ),
    ),
    ChemistDef(
        "curie",
        "玛丽·居里",
        "Marie Curie",
        "1867–1934",
        "波兰裔法国科学家，与皮埃尔·居里共同发现钋和镭，两次获得诺贝尔奖。",
        "Polish-born French scientist who discovered polonium and radium "
        "with Pierre Curie and won two Nobel Prizes.",
        "curie.jpg",
        (
            _cond("elements", [84, 86, 88, 90, 92], 2),
            _cond("quiz", ["p44"]),
            _cond("history", ["curie_1898"]),
        ),
    ),
    ChemistDef(
        "haber",
        "弗里茨·哈伯",
        "Fritz Haber",
        "1868–1934",
        "德国化学家，发明合成氨的哈伯法，使工业固氮成为可能，1918 年获诺贝尔化学奖。",
        "German chemist who developed the Haber process for ammonia "
        "synthesis, enabling industrial nitrogen fixation.",
        "haber.jpg",
        (
            _cond("elements", [1, 7, 26], 2),
            _cond("quiz", ["p45"]),
            _cond("history", ["haber_1909"]),
        ),
    ),
    ChemistDef(
        "moseley",
        "亨利·莫塞莱",
        "Henry Moseley",
        "1887–1915",
        "英国物理学家，用 X 射线光谱测定元素原子序数，"
        "确立了周期表按核电荷数排序的原则。",
        "English physicist whose X-ray spectra showed that atomic number "
        "orders the periodic table.",
        "moseley.jpg",
        (
            _cond("elements", [13, 26, 29, 30], 2),
            _cond("quiz", ["p46"]),
            _cond("history", ["moseley_1913"]),
        ),
    ),
    ChemistDef(
        "hou",
        "侯德榜",
        "Hou Debang",
        "1890–1974",
        "中国化学工程专家，改进索尔维制碱法并发明联合制碱法，推动民族制碱工业发展。",
        "Chinese chemical engineer who improved soda production and "
        "developed the combined Hou process.",
        "hou.jpg",
        (
            _cond("elements", [6, 7, 11, 17], 2),
            _cond("equations", ["nacl", "nacl2"], 1),
            _cond("quiz", ["p47"]),
        ),
    ),
    ChemistDef(
        "miller",
        "斯坦利·米勒",
        "Stanley Miller",
        "1930–2007",
        "美国化学家，1953 年与尤里完成放电实验，在模拟原始大气中合成了氨基酸。",
        "American chemist who, with Harold Urey, produced amino acids in a "
        "simulated early-Earth atmosphere.",
        "miller.jpg",
        (
            _cond("elements", [1, 6, 7, 8], 3),
            _cond("quiz", ["p48"]),
            _cond("history", ["miller_urey_1953"]),
        ),
    ),
    ChemistDef(
        "kroto",
        "哈罗德·克鲁托",
        "Harry Kroto",
        "1939–2016",
        "英国化学家，1985 年参与发现富勒烯 C60，1996 年获诺贝尔化学奖。",
        "English chemist who co-discovered buckminsterfullerene C60 in 1985 "
        "and shared the 1996 Nobel Prize in Chemistry.",
        "kroto.jpg",
        (
            _cond("elements", [6], 1),
            _cond("quiz", ["p49"]),
            _cond("history", ["kroto_1985"]),
        ),
    ),
    ChemistDef(
        "goodenough",
        "约翰·古迪纳夫",
        "John Goodenough",
        "1922–2023",
        "美国材料科学家，推动钴酸锂等锂离子电池正极材料实用化，2019 年获诺贝尔化学奖。",
        "American materials scientist who advanced lithium cobalt oxide "
        "cathodes for lithium-ion batteries, winning the 2019 Nobel Prize.",
        "goodenough.jpg",
        (
            _cond("elements", [3, 25, 26, 27, 28], 2),
            _cond("quiz", ["p50"]),
            _cond("history", ["li_ion_2019"]),
        ),
    ),
    ChemistDef(
        "pauling",
        "莱纳斯·鲍林",
        "Linus Pauling",
        "1901–1994",
        "美国化学家，量子化学与化学键理论的先驱，"
        "提出电负性概念，1954 年获诺贝尔化学奖。",
        "American chemist and pioneer of quantum chemistry and chemical "
        "bonding who introduced electronegativity.",
        "pauling.jpg",
        (
            _cond("elements", [1, 6, 7, 8, 9, 17], 4),
            _cond("equations", ["neutralize", "hydrogenate"], 1),
            _cond("quiz", ["p51", "p52"]),
        ),
    ),
)

CHEMIST_BY_ID: dict[str, ChemistDef] = {c.id: c for c in CHEMISTS}

HAZARD_TIPS: dict[str, dict[str, str]] = {
    "peroxide": {
        "zh": (
            "过氧化物受热或受撞击易分解并放出氧气，强氧化性可能引发燃烧甚至爆炸，"
            "必须密封、避光、低温保存。"
        ),
        "en": (
            "Peroxides decompose on heating or shock and release oxygen; "
            "their strong oxidizing power can cause fire or explosion. "
            "Store them sealed, cool and away from light."
        ),
    },
    "azide": {
        "zh": (
            "叠氮化物受热或撞击会迅速分解产生大量氮气，是汽车安全气囊的原理，"
            "也是实验室需要小心处理的易爆物。"
        ),
        "en": (
            "Azides decompose rapidly on heating or shock, releasing nitrogen "
            "gas. This drives airbags but also makes them shock-sensitive "
            "laboratory explosives."
        ),
    },
}


def portrait_path(chemist: ChemistDef) -> Path | None:
    if not chemist.portrait:
        return None
    return PORTRAITS_DIR / chemist.portrait


def condition_progress(cond: dict[str, Any], state: dict[str, Any]) -> dict[str, Any]:
    collection = state.get("collection", {}) if isinstance(state, dict) else {}
    if not isinstance(collection, dict):
        collection = {}
    kind = cond.get("kind")
    targets = cond.get("targets") or []
    need = max(1, int(cond.get("need", 1)))
    got = 0
    if kind == "elements":
        have = collection.get("elements", {})
        if isinstance(have, dict):
            for z in targets:
                if str(int(z)) in have:
                    got += 1
    elif kind == "equations":
        codex = state.get("codex", {}) if isinstance(state, dict) else {}
        if isinstance(codex, dict):
            for eq_id in targets:
                try:
                    if int(codex.get(eq_id, 0)) > 0:
                        got += 1
                except (TypeError, ValueError):
                    pass
    elif kind == "quiz":
        have = collection.get("quiz", {})
        if isinstance(have, dict):
            got = sum(1 for qid in targets if qid in have)
    elif kind == "history":
        have = collection.get("events", {})
        if isinstance(have, dict):
            got = sum(1 for eid in targets if eid in have)
    got = min(got, need)
    return {"kind": kind, "got": got, "need": need, "done": got >= need}


def chemist_progress(
    state: dict[str, Any], chemist: ChemistDef
) -> list[dict[str, Any]]:
    return [condition_progress(cond, state) for cond in chemist.conditions]


def chemist_ready(state: dict[str, Any], chemist: ChemistDef) -> bool:
    return all(condition_progress(cond, state)["done"] for cond in chemist.conditions)
