"""应用流程集成测试：在无头模式下驱动 App，验证场景切换、交互与存档。"""

from __future__ import annotations

import json
from pathlib import Path

import pygame
import pytest
from src.modules import config_store
from src.modules.app import App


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
    model.node = None
    model.node_cooldown = 999.0
    model.fh_spawn_timer = 999.0
    model.hazard_spawn_timer = 999.0
    model.opponent_respawn_timer = 999.0
    model.hit_cooldown = 0.0


# --------------------------------------------------------------------- 启动与冒烟


def test_app_boots_into_menu_with_audio_loaded(app: App) -> None:
    assert app.scene_name == "menu"
    assert app.scene is app.scenes["menu"]
    assert app.audio.available is True
    assert len(app.audio.sounds) == 12
    assert app.screen.get_size() == (1280, 800)
    assert app.profile["language"] == "zh"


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
    click(app, scene.btn_start.rect.center)

    assert app.scene_name == "game"
    model = app.scene.model
    assert model.length == 6
    assert model.segments[-1].group == "C6H5"
    assert model.score == 3
    saved = read_profile(tmp_path)
    assert saved["skin"] == "cu_aqua"
    assert saved["initial_length"] == 6
    assert saved["injected_group"] == "C6H5"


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
        "reason": "wall",
        "new_record": True,
        "best": 12,
    }
    assert app.highscore == 12
    assert config_store.load_highscore(tmp_path) == 12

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
    assert app.highscore == 12

    # 结算场景按 Esc 返回菜单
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


def test_win_pending_enter_continues_endless(app: App) -> None:
    app.start_game()
    gs = app.scene
    model = gs.model
    clear_field(model)
    model.score = 30
    model._check_win()
    assert model.state == "win_pending" and model.won is True
    app.step(1 / 60)
    assert model.state == "win_pending"
    head_before = (model.head.x, model.head.y)
    key(app, pygame.K_RETURN)
    assert model.state == "running"
    app.step(0.5)
    assert (model.head.x, model.head.y) != head_before
    assert model.state == "running"  # 达标提示只触发一次


def test_win_pending_e_settles_and_records_win(app: App) -> None:
    app.start_game()
    gs = app.scene
    model = gs.model
    model.score = 30
    model._check_win()
    app.step(1 / 60)
    assert model.state == "win_pending"
    key(app, pygame.K_e)
    assert app.scene_name == "result"
    assert app.scene.summary["won"] is True
    assert app.scene.summary["score"] == 30
    assert app.scene.summary["new_record"] is True
    assert app.highscore == 30


def test_pause_menu_does_not_save_highscore(app: App, tmp_path: Path) -> None:
    app.start_game()
    app.scene.model.score = 9
    key(app, pygame.K_ESCAPE)
    assert app.scene.paused is True
    click(app, app.scene.pause_buttons[3].rect.center)  # 返回菜单（不保存最高分）
    assert app.scene_name == "menu"
    assert app.highscore == 0
    assert config_store.load_highscore(tmp_path) == 0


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


def test_direction_keys_and_global_shortcuts_in_game(app: App) -> None:
    app.start_game(initial_length=4, injected_group="none")
    gs = app.scene
    model = gs.model
    clear_field(model)
    assert model.direction == (1, 0)
    key(app, pygame.K_UP)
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

    # 全局快捷键在游戏中也生效且不会误触发暂停
    key(app, pygame.K_m)
    key(app, pygame.K_l)
    assert app.audio.muted is True
    assert app.tr.lang == "en"
    assert gs.paused is False


def test_mouse_aim_queues_direction(app: App, monkeypatch: pytest.MonkeyPatch) -> None:
    app.start_game(initial_length=4, injected_group="none")
    gs = app.scene
    model = gs.model
    clear_field(model)
    head_px = gs.field_x + (model.head.x + 0.5) * gs.cell
    head_py = gs.field_y + (model.head.y + 0.5) * gs.cell
    monkeypatch.setattr(
        pygame.mouse, "get_pos", lambda: (int(head_px), int(head_py - 150))
    )
    gs._mouse_active = 1.0
    gs.update(0.02)
    assert model.pending_dirs[-1] == (0, -1)
    gs.update(0.3)
    assert model.direction == (0, -1)
