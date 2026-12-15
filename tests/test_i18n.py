"""i18n 单元测试：文本表完整性、翻译器与配置数据的键对齐。"""

from __future__ import annotations

from src.modules import achievements
from src.modules import chemistry as chem
from src.modules import config_store as cs
from src.modules.i18n import LANGS, TEXTS, Translator


def test_every_key_has_both_languages() -> None:
    symbols = {"mix.plus", "mix.minus", "ev.eat"}
    for key, entry in TEXTS.items():
        for lang in LANGS:
            assert entry.get(lang), f"缺少 {lang} 翻译: {key}"
        if key not in symbols:
            assert entry.get("zh") != entry.get("en"), f"中英未翻译: {key}"


def test_translator_lookup_and_format() -> None:
    tr = Translator("zh")
    assert tr.t("app.title") == "碳链"
    assert tr.t("hud.score", score=12) == "得分 12"
    assert tr.t("unknown.key") == "unknown.key"

    assert tr.toggle() == "en"
    assert tr.t("app.title") == "CARBON CHAIN"
    assert tr.t("hud.score", score=12) == "Score 12"
    assert tr.toggle() == "zh"


def test_translator_rejects_unknown_language() -> None:
    tr = Translator("xx")
    assert tr.lang == "zh"
    tr.set_language("en")
    assert tr.lang == "en"
    tr.set_language("klingon")
    assert tr.lang == "zh"


def test_config_ids_have_translations() -> None:
    for group_id in cs.DEFAULT_SETTINGS["groups"]:
        assert f"g.{group_id}" in TEXTS
    for strong_id in cs.DEFAULT_SETTINGS["strongs"]:
        assert f"g.{strong_id}" in TEXTS
    for skin in chem.SKINS:
        assert f"skin.{skin['id']}.name" in TEXTS
        assert f"skin.{skin['id']}.desc" in TEXTS
    for reagent in chem.REAGENTS:
        assert f"reagent.{reagent['id']}.name" in TEXTS
    for reason in ("wall", "self", "length", "explosion", "poison", "redox"):
        assert f"reason.{reason}" in TEXTS


def test_custom_difficulty_and_new_event_keys_have_translations() -> None:
    assert "custom" in cs.DIFFICULTY_CHOICES
    assert "custom" not in cs.DIFFICULTIES
    for knob in cs.CUSTOM_DEFAULTS:
        assert f"custom.{knob}" in TEXTS
    for key in (
        "skin.diff_custom",
        "skin.diff_desc_custom",
        "pause.diff_custom",
        "custom.title",
        "custom.subtitle",
        "custom.done",
        "custom.reset",
        "custom.hint",
        "hud.impurity",
        "ev.explode_he",
        "ev.explode_volatile",
        "ev.shatter",
        "ev.shatter_volatile",
        "ev.eat_drop",
        "ev.impurity",
        "ev.impurity_slow",
        "ev.catalyst_blocked",
    ):
        assert key in TEXTS
    assert set(cs.CUSTOM_DEFAULTS) == set(cs.CUSTOM_RANGES)


def test_five_system_keys_have_translations() -> None:
    for key in (
        "hud.toxicity",
        "hud.poison_mild",
        "hud.poison_severe",
        "hud.flammable",
        "hud.burning",
        "hud.fuse",
        "hud.crystallizing",
        "reason.poison",
        "ev.truncate",
        "ev.explode_peroxide",
        "ev.explode_azide",
        "ev.explode_fuel",
        "ev.gas_cl2",
        "ev.gas_smoke",
        "ev.gas_o2",
        "ev.gas_co2",
        "ev.gas_fuel",
        "ev.gas_br2",
        "ev.gas_so2",
        "ev.gas_h2s",
        "ev.gas_co",
        "ev.bitter_almond",
        "ev.boil",
        "ev.redox",
        "ev.poison_mild",
        "ev.poison_severe",
        "ev.poison_tick",
        "ev.fuse_start",
        "ev.fuse_disarm",
        "ev.chain",
        "ev.ignite",
        "ev.extinguish",
        "ev.sublimate",
        "ev.pool",
        "ev.corrode",
        "ev.crystal",
        "ev.dissolve",
        "ev.eat_crystal",
        "crystal.label",
        "fuse.peroxide",
        "fuse.azide",
        "g.PEROX",
        "g.AZIDO",
    ):
        assert key in TEXTS
    for rid in cs.DEFAULT_SETTINGS["reactions"]["kinds"]:
        assert f"combo.{rid}" in TEXTS
    for group_id in ("PEROX", "AZIDO"):
        assert f"g.{group_id}" in TEXTS
    # HUD 状态胶囊带 {sec} 占位符，飘字带数值占位符
    for key in ("hud.flammable", "hud.burning", "hud.fuse"):
        assert "{sec}" in TEXTS[key]["zh"] and "{sec}" in TEXTS[key]["en"]
    for key in ("ev.boil", "ev.poison_tick", "ev.corrode"):
        assert "{amount}" in TEXTS[key]["zh"] and "{amount}" in TEXTS[key]["en"]
    assert "{score}" in TEXTS["ev.chain"]["zh"] and "{score}" in TEXTS["ev.chain"]["en"]
    assert (
        "{count}" in TEXTS["ev.dissolve"]["zh"]
        and "{count}" in TEXTS["ev.dissolve"]["en"]
    )
    assert (
        "{score}" in TEXTS["ev.eat_crystal"]["zh"]
        and "{score}" in TEXTS["ev.eat_crystal"]["en"]
    )


