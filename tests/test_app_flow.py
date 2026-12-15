"""应用流程集成测试：在无头模式下驱动 App，验证场景切换、交互与存档。"""

from __future__ import annotations

import json
from pathlib import Path

import pygame
import pytest
from src.modules import config_store
from src.modules.app import App
from src.modules.core.game_model import (
    DropItem,
    ExplosionFx,
    FieldItem,
    FireZone,
    GasCloud,
    HazardItem,
    Impurity,
    LiquidPool,
    PendingBurst,
    SaltCrystal,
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
    for name in ("menu", "skins", "mixing"):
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
    assert model.current_speed == pytest.approx(7.0)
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
    assert app.scene.model.current_speed == pytest.approx(5.2)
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
    assert model.current_speed == pytest.approx(7.0)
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
    assert restarted.current_speed == pytest.approx(7.0)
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
    assert again.current_speed == pytest.approx(7.0)
    assert again.cfg["opponent"]["count"] == 4
    app.start_game(difficulty="easy")
    easy_model = app.scene.model
    assert easy_model.difficulty == "easy"
    assert easy_model.custom is None
    assert easy_model.current_speed == pytest.approx(5.2)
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
