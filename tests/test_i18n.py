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
    for reason in ("wall", "self", "length", "explosion"):
        assert f"reason.{reason}" in TEXTS
