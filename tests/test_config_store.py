"""config_store 单元测试：配置合并、偏好校验、最高分存取与损坏回退。"""

from __future__ import annotations

import copy
import json
from pathlib import Path

from src.modules import config_store as cs


def test_load_settings_creates_default_file(tmp_path: Path) -> None:
    settings = cs.load_settings(tmp_path)
    path = cs.settings_path(tmp_path)
    assert path.exists()
    assert settings["display"]["cols"] == 72
    assert settings["display"]["rows"] == 46
    # 第六轮：世界变大后用跟随镜头，可视窗口仍是原来的画面尺度
    assert settings["display"]["view_cols"] == 36
    assert settings["display"]["view_rows"] == 22
    assert settings["episodes"]["enabled"] is True
    assert settings["episodes"]["first_delay"] == 8.0
    assert settings["gameplay"]["win_score"] == 30
    assert json.loads(path.read_text(encoding="utf-8"))["display"]["fps"] == 60
    # V1.1 新增默认配置
    assert settings["opponent"]["count"] == 4
    assert settings["opponent"]["move_interval"] == 0.15
    assert settings["opponent"]["turn_inertia"] == 2
    assert settings["gameplay"]["blast_scale"] == 1.0
    assert settings["hazards"]["max_active"] == 4
    assert settings["hazards"]["weights"]["he"] == 5
    assert settings["hazards"]["he"]["warning"] == 1.2
    assert settings["hazards"]["he"]["radius"] == 2.0
    assert settings["hazards"]["he"]["temp"] == 10.0
    assert settings["hazards"]["he"]["impurity_count"] == 3
    drop = settings["opponent"]["drop"]
    assert drop["safe_score"] == 1 and drop["safe_grow"] == 1
    assert drop["volatile_score"] == 2 and drop["volatile_fuse"] == 1.8
    assert drop["volatile_radius"] == 1.3
    assert set(settings["fh"]["kinds"]) == {"hf", "hcl", "hbr", "hi", "cl2"}
    assert set(settings["fh"]["spawn_weights"]) == set(settings["fh"]["kinds"])
    assert len(cs.DEFAULT_RECIPE) == 12
    assert settings["hazards"]["cloud"] == {"cl2_consume": 5.0, "o2_slow": 0.75}
    # 难度预设：三档齐全，顶层 ai_level 为无预设时的旧版回退
    assert (
        set(settings["difficulties"])
        == set(cs.DIFFICULTIES)
        == {
            "easy",
            "normal",
            "hard",
        }
    )
    assert "custom" not in settings["difficulties"]
    assert cs.DIFFICULTY_CHOICES == ("easy", "normal", "hard", "custom")
    assert settings["opponent"]["ai_level"] == 2
    assert settings["difficulties"]["normal"]["opponent"]["ai_level"] == 2


