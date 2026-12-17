"""第六轮测试：放大的地图与跟随镜头、对局环境预设、特殊物质微粒桥段、
随包中文字体与网页/只读环境下的存档回退。"""

from __future__ import annotations

import copy
import json
import random
import tempfile
from pathlib import Path
from typing import Any

import pygame
import pytest
from src.modules import config_store, ui
from src.modules import environments as envs
from src.modules.app import App
from src.modules.core import game_model
from src.modules.core.game_model import GameModel, Segment
from src.modules.i18n import TEXTS, Translator


def sandbox_settings() -> dict[str, Any]:
    """沙盒配置：固定经典 36×22 地图、关闭随机生成与打断式玩法。"""
    settings = copy.deepcopy(config_store.DEFAULT_SETTINGS)
    settings["difficulties"] = {}
    settings["display"].update(
        {"cols": 36, "rows": 22, "view_cols": 36, "view_rows": 22}
    )
    settings["spawn"]["food_target"] = 0
    settings["spawn"]["strong_target"] = 0
    settings["spawn"]["min_food_distance"] = 0
    settings["fh"]["initial_pairs"] = 0
    settings["fh"]["max_pairs"] = 0
    settings["fh"]["respawn_delay"] = 999.0
    settings["node"]["initial"] = 0
    settings["node"]["cooldown"] = 999.0
    settings["opponent"]["count"] = 0
    settings["hazards"]["initial"] = 0
    settings["hazards"]["max_active"] = 0
    settings["medium"]["enabled"] = False
    settings["quiz"]["revive_enabled"] = False
    settings["quiz"]["fuse_quiz_enabled"] = False
    settings["collection"]["element_crystals"] = False
    settings["collection"]["history_enabled"] = False
    settings["collection"]["hazard_tips"] = False
    return settings


def make_model(**kwargs: Any) -> GameModel:
    settings = kwargs.pop("settings", None) or sandbox_settings()
    return GameModel(settings, rng=random.Random(2026), **kwargs)


def set_snake(model: GameModel, coords: list[tuple[int, int]]) -> None:
    model.segments = [Segment(x, y) for x, y in coords]
    model.direction = (1, 0)
    model.pending_dirs.clear()


@pytest.fixture()
def app(tmp_path: Path):
    """关闭第五轮打断式玩法与微粒桥段的应用夹具，专项测试单独开启。"""
    settings = sandbox_settings()
    settings["display"].update(
        {
            "cols": config_store.DEFAULT_SETTINGS["display"]["cols"],
            "rows": config_store.DEFAULT_SETTINGS["display"]["rows"],
        }
    )
    settings["episodes"]["enabled"] = False
    application = App(data_dir=tmp_path, settings=settings)
    yield application
    application.close()


def click(scene_app: App, pos: tuple[int, int]) -> None:
    scene_app.handle_event(
        pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0))
    )
    scene_app.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1)
    )
    scene_app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=1))


def read_profile(data_dir: Path) -> dict[str, Any]:
    return json.loads(config_store.profile_path(data_dir).read_text(encoding="utf-8"))


# ------------------------------------------------------------------ 环境预设


def test_environment_presets_are_complete_and_valid() -> None:
    assert envs.ENVIRONMENT_IDS == (
        "classic",
        "ice",
        "furnace",
        "abyss",
        "starry",
    )
    assert envs.DEFAULT_ENVIRONMENT_ID == "classic"
    for env in envs.ENVIRONMENTS.values():
        assert env.id in envs.ENVIRONMENT_IDS
        assert env.episode_kind in envs.EPISODE_KINDS
        assert 0 <= env.particles <= 80 and 0 <= env.stars <= 80
        assert len(env.accent) == 3 and len(env.border) == 3
        amounts = envs.recipe_overrides(env.id)
        assert (
            set(amounts) == set(envs.REAGENT_KEYS) == set(config_store.DEFAULT_RECIPE)
        )
        assert sum(amounts.values()) > 0
        assert all(0 <= value <= 5 for value in amounts.values())


def test_get_environment_falls_back_to_classic() -> None:
    for unknown in (None, "", "nope", 7):
        assert envs.get_environment(unknown).id == "classic"
        assert not envs.is_valid_environment(unknown)
    assert envs.is_valid_environment("ice")
    assert envs.random_environment(random.Random(3)) in envs.ENVIRONMENT_IDS


def test_environment_copy_exists_in_both_languages() -> None:
    for env in envs.ENVIRONMENTS.values():
        for key in (env.name_key, env.desc_key, env.episode_key):
            assert key in TEXTS, key
            for lang in ("zh", "en"):
                assert Translator(lang).t(key) != key
        assert f"env.{env.id}.short" in TEXTS