def test_batch4_keys_placeholders_and_achievement_translations() -> None:
    for key in (
        "menu.lab",
        "g.N2",
        "g.AR",
        "g.ClO",
        "g.S2O8",
        "g.Na",
        "g.K",
        "g.Mg",
        "hud.level",
        "hud.stage",
        "hud.redox_shield",
        "hud.redox_shield_red",
        "hud.carbon_chain",
        "hud.inert",
        "level.lv1",
        "level.lv2",
        "level.lv3",
        "level.lv4",
        "level.lv5",
        "eq_quality.basic",
        "eq_quality.advanced",
        "eq_quality.precise",
        "ev.swallow",
        "ev.redox_shield_start",
        "ev.redox_shield_end",
        "ev.redox_backlash",
        "ev.stage_up",
        "ev.level_up",
        "ev.assembly",
        "ev.assembly_chain",
        "ev.inert",
        "ev.achievement",
        "toast.achievement",
        "reason.redox",
        "result.level",
        "result.credits",
        "result.achievements",
        "result.equations",
        "lab.title",
        "lab.tab_achievements",
        "lab.tab_equations",
        "lab.back",
        "lab.hint",
        "lab.locked",
        "lab.unlocked",
        "lab.progress",
        "lab.credits",
        "lab.ach_count",
        "lab.eq_count",
        "lab.codex_times",
        "lab.discovered",
        "lab.undiscovered",
        "lab.unknown_eq",
        "lab.cat_run",
        "lab.cat_source",
        "lab.cat_event",
        "lab.cat_cumulative",
        "lab.eq_score",
        "lab.eq_credit",
    ):
        assert key in TEXTS, key

    # 每个成就定义都有中英文标题与描述
    assert len(achievements.DEFINITIONS) == 27
    for definition in achievements.DEFINITIONS:
        assert f"ach.{definition.id}.title" in TEXTS, definition.id
        assert f"ach.{definition.id}.desc" in TEXTS, definition.id
    assert "g.ClO" in TEXTS and "g.S2O8" in TEXTS

    # 占位符在两种语言中保持一致
    placeholders = {
        "hud.level": ("{level}", "{title}"),
        "hud.stage": ("{stage}",),
        "hud.redox_shield": ("{label}", "{sec}"),
        "hud.redox_shield_red": ("{label}", "{sec}"),
        "hud.carbon_chain": ("{carbons}",),
        "ev.swallow": ("{ion}", "{score}"),
        "ev.redox_shield_start": ("{label}",),
        "ev.redox_backlash": ("{loss}", "{toxicity}"),
        "ev.stage_up": ("{stage}",),
        "ev.level_up": ("{level}", "{title}"),
        "ev.assembly": ("{text}", "{score}", "{credits}"),
        "ev.assembly_chain": ("{carbons}", "{stability}"),
        "ev.inert": ("{diluted}",),
        "ev.achievement": ("{title}",),
        "toast.achievement": ("{title}",),
        "lab.progress": ("{value}", "{target}"),
        "lab.credits": ("{credits}",),
        "lab.ach_count": ("{unlocked}", "{total}"),
        "lab.eq_count": ("{found}", "{total}"),
        "lab.codex_times": ("{count}",),
        "lab.eq_score": ("{score}",),
        "lab.eq_credit": ("{credits}",),
    }
    for key, tokens in placeholders.items():
        for lang in ("zh", "en"):
            text = TEXTS[key][lang]
            for token in tokens:
                assert token in text, f"{key}[{lang}] 缺少 {token}"

    # 新格式键实际可格式化
    zh = Translator("zh")
    assert zh.t("hud.level", level=3, title="合成技师") == "Lv.3 合成技师"
    assert zh.t("hud.stage", stage=4) == "无尽 · 第 4 阶"
    assert zh.t("ev.swallow", ion="Br", score=2) == "吞噬 Br！+2 增长"
    assert (
        zh.t("ev.assembly_chain", carbons=6, stability=94)
        == "稳定碳链 C6（稳定度 94%）"
    )
    en = Translator("en")
    assert (
        en.t("ev.redox_backlash", loss=3, toxicity="12")
        == "Redox backlash! -3 · toxicity +12"
    )
    assert en.t("lab.progress", value=2, target=5) == "Progress 2/5"


