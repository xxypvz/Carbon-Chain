"""中英双语文本表与翻译器（纯逻辑，不依赖 pygame）。"""

from __future__ import annotations

LANGS = ("zh", "en")

TEXTS: dict[str, dict[str, str]] = {
    # ---------------- 通用 / 菜单
    "app.title": {"zh": "碳链", "en": "CARBON CHAIN"},
    "app.subtitle": {
        "zh": "化学主题贪吃蛇 · 让碳链越长越稳",
        "en": "A chemistry-themed snake game",
    },
    "menu.start": {"zh": "开始游戏", "en": "Start Game"},
    "menu.skins": {"zh": "蛇头选择", "en": "Snake Head"},
    "menu.mixing": {"zh": "溶液调配", "en": "Solution Lab"},
    "menu.language": {"zh": "语言：中文", "en": "Language: English"},
    "menu.sound_on": {"zh": "音效：开", "en": "Sound: On"},
    "menu.sound_off": {"zh": "音效：关", "en": "Sound: Off"},
    "menu.quit": {"zh": "退出游戏", "en": "Quit"},
    "menu.highscore": {"zh": "最高分  {score}", "en": "BEST  {score}"},
    "menu.tagline": {
        "zh": "吃下基团、避开危险反应，夺取离子蛇尾段，让碳链达标稳定存在",
        "en": "Eat groups, dodge hazards, cleave ion snakes, grow a stable chain",
    },
    "menu.hint": {
        "zh": "方向键 / WASD 移动 · 鼠标指向 · 手柄方向 · L 语言 · M 静音",
        "en": "Arrows / WASD · Mouse aim · Gamepad · L Language · M Mute",
    },
    # ---------------- 蛇头选择
    "skin.title": {"zh": "蛇头选择", "en": "Choose Your Snake Head"},
    "skin.subtitle": {
        "zh": "14 种分子空间填充模型 · 每种显色都有化学依据",
        "en": "14 space-filling molecular models, each color with a chemical reason",
    },
    "skin.back": {"zh": "返回", "en": "Back"},
    "skin.start": {"zh": "出发", "en": "Start"},
    "skin.length": {"zh": "初始长度：{value}", "en": "Initial length: {value}"},
    "skin.inject": {
        "zh": "预注入基团（挂于链尾）",
        "en": "Pre-injected group (on tail)",
    },
    "skin.inject_none": {"zh": "无", "en": "None"},
    "skin.inject_bonus": {"zh": "+{score} 分", "en": "+{score} pts"},
    "skin.note_default": {
        "zh": "“无”保持纯净碳链，从零开始。",
        "en": "“None” keeps a pure carbon chain and starts from zero.",
    },
    "skin.attach_side": {"zh": "侧链基团", "en": "side group"},
    "skin.attach_main": {"zh": "主链基团", "en": "main-chain group"},
    "skin.hint": {
        "zh": "Enter 出发 · Esc 返回 · 点击卡片选择蛇头",
        "en": "Enter Start · Esc Back · Click a card to pick a snake head",
    },
    # ---------------- 8 套蛇头皮肤
    "skin.graphite.name": {"zh": "石墨", "en": "Graphite"},
    "skin.graphite.desc": {
        "zh": "碳单质：石墨深灰的金属光泽，最经典的碳链起点。",
        "en": (
            "Carbon allotrope: graphite's dark metallic sheen — "
            "the classic starting chain."
        ),
    },
    "skin.fe_phenol.name": {"zh": "铁-酚络合物", "en": "Fe(III)–Phenol Complex"},
    "skin.fe_phenol.desc": {
        "zh": "Fe³⁺ 与酚羟基配位显紫罗兰色，是经典的络合显色。",
        "en": "Fe³⁺ coordinated by phenolic OH turns violet.",
    },
    "skin.fe_scn.name": {"zh": "硫氰酸铁", "en": "Fe(III) Thiocyanate"},
    "skin.fe_scn.desc": {
        "zh": "Fe³⁺ + SCN⁻ → [Fe(SCN)]²⁺，溶液呈血红色。",
        "en": "Fe³⁺ + SCN⁻ → [Fe(SCN)]²⁺ gives the famous blood-red color.",
    },
    "skin.cu_aqua.name": {"zh": "四水合铜离子", "en": "Tetraaquacopper(II)"},
    "skin.cu_aqua.desc": {
        "zh": "[Cu(H₂O)₄]²⁺ 的天蓝色，铜盐溶液的代表色。",
        "en": "The sky-blue of [Cu(H₂O)₄]²⁺, signature color of copper(II) solutions.",
    },
    "skin.na_flame.name": {"zh": "钠焰色", "en": "Sodium Flame"},
    "skin.na_flame.desc": {
        "zh": "焰色反应：钠离子灼烧发出 589 nm 的亮黄色。",
        "en": "Flame test: sodium emits bright yellow at 589 nm.",
    },
    "skin.k_flame.name": {"zh": "钾焰色", "en": "Potassium Flame"},
    "skin.k_flame.desc": {
        "zh": "焰色反应：钾呈浅紫色（常透过蓝色钴玻璃观察）。",
        "en": "Flame test: potassium burns lilac (viewed through cobalt glass).",
    },
    "skin.sr_flame.name": {"zh": "锶焰色", "en": "Strontium Flame"},
    "skin.sr_flame.desc": {
        "zh": "焰色反应：锶离子发出洋红/深红色火焰。",
        "en": "Flame test: strontium gives a crimson-red flame.",
    },
    "skin.cu_flame.name": {"zh": "铜焰色", "en": "Copper Flame"},
    "skin.cu_flame.desc": {
        "zh": "焰色反应：铜盐灼烧呈特征绿色。",
        "en": "Flame test: copper salts burn with a characteristic green flame.",
    },
    "skin.p4.name": {"zh": "白磷 P₄", "en": "White Phosphorus P₄"},
    "skin.p4.desc": {
        "zh": "正四面体 P₄ 分子，蜡状淡黄固体，40℃ 即自燃。",
        "en": "Tetrahedral P₄ molecule: waxy pale-yellow solid, self-ignites at 40°C.",
    },
    "skin.ch4.name": {"zh": "甲烷 CH₄", "en": "Methane CH₄"},
    "skin.ch4.desc": {
        "zh": "正四面体构型的天然气分子，碳氢键对称分布。",
        "en": "Tetrahedral natural-gas molecule with four symmetric C–H bonds.",
    },
    "skin.co2.name": {"zh": "干冰 CO₂", "en": "Dry Ice CO₂"},
    "skin.co2.desc": {
        "zh": "直线形 O=C=O，固态干冰在 −78.5℃ 直接升华。",
        "en": "Linear O=C=O; solid dry ice sublimes directly at −78.5°C.",
    },
    "skin.nh3.name": {"zh": "氨 NH₃", "en": "Ammonia NH₃"},
    "skin.nh3.desc": {
        "zh": "三角锥形分子，孤对电子赋予它刺激性气味。",
        "en": "Trigonal-pyramidal molecule whose lone pair gives its pungent smell.",
    },
    "skin.c60.name": {"zh": "富勒烯 C₆₀", "en": "Fullerene C₆₀"},
    "skin.c60.desc": {
        "zh": "足球状碳笼，由五元环与六元环拼成的第三类碳单质。",
        "en": "Soccer-ball carbon cage of fused pentagons and hexagons.",
    },
    "skin.mno4.name": {"zh": "高锰酸根", "en": "Permanganate MnO₄⁻"},
    "skin.mno4.desc": {
        "zh": "四面体 MnO₄⁻ 离子，深紫色是强氧化性的标志。",
        "en": "Tetrahedral MnO₄⁻ ion; its deep purple signals strong oxidation.",
    },
    # ---------------- 溶液调配
    "mix.title": {"zh": "溶液调配", "en": "Solution Lab"},
    "mix.subtitle": {
        "zh": "调配背景溶液：加入药剂、调整反光颗粒与星光，拖动玻璃棒搅拌",
        "en": (
            "Mix the background solution: add reagents, "
            "set particles and starlight, drag the glass rod"
        ),
    },
    "mix.reagents": {"zh": "药剂用量（0–5）", "en": "Reagent amount (0–5)"},
    "mix.particles": {"zh": "反光颗粒：{value}", "en": "Particles: {value}"},
    "mix.particles_label": {"zh": "反光颗粒密度", "en": "Particle density"},
    "mix.stars": {"zh": "星光强度：{value}", "en": "Star sparkle: {value}"},
    "mix.stars_label": {"zh": "星点与星芒密度", "en": "Stars & cross sparkle"},
    "mix.rod": {"zh": "玻璃棒搅拌", "en": "Glass rod stir"},
    "mix.rod_hint": {"zh": "按住鼠标拖动玻璃棒", "en": "Hold and drag the glass rod"},
    "mix.preview": {"zh": "当前配方", "en": "Current recipe"},
    "mix.save": {"zh": "保存并返回", "en": "Save & Back"},
    "mix.saved": {"zh": "已保存", "en": "Saved"},
    "mix.reset": {"zh": "重置", "en": "Reset"},
    "mix.back": {"zh": "返回", "en": "Back"},
    "mix.plus": {"zh": "+", "en": "+"},
    "mix.minus": {"zh": "−", "en": "−"},
    "mix.color_now": {"zh": "当前溶液色", "en": "Current color"},
    # ---------------- 药剂名称
    "reagent.cuso4.name": {"zh": "硫酸铜", "en": "Copper(II) sulfate"},
    "reagent.fecl3.name": {"zh": "氯化铁", "en": "Iron(III) chloride"},
    "reagent.kmno4.name": {"zh": "高锰酸钾", "en": "Potassium permanganate"},
    "reagent.k2cr2o7.name": {"zh": "重铬酸钾", "en": "Potassium dichromate"},
    "reagent.cocl2.name": {"zh": "氯化钴", "en": "Cobalt(II) chloride"},
    "reagent.pbi2.name": {"zh": "碘化铅", "en": "Lead(II) iodide"},
    "reagent.feso4.name": {"zh": "硫酸亚铁", "en": "Iron(II) sulfate"},
    "reagent.niso4.name": {"zh": "硫酸镍", "en": "Nickel(II) sulfate"},
    "reagent.k2cro4.name": {"zh": "铬酸钾", "en": "Potassium chromate"},
    "reagent.i2.name": {"zh": "碘单质", "en": "Iodine"},
    "reagent.br2.name": {"zh": "溴单质", "en": "Bromine"},
    "reagent.cucl2.name": {"zh": "氯化铜", "en": "Copper(II) chloride"},
    # ---------------- HUD
    "hud.score": {"zh": "得分 {score}", "en": "Score {score}"},
    "hud.best": {"zh": "最高 {score}", "en": "Best {score}"},
    "hud.length": {"zh": "长度 {length}", "en": "Length {length}"},
    "hud.temp": {"zh": "温度", "en": "Temp"},
    "hud.pressure": {"zh": "热应力", "en": "Stress"},
    "hud.catalyst": {"zh": "催化 {sec}s", "en": "Catalyst {sec}s"},
    "hud.shield": {"zh": "缓冲护盾", "en": "Buffer Shield"},
    "hud.consume": {"zh": "消耗中 {sec}s", "en": "Consuming {sec}s"},
    "hud.steric": {
        "zh": "位阻张力 {tension}/{max}",
        "en": "Steric strain {tension}/{max}",
    },
    "hud.protect": {"zh": "保护 {sec}s", "en": "Protected {sec}s"},
    # ---------------- 暂停 / 达标 / 结算
    "pause.title": {"zh": "已暂停", "en": "Paused"},
    "pause.resume": {"zh": "继续游戏（Space）", "en": "Resume (Space)"},
    "pause.restart": {"zh": "重新开始（R）", "en": "Restart (R)"},
    "pause.end": {"zh": "结束并结算（E）", "en": "End & Settle (E)"},
    "pause.menu": {
        "zh": "返回菜单（不保存最高分）",
        "en": "Back to Menu (best not saved)",
    },
    "win.title": {"zh": "碳链达标！", "en": "Stable Chain!"},
    "win.text": {
        "zh": "得分 {score} · 长度 {length}",
        "en": "Score {score} · Length {length}",
    },
    "win.continue": {"zh": "Enter 继续无尽模式", "en": "Enter: Continue Endless"},
    "win.settle": {"zh": "E 结束并结算", "en": "E: End & Settle"},
    "result.title": {"zh": "结算", "en": "Result"},
    "result.badge_win": {"zh": "已达标", "en": "GOAL CLEARED"},
    "result.badge_endless": {"zh": "无尽挑战", "en": "ENDLESS RUN"},
    "result.badge_lose": {"zh": "再接再厉", "en": "KEEP TRYING"},
    "result.reason_none": {"zh": "主动结束本局", "en": "Ended manually"},
    "result.score": {"zh": "得分", "en": "Score"},
    "result.best": {"zh": "最高分", "en": "Best"},
    "result.length": {"zh": "最终长度", "en": "Final length"},
    "result.new_record": {"zh": "新纪录！", "en": "New Record!"},
    "result.reason": {"zh": "结束原因：{reason}", "en": "Reason: {reason}"},
    "result.restart": {"zh": "R 重新开始", "en": "R: Restart"},
    "result.menu": {"zh": "Esc 返回菜单", "en": "Esc: Menu"},
    "reason.wall": {"zh": "撞上容器边界", "en": "Hit the container wall"},
    "reason.self": {"zh": "撞上自己的身体", "en": "Bit your own chain"},
    "reason.length": {"zh": "碳链过短，无法稳定存在", "en": "Chain became too short"},
    "reason.explosion": {"zh": "被爆炸吞噬", "en": "Caught in an explosion"},
    # ---------------- 事件飘字
    "ev.eat": {"zh": "+{score}", "en": "+{score}"},
    "ev.eat_mult": {"zh": "+{score} 催化×{mult}", "en": "+{score} cat×{mult}"},
    "ev.speed_up": {"zh": "加速！", "en": "Faster!"},
    "ev.truncate": {"zh": "一级截断！-{removed}", "en": "Cleaved! -{removed}"},
    "ev.truncate2": {"zh": "强氧化截断！-{removed}", "en": "Oxidized! -{removed}"},
    "ev.consume_start": {"zh": "消耗状态！快吃基团", "en": "Consuming! Eat now"},
    "ev.consume_end": {"zh": "消耗结束", "en": "Stable again"},
    "ev.shield_block": {"zh": "护盾抵挡！", "en": "Shield blocked!"},
    "ev.shield": {"zh": "缓冲护盾就绪", "en": "Buffer shield ready"},
    "ev.catalyst": {"zh": "催化加速！", "en": "Catalyst boost!"},
    "ev.steal": {"zh": "被抢走 {amount} 节", "en": "Stolen -{amount}"},
    "ev.node": {"zh": "降温减压！", "en": "Cooled & reset"},
    "ev.explode": {"zh": "氟氢爆炸！", "en": "HF Explosion!"},
    "ev.explode_hcl": {"zh": "氯化氢爆炸！", "en": "HCl Explosion!"},
    "ev.explode_hbr": {"zh": "溴化氢爆炸！", "en": "HBr Explosion!"},
    "ev.explode_hi": {"zh": "碘化氢爆炸！", "en": "HI Explosion!"},
    "ev.explode_alkali": {"zh": "碱金属爆燃！", "en": "Alkali deflagration!"},
    "ev.explode_ng": {"zh": "硝化甘油爆炸！", "en": "Nitroglycerin blast!"},
    "ev.explode_mn2o7": {"zh": "七氧化二锰爆炸！", "en": "Mn₂O₇ blast!"},
    "ev.gas_cl2": {"zh": "氯气逸出！", "en": "Chlorine gas!"},
    "ev.gas_smoke": {"zh": "白烟弥漫！", "en": "White smoke!"},
    "ev.gas_o2": {"zh": "氧气气泡！", "en": "Oxygen bubbles!"},
    "ev.fire": {"zh": "燃起来了！", "en": "Fire!"},
    "ev.flash": {"zh": "镁光刺眼！", "en": "Magnesium flash!"},
    "ev.burn": {"zh": "灼伤 -{amount}", "en": "Burned -{amount}"},
    "ev.cleave": {"zh": "夺取 {amount} 节！", "en": "Cleaved {amount} cells!"},
    "ev.opponent_hit": {"zh": "撞上离子蛇！", "en": "Hit an ion snake!"},
    "ev.consume_cl2": {"zh": "氯气中毒！快吃基团", "en": "Poisoned by Cl₂! Eat now"},
    "ev.steric": {"zh": "位阻张力 -{amount}", "en": "Steric strain -{amount}"},
    "ev.win": {"zh": "达标！", "en": "Goal!"},
    "ev.opponent_spawn": {"zh": "无机离子蛇出现！", "en": "Ion snake appeared!"},
    "ev.pressure_drain": {"zh": "热应力超限 -1", "en": "Stress overflow -1"},
    # ---------------- 基团 / 强基团
    "g.OH": {"zh": "羟基", "en": "Hydroxyl"},
    "g.CH3": {"zh": "甲基", "en": "Methyl"},
    "g.C2H5": {"zh": "乙基", "en": "Ethyl"},
    "g.C6H5": {"zh": "苯基", "en": "Phenyl"},
    "g.COLD": {"zh": "降温基", "en": "Coolant"},
    "g.HOT": {"zh": "升温基", "en": "Heater"},
    "g.CATALYST": {"zh": "催化剂", "en": "Catalyst"},
    "g.BUFFER": {"zh": "缓冲剂", "en": "Buffer"},
    "g.C3H7": {"zh": "丙基", "en": "Propyl"},
    "g.NH2": {"zh": "氨基", "en": "Amino"},
    "g.COOH": {"zh": "羧基", "en": "Carboxyl"},
    "g.SO3H": {"zh": "磺酸基", "en": "Sulfonic acid"},
    "g.NO2": {"zh": "硝基", "en": "Nitro"},
    "g.CHO": {"zh": "醛基", "en": "Aldehyde"},
    "g.CN": {"zh": "氰基", "en": "Cyano"},
    "g.SH": {"zh": "巯基", "en": "Thiol"},
    "g.C2H3": {"zh": "乙烯基", "en": "Vinyl"},
    "g.IPR": {"zh": "异丙基", "en": "Isopropyl"},
    "g.TBU": {"zh": "叔丁基", "en": "tert-Butyl"},
    "g.PO3H2": {"zh": "膦酸基", "en": "Phosphonic acid"},
    "g.F": {"zh": "氟", "en": "Fluorine"},
    "g.Cl": {"zh": "氯", "en": "Chlorine"},
    "g.H": {"zh": "氢", "en": "Hydrogen"},
    "g.Br": {"zh": "溴", "en": "Bromine"},
    "g.I": {"zh": "碘", "en": "Iodine"},
    "g.OX": {"zh": "强氧化剂", "en": "Oxidizer"},
    # ---------------- 游戏场景小提示
    "game.pause": {"zh": "暂停", "en": "Pause"},
    "game.consuming_label": {"zh": "消耗中", "en": "Consuming"},
    "game.shield_label": {"zh": "护盾", "en": "Shield"},
}


class Translator:
    """按当前语言取文本；缺失键回退为键名本身。"""

    def __init__(self, lang: str = "zh") -> None:
        self.lang = lang if lang in LANGS else "zh"

    def set_language(self, lang: str) -> str:
        self.lang = lang if lang in LANGS else "zh"
        return self.lang

    def toggle(self) -> str:
        self.lang = "en" if self.lang == "zh" else "zh"
        return self.lang

    def t(self, key: str, **kwargs: object) -> str:
        entry = TEXTS.get(key)
        if entry is None:
            text = key
        else:
            text = entry.get(self.lang) or entry.get("zh") or key
        if kwargs:
            try:
                return text.format(**kwargs)
            except (KeyError, IndexError, ValueError):
                return text
        return text

    def has(self, key: str) -> bool:
        return key in TEXTS