def test_scene_backgrounds_only_fix_secondary_pages() -> None:
    assert envs.SCENE_BACKGROUNDS == {"skins": "starry", "lab": "ice"}


# ------------------------------------------------------------------ 配置迁移


def test_legacy_settings_gain_new_map_size(tmp_path: Path) -> None:
    legacy = copy.deepcopy(config_store.DEFAULT_SETTINGS)
    for key in ("cols", "rows", "view_cols", "view_rows"):
        legacy["display"].pop(key, None)
    legacy["display"]["cols"] = 36
    legacy["display"]["rows"] = 22
    legacy.pop("episodes", None)
    config_store.settings_path(tmp_path).write_text(
        json.dumps(legacy, ensure_ascii=False), encoding="utf-8"
    )
    settings = config_store.load_settings(tmp_path)
    assert settings["display"]["cols"] == 72
    assert settings["display"]["rows"] == 46
    assert settings["display"]["view_cols"] == 36
    assert settings["display"]["view_rows"] == 22
    assert settings["episodes"]["enabled"] is True


def test_interim_map_settings_upgrade_to_bigger_world(tmp_path: Path) -> None:
    """停在过渡默认 54×34 的试玩档自动升到新世界尺寸，玩家自定义尺寸保留。"""
    interim = copy.deepcopy(config_store.DEFAULT_SETTINGS)
    interim["display"].update(
        {"cols": 54, "rows": 34, "view_cols": 36, "view_rows": 22}
    )
    config_store.settings_path(tmp_path).write_text(
        json.dumps(interim, ensure_ascii=False), encoding="utf-8"
    )
    display = config_store.load_settings(tmp_path)["display"]
    assert (display["cols"], display["rows"]) == (72, 46)
    assert (display["view_cols"], display["view_rows"]) == (36, 22)

    custom = copy.deepcopy(config_store.DEFAULT_SETTINGS)
    custom["display"].update({"cols": 40, "rows": 25})
    tmp_path2 = tmp_path / "custom"
    tmp_path2.mkdir()
    config_store.settings_path(tmp_path2).write_text(
        json.dumps(custom, ensure_ascii=False), encoding="utf-8"
    )
    display = config_store.load_settings(tmp_path2)["display"]
    assert (display["cols"], display["rows"]) == (40, 25)


def test_spawn_counts_scale_with_world_area() -> None:
    """地图放大后同屏密度不变：场上目标数按世界面积比例补足（上限 3×）。"""
    defaults = copy.deepcopy(config_store.DEFAULT_SETTINGS)
    full = make_model(settings=defaults)
    assert full.density == pytest.approx(game_model.MAX_SPAWN_DENSITY)
    assert len(full.foods) == full._scaled_count(full.cfg["spawn"]["food_target"])
    assert len(full.foods) > int(full.cfg["spawn"]["food_target"])
    # 沙盒世界与旧棋盘同尺寸 → 比例 1，行为与第五轮完全一致
    legacy_settings = copy.deepcopy(defaults)
    legacy_settings["display"].update({"cols": 36, "rows": 22})
    legacy = make_model(settings=legacy_settings)
    assert legacy.density == pytest.approx(1.0)
    assert len(legacy.foods) == int(legacy.cfg["spawn"]["food_target"])


def test_profile_environment_is_sanitised(tmp_path: Path) -> None:
    config_store.profile_path(tmp_path).write_text(
        json.dumps({"environment": "atlantis"}, ensure_ascii=False), encoding="utf-8"
    )
    assert config_store.load_profile(tmp_path)["environment"] == "classic"
    config_store.profile_path(tmp_path).write_text(
        json.dumps({"environment": "abyss"}, ensure_ascii=False), encoding="utf-8"
    )
    assert config_store.load_profile(tmp_path)["environment"] == "abyss"


def test_default_profile_selects_classic() -> None:
    assert config_store.DEFAULT_PROFILE["environment"] == "classic"


# ------------------------------------------------------------------ 微粒桥段


def test_particle_episode_fires_for_selected_environment() -> None:
    settings = sandbox_settings()
    settings["episodes"].update(
        {"enabled": True, "first_delay": 8.0, "interval": 18.0, "duration": 6.0}
    )
    settings["episodes"]["first_delay"] = 0.6
    model = make_model(settings=settings, environment="ice")
    assert model.environment == "ice"
    model.pop_events()
    for _ in range(8):
        model.update(0.1)
    assert model.episode_kind == "nucleation"
    assert model.episode_count == 1
    events = [ev for ev in model.pop_events() if ev["kind"] == "particle_episode"]
    assert events and events[0]["episode"] == "nucleation"
    assert events[0]["duration"] == pytest.approx(model.episode_duration)