def test_batch5_keys_placeholders_and_formatting() -> None:
    for key in (
        "menu.sound_on",
        "menu.sound_off",
        "menu.music_on",
        "menu.music_off",
        "menu.music_volume",
        "osd.music_on",
        "osd.music_off",
        "osd.music_volume",
        "osd.sound_on",
        "osd.sound_off",
        "hud.medium_solid",
        "hud.medium_liquid",
        "hud.medium_gas",
        "ev.medium_to_solid",
        "ev.medium_to_liquid",
        "ev.medium_to_gas",
        "ev.obstacle_hit",
        "ev.obstacle_dissolve",
        "ev.eat_particle",
        "ev.opponent_eat_particle",
        "ev.gate_correct",
        "ev.gate_wrong",
        "ev.gate_penalty_hazard",
        "ev.gate_penalty_opponent",
        "ev.gate_penalty_none",
        "ev.gate_destroyed",
        "ev.gate_skip",
        "ev.gate_timeout",
        "ev.micro_detonate",
        "ev.opponent_split",
        "ev.opponent_regrow",
        "ion.VOL",
        "quiz.eq_prompt",
        "quiz.hint",
        "quiz.time_left",
        "quiz.skip",
        "upgrade.title",
        "upgrade.grow.title",
        "upgrade.grow.desc",
        "upgrade.speed.title",
        "upgrade.speed.desc",
        "upgrade.slow.title",
        "upgrade.slow.desc",
        "upgrade.maxed",
        "upgrade.hint",
        "ev.upgrade_grow",
        "ev.upgrade_speed",
        "ev.upgrade_slow",
    ):
        assert key in TEXTS, key
    for i in range(1, 15):
        for suffix in (".q", ".a", ".b", ".c"):
            assert f"quiz.p{i}{suffix}" in TEXTS, f"quiz.p{i}{suffix}"
    assert TEXTS["ion.VOL"]["zh"] == "微粒"

    placeholders = {
        "hud.medium_solid": ("{count}",),
        "ev.obstacle_dissolve": ("{count}",),
        "ev.eat_particle": ("{score}",),
        "ev.gate_correct": ("{grow}", "{score}"),
        "ev.gate_wrong": ("{penalty}",),
        "ev.opponent_split": ("{count}",),
        "ev.opponent_regrow": ("{remaining}",),
        "quiz.eq_prompt": ("{lhs}",),
        "quiz.time_left": ("{seconds}",),
        "upgrade.grow.desc": ("{segments}",),
        "upgrade.speed.desc": ("{percent}", "{stacks}", "{max}"),
        "upgrade.slow.desc": ("{percent}", "{stacks}", "{max}"),
        "ev.upgrade_grow": ("{grow}",),
        "ev.upgrade_speed": ("{percent}", "{stacks}"),
        "ev.upgrade_slow": ("{percent}", "{stacks}"),
        "osd.music_volume": ("{percent}",),
        "menu.music_volume": ("{percent}",),
    }
    for key, tokens in placeholders.items():
        for lang in ("zh", "en"):
            text = TEXTS[key][lang]
            for token in tokens:
                assert token in text, f"{key}[{lang}] 缺少 {token}"

    zh = Translator("zh")
    assert zh.t("hud.medium_solid", count=12) == "固相 · 障碍 12"
    assert zh.t("osd.music_volume", percent=60) == "音乐音量 60%"
    assert zh.t("quiz.eq_prompt", lhs="K + Cl") == "K + Cl → ？"
    assert zh.t("ev.gate_correct", grow=2, score=6) == "答对！+2 节 +6 分"
    assert zh.t("quiz.time_left", seconds="12.5") == "剩余 12.5 秒"
    assert zh.t("upgrade.speed.desc", percent=10, stacks=1, max=3) == (
        "玩家移速 +10%（1/3 层）"
    )
    en = Translator("en")
    assert en.t("osd.music_on") == "Music: On"
    assert en.t("ev.opponent_regrow", remaining=3) == "Rival regrowing (3 left)"