def test_difficulty_presets_cover_dimensions_and_scale(tmp_path: Path) -> None:
    settings = cs.load_settings(tmp_path)
    diffs = settings["difficulties"]
    for name in cs.DIFFICULTIES:
        preset = diffs[name]
        assert set(preset) == {"gameplay", "opponent", "hazards", "fh", "medium"}
        assert set(preset["hazards"]["weights"]) == set(settings["hazards"]["weights"])
        assert set(preset["fh"]["spawn_weights"]) == set(settings["fh"]["kinds"])
        assert "ai_level" in preset["opponent"]
    easy, normal, hard = diffs["easy"], diffs["normal"], diffs["hard"]
    # 玩家速度：轻松 < 标准 < 挑战
    assert easy["gameplay"]["base_speed"] < normal["gameplay"]["base_speed"]
    assert normal["gameplay"]["base_speed"] < hard["gameplay"]["base_speed"]
    assert easy["gameplay"]["max_speed"] < normal["gameplay"]["max_speed"]
    assert normal["gameplay"]["max_speed"] < hard["gameplay"]["max_speed"]
    assert easy["gameplay"]["speed_step_every"] > normal["gameplay"]["speed_step_every"]
    assert normal["gameplay"]["speed_step_every"] > hard["gameplay"]["speed_step_every"]
    # 对手蛇：数量轻松 < 标准 < 挑战；移速轻松 < 标准 < 挑战（间隔越大越慢）；
    # 转向惯性三档一致为正；AI 1 / 2 / 3 级
    assert [
        easy["opponent"]["count"],
        normal["opponent"]["count"],
        hard["opponent"]["count"],
    ] == [5, 7, 10]
    assert [
        easy["opponent"]["move_interval"],
        normal["opponent"]["move_interval"],
        hard["opponent"]["move_interval"],
    ] == [0.22, 0.15, 0.11]
    assert [
        easy["opponent"]["turn_inertia"],
        normal["opponent"]["turn_inertia"],
        hard["opponent"]["turn_inertia"],
    ] == [2, 2, 2]
    assert [
        easy["opponent"]["ai_level"],
        normal["opponent"]["ai_level"],
        hard["opponent"]["ai_level"],
    ] == [1, 2, 3]
    # 高能结合（he）权重：轻松 < 标准 < 挑战
    assert (
        easy["hazards"]["weights"]["he"]
        < normal["hazards"]["weights"]["he"]
        < hard["hazards"]["weights"]["he"]
    )
    # 危险品与成对反应：上限、初始数量递增，刷新间隔递减
    assert [
        easy["hazards"]["max_active"],
        normal["hazards"]["max_active"],
        hard["hazards"]["max_active"],
    ] == [3, 4, 5]
    assert [
        easy["hazards"]["initial"],
        normal["hazards"]["initial"],
        hard["hazards"]["initial"],
    ] == [2, 3, 4]
    assert easy["hazards"]["spawn_interval"] > normal["hazards"]["spawn_interval"]
    assert normal["hazards"]["spawn_interval"] > hard["hazards"]["spawn_interval"]
    assert [
        easy["fh"]["initial_pairs"],
        normal["fh"]["initial_pairs"],
        hard["fh"]["initial_pairs"],
    ] == [1, 2, 3]
    assert easy["fh"]["respawn_delay"] > normal["fh"]["respawn_delay"]
    assert normal["fh"]["respawn_delay"] > hard["fh"]["respawn_delay"]
    # 高危危险品权重：轻松减半、挑战 +50%；轻松偏温和（Na2O2 高于 NG）
    assert easy["hazards"]["weights"]["ng"] == normal["hazards"]["weights"]["ng"] // 2
    assert easy["hazards"]["weights"]["na2o2"] > easy["hazards"]["weights"]["ng"]
    assert hard["hazards"]["weights"]["ng"] > normal["hazards"]["weights"]["ng"]
    assert hard["hazards"]["weights"]["mn2o7"] > normal["hazards"]["weights"]["mn2o7"]
    assert hard["hazards"]["weights"]["cro3"] > normal["hazards"]["weights"]["cro3"]
    # 成对反应权重：轻松偏制氯气，挑战偏爆炸类
    assert easy["fh"]["spawn_weights"]["cl2"] > easy["fh"]["spawn_weights"]["hf"]
    assert hard["fh"]["spawn_weights"]["hf"] > hard["fh"]["spawn_weights"]["cl2"]
    assert hard["fh"]["spawn_weights"]["hcl"] > hard["fh"]["spawn_weights"]["cl2"]