def test_particle_episode_is_pure_presentation() -> None:
    settings = sandbox_settings()
    settings["episodes"]["first_delay"] = 0.4
    quiet = sandbox_settings()
    quiet["episodes"]["enabled"] = False
    baseline = make_model(settings=quiet)
    lit = make_model(settings=settings, environment="furnace")
    baseline.pop_events()
    lit.pop_events()
    for _ in range(40):
        lit.update(0.05)
        baseline.update(0.05)
    assert lit.episode_count > 0 and baseline.episode_count == 0
    assert lit.state == baseline.state == "running"
    assert lit.score == baseline.score and lit.length == baseline.length
    assert lit.temp == pytest.approx(baseline.temp)
    assert lit.pressure == pytest.approx(baseline.pressure)
    assert lit.toxicity == pytest.approx(baseline.toxicity)


def test_episode_position_follows_head_and_expires() -> None:
    settings = sandbox_settings()
    settings["episodes"].update({"first_delay": 0.6, "duration": 1.0, "interval": 9.0})
    model = make_model(settings=settings, environment="starry")
    for _ in range(8):
        model.update(0.1)
    assert model.episode_kind == "stardust"
    set_snake(model, [(12, 12), (11, 12), (10, 12), (9, 12)])
    head_before = (float(model.head.x), float(model.head.y))
    model.update(0.05)
    assert model.episode_pos == head_before
    for _ in range(40):
        model.update(0.05)
    assert model.episode_kind is None and model.episode_pos is None
    # 下一次桥段要等 interval，不会立即重播
    assert model.episode_count == 1
    assert 7.0 < model.episode_next_timer <= 9.0


def test_episode_disabled_by_settings() -> None:
    settings = sandbox_settings()
    settings["episodes"]["enabled"] = False
    model = make_model(settings=settings)
    for _ in range(10):
        model.update(0.1)
    assert model.episode_count == 0
    assert not [ev for ev in model.pop_events() if ev["kind"] == "particle_episode"]


# ------------------------------------------------------------------ 跟随镜头


def test_default_map_uses_a_follow_camera(app: App) -> None:
    display = config_store.DEFAULT_SETTINGS["display"]
    app.start_game(initial_length=4, injected_group="none")
    gs = app.scene
    assert (gs.cols, gs.rows) == (display["cols"], display["rows"])
    assert (gs.view_cols, gs.view_rows) == (display["view_cols"], display["view_rows"])


def test_camera_starts_centred_and_clamps_at_world_edges(app: App) -> None:
    app.start_game(initial_length=4, injected_group="none")
    gs = app.scene
    model = gs.model
    assert (gs.cols, gs.rows) == (72, 46)
    assert (gs.view_cols, gs.view_rows) == (36, 22)
    assert gs.camera_active and gs.field_w > gs.view_w and gs.field_h > gs.view_h
    hx, hy = gs._world_pos(model.head.x, model.head.y)
    assert gs.cam_x == pytest.approx(
        min(max(0.0, hx - gs.view_w / 2.0), gs.field_w - gs.view_w), abs=1.0
    )
    assert gs.cam_y == pytest.approx(
        min(max(0.0, hy - gs.view_h / 2.0), gs.field_h - gs.view_h), abs=1.0
    )
    px, py = gs.screen_pos(model.head.x, model.head.y)
    assert gs.field_x <= px <= gs.field_x + gs.view_w
    assert gs.field_y <= py <= gs.field_y + gs.view_h

    set_snake(
        model,
        [(gs.cols - 2, gs.rows - 2)]
        + [(gs.cols - 3 - i, gs.rows - 2) for i in range(3)],
    )
    for _ in range(200):
        gs._update_camera(0.05, model)
    max_x, max_y = gs._cam_bounds()
    assert gs.cam_x == pytest.approx(max_x, abs=1.0)
    assert gs.cam_y == pytest.approx(max_y, abs=1.0)
    hx, hy = gs.screen_pos(model.head.x, model.head.y)
    assert gs.field_x <= hx <= gs.field_x + gs.view_w
    assert gs.field_y <= hy <= gs.field_y + gs.view_h
    rx, ry, rw, rh = gs._visible_canvas_rect()
    assert (rw, rh) == (gs.view_w, gs.view_h)
    assert rx + rw <= gs.field_w + 2 * gs.pad and ry + rh <= gs.field_h + 2 * gs.pad


