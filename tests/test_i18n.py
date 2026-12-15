"""i18n 单元测试：文本表完整性、翻译器与配置数据的键对齐。"""

from __future__ import annotations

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
    for reason in ("wall", "self", "length", "explosion", "poison"):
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