def test_five_system_defaults_present(tmp_path: Path) -> None:
    """第三批五套系统（组合反应/中毒/延迟引信/易燃燃烧/三态相变结晶）默认配置齐全。"""
    settings = cs.load_settings(tmp_path)
    hazards = settings["hazards"]
    assert hazards["weights"]["dryice"] == 4
    assert hazards["weights"]["br2"] == 3
    assert hazards["weights"]["fuel"] == 4
    assert hazards["weights"]["toxic"] == 3
    assert hazards["dryice"]["life"] == 18.0
    assert hazards["dryice"]["cloud_radius"] == 2.0
    assert hazards["dryice"]["cloud_ttl"] == 2.5
    assert hazards["dryice"]["extinguish_radius"] == 2.5
    assert hazards["dryice"]["melt_temp"] == 60.0
    assert hazards["br2"]["warning"] == 1.0
    assert hazards["br2"]["pool_start_radius"] == 0.8
    assert hazards["br2"]["pool_radius"] == 1.8
    assert hazards["br2"]["pool_spread_time"] == 1.5
    assert hazards["br2"]["pool_ttl"] == 8.0
    assert hazards["br2"]["corrode_interval"] == 0.5
    assert hazards["br2"]["toxicity_per_sec"] == 8.0
    assert hazards["br2"]["vapor_radius"] == 2.2
    assert hazards["br2"]["vapor_ttl"] == 2.8
    assert hazards["br2"]["vapor_temp"] == 50.0
    assert hazards["fuel"]["warning"] == 1.0
    assert hazards["fuel"]["cloud_radius"] == 2.2
    assert hazards["fuel"]["cloud_ttl"] == 4.0
    assert hazards["fuel"]["ignite_delay"] == 0.3
    assert hazards["fuel"]["blast_factor"] == 0.9
    assert hazards["fuel"]["tier"] == 1
    assert hazards["fuel"]["temp"] == 6.0
    assert hazards["fuel"]["fire_radius"] == 1.6
    assert hazards["fuel"]["fire_ttl"] == 1.8
    assert hazards["toxic"] == {
        "warning": 1.0,
        "cloud_radius": 2.2,
        "cloud_ttl": 3.2,
        "drift": 0.25,
    }

    reactions = settings["reactions"]
    assert reactions["window"] == 4.0
    assert reactions["max_recent"] == 24
    kinds = reactions["kinds"]
    assert set(kinds) == {
        "kcl",
        "nacl",
        "neutralize",
        "methanol",
        "ethanol",
        "nitrobenzene",
        "redox",
    }
    assert kinds["kcl"]["pairs"] == [["K", "Cl"]]
    assert kinds["kcl"]["score"] == 5
    assert kinds["kcl"]["shield"] is True and kinds["kcl"]["shield_bonus"] == 3
    assert kinds["kcl"]["conc"] == 20.0
    assert kinds["nacl"]["pairs"] == [["Na", "Cl"]] and kinds["nacl"]["conc"] == 12.0
    assert kinds["neutralize"]["pairs"] == [
        ["COOH", "NH2"],
        ["SO3H", "NH2"],
        ["PO3H2", "NH2"],
    ]
    assert kinds["neutralize"]["temp"] == 4.0
    assert kinds["neutralize"]["pressure"] == -10.0
    assert kinds["neutralize"]["conc"] == 10.0
    assert kinds["neutralize"]["boil_temp"] == 60.0
    assert kinds["neutralize"]["boil_temp_extra"] == 6.0
    assert kinds["neutralize"]["boil_tail_loss"] == 1
    assert kinds["methanol"]["pairs"] == [["CH3", "OH"]]
    assert kinds["methanol"]["toxicity"] == 20.0
    assert kinds["ethanol"]["pairs"] == [["C2H5", "OH"]]
    assert kinds["ethanol"]["flammable"] == 6.0
    assert kinds["nitrobenzene"]["pairs"] == [["C6H5", "NO2"]]
    assert kinds["nitrobenzene"]["toxicity"] == 25.0
    assert kinds["redox"]["pairs"] == [
        ["CHO", "MnO4"],
        ["C2H3", "MnO4"],
        ["SH", "MnO4"],
    ]
    assert kinds["redox"]["toxicity"] == -10.0

    tox = settings["toxicity"]
    assert tox["max"] == 100.0 and tox["start"] == 0.0
    assert tox["decay_per_sec"] == 1.0
    assert tox["mild_threshold"] == 40.0 and tox["mild_slow"] == 0.85
    assert tox["severe_threshold"] == 70.0 and tox["severe_interval"] == 2.0
    assert tox["severe_tail_loss"] == 1
    assert tox["cloud_per_sec"] == 8.0 and tox["cloud_slow"] == 0.85
    assert tox["buf_relief"] == 30.0
    assert tox["group_deltas"] == {"CN": 12.0, "SH": 10.0, "NO2": 8.0, "C6H5": 10.0}
    assert set(tox["toxic_gases"]) == {"cl2", "so2", "h2s", "co", "br2"}

    delayed = settings["delayed"]
    assert delayed["peroxide"] == {
        "fuse": 3.0,
        "radius": 2.0,
        "temp": 4.0,
        "smoke_radius": 1.6,
        "smoke_ttl": 1.4,
    }
    assert delayed["azide"] == {
        "fuse": 2.2,
        "radius": 2.4,
        "temp": 6.0,
        "smoke_radius": 2.0,
        "smoke_ttl": 1.6,
    }
    assert delayed["chain_delay"] == 0.3 and delayed["chain_score"] == 2

    assert settings["flammable"] == {
        "speed_mult": 1.1,
        "burn_duration": 5.0,
        "burn_interval": 1.0,
        "burn_tail_loss": 1,
        "o2_burn_factor": 0.5,
    }

    phase = settings["phase"]
    assert phase["conc_max"] == 100.0 and phase["conc_start"] == 0.0
    assert phase["decay_per_sec"] == 0.4
    assert phase["limit_base"] == 30.0 and phase["limit_per_temp"] == 0.7
    assert phase["crystal_interval"] == 3.0 and phase["crystal_max"] == 4
    assert phase["crystal_score"] == 3 and phase["crystal_grow"] == 1
    assert phase["crystal_conc"] == 8.0 and phase["dissolve_margin"] == 8.0
    assert phase["drop_conc"] == 5.0 and phase["co2_slow"] == 0.8

    groups = settings["groups"]
    assert len(groups) == 24
    assert groups["N2"]["attach"] == "inert" and groups["N2"]["effect"] == "inert"
    assert groups["AR"]["attach"] == "inert" and groups["AR"]["score"] == 1
    assert "inert" not in groups["N2"]  # 惰性气体不带温度/压强/毒性增益
    assert settings["spawn"]["food_weights"]["N2"] == 5
    assert settings["spawn"]["food_weights"]["AR"] == 4
    assert settings["audio"] == {"volume": 0.6, "music_volume": 0.35}
    assert settings["endless"]["stage_score"] == 25
    assert settings["endless"]["max_stage"] == 6
    assert settings["endless"]["speed_mult_per_stage"] == 0.06
    assert set(settings["endless"]["active_oxidizers"]) == {
        "act_MnO4",
        "act_Cr2O7",
        "ClO",
        "S2O8",
    }
    assert set(settings["endless"]["active_reducers"]) == {
        "act_Na",
        "act_K",
        "Mg",
        "S2",
        "SO3",
    }
    assert len(settings["equations"]) == 12
    assert sum(1 for eq in settings["equations"] if eq.get("assembly")) == 5
    assert set(settings["levels"]) == {"lv2", "lv3", "lv4", "lv5"}
    assert settings["assembly"]["chain_tiers"] == [4, 6, 8]
    assert settings["assembly"]["stability_threshold"] == 0.6
    assert settings["redox_shield"]["duration"] == 8.0
    assert settings["inert"]["gases"] == ["N2", "AR"]
    assert settings["inert"]["pressure_decay_per_sec"] == 2.0
    assert groups["PEROX"]["effect"] == "peroxide" and groups["PEROX"]["grow"] == 0
    assert groups["AZIDO"]["effect"] == "azide" and groups["AZIDO"]["grow"] == 0
    assert groups["PEROX"]["score"] == 2 and groups["AZIDO"]["score"] == 4
    weights = settings["spawn"]["food_weights"]
    assert weights["PEROX"] == 3 and weights["AZIDO"] == 2
    # 难度预设同样为新危险品准备了权重（三档齐全）
    for name in cs.DIFFICULTIES:
        preset_weights = settings["difficulties"][name]["hazards"]["weights"]
        assert set(preset_weights) == set(hazards["weights"])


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
    assert profile["mode"] == "goal"
    assert profile["difficulty"] == "normal"
    assert profile["control_mode"] == "arrows"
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