def test_live_play_panels_the_camera_with_the_head(tmp_path: Path) -> None:
    """对局推进时镜头必须真正跟随蛇头平移（回归：曾只在结算分支更新）。"""
    settings = sandbox_settings()
    settings["display"].update(
        {
            "cols": config_store.DEFAULT_SETTINGS["display"]["cols"],
            "rows": config_store.DEFAULT_SETTINGS["display"]["rows"],
        }
    )
    settings["episodes"]["enabled"] = False
    application = App(data_dir=tmp_path, settings=settings)
    try:
        application.start_game(initial_length=4, injected_group="none")
        gs = application.scene
        model = gs.model
        assert gs.camera_active
        row = model.head.y
        cam_track = []
        screen_track = []
        for step in range(40):
            set_snake(
                model,
                [(3 + step, row)] + [(2 + step - i, row) for i in range(3)],
            )
            gs.update(0.05)
            cam_track.append(gs.cam_x)
            screen_track.append(gs.screen_pos(model.head.x, model.head.y)[0])
        assert max(cam_track) > 0.0
        assert cam_track[-1] > cam_track[5]
        assert gs._visible_canvas_rect()[0] > gs.pad
        left = gs.field_x
        right = gs.field_x + gs.view_w
        assert all(left - 1.0 <= px <= right + 1.0 for px in screen_track)
        assert cam_track[-1] - cam_track[0] > 300.0
        # 镜头平移后蛇头应被拉回死区内，而不是跑到窗口边框
        band_right = gs.field_x + gs.view_w - gs.cam_dead_x + 2 * gs.cell
        panning = [
            px for px, cx in zip(screen_track, cam_track, strict=True) if cx > 0.0
        ]
        assert panning and max(panning) <= band_right
    finally:
        application.close()


def test_camera_disabled_when_view_equals_world(tmp_path: Path) -> None:
    settings = sandbox_settings()
    application = App(data_dir=tmp_path, settings=settings)
    try:
        application.start_game(initial_length=4, injected_group="none")
        gs = application.scene
        assert gs.camera_active is False
        assert gs.field_w == gs.view_w and gs.field_h == gs.view_h
        set_snake(gs.model, [(30, 18), (29, 18), (28, 18), (27, 18)])
        for _ in range(20):
            gs._update_camera(0.05, gs.model)
        assert (gs.cam_x, gs.cam_y) == (0.0, 0.0)
        assert gs._visible_canvas_rect() == (gs.pad, gs.pad, gs.view_w, gs.view_h)
        px, _ = gs.screen_pos(30, 18)
        assert px == pytest.approx(gs.field_x + 30.5 * gs.cell, abs=1.0)
    finally:
        application.close()


def test_game_scene_renders_with_active_episode(app: App) -> None:
    app.start_game(initial_length=4, injected_group="none", environment="abyss")
    gs = app.scene
    model = gs.model
    assert gs.environment == "abyss" and model.environment == "abyss"
    model.episode_kind = "bubbles"
    model.episode_remaining = model.episode_duration
    model.episode_pos = (float(model.head.x), float(model.head.y))
    gs._episode_tip_env = "abyss"
    gs._episode_tip_total = 6.0
    gs._episode_tip_timer = 3.0
    surface = pygame.Surface((app.width, app.height))
    for _ in range(4):
        gs.update(0.05)
        gs.render(surface)
    assert gs._episode_tip_timer < 3.0


def test_particle_episode_event_shows_tip_and_float(app: App) -> None:
    app.settings["episodes"]["tip_seconds"] = 4.0
    app.start_game(initial_length=4, injected_group="none", environment="ice")
    gs = app.scene
    head = gs.model.head
    gs._handle_events(
        [
            {
                "kind": "particle_episode",
                "episode": "nucleation",
                "x": float(head.x),
                "y": float(head.y),
                "duration": 6.0,
            }
        ]
    )
    assert gs._episode_tip_env == "ice"
    assert gs._episode_tip_timer == pytest.approx(4.0)
    assert gs.floats and gs.floats[-1]["text"] == app.tr.t("episode.float")


# ------------------------------------------------------------------ 调配页环境


