"""config_store 单元测试：配置合并、偏好校验、最高分存取与损坏回退。"""

from __future__ import annotations

import json
from pathlib import Path

from src.modules import config_store as cs


def test_load_settings_creates_default_file(tmp_path: Path) -> None:
    settings = cs.load_settings(tmp_path)
    path = cs.settings_path(tmp_path)
    assert path.exists()
    assert settings["display"]["cols"] == 36
    assert settings["gameplay"]["win_score"] == 30
    assert json.loads(path.read_text(encoding="utf-8"))["display"]["fps"] == 60
    # V1.1 新增默认配置
    assert settings["opponent"]["count"] == 2
    assert settings["opponent"]["move_interval"] == 0.24
    assert settings["hazards"]["max_active"] == 2
    assert set(settings["fh"]["kinds"]) == {"hf", "hcl", "hbr", "hi", "cl2"}
    assert set(settings["fh"]["spawn_weights"]) == set(settings["fh"]["kinds"])
    assert len(settings["groups"]) == 20
    assert len(cs.DEFAULT_RECIPE) == 12
    assert settings["hazards"]["cloud"] == {"cl2_consume": 5.0, "o2_slow": 0.75}


def test_load_settings_merges_partial_override(tmp_path: Path) -> None:
    path = cs.settings_path(tmp_path)
    path.write_text(json.dumps({"gameplay": {"win_score": 12}}), encoding="utf-8")
    settings = cs.load_settings(tmp_path)
    assert settings["gameplay"]["win_score"] == 12
    # 未覆盖的字段仍取默认值
    assert settings["gameplay"]["base_speed"] == 6.0
    assert "fps" in settings["display"]


def test_load_settings_recovers_corrupt_file(tmp_path: Path) -> None:
    path = cs.settings_path(tmp_path)
    path.write_text("{ not valid json", encoding="utf-8")
    settings = cs.load_settings(tmp_path)
    assert settings["display"]["width"] == 1280
    assert path.with_suffix(path.suffix + ".bak").exists()
    # 损坏文件已被默认配置重建
    assert json.loads(path.read_text(encoding="utf-8"))["display"]["width"] == 1280


def test_save_and_reload_settings(tmp_path: Path) -> None:
    settings = cs.load_settings(tmp_path)
    settings["audio"]["volume"] = 0.25
    cs.save_settings(settings, tmp_path)
    assert cs.load_settings(tmp_path)["audio"]["volume"] == 0.25


def test_load_profile_defaults_and_clamping(tmp_path: Path) -> None:
    profile = cs.load_profile(tmp_path)
    assert profile["language"] == "zh"
    assert profile["background"]["recipe"] == cs.DEFAULT_RECIPE
    assert profile["background"]["stars"] == 55

    raw = {
        "language": "fr",
        "muted": 1,
        "skin": "cu_aqua",
        "background": {
            "recipe": {"cuso4": 99, "pbi2": -3, "kmno4": "x"},
            "particles": 500,
            "stars": 500,
        },
    }
    cs.profile_path(tmp_path).write_text(json.dumps(raw), encoding="utf-8")
    profile = cs.load_profile(tmp_path)
    assert profile["language"] == "zh"
    assert profile["muted"] is True
    assert profile["skin"] == "cu_aqua"
    assert profile["background"]["recipe"]["cuso4"] == 5
    assert profile["background"]["recipe"]["pbi2"] == 0
    assert profile["background"]["recipe"]["kmno4"] == 0
    assert profile["background"]["particles"] == 80
    assert profile["background"]["stars"] == 80


def test_profile_migrates_legacy_v10_background(tmp_path: Path) -> None:
    legacy = {
        "skin": "cu_aqua",
        "background": {
            "recipe": {
                "cuso4": 1,
                "fecl3": 2,
                "kmno4": 0,
                "k2cr2o7": 0,
                "cocl2": 0,
                "pbi2": 3,
            },
            "particles": 30,
        },
    }
    cs.profile_path(tmp_path).write_text(json.dumps(legacy), encoding="utf-8")
    profile = cs.load_profile(tmp_path)
    bg = profile["background"]
    assert set(bg["recipe"]) == set(cs.DEFAULT_RECIPE)
    assert bg["recipe"]["cuso4"] == 1 and bg["recipe"]["pbi2"] == 3
    assert bg["recipe"]["cucl2"] == 0
    assert bg["particles"] == 30
    assert bg["stars"] == 55  # 旧存档缺少 stars 时补齐默认值并写回
    saved = json.loads(cs.profile_path(tmp_path).read_text(encoding="utf-8"))
    assert saved["background"]["stars"] == 55

    cs.profile_path(tmp_path).write_text(
        json.dumps({"background": {"recipe": {}, "particles": 0, "stars": "bad"}}),
        encoding="utf-8",
    )
    assert cs.load_profile(tmp_path)["background"]["stars"] == 55


def test_save_profile_roundtrip(tmp_path: Path) -> None:
    profile = cs.load_profile(tmp_path)
    profile["language"] = "en"
    profile["background"]["particles"] = 12
    cs.save_profile(profile, tmp_path)
    loaded = cs.load_profile(tmp_path)
    assert loaded["language"] == "en"
    assert loaded["background"]["particles"] == 12


def test_highscore_missing_and_corrupt(tmp_path: Path) -> None:
    assert cs.load_highscore(tmp_path) == 0
    cs.highscore_path(tmp_path).write_text("not json", encoding="utf-8")
    assert cs.load_highscore(tmp_path) == 0


def test_save_highscore_only_increases(tmp_path: Path) -> None:
    assert cs.save_highscore(14, tmp_path) == 14
    assert cs.load_highscore(tmp_path) == 14
    assert cs.save_highscore(9, tmp_path) == 14
    assert cs.save_highscore(21, tmp_path) == 21
    assert cs.load_highscore(tmp_path) == 21


def test_deep_merge_does_not_mutate_inputs() -> None:
    base = {"a": {"b": 1, "c": 2}, "d": 3}
    override = {"a": {"b": 9}}
    merged = cs.deep_merge(base, override)
    assert merged == {"a": {"b": 9, "c": 2}, "d": 3}
    assert base["a"]["b"] == 1
    merged["a"]["c"] = 100
    assert base["a"]["c"] == 2