def test_profile_mode_and_control_validation(tmp_path: Path) -> None:
    raw = {"mode": "boss", "control_mode": "joystick", "difficulty": "nightmare"}
    cs.profile_path(tmp_path).write_text(json.dumps(raw), encoding="utf-8")
    profile = cs.load_profile(tmp_path)
    assert profile["mode"] == "goal"
    assert profile["control_mode"] == "arrows"
    assert profile["difficulty"] == "normal"
    saved = json.loads(cs.profile_path(tmp_path).read_text(encoding="utf-8"))
    assert saved["mode"] == "goal" and saved["control_mode"] == "arrows"
    assert saved["difficulty"] == "normal"
    # 缺少 custom 时补齐默认自定义参数并写回
    assert profile["custom"] == cs.CUSTOM_DEFAULTS
    assert saved["custom"] == cs.CUSTOM_DEFAULTS

    raw = {"mode": "endless", "control_mode": "mouse", "difficulty": "hard"}
    cs.profile_path(tmp_path).write_text(json.dumps(raw), encoding="utf-8")
    profile = cs.load_profile(tmp_path)
    assert profile["mode"] == "endless"
    assert profile["control_mode"] == "mouse"
    assert profile["difficulty"] == "hard"

    # 自定义难度是合法选项，越界参数会被收敛后保留
    raw = {"difficulty": "custom", "custom": {"player_speed": 99, "opponent_count": 0}}
    cs.profile_path(tmp_path).write_text(json.dumps(raw), encoding="utf-8")
    profile = cs.load_profile(tmp_path)
    assert profile["difficulty"] == "custom"
    assert profile["custom"]["player_speed"] == 12.0
    assert profile["custom"]["opponent_count"] == 1
    assert profile["custom"]["opponent_interval"] == 0.15


def test_sanitize_custom_clamps_rounds_and_repairs() -> None:
    defaults = cs.sanitize_custom(None)
    assert defaults == cs.CUSTOM_DEFAULTS
    assert cs.sanitize_custom("bad") == cs.CUSTOM_DEFAULTS
    assert cs.sanitize_custom([]) == cs.CUSTOM_DEFAULTS

    raw = {
        "player_speed": 100.0,  # 上界 12.0
        "opponent_interval": 0.019,  # 下界 0.10
        "opponent_count": 99,  # 上界 12
        "opponent_inertia": -3,  # 下界 0
        "opponent_ai": 2.4,  # 取整 2
        "blast_scale": 0.567,  # 一位小数 0.6
        "hazard_max": 1,
        "hazard_initial": 5,  # 不得超过 hazard_max
        "pair_max": 0,
        "pair_initial": 3,  # 不得超过 pair_max
        "food_target": "oops",  # 非数字 → 默认 8
        "strong_target": float("nan"),  # 非有限数 → 默认 4
    }
    clean = cs.sanitize_custom(raw)
    assert clean["player_speed"] == 12.0
    assert clean["opponent_interval"] == 0.10
    assert clean["opponent_count"] == 12
    assert clean["opponent_inertia"] == 0
    assert clean["opponent_ai"] == 2
    assert clean["blast_scale"] == 0.6
    assert clean["hazard_max"] == 1 and clean["hazard_initial"] == 1
    assert clean["pair_max"] == 0 and clean["pair_initial"] == 0
    assert clean["food_target"] == 8
    assert clean["strong_target"] == 4

    # 全部为整数类型的旋钮输出 int，浮点旋钮保留相应精度
    assert isinstance(clean["opponent_count"], int)
    assert isinstance(clean["opponent_interval"], float)
    assert cs.sanitize_custom({"opponent_interval": 0.187})["opponent_interval"] == 0.19
    assert cs.sanitize_custom({"player_speed": 7.46})["player_speed"] == 7.5


