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
    "menu.lab": {"zh": "实验室手册", "en": "Lab Manual"},
    "menu.language": {"zh": "语言：中文", "en": "Language: English"},
    "menu.sound_on": {"zh": "音效：开", "en": "Sound: On"},
    "menu.sound_off": {"zh": "音效：关", "en": "Sound: Off"},
    "menu.music_on": {"zh": "音乐：开", "en": "Music: On"},
    "menu.music_off": {"zh": "音乐：关", "en": "Music: Off"},
    "menu.music_volume": {"zh": "音乐音量 {percent}%", "en": "Music vol {percent}%"},
    "menu.quit": {"zh": "退出游戏", "en": "Quit"},
    "menu.highscore": {
        "zh": "达标最高 {goal} · 无尽最高 {endless}",
        "en": "Goal best {goal} · Endless best {endless}",
    },
    "menu.tagline": {
        "zh": "吃下基团、避开危险反应，夺取离子蛇尾段，让碳链达标稳定存在",
        "en": "Eat groups, dodge hazards, cleave ion snakes, grow a stable chain",
    },
    "menu.hint": {
        "zh": (
            "蛇头选择页可选模式、难度、操控与自定义 · B 音乐 · −/= 音乐音量 · "
            "L 语言 · M 静音"
        ),
        "en": (
            "Mode, difficulty, controls & custom tuning on Snake Head page · "
            "B Music · −/= Music vol · L Lang · M Mute"
        ),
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
    "skin.mode_label": {"zh": "模式", "en": "Mode"},
    "skin.mode_goal": {"zh": "达标模式", "en": "Goal mode"},
    "skin.mode_endless": {"zh": "无尽模式", "en": "Endless"},
    "skin.control_label": {"zh": "操作", "en": "Control"},
    "skin.control_arrows": {"zh": "方向键", "en": "Arrow keys"},
    "skin.control_wasd": {"zh": "WASD 键", "en": "WASD"},
    "skin.control_mouse": {"zh": "鼠标", "en": "Mouse"},
    "skin.difficulty_label": {"zh": "难度", "en": "Difficulty"},
    "skin.diff_easy": {"zh": "轻松", "en": "Easy"},
    "skin.diff_normal": {"zh": "标准", "en": "Normal"},
    "skin.diff_hard": {"zh": "挑战", "en": "Hard"},
    "skin.diff_custom": {"zh": "自定义", "en": "Custom"},
    "skin.diff_desc_custom": {
        "zh": "自定义：自由调节双方速度、对手数量/惯性/AI、危险品补给与爆炸幅度",
        "en": (
            "Custom: tune speeds, rival count/inertia/AI, hazards, supplies "
            "& blast scale"
        ),
    },
    "skin.diff_desc_easy": {
        "zh": "轻松：速度较慢 · 对手迟钝、不躲危险 · 危险品稀少温和",
        "en": "Easy: slower pace · careless rivals ignore danger · sparse mild hazards",
    },
    "skin.diff_desc_normal": {
        "zh": "标准：原版节奏 · 对手会避开眼前危险 · 标准危险分布",
        "en": (
            "Normal: classic pace · rivals sidestep obvious danger · "
            "standard hazards"
        ),
    },
    "skin.diff_desc_hard": {
        "zh": "挑战：速度更快 · 对手两步前瞻并远离你 · 危险品密集高危",
        "en": (
            "Hard: faster pace · rivals look ahead and keep distance · "
            "dense harsh hazards"
        ),
    },
    # ---------------- 自定义难度面板
    "custom.title": {"zh": "自定义难度", "en": "Custom Difficulty"},
    "custom.subtitle": {
        "zh": "调节开局参数（仅自定义难度生效）",
        "en": "Tune starting parameters (Custom difficulty only)",
    },
    "custom.done": {"zh": "完成", "en": "Done"},
    "custom.reset": {"zh": "重置默认", "en": "Reset Defaults"},
    "custom.hint": {
        "zh": "点击 ± 调节数值 · Esc / Enter 关闭面板",
        "en": "Click ± to adjust · Esc / Enter to close",
    },
    "custom.player_speed": {
        "zh": "我方初速（格/秒）",
        "en": "Your speed (cells/s)",
    },
    "custom.opponent_interval": {
        "zh": "对手移速（秒/步）",
        "en": "Rival speed (s/step)",
    },
    "custom.opponent_count": {"zh": "对手数量", "en": "Rival snakes"},
    "custom.opponent_inertia": {
        "zh": "对手转向惯性（步）",
        "en": "Rival turn inertia (steps)",
    },
    "custom.opponent_ai": {"zh": "对手智能等级", "en": "Rival AI level"},
    "custom.blast_scale": {"zh": "爆炸幅度（倍率）", "en": "Blast scale (×)"},
    "custom.hazard_max": {"zh": "危险品上限", "en": "Hazard limit"},
    "custom.hazard_initial": {"zh": "开局危险品数量", "en": "Starting hazards"},
    "custom.pair_max": {"zh": "成对反应上限", "en": "Reaction pair limit"},
    "custom.pair_initial": {
        "zh": "开局成对反应数量",
        "en": "Starting pairs",
    },
    "custom.food_target": {"zh": "食物补给数量", "en": "Food supply"},
    "custom.strong_target": {
        "zh": "强基团补给数量",
        "en": "Strong-group supply",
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
    "hud.best_goal": {"zh": "达标最高 {score}", "en": "Goal best {score}"},
    "hud.best_endless": {"zh": "无尽最高 {score}", "en": "Endless best {score}"},
    "hud.length": {"zh": "长度 {length}", "en": "Length {length}"},
    "hud.temp": {"zh": "温度", "en": "Temp"},
    "hud.pressure": {"zh": "热应力", "en": "Stress"},
    "hud.toxicity": {"zh": "毒性", "en": "Toxicity"},
    "hud.poison_mild": {"zh": "轻度中毒", "en": "Mild poison"},
    "hud.poison_severe": {"zh": "重度中毒", "en": "Severe poison"},
    "hud.flammable": {"zh": "易燃 {sec}s", "en": "Flammable {sec}s"},
    "hud.burning": {"zh": "燃烧 {sec}s", "en": "Burning {sec}s"},
    "hud.fuse": {"zh": "不稳定引信 {sec}s", "en": "Unstable fuse {sec}s"},
    "hud.crystallizing": {"zh": "析晶中", "en": "Crystallizing"},
    "hud.catalyst": {"zh": "催化 {sec}s", "en": "Catalyst {sec}s"},
    "hud.shield": {"zh": "缓冲护盾", "en": "Buffer Shield"},
    "hud.consume": {"zh": "消耗中 {sec}s", "en": "Consuming {sec}s"},
    "hud.steric": {
        "zh": "位阻张力 {tension}/{max}",
        "en": "Steric strain {tension}/{max}",
    },
    "hud.protect": {"zh": "保护 {sec}s", "en": "Protected {sec}s"},
    "hud.impurity": {"zh": "杂质阻碍", "en": "Impurity slow"},
    # ---------------- 暂停 / 达标 / 结算
    "pause.title": {"zh": "已暂停", "en": "Paused"},
    "pause.resume": {"zh": "继续游戏（Space）", "en": "Resume (Space)"},
    "pause.restart": {"zh": "重新开始（R）", "en": "Restart (R)"},
    "pause.end": {"zh": "结束并结算（E）", "en": "End & Settle (E)"},
    "pause.menu": {
        "zh": "返回菜单（不保存最高分）",
        "en": "Back to Menu (best not saved)",
    },
    "pause.mode_goal": {"zh": "模式：达标模式", "en": "Mode: Goal"},
    "pause.mode_endless": {"zh": "模式：无尽模式", "en": "Mode: Endless"},
    "pause.diff_easy": {"zh": "难度：轻松", "en": "Difficulty: Easy"},
    "pause.diff_normal": {"zh": "难度：标准", "en": "Difficulty: Normal"},
    "pause.diff_hard": {"zh": "难度：挑战", "en": "Difficulty: Hard"},
    "pause.diff_custom": {"zh": "难度：自定义", "en": "Difficulty: Custom"},
    "pause.control_arrows": {"zh": "操作：方向键", "en": "Control: Arrow keys"},
    "pause.control_wasd": {"zh": "操作：WASD 键", "en": "Control: WASD"},
    "pause.control_mouse": {
        "zh": "操作：鼠标（移动鼠标控制方向）",
        "en": "Control: Mouse (move mouse to steer)",
    },
    "win.title": {"zh": "碳链达标！", "en": "Stable Chain!"},
    "win.text": {
        "zh": "得分 {score} · 长度 {length}",
        "en": "Score {score} · Length {length}",
    },
    "win.sub": {
        "zh": "碳链稳定存在，即将进入结算…",
        "en": "Stable chain! Settling…",
    },
    "result.title": {"zh": "结算", "en": "Result"},
    "result.badge_win": {"zh": "已达标", "en": "GOAL CLEARED"},
    "result.badge_endless": {"zh": "无尽挑战", "en": "ENDLESS RUN"},
    "result.badge_lose": {"zh": "再接再厉", "en": "KEEP TRYING"},
    "result.reason_none": {"zh": "主动结束本局", "en": "Ended manually"},
    "result.reason_goal": {
        "zh": "碳链达标，稳定存在",
        "en": "Goal cleared — the chain is stable",
    },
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
    "reason.poison": {"zh": "中毒过深", "en": "Overwhelmed by toxicity"},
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
    "ev.explode_he": {"zh": "高能结合爆炸！", "en": "High-energy blast!"},
    "ev.explode_volatile": {"zh": "易爆离子爆炸！", "en": "Volatile drop burst!"},
    "ev.explode_peroxide": {"zh": "过氧基爆炸！", "en": "Peroxide blast!"},
    "ev.explode_azide": {"zh": "叠氮基爆炸！", "en": "Azide blast!"},
    "ev.explode_fuel": {"zh": "燃气爆燃！", "en": "Fuel gas blast!"},
    "ev.gas_cl2": {"zh": "氯气逸出！", "en": "Chlorine gas!"},
    "ev.gas_smoke": {"zh": "白烟弥漫！", "en": "White smoke!"},
    "ev.gas_o2": {"zh": "氧气气泡！", "en": "Oxygen bubbles!"},
    "ev.gas_co2": {"zh": "CO₂ 冷雾！", "en": "CO₂ cold fog!"},
    "ev.gas_fuel": {"zh": "燃气泄漏！", "en": "Fuel gas leak!"},
    "ev.gas_br2": {"zh": "溴蒸气扩散！", "en": "Bromine vapor!"},
    "ev.gas_so2": {"zh": "二氧化硫逸出！", "en": "SO₂ gas!"},
    "ev.gas_h2s": {"zh": "硫化氢逸出！", "en": "H₂S gas!"},
    "ev.gas_co": {"zh": "一氧化碳逸出！", "en": "CO gas!"},
    "ev.fire": {"zh": "燃起来了！", "en": "Fire!"},
    "ev.flash": {"zh": "镁光刺眼！", "en": "Magnesium flash!"},
    "ev.burn": {"zh": "灼伤 -{amount}", "en": "Burned -{amount}"},
    "ev.cleave": {"zh": "夺取 {amount} 节！", "en": "Cleaved {amount} cells!"},
    "ev.opponent_hit": {"zh": "撞上离子蛇！", "en": "Hit an ion snake!"},
    "ev.shatter": {
        "zh": "离子蛇解体！掉落 {count} 个离子",
        "en": "Ion snake shattered! {count} drops",
    },
    "ev.shatter_volatile": {
        "zh": "其中 {count} 个易爆！",
        "en": "{count} volatile!",
    },
    "ev.eat_drop": {"zh": "吸收 {ion} +{score}", "en": "Absorbed {ion} +{score}"},
    "ev.impurity": {"zh": "杂质生成！", "en": "Impurities formed!"},
    "ev.impurity_slow": {"zh": "杂质阻碍！减速", "en": "Impurity slows you!"},
    "ev.catalyst_blocked": {
        "zh": "催化被杂质终止！",
        "en": "Catalyst spoiled!",
    },
    "ev.consume_cl2": {"zh": "氯气中毒！快吃基团", "en": "Poisoned by Cl₂! Eat now"},
    "ev.steric": {"zh": "位阻张力 -{amount}", "en": "Steric strain -{amount}"},
    "ev.win": {"zh": "达标！", "en": "Goal!"},
    "ev.milestone": {"zh": "里程碑达成！", "en": "Milestone reached!"},
    "toast.milestone": {
        "zh": "达标里程碑达成！得分 {score} · 长度 {length} · 无尽模式继续",
        "en": "Goal milestone! Score {score} · Length {length} · Endless continues",
    },
    "ev.opponent_spawn": {"zh": "无机离子蛇出现！", "en": "Ion snake appeared!"},
    "ev.pressure_drain": {"zh": "热应力超限 -1", "en": "Stress overflow -1"},
    # ---------------- 第三批：组合反应 / 中毒 / 引信 / 燃烧 / 相变
    "combo.kcl": {
        "zh": "K + Cl → KCl 食盐晶体！+{score}",
        "en": "K + Cl → KCl table salt! +{score}",
    },
    "combo.nacl": {
        "zh": "Na + Cl → NaCl 食盐！+{score}",
        "en": "Na + Cl → NaCl salt! +{score}",
    },
    "combo.neutralize": {
        "zh": "酸碱中和成盐 +{score}",
        "en": "Acid–base neutralization +{score}",
    },
    "combo.methanol": {
        "zh": "CH₃ + OH → 甲醇（有毒）+{score}",
        "en": "CH₃ + OH → Methanol (toxic) +{score}",
    },
    "combo.ethanol": {
        "zh": "C₂H₅ + OH → 乙醇（易燃）+{score}",
        "en": "C₂H₅ + OH → Ethanol (flammable) +{score}",
    },
    "combo.nitrobenzene": {
        "zh": "C₆H₅ + NO₂ → 硝基苯 +{score}",
        "en": "C₆H₅ + NO₂ → Nitrobenzene +{score}",
    },
    "combo.redox": {
        "zh": "氧化还原褪色 +{score}",
        "en": "Redox decolorized +{score}",
    },
    "ev.bitter_almond": {"zh": "苦杏仁味……", "en": "Bitter almond scent..."},
    "ev.boil": {"zh": "暴沸！蒸汽灼伤 -{amount}", "en": "Bumping! Scalded -{amount}"},
    "ev.redox": {"zh": "MnO₄⁻ 褪色！", "en": "MnO₄⁻ decolorized!"},
    "ev.poison_mild": {"zh": "轻度中毒！减速", "en": "Mild poisoning! Slowed"},
    "ev.poison_severe": {"zh": "重度中毒！", "en": "Severe poisoning!"},
    "ev.poison_tick": {"zh": "中毒 -{amount} 节", "en": "Poison -{amount}"},
    "ev.fuse_start": {
        "zh": "{name}引信启动 {sec}s！",
        "en": "{name} fuse lit {sec}s!",
    },
    "ev.fuse_disarm": {"zh": "引信已拆除！", "en": "Fuse disarmed!"},
    "ev.chain": {"zh": "连锁引爆 +{score}", "en": "Chain blast +{score}"},
    "ev.ignite": {"zh": "引燃！", "en": "Ignited!"},
    "ev.extinguish": {"zh": "火焰熄灭", "en": "Fire out"},
    "ev.sublimate": {"zh": "干冰升华！", "en": "Dry ice sublimates!"},
    "ev.pool": {"zh": "液溴泄漏！", "en": "Bromine spill!"},
    "ev.corrode": {"zh": "液溴腐蚀 -{amount}", "en": "Bromine corrodes -{amount}"},
    "ev.crystal": {"zh": "盐晶析出！", "en": "Salt crystal formed!"},
    "ev.dissolve": {"zh": "晶体回溶 ×{count}", "en": "Crystals redissolved ×{count}"},
    "ev.eat_crystal": {"zh": "盐晶 +{score}", "en": "Salt crystal +{score}"},
    "crystal.label": {"zh": "盐晶", "en": "Salt"},
    "fuse.peroxide": {"zh": "过氧基", "en": "Peroxy"},
    "fuse.azide": {"zh": "叠氮基", "en": "Azido"},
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
    "g.PEROX": {"zh": "过氧基", "en": "Peroxy"},
    "g.AZIDO": {"zh": "叠氮基", "en": "Azido"},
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
    # ---------------- 第四批：惰性气体 / 活性离子 / 等阶 / 护盾 / 成就
    "g.N2": {"zh": "氮气", "en": "Nitrogen"},
    "g.AR": {"zh": "氩气", "en": "Argon"},
    "g.ClO": {"zh": "次氯酸根", "en": "Hypochlorite"},
    "g.S2O8": {"zh": "过硫酸根", "en": "Persulfate"},
    "g.Na": {"zh": "钠", "en": "Sodium"},
    "g.K": {"zh": "钾", "en": "Potassium"},
    "g.Mg": {"zh": "镁", "en": "Magnesium"},
    "hud.level": {"zh": "Lv.{level} {title}", "en": "Level {level} · {title}"},
    "hud.stage": {"zh": "无尽 · 第 {stage} 阶", "en": "Endless · Stage {stage}"},
    "hud.redox_shield": {
        "zh": "氧化护盾 · {label} 级 {sec}s",
        "en": "Ox Shield · {label} rank {sec}s",
    },
    "hud.redox_shield_red": {
        "zh": "还原护盾 · {label} 级 {sec}s",
        "en": "Red Shield · {label} rank {sec}s",
    },
    "hud.carbon_chain": {"zh": "碳链 C{carbons}", "en": "Chain C{carbons}"},
    "hud.inert": {
        "zh": "惰性稀释 总压↑ 分压↓",
        "en": "Inert dilution: total↑ partial↓",
    },
    "level.lv1": {"zh": "碳链新手", "en": "Chain Novice"},
    "level.lv2": {"zh": "配平学徒", "en": "Balancer Apprentice"},
    "level.lv3": {"zh": "合成技师", "en": "Synthesis Technician"},
    "level.lv4": {"zh": "反应工程师", "en": "Reaction Engineer"},
    "level.lv5": {"zh": "总工程师", "en": "Chief Engineer"},
    "eq_quality.basic": {"zh": "基础", "en": "Basic"},
    "eq_quality.advanced": {"zh": "进阶", "en": "Advanced"},
    "eq_quality.precise": {"zh": "精准", "en": "Precise"},
    "ev.swallow": {
        "zh": "吞噬 {ion}！+{score} 增长",
        "en": "Swallowed {ion}! +{score} & grow",
    },
    "ev.redox_shield_start": {
        "zh": "氧化还原护盾就绪：{label}",
        "en": "Redox shield ready: {label}",
    },
    "ev.redox_shield_end": {
        "zh": "氧化还原护盾消散",
        "en": "Redox shield faded",
    },
    "ev.redox_backlash": {
        "zh": "氧化还原反噬！-{loss} · 毒性+{toxicity}",
        "en": "Redox backlash! -{loss} · toxicity +{toxicity}",
    },
    "ev.stage_up": {
        "zh": "活性提升！无尽第 {stage} 阶",
        "en": "Activity up! Endless stage {stage}",
    },
    "ev.level_up": {
        "zh": "晋升 Lv.{level} · {title}",
        "en": "Promoted Lv.{level} · {title}",
    },
    "ev.assembly": {
        "zh": "{text} +{score}（学分+{credits}）",
        "en": "{text} +{score} (credits +{credits})",
    },
    "ev.assembly_chain": {
        "zh": "稳定碳链 C{carbons}（稳定度 {stability}%）",
        "en": "Stable chain C{carbons} (stability {stability}%)",
    },
    "ev.inert": {
        "zh": "惰性稀释！气云缩小 ×{diluted}",
        "en": "Inert dilution! {diluted} clouds shrunk",
    },
    "ev.achievement": {
        "zh": "成就达成：{title}",
        "en": "Achievement: {title}",
    },
    "toast.achievement": {
        "zh": "成就达成 · {title}",
        "en": "Achievement unlocked · {title}",
    },
    "reason.redox": {
        "zh": "被氧化还原反噬击穿",
        "en": "Overwhelmed by redox backlash",
    },
    "result.level": {"zh": "最终等阶", "en": "Final level"},
    "result.credits": {"zh": "学分", "en": "Credits"},
    "result.achievements": {"zh": "新解锁成就", "en": "New achievements"},
    "result.equations": {"zh": "完成方程式", "en": "Equations"},
    # ---------------- 实验室手册
    "lab.title": {"zh": "实验室手册", "en": "Lab Manual"},
    "lab.tab_achievements": {"zh": "成就", "en": "Achievements"},
    "lab.tab_equations": {"zh": "方程式图鉴", "en": "Equation Codex"},
    "lab.back": {"zh": "返回", "en": "Back"},
    "lab.hint": {
        "zh": "Tab / ← → 切换页签 · Esc 返回 · 点击页签切换",
        "en": "Tab / ← → switch tabs · Esc back · Click tabs",
    },
    "lab.locked": {"zh": "未解锁", "en": "Locked"},
    "lab.unlocked": {"zh": "已解锁", "en": "Unlocked"},
    "lab.progress": {"zh": "进度 {value}/{target}", "en": "Progress {value}/{target}"},
    "lab.credits": {"zh": "累计学分 {credits}", "en": "Total credits {credits}"},
    "lab.ach_count": {
        "zh": "已解锁成就 {unlocked}/{total}",
        "en": "Achievements {unlocked}/{total}",
    },
    "lab.eq_count": {
        "zh": "已发现方程式 {found}/{total}",
        "en": "Equations found {found}/{total}",
    },
    "lab.codex_times": {"zh": "完成 {count} 次", "en": "Completed ×{count}"},
    "lab.discovered": {"zh": "已发现", "en": "Discovered"},
    "lab.undiscovered": {"zh": "未发现", "en": "Undiscovered"},
    "lab.unknown_eq": {"zh": "？？？", "en": "???"},
    "lab.cat_run": {"zh": "单局", "en": "Run"},
    "lab.cat_source": {"zh": "来源", "en": "Source"},
    "lab.cat_event": {"zh": "事件", "en": "Event"},
    "lab.cat_cumulative": {"zh": "累计", "en": "Cumulative"},
    "lab.eq_score": {"zh": "反应得分 {score}", "en": "Reaction score {score}"},
    "lab.eq_credit": {"zh": "学分 +{credits}", "en": "Credits +{credits}"},
    # ---------------- 27 项成就
    "ach.score_10.title": {"zh": "初露锋芒", "en": "First Spark"},
    "ach.score_10.desc": {
        "zh": "单局得分达到 10",
        "en": "Score 10 in a single run",
    },
    "ach.score_30.title": {"zh": "渐入佳境", "en": "Gaining Steam"},
    "ach.score_30.desc": {
        "zh": "单局得分达到 30",
        "en": "Score 30 in a single run",
    },
    "ach.length_12.title": {"zh": "长链初成", "en": "Growing Chain"},
    "ach.length_12.desc": {
        "zh": "单局碳链长度达到 12",
        "en": "Reach length 12 in a run",
    },
    "ach.length_20.title": {"zh": "长链大师", "en": "Chain Master"},
    "ach.length_20.desc": {
        "zh": "单局碳链长度达到 20",
        "en": "Reach length 20 in a run",
    },
    "ach.carbon_c4.title": {"zh": "稳定 C₄", "en": "Stable C₄"},
    "ach.carbon_c4.desc": {
        "zh": "自组装出稳定度≥60% 的 C4 碳链",
        "en": "Assemble a C4 chain with stability ≥60%",
    },
    "ach.carbon_c6.title": {"zh": "稳定 C₆", "en": "Stable C₆"},
    "ach.carbon_c6.desc": {
        "zh": "自组装出稳定度≥60% 的 C6 碳链",
        "en": "Assemble a C6 chain with stability ≥60%",
    },
    "ach.carbon_c8.title": {"zh": "稳定 C₈", "en": "Stable C₈"},
    "ach.carbon_c8.desc": {
        "zh": "自组装出稳定度≥60% 的 C8 碳链",
        "en": "Assemble a C8 chain with stability ≥60%",
    },
    "ach.chemist_lv3.title": {"zh": "合成技师", "en": "Synthesis Technician"},
    "ach.chemist_lv3.desc": {
        "zh": "单局晋升到 Lv.3 合成技师",
        "en": "Reach Lv.3 Synthesis Technician in a run",
    },
    "ach.chemist_lv5.title": {"zh": "总工程师", "en": "Chief Engineer"},
    "ach.chemist_lv5.desc": {
        "zh": "单局晋升到最高等阶 Lv.5 总工程师",
        "en": "Reach the top tier Lv.5 in a run",
    },
    "ach.endless_stage_4.title": {"zh": "活性第四阶", "en": "Stage Four"},
    "ach.endless_stage_4.desc": {
        "zh": "无尽模式达到第 4 阶",
        "en": "Reach endless stage 4",
    },
    "ach.endless_stage_6.title": {"zh": "活性之巅", "en": "Peak Activity"},
    "ach.endless_stage_6.desc": {
        "zh": "无尽模式达到第 6 阶",
        "en": "Reach endless stage 6",
    },
    "ach.equation_5.title": {"zh": "配平能手", "en": "Balancer"},
    "ach.equation_5.desc": {
        "zh": "单局完成 5 个方程式",
        "en": "Complete 5 equations in a run",
    },
    "ach.equation_advanced_2.title": {"zh": "高阶配方", "en": "Advanced Recipes"},
    "ach.equation_advanced_2.desc": {
        "zh": "单局完成 2 个进阶或精准方程式",
        "en": "Complete 2 advanced or precise equations in a run",
    },
    "ach.drop_10.title": {"zh": "离子收集者", "en": "Ion Collector"},
    "ach.drop_10.desc": {
        "zh": "单局吃掉 10 个掉落离子",
        "en": "Eat 10 ion drops in a run",
    },
    "ach.crystal_5.title": {"zh": "结晶学家", "en": "Crystallographer"},
    "ach.crystal_5.desc": {
        "zh": "单局吃掉 5 枚盐晶",
        "en": "Eat 5 salt crystals in a run",
    },
    "ach.strong_3.title": {"zh": "强基团猎手", "en": "Strong-Group Hunter"},
    "ach.strong_3.desc": {
        "zh": "单局吃下 3 个强基团",
        "en": "Eat 3 strong groups in a run",
    },
    "ach.inert_5.title": {"zh": "惰性守护", "en": "Inert Guardian"},
    "ach.inert_5.desc": {
        "zh": "单局吃下 5 个惰性气体",
        "en": "Eat 5 inert gases in a run",
    },
    "ach.poison_comeback.title": {"zh": "解毒回春", "en": "Detox Comeback"},
    "ach.poison_comeback.desc": {
        "zh": "从中毒状态恢复到无毒",
        "en": "Recover from poisoning back to zero toxicity",
    },
    "ach.disarm_fuse.title": {"zh": "拆弹专家", "en": "Bomb Disposal"},
    "ach.disarm_fuse.desc": {
        "zh": "拆除一次随身引信",
        "en": "Disarm a carried fuse once",
    },
    "ach.redox_swallow.title": {"zh": "以强吞弱", "en": "Devour the Weaker"},
    "ach.redox_swallow.desc": {
        "zh": "用氧化还原护盾吞噬一次低活性离子",
        "en": "Swallow a lower-activity ion with the redox shield",
    },
    "ach.self_assembly.title": {"zh": "自组装", "en": "Self-Assembly"},
    "ach.self_assembly.desc": {
        "zh": "触发一次游离粒子方程式自组装",
        "en": "Trigger one free-particle equation assembly",
    },
    "ach.cum_runs_5.title": {"zh": "常驻实验室", "en": "Lab Regular"},
    "ach.cum_runs_5.desc": {
        "zh": "累计完成 5 局游戏",
        "en": "Finish 5 runs in total",
    },
    "ach.cum_food_100.title": {"zh": "百食不厌", "en": "Century Eater"},
    "ach.cum_food_100.desc": {
        "zh": "累计吃下 100 个粒子或基团",
        "en": "Eat 100 particles or groups in total",
    },
    "ach.cum_equations_20.title": {"zh": "化学百科", "en": "Chemistry Encyclopedia"},
    "ach.cum_equations_20.desc": {
        "zh": "累计完成 20 个方程式",
        "en": "Complete 20 equations in total",
    },
    "ach.cum_score_100.title": {"zh": "百分化学家", "en": "Centenary Chemist"},
    "ach.cum_score_100.desc": {
        "zh": "单局最高分达到 100",
        "en": "Reach a best score of 100",
    },
    "ach.cum_carbon_c6.title": {"zh": "稳定链收藏家", "en": "Stable Chain Collector"},
    "ach.cum_carbon_c6.desc": {
        "zh": "累计组装出稳定 C6 碳链",
        "en": "Assemble a stable C6 chain (cumulative)",
    },
    "ach.cum_credits_30.title": {"zh": "学分富翁", "en": "Credit Tycoon"},
    "ach.cum_credits_30.desc": {
        "zh": "累计获得 30 学分",
        "en": "Earn 30 credits in total",
    },
    # ---------------- 第五批：三态环境 / 微粒 / 三扉门 / 升级 / 音频控制
    "hud.medium_solid": {"zh": "固相 · 障碍 {count}", "en": "Solid · Blocks {count}"},
    "hud.medium_liquid": {"zh": "液相 · 微粒", "en": "Liquid · Particles"},
    "hud.medium_gas": {"zh": "气相 · 迷雾", "en": "Gas · Fog"},
    "ev.medium_to_solid": {"zh": "环境：固相", "en": "Medium: Solid"},
    "ev.medium_to_liquid": {
        "zh": "进入液相！障碍溶解",
        "en": "Liquid phase! Blocks dissolve",
    },
    "ev.medium_to_gas": {"zh": "进入气相！迷雾笼罩", "en": "Gas phase! Fog rolls in"},
    "ev.obstacle_hit": {"zh": "撞上固相障碍！", "en": "Hit a solid block!"},
    "ev.obstacle_dissolve": {
        "zh": "障碍溶解 ×{count}",
        "en": "Blocks dissolved ×{count}",
    },
    "ev.eat_particle": {"zh": "微粒 +{score}", "en": "Particle +{score}"},
    "ev.opponent_eat_particle": {
        "zh": "敌方蛇吞噬微粒",
        "en": "Rival swallowed a particle",
    },
    "ev.micro_detonate": {"zh": "敌方微粒爆炸！", "en": "Rival particle burst!"},
    "ev.opponent_split": {
        "zh": "敌方蛇分裂 ×{count}！",
        "en": "Rival split ×{count}!",
    },
    "ev.opponent_regrow": {
        "zh": "敌方蛇再生（余 {remaining}）",
        "en": "Rival regrowing ({remaining} left)",
    },
    "ev.gate_correct": {
        "zh": "答对！+{grow} 节 +{score} 分",
        "en": "Correct! +{grow} cells +{score} pts",
    },
    "ev.gate_wrong": {"zh": "答错！{penalty}", "en": "Wrong! {penalty}"},
    "ev.gate_penalty_hazard": {"zh": "危险品 +1", "en": "Hazard +1"},
    "ev.gate_penalty_opponent": {"zh": "对手蛇 +1", "en": "Rival +1"},
    "ev.gate_penalty_none": {"zh": "无追加惩罚", "en": "No extra penalty"},
    "ev.gate_destroyed": {"zh": "门墙崩解", "en": "Gate wall shattered"},
    "ev.gate_skip": {"zh": "跳过答题：链长 −1", "en": "Skipped: length −1"},
    "ev.gate_timeout": {"zh": "超时未答：链长 −1", "en": "Time up: length −1"},
    "ion.VOL": {"zh": "微粒", "en": "Micro"},
    "quiz.eq_prompt": {"zh": "{lhs} → ？", "en": "{lhs} → ?"},
    "quiz.hint": {
        "zh": (
            "按 1/2/3 或点击选项作答 · 答对成长加分，答错受罚 · "
            "按 S 或点击按钮跳过（链长 −1）"
        ),
        "en": (
            "Press 1/2/3 or click an option · right grows, wrong penalizes · "
            "S or button: skip (−1 length)"
        ),
    },
    "quiz.time_left": {"zh": "剩余 {seconds} 秒", "en": "{seconds}s left"},
    "quiz.skip": {"zh": "跳过（链长 −1） [S]", "en": "Skip (−1 length) [S]"},
    "quiz.p1.q": {
        "zh": "能使澄清石灰水变浑浊的气体是？",
        "en": "Which gas turns clear limewater cloudy?",
    },
    "quiz.p1.a": {"zh": "氧气 O₂", "en": "Oxygen O₂"},
    "quiz.p1.b": {"zh": "二氧化碳 CO₂", "en": "Carbon dioxide CO₂"},
    "quiz.p1.c": {"zh": "氢气 H₂", "en": "Hydrogen H₂"},
    "quiz.p2.q": {
        "zh": "氢氧化钠的化学式是？",
        "en": "What is the formula of sodium hydroxide?",
    },
    "quiz.p2.a": {"zh": "NaOH（烧碱）", "en": "NaOH (caustic soda)"},
    "quiz.p2.b": {"zh": "Na₂CO₃（纯碱）", "en": "Na₂CO₃ (soda ash)"},
    "quiz.p2.c": {"zh": "NaCl（食盐）", "en": "NaCl (table salt)"},
    "quiz.p3.q": {
        "zh": "铁生锈属于哪种反应？",
        "en": "Iron rusting belongs to which reaction type?",
    },
    "quiz.p3.a": {"zh": "中和反应", "en": "Neutralization"},
    "quiz.p3.b": {"zh": "氧化还原反应", "en": "Redox reaction"},
    "quiz.p3.c": {"zh": "复分解反应", "en": "Metathesis"},
    "quiz.p4.q": {
        "zh": "电解水时，与电源负极相连的电极产生？",
        "en": "In water electrolysis, which gas forms at the negative electrode?",
    },
    "quiz.p4.a": {"zh": "氢气 H₂", "en": "Hydrogen H₂"},
    "quiz.p4.b": {"zh": "氧气 O₂", "en": "Oxygen O₂"},
    "quiz.p4.c": {"zh": "氯气 Cl₂", "en": "Chlorine Cl₂"},
    "quiz.p5.q": {
        "zh": "下列物质中属于有机物的是？",
        "en": "Which of these is an organic compound?",
    },
    "quiz.p5.a": {"zh": "二氧化碳 CO₂", "en": "Carbon dioxide CO₂"},
    "quiz.p5.b": {"zh": "碳酸钙 CaCO₃", "en": "Calcium carbonate CaCO₃"},
    "quiz.p5.c": {"zh": "甲烷 CH₄", "en": "Methane CH₄"},
    "quiz.p6.q": {
        "zh": "纯碱的主要成分是？",
        "en": "What is the main component of soda ash?",
    },
    "quiz.p6.a": {"zh": "NaOH（烧碱）", "en": "NaOH (caustic soda)"},
    "quiz.p6.b": {"zh": "Na₂CO₃（碳酸钠）", "en": "Na₂CO₃ (sodium carbonate)"},
    "quiz.p6.c": {"zh": "NaHCO₃（小苏打）", "en": "NaHCO₃ (baking soda)"},
    "quiz.p7.q": {
        "zh": "工业炼铁时用什么还原铁矿石？",
        "en": "In iron smelting, what reduces the iron ore?",
    },
    "quiz.p7.a": {"zh": "氧气", "en": "Oxygen"},
    "quiz.p7.b": {"zh": "一氧化碳", "en": "Carbon monoxide"},
    "quiz.p7.c": {"zh": "氮气", "en": "Nitrogen"},
    "quiz.p8.q": {
        "zh": "下列物质中能用来干燥氧气的是？",
        "en": "Which substance can be used to dry oxygen gas?",
    },
    "quiz.p8.a": {"zh": "浓硫酸", "en": "Concentrated sulfuric acid"},
    "quiz.p8.b": {"zh": "稀硫酸", "en": "Dilute sulfuric acid"},
    "quiz.p8.c": {"zh": "澄清石灰水", "en": "Clear limewater"},
    "quiz.p9.q": {
        "zh": "下列金属中活动性比铁强的是？",
        "en": "Which metal is more reactive than iron?",
    },
    "quiz.p9.a": {"zh": "铜", "en": "Copper"},
    "quiz.p9.b": {"zh": "锌", "en": "Zinc"},
    "quiz.p9.c": {"zh": "银", "en": "Silver"},
    "quiz.p10.q": {
        "zh": "酸溶液中都含有的离子是？",
        "en": "Which ion is present in every acid solution?",
    },
    "quiz.p10.a": {"zh": "OH⁻（氢氧根）", "en": "OH⁻ (hydroxide)"},
    "quiz.p10.b": {"zh": "H⁺（氢离子）", "en": "H⁺ (hydrogen ion)"},
    "quiz.p10.c": {"zh": "Cl⁻（氯离子）", "en": "Cl⁻ (chloride)"},
    "quiz.p11.q": {
        "zh": "检验氨气常用的方法是？",
        "en": "How is ammonia gas commonly tested?",
    },
    "quiz.p11.a": {"zh": "湿润红色石蕊试纸变蓝", "en": "Moist red litmus turns blue"},
    "quiz.p11.b": {"zh": "带火星木条复燃", "en": "Glowing splint relights"},
    "quiz.p11.c": {"zh": "澄清石灰水变浑浊", "en": "Limewater turns cloudy"},
    "quiz.p12.q": {
        "zh": "天然气的主要成分是？",
        "en": "What is the main component of natural gas?",
    },
    "quiz.p12.a": {"zh": "一氧化碳 CO", "en": "Carbon monoxide CO"},
    "quiz.p12.b": {"zh": "甲烷 CH₄", "en": "Methane CH₄"},
    "quiz.p12.c": {"zh": "乙醇 C₂H₅OH", "en": "Ethanol C₂H₅OH"},
    "quiz.p13.q": {
        "zh": "铁钉放入硫酸铜溶液中的现象是？",
        "en": "An iron nail placed in copper sulfate solution shows?",
    },
    "quiz.p13.a": {
        "zh": "析出红色铜，溶液变浅绿",
        "en": "Red copper deposits, solution turns pale green",
    },
    "quiz.p13.b": {"zh": "产生大量气泡", "en": "Lots of bubbles form"},
    "quiz.p13.c": {"zh": "无明显现象", "en": "No visible change"},
    "quiz.p14.q": {
        "zh": "铁丝在氧气中剧烈燃烧的现象是？",
        "en": "Iron wire burning fiercely in oxygen produces?",
    },
    "quiz.p14.a": {"zh": "淡蓝色火焰", "en": "Pale blue flame"},
    "quiz.p14.b": {"zh": "大量白烟", "en": "Dense white smoke"},
    "quiz.p14.c": {
        "zh": "火星四射，生成黑色固体",
        "en": "Sparks fly, a black solid forms",
    },
    "upgrade.title": {"zh": "选择升级", "en": "Choose an Upgrade"},
    "upgrade.grow.title": {"zh": "增殖链节", "en": "Grow Chain"},
    "upgrade.grow.desc": {
        "zh": "碳链立即 +{segments} 节",
        "en": "Instantly add {segments} segments",
    },
    "upgrade.speed.title": {"zh": "轻快移速", "en": "Swift Pace"},
    "upgrade.speed.desc": {
        "zh": "玩家移速 +{percent}%（{stacks}/{max} 层）",
        "en": "Player speed +{percent}% ({stacks}/{max} stacks)",
    },
    "upgrade.slow.title": {"zh": "阻滞对手", "en": "Hinder Rivals"},
    "upgrade.slow.desc": {
        "zh": "敌方行动间隔延长 {percent}%（{stacks}/{max} 层）",
        "en": "Rival move interval +{percent}% ({stacks}/{max} stacks)",
    },
    "upgrade.maxed": {"zh": "已满级", "en": "Maxed"},
    "upgrade.hint": {
        "zh": "按 1 / 2 / 3 或点击卡片选择升级",
        "en": "Press 1 / 2 / 3 or click a card to upgrade",
    },
    "ev.upgrade_grow": {
        "zh": "升级：碳链 +{grow} 节",
        "en": "Upgrade: +{grow} segments",
    },
    "ev.upgrade_speed": {
        "zh": "升级：移速 +{percent}%（{stacks} 层）",
        "en": "Upgrade: speed +{percent}% ({stacks} stacks)",
    },
    "ev.upgrade_slow": {
        "zh": "升级：敌方减速 {percent}%（{stacks} 层）",
        "en": "Upgrade: rivals slower {percent}% ({stacks} stacks)",
    },
    "osd.music_on": {"zh": "音乐：开", "en": "Music: On"},
    "osd.music_off": {"zh": "音乐：关", "en": "Music: Off"},
    "osd.music_volume": {"zh": "音乐音量 {percent}%", "en": "Music volume {percent}%"},
    "osd.sound_on": {"zh": "音效：开", "en": "Sound: On"},
    "osd.sound_off": {"zh": "音效：关", "en": "Sound: Off"},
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
