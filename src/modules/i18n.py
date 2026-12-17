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
        "zh": "轻松：速度较慢 · 3 名对手较迟钝（Lv.1），偶尔才躲危险 · 危险品稀少温和",
        "en": (
            "Easy: slower pace · 3 sluggish rivals (Lv.1) sometimes miss danger · "
            "sparse mild hazards"
        ),
    },
    "skin.diff_desc_normal": {
        "zh": "标准：节奏较快 · 4 名对手会避开眼前危险（Lv.2）· 标准危险分布",
        "en": (
            "Normal: brisker pace · 4 rivals sidestep obvious danger (Lv.2) · "
            "standard hazards"
        ),
    },
    "skin.diff_desc_hard": {
        "zh": (
            "挑战：节奏紧张 · 5 名对手三步前瞻、远离你并避开死角（Lv.3）"
            "· 危险品密集高危"
        ),
        "en": (
            "Hard: tense pace · 5 rivals look 3 steps ahead, avoid dead ends "
            "& keep distance (Lv.3) · dense harsh hazards"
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
    "mix.env_label": {"zh": "对局环境", "en": "Environment"},
    "mix.env_hint": {
        "zh": "选择环境会应用预设溶剂、颗粒与星光，可继续微调",
        "en": "Pick an environment to apply its solvent, particles and stars",
    },
    # ---------------- 第六轮：对局环境与特殊物质微粒桥段
    "env.label": {"zh": "环境：{name}", "en": "Env: {name}"},
    "env.classic.short": {"zh": "经典", "en": "Classic"},
    "env.ice.short": {"zh": "冰晶", "en": "Ice"},
    "env.furnace.short": {"zh": "高温", "en": "Hot"},
    "env.abyss.short": {"zh": "深海", "en": "Deep"},
    "env.starry.short": {"zh": "星空", "en": "Star"},
    "episode.float": {"zh": "微粒异动", "en": "Particles stirring"},
    "env.classic.name": {"zh": "经典溶液", "en": "Classic Solution"},
    "env.classic.desc": {
        "zh": "硫酸铜与碘化铅的蓝色经典溶剂",
        "en": "Classic blue solvent with copper sulfate and lead iodide",
    },
    "env.classic.episode": {
        "zh": "布朗运动 · 微粒聚集",
        "en": "Brownian Motion · Particle Clustering",
    },
    "env.classic.tip": {
        "zh": "悬浮微粒在液体中不停地做无规则运动，正是这种布朗运动揭示了分子的存在。",
        "en": (
            "Suspended particles jitter endlessly in liquid; "
            "this Brownian motion revealed the reality of molecules."
        ),
    },
    "env.ice.name": {"zh": "冰晶", "en": "Ice Crystal"},
    "env.ice.desc": {
        "zh": "氯化铜与硫酸亚铁的冷冽青色晶液",
        "en": "Cold cyan crystal bath of copper chloride and iron sulfate",
    },
    "env.ice.episode": {
        "zh": "晶核析出 · 微晶成簇",
        "en": "Nucleation · Crystals Bloom",
    },
    "env.ice.tip": {
        "zh": "溶液过饱和时，晶核先在局部形成，再沿晶格逐层长大成晶簇。",
        "en": (
            "In a supersaturated solution, nuclei form first "
            "and then grow layer by layer into crystal clusters."
        ),
    },
    "env.furnace.name": {"zh": "高温反应釜", "en": "Hot Reactor"},
    "env.furnace.desc": {
        "zh": "重铬酸钾与氯化铁的炽热橙色反应液",
        "en": "Glowing orange reactor brew of dichromate and iron chloride",
    },
    "env.furnace.episode": {
        "zh": "热对流 · 上升气流",
        "en": "Thermal Convection · Updraft",
    },
    "env.furnace.tip": {
        "zh": "受热液体密度变小而上升，冷液下沉补充，形成对流并推动微粒上涌。",
        "en": (
            "Heated liquid becomes less dense and rises while cool liquid sinks, "
            "forming convection that lifts particles."
        ),
    },
    "env.abyss.name": {"zh": "高压深海", "en": "Deep Abyss"},
    "env.abyss.desc": {
        "zh": "硫酸铜与高锰酸钾的幽蓝深水",
        "en": "Deep blue water of copper sulfate and potassium permanganate",
    },
    "env.abyss.episode": {
        "zh": "深海气泡 · 浮力上涌",
        "en": "Abyssal Bubbles · Buoyant Rise",
    },
    "env.abyss.tip": {
        "zh": "气泡排开液体受到浮力而上浮；压力越低，气泡上升时体积越大。",
        "en": (
            "Bubbles rise under buoyancy; as pressure drops on the way up, "
            "they expand in volume."
        ),
    },
    "env.starry.name": {"zh": "星空器皿", "en": "Starry Vessel"},
    "env.starry.desc": {
        "zh": "高锰酸钾与氯化钴的紫红星夜溶液",
        "en": "Purple starry night of permanganate and cobalt chloride",
    },
    "env.starry.episode": {
        "zh": "星尘带 · 微粒流光",
        "en": "Stardust Belt · Particle Stream",
    },
    "env.starry.tip": {
        "zh": "星尘微粒在光束中成带流动，像极了银河——它们多来自恒星抛出的物质。",
        "en": (
            "Stardust streams in bands through the light like a galaxy; "
            "most of it was cast off by stars."
        ),
    },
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
    "lab.tab_certs": {"zh": "证书", "en": "Certificates"},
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
    # ---------------- 勋章等级（得分家 15 级 + 其余 7 家 2–4 级）
    "lab.tier_1": {"zh": "Lv.1 铜", "en": "Lv.1 Bronze"},
    "lab.tier_2": {"zh": "Lv.2 银", "en": "Lv.2 Silver"},
    "lab.tier_3": {"zh": "Lv.3 金", "en": "Lv.3 Gold"},
    "lab.tier_4": {"zh": "Lv.4 铂金", "en": "Lv.4 Platinum"},
    "lab.tier_5": {"zh": "Lv.5 钻石", "en": "Lv.5 Diamond"},
    "lab.tier_6": {"zh": "Lv.6 钻石", "en": "Lv.6 Diamond"},
    "lab.tier_7": {"zh": "Lv.7 钻石", "en": "Lv.7 Diamond"},
    "lab.tier_8": {"zh": "Lv.8 钻石", "en": "Lv.8 Diamond"},
    "lab.tier_9": {"zh": "Lv.9 星耀", "en": "Lv.9 Starlight"},
    "lab.tier_10": {"zh": "Lv.10 星耀", "en": "Lv.10 Starlight"},
    "lab.tier_11": {"zh": "Lv.11 星耀", "en": "Lv.11 Starlight"},
    "lab.tier_12": {"zh": "Lv.12 星耀", "en": "Lv.12 Starlight"},
    "lab.tier_13": {"zh": "Lv.13 传奇", "en": "Lv.13 Legend"},
    "lab.tier_14": {"zh": "Lv.14 传奇", "en": "Lv.14 Legend"},
    "lab.tier_15": {"zh": "Lv.15 传奇", "en": "Lv.15 Legend"},
    "lab.in_progress": {"zh": "进行中", "en": "In progress"},
    "lab.maxed": {"zh": "已满级", "en": "Max level"},
    "ach.medal_title": {"zh": "{family} · {tier}", "en": "{family} · {tier}"},
    # ---------------- 永久职阶与职阶证书
    "lab.rank": {"zh": "职阶：{rank}", "en": "Rank: {rank}"},
    "lab.rank_total": {
        "zh": "职阶：{rank}（勋章等级 {total}）",
        "en": "Rank: {rank} (medal levels {total})",
    },
    "lab.cert_count": {
        "zh": "已获得证书 {earned}/{total}",
        "en": "Certificates {earned}/{total}",
    },
    "rank.1": {"zh": "见习实验员", "en": "Trainee Chemist"},
    "rank.2": {"zh": "助理实验员", "en": "Assistant Chemist"},
    "rank.3": {"zh": "实验员", "en": "Chemist"},
    "rank.4": {"zh": "助理研究员", "en": "Assistant Researcher"},
    "rank.5": {"zh": "副研究员", "en": "Associate Researcher"},
    "rank.6": {"zh": "研究员", "en": "Research Fellow"},
    "rank.7": {"zh": "首席化学家", "en": "Chief Chemist"},
    "cert.title": {"zh": "职阶证书", "en": "Rank Certificate"},
    "cert.subtitle": {
        "zh": "碳链化学实验室 · 永久职阶认证",
        "en": "Carbon Chain Lab · Permanent Rank",
    },
    "cert.earned": {"zh": "已获得", "en": "Earned"},
    "cert.locked": {"zh": "未获得", "en": "Locked"},
    "cert.grant_line": {"zh": "兹授予 {rank} 职阶", "en": "Awarded the rank of {rank}"},
    "cert.meta": {"zh": "{date} · 编号 {no}", "en": "{date} · No. {no}"},
    "cert.need": {
        "zh": "勋章等级合计达到 {total} 解锁",
        "en": "Reach {total} total medal levels",
    },
    "cert.progress": {
        "zh": "当前勋章等级合计 {have}/{need}",
        "en": "Medal levels {have}/{need}",
    },
    "cert.popup_title": {"zh": "职阶晋升 · {rank}", "en": "Rank Up · {rank}"},
    "cert.popup_body": {
        "zh": "已颁发职阶证书 {no}",
        "en": "Certificate {no} issued",
    },
    "result.cert": {"zh": "职阶晋升：{rank}", "en": "Rank up: {rank}"},
    "ach.family.score": {"zh": "得分家", "en": "Scorer"},
    "ach.family.chain": {"zh": "链长家", "en": "Chain Builder"},
    "ach.family.flask": {"zh": "方程式家", "en": "Formula Chemist"},
    "ach.family.ladder": {"zh": "等阶家", "en": "Rank Climber"},
    "ach.family.infinity": {"zh": "无尽家", "en": "Endless Explorer"},
    "ach.family.drop": {"zh": "采集家", "en": "Collector"},
    "ach.family.spark": {"zh": "技巧家", "en": "Skill Hunter"},
    "ach.family.medal": {"zh": "累计家", "en": "Veteran"},
    "lab.eq_score": {"zh": "反应得分 {score}", "en": "Reaction score {score}"},
    "lab.eq_credit": {"zh": "学分 +{credits}", "en": "Credits +{credits}"},
    # ---------------- 39 项成就（得分家 15 级幂函数曲线 + 其余 7 家 24 项）
    "ach.score_10.title": {"zh": "初露锋芒", "en": "First Spark"},
    "ach.score_10.desc": {
        "zh": "累计得分达到 10",
        "en": "Reach 10 total score",
    },
    "ach.score_30.title": {"zh": "渐入佳境", "en": "Gaining Steam"},
    "ach.score_30.desc": {
        "zh": "累计得分达到 30",
        "en": "Reach 30 total score",
    },
    "ach.score_60.title": {"zh": "小有所成", "en": "Getting Somewhere"},
    "ach.score_60.desc": {
        "zh": "累计得分达到 60",
        "en": "Reach 60 total score",
    },
    "ach.score_150.title": {"zh": "积分新星", "en": "Rising Scorer"},
    "ach.score_150.desc": {
        "zh": "累计得分达到 150",
        "en": "Reach 150 total score",
    },
    "ach.score_210.title": {"zh": "稳步攀升", "en": "Steady Climb"},
    "ach.score_210.desc": {
        "zh": "累计得分达到 210",
        "en": "Reach 210 total score",
    },
    "ach.score_280.title": {"zh": "高分常客", "en": "High Scorer"},
    "ach.score_280.desc": {
        "zh": "累计得分达到 280",
        "en": "Reach 280 total score",
    },
    "ach.score_360.title": {"zh": "精算达人", "en": "Score Tactician"},
    "ach.score_360.desc": {
        "zh": "累计得分达到 360",
        "en": "Reach 360 total score",
    },
    "ach.score_450.title": {"zh": "分数收藏家", "en": "Point Collector"},
    "ach.score_450.desc": {
        "zh": "累计得分达到 450",
        "en": "Reach 450 total score",
    },
    "ach.score_550.title": {"zh": "化学名家", "en": "Renowned Chemist"},
    "ach.score_550.desc": {
        "zh": "累计得分达到 550",
        "en": "Reach 550 total score",
    },
    "ach.score_660.title": {"zh": "积分大师", "en": "Score Master"},
    "ach.score_660.desc": {
        "zh": "累计得分达到 660",
        "en": "Reach 660 total score",
    },
    "ach.score_780.title": {"zh": "量的飞跃", "en": "Quantum Leap"},
    "ach.score_780.desc": {
        "zh": "累计得分达到 780",
        "en": "Reach 780 total score",
    },
    "ach.score_910.title": {"zh": "化学巨匠", "en": "Grand Chemist"},
    "ach.score_910.desc": {
        "zh": "累计得分达到 910",
        "en": "Reach 910 total score",
    },
    "ach.score_1050.title": {"zh": "千分传奇", "en": "Millennium Legend"},
    "ach.score_1050.desc": {
        "zh": "累计得分达到 1050",
        "en": "Reach 1050 total score",
    },
    "ach.score_1200.title": {"zh": "化学宗师", "en": "Chemistry Grandmaster"},
    "ach.score_1200.desc": {
        "zh": "累计得分达到 1200",
        "en": "Reach 1200 total score",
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
        "zh": "累计得分达到 100",
        "en": "Reach 100 total score",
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
    "hud.medium_progress": {"zh": "相变进程 {percent}%", "en": "Phase {percent}%"},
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
    "quiz.paused_title": {"zh": "答题暂停", "en": "Quiz Paused"},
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
    "quiz.p15.q": {
        "zh": "浓硫酸不慎溅到皮肤上，首先应该怎么处理？",
        "en": "Concentrated sulfuric acid splashes onto your skin. What comes first?",
    },
    "quiz.p15.a": {
        "zh": "立即用大量清水冲洗",
        "en": "Rinse immediately with plenty of water",
    },
    "quiz.p15.b": {
        "zh": "用氢氧化钠溶液中和",
        "en": "Neutralize with sodium hydroxide solution",
    },
    "quiz.p15.c": {"zh": "用干布用力擦拭", "en": "Rub it dry with a cloth"},
    "quiz.p16.q": {
        "zh": "下列使用酒精灯的做法中，正确的是？",
        "en": "Which alcohol-lamp practice is correct?",
    },
    "quiz.p16.a": {
        "zh": "用燃着的酒精灯点燃另一盏",
        "en": "Light one lamp from another lit lamp",
    },
    "quiz.p16.b": {
        "zh": "用灯帽盖灭，不能用嘴吹灭",
        "en": "Snuff it with the cap, never blow it out",
    },
    "quiz.p16.c": {
        "zh": "向燃着的灯里添加酒精",
        "en": "Top up alcohol while it is burning",
    },
    "quiz.p17.q": {
        "zh": "稀释浓硫酸的正确操作是？",
        "en": "What is the correct way to dilute concentrated sulfuric acid?",
    },
    "quiz.p17.a": {
        "zh": "把水沿器壁慢慢倒入浓硫酸",
        "en": "Pour water slowly into the acid",
    },
    "quiz.p17.b": {
        "zh": "把浓硫酸沿器壁慢慢倒入水中并搅拌",
        "en": "Pour the acid slowly into water while stirring",
    },
    "quiz.p17.c": {
        "zh": "把浓硫酸和水同时倒入烧杯",
        "en": "Pour acid and water in at the same time",
    },
    "quiz.p18.q": {
        "zh": "用氢气还原氧化铜前，要先通一段时间氢气的原因是？",
        "en": "Why flush the tube with hydrogen before heating CuO?",
    },
    "quiz.p18.a": {
        "zh": "排尽空气，防止加热时发生爆炸",
        "en": "To purge air and prevent an explosion on heating",
    },
    "quiz.p18.b": {"zh": "让氢气先冷却下来", "en": "To cool the hydrogen down"},
    "quiz.p18.c": {"zh": "使氧化铜熔化", "en": "To melt the copper oxide"},
    "quiz.p19.q": {
        "zh": "可燃性气体与空气混合后遇明火，可能发生？",
        "en": "Flammable gas mixed with air and exposed to flame may?",
    },
    "quiz.p19.a": {"zh": "只是缓慢氧化", "en": "Only oxidize slowly"},
    "quiz.p19.b": {"zh": "爆炸", "en": "Explode"},
    "quiz.p19.c": {"zh": "生成沉淀", "en": "Form a precipitate"},
    "quiz.p20.q": {
        "zh": "将一小块金属钠投入水中，观察到的现象是？",
        "en": "A small piece of sodium is dropped into water. What happens?",
    },
    "quiz.p20.a": {"zh": "沉入水底静止不动", "en": "It sinks and stays still"},
    "quiz.p20.b": {
        "zh": "浮在水面熔成小球并四处游动",
        "en": "It floats, melts into a ball and darts around",
    },
    "quiz.p20.c": {"zh": "直接升华成气体", "en": "It sublimes directly into gas"},
    "quiz.p21.q": {
        "zh": "检验一瓶气体是否为氧气，常用方法是？",
        "en": "How do you commonly test whether a gas is oxygen?",
    },
    "quiz.p21.a": {
        "zh": "伸入带火星的木条，木条复燃",
        "en": "Insert a glowing splint; it reignites",
    },
    "quiz.p21.b": {
        "zh": "通入澄清石灰水，变浑浊",
        "en": "Bubble it through limewater; it turns cloudy",
    },
    "quiz.p21.c": {
        "zh": "用湿润红色石蕊试纸，变蓝",
        "en": "Moist red litmus paper turns blue",
    },
    "quiz.p22.q": {
        "zh": "检验二氧化碳的常用试剂与现象是？",
        "en": "What reagent and sign identify carbon dioxide?",
    },
    "quiz.p22.a": {"zh": "带火星木条复燃", "en": "A glowing splint reignites"},
    "quiz.p22.b": {"zh": "澄清石灰水变浑浊", "en": "Clear limewater turns cloudy"},
    "quiz.p22.c": {"zh": "溶液变黄绿色", "en": "The solution turns yellow-green"},
    "quiz.p23.q": {
        "zh": "氯气能使湿润的淀粉碘化钾试纸？",
        "en": "Chlorine gas turns moist starch-KI paper?",
    },
    "quiz.p23.a": {"zh": "变蓝", "en": "Blue"},
    "quiz.p23.b": {"zh": "变红", "en": "Red"},
    "quiz.p23.c": {"zh": "变黄绿色", "en": "Yellow-green"},
    "quiz.p24.q": {
        "zh": "铵盐与碱共热放出的气体是？",
        "en": "Heating an ammonium salt with alkali releases which gas?",
    },
    "quiz.p24.a": {"zh": "氧气 O₂", "en": "Oxygen O₂"},
    "quiz.p24.b": {"zh": "氨气 NH₃", "en": "Ammonia NH₃"},
    "quiz.p24.c": {"zh": "氢气 H₂", "en": "Hydrogen H₂"},
    "quiz.p25.q": {
        "zh": "酸与碱发生中和反应，生成物是？",
        "en": "Acid-base neutralization produces?",
    },
    "quiz.p25.a": {"zh": "盐和水", "en": "A salt and water"},
    "quiz.p25.b": {"zh": "金属和酸", "en": "A metal and an acid"},
    "quiz.p25.c": {"zh": "两种单质", "en": "Two elements"},
    "quiz.p26.q": {
        "zh": "下列物质中属于碱的是？",
        "en": "Which of the following is a base?",
    },
    "quiz.p26.a": {"zh": "纯碱 Na₂CO₃", "en": "Soda ash Na₂CO₃"},
    "quiz.p26.b": {"zh": "烧碱 NaOH", "en": "Caustic soda NaOH"},
    "quiz.p26.c": {"zh": "生石灰 CaO", "en": "Quicklime CaO"},
    "quiz.p27.q": {
        "zh": "铁在潮湿空气中生锈，主要是铁与什么共同作用？",
        "en": "Iron rusts in damp air mainly through contact with?",
    },
    "quiz.p27.a": {"zh": "氧气和水", "en": "Oxygen and water"},
    "quiz.p27.b": {"zh": "氮气和二氧化碳", "en": "Nitrogen and carbon dioxide"},
    "quiz.p27.c": {"zh": "氧气和稀有气体", "en": "Oxygen and noble gases"},
    "quiz.p28.q": {
        "zh": "铜片放入稀盐酸中，观察到的现象是？",
        "en": "Copper foil is placed in dilute hydrochloric acid. What happens?",
    },
    "quiz.p28.a": {
        "zh": "剧烈反应放出氢气",
        "en": "Vigorous reaction releasing hydrogen",
    },
    "quiz.p28.b": {"zh": "没有明显变化", "en": "No obvious change"},
    "quiz.p28.c": {"zh": "放出氧气", "en": "Oxygen is released"},
    "quiz.p29.q": {
        "zh": "干冰是哪种物质的固态形式？",
        "en": "Dry ice is the solid form of which substance?",
    },
    "quiz.p29.a": {"zh": "二氧化碳", "en": "Carbon dioxide"},
    "quiz.p29.b": {"zh": "水", "en": "Water"},
    "quiz.p29.c": {"zh": "氧气", "en": "Oxygen"},
    "quiz.p30.q": {
        "zh": "活性炭用于净水，主要是利用它的？",
        "en": "Activated carbon purifies water mainly by its?",
    },
    "quiz.p30.a": {"zh": "强还原性", "en": "Strong reducing power"},
    "quiz.p30.b": {"zh": "吸附性", "en": "Adsorption"},
    "quiz.p30.c": {"zh": "强酸性", "en": "Strong acidity"},
    "quiz.p31.q": {
        "zh": "小苏打的化学式是？",
        "en": "What is the formula of baking soda?",
    },
    "quiz.p31.a": {"zh": "NaHCO₃", "en": "NaHCO₃"},
    "quiz.p31.b": {"zh": "Na₂CO₃", "en": "Na₂CO₃"},
    "quiz.p31.c": {"zh": "NaCl", "en": "NaCl"},
    "quiz.p32.q": {
        "zh": "硫酸铜溶液与氢氧化钠溶液混合，生成的蓝色沉淀是？",
        "en": "Copper sulfate plus sodium hydroxide gives a blue precipitate of?",
    },
    "quiz.p32.a": {"zh": "Cu(OH)₂", "en": "Cu(OH)₂"},
    "quiz.p32.b": {"zh": "CuO", "en": "CuO"},
    "quiz.p32.c": {"zh": "Cu₂O", "en": "Cu₂O"},
    "quiz.p33.q": {
        "zh": "被称为“绿色氧化剂”、分解只生成水的物质是？",
        "en": "Which green oxidant decomposes into only water?",
    },
    "quiz.p33.a": {"zh": "过氧化氢 H₂O₂", "en": "Hydrogen peroxide H₂O₂"},
    "quiz.p33.b": {"zh": "高锰酸钾 KMnO₄", "en": "Potassium permanganate KMnO₄"},
    "quiz.p33.c": {"zh": "重铬酸钾 K₂Cr₂O₇", "en": "Potassium dichromate K₂Cr₂O₇"},
    "quiz.p34.q": {
        "zh": "下列气体中属于稀有（惰性）气体的是？",
        "en": "Which of these gases is a noble (inert) gas?",
    },
    "quiz.p34.a": {"zh": "氧气 O₂", "en": "Oxygen O₂"},
    "quiz.p34.b": {"zh": "氩气 Ar", "en": "Argon Ar"},
    "quiz.p34.c": {"zh": "氯气 Cl₂", "en": "Chlorine Cl₂"},
    "quiz.p35.q": {
        "zh": "在氧气中燃烧能产生大量白烟的物质是？",
        "en": "Which substance burns in oxygen with dense white smoke?",
    },
    "quiz.p35.a": {"zh": "红磷", "en": "Red phosphorus"},
    "quiz.p35.b": {"zh": "木炭", "en": "Charcoal"},
    "quiz.p35.c": {"zh": "硫粉", "en": "Sulfur powder"},
    "quiz.p36.q": {
        "zh": "硫在氧气中燃烧的现象是？",
        "en": "Sulfur burning in oxygen produces?",
    },
    "quiz.p36.a": {
        "zh": "明亮的蓝紫色火焰，生成刺激性气味气体",
        "en": "A bright blue-violet flame and a pungent gas",
    },
    "quiz.p36.b": {"zh": "淡蓝色火焰并生成水", "en": "A pale blue flame and water"},
    "quiz.p36.c": {"zh": "火星四射并生成黑色固体", "en": "Sparks and a black solid"},
    "quiz.p37.q": {
        "zh": "形成酸雨的主要气体污染物是？",
        "en": "Which air pollutants are the main cause of acid rain?",
    },
    "quiz.p37.a": {"zh": "二氧化碳", "en": "Carbon dioxide"},
    "quiz.p37.b": {
        "zh": "二氧化硫和氮氧化物",
        "en": "Sulfur dioxide and nitrogen oxides",
    },
    "quiz.p37.c": {"zh": "氦气", "en": "Helium"},
    "quiz.p38.q": {
        "zh": "水银温度计打碎后汞洒落地面，正确的处理方法是？",
        "en": "Mercury spills from a broken thermometer. What is the right cleanup?",
    },
    "quiz.p38.a": {"zh": "用扫帚扫入下水道", "en": "Sweep it into the drain"},
    "quiz.p38.b": {
        "zh": "撒上硫粉使其转化为硫化汞后收集密封",
        "en": "Cover with sulfur powder, then collect and seal it",
    },
    "quiz.p38.c": {"zh": "直接点燃汞", "en": "Ignite the mercury"},
    "quiz.p39.q": {
        "zh": "1661 年波义耳出版、被视为近代化学开端的著作是？",
        "en": (
            "Which 1661 book by Robert Boyle is seen as a landmark of "
            "modern chemistry?"
        ),
    },
    "quiz.p39.a": {"zh": "《怀疑派化学家》", "en": "The Sceptical Chymist"},
    "quiz.p39.b": {"zh": "《化学原理》", "en": "Principles of Chemistry"},
    "quiz.p39.c": {"zh": "《物种起源》", "en": "On the Origin of Species"},
    "quiz.p40.q": {
        "zh": "1774 年普利斯特利加热氧化汞，制得的气体是？",
        "en": "In 1774 Joseph Priestley heated mercury oxide and obtained which gas?",
    },
    "quiz.p40.a": {"zh": "氢气", "en": "Hydrogen"},
    "quiz.p40.b": {"zh": "氧气", "en": "Oxygen"},
    "quiz.p40.c": {"zh": "氮气", "en": "Nitrogen"},
    "quiz.p41.q": {
        "zh": "拉瓦锡通过定量实验确立的重要定律是？",
        "en": "Which law did Lavoisier establish through quantitative experiments?",
    },
    "quiz.p41.a": {"zh": "元素周期律", "en": "Periodic law"},
    "quiz.p41.b": {"zh": "阿伏伽德罗定律", "en": "Avogadro's law"},
    "quiz.p41.c": {"zh": "质量守恒定律", "en": "Law of conservation of mass"},
    "quiz.p42.q": {
        "zh": "1828 年维勒在实验室中由无机物合成的有机物是？",
        "en": (
            "In 1828 Wöhler synthesized which organic compound from an "
            "inorganic salt?"
        ),
    },
    "quiz.p42.a": {"zh": "尿素", "en": "Urea"},
    "quiz.p42.b": {"zh": "葡萄糖", "en": "Glucose"},
    "quiz.p42.c": {"zh": "乙酸", "en": "Acetic acid"},
    "quiz.p43.q": {
        "zh": "1869 年发表第一张元素周期表的化学家是？",
        "en": "Which chemist published an early periodic table in 1869?",
    },
    "quiz.p43.a": {"zh": "道尔顿", "en": "John Dalton"},
    "quiz.p43.b": {"zh": "门捷列夫", "en": "Dmitri Mendeleev"},
    "quiz.p43.c": {"zh": "阿伏伽德罗", "en": "Amedeo Avogadro"},
    "quiz.p44.q": {
        "zh": "居里夫妇从沥青铀矿中分离出的两种放射性元素是？",
        "en": "Which two radioactive elements did the Curies isolate from pitchblende?",
    },
    "quiz.p44.a": {"zh": "钋和镭", "en": "Polonium and radium"},
    "quiz.p44.b": {"zh": "钾和钠", "en": "Potassium and sodium"},
    "quiz.p44.c": {"zh": "氦和氖", "en": "Helium and neon"},
    "quiz.p45.q": {
        "zh": "哈伯法合成氨使用的两种原料气体是？",
        "en": "Which two gases are the feedstocks of the Haber process for ammonia?",
    },
    "quiz.p45.a": {
        "zh": "一氧化碳和水蒸气",
        "en": "Carbon monoxide and steam",
    },
    "quiz.p45.b": {"zh": "氮气和氢气", "en": "Nitrogen and hydrogen"},
    "quiz.p45.c": {"zh": "甲烷和氧气", "en": "Methane and oxygen"},
    "quiz.p46.q": {
        "zh": "莫塞莱用 X 射线光谱证明，元素在周期表中的排序依据是？",
        "en": "Moseley's X-ray spectra showed that elements are ordered by what?",
    },
    "quiz.p46.a": {"zh": "相对原子质量", "en": "Relative atomic mass"},
    "quiz.p46.b": {"zh": "中子数", "en": "Neutron number"},
    "quiz.p46.c": {"zh": "原子序数", "en": "Atomic number"},
    "quiz.p47.q": {
        "zh": "侯德榜发明的联合制碱法又称？",
        "en": "Hou Debang's combined soda process is also known as?",
    },
    "quiz.p47.a": {"zh": "侯氏制碱法", "en": "Hou's process"},
    "quiz.p47.b": {"zh": "接触法制碱", "en": "Contact process"},
    "quiz.p47.c": {"zh": "电解法制碱", "en": "Electrolysis process"},
    "quiz.p48.q": {
        "zh": "米勒-尤里实验在模拟原始地球大气的放电中合成了？",
        "en": "The Miller–Urey spark experiment produced which compounds?",
    },
    "quiz.p48.a": {"zh": "核酸", "en": "Nucleic acids"},
    "quiz.p48.b": {"zh": "氨基酸", "en": "Amino acids"},
    "quiz.p48.c": {"zh": "淀粉", "en": "Starch"},
    "quiz.p49.q": {
        "zh": "1985 年发现的由 60 个碳原子组成的笼状分子是？",
        "en": "Which cage-shaped molecule of 60 carbon atoms was discovered in 1985?",
    },
    "quiz.p49.a": {"zh": "C60 富勒烯", "en": "C60 fullerene (buckyball)"},
    "quiz.p49.b": {"zh": "石墨烯", "en": "Graphene"},
    "quiz.p49.c": {"zh": "金刚石", "en": "Diamond"},
    "quiz.p50.q": {
        "zh": "2019 年诺贝尔化学奖授予锂离子电池开发者，下列哪位不在获奖者中？",
        "en": (
            "The 2019 Nobel Prize in Chemistry honored lithium-ion battery "
            "pioneers. Who was NOT a laureate?"
        ),
    },
    "quiz.p50.a": {"zh": "古迪纳夫", "en": "John Goodenough"},
    "quiz.p50.b": {"zh": "吉野彰", "en": "Akira Yoshino"},
    "quiz.p50.c": {"zh": "门捷列夫", "en": "Dmitri Mendeleev"},
    "quiz.p51.q": {
        "zh": "元素周期表中同一主族元素的原子的相同之处是？",
        "en": "Atoms of elements in the same main group share the same what?",
    },
    "quiz.p51.a": {"zh": "最外层电子数", "en": "Number of valence electrons"},
    "quiz.p51.b": {"zh": "电子层数", "en": "Number of electron shells"},
    "quiz.p51.c": {"zh": "中子数", "en": "Number of neutrons"},
    "quiz.p52.q": {
        "zh": "下列元素中，不属于卤族元素的是？",
        "en": "Which element is NOT a halogen?",
    },
    "quiz.p52.a": {"zh": "氟", "en": "Fluorine"},
    "quiz.p52.b": {"zh": "氖", "en": "Neon"},
    "quiz.p52.c": {"zh": "氯", "en": "Chlorine"},
    "quiz.p53.q": {
        "zh": "碱金属元素位于元素周期表的第几族？",
        "en": "Alkali metals occupy which group of the periodic table?",
    },
    "quiz.p53.a": {"zh": "第 2 族", "en": "Group 2"},
    "quiz.p53.b": {"zh": "第 1 族", "en": "Group 1"},
    "quiz.p53.c": {"zh": "第 17 族", "en": "Group 17"},
    "quiz.p54.q": {
        "zh": "空气中含量最多的稀有气体是？",
        "en": "Which noble gas is most abundant in air?",
    },
    "quiz.p54.a": {"zh": "氦气", "en": "Helium"},
    "quiz.p54.b": {"zh": "氖气", "en": "Neon"},
    "quiz.p54.c": {"zh": "氩气", "en": "Argon"},
    "quiz.p55.q": {
        "zh": "地壳中含量最多的元素是？",
        "en": "Which element is most abundant in Earth's crust?",
    },
    "quiz.p55.a": {"zh": "氧", "en": "Oxygen"},
    "quiz.p55.b": {"zh": "硅", "en": "Silicon"},
    "quiz.p55.c": {"zh": "铁", "en": "Iron"},
    "quiz.p56.q": {
        "zh": "空气中体积分数最大的气体是？",
        "en": "Which gas has the largest volume fraction in air?",
    },
    "quiz.p56.a": {"zh": "氧气", "en": "Oxygen"},
    "quiz.p56.b": {"zh": "氮气", "en": "Nitrogen"},
    "quiz.p56.c": {"zh": "二氧化碳", "en": "Carbon dioxide"},
    "quiz.p57.q": {
        "zh": "原子序数为 11 的钠原子，最外层有几个电子？",
        "en": "How many electrons are in the outermost shell of sodium (Z = 11)?",
    },
    "quiz.p57.a": {"zh": "1 个", "en": "1"},
    "quiz.p57.b": {"zh": "2 个", "en": "2"},
    "quiz.p57.c": {"zh": "3 个", "en": "3"},
    "quiz.p58.q": {
        "zh": "元素符号 Fe 表示的元素是？",
        "en": "Which element has the symbol Fe?",
    },
    "quiz.p58.a": {"zh": "铜", "en": "Copper"},
    "quiz.p58.b": {"zh": "铁", "en": "Iron"},
    "quiz.p58.c": {"zh": "银", "en": "Silver"},
    "quiz.p59.q": {
        "zh": "元素周期表共有几个周期？",
        "en": "How many periods are there in the periodic table?",
    },
    "quiz.p59.a": {"zh": "5 个", "en": "5"},
    "quiz.p59.b": {"zh": "6 个", "en": "6"},
    "quiz.p59.c": {"zh": "7 个", "en": "7"},
    "quiz.p60.q": {
        "zh": "同一周期中，从左到右元素的原子序数一般怎样变化？",
        "en": "Across a period from left to right, atomic numbers generally?",
    },
    "quiz.p60.a": {"zh": "逐渐增大", "en": "Increase"},
    "quiz.p60.b": {"zh": "逐渐减小", "en": "Decrease"},
    "quiz.p60.c": {"zh": "保持不变", "en": "Stay the same"},
    "quiz.p61.q": {
        "zh": "镧系元素位于元素周期表的第几周期？",
        "en": "Lanthanides belong to which period?",
    },
    "quiz.p61.a": {"zh": "第 4 周期", "en": "Period 4"},
    "quiz.p61.b": {"zh": "第 5 周期", "en": "Period 5"},
    "quiz.p61.c": {"zh": "第 6 周期", "en": "Period 6"},
    "quiz.p62.q": {
        "zh": "互为同位素的原子具有相同的质子数，但下列哪项不同？",
        "en": "Isotopes share the same proton number but differ in what?",
    },
    "quiz.p62.a": {"zh": "电子数", "en": "Electron number"},
    "quiz.p62.b": {"zh": "中子数", "en": "Neutron number"},
    "quiz.p62.c": {"zh": "原子序数", "en": "Atomic number"},
    "quiz.p63.q": {
        "zh": "过氧化钠（Na₂O₂）应如何保存？",
        "en": "How should sodium peroxide (Na₂O₂) be stored?",
    },
    "quiz.p63.a": {"zh": "敞口放在空气中", "en": "Open to air"},
    "quiz.p63.b": {"zh": "密封、干燥保存", "en": "Sealed and dry"},
    "quiz.p63.c": {"zh": "溶解在水中保存", "en": "Dissolved in water"},
    "quiz.p64.q": {
        "zh": "叠氮化钠（NaN₃）受热或受撞击时容易发生什么？",
        "en": "What happens when sodium azide (NaN₃) is heated or struck?",
    },
    "quiz.p64.a": {
        "zh": "迅速分解并放出大量气体，可能爆炸",
        "en": "Rapid decomposition with gas release, possibly exploding",
    },
    "quiz.p64.b": {
        "zh": "缓慢升华成无害气体",
        "en": "Slowly sublimes into harmless gas",
    },
    "quiz.p64.c": {
        "zh": "与玻璃反应生成食盐",
        "en": "Reacts with glass to form table salt",
    },
    "quiz.p65.q": {
        "zh": "实验室中金属钠着火时，应使用什么灭火？",
        "en": "Which extinguisher should be used for burning sodium in the lab?",
    },
    "quiz.p65.a": {"zh": "水", "en": "Water"},
    "quiz.p65.b": {"zh": "干沙", "en": "Dry sand"},
    "quiz.p65.c": {"zh": "泡沫灭火器", "en": "Foam extinguisher"},
    "quiz.p66.q": {
        "zh": "给试管中的液体加热时，试管口不能对准？",
        "en": "When heating liquid in a test tube, the mouth must not point at?",
    },
    "quiz.p66.a": {"zh": "无人的方向", "en": "An empty direction"},
    "quiz.p66.b": {"zh": "自己或他人", "en": "Yourself or others"},
    "quiz.p66.c": {"zh": "通风处", "en": "A ventilated area"},
    "quiz.p67.q": {
        "zh": "闻化学试剂气味的正确方法是？",
        "en": "What is the safe way to smell a chemical?",
    },
    "quiz.p67.a": {
        "zh": "把鼻子凑到瓶口深吸",
        "en": "Put your nose at the bottle and inhale deeply",
    },
    "quiz.p67.b": {
        "zh": "用手轻轻扇动，使少量气体飘入鼻孔",
        "en": "Waft a little vapor toward your nose with your hand",
    },
    "quiz.p67.c": {"zh": "直接闻瓶塞", "en": "Sniff the stopper directly"},
    "quiz.p68.q": {
        "zh": "实验结束后，剩余试剂应如何处理？",
        "en": "What should you do with leftover reagents after an experiment?",
    },
    "quiz.p68.a": {"zh": "直接倒入下水道", "en": "Pour them down the drain"},
    "quiz.p68.b": {"zh": "倒回原试剂瓶", "en": "Return them to the original bottle"},
    "quiz.p68.c": {
        "zh": "放入指定回收容器，交由老师处理",
        "en": "Place them in the designated recovery container for the teacher",
    },
    # ---------------- 第五轮：复活/拆弹答题、元素晶片、化学史、化学家、周期表
    "quiz.fuse_title": {"zh": "拆弹考核", "en": "Defuse Challenge"},
    "quiz.fuse_hint": {
        "zh": (
            "按 1/2/3 或点击选项作答 · 答对拆弹并 +{score} 分 · "
            "答错、超时或跳过则引信继续"
        ),
        "en": (
            "Press 1/2/3 or click · right defuses the charge and +{score} "
            "pts · wrong, timeout or skip lets the fuse run on"
        ),
    },
    "quiz.fuse_skip": {"zh": "跳过（引信继续） [S]", "en": "Skip (fuse continues) [S]"},
    "quiz.revive_title": {"zh": "复活考核", "en": "Revive Challenge"},
    "quiz.revive_hint": {
        "zh": "3 题答对 2 题即可复活 · 每题 {seconds} 秒 · 1/2/3 或点击作答",
        "en": (
            "Answer 2 of 3 correctly to revive · {seconds}s per question · "
            "press 1/2/3 or click"
        ),
    },
    "quiz.revive_progress": {
        "zh": "第 {index}/{total} 题 · 已答对 {correct} 题 · 还需 {need} 题",
        "en": "Question {index}/{total} · {correct} correct · {need} more needed",
    },
    "quiz.revive_skip": {
        "zh": "跳过本题（计错） [S]",
        "en": "Skip question (counts wrong) [S]",
    },
    "ev.fuse_quiz_correct": {
        "zh": "拆弹成功！+{score} 分",
        "en": "Charge defused! +{score} pts",
    },
    "ev.fuse_quiz_wrong": {
        "zh": "拆弹失败，引信继续！",
        "en": "Defuse failed — fuse continues!",
    },
    "ev.fuse_quiz_timeout": {
        "zh": "拆弹超时，引信继续！",
        "en": "Defuse timed out — fuse continues!",
    },
    "ev.fuse_quiz_skip": {
        "zh": "跳过拆弹，引信继续！",
        "en": "Defuse skipped — fuse continues!",
    },
    "ev.revive_correct": {"zh": "复活考核：答对！", "en": "Revive quiz: correct!"},
    "ev.revive_wrong": {"zh": "复活考核：答错！", "en": "Revive quiz: wrong!"},
    "ev.revive_success": {
        "zh": "复活成功！3 秒无敌保护",
        "en": "Revived! 3s protection",
    },
    "ev.revive_failed": {"zh": "复活失败……", "en": "Revive failed..."},
    "hud.revive_grace": {"zh": "无敌 {seconds}s", "en": "Immune {seconds}s"},
    "tip.title": {"zh": "危险品科普 · {name}", "en": "Hazard Note · {name}"},
    "tip.close": {"zh": "点击或按空格关闭", "en": "Click or press Space to close"},
    "ev.element_collect": {
        "zh": "元素晶片 +{score} · {symbol} {name}",
        "en": "Element chip +{score} · {symbol} {name}",
    },
    "ev.element_new": {"zh": "首次点亮：{name}", "en": "Newly lit: {name}"},
    "ev.element_complete": {
        "zh": "元素周期表 118 个元素全部点亮！",
        "en": "All 118 elements are now lit!",
    },
    "ev.chemist_unlocked": {
        "zh": "解锁化学家：{name}",
        "en": "Chemist unlocked: {name}",
    },
    "history.banner_tag": {
        "zh": "化学史事件 · {year}",
        "en": "Chemistry History · {year}",
    },
    "history.continue": {
        "zh": "空格 / 回车 / 点击继续 · {seconds} 秒后自动关闭",
        "en": "Space / Enter / click to continue · closes in {seconds}s",
    },
    "history.reward_new": {
        "zh": "新点亮：{symbol} {name}",
        "en": "Newly lit: {symbol} {name}",
    },
    "history.reward_seen": {
        "zh": "关联元素已全部点亮",
        "en": "All related elements already lit",
    },
    "history.related": {"zh": "关联元素", "en": "Related elements"},
    "history.new_badge": {"zh": "新收录", "en": "New"},
    "history.triggered_float": {
        "zh": "化学史事件：{title}",
        "en": "History event: {title}",
    },
    "lab.tab_history": {"zh": "化学史", "en": "History"},
    "lab.tab_chemists": {"zh": "化学家", "en": "Chemists"},
    "lab.tab_elements": {"zh": "元素周期表", "en": "Periodic Table"},
    "lab.history_count": {
        "zh": "已收录史实 {seen}/{total}",
        "en": "History events {seen}/{total}",
    },
    "lab.chemist_count": {
        "zh": "已解锁化学家 {unlocked}/{total}",
        "en": "Chemists {unlocked}/{total}",
    },
    "lab.element_count": {
        "zh": "已点亮元素 {lit}/{total}",
        "en": "Elements lit {lit}/{total}",
    },
    "lab.history_seen": {"zh": "已收录 · {date}", "en": "Recorded · {date}"},
    "lab.history_new": {"zh": "未收录", "en": "Not yet recorded"},
    "lab.history_hint": {
        "zh": (
            "对局进展到一定程度并集齐至少 {hits} 个关联元素后触发，"
            "触发时暂停数秒供阅读"
        ),
        "en": (
            "Triggered mid-run once you make enough progress and collect at "
            "least {hits} related elements; the game pauses briefly so you "
            "can read"
        ),
    },
    "lab.chemist_unlocked_date": {
        "zh": "已解锁 · {date}",
        "en": "Unlocked · {date}",
    },
    "lab.chemist_locked": {"zh": "未解锁", "en": "Locked"},
    "lab.cond_elements": {
        "zh": "点亮关联元素 {got}/{need}",
        "en": "Light related elements {got}/{need}",
    },
    "lab.cond_equations": {
        "zh": "完成关联方程式 {got}/{need}",
        "en": "Complete related equations {got}/{need}",
    },
    "lab.cond_quiz": {
        "zh": "答对关联化学题 {got}/{need}",
        "en": "Answer related quiz {got}/{need}",
    },
    "lab.cond_history": {
        "zh": "收录关联史实 {got}/{need}",
        "en": "Record related history {got}/{need}",
    },
    "lab.chemist_need": {"zh": "解锁条件", "en": "Unlock conditions"},
    "lab.chemists_hint": {
        "zh": "完成每位化学家的 3 项条件即可解锁头像 · 点击 Tab 切换页签",
        "en": (
            "Complete all 3 conditions for a chemist to unlock the portrait · "
            "Tab switches tabs"
        ),
    },
    "lab.history_card_hint": {
        "zh": "共 {count} 个化学史事件",
        "en": "{count} history events",
    },
    "lab.element_hint": {
        "zh": "悬停查看元素信息 · 点击固定或取消固定",
        "en": "Hover an element for details · click to pin or unpin",
    },
    "lab.element_core": {
        "zh": "普通对局元素晶片可收集",
        "en": "Collectable as chips in normal runs",
    },
    "lab.element_event": {
        "zh": "需要通过化学史事件点亮",
        "en": "Lit through chemistry history events",
    },
    "lab.element_sources": {"zh": "可获得途径", "en": "How to obtain"},
    "lab.element_lit": {"zh": "已点亮", "en": "Lit"},
    "lab.element_unlit": {"zh": "未点亮", "en": "Not lit"},
    "lab.element_complete": {
        "zh": "元素周期墙已全部点亮！",
        "en": "The periodic wall is fully lit!",
    },
    "lab.element_complete_date": {
        "zh": "达成日期：{date}",
        "en": "Completed on {date}",
    },
    "lab.element_info_title": {"zh": "元素信息", "en": "Element Info"},
    "lab.element_protons": {"zh": "质子数 Z = {value}", "en": "Protons Z = {value}"},
    "lab.element_electrons": {"zh": "电子数 = {value}", "en": "Electrons = {value}"},
    "lab.element_mass": {"zh": "质量数 A = {value}", "en": "Mass number A = {value}"},
    "lab.element_neutrons": {
        "zh": "中子数 A − Z = {value}",
        "en": "Neutrons A − Z = {value}",
    },
    "lab.element_period_line": {
        "zh": "第 {period} 周期",
        "en": "Period {period}",
    },
    "lab.element_group_line": {"zh": "族：{group}", "en": "Group: {group}"},
    "lab.element_click_pin": {"zh": "点击固定", "en": "Click to pin"},
    "lab.element_click_unpin": {"zh": "点击取消固定", "en": "Click to unpin"},
    "lab.element_no_zh": {"zh": "暂无中文名", "en": "No Chinese name"},
    "lab.element_related_events": {
        "zh": "可由这些史实事件点亮",
        "en": "Can be lit by these history events",
    },
    "lab.element_none_related": {
        "zh": "暂无关联史实",
        "en": "No related history event",
    },
    "lab.legend_core": {"zh": "核心元素（晶片）", "en": "Core (chips)"},
    "lab.legend_event": {"zh": "史实元素", "en": "History elements"},
    "lab.detail_zu": {"zh": "族", "en": "Group"},
    "lab.detail_period": {"zh": "周期", "en": "Period"},
    "lab.detail_symbol": {"zh": "符号", "en": "Symbol"},
    "lab.detail_en": {"zh": "英文名", "en": "English name"},
    "lab.detail_zh": {"zh": "中文名", "en": "Chinese name"},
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
    # ---------------- 第六轮：联机对战
    "menu.online": {"zh": "联机对战", "en": "Online Battle"},
    "online.title": {"zh": "联机大厅", "en": "Online Lobby"},
    "online.subtitle": {
        "zh": "同一中继服务器下的两位玩家，凭 6 位房间码同场对战",
        "en": "Two players on one relay server battle via a 6-char room code",
    },
    "online.server_label": {"zh": "服务器地址", "en": "Server URL"},
    "online.server_hint": {
        "zh": "回车保存 · 本机双开用 ws://127.0.0.1:8765，局域网填房主电脑 IP",
        "en": "Enter saves · ws://127.0.0.1:8765 for one PC, host LAN IP for LAN",
    },
    "online.create": {"zh": "创建房间", "en": "Create Room"},
    "online.join": {"zh": "加入房间", "en": "Join Room"},
    "online.code_hint": {"zh": "输入 6 位房间码", "en": "Enter 6-char room code"},
    "online.room_code": {"zh": "房间码 {code}", "en": "Room code {code}"},
    "online.copy": {"zh": "复制房间码", "en": "Copy Code"},
    "online.copied": {"zh": "已复制房间码", "en": "Room code copied"},
    "online.waiting_peer": {
        "zh": "等待对方加入…把房间码告诉好友",
        "en": "Waiting for a rival… share the room code",
    },
    "online.peer_joined": {
        "zh": "对方已加入，可以开始对局！",
        "en": "Rival joined. You can start!",
    },
    "online.start": {"zh": "开始对局", "en": "Start Match"},
    "online.starting": {"zh": "正在进入对局…", "en": "Starting match…"},
    "online.connecting": {"zh": "正在连接服务器…", "en": "Connecting to server…"},
    "online.connected": {"zh": "已连接服务器", "en": "Connected to server"},
    "online.back": {"zh": "Esc 返回主菜单", "en": "Esc: Back to Menu"},
    "online.role_host": {"zh": "房主", "en": "Host"},
    "online.role_guest": {"zh": "加入者", "en": "Guest"},
    "online.host_note": {
        "zh": "房主：环境沿用当前选择，由你点开始",
        "en": "Host: current environment applies, you start",
    },
    "online.guest_note": {
        "zh": "加入者：等待房主开始对局",
        "en": "Guest: wait for the host to start",
    },
    "online.start_hint": {
        "zh": "房主开始后双方自动进入对局，请稍候",
        "en": "Both enter the match once the host starts",
    },
    "online.env_line": {"zh": "对局环境：{env}", "en": "Environment: {env}"},
    "online.err_connect_failed": {
        "zh": "连接不上服务器，请检查地址与中继是否已启动",
        "en": "Cannot reach the server: check URL and relay",
    },
    "online.err_bad_url": {
        "zh": "服务器地址需以 ws:// 或 wss:// 开头",
        "en": "Server URL must start with ws:// or wss://",
    },
    "online.err_room_not_found": {
        "zh": "房间不存在，请核对 6 位房间码",
        "en": "Room not found: check the 6-char code",
    },
    "online.err_room_full": {
        "zh": "房间已满（已有两位玩家）",
        "en": "Room is full (two players already)",
    },
    "online.err_bad_request": {
        "zh": "房间码格式不对：需为 6 位字母或数字",
        "en": "Bad room code: 6 letters or digits required",
    },
    "online.err_no_peer": {"zh": "对方尚未加入房间", "en": "Rival has not joined yet"},
    "online.err_already_in_room": {
        "zh": "你已经在房间里了",
        "en": "You are already in a room",
    },
    "online.err_server_full": {
        "zh": "服务器房间已满，请稍后再试",
        "en": "Server room limit reached, try later",
    },
    "online.err_disconnected": {
        "zh": "与服务器的连接已断开",
        "en": "Disconnected from the server",
    },
    "online.err_peer_left": {"zh": "对方已离开房间", "en": "Rival left the room"},
    "online.err_unknown": {
        "zh": "发生未知错误：{code}",
        "en": "Unknown error: {code}",
    },
    "online.forfeit": {"zh": "认输并结算", "en": "Forfeit & Settle"},
    "online.leave_lobby": {"zh": "认输并返回大厅", "en": "Forfeit & Leave"},
    "online.pause_note": {
        "zh": "联机对局不会暂停：认输或返回大厅都判对方获胜",
        "en": "Online play does not pause: forfeiting or leaving gives the win away",
    },
    "online.rival_left_match": {
        "zh": "对方已掉线，本局判你获胜",
        "en": "Rival disconnected: you win",
    },
    "hud.online_host": {"zh": "房主", "en": "Host"},
    "hud.online_guest": {"zh": "加入者", "en": "Guest"},
    "hud.online_rival": {
        "zh": "对手 {score} · 长度 {length}",
        "en": "Rival {score} · len {length}",
    },
    "hud.online_room": {"zh": "房间 {room}", "en": "Room {room}"},
    "ev.online_rival_eat": {"zh": "对手 +{score}", "en": "Rival +{score}"},
    "ev.online_rival_strong": {
        "zh": "对手强化 +{score}",
        "en": "Rival boost +{score}",
    },
    "ev.online_strong": {"zh": "强化基 +{score}", "en": "Strong +{score}"},
    "ev.online_hazard": {"zh": "撞上 {name}！", "en": "Hit {name}!"},
    "pause.title_online": {"zh": "联机菜单", "en": "Online Menu"},
    "result.badge_online_win": {"zh": "联机胜利", "en": "ONLINE WIN"},
    "result.badge_online_lose": {"zh": "联机落败", "en": "ONLINE LOSS"},
    "result.badge_online_draw": {"zh": "联机平局", "en": "ONLINE DRAW"},
    "result.mode_online": {"zh": "联机对战", "en": "Online Battle"},
    "result.online_you": {"zh": "你（{role}）", "en": "You ({role})"},
    "result.online_rival": {"zh": "对手（{role}）", "en": "Rival ({role})"},
    "result.online_score_line": {
        "zh": "得分 {score} · 长度 {length}",
        "en": "Score {score} · Length {length}",
    },
    "result.online_win_line": {
        "zh": "你赢得了这场联机对战",
        "en": "You won this online match",
    },
    "result.online_lose_line": {
        "zh": "对手赢得了这场联机对战",
        "en": "Your rival won this online match",
    },
    "result.online_draw_line": {
        "zh": "双方同时出局且同分，平局收场",
        "en": "Both crashed with equal score: a draw",
    },
    "result.online_lobby": {"zh": "R 返回大厅", "en": "R: Back to Lobby"},
    "result.online_no_record": {
        "zh": "联机对战不计入最高分与成就",
        "en": "Online matches do not affect best scores or achievements",
    },
    "reason.rival": {"zh": "撞上对方蛇身", "en": "Hit the rival snake"},
    "reason.obstacle": {"zh": "撞上晶体障碍", "en": "Hit a crystal obstacle"},
    "reason.hazard": {"zh": "撞上接触危险品", "en": "Hit a contact hazard"},
    "reason.forfeit": {"zh": "认输或掉线", "en": "Forfeit or disconnect"},
    "reason.draw": {"zh": "双方同时出局且同分", "en": "Both crashed with equal score"},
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