def test_custom_overrides_map_knobs_to_config_sections(tmp_path: Path) -> None:
    settings = cs.load_settings(tmp_path)
    base = cs.deep_merge(settings, settings["difficulties"]["normal"])
    custom = {
        "player_speed": 9.5,
        "opponent_interval": 0.12,
        "opponent_count": 5,
        "opponent_inertia": 1,
        "opponent_ai": 2,
        "blast_scale": 1.6,
        "hazard_max": 4,
        "hazard_initial": 3,
        "pair_max": 3,
        "pair_initial": 2,
        "food_target": 10,
        "strong_target": 6,
    }
    override = cs.custom_overrides(custom, base)
    assert override["gameplay"]["base_speed"] == 9.5
    assert override["gameplay"]["max_speed"] == 14.0
    assert override["gameplay"]["blast_scale"] == 1.6
    assert override["opponent"] == {
        "count": 5,
        "move_interval": 0.12,
        "turn_inertia": 1,
        "ai_level": 2,
    }
    assert override["hazards"] == {"max_active": 4, "initial": 3}
    assert override["fh"] == {"max_pairs": 3, "initial_pairs": 2}
    assert override["spawn"] == {"food_target": 10, "strong_target": 6}
    # 玩家速度高于基础 max_speed 时上限随之抬高，避免被上限截断
    fast = cs.custom_overrides({"player_speed": 12.0}, base)
    assert fast["gameplay"]["max_speed"] == 14.0
    slow_base = copy.deepcopy(base)
    slow_base["gameplay"]["max_speed"] = 10.0
    assert (
        cs.custom_overrides({"player_speed": 12.0}, slow_base)["gameplay"]["max_speed"]
        == 12.0
    )
    # initial 不得超过 max
    clamped = cs.custom_overrides({"hazard_max": 2, "hazard_initial": 5}, base)
    assert clamped["hazards"] == {"max_active": 2, "initial": 2}
    # 不修改传入的 base
    assert base["gameplay"]["base_speed"] == 6.0
    assert base["opponent"]["count"] == 7
    # 自定义 AI 等级上限为 3（Lv.3）
    assert cs.CUSTOM_RANGES["opponent_ai"] == (0, 3, 1)
    assert cs.sanitize_custom({"opponent_ai": 9})["opponent_ai"] == 3
    assert cs.sanitize_custom({"opponent_ai": 3})["opponent_ai"] == 3


def test_profile_migrates_legacy_without_difficulty(tmp_path: Path) -> None:
    legacy = {"skin": "cu_aqua", "mode": "endless", "control_mode": "wasd"}
    cs.profile_path(tmp_path).write_text(json.dumps(legacy), encoding="utf-8")
    profile = cs.load_profile(tmp_path)
    assert profile["difficulty"] == "normal"
    assert profile["mode"] == "endless" and profile["control_mode"] == "wasd"
    saved = json.loads(cs.profile_path(tmp_path).read_text(encoding="utf-8"))
    assert saved["difficulty"] == "normal"


def test_save_profile_roundtrip(tmp_path: Path) -> None:
    profile = cs.load_profile(tmp_path)
    profile["language"] = "en"
    profile["mode"] = "endless"
    profile["difficulty"] = "easy"
    profile["control_mode"] = "wasd"
    profile["background"]["particles"] = 12
    cs.save_profile(profile, tmp_path)
    loaded = cs.load_profile(tmp_path)
    assert loaded["language"] == "en"
    assert loaded["mode"] == "endless"
    assert loaded["difficulty"] == "easy"
    assert loaded["control_mode"] == "wasd"
    assert loaded["background"]["particles"] == 12


def test_highscore_missing_and_corrupt(tmp_path: Path) -> None:
    assert cs.load_highscores(tmp_path) == {"goal": 0, "endless": 0}
    cs.highscore_path(tmp_path).write_text("not json", encoding="utf-8")
    assert cs.load_highscores(tmp_path) == {"goal": 0, "endless": 0}


