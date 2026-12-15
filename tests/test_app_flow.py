"""应用流程集成测试：在无头模式下驱动 App，验证场景切换、交互与存档。"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

import pygame
import pytest
from src.modules import achievements, config_store, quiz
from src.modules.app import MUSIC_VOLUME_STEP, OSD_DURATION, App
from src.modules.core.game_model import (
    DropItem,
    ExplosionFx,
    FieldItem,
    FireZone,
    GasCloud,
    GateWall,
    HazardItem,
    Impurity,
    LiquidPool,
    Obstacle,
    OpponentSnake,
    PendingBurst,
    SaltCrystal,
    Segment,
)
from src.modules.scenes.game_scene import (
    BADGE_CARD_SIZE,
    BADGE_HOLD,
    BADGE_SLIDE_IN,
    BADGE_SLIDE_OUT,
)


@pytest.fixture()
def app(tmp_path: Path):
    application = App(data_dir=tmp_path)
    yield application
    application.close()


def click(app: App, pos: tuple[int, int]) -> None:
    app.handle_event(
        pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0))
    )
    app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1))
    app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=1))


def key(app: App, k: int) -> None:
    app.handle_event(
        pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode="", scancode=0)
    )


def read_profile(data_dir: Path) -> dict:
    return json.loads(config_store.profile_path(data_dir).read_text(encoding="utf-8"))


def finish_to_result(app: App, max_steps: int = 80) -> None:
    for _ in range(max_steps):
        if app.scene_name == "result":
            return
        app.step(0.05)
    raise AssertionError("game scene did not settle into result scene")


def clear_field(model) -> None:
    """清空随机场地物体、对手与危险品，让移动类测试不受随机生成物影响。"""
    model.foods.clear()
    model.strongs.clear()
    model.fh_pairs.clear()
    model.explosions.clear()
    model.clouds.clear()
    model.fires.clear()
    model.hazards.clear()
    model.opponents.clear()
    model.drops.clear()
    model.impurities.clear()
    model.pools.clear()
    model.crystals.clear()
    model.pending_bursts.clear()
    model.recent_eaten.clear()
    model.obstacles.clear()
    model.gate_walls.clear()
    model.particles.clear()
    # 关闭食物随机补充：否则蛇移动中可能随机吃到新食物而升级/触发反应
    model.cfg["spawn"]["food_target"] = 0
    model._was_in_impurity = False
    model.node = None
    model.node_cooldown = 999.0
    model.fh_spawn_timer = 999.0
    model.hazard_spawn_timer = 999.0
    model.opponent_respawn_timer = 999.0
    model.hit_cooldown = 0.0
    model.fuse_kind = None
    model.fuse_timer = 0.0
    model.fuse_total = 0.0
    model.toxicity = 0.0
    model.poison_tick = 0.0
    model.conc = 0.0
    model._crystal_spawn_timer = 0.0
    model.pool_tick = 0.0
    model.flammable_timer = 0.0
    model.burning_timer = 0.0
    model.burning_tick = 0.0


# --------------------------------------------------------------------- 启动与冒烟


def test_app_boots_into_menu_with_audio_loaded(app: App) -> None:
    assert app.scene_name == "menu"
    assert app.scene is app.scenes["menu"]
    assert app.audio.available is True
    assert len(app.audio.sounds) == 12
    assert app.screen.get_size() == (1280, 800)
    assert app.profile["language"] == "zh"
    assert app.profile["mode"] == "goal"
    assert app.profile["difficulty"] == "normal"
    assert app.profile["control_mode"] == "arrows"
    assert app.highscores == {"goal": 0, "endless": 0}


def test_step_renders_every_scene_without_error(app: App) -> None:
    for name in ("menu", "skins", "mixing", "lab"):
        app.switch(name)
        app.step(1 / 60)
        assert app.scene_name == name
    app.start_game()
    app.step(1 / 60)
    assert app.scene_name == "game"
    key(app, pygame.K_SPACE)
    app.step(1 / 60)
    assert app.scene.paused is True
    key(app, pygame.K_SPACE)
    assert app.scene.paused is False
    app.scene.model._game_over("wall")
    finish_to_result(app)
    app.step(1 / 60)
    assert app.scene_name == "result"


# --------------------------------------------------------------------- 菜单与全局快捷键


def test_menu_mouse_and_keyboard_navigation(app: App) -> None:
    menu = app.scene
    click(app, menu.buttons[0].rect.center)
    assert app.scene_name == "skins"
    click(app, app.scene.btn_back.rect.center)
    assert app.scene_name == "menu"
    # 键盘：下移到“溶液调配”，回车进入，Esc 返回
    key(app, pygame.K_DOWN)
    assert menu.selected == 1
    key(app, pygame.K_UP)
    key(app, pygame.K_UP)
    assert menu.selected == len(menu.buttons) - 1
    key(app, pygame.K_RETURN)
    assert app.scene_name == "menu"  # 选中了“退出游戏”但没有启动主循环
    assert app.running is False
    app.running = True
    menu.selected = 1
    key(app, pygame.K_SPACE)
    assert app.scene_name == "mixing"
    key(app, pygame.K_ESCAPE)
    assert app.scene_name == "menu"


def test_quit_button_stops_running_flag(app: App) -> None:
    app.running = True
    click(app, app.scene.buttons[-1].rect.center)
    assert app.running is False


def test_language_and_mute_toggle_persist_across_restart(tmp_path: Path) -> None:
    app = App(data_dir=tmp_path)
    key(app, pygame.K_l)
    assert app.tr.lang == "en"
    assert app.profile["language"] == "en"
    key(app, pygame.K_m)
    assert app.audio.muted is True
    assert app.profile["muted"] is True
    saved = read_profile(tmp_path)
    assert saved["language"] == "en" and saved["muted"] is True
    app.close()

    reopened = App(data_dir=tmp_path)
    try:
        assert reopened.tr.lang == "en"
        assert reopened.audio.muted is True
        key(reopened, pygame.K_l)
        key(reopened, pygame.K_m)
        assert reopened.tr.lang == "zh"
        assert reopened.audio.muted is False
    finally:
        reopened.close()


# --------------------------------------------------------------------- 蛇头选择


def test_skin_select_saves_profile_and_starts_with_choices(
    app: App, tmp_path: Path
) -> None:
    app.switch("skins")
    scene = app.scene
    from src.modules.chemistry import SKINS

    cu_index = [skin["id"] for skin in SKINS].index("cu_aqua")
    click(app, scene._card_rect(cu_index).center)
    assert scene.selected == cu_index
    click(app, scene.btn_plus.rect.center)
    click(app, scene.btn_plus.rect.center)
    assert scene.length == 6
    click(app, scene.inject_buttons["C6H5"].rect.center)
    assert scene.inject == "C6H5"
    assert scene.mode == "goal" and scene.control_mode == "arrows"
    assert scene.difficulty == "normal"
    click(app, scene.mode_buttons["endless"].rect.center)
    click(app, scene.difficulty_buttons["hard"].rect.center)
    click(app, scene.control_buttons["mouse"].rect.center)
    assert scene.mode == "endless"
    assert scene.difficulty == "hard"
    assert scene.control_mode == "mouse"
    click(app, scene.btn_start.rect.center)

    assert app.scene_name == "game"
    model = app.scene.model
    assert model.length == 6
    assert model.segments[-1].group == "C6H5"
    assert model.score == 3
    assert model.mode == "endless"
    assert model.difficulty == "hard"
    assert app.scene.difficulty == "hard"
    assert model.current_speed == pytest.approx(7.0 * 0.9)  # 固相期 ×0.9
    assert model.cfg["opponent"]["move_interval"] == pytest.approx(0.14)
    assert model.cfg["opponent"]["ai_level"] == 2
    assert model.cfg["opponent"]["count"] == 4
    assert model.cfg["opponent"]["turn_inertia"] == 2
    assert app.scene.control_mode == "mouse"
    saved = read_profile(tmp_path)
    assert saved["skin"] == "cu_aqua"
    assert saved["initial_length"] == 6
    assert saved["injected_group"] == "C6H5"
    assert saved["mode"] == "endless"
    assert saved["difficulty"] == "hard"
    assert saved["control_mode"] == "mouse"
    # 重开（结算页 R / 暂停重开）沿用档案中的模式、难度与操控
    key(app, pygame.K_SPACE)
    click(app, app.scene.pause_buttons[1].rect.center)
    assert app.scene_name == "game"
    assert app.scene.model.mode == "endless"
    assert app.scene.model.difficulty == "hard"
    assert app.scene.difficulty == "hard"
    assert app.scene.control_mode == "mouse"


def test_skin_select_length_limits_and_back(app: App) -> None:
    app.switch("skins")
    scene = app.scene
    for _ in range(10):
        click(app, scene.btn_minus.rect.center)
    assert scene.length == scene.min_len == 3
    for _ in range(15):
        click(app, scene.btn_plus.rect.center)
    assert scene.length == scene.max_len == 8
    key(app, pygame.K_ESCAPE)
    assert app.scene_name == "menu"
    app.switch("skins")
    assert scene.length == 4  # 未点击“出发”的修改不会保存
    for _ in range(4):
        click(app, scene.btn_plus.rect.center)
    key(app, pygame.K_RETURN)
    assert app.scene_name == "game"
    assert app.scene.model.length == 8
    assert app.profile["initial_length"] == 8
    assert app.scene.model.mode == "goal"
    assert app.scene.model.difficulty == "normal"
    assert app.scene.control_mode == "arrows"


def test_skin_select_mode_and_control_rollback(app: App, tmp_path: Path) -> None:
    app.switch("skins")
    scene = app.scene
    click(app, scene.mode_buttons["endless"].rect.center)
    click(app, scene.difficulty_buttons["easy"].rect.center)
    click(app, scene.control_buttons["wasd"].rect.center)
    assert scene.mode == "endless" and scene.control_mode == "wasd"
    assert scene.difficulty == "easy"
    key(app, pygame.K_ESCAPE)  # 返回不保存
    assert app.scene_name == "menu"
    assert app.profile["mode"] == "goal"
    assert app.profile["difficulty"] == "normal"
    assert app.profile["control_mode"] == "arrows"
    app.switch("skins")
    assert scene.mode == "goal" and scene.control_mode == "arrows"
    assert scene.difficulty == "normal"
    click(app, scene.control_buttons["wasd"].rect.center)
    click(app, scene.difficulty_buttons["easy"].rect.center)
    key(app, pygame.K_RETURN)
    assert app.scene_name == "game"
    assert app.scene.model.mode == "goal"
    assert app.scene.control_mode == "wasd"
    assert app.scene.model.difficulty == "easy"
    assert app.scene.model.current_speed == pytest.approx(5.2 * 0.9)
    assert app.scene.model.cfg["opponent"]["ai_level"] == 0
    saved = read_profile(tmp_path)
    assert saved["mode"] == "goal" and saved["control_mode"] == "wasd"
    assert saved["difficulty"] == "easy"
    # 再次进入蛇头选择页时选中项来自档案
    app.switch("skins")
    assert scene.mode == "goal" and scene.control_mode == "wasd"
    assert scene.difficulty == "easy"


def test_game_scene_difficulty_from_profile_and_kwarg(app: App, tmp_path: Path) -> None:
    # app.start_game 直接传入难度时生效，并写入暂停面板渲染路径
    app.start_game(initial_length=4, injected_group="none", difficulty="easy")
    gs = app.scene
    assert gs.difficulty == "easy"
    assert gs.model.difficulty == "easy"
    assert gs.model.cfg["opponent"]["ai_level"] == 0
    key(app, pygame.K_SPACE)
    assert gs.paused is True
    app.step(1 / 60)
    app.tr.set_language("en")
    app.step(1 / 60)
    app.tr.set_language("zh")
    key(app, pygame.K_SPACE)
    assert gs.paused is False

    # 参数非法时回退 normal；旧档案缺少 difficulty 字段时也回退 normal
    app.start_game(difficulty="impossible")
    assert app.scene.model.difficulty == "normal"
    config_store.profile_path(tmp_path).write_text(
        json.dumps({"skin": "graphite", "mode": "endless"}), encoding="utf-8"
    )
    app.profile = config_store.load_profile(tmp_path)
    app.start_game()
    assert app.scene.model.mode == "endless"
    assert app.scene.model.difficulty == "normal"
    assert app.scene.model.cfg["opponent"]["ai_level"] == 1


# --------------------------------------------------------------------- 溶液调配


def test_mixing_live_preview_rollback_and_save(app: App, tmp_path: Path) -> None:
    app.switch("mixing")
    scene = app.scene
    assert scene.recipe == config_store.DEFAULT_RECIPE
    color_before = app.background.base_color(None)
    click(app, scene.reagent_buttons[2]["plus"].rect.center)  # kmno4 +1
    click(app, scene.btn_part_plus.rect.center)
    click(app, scene.btn_part_plus.rect.center)
    assert scene.recipe["kmno4"] == 1
    assert app.background.recipe["kmno4"] == 1
    assert app.background.base_color(None) != color_before
    assert (
        len(app.background.particles)
        == int(config_store.DEFAULT_PROFILE["background"]["particles"]) + 10
    )

    # 未保存直接返回：改动回滚
    click(app, scene.btn_back.rect.center)
    assert app.scene_name == "menu"
    assert app.background.recipe["kmno4"] == 0
    assert app.background.base_color(None) == color_before

    # 再次进入并保存
    app.switch("mixing")
    click(app, scene.reagent_buttons[2]["plus"].rect.center)
    click(app, scene.reagent_buttons[2]["plus"].rect.center)
    click(app, scene.btn_part_minus.rect.center)
    click(app, scene.btn_save.rect.center)
    assert scene.saved_timer > 0.0
    app.step(0.7)
    assert app.scene_name == "menu"
    assert app.profile["background"]["recipe"]["kmno4"] == 2
    assert app.profile["background"]["particles"] == 40
    saved = read_profile(tmp_path)
    assert saved["background"]["recipe"]["kmno4"] == 2
    assert app.background.recipe["kmno4"] == 2

    # 重置后再返回：回到已保存配方
    app.switch("mixing")
    click(app, scene.btn_reset.rect.center)
    assert scene.recipe == config_store.DEFAULT_RECIPE
    assert scene.particles == 45
    click(app, scene.btn_back.rect.center)
    assert app.background.recipe["kmno4"] == 2


def test_mixing_reagent_buttons_clamp_between_0_and_5(app: App) -> None:
    app.switch("mixing")
    scene = app.scene
    cuso4 = scene.reagent_buttons[0]
    for _ in range(10):
        click(app, cuso4["plus"].rect.center)
    assert scene.recipe["cuso4"] == 5
    for _ in range(10):
        click(app, cuso4["minus"].rect.center)
    assert scene.recipe["cuso4"] == 0
    assert scene._formula_lines(292) == ["PbI₂×1"]
    click(app, scene.reagent_buttons[5]["minus"].rect.center)  # pbi2 -1
    assert scene._formula_lines(292) == ["H₂O"]


def test_mixing_stars_controls_save_and_reset(app: App, tmp_path: Path) -> None:
    app.switch("mixing")
    scene = app.scene
    assert scene.stars == 55
    assert len(app.background.stars) == 55
    for _ in range(4):
        click(app, scene.btn_star_plus.rect.center)
    assert scene.stars == 75
    assert len(app.background.stars) == 75
    click(app, scene.btn_star_minus.rect.center)
    assert scene.stars == 70
    assert len(app.background.stars) == 70
    assert app.background.stars and hasattr(app.background.stars[0], "sparkle")

    click(app, scene.btn_save.rect.center)
    app.step(0.7)
    assert app.scene_name == "menu"
    saved = read_profile(tmp_path)
    assert saved["background"]["stars"] == 70
    assert app.profile["background"]["stars"] == 70

    app.switch("mixing")
    assert scene.stars == 70
    click(app, scene.btn_reset.rect.center)
    assert scene.stars == 55
    assert len(app.background.stars) == 55
    for _ in range(5):
        click(app, scene.btn_star_minus.rect.center)
    assert scene.stars == 30
    assert len(app.background.stars) == 30
    for _ in range(20):
        click(app, scene.btn_star_plus.rect.center)
    assert scene.stars == 80  # 上限 80
    assert len(app.background.stars) == 80


# --------------------------------------------------------------------- 游戏场景与结算


def test_pause_resume_and_settle_by_keys(app: App) -> None:
    app.start_game()
    gs = app.scene
    model = gs.model
    clear_field(model)
    key(app, pygame.K_SPACE)
    assert gs.paused is True
    before = (model.head.x, model.head.y)
    app.step(0.5)
    assert (model.head.x, model.head.y) == before  # 暂停时世界不推进
    click(app, gs.pause_buttons[0].rect.center)  # 继续游戏
    assert gs.paused is False
    app.step(0.2)
    assert (model.head.x, model.head.y) != before

    key(app, pygame.K_p)  # P 键同样可暂停
    assert gs.paused is True
    key(app, pygame.K_e)  # 结束并结算
    assert app.scene_name == "result"
    assert app.scene.summary["score"] == 0
    assert app.scene.summary["new_record"] is False
    assert app.scene.summary["reason"] is None


def test_game_over_settles_saves_highscore_and_result_keys(
    app: App, tmp_path: Path
) -> None:
    app.start_game()
    gs = app.scene
    gs.model.score = 12
    gs.model._game_over("wall")
    finish_to_result(app)
    summary = app.scene.summary
    assert summary == {
        "score": 12,
        "length": gs.model.length,
        "won": False,
        "mode": "goal",
        "reason": "wall",
        "new_record": True,
        "best": 12,
        "level": 1,
        "credits": 0,
        "achievements": ["score_10"],
    }
    assert app.highscores == {"goal": 12, "endless": 0}
    assert config_store.load_highscores(tmp_path) == {"goal": 12, "endless": 0}

    # 结算场景按 R 重开
    key(app, pygame.K_r)
    assert app.scene_name == "game"
    assert app.scene.model.score == 0
    app.scene.model.score = 5
    app.scene.model._game_over("self")
    finish_to_result(app)
    assert app.scene.summary["new_record"] is False
    assert app.scene.summary["best"] == 12
    assert app.scene.summary["reason"] == "self"
    assert app.highscores["goal"] == 12

    # 结算场景按 Esc 返回菜单，主菜单徽章同时显示两项最高分
    key(app, pygame.K_ESCAPE)
    assert app.scene_name == "menu"
    app.step(1 / 60)


def test_result_buttons_mouse_restart_and_menu(app: App) -> None:
    app.start_game()
    app.scene.model.score = 7
    app.scene.model._game_over("explosion")
    finish_to_result(app)
    result = app.scene
    click(app, result.btn_restart.rect.center)
    assert app.scene_name == "game"
    assert app.scene.model.state == "running"
    app.scene.model._game_over("length")
    finish_to_result(app)
    click(app, result.btn_menu.rect.center)
    assert app.scene_name == "menu"


def test_goal_mode_banner_then_auto_settles_as_win(app: App, tmp_path: Path) -> None:
    app.start_game(initial_length=4, injected_group="none")
    gs = app.scene
    model = gs.model
    assert model.mode == "goal" and gs.control_mode == "arrows"
    clear_field(model)
    model.score = 29
    head = model.head
    model.foods.append(FieldItem("food", "HOT", head.x + 1, head.y))  # +2 → 31
    gs.update(0.2)  # 前进一格吃到 HOT，触发达标
    assert model.score == 31
    assert model.state == "win_pending"
    assert gs.win_delay > 0.0
    assert gs._finish_timer == pytest.approx(gs.win_delay)

    # 横幅展示期间：画面正常渲染、按键不再触发手动结算或继续
    app.step(0.2)
    assert app.scene_name == "game"
    assert model.state == "win_pending"
    head_before = (model.head.x, model.head.y)
    key(app, pygame.K_RETURN)
    key(app, pygame.K_e)
    app.step(0.05)
    assert app.scene_name == "game"
    assert (model.head.x, model.head.y) == head_before

    # 横幅结束后自动进入结算并记为达标胜利
    finish_to_result(app)
    summary = app.scene.summary
    assert summary == {
        "score": 31,
        "length": model.length,
        "won": True,
        "mode": "goal",
        "reason": None,
        "new_record": True,
        "best": 31,
        "level": 1,
        "credits": 0,
        "achievements": ["score_10", "score_30"],
    }
    assert app.scene_name == "result"
    assert app.highscores == {"goal": 31, "endless": 0}
    assert config_store.load_highscores(tmp_path) == {"goal": 31, "endless": 0}
    app.step(1 / 60)  # 结算页渲染（已达标徽章与达标原因）


def test_endless_mode_milestone_toast_then_keeps_running(
    app: App, tmp_path: Path
) -> None:
    app.start_game(initial_length=4, injected_group="none", mode="endless")
    gs = app.scene
    model = gs.model
    assert model.mode == "endless"
    clear_field(model)
    model.score = 29
    head = model.head
    model.foods.append(FieldItem("food", "HOT", head.x + 1, head.y))  # +2 → 31
    gs.update(0.2)
    assert model.score == 31
    assert model.state == "running"  # 无尽模式不进入 win_pending
    assert model.won is True
    assert gs._milestone_timer > 0.0
    assert "31" in gs._milestone_text

    # 里程碑横幅展示期间游戏继续推进，时间到后提示消失
    app.step(0.2)
    assert app.scene_name == "game"
    assert model.state == "running"
    elapsed = 0.0
    while gs._milestone_timer > 0.0 and elapsed < 4.0:
        gs.update(0.1)
        elapsed += 0.1
    assert gs._milestone_timer == 0.0
    assert elapsed >= 1.5
    assert model.state == "running"
    app.step(1 / 60)

    # 只有失败才结算；写入无尽最高分，不影响达标最高分
    model._game_over("self")
    finish_to_result(app)
    summary = app.scene.summary
    assert summary["mode"] == "endless"
    assert summary["won"] is True
    assert summary["reason"] == "self"
    assert summary["new_record"] is True
    assert summary["best"] == model.score
    assert app.highscores == {"goal": 0, "endless": model.score}
    assert config_store.load_highscores(tmp_path) == {
        "goal": 0,
        "endless": model.score,
    }
    app.step(1 / 60)  # 结算页渲染（无尽挑战徽章）


def test_pause_menu_does_not_save_highscore(app: App, tmp_path: Path) -> None:
    app.start_game()
    app.scene.model.score = 9
    key(app, pygame.K_ESCAPE)
    assert app.scene.paused is True
    click(app, app.scene.pause_buttons[3].rect.center)  # 返回菜单（不保存最高分）
    assert app.scene_name == "menu"
    assert app.highscores == {"goal": 0, "endless": 0}
    assert config_store.load_highscores(tmp_path) == {"goal": 0, "endless": 0}


def test_pause_restart_and_end_buttons(app: App) -> None:
    app.start_game()
    gs = app.scene
    first_model = gs.model
    key(app, pygame.K_SPACE)
    click(app, gs.pause_buttons[1].rect.center)  # 重新开始
    assert app.scene_name == "game"
    assert app.scene.model is not first_model
    assert app.scene.paused is False
    key(app, pygame.K_SPACE)
    click(app, gs.pause_buttons[2].rect.center)  # 结束并结算
    assert app.scene_name == "result"


def _motion(app: App, rel: tuple[int, int]) -> None:
    app.handle_event(
        pygame.event.Event(
            pygame.MOUSEMOTION, pos=(400, 300), rel=rel, buttons=(0, 0, 0)
        )
    )


def test_arrow_scheme_only_accepts_arrow_keys(app: App) -> None:
    app.start_game(initial_length=4, injected_group="none")
    gs = app.scene
    model = gs.model
    clear_field(model)
    assert gs.control_mode == "arrows"
    # 方向键方案下 WASD 不转向
    key(app, pygame.K_w)
    key(app, pygame.K_a)
    gs.update(0.2)
    assert model.direction == (1, 0)
    key(app, pygame.K_UP)
    gs.update(0.2)
    assert model.direction == (0, -1)
    key(app, pygame.K_LEFT)
    gs.update(0.2)
    assert model.direction == (-1, 0)

    # 全局快捷键在游戏中也生效且不会误触发暂停
    key(app, pygame.K_m)
    key(app, pygame.K_l)
    assert app.audio.muted is True
    assert app.tr.lang == "en"
    assert gs.paused is False


def test_wasd_scheme_only_accepts_wasd_keys(app: App) -> None:
    app.start_game(initial_length=4, injected_group="none", control_mode="wasd")
    gs = app.scene
    model = gs.model
    clear_field(model)
    assert gs.control_mode == "wasd"
    # WASD 方案下方向键不转向
    key(app, pygame.K_UP)
    key(app, pygame.K_RIGHT)
    gs.update(0.2)
    assert model.direction == (1, 0)
    key(app, pygame.K_w)
    gs.update(0.2)
    assert model.direction == (0, -1)
    key(app, pygame.K_a)
    gs.update(0.2)
    assert model.direction == (-1, 0)
    key(app, pygame.K_s)
    gs.update(0.2)
    assert model.direction == (0, 1)
    key(app, pygame.K_d)
    gs.update(0.2)
    assert model.direction == (1, 0)


@pytest.mark.parametrize("scheme", ["arrows", "wasd"])
def test_keyboard_schemes_ignore_mouse_aim(app: App, scheme: str) -> None:
    app.start_game(initial_length=4, injected_group="none", control_mode=scheme)
    gs = app.scene
    model = gs.model
    clear_field(model)
    _motion(app, (6, 0))
    assert gs._mouse_active == 0.0
    # 即使处于鼠标接管状态，键盘方案也不会被鼠标引导转向
    gs._mouse_active = 1.0
    gs.update(0.02)
    assert list(model.pending_dirs) == []
    assert model.direction == (1, 0)


def test_mouse_scheme_steers_persistently_and_ignores_keyboard(
    app: App, monkeypatch: pytest.MonkeyPatch
) -> None:
    app.start_game(initial_length=4, injected_group="none", control_mode="mouse")
    gs = app.scene
    model = gs.model
    clear_field(model)
    assert gs.control_mode == "mouse"
    # 鼠标模式下方向键与 WASD 都不转向
    key(app, pygame.K_UP)
    key(app, pygame.K_w)
    gs.update(0.02)
    assert list(model.pending_dirs) == []
    assert gs._mouse_active == 0.0  # 未移动鼠标前不接管

    head_px = gs.field_x + (model.head.x + 0.5) * gs.cell
    head_py = gs.field_y + (model.head.y + 0.5) * gs.cell
    monkeypatch.setattr(
        pygame.mouse, "get_pos", lambda: (int(head_px), int(head_py - 150))
    )
    # 只有鼠标真实移动（rel 非零）才会接管
    _motion(app, (0, 0))
    assert gs._mouse_active == 0.0
    _motion(app, (4, 0))
    assert gs._mouse_active == 1.0
    gs.update(0.02)
    assert model.pending_dirs[-1] == (0, -1)
    # 不再有超时：0.3 秒后仍处于接管状态且已向上转向
    gs.update(0.3)
    assert model.direction == (0, -1)
    assert gs._mouse_active == 1.0

    # 暂停会取消接管，恢复后需要再次移动鼠标才重新生效
    key(app, pygame.K_SPACE)
    assert gs.paused is True
    assert gs._mouse_active == 0.0
    key(app, pygame.K_SPACE)
    assert gs.paused is False
    gs.update(0.02)
    assert list(model.pending_dirs) == []
    assert gs._mouse_active == 0.0
    _motion(app, (0, 3))
    assert gs._mouse_active == 1.0


def test_snake_head_lookahead_turn_interpolation(app: App) -> None:
    app.start_game(initial_length=5, injected_group="none")
    gs = app.scene
    model = gs.model
    clear_field(model)
    assert model.state == "running"
    assert model.direction == (1, 0)
    head = model.head
    hx, hy = head.x, head.y
    seg1 = model.segments[1]
    model.queue_direction(0, -1)
    model.move_acc = 0.5
    pts = gs._snake_points(model)
    # 蛇头提前朝转弯后的格子插值，颈部仍朝蛇头当前格收拢
    assert pts[0] == pytest.approx(gs._cc(hx, hy - 0.5))
    assert pts[1] == pytest.approx(
        gs._cc(seg1.x + (hx - seg1.x) * 0.5, seg1.y + (hy - seg1.y) * 0.5)
    )
    # 连续排队第二个转向时，只预览下一步要执行的第一个转向
    model.queue_direction(-1, 0)
    assert list(model.pending_dirs) == [(0, -1), (-1, 0)]
    assert gs._snake_points(model)[0] == pytest.approx(gs._cc(hx, hy - 0.5))
    # 走完一步后第一步转向生效，蛇头立刻朝第二个转向的格子插值
    model.step()
    assert model.direction == (0, -1)
    assert list(model.pending_dirs) == [(-1, 0)]
    hx2, hy2 = model.head.x, model.head.y
    assert (hx2, hy2) == (hx, hy - 1)
    assert gs._snake_points(model)[0] == pytest.approx(gs._cc(hx2 - 0.5, hy2))


def test_snake_head_lookahead_guards_wall_and_game_over(app: App) -> None:
    app.start_game(initial_length=5, injected_group="none")
    gs = app.scene
    model = gs.model
    clear_field(model)
    head = model.head
    # 蛇头贴着上边界时，待执行的“向上”不能把插值目标画到界外
    head.x, head.y = 6, 0
    model.direction = (1, 0)
    model.pending_dirs.clear()
    model.queue_direction(0, -1)
    model.move_acc = 0.5
    pts = gs._snake_points(model)
    assert pts[0] == pytest.approx(gs._cc(6, 0))
    # 游戏结束后不再预览转向
    model.pending_dirs.clear()
    model.queue_direction(0, 1)
    model.move_acc = 0.5
    model._game_over("wall")
    assert model.state == "game_over"
    assert gs._snake_points(model)[0] == pytest.approx(gs._cc(6, 0))


# --------------------------------------------------------------------- 自定义难度


def test_custom_difficulty_modal_open_adjust_reset_and_rollback(
    app: App, tmp_path: Path
) -> None:
    app.switch("skins")
    scene = app.scene
    assert scene.custom_open is False
    assert scene.difficulty == "normal"

    # 点击“自定义”打开弹窗并载入默认参数
    click(app, scene.difficulty_buttons["custom"].rect.center)
    assert scene.custom_open is True
    assert scene.difficulty == "custom"
    assert scene.custom == config_store.CUSTOM_DEFAULTS
    # 弹窗打开时底层控件不响应
    click(app, scene.mode_buttons["endless"].rect.center)
    click(app, scene.difficulty_buttons["easy"].rect.center)
    click(app, scene.btn_start.rect.center)
    assert app.scene_name == "skins"
    assert scene.mode == "goal"
    assert scene.difficulty == "custom"
    # 弹窗在中英文下都能正常渲染
    app.step(1 / 60)
    app.tr.set_language("en")
    app.step(1 / 60)
    app.tr.set_language("zh")

    # 步进调整与格式化
    click(app, scene.custom_buttons["player_speed"][1].rect.center)
    click(app, scene.custom_buttons["opponent_interval"][1].rect.center)
    click(app, scene.custom_buttons["opponent_count"][0].rect.center)
    click(app, scene.custom_buttons["blast_scale"][1].rect.center)
    assert scene.custom["player_speed"] == pytest.approx(6.5)
    assert scene.custom["opponent_interval"] == pytest.approx(0.21)
    assert scene.custom["opponent_count"] == 2
    assert scene.custom["blast_scale"] == pytest.approx(1.1)
    assert scene._format_custom_value("opponent_interval", 0.21) == "0.21"
    assert scene._format_custom_value("player_speed", 6.5) == "6.5"
    assert scene._format_custom_value("blast_scale", 1.1) == "×1.1"
    assert scene._format_custom_value("food_target", 8) == "8"

    # 开局危险品数量不得超过上限：上限降到 0 时开局数同步归零
    for _ in range(4):
        click(app, scene.custom_buttons["hazard_max"][0].rect.center)
    assert scene.custom["hazard_max"] == 0 and scene.custom["hazard_initial"] == 0
    # 越界夹取：对手数量降到下限 1 后不再减少
    for _ in range(5):
        click(app, scene.custom_buttons["opponent_count"][0].rect.center)
    assert scene.custom["opponent_count"] == 1
    # 成对反应上限为 0 时初始数量同样归零
    click(app, scene.custom_buttons["pair_max"][0].rect.center)
    click(app, scene.custom_buttons["pair_max"][0].rect.center)
    assert scene.custom["pair_max"] == 0 and scene.custom["pair_initial"] == 0

    # 重置恢复默认
    click(app, scene.btn_custom_reset.rect.center)
    assert scene.custom == config_store.CUSTOM_DEFAULTS

    # Esc / 回车关闭弹窗，难度保持自定义、页面不离开
    key(app, pygame.K_ESCAPE)
    assert scene.custom_open is False
    assert app.scene_name == "skins"
    assert scene.difficulty == "custom"
    click(app, scene.difficulty_buttons["custom"].rect.center)
    assert scene.custom_open is True
    click(app, scene.custom_buttons["food_target"][1].rect.center)
    key(app, pygame.K_RETURN)
    assert scene.custom_open is False
    assert scene.difficulty == "custom"
    assert scene.custom["food_target"] == 9

    # 再次按 Esc 返回菜单：未出发则不保存
    key(app, pygame.K_ESCAPE)
    assert app.scene_name == "menu"
    assert app.profile["difficulty"] == "normal"
    assert app.profile["custom"] == config_store.CUSTOM_DEFAULTS
    saved = read_profile(tmp_path)
    assert saved["difficulty"] == "normal"
    assert saved["custom"] == config_store.CUSTOM_DEFAULTS
    app.switch("skins")
    assert scene.difficulty == "normal"
    assert scene.custom == config_store.CUSTOM_DEFAULTS


def test_custom_difficulty_start_pause_restart_and_persistence(
    app: App, tmp_path: Path
) -> None:
    app.switch("skins")
    scene = app.scene
    click(app, scene.difficulty_buttons["custom"].rect.center)
    assert scene.custom_open is True
    for _ in range(2):
        click(app, scene.custom_buttons["player_speed"][1].rect.center)  # 7.0
    for _ in range(2):
        click(app, scene.custom_buttons["opponent_interval"][0].rect.center)  # 0.15
    click(app, scene.custom_buttons["opponent_count"][1].rect.center)  # 4
    click(app, scene.custom_buttons["opponent_inertia"][0].rect.center)  # 1
    click(app, scene.custom_buttons["opponent_ai"][1].rect.center)  # 2
    for _ in range(2):
        click(app, scene.custom_buttons["blast_scale"][1].rect.center)  # 1.2
    click(app, scene.custom_buttons["hazard_max"][1].rect.center)  # 3
    click(app, scene.custom_buttons["hazard_initial"][1].rect.center)  # 2
    click(app, scene.custom_buttons["pair_max"][0].rect.center)  # 1
    click(app, scene.custom_buttons["food_target"][1].rect.center)  # 9
    click(app, scene.custom_buttons["strong_target"][0].rect.center)  # 3
    expected = {
        "player_speed": 7.0,
        "opponent_interval": 0.15,
        "opponent_count": 4,
        "opponent_inertia": 1,
        "opponent_ai": 2,
        "blast_scale": 1.2,
        "hazard_max": 3,
        "hazard_initial": 2,
        "pair_max": 1,
        "pair_initial": 1,
        "food_target": 9,
        "strong_target": 3,
    }
    assert scene.custom == expected
    click(app, scene.btn_custom_done.rect.center)
    assert scene.custom_open is False
    click(app, scene.btn_start.rect.center)

    assert app.scene_name == "game"
    gs = app.scene
    model = gs.model
    assert gs.difficulty == "custom"
    assert model.difficulty == "custom"
    assert model.custom == expected
    assert model.current_speed == pytest.approx(7.0 * 0.9)
    assert model.blast_scale == pytest.approx(1.2)
    assert model.cfg["gameplay"]["blast_scale"] == pytest.approx(1.2)
    assert model.cfg["opponent"]["count"] == 4
    assert model.cfg["opponent"]["move_interval"] == pytest.approx(0.15)
    assert model.cfg["opponent"]["turn_inertia"] == 1
    assert model.cfg["opponent"]["ai_level"] == 2
    assert model.cfg["hazards"]["max_active"] == 3
    assert model.cfg["hazards"]["initial"] == 2
    assert model.cfg["fh"]["max_pairs"] == 1
    assert model.cfg["fh"]["initial_pairs"] == 1
    assert model.cfg["spawn"]["food_target"] == 9
    assert model.cfg["spawn"]["strong_target"] == 3
    assert len(model.opponents) == 4
    assert len(model.foods) == 9
    assert len(model.strongs) == 3
    assert len(model.fh_pairs) == 1
    assert len(model.hazards) == 2
    saved = read_profile(tmp_path)
    assert saved["difficulty"] == "custom"
    assert saved["custom"] == expected

    # 暂停面板按自定义难度渲染，且重开沿用自定义参数
    key(app, pygame.K_SPACE)
    assert gs.paused is True
    app.step(1 / 60)
    app.tr.set_language("en")
    app.step(1 / 60)
    app.tr.set_language("zh")
    click(app, gs.pause_buttons[1].rect.center)
    restarted = app.scene.model
    assert restarted is not model
    assert restarted.difficulty == "custom"
    assert restarted.custom == expected
    assert restarted.current_speed == pytest.approx(7.0 * 0.9)
    assert restarted.cfg["opponent"]["count"] == 4
    assert restarted.blast_scale == pytest.approx(1.2)

    # 返回菜单后再进蛇头选择页：档案里的自定义难度与参数被还原
    key(app, pygame.K_SPACE)
    click(app, app.scene.pause_buttons[3].rect.center)
    assert app.scene_name == "menu"
    app.switch("skins")
    assert scene.difficulty == "custom"
    assert scene.custom == expected
    click(app, scene.difficulty_buttons["custom"].rect.center)
    assert scene.custom_open is True
    app.step(1 / 60)

    # 直接从档案以自定义难度开局（不传 custom）也能生效；切到预设难度时不带自定义覆盖
    app.start_game(difficulty="custom")
    again = app.scene.model
    assert again.difficulty == "custom"
    assert again.custom == expected
    assert again.current_speed == pytest.approx(7.0 * 0.9)
    assert again.cfg["opponent"]["count"] == 4
    app.start_game(difficulty="easy")
    easy_model = app.scene.model
    assert easy_model.difficulty == "easy"
    assert easy_model.custom is None
    assert easy_model.current_speed == pytest.approx(5.2 * 0.9)
    assert easy_model.cfg["opponent"]["count"] == 2


# --------------------------------------------------------------------- 新机制渲染


def test_game_scene_renders_badges_drops_impurities_and_new_events(app: App) -> None:
    app.start_game(initial_length=4, injected_group="none")
    gs = app.scene
    model = gs.model
    clear_field(model)
    head_x, head_y = model.head.x, model.head.y

    # 食物角标：纯增长 “+”(CH3)、减压 “↓”(NH2)、升温 “↑”(NO2)、菱形效果基团
    for idx, gid in enumerate(("CH3", "NH2", "NO2", "HOT", "COLD")):
        model.foods.append(FieldItem("food", gid, 2 + idx, 1))
    # 强基团红色 “!” 角标（一级与二级）
    model.strongs.append(FieldItem("strong", "Cl", 2, 3))
    model.strongs.append(FieldItem("strong", "OX", 3, 3))
    # 安全掉落（绿虚线环 + “+”）与带引信的易爆掉落（倒计时弧 + “!”）
    model.drops.append(DropItem("Na", 5, 4))
    model.drops.append(DropItem("MnO4", 7, 4, 2, 1, 1.2, 1.8))
    model.drops.append(DropItem("Cr2O7", 9, 4, 2, 1, 1.2, 1.8))
    # 高能结合警戒计时与近炸引信危险品
    model.hazards.append(HazardItem("he", "HE", 12, 4, 1.0))
    model.hazards.append(HazardItem("ng", "NG", 14, 4, -1.0))
    # 杂质区：一处罩住蛇头（触发 HUD 杂质胶囊），一处独立分布
    model.impurities.append(Impurity(float(head_x), float(head_y), 0.95, 4.0, 6.0))
    model.impurities.append(Impurity(20.5, 12.5, 0.95, 5.0, 6.0))
    assert model.in_impurity is True
    # 高能结合 / 易爆掉落爆炸、火焰与白烟特效
    model.explosions.append(ExplosionFx(12.0, 4.0, 2.0, 0.4, 0.5, "he"))
    model.explosions.append(ExplosionFx(7.0, 4.0, 1.3, 0.3, 0.4, "volatile"))
    model.fires.append(FireZone(9.0, 4.0, 1.1, 0.8, 1.4))
    model.clouds.append(GasCloud("smoke", 12.0, 4.0, 1.8, 1.0, 1.5))

    # 新事件统一走 _handle_events：生成对应飘字，不抛异常
    gs.floats.clear()
    gs._handle_events(
        [
            {
                "kind": "eat_drop",
                "ion": "Na",
                "score": 1,
                "x": 5,
                "y": 4,
                "mult": 1,
                "volatile": False,
            },
            {
                "kind": "eat_drop",
                "ion": "MnO4",
                "score": 2,
                "x": 7,
                "y": 4,
                "mult": 1,
                "volatile": True,
            },
            {"kind": "shatter", "x": 7, "y": 4, "count": 4, "volatile": 1, "safe": 3},
            {"kind": "impurity", "x": 12, "y": 4},
            {"kind": "impurity_slow", "x": head_x, "y": head_y},
            {"kind": "catalyst_blocked"},
            {"kind": "explode", "source": "he", "x": 12, "y": 4},
            {"kind": "explode", "source": "volatile", "x": 7, "y": 4},
        ]
    )
    texts = [item["text"] for item in gs.floats]
    assert texts == [
        "吸收 Na +1",
        "吸收 Mn +2",
        "离子蛇解体！掉落 4 个离子 其中 1 个易爆！",
        "杂质生成！",
        "杂质阻碍！减速",
        "催化被杂质终止！",
        "高能结合爆炸！",
        "易爆离子爆炸！",
    ]
    assert gs.shake == pytest.approx(0.45)

    # 中英文下整帧渲染（角标 / 掉落 / 杂质 / 爆炸 / HUD 杂质胶囊 / 事件飘字）
    app.step(1 / 60)
    app.tr.set_language("en")
    app.step(1 / 60)
    app.tr.set_language("zh")

    # 背景雾气/气泡随时间持续生成并参与整帧渲染
    app.background.update(1.0)
    assert len(app.background.vapors) >= 5
    app.step(1 / 60)


def test_game_scene_renders_five_system_states_and_events(app: App) -> None:
    app.start_game(initial_length=4, injected_group="none")
    gs = app.scene
    model = gs.model
    clear_field(model)
    head_x, head_y = model.head.x, model.head.y

    # 新危险品：干冰、液溴、燃气、有毒气体（含预警倒计时展示）
    model.hazards.append(HazardItem("dryice", "CO2", 18, 2, 18.0))
    model.hazards.append(HazardItem("br2", "BR2", 21, 2, 0.6))
    model.hazards.append(HazardItem("fuel", "FUEL", 24, 2, 0.4))
    model.hazards.append(HazardItem("toxic", "SO2", 27, 2, 0.25))
    # 液溴池、盐晶、连锁引爆队列
    model.pools.append(LiquidPool(23.0, 6.0, 1.6, 6.0, 8.0, 1.8))
    model.crystals.extend([SaltCrystal(18, 6), SaltCrystal(20, 6)])
    model.pending_bursts.append(PendingBurst("ng", 28.0, 10.0, 0.2, 0.35))
    # 新气云：CO₂ 冷雾、燃气云、溴蒸气、SO₂
    model.clouds.extend(
        [
            GasCloud("co2", 6.0, 15.0, 2.0, 2.0, 2.5),
            GasCloud("fuel", 11.0, 15.0, 2.2, 3.2, 4.0),
            GasCloud("br2", 16.0, 15.0, 2.2, 2.2, 2.8),
            GasCloud("so2", 21.0, 15.0, 2.2, 2.6, 3.2),
        ]
    )
    # 新爆炸源与状态：引信、易燃、燃烧、中毒、过饱和浑浊
    model.explosions.append(ExplosionFx(14.0, 5.0, 1.6, 0.4, 0.5, "peroxide"))
    model.explosions.append(ExplosionFx(17.0, 17.0, 1.8, 0.4, 0.5, "azide"))
    model.explosions.append(ExplosionFx(12.0, 13.0, 1.5, 0.4, 0.5, "fuel"))
    model.fuse_kind = "peroxide"
    model.fuse_timer = 1.9
    model.fuse_total = 3.0
    model.flammable_timer = 3.4
    model.toxicity = 76.0
    model.conc = 76.0
    app.bg_sat = model.saturation_fraction
    assert app.bg_sat > 0.0

    # 新事件统一走 _handle_events：生成对应飘字，不抛异常
    # 组合反应（硝基苯附带“苦杏仁味”彩蛋飘字）单独一批，避免超出 24 条飘字上限
    gs.floats.clear()
    gs._handle_events(
        [
            {
                "kind": "combo",
                "id": "nitrobenzene",
                "x": 10,
                "y": 4,
                "score": 4,
                "via": "window",
            },
        ]
    )
    assert [item["text"] for item in gs.floats] == [
        "C₆H₅ + NO₂ → 硝基苯 +4",
        "苦杏仁味……",
    ]
    gs.floats.clear()
    gs._handle_events(
        [
            {"kind": "boil", "x": 11, "y": 4, "amount": 1},
            {"kind": "redox", "x": 12, "y": 4},
            {"kind": "poison", "level": 1, "x": head_x, "y": head_y},
            {"kind": "poison", "level": 2, "x": head_x, "y": head_y},
            {"kind": "poison_tick", "amount": 1, "x": head_x, "y": head_y},
            {
                "kind": "fuse_start",
                "fuse": "peroxide",
                "seconds": 3.0,
                "x": head_x,
                "y": head_y,
            },
            {"kind": "fuse_disarm", "reason": "buffer", "x": head_x, "y": head_y},
            {"kind": "explode", "source": "peroxide", "x": 14, "y": 5},
            {"kind": "explode", "source": "azide", "x": 17, "y": 17},
            {"kind": "explode", "source": "fuel", "x": 12, "y": 13},
            {"kind": "chain", "x": 14, "y": 5, "score": 2},
            {"kind": "ignite", "source": "fire", "x": head_x, "y": head_y},
            {"kind": "extinguish", "reason": "co2", "x": head_x, "y": head_y},
            {"kind": "sublimate", "x": 18, "y": 2},
            {"kind": "pool", "x": 21, "y": 2, "radius": 1.8, "ttl": 8.0},
            {"kind": "corrode", "amount": 1, "x": head_x, "y": head_y},
            {"kind": "crystal", "x": 18, "y": 6},
            {"kind": "dissolve", "x": 20, "y": 6, "count": 2},
            {"kind": "eat_crystal", "x": 18, "y": 6, "score": 3, "mult": 1},
            {"kind": "gas", "gas": "co2", "x": 18, "y": 2},
            {"kind": "gas", "gas": "fuel", "x": 24, "y": 2},
            {"kind": "gas", "gas": "br2", "x": 21, "y": 2},
            {"kind": "gas", "gas": "so2", "x": 27, "y": 2},
        ]
    )
    texts = [item["text"] for item in gs.floats]
    assert texts == [
        "暴沸！蒸汽灼伤 -1",
        "MnO₄⁻ 褪色！",
        "轻度中毒！减速",
        "重度中毒！",
        "中毒 -1 节",
        "过氧基引信启动 3.0s！",
        "引信已拆除！",
        "过氧基爆炸！",
        "叠氮基爆炸！",
        "燃气爆燃！",
        "连锁引爆 +2",
        "引燃！",
        "火焰熄灭",
        "干冰升华！",
        "液溴泄漏！",
        "液溴腐蚀 -1",
        "盐晶析出！",
        "晶体回溶 ×2",
        "盐晶 +3",
        "CO₂ 冷雾！",
        "燃气泄漏！",
        "溴蒸气扩散！",
        "二氧化硫逸出！",
    ]
    assert gs.shake == pytest.approx(0.45)

    # 中英文下整帧渲染（液溴池 / 盐晶 / 干冰 / 引信倒计时弧 / 新气云 /
    # 毒性与状态胶囊 / 过饱和浑浊）
    app.step(1 / 60)
    app.tr.set_language("en")
    app.step(1 / 60)
    app.tr.set_language("zh")

    # 纯燃烧 + 轻度中毒状态下的 HUD 渲染路径
    gs.floats.clear()
    model.fuse_kind = None
    model.fuse_timer = 0.0
    model.flammable_timer = 0.0
    model.burning_timer = 3.2
    model.burning_tick = 0.2
    model.toxicity = 52.0
    model.clouds.clear()
    app.bg_sat = 0.0
    app.step(1 / 60)

    # 中毒致死 → 结算页显示中毒原因（中英文）
    clear_field(model)
    model._game_over("poison")
    finish_to_result(app)
    assert app.scene.summary["reason"] == "poison"
    app.step(1 / 60)
    app.tr.set_language("en")
    app.step(1 / 60)
    app.tr.set_language("zh")


# ---------------------------------------------------------- 第四批：手册/BGM/成就/事件


def test_lab_manual_scene_tabs_navigation_and_saves(app: App, tmp_path: Path) -> None:
    menu = app.scene
    click(app, menu.buttons[2].rect.center)
    assert app.scene_name == "lab"
    lab = app.scene
    assert lab.tab == "achievements"

    # 写入已解锁 / 累计进度 / 图鉴数据并落盘
    achievements.unlock(app.achievement_state, ["score_10", "cum_runs_5"])
    app.achievement_state["counters"]["total_credits"] = 12
    app.achievement_state["counters"]["runs"] = 3
    app.achievement_state["codex"]["kcl"] = 2
    app.achievement_state["codex"]["sulfuric"] = 1
    app.save_achievements()
    app.step(1 / 60)
    app.tr.set_language("en")
    app.step(1 / 60)
    app.tr.set_language("zh")

    # 点击页签切到方程式图鉴并整帧渲染（中英文）
    click(app, lab.tab_buttons["equations"].rect.center)
    assert lab.tab == "equations"
    app.step(1 / 60)
    app.tr.set_language("en")
    app.step(1 / 60)
    app.tr.set_language("zh")
    click(app, lab.tab_buttons["equations"].rect.center)
    assert lab.tab == "equations"

    # 键盘切换：Tab / → / D 下一页，← / A 上一页
    key(app, pygame.K_TAB)
    assert lab.tab == "achievements"
    key(app, pygame.K_RIGHT)
    assert lab.tab == "equations"
    key(app, pygame.K_LEFT)
    assert lab.tab == "achievements"
    key(app, pygame.K_a)
    assert lab.tab == "equations"
    key(app, pygame.K_d)
    assert lab.tab == "achievements"

    # switch 指定初始页签，非法页签回退到成就页
    app.switch("lab", tab="equations")
    assert app.scene_name == "lab" and app.scene.tab == "equations"
    app.step(1 / 60)
    lab.on_enter(tab="bogus")
    assert lab.tab == "achievements"

    # 点击返回按钮回到主菜单
    click(app, lab.back_button.rect.center)
    assert app.scene_name == "menu"

    saved = json.loads(
        config_store.achievements_path(tmp_path).read_text(encoding="utf-8")
    )
    assert set(saved["unlocked"]) == {"score_10", "cum_runs_5"}
    assert saved["counters"]["total_credits"] == 12
    assert saved["counters"]["runs"] == 3
    assert saved["codex"] == {"kcl": 2, "sulfuric": 1}

    # Esc 与 Backspace 同样可以返回主菜单
    click(app, app.scene.buttons[2].rect.center)
    assert app.scene_name == "lab"
    key(app, pygame.K_ESCAPE)
    assert app.scene_name == "menu"
    click(app, app.scene.buttons[2].rect.center)
    key(app, pygame.K_BACKSPACE)
    assert app.scene_name == "menu"


def test_b_key_toggles_bgm_and_persists(tmp_path: Path) -> None:
    first = App(data_dir=tmp_path)
    try:
        assert first.profile["music_on"] is True
        assert first.audio.music_on is True
        assert first.audio.music_track == "menu"
        assert first.audio._music_playing is True
        assert first.audio.music_duck == pytest.approx(1.0)

        key(first, pygame.K_b)
        assert first.audio.music_on is False
        assert first.profile["music_on"] is False
        assert first.audio.music_track == "menu"  # 仍记住当前曲目
        assert first.audio._music_playing is False
        assert read_profile(tmp_path)["music_on"] is False
        # 关闭期间继续推进帧不会重新开始播放
        first.step(1 / 60)
        assert first.audio.music_track == "menu"
        assert first.audio._music_playing is False

        key(first, pygame.K_b)
        assert first.audio.music_on is True
        assert first.profile["music_on"] is True
        assert first.audio._music_playing is True
        assert read_profile(tmp_path)["music_on"] is True
    finally:
        first.close()

    # 重启后沿用档案中的音乐开关
    reopened = App(data_dir=tmp_path)
    try:
        assert reopened.audio.music_on is True
        assert reopened.audio.music_track == "menu"
        assert reopened.audio._music_playing is True
        key(reopened, pygame.K_b)
        assert reopened.audio.music_on is False
        assert read_profile(tmp_path)["music_on"] is False
    finally:
        reopened.close()

    # 以关闭状态启动：只记录目标曲目不播放；M 静音与 B 音乐开关互相独立
    muted = App(data_dir=tmp_path)
    try:
        assert muted.audio.music_on is False
        assert muted.audio.music_track == "menu"
        assert muted.audio._music_playing is False
        key(muted, pygame.K_m)
        assert muted.audio.muted is True
        assert muted.audio.music_on is False
        key(muted, pygame.K_b)
        assert muted.audio.music_on is True
        assert muted.audio.muted is True
    finally:
        muted.close()


def test_music_scene_mapping_ducking_and_intense_switch(app: App) -> None:
    audio = app.audio
    # 主菜单与其它非游戏场景共用主菜单曲
    assert app.scene_name == "menu"
    assert audio.music_track == "menu"
    assert audio.music_duck == pytest.approx(1.0)
    for name in ("skins", "mixing", "lab"):
        app.switch(name)
        assert audio.music_track == "menu"
        assert audio._music_playing is True

    # 达标模式始终为平缓曲，即使出现危险状态也不切高能曲
    app.start_game(mode="goal")
    model = app.scene.model
    clear_field(model)
    assert audio.music_track == "calm"
    model.burning_timer = 2.0
    model.flammable_timer = 2.0
    model.fuse_kind = "peroxide"
    model.toxicity = 50.0
    model.temp = 90.0
    model.endless_stage = 5
    app._sync_music()
    assert audio.music_track == "calm"

    # 无尽模式：低阶且无危险状态为平缓曲
    app.start_game(mode="endless")
    model = app.scene.model
    clear_field(model)

    def reset() -> None:
        model.score = 0
        model.endless_stage = 1
        model.burning_timer = 0.0
        model.flammable_timer = 0.0
        model.fuse_kind = None
        model.temp = 25.0
        model.toxicity = 0.0

    reset()
    app._sync_music()
    assert audio.music_track == "calm"

    comfort_max = float(app.settings["temperature"]["comfort_max"])
    mild = float(app.settings["toxicity"]["mild_threshold"])
    for attr, value in (
        ("endless_stage", 3),
        ("burning_timer", 0.5),
        ("flammable_timer", 2.0),
        ("fuse_kind", "peroxide"),
        ("temp", comfort_max),
        ("toxicity", mild),
    ):
        reset()
        app._sync_music()
        assert audio.music_track == "calm", attr
        setattr(model, attr, value)
        app._sync_music()
        assert audio.music_track == "intense", attr
    # 未到阈值：仍为平缓曲
    reset()
    model.temp = comfort_max - 0.1
    model.toxicity = mild - 1.0
    app._sync_music()
    assert audio.music_track == "calm"

    # 结算场景：切回主菜单曲并压低音量；回到主菜单后恢复
    model._game_over("wall")
    app.settle_game(model)
    assert app.scene_name == "result"
    assert audio.music_track == "menu"
    assert audio.music_duck == pytest.approx(0.55)
    app.step(1 / 60)
    assert app.scene_name == "result"
    assert audio.music_track == "menu"
    assert audio.music_duck == pytest.approx(0.55)
    music_volume = float(app.settings["audio"]["music_volume"])
    assert audio.music_volume * audio.music_duck == pytest.approx(music_volume * 0.55)
    app.switch("menu")
    assert audio.music_duck == pytest.approx(1.0)
    assert audio.music_track == "menu"

    # 关闭 BGM 后切场景只记录目标曲目；重新打开后恢复当前曲目
    key(app, pygame.K_b)
    assert audio.music_on is False
    app.start_game(mode="goal")
    assert audio.music_track == "calm"
    assert audio._music_playing is False
    app.step(1 / 60)
    assert audio._music_playing is False
    key(app, pygame.K_b)
    assert audio.music_on is True
    assert audio.music_track == "calm"
    assert audio._music_playing is True


def test_game_scene_batch4_floats_hud_achievements_and_result(
    app: App, tmp_path: Path
) -> None:
    app.start_game(initial_length=4, injected_group="none", mode="endless")
    gs = app.scene
    model = gs.model
    clear_field(model)
    head = model.head

    # 里程碑横幅展示期间触发成就：不覆盖横幅，只追加飘字并记录本局成就
    gs._milestone_timer = 5.0
    gs._milestone_text = "里程碑达成！"
    gs._handle_events([{"kind": "achievement", "id": "score_30", "x": 20, "y": 10}])
    assert gs._milestone_timer == pytest.approx(5.0)
    assert gs._milestone_text == "里程碑达成！"
    assert [item["text"] for item in gs.floats] == ["成就达成：渐入佳境"]
    assert app.run_achievements == ["score_30"]
    saved = json.loads(
        config_store.achievements_path(tmp_path).read_text(encoding="utf-8")
    )
    assert saved["unlocked"] == {}  # 仅提示与记录，未解锁 state

    # 第四批全部事件统一走 _handle_events：飘字文本 / 配色 / 震动 / 成就横幅
    gs._milestone_timer = 0.0
    gs._milestone_text = ""
    gs.floats.clear()
    gs.shake = 0.0
    app.run_achievements.clear()
    gs._handle_events(
        [
            {
                "kind": "swallow",
                "ion": "Br",
                "ion_id": "Br",
                "role": "oxidizer",
                "rank": 2,
                "source": "field",
                "grow": 1,
                "score": 2,
                "x": 18,
                "y": 10,
            },
            {
                "kind": "redox_shield_start",
                "role": "oxidizer",
                "rank": 6,
                "label": "MnO₄⁻",
            },
            {
                "kind": "redox_shield_start",
                "role": "reducer",
                "rank": 5,
                "label": "Na⁺",
            },
            {
                "kind": "redox_shield_end",
                "role": "oxidizer",
                "label": "MnO₄⁻",
                "x": head.x,
                "y": head.y,
            },
            {
                "kind": "redox_backlash",
                "ion": "Cr₂O₇²⁻",
                "ion_id": "act_Cr2O7",
                "role": "oxidizer",
                "loss": 2,
                "toxicity": 10.0,
                "temp": 29.0,
                "stage": 1,
                "x": 20,
                "y": 10,
            },
            {
                "kind": "stage_up",
                "stage": 4,
                "active_ratio": 0.45,
                "speed_mult": 1.19,
                "x": 20,
                "y": 10,
            },
            {"kind": "level_up", "level": 3, "x": 20, "y": 10},
            {
                "kind": "assembly",
                "id": "sulfuric",
                "text": "SO3H + OH → H2SO4",
                "x": 20,
                "y": 10,
                "score": 9,
                "credits": 3,
                "consumed": 1,
                "quality": "precise",
                "via": "assembly",
            },
            {
                "kind": "assembly_chain",
                "tier": 6,
                "carbons": 6,
                "stability": 0.94,
                "score": 16,
                "grow": 2,
                "shield": True,
                "credits": 4,
                "x": 20,
                "y": 10,
            },
            {
                "kind": "inert",
                "gas": "N2",
                "x": 20,
                "y": 10,
                "score": 1,
                "diluted": 1,
                "toxicity": 16.0,
                "pressure": 15.0,
                "inert_pressure": 5.0,
            },
            {"kind": "achievement", "id": "score_10", "x": 20, "y": 10},
        ]
    )
    assert [item["text"] for item in gs.floats] == [
        "吞噬 Br！+2 增长",
        "氧化还原护盾就绪：MnO₄⁻",
        "氧化还原护盾就绪：Na⁺",
        "氧化还原护盾消散",
        "氧化还原反噬！-2 · 毒性+10",
        "活性提升！无尽第 4 阶",
        "晋升 Lv.3 · 合成技师",
        "SO3H + OH → H2SO4 +9（学分+3）",
        "稳定碳链 C6（稳定度 94%）",
        "惰性稀释！气云缩小 ×1",
        "成就达成：初露锋芒",
    ]
    colors = [item["color"] for item in gs.floats]
    assert colors[0] == (150, 242, 206)
    assert colors[1] == (255, 176, 110)
    assert colors[2] == (140, 210, 255)
    assert colors[3] == (186, 204, 224)
    assert colors[4] == (255, 118, 106)
    assert colors[6] == (255, 232, 140)
    assert colors[-1] == (255, 226, 130)
    assert gs.shake == pytest.approx(0.30)
    # 成就改走徽章弹窗队列，不再占用里程碑横幅
    assert gs._milestone_text == ""
    assert gs._milestone_timer == pytest.approx(0.0)
    assert gs._badge_current == "score_30"
    assert gs._badge_queue == ["score_10"]
    assert gs._badge_timer == pytest.approx(0.0)
    assert app.run_achievements == ["score_10"]

    # ---------- 整帧渲染：无尽 HUD / 护盾环 / 惰性气云 / 活性对手 / 强基团 / 惰性食物
    gs._milestone_timer = 0.0
    gs._milestone_text = ""
    gs.floats.clear()
    gs.shake = 0.0
    model.opponents.append(
        OpponentSnake(
            cells=[(26 + i, 16) for i in range(5)],
            ions=["Cl", "act_MnO4", "Cr2O7", "Cl", "Cl"],
            direction=(1, 0),
        )
    )
    for col, sid in ((24, "ClO"), (26, "S2O8"), (28, "Na"), (30, "Br"), (32, "F")):
        model.strongs.append(FieldItem("strong", sid, col, 6))
    model.foods.append(FieldItem("food", "N2", 22, 4))
    model.foods.append(FieldItem("food", "AR", 24, 4))
    model.clouds.append(GasCloud("inert", 24.0, 13.0, 2.4, 4.0, 4.0))
    model.clouds.append(GasCloud("cl2", 29.0, 13.0, 2.0, 4.0, 4.0))
    model.score = 75  # 无尽第 4 阶（75 // 25 + 1）
    model.level = 3
    model.credits = 8
    model.stats["max_carbon_chain"] = 6
    model.redox_shield = {
        "role": "oxidizer",
        "rank": 6,
        "label": "MnO₄⁻",
        "timer": 5.4,
        "duration": 8.0,
    }
    model.pressure = 20.0
    model.inert_pressure = 12.0
    app.step(1 / 60)
    assert model.endless_stage == 4
    assert model.stats["endless_max_stage"] == 4
    # 本帧模型判定解锁的成就按定义顺序提示并记录
    assert app.run_achievements == [
        "score_10",
        "score_30",
        "carbon_c4",
        "carbon_c6",
        "chemist_lv3",
        "endless_stage_4",
    ]
    # 正在展示的 score_30 与首轮重复被去重，其余新解锁成就依次排队；弹窗计时推进一帧
    assert gs._badge_current == "score_30"
    assert gs._badge_queue == [
        "score_10",
        "carbon_c4",
        "carbon_c6",
        "chemist_lv3",
        "endless_stage_4",
    ]
    assert gs._badge_timer == pytest.approx(1 / 60)
    assert gs._milestone_text == ""
    assert app.audio.music_track == "intense"  # 无尽高阶自动切高能曲
    saved = json.loads(
        config_store.achievements_path(tmp_path).read_text(encoding="utf-8")
    )
    assert set(saved["unlocked"]) == set(app.run_achievements)

    # 英文渲染 + 还原护盾 HUD 胶囊
    app.tr.set_language("en")
    model.redox_shield["role"] = "reducer"
    model.redox_shield["label"] = "Na⁺"
    app.step(1 / 60)
    assert model.redox_shield is not None and model.redox_shield_active is True
    app.tr.set_language("zh")
    app.step(1 / 60)
    assert model.redox_shield is not None and model.redox_shield["timer"] < 5.4

    # ---------- 结算：写入最高分/成就并展示新解锁成就（含结算时判定的累计成就）
    clear_field(model)
    model.redox_shield = None
    model.pressure = 0.0
    model.inert_pressure = 0.0
    model._game_over("redox")
    finish_to_result(app)
    summary = app.scene.summary
    assert summary["mode"] == "endless"
    assert summary["reason"] == "redox"
    assert summary["score"] == 75
    assert summary["length"] == 4
    assert summary["level"] == 3
    assert summary["credits"] == 8
    assert summary["new_record"] is True
    assert summary["best"] == 75
    assert summary["achievements"] == [
        "score_10",
        "score_30",
        "carbon_c4",
        "carbon_c6",
        "chemist_lv3",
        "endless_stage_4",
        "cum_carbon_c6",  # 结算累计最佳碳链达到 6 解锁的跨局成就
    ]
    assert app.scene_name == "result"
    assert app.audio.music_track == "menu"
    assert app.audio.music_duck == pytest.approx(0.55)
    app.step(1 / 60)
    app.tr.set_language("en")
    app.step(1 / 60)
    app.tr.set_language("zh")
    app.step(1 / 60)

    saved = json.loads(
        config_store.achievements_path(tmp_path).read_text(encoding="utf-8")
    )
    assert set(saved["unlocked"]) == set(summary["achievements"])
    assert saved["counters"]["runs"] == 1
    assert saved["counters"]["total_food"] == 0
    assert saved["counters"]["total_equations"] == 0
    assert saved["counters"]["total_credits"] == 8
    assert saved["counters"]["best_score"] == 75
    assert saved["counters"]["best_length"] == 4
    assert saved["counters"]["best_level"] == 3
    assert saved["counters"]["endless_best_stage"] == 4
    assert saved["counters"]["best_carbon_chain"] == 6
    assert saved["codex"] == {}

    # ---------- 第二局（达标模式）：结算时才判定的本局成就在结算阶段解锁并入档
    app.start_game(initial_length=4, injected_group="none", mode="goal")
    assert app.run_achievements == []
    gs2 = app.scene
    model2 = gs2.model
    clear_field(model2)
    model2.score = 32
    model2.stats["equations"] = 5
    model2.stats["drop_eaten"] = 10
    model2.stats["strong_eaten"] = 3
    model2.stats["inert_eaten"] = 5
    model2._game_over("wall")
    finish_to_result(app)
    summary2 = app.scene.summary
    assert summary2["mode"] == "goal"
    assert summary2["reason"] == "wall"
    assert summary2["score"] == 32
    assert summary2["level"] == 1
    assert summary2["credits"] == 0
    assert summary2["achievements"] == [
        "equation_5",
        "drop_10",
        "strong_3",
        "inert_5",
    ]
    # 结算页超过 3 条成就时走折叠行（中英文整帧渲染）
    app.step(1 / 60)
    app.tr.set_language("en")
    app.step(1 / 60)
    app.tr.set_language("zh")
    app.step(1 / 60)

    saved = json.loads(
        config_store.achievements_path(tmp_path).read_text(encoding="utf-8")
    )
    assert set(saved["unlocked"]) == set(summary["achievements"]) | set(
        summary2["achievements"]
    )
    assert len(saved["unlocked"]) == 11
    assert "cum_runs_5" not in saved["unlocked"]
    assert saved["counters"]["runs"] == 2
    assert saved["counters"]["total_food"] == 13
    assert saved["counters"]["total_equations"] == 5
    assert saved["counters"]["total_credits"] == 8
    assert saved["counters"]["best_score"] == 75
    assert saved["counters"]["best_level"] == 3
    assert saved["counters"]["endless_best_stage"] == 4
    assert saved["counters"]["best_carbon_chain"] == 6
    assert saved["codex"] == {}


# ------------------------- 第五批：音乐控制 / 升级弹窗 / 徽章队列 / 三态环境


def test_music_volume_keys_persist_and_osd_fades(tmp_path: Path) -> None:
    app = App(data_dir=tmp_path)
    try:
        settings_file = config_store.settings_path(tmp_path)
        assert OSD_DURATION == pytest.approx(1.2)
        assert MUSIC_VOLUME_STEP == pytest.approx(0.1)
        assert app.audio.music_volume == pytest.approx(0.35)
        assert app.audio.music_on is True and app.audio.muted is False
        assert app.osd_text == "" and app.osd_timer == 0.0

        # “=” / 小键盘加号 提升 10%，写回 settings.json 并弹出中文 OSD
        key(app, pygame.K_EQUALS)
        assert app.audio.music_volume == pytest.approx(0.45)
        assert app.osd_text == "音乐音量 45%"
        assert app.osd_timer == pytest.approx(OSD_DURATION)
        assert app.settings["audio"]["music_volume"] == pytest.approx(0.45)
        saved = json.loads(settings_file.read_text(encoding="utf-8"))
        assert saved["audio"]["music_volume"] == pytest.approx(0.45)

        key(app, pygame.K_PLUS)
        key(app, pygame.K_KP_PLUS)
        assert app.audio.music_volume == pytest.approx(0.65)
        assert app.osd_text == "音乐音量 65%"
        key(app, pygame.K_MINUS)
        assert app.audio.music_volume == pytest.approx(0.55)
        key(app, pygame.K_KP_MINUS)
        assert app.audio.music_volume == pytest.approx(0.45)
        assert app.osd_text == "音乐音量 45%"

        # 上下限钳制在 0~1 并持久化
        app.audio.music_volume = 0.95
        key(app, pygame.K_EQUALS)
        assert app.audio.music_volume == pytest.approx(1.0)
        assert app.osd_text == "音乐音量 100%"
        key(app, pygame.K_EQUALS)
        assert app.audio.music_volume == pytest.approx(1.0)
        saved = json.loads(settings_file.read_text(encoding="utf-8"))
        assert saved["audio"]["music_volume"] == pytest.approx(1.0)
        app.audio.music_volume = 0.05
        key(app, pygame.K_MINUS)
        assert app.audio.music_volume == pytest.approx(0.0)
        assert app.osd_text == "音乐音量 0%"
        key(app, pygame.K_KP_MINUS)
        assert app.audio.music_volume == pytest.approx(0.0)

        # OSD 约 1.2 秒淡出：期间整帧渲染不报错，计时归零后消失
        key(app, pygame.K_EQUALS)
        assert app.audio.music_volume == pytest.approx(0.1)
        assert app.osd_timer == pytest.approx(OSD_DURATION)
        app.step(0.5)
        assert app.osd_timer == pytest.approx(OSD_DURATION - 0.5)
        app.step(1.0)
        assert app.osd_timer == 0.0

        # 全局快捷键在非菜单场景同样生效
        app.switch("lab")
        key(app, pygame.K_KP_PLUS)
        assert app.audio.music_volume == pytest.approx(0.2)
        assert app.osd_text == "音乐音量 20%"
        assert app.osd_timer == pytest.approx(OSD_DURATION)
        app.step(1 / 60)

        # 英文 OSD：音量 / 音乐 / 音效
        key(app, pygame.K_l)
        assert app.tr.lang == "en"
        key(app, pygame.K_MINUS)
        assert app.audio.music_volume == pytest.approx(0.1)
        assert app.osd_text == "Music volume 10%"
        key(app, pygame.K_b)
        assert app.audio.music_on is False
        assert app.profile["music_on"] is False
        assert read_profile(tmp_path)["music_on"] is False
        assert app.osd_text == "Music: Off"
        assert app.audio._music_playing is False
        key(app, pygame.K_b)
        assert app.audio.music_on is True
        assert app.osd_text == "Music: On"
        key(app, pygame.K_m)
        assert app.audio.muted is True
        assert app.osd_text == "Sound: Off"
        key(app, pygame.K_m)
        assert app.audio.muted is False
        assert app.osd_text == "Sound: On"
        key(app, pygame.K_l)
        assert app.tr.lang == "zh"
        app.step(1 / 60)
    finally:
        app.close()

    reopened = App(data_dir=tmp_path)
    try:
        assert reopened.audio.music_volume == pytest.approx(0.1)
        assert reopened.audio.music_on is True and reopened.audio.muted is False
        assert reopened.tr.lang == "zh"
    finally:
        reopened.close()


def test_menu_audio_toolbar_labels_clicks_and_persistence(tmp_path: Path) -> None:
    app = App(data_dir=tmp_path)
    menu = app.scene
    try:
        assert menu.toolbar_rect == pygame.Rect(
            (app.width - 444) // 2, menu.panel_rect.bottom + 20, 444, 44
        )
        assert menu.toolbar_rect.centerx == app.width // 2
        assert len(menu.toolbar_buttons) == 4
        assert menu.volume_rect.size == (70, 30)
        for button in menu.toolbar_buttons:
            assert menu.toolbar_rect.contains(button.rect)
        assert menu.toolbar_rect.contains(menu.volume_rect)
        sound, music, minus, plus = menu.toolbar_buttons
        assert sound.text_key == "menu.sound_on" and music.text_key == "menu.music_on"
        assert minus.text == "−" and plus.text == "＋"
        assert menu._toolbar_label(sound) == "音效：开"
        assert menu._toolbar_label(music) == "音乐：开"
        assert menu._toolbar_label(minus) is None and menu._toolbar_label(plus) is None

        # 悬停高亮与整帧渲染
        app.handle_event(
            pygame.event.Event(
                pygame.MOUSEMOTION,
                pos=sound.rect.center,
                rel=(0, 0),
                buttons=(0, 0, 0),
            )
        )
        assert sound.hovered is True and music.hovered is False
        app.step(1 / 60)
        assert menu.toolbar_buttons[0].hovered is True
        app.handle_event(
            pygame.event.Event(
                pygame.MOUSEMOTION, pos=(0, 0), rel=(0, 0), buttons=(0, 0, 0)
            )
        )
        assert sound.hovered is False

        # 音效开关：互切并写入档案
        click(app, sound.rect.center)
        assert app.audio.muted is True
        assert read_profile(tmp_path)["muted"] is True
        assert menu._toolbar_label(sound) == "音效：关"
        assert app.osd_text == "音效：关"
        assert app.osd_timer == pytest.approx(OSD_DURATION)
        click(app, sound.rect.center)
        assert app.audio.muted is False
        assert menu._toolbar_label(sound) == "音效：开"
        assert app.osd_text == "音效：开"
        click(app, sound.rect.center)
        assert app.audio.muted is True
        assert menu._toolbar_label(sound) == "音效：关"

        # 音乐开关：关闭后停止播放，再开恢复播放
        click(app, music.rect.center)
        assert app.audio.music_on is False
        assert app.audio._music_playing is False
        assert read_profile(tmp_path)["music_on"] is False
        assert menu._toolbar_label(music) == "音乐：关"
        assert app.osd_text == "音乐：关"
        click(app, music.rect.center)
        assert app.audio.music_on is True
        assert app.audio._music_playing is True
        assert menu._toolbar_label(music) == "音乐：开"
        assert app.osd_text == "音乐：开"
        click(app, music.rect.center)
        assert app.audio.music_on is False
        assert menu._toolbar_label(music) == "音乐：关"

        # 音乐音量 −／＋：步进 0.1 并写回 settings.json
        click(app, minus.rect.center)
        assert app.audio.music_volume == pytest.approx(0.25)
        assert app.osd_text == "音乐音量 25%"
        saved = json.loads(
            config_store.settings_path(tmp_path).read_text(encoding="utf-8")
        )
        assert saved["audio"]["music_volume"] == pytest.approx(0.25)
        click(app, plus.rect.center)
        assert app.audio.music_volume == pytest.approx(0.35)
        assert app.osd_text == "音乐音量 35%"
        app.audio.music_volume = 0.95
        click(app, plus.rect.center)
        assert app.audio.music_volume == pytest.approx(1.0)
        assert app.osd_text == "音乐音量 100%"
        click(app, plus.rect.center)
        assert app.audio.music_volume == pytest.approx(1.0)
        app.audio.music_volume = 0.15
        click(app, plus.rect.center)
        assert app.audio.music_volume == pytest.approx(0.25)
        assert app.osd_text == "音乐音量 25%"

        # 英文标签与整帧渲染
        key(app, pygame.K_l)
        assert app.tr.lang == "en"
        assert menu._toolbar_label(sound) == "Sound: Off"
        assert menu._toolbar_label(music) == "Music: Off"
        app.step(1 / 60)
    finally:
        app.close()

    reopened = App(data_dir=tmp_path)
    try:
        assert reopened.tr.lang == "en"
        assert reopened.audio.muted is True
        assert reopened.audio.music_on is False
        assert reopened.audio._music_playing is False
        assert reopened.audio.music_volume == pytest.approx(0.25)
        assert reopened.profile["music_on"] is False
    finally:
        reopened.close()


def test_pause_toolbar_audio_controls_and_render(app: App, tmp_path: Path) -> None:
    app.start_game(
        initial_length=4, injected_group="none", mode="goal", difficulty="normal"
    )
    gs = app.scene
    model = gs.model
    clear_field(model)
    cx = app.width // 2
    assert gs.pause_toolbar_rect == pygame.Rect(cx - 192, 508, 384, 36)
    panel = pygame.Rect(cx - 240, 172, 480, 408)
    assert panel.contains(gs.pause_toolbar_rect)
    assert gs.pause_buttons[-1].rect.bottom < gs.pause_toolbar_rect.top
    assert len(gs.pause_toolbar) == 4
    for button in gs.pause_toolbar:
        assert gs.pause_toolbar_rect.contains(button.rect)
    sound, music, minus, plus = gs.pause_toolbar
    assert sound.text_key == "menu.sound_on" and music.text_key == "menu.music_on"
    assert minus.text == "−" and plus.text == "＋"
    assert gs.pause_volume_rect.size == (60, 30)
    assert gs.pause_toolbar_rect.contains(gs.pause_volume_rect)
    assert gs._audio_toolbar_label(sound) == "音效：开"
    assert gs._audio_toolbar_label(music) == "音乐：开"
    assert gs._audio_toolbar_label(minus) is None
    assert gs._audio_toolbar_label(plus) is None

    key(app, pygame.K_SPACE)
    assert gs.paused is True
    t0, acc0 = model.time, model.move_acc
    # 悬停工具条按钮并渲染中文暂停面板（含底部音频工具条）
    app.handle_event(
        pygame.event.Event(
            pygame.MOUSEMOTION,
            pos=sound.rect.center,
            rel=(0, 0),
            buttons=(0, 0, 0),
        )
    )
    assert sound.hovered is True and music.hovered is False
    app.step(1 / 60)
    assert gs.paused is True
    assert model.time == pytest.approx(t0)
    assert model.move_acc == pytest.approx(acc0)

    # 暂停面板内的音效 / 音乐开关与音量按钮
    click(app, sound.rect.center)
    assert app.audio.muted is True
    assert gs._audio_toolbar_label(sound) == "音效：关"
    assert app.osd_text == "音效：关"
    assert read_profile(tmp_path)["muted"] is True
    assert gs.paused is True
    click(app, sound.rect.center)
    assert app.audio.muted is False
    assert gs._audio_toolbar_label(sound) == "音效：开"
    click(app, music.rect.center)
    assert app.audio.music_on is False
    assert gs._audio_toolbar_label(music) == "音乐：关"
    assert app.osd_text == "音乐：关"
    assert read_profile(tmp_path)["music_on"] is False
    assert app.audio._music_playing is False
    assert gs.paused is True
    click(app, minus.rect.center)
    assert app.audio.music_volume == pytest.approx(0.25)
    assert app.osd_text == "音乐音量 25%"
    saved = json.loads(config_store.settings_path(tmp_path).read_text(encoding="utf-8"))
    assert saved["audio"]["music_volume"] == pytest.approx(0.25)
    click(app, plus.rect.center)
    assert app.audio.music_volume == pytest.approx(0.35)
    assert app.osd_text == "音乐音量 35%"
    app.step(1 / 60)
    assert gs.paused is True
    assert model.time == pytest.approx(t0)

    # 英文暂停面板整帧渲染
    key(app, pygame.K_l)
    assert app.tr.lang == "en"
    assert gs._audio_toolbar_label(sound) == "Sound: On"
    assert gs._audio_toolbar_label(music) == "Music: Off"
    app.step(1 / 60)
    assert gs.paused is True
    assert model.time == pytest.approx(t0)

    # 暂停面板其它按钮不受工具条影响：继续后模型恢复推进
    click(app, gs.pause_buttons[0].rect.center)
    assert gs.paused is False
    app.step(0.2)
    assert model.time > t0
    # 再次暂停后可用“返回菜单”按钮
    key(app, pygame.K_SPACE)
    assert gs.paused is True
    click(app, gs.pause_buttons[3].rect.center)
    assert app.scene_name == "menu"


def test_upgrade_modal_freezes_game_and_accepts_keys_and_clicks(
    app: App, tmp_path: Path
) -> None:
    app.start_game(
        initial_length=4, injected_group="none", mode="goal", difficulty="normal"
    )
    gs = app.scene
    model = gs.model
    clear_field(model)
    model.pop_events()  # 丢弃开局生成对手/食物等初始事件，便于精确断言飘字
    assert gs._upgrade_pending() is False
    assert len(gs.upgrade_buttons) == 3
    for index, button in enumerate(gs.upgrade_buttons):
        assert app.screen.get_rect().contains(button.rect)
        if index:
            assert button.rect.x > gs.upgrade_buttons[index - 1].rect.right
            assert button.rect.y == gs.upgrade_buttons[0].rect.y
    # 没有待选升级时点选择无效
    gs._pick_upgrade("grow")
    assert model.length == 4 and model.pending_upgrades == []

    model.pending_upgrades.append(2)
    assert gs._upgrade_pending() is True
    time0, acc0 = model.time, model.move_acc
    head0 = (model.head.x, model.head.y)
    dirs_before = list(model.pending_dirs)
    app.step(0.1)
    # 弹窗期间对局冻结：时间、累计移动与蛇头均不推进
    assert model.time == pytest.approx(time0)
    assert model.move_acc == pytest.approx(acc0)
    assert (model.head.x, model.head.y) == head0
    assert list(model.pending_dirs) == dirs_before
    # 方向键与暂停键被弹窗吞掉
    key(app, pygame.K_UP)
    key(app, pygame.K_SPACE)
    assert list(model.pending_dirs) == dirs_before
    assert gs.paused is False and gs._upgrade_pending() is True

    # 键盘数字键 1：增长链节 +2
    floats_before = len(gs.floats)
    key(app, pygame.K_1)
    assert model.length == 6
    assert model.pending_upgrades == []
    assert gs._upgrade_pending() is False
    assert len(gs.floats) == floats_before + 1
    assert gs.floats[-1]["text"] == "升级：碳链 +2 节"
    # 弹窗关闭后模型恢复推进
    app.step(0.1)
    assert model.time > time0

    # 队列剩余多项 + 小键盘 2：移速升级，队列只弹出队首
    model.pending_upgrades.extend([3, 4])
    assert gs._upgrade_pending() is True
    key(app, pygame.K_KP2)
    assert model.upgrade_speed_stacks == 1
    assert model.pending_upgrades == [4]
    assert gs._upgrade_pending() is True
    assert gs.floats[-1]["text"] == "升级：移速 +10%（1 层）"

    # 待选时英文渲染 + 悬停卡片高亮
    app.tr.set_language("en")
    app.handle_event(
        pygame.event.Event(
            pygame.MOUSEMOTION,
            pos=gs.upgrade_buttons[1].rect.center,
            rel=(0, 0),
            buttons=(0, 0, 0),
        )
    )
    assert gs.upgrade_buttons[1].hovered is True
    assert gs.upgrade_buttons[0].hovered is False
    app.step(1 / 60)
    # 鼠标点击第 3 张卡（阻滞对手）：敌方行动间隔 +15% 并清空队列
    click(app, gs.upgrade_buttons[2].rect.center)
    assert model.upgrade_slow_stacks == 1
    assert model.pending_upgrades == []
    assert gs._upgrade_pending() is False
    assert gs.floats[-1]["text"] == "Upgrade: rivals slower 15% (1 stacks)"

    # 满层选项置灰：键盘与点击均不生效，也不产生飘字或出队
    model.upgrade_speed_stacks = 3
    model.pending_upgrades.append(2)
    before_len = model.length
    floats_before = len(gs.floats)
    key(app, pygame.K_2)
    assert model.upgrade_speed_stacks == 3
    assert model.pending_upgrades == [2]
    assert gs._upgrade_pending() is True
    app.step(1 / 60)
    click(app, gs.upgrade_buttons[1].rect.center)
    assert model.upgrade_speed_stacks == 3
    assert model.pending_upgrades == [2]
    assert len(gs.floats) == floats_before
    # 仅剩“增长”可选：点击第 1 张卡生效
    click(app, gs.upgrade_buttons[0].rect.center)
    assert model.length == before_len + 2
    assert model.pending_upgrades == []
    assert gs._upgrade_pending() is False
    assert gs.floats[-1]["text"] == "Upgrade: +2 segments"
    app.tr.set_language("zh")
    app.step(1 / 60)


def test_badge_popup_queue_timing_and_render(app: App) -> None:
    app.start_game(
        initial_length=4, injected_group="none", mode="goal", difficulty="normal"
    )
    gs = app.scene
    model = gs.model
    clear_field(model)
    assert gs._badge_current is None
    assert gs._badge_queue == []
    assert gs._badge_timer == 0.0
    assert (BADGE_SLIDE_IN, BADGE_HOLD, BADGE_SLIDE_OUT) == (0.35, 2.4, 0.3)
    assert BADGE_CARD_SIZE == (380, 84)
    total = BADGE_SLIDE_IN + BADGE_HOLD + BADGE_SLIDE_OUT
    assert total == pytest.approx(3.05)

    gs._push_badge("")
    assert gs._badge_current is None
    gs._push_badge("score_10")
    assert gs._badge_current == "score_10"
    assert gs._badge_timer == 0.0
    assert gs._badge_queue == []
    # 正在展示或已排队的同名徽章不重复入队
    gs._push_badge("score_10")
    gs._push_badge("score_30")
    gs._push_badge("score_30")
    gs._push_badge("chemist_lv3")
    assert gs._badge_current == "score_10"
    assert gs._badge_queue == ["score_30", "chemist_lv3"]

    # 滑入 / 停留 / 滑出三阶段整帧渲染（滑出阶段切英文）均不报错
    for timer in (0.1, 1.4, 2.9):
        gs._badge_timer = timer
        if timer > 2.5:
            app.tr.set_language("en")
        app.step(1 / 60)
        assert gs._badge_current == "score_10"
    app.tr.set_language("zh")

    # 直接校验弹窗绘制：透明画布上只有居中的徽章卡片
    surface = pygame.Surface((app.width, app.height), pygame.SRCALPHA)
    surface.fill((0, 0, 0, 0))
    gs._badge_timer = 0.5
    gs._render_badge_popup(surface)
    rect = surface.get_bounding_rect()
    assert rect.size == BADGE_CARD_SIZE
    assert rect.centerx == app.width // 2
    assert rect.top == gs.field_y + 66
    assert surface.get_at((rect.x + 48, rect.y + 42)).a > 0
    assert surface.get_at((rect.x - 5, rect.y - 5)).a == 0
    # 滑入中途卡片位于更左侧
    slide_in = pygame.Surface((app.width, app.height), pygame.SRCALPHA)
    gs._badge_timer = 0.1
    gs._render_badge_popup(slide_in)
    assert slide_in.get_bounding_rect().x < rect.x
    # 无待展示徽章时不绘制
    gs._badge_current = None
    empty = pygame.Surface((app.width, app.height), pygame.SRCALPHA)
    gs._render_badge_popup(empty)
    assert empty.get_bounding_rect().width == 0
    gs._badge_current = "score_10"

    # 运行态 update 正常推进计时，到达总时长后依次切换队列
    gs._badge_timer = 0.5
    app.step(1 / 60)
    assert gs._badge_timer == pytest.approx(0.5 + 1 / 60)
    gs._update_badge_popup(total - gs._badge_timer + 0.001)
    assert gs._badge_current == "score_30"
    assert gs._badge_queue == ["chemist_lv3"]
    assert gs._badge_timer == 0.0
    gs._update_badge_popup(total - 0.01)
    assert gs._badge_current == "score_30"
    gs._badge_timer = 0.0
    gs._update_badge_popup(total + 0.01)
    assert gs._badge_current == "chemist_lv3"
    assert gs._badge_queue == []
    gs._update_badge_popup(total + 0.01)
    assert gs._badge_current is None
    assert gs._badge_timer == 0.0
    gs._update_badge_popup(1.0)
    assert gs._badge_current is None


def test_game_scene_batch5_renders_medium_quiz_particles_and_vol(app: App) -> None:
    app.start_game(
        initial_length=6, injected_group="none", mode="goal", difficulty="normal"
    )
    gs = app.scene
    model = gs.model
    clear_field(model)
    bank = quiz.build_bank(config_store.DEFAULT_SETTINGS, random.Random(3))
    question = next(q for q in bank if not q.is_equation)
    ends = [(14, 6), (18, 6)]
    gates = [(15, 6), (16, 6), (17, 6)]
    for ex, ey in ends:
        model.obstacles.append(Obstacle(ex, ey, 1))
    wall = GateWall(
        ends=ends,
        gates=gates,
        question=question,
        state="active",
        penalty="hazard",
        axis="h",
    )
    model.gate_walls.append(wall)
    model.active_gate = wall
    model.quiz_timer = model.quiz_time_limit
    model.obstacles.append(Obstacle(20, 4, 0))
    model.obstacles.append(Obstacle(21, 4, 2))
    model.particles.extend(
        [FieldItem("micro", "MICRO", 22, 8), FieldItem("micro", "MICRO", 24, 12)]
    )
    model.opponents.append(
        OpponentSnake(
            cells=[(23, 16), (24, 16), (25, 16), (26, 16)],
            ions=["Na", "Cl", "VOL", "Cl"],
            direction=(1, 0),
            vol_timers=[0.0, 0.0, 4.0, 0.0],
        )
    )

    # 答题弹窗单独绘制：弹窗激活时出现约 720 宽的卡片（中英文），关闭后不绘制
    card = pygame.Surface((app.width, app.height), pygame.SRCALPHA)
    gs._render_quiz_modal(card, model)
    bounds = card.get_bounding_rect()
    assert bounds.width >= 700 and bounds.height >= 200
    app.tr.set_language("en")
    en_card = pygame.Surface((app.width, app.height), pygame.SRCALPHA)
    gs._render_quiz_modal(en_card, model)
    en_bounds = en_card.get_bounding_rect()
    assert en_bounds.width >= 700 and en_bounds.height >= 200
    app.tr.set_language("zh")
    assert len(gs.quiz_option_rects) == 3 and gs.quiz_skip_rect is not None
    model.active_gate = None
    model.quiz_timer = 0.0
    blank = pygame.Surface((app.width, app.height), pygame.SRCALPHA)
    gs._render_quiz_modal(blank, model)
    assert blank.get_bounding_rect().width == 0

    # 固相：障碍 / 答题墙 / 微粒 / 带引信的微粒对手蛇 中英文整帧渲染
    assert model.medium_stage == "solid"
    app.step(1 / 60)
    app.tr.set_language("en")
    app.step(1 / 60)
    app.tr.set_language("zh")
    assert model.medium_stage == "solid"

    # 固相 → 液相：障碍与答题墙溶解、生成微粒，并弹出对应飘字与里程碑横幅
    model.time = 34.95
    app.step(0.1)
    assert model.medium_stage == "liquid"
    assert model.obstacles == [] and model.gate_walls == []
    assert len(model.particles) == int(model.cfg["medium"]["particle_target"]) == 10
    assert len(model.opponents) == 1
    opp = model.opponents[0]
    assert "VOL" in opp.ions
    assert opp.vol_timers[opp.ions.index("VOL")] > 0.0
    texts = [item["text"] for item in gs.floats]
    assert "进入液相！障碍溶解" in texts
    assert "门墙崩解" in texts
    assert "障碍溶解 ×2" in texts
    assert gs._milestone_text == "进入液相！障碍溶解"
    assert gs._milestone_timer > 0.0
    # 液相整帧渲染（中英文）：微粒与微粒段对手蛇
    app.step(1 / 60)
    app.tr.set_language("en")
    app.step(1 / 60)
    app.tr.set_language("zh")
    assert model.medium_stage == "liquid"
    # 取远离蛇头的场地顶部条带平均亮度：单像素易被随机微粒干扰
    strip = pygame.Rect(gs.field_x + 4, gs.field_y + 4, gs.field_w - 8, 40)
    liquid_bright = sum(
        pygame.transform.average_color(app.screen.subsurface(strip))[:3]
    )

    # 液相 → 气相：微粒清空、迷雾笼罩，视野半径生效
    model.time = 74.95
    app.step(0.1)
    assert model.medium_stage == "gas"
    assert model.visibility_radius == pytest.approx(7.0)
    assert model.particles == []
    assert gs._milestone_text == "进入气相！迷雾笼罩"
    assert gs._milestone_timer > 0.0
    assert "进入气相！迷雾笼罩" in [item["text"] for item in gs.floats]
    app.step(1 / 60)
    assert model.visibility_radius == pytest.approx(7.0)
    # 远离蛇头的场地顶部被灰白迷雾覆盖，整体亮度明显高于液相期
    gas_bright = sum(pygame.transform.average_color(app.screen.subsurface(strip))[:3])
    assert gas_bright > liquid_bright + 150
    app.tr.set_language("en")
    app.step(1 / 60)
    assert model.visibility_radius == pytest.approx(7.0)
    app.tr.set_language("zh")
    app.step(1 / 60)


def _quiz_modal_setup(app: App, seed: int) -> tuple[Any, Any, list[quiz.Question]]:
    """进入对局并清场，蛇头停在 (10,8) 朝右，返回可摆放在 3 格外的墙位。"""
    app.start_game(initial_length=6, injected_group="none", difficulty="normal")
    app.step(1 / 60)
    gs = app.scene
    model = gs.model
    clear_field(model)
    model.segments = [Segment(10, 8 + i) for i in range(6)]
    model.direction = (1, 0)
    model.pending_dirs.clear()
    model.move_acc = 0.0
    bank = quiz.build_bank(config_store.DEFAULT_SETTINGS, random.Random(seed))
    return gs, model, [q for q in bank if not q.is_equation]


def _drop_quiz_wall(model: Any, question: quiz.Question, penalty: str) -> GateWall:
    ends = [(12, 8), (16, 8)]
    gates = [(13, 8), (14, 8), (15, 8)]
    for ex, ey in ends:
        model.obstacles.append(Obstacle(ex, ey, 1))
    wall = GateWall(
        ends=ends, gates=gates, question=question, penalty=penalty, axis="h"
    )
    model.gate_walls.append(wall)
    return wall


def test_game_scene_quiz_modal_freezes_and_answers_by_key(app: App) -> None:
    gs, model, curated = _quiz_modal_setup(app, seed=5)
    assert model.medium_stage == "solid"
    question = curated[0]
    wall = _drop_quiz_wall(model, question, "hazard")

    # 逼近门墙 3 格 → 弹出答题弹窗并冻结对局
    app.step(0.1)
    assert model.active_gate is wall
    assert gs._quiz_pending() is True
    assert model.quiz_timer == pytest.approx(15.0)
    head = (model.head.x, model.head.y)
    time_before = model.time
    for _ in range(10):
        app.step(0.1)
    assert (model.head.x, model.head.y) == head
    assert model.time == pytest.approx(time_before)
    assert model.quiz_timer == pytest.approx(14.0, abs=0.02)
    # 弹窗期间暂停键不响应；选项与跳过命中区已生成
    key(app, pygame.K_SPACE)
    assert gs.paused is False and model.active_gate is wall
    assert len(gs.quiz_option_rects) == 3 and gs.quiz_skip_rect is not None

    # 按数字键作答：选对 → 奖励 +2 节 +6 分，整墙碎裂
    length_before = model.length
    key(app, (pygame.K_1, pygame.K_2, pygame.K_3)[question.answer])
    assert model.active_gate is None and wall.state == "done"
    assert model.gate_walls == [] and model.obstacles == []
    assert model.length == length_before + 2
    assert model.score == 6
    assert model.state == "running"
    assert gs._quiz_pending() is False
    assert any("答对！" in item["text"] for item in gs.floats)


def test_game_scene_quiz_modal_wrong_click_skip_and_timeout(app: App) -> None:
    gs, model, curated = _quiz_modal_setup(app, seed=9)

    # ① 鼠标点错选项：按墙预设追加 1 条对手蛇，整墙碎裂
    q1 = curated[0]
    wall = _drop_quiz_wall(model, q1, "opponent")
    app.step(0.1)
    assert model.active_gate is wall
    click(app, gs.quiz_option_rects[(q1.answer + 1) % 3].center)
    assert model.active_gate is None and wall.state == "done"
    assert model.gate_walls == [] and model.obstacles == []
    assert len(model.opponents) == 1 and model.hazards == []
    assert model.length == 6 and model.score == 0
    assert any("答错！" in item["text"] for item in gs.floats)
    model.opponents.clear()

    # ② 点击跳过按钮：链长 −1，无追加惩罚，整墙碎裂
    wall = _drop_quiz_wall(model, curated[1], "hazard")
    app.step(0.1)
    assert model.active_gate is wall
    skip_rect = gs.quiz_skip_rect
    assert skip_rect is not None
    click(app, skip_rect.center)
    assert model.active_gate is None and wall.state == "done"
    assert model.gate_walls == [] and model.obstacles == []
    assert model.length == 5 and model.score == 0
    assert model.hazards == [] and model.opponents == []
    assert any("跳过答题" in item["text"] for item in gs.floats)

    # ③ 倒计时归零：自动按跳过结算（超时链长 −1）
    wall = _drop_quiz_wall(model, curated[2], "hazard")
    app.step(0.1)
    assert model.active_gate is wall
    app.step(model.quiz_time_limit + 0.5)
    assert model.active_gate is None and wall.state == "done"
    assert model.gate_walls == [] and model.obstacles == []
    assert model.length == 4
    assert model.state == "running"
    assert any("超时未答" in item["text"] for item in gs.floats)


def test_lab_manual_renders_unlocked_and_locked_badge_motifs(app: App) -> None:
    defs = achievements.DEFINITIONS
    assert len(defs) >= 8
    unlocked = [definition.id for definition in defs[::2]]
    app.achievement_state["unlocked"] = {aid: "2026-12-15T00:00:00" for aid in unlocked}
    app.switch("lab")
    lab = app.scene
    assert lab.tab == "achievements"
    app.step(1 / 60)
    assert lab.tab == "achievements"
    app.tr.set_language("en")
    app.step(1 / 60)
    # 切到方程式页再切回成就页，徽章网格仍可整帧渲染
    click(app, lab.tab_buttons["equations"].rect.center)
    assert lab.tab == "equations"
    app.step(1 / 60)
    click(app, lab.tab_buttons["achievements"].rect.center)
    assert lab.tab == "achievements"
    app.step(1 / 60)