def test_mixing_environment_buttons_apply_presets(app: App) -> None:
    app.switch("mixing")
    scene = app.scene
    assert scene.environment == "classic"
    assert set(scene.env_buttons) == set(envs.ENVIRONMENT_IDS)
    click(app, scene.env_buttons["furnace"].rect.center)
    furnace = envs.ENVIRONMENTS["furnace"]
    assert scene.environment == "furnace"
    assert scene.recipe == envs.recipe_overrides("furnace")
    assert scene.particles == furnace.particles and scene.stars == furnace.stars
    assert len(app.background.particles) == furnace.particles
    assert len(app.background.stars) == furnace.stars
    # 微调后保存，环境与自定义用量一起落盘
    scene.recipe["kmno4"] = 3
    click(app, scene.btn_save.rect.center)
    saved = read_profile(app.data_dir)
    assert saved["environment"] == "furnace"
    assert saved["background"]["recipe"]["kmno4"] == 3
    assert saved["background"]["recipe"]["k2cr2o7"] == 2


def test_mixing_reset_returns_to_classic(app: App) -> None:
    app.switch("mixing")
    scene = app.scene
    click(app, scene.env_buttons["starry"].rect.center)
    assert scene.stars == envs.ENVIRONMENTS["starry"].stars
    click(app, scene.btn_reset.rect.center)
    assert scene.environment == "classic"
    assert scene.recipe == dict(config_store.DEFAULT_RECIPE)
    surface = pygame.Surface((app.width, app.height))
    scene.render(surface)


# ------------------------------------------------------------------ App 绑定


def test_set_environment_writes_profile_and_background(app: App) -> None:
    abyss = envs.ENVIRONMENTS["abyss"]
    assert app.set_environment("abyss") == "abyss"
    assert app.profile["environment"] == "abyss"
    assert len(app.background.particles) == abyss.particles
    assert app.background.recipe["kmno4"] == 1
    assert read_profile(app.data_dir)["environment"] == "abyss"
    # 只记录选择、不动背景
    assert app.set_environment("ice", apply_background=False) == "ice"
    assert len(app.background.particles) == abyss.particles


def test_fixed_scene_backgrounds_are_not_saved(app: App) -> None:
    starry = envs.ENVIRONMENTS["starry"]
    profile_stars = int(app.profile["background"]["stars"])
    app.switch("skins")
    assert len(app.background.stars) == starry.stars
    assert app.profile["environment"] == "classic"
    app.switch("lab")
    assert len(app.background.stars) == envs.ENVIRONMENTS["ice"].stars
    app.switch("menu")
    assert len(app.background.stars) == profile_stars
    assert read_profile(app.data_dir)["background"]["stars"] == profile_stars


def test_start_game_passes_environment_to_model(app: App) -> None:
    app.profile["environment"] = "furnace"
    app.start_game(initial_length=4, injected_group="none")
    gs = app.scene
    assert gs.environment == "furnace"
    assert gs.model.environment == "furnace"
    assert gs._env().episode_kind == "updraft"


# ------------------------------------------------------------------ 字体与网页


def test_bundled_fonts_shipped() -> None:
    for bold in (False, True):
        path = ui.bundled_font_path(bold)
        assert path is not None and path.is_file()


def test_get_font_prefers_bundled_and_falls_back(tmp_path: Path, monkeypatch) -> None:
    pygame.font.init()
    ui.clear_font_cache()
    font = ui.get_font(22)
    assert font.size("碳链")[0] > 22
    monkeypatch.setattr(ui, "_font_dir", tmp_path)
    ui.clear_font_cache()
    assert ui.bundled_font_path(True) is None
    fallback = ui.get_font(22, bold=True)
    assert fallback.size("A")[0] > 0


def test_web_runtime_uses_temp_data_dir() -> None:
    assert config_store.is_web_runtime("emscripten") is True
    assert config_store.is_web_runtime("pyodide") is True
    assert config_store.is_web_runtime("win32") is False
    expected = Path(tempfile.gettempdir()) / "carbon-chain"
    assert config_store.user_data_dir(env={}, platform="emscripten") == expected


def test_prepare_user_data_dir_survives_read_only(monkeypatch, tmp_path) -> None:
    def boom(*args: Any, **kwargs: Any) -> None:
        raise OSError("read-only file system")

    monkeypatch.setattr(Path, "mkdir", boom)
    env = {config_store.DATA_ENV_VAR: str(tmp_path / "locked")}
    result = config_store.prepare_user_data_dir(env=env, platform="win32")
    assert result == Path(tempfile.gettempdir()) / "carbon-chain"


def test_safe_write_json_tolerates_oserror(monkeypatch, tmp_path: Path) -> None:
    def boom(*args: Any, **kwargs: Any) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(config_store, "_write_json", boom)
    config_store.save_profile({"language": "zh"}, tmp_path)
    assert config_store.load_profile(tmp_path)["language"] in ("zh", "en")