def test_save_highscore_per_mode_only_increases(tmp_path: Path) -> None:
    assert cs.save_highscore(14, tmp_path) == {"goal": 14, "endless": 0}
    assert cs.save_highscore(9, tmp_path, mode="goal") == {"goal": 14, "endless": 0}
    assert cs.save_highscore(21, tmp_path, mode="endless") == {
        "goal": 14,
        "endless": 21,
    }
    assert cs.save_highscore(30, tmp_path) == {"goal": 30, "endless": 21}
    assert cs.load_highscores(tmp_path) == {"goal": 30, "endless": 21}
    saved = json.loads(cs.highscore_path(tmp_path).read_text(encoding="utf-8"))
    assert saved == {"goal": 30, "endless": 21}


def test_highscore_migrates_legacy_single_score(tmp_path: Path) -> None:
    cs.highscore_path(tmp_path).write_text('{"high_score": 18}', encoding="utf-8")
    assert cs.load_highscores(tmp_path) == {"goal": 18, "endless": 18}
    assert cs.save_highscore(25, tmp_path, mode="goal") == {"goal": 25, "endless": 18}
    saved = json.loads(cs.highscore_path(tmp_path).read_text(encoding="utf-8"))
    assert saved == {"goal": 25, "endless": 18}
    # 损坏的单项回退 0，其余保留
    cs.highscore_path(tmp_path).write_text(
        '{"goal": "x", "endless": 7}', encoding="utf-8"
    )
    assert cs.load_highscores(tmp_path) == {"goal": 0, "endless": 7}


def test_deep_merge_does_not_mutate_inputs() -> None:
    base = {"a": {"b": 1, "c": 2}, "d": 3}
    override = {"a": {"b": 9}}
    merged = cs.deep_merge(base, override)
    assert merged == {"a": {"b": 9, "c": 2}, "d": 3}
    assert base["a"]["b"] == 1
    merged["a"]["c"] = 100
    assert base["a"]["c"] == 2


def test_profile_music_on_default_and_validation(tmp_path: Path) -> None:
    profile = cs.load_profile(tmp_path)
    assert profile["music_on"] is True
    saved = json.loads(cs.profile_path(tmp_path).read_text(encoding="utf-8"))
    assert saved["music_on"] is True

    # 关闭音乐后保存并重读：保留 False，且不回退成默认 True
    profile["music_on"] = False
    cs.save_profile(profile, tmp_path)
    reloaded = cs.load_profile(tmp_path)
    assert reloaded["music_on"] is False
    saved = json.loads(cs.profile_path(tmp_path).read_text(encoding="utf-8"))
    assert saved["music_on"] is False

    # 旧版偏好缺少 music_on 时补默认 True 并写回
    legacy = {"language": "en", "muted": False}
    cs.profile_path(tmp_path).write_text(json.dumps(legacy), encoding="utf-8")
    migrated = cs.load_profile(tmp_path)
    assert migrated["music_on"] is True
    saved = json.loads(cs.profile_path(tmp_path).read_text(encoding="utf-8"))
    assert saved["music_on"] is True

    # 非布尔假值归一化为布尔 False
    cs.profile_path(tmp_path).write_text(json.dumps({"music_on": 0}), encoding="utf-8")
    assert cs.load_profile(tmp_path)["music_on"] is False


