"""UI 组件测试：上下标富文本排版、面板/进度条绘制、按钮交互。"""

from __future__ import annotations

import pygame
import pytest
from src.modules import ui
from src.modules.sprites import draw_benzene, draw_snake_head


@pytest.fixture(scope="module", autouse=True)
def _pygame_session():
    pygame.init()
    yield
    pygame.quit()


def test_split_script_runs_groups_sub_and_superscripts() -> None:
    runs = ui._split_script_runs("CuSO₄×2")
    assert runs == [("normal", "CuSO"), ("sub", "4"), ("normal", "×2")]
    runs = ui._split_script_runs("[Cu(H₂O)₄]²⁺")
    assert runs == [
        ("normal", "[Cu(H"),
        ("sub", "2"),
        ("normal", "O)"),
        ("sub", "4"),
        ("normal", "]"),
        ("sup", "2+"),
    ]
    assert ui._split_script_runs("plain") == [("normal", "plain")]


def test_text_width_accounts_for_scripts() -> None:
    plain = ui.text_width("CuSO", 24)
    with_sub = ui.text_width("CuSO₄", 24)
    assert with_sub > plain
    assert ui.text_width("H₂O", 24) > ui.text_width("HO", 24)


def test_draw_text_plain_and_scripted_anchor_and_pixels() -> None:
    surface = pygame.Surface((320, 80), pygame.SRCALPHA)
    plain = ui.draw_text(
        surface, "H2O", 24, (255, 255, 255), (160, 40), anchor="center"
    )
    assert plain.center == (160, 40)
    surface.fill((0, 0, 0, 0))
    scripted = ui.draw_text(
        surface, "H₂O", 24, (255, 255, 255), (160, 40), anchor="center", shadow=False
    )
    assert scripted.center == (160, 40)
    assert scripted.w > 0 and scripted.h > 0
    clip = scripted.clip(surface.get_rect())
    assert surface.subsurface(clip).get_bounding_rect(min_alpha=1).size != (0, 0)


def test_draw_text_shadow_and_anchors() -> None:
    surface = pygame.Surface((320, 80), pygame.SRCALPHA)
    rect = ui.draw_text(
        surface, "CO₂", 22, (200, 220, 240), (300, 10), anchor="topright"
    )
    assert rect.topright == (300, 10)
    rect = ui.draw_text(
        surface, "碳链", 22, (200, 220, 240), (10, 70), anchor="bottomleft"
    )
    assert rect.bottomleft == (10, 70)


def test_draw_panel_and_bar_ratio() -> None:
    surface = pygame.Surface((240, 80))
    surface.fill((0, 0, 0))
    ui.draw_panel(
        surface, pygame.Rect(10, 10, 100, 40), fill=(10, 20, 30), border=(90, 140, 200)
    )
    assert surface.get_at((50, 30))[:3] != (0, 0, 0)
    surface.fill((0, 0, 0))
    ui.draw_bar(surface, (10, 10, 200, 16), 50, 100, (0, 255, 0), bg=(20, 20, 20))
    assert surface.get_at((30, 18))[:3] == (0, 255, 0)
    assert surface.get_at((190, 18))[:3] == (20, 20, 20)
    surface.fill((0, 0, 0))
    ui.draw_bar(surface, (10, 10, 200, 16), 500, 100, (255, 0, 0), bg=(20, 20, 20))
    assert surface.get_at((208, 18))[:3] == (255, 0, 0)
    surface.fill((0, 0, 0))
    ui.draw_bar(surface, (10, 10, 200, 16), 0, 100, (0, 0, 255), bg=(20, 20, 20))
    assert surface.get_at((30, 18))[:3] == (20, 20, 20)


def test_button_hover_click_and_disabled() -> None:
    calls: list[str] = []
    button = ui.Button((10, 10, 100, 40), text="OK", action=lambda: calls.append("hit"))
    move_in = pygame.event.Event(
        pygame.MOUSEMOTION, pos=(50, 30), rel=(0, 0), buttons=(0, 0, 0)
    )
    move_out = pygame.event.Event(
        pygame.MOUSEMOTION, pos=(300, 300), rel=(0, 0), buttons=(0, 0, 0)
    )
    assert button.handle_event(move_in) is False
    assert button.hovered is True
    button.handle_event(move_out)
    assert button.hovered is False
    down_out = pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(300, 300), button=1)
    assert button.handle_event(down_out) is False
    down_in = pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(50, 30), button=1)
    assert button.handle_event(down_in) is True
    assert calls == ["hit"]
    button.enabled = False
    assert button.handle_event(down_in) is False
    assert calls == ["hit"]
    button.enabled = True
    button.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(50, 30), button=3)
    )
    assert calls == ["hit"]