def test_achievements_storage_roundtrip_and_recovery(tmp_path: Path) -> None:
    path = cs.achievements_path(tmp_path)
    assert path == tmp_path / "achievements.json"

    state = cs.load_achievements(tmp_path)
    assert path.exists()
    assert state["unlocked"] == {}
    assert state["codex"] == {}
    assert state["certs"] == {}
    assert state["counters"]["runs"] == 0
    assert set(state["counters"]) == {
        "runs",
        "total_food",
        "total_equations",
        "total_credits",
        "total_score",
        "best_score",
        "best_length",
        "best_level",
        "endless_best_stage",
        "best_carbon_chain",
    }

    state["unlocked"]["score_10"] = "2026-01-02T03:04:05+00:00"
    state["counters"]["runs"] = 3
    state["counters"]["total_score"] = 40
    state["counters"]["best_score"] = 27
    state["codex"]["kcl"] = 2
    state["certs"]["trainee"] = {
        "rank": 1,
        "date": "2026-01-02",
        "no": "CC-2026-01",
    }
    cs.save_achievements(state, tmp_path)
    assert cs.load_achievements(tmp_path) == state

    # 未知字段 / 非法计数 / 未知成就 id 在读取时被清理并写回
    dirty = {
        "unlocked": {"score_10": 123, "not_an_achievement": "x", 7: "y"},
        "counters": {"runs": "4", "best_score": None, "total_food": -5, "junk": 9},
        "codex": {"kcl": "3", "bad": "x", "neg": -1, "zero": 0},
        "certs": {"ghost": {"rank": 1, "date": "x", "no": "y"}},
        "extra": True,
    }
    path.write_text(json.dumps(dirty), encoding="utf-8")
    cleaned = cs.load_achievements(tmp_path)
    assert cleaned["unlocked"] == {"score_10": "123"}
    assert cleaned["counters"]["runs"] == 4
    assert cleaned["counters"]["best_score"] == 0
    assert cleaned["counters"]["total_food"] == 0
    # score_10 已解锁 → 旧档 total_score 按曲线折算为 10
    assert cleaned["counters"]["total_score"] == 10
    assert "junk" not in cleaned["counters"]
    assert cleaned["codex"] == {"kcl": 3}
    assert cleaned["certs"] == {}
    assert "extra" not in cleaned
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved == cleaned
    assert "not_an_achievement" not in saved["unlocked"]

    # 损坏 JSON 回退为空存档并落盘
    path.write_text("{broken json", encoding="utf-8")
    recovered = cs.load_achievements(tmp_path)
    assert recovered["unlocked"] == {}
    assert recovered["codex"] == {}
    assert recovered["counters"]["runs"] == 0
    stored = json.loads(path.read_text(encoding="utf-8"))
    assert stored == recovered

    # 非对象 JSON（列表）同样回退
    path.write_text("[1, 2, 3]", encoding="utf-8")
    recovered2 = cs.load_achievements(tmp_path)
    assert recovered2["unlocked"] == {}
    assert recovered2["codex"] == {}
    assert json.loads(path.read_text(encoding="utf-8")) == recovered2


def test_batch5_medium_and_upgrades_defaults_and_presets(tmp_path: Path) -> None:
    settings = cs.load_settings(tmp_path)
    medium = settings["medium"]
    assert medium["enabled"] is True
    assert medium["solid_duration"] == 50.0 and medium["liquid_duration"] == 60.0
    assert medium["time_scale_max_extra"] == 1.5 and medium["time_scale_cap"] == 2.5
    assert (
        medium["solid_speed_player"],
        medium["solid_speed_opponent"],
    ) == (0.9, 0.75)
    assert (
        medium["liquid_speed_player"],
        medium["liquid_speed_opponent"],
    ) == (1.0, 1.0)
    assert (medium["gas_speed_player"], medium["gas_speed_opponent"]) == (0.85, 1.0)
    assert medium["particle_target"] == 10 and medium["particle_score"] == 1
    assert medium["fog_radius"] == 7.0 and medium["fog_fade"] == 1.5
    # 第四轮：迷雾暗角与相变进程（上限 = solid + liquid = 110，事件可加速）
    assert medium["fog_vignette"] == 64
    assert medium["progress_grow_every"] == 4
    assert medium["progress_grow_bonus"] == 1.5
    assert medium["progress_cut_bonus"] == 2.0
    assert medium["progress_kill_bonus"] == 4.0
    assert medium["progress_reaction_bonus"] == 2.0
    assert medium["micro_fuse_liquid"] == 6.0 and medium["micro_fuse_gas"] == 3.0
    assert medium["micro_blast_radius"] == 1.6 and medium["micro_blast_tier"] == 1
    assert medium["micro_blast_temp"] == 4.0
    assert medium["split_min_length"] == 3 and medium["split_max_extra"] == 3
    assert medium["regrow_delay"] == 4.0
    upgrades = settings["upgrades"]
    assert upgrades["grow_segments"] == 2
    assert upgrades["speed_bonus"] == 0.10 and upgrades["speed_max_stacks"] == 3
    assert upgrades["slow_interval_bonus"] == 0.15 and upgrades["slow_max_stacks"] == 2
    # 难度预设：障碍数量轻松 < 标准 < 挑战；答题墙 1 / 1 / 2
    diffs = settings["difficulties"]
    assert [
        diffs[name]["medium"]["obstacle_count"] for name in ("easy", "normal", "hard")
    ] == [8, 12, 16]
    assert [
        diffs[name]["medium"]["gate_count"] for name in ("easy", "normal", "hard")
    ] == [1, 1, 2]
    # 旧版配置文件缺少新节时按默认值补齐并写回
    path = cs.settings_path(tmp_path)
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw.pop("medium", None)
    raw.pop("upgrades", None)
    path.write_text(json.dumps(raw), encoding="utf-8")
    reloaded = cs.load_settings(tmp_path)
    assert reloaded["medium"]["enabled"] is True
    assert reloaded["medium"]["fog_radius"] == 7.0
    assert reloaded["upgrades"]["grow_segments"] == 2
    stored = json.loads(path.read_text(encoding="utf-8"))
    assert "medium" in stored and "upgrades" in stored


def test_user_data_dir_platforms_and_env_override(tmp_path: Path) -> None:
    home = tmp_path / "home"
    # 环境变量覆盖优先于所有平台规则
    override = tmp_path / "custom-data"
    env = {cs.DATA_ENV_VAR: str(override), "APPDATA": str(tmp_path / "appdata")}
    assert cs.user_data_dir(env=env, platform="win32", home=home) == override
    assert cs.user_data_dir(env={"APPDATA": ""}, platform="win32", home=home) == (
        home / "AppData" / "Roaming" / "CarbonChain"
    )
    # Windows：%APPDATA%\CarbonChain
    appdata = tmp_path / "appdata"
    assert cs.user_data_dir(
        env={"APPDATA": str(appdata)}, platform="win32", home=home
    ) == (appdata / "CarbonChain")
    # macOS：~/Library/Application Support/CarbonChain
    assert cs.user_data_dir(env={}, platform="darwin", home=home) == (
        home / "Library" / "Application Support" / "CarbonChain"
    )
    # Linux：$XDG_DATA_HOME/carbon-chain，否则 ~/.local/share/carbon-chain
    xdg = tmp_path / "xdg"
    assert cs.user_data_dir(
        env={"XDG_DATA_HOME": str(xdg)}, platform="linux", home=home
    ) == (xdg / "carbon-chain")
    assert cs.user_data_dir(env={}, platform="linux", home=home) == (
        home / ".local" / "share" / "carbon-chain"
    )
    # 空白环境变量视作未设置
    assert cs.user_data_dir(
        env={cs.DATA_ENV_VAR: "   ", "XDG_DATA_HOME": " "}, platform="linux", home=home
    ) == (home / ".local" / "share" / "carbon-chain")


def test_migrate_legacy_data_copies_missing_files_only(tmp_path: Path) -> None:
    legacy = tmp_path / "legacy"
    target = tmp_path / "target"
    legacy.mkdir()
    for name in cs.LEGACY_FILES:
        (legacy / name).write_text('{"from": "legacy"}', encoding="utf-8")
    (legacy / "other.json").write_text("{}", encoding="utf-8")

    target.mkdir()
    (target / "settings.json").write_text('{"from": "newer"}', encoding="utf-8")

    copied = cs.migrate_legacy_data(target, legacy)
    assert copied == ["profile.json", "highscore.json", "achievements.json"]
    # 已存在的目标文件不被覆盖；缺失的旧档被复制进来
    assert (target / "settings.json").read_text(encoding="utf-8") == '{"from": "newer"}'
    for name in ("profile.json", "highscore.json", "achievements.json"):
        assert (target / name).read_text(encoding="utf-8") == '{"from": "legacy"}'
    assert not (target / "other.json").exists()
    # 原文件保留，不移动
    for name in cs.LEGACY_FILES:
        assert (legacy / name).exists()
    # 再次迁移没有可复制项
    assert cs.migrate_legacy_data(target, legacy) == []
    # 同目录跳过；源目录不存在时返回空
    assert cs.migrate_legacy_data(legacy, legacy) == []
    assert (
        cs.migrate_legacy_data(tmp_path / "empty_target", tmp_path / "no_legacy") == []
    )
    assert not (tmp_path / "empty_target").exists()


def test_prepare_user_data_dir_migrates_unless_overridden(tmp_path: Path) -> None:
    legacy = tmp_path / "legacy"
    legacy.mkdir()
    for name in cs.LEGACY_FILES:
        (legacy / name).write_text(f'{{"file": "{name}"}}', encoding="utf-8")
    home = tmp_path / "home"

    target = cs.prepare_user_data_dir(
        env={}, platform="linux", home=home, legacy_dir=legacy
    )
    assert target == home / ".local" / "share" / "carbon-chain"
    for name in cs.LEGACY_FILES:
        assert (target / name).read_text(encoding="utf-8") == f'{{"file": "{name}"}}'
        assert (legacy / name).exists()
    # 用户目录已有更新内容时，再次启动不覆盖
    (target / "settings.json").write_text('{"user": true}', encoding="utf-8")
    cs.prepare_user_data_dir(env={}, platform="linux", home=home, legacy_dir=legacy)
    assert (target / "settings.json").read_text(encoding="utf-8") == '{"user": true}'

    # 设置了 CARBON_CHAIN_DATA_DIR：只建目录，不迁移旧档
    override = tmp_path / "override"
    result = cs.prepare_user_data_dir(
        env={cs.DATA_ENV_VAR: str(override)},
        platform="linux",
        home=home,
        legacy_dir=legacy,
    )
    assert result == override
    assert override.is_dir()
    assert not any(override.iterdir())