def test_button_draw_uses_i18n_or_override_text() -> None:
    class FakeTranslator:
        def t(self, key: str) -> str:
            return {"menu.start": "开始游戏"}.get(key, key)

    surface = pygame.Surface((200, 80))
    surface.fill((0, 0, 0))
    button = ui.Button((20, 20, 160, 40), text_key="menu.start", primary=True)
    button.draw(surface, FakeTranslator())
    assert button.label(FakeTranslator()) == "开始游戏"
    button_with_text = ui.Button((20, 20, 160, 40), text="+")
    assert button_with_text.label(FakeTranslator()) == "+"


def test_clear_font_cache_rebuilds_fonts() -> None:
    font = ui.get_font(18)
    assert ui.get_font(18) is font
    ui.clear_font_cache()
    assert ui.get_font(18) is not font


def test_sprites_draw_helpers() -> None:
    from src.modules import sprites

    surface = pygame.Surface((200, 200), pygame.SRCALPHA)
    rect = draw_snake_head(surface, (100, 100), 32, (159, 176, 196), direction=(1, 0))
    assert rect.center == (100, 100)
    for direction in ((0, -1), (-1, 0), (0, 1)):
        draw_snake_head(surface, (100, 100), 28, (63, 160, 255), direction=direction)
    draw_benzene(surface, (100, 100), 40, (120, 165, 210), width=3, fill=(16, 28, 46))
    assert surface.get_at((100, 100))[:3] != (0, 0, 0)
    sprites.clear_caches()


def test_sprites_sphere_bond_and_cache() -> None:
    from src.modules import sprites

    sprites.clear_caches()
    first = sprites.sphere_surface(8, (200, 80, 70))
    assert sprites.sphere_surface(8, (200, 80, 70)) is first
    sprites.clear_caches()
    assert sprites.sphere_surface(8, (200, 80, 70)) is not first
    surface = pygame.Surface((160, 120), pygame.SRCALPHA)
    rect = sprites.draw_sphere(surface, (50, 50), 12.4, (86, 136, 246))
    assert rect.center == (50, 50)
    assert rect.width == 24
    assert surface.get_at((50, 50))[3] > 0
    sprites.draw_bond(surface, (20, 90), (140, 90), (230, 200, 90), width=5)
    assert surface.get_at((80, 90))[:3] == (230, 200, 90)
    sprites.draw_bond(surface, (10, 10), (10, 10), (255, 255, 255))  # 同点不绘制
    sprites.clear_caches()


def test_molecule_heads_cover_all_skins_and_directions() -> None:
    from src.modules import sprites
    from src.modules.chemistry import SKINS

    sprites.clear_caches()
    assert set(sprites.MOLECULE_HEADS) == {str(s["id"]) for s in SKINS}
    for skin in SKINS:
        skin_id = str(skin["id"])
        atoms = sprites.MOLECULE_HEADS[skin_id]["atoms"]
        assert atoms, skin_id
        for _ax, _ay, ar, color in atoms:
            assert ar > 0
            assert len(color) == 3
    surface = pygame.Surface((600, 420), pygame.SRCALPHA)
    for index, skin in enumerate(SKINS):
        cx = 60 + (index % 4) * 140
        cy = 50 + (index // 4) * 100
        direction = ((1, 0), (-1, 0), (0, 1), (0, -1))[index % 4]
        before = pygame.image.tobytes(surface, "RGBA")
        rect = sprites.draw_molecule_head(
            surface,
            (cx, cy),
            48,
            str(skin["id"]),
            tuple(skin["color"]),
            direction=direction,
            outline=(255, 220, 120) if index % 2 == 0 else None,
            time=0.25,
        )
        assert rect.center == (cx, cy)
        assert pygame.image.tobytes(surface, "RGBA") != before, skin["id"]
    # 未知皮肤与非法方向走兜底分支也不报错
    sprites.draw_molecule_head(
        surface, (500, 380), 36, "unknown", (120, 130, 150), direction=(2, 3)
    )
    sprites.clear_caches()


def test_group_branches_cover_all_side_groups() -> None:
    from src.modules import sprites
    from src.modules.config_store import DEFAULT_SETTINGS

    side_groups = {
        key
        for key, data in DEFAULT_SETTINGS["groups"].items()
        if data["attach"] == "side"
    }
    covered = set(sprites.GROUP_BRANCHES) | {"C6H5"}
    assert side_groups <= covered
    surface = pygame.Surface((400, 320), pygame.SRCALPHA)
    for index, group_id in enumerate(sorted(side_groups)):
        before = pygame.image.tobytes(surface, "RGBA")
        outward = ((1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0))[index % 4]
        sprites.draw_group_branch(
            surface,
            (50 + (index % 5) * 70, 60 + (index // 5) * 90),
            outward,
            10.0,
            group_id,
            (150, 120, 200),
            crowded=index % 2 == 0,
            pulse=0.5,
        )
        assert pygame.image.tobytes(surface, "RGBA") != before, group_id
    # 零向量外伸方向走兜底分支也不报错
    sprites.draw_group_branch(surface, (200, 280), (0.0, 0.0), 8.0, "OH", (200, 80, 70))
    sprites.clear_caches()
