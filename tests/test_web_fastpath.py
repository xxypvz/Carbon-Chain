"""网页快贴路径测试：预混文字贴片、半透明面板/矩形、FlatSprite 与分子蛇头底片。

这些分支只在 `App.is_web` 打开 `ui.set_fast_alpha(True)` 后生效，桌面渲染仍走
逐像素 alpha；测试同时断言两条路径的像素结果一致（或仅在容差内不同）。
"""

from __future__ import annotations

import pygame
import pytest
from src.modules import sprites, ui


@pytest.fixture(autouse=True)
def _fast_alpha_session():
    pygame.init()
    ui.set_fast_alpha(False)
    ui.clear_font_cache()
    yield
    ui.set_fast_alpha(False)
    ui.clear_font_cache()


def _max_channel_delta(a: pygame.Color, b: pygame.Color) -> int:
    return max(abs(a[i] - b[i]) for i in range(3))


def test_premix_matches_alpha_composite() -> None:
    dst = pygame.Surface((6, 6), pygame.SRCALPHA)
    dst.fill((210, 40, 90, 255))
    src = pygame.Surface((6, 6), pygame.SRCALPHA)
    src.fill((10, 20, 30, 128))
    dst.blit(src, (0, 0))
    assert (
        _max_channel_delta(
            ui.premix((10, 20, 30), 128, (210, 40, 90)), dst.get_at((1, 1))
        )
        <= 1
    )
    assert ui.premix((10, 20, 30), 255, (210, 40, 90)) == (10, 20, 30)
    assert ui.premix((10, 20, 30), 0, (210, 40, 90)) == (210, 40, 90)


def test_tint_rect_fast_path_matches_srcalpha_blend() -> None:
    base = pygame.Surface((140, 70))
    base.fill((70, 90, 120))
    ui.set_fast_alpha(True)
    ui.tint_rect(base, (12, 8, 90, 44), (240, 200, 90), 120)
    ref = pygame.Surface((140, 70))
    ref.fill((70, 90, 120))
    overlay = pygame.Surface((90, 44), pygame.SRCALPHA)
    overlay.fill((240, 200, 90, 120))
    ref.blit(overlay, (12, 8))
    for pos in ((20, 16), (60, 30), (95, 45), (100, 55)):
        assert _max_channel_delta(base.get_at(pos), ref.get_at(pos)) <= 2
    # 矩形外不受影响，alpha=0 直接返回
    assert base.get_at((2, 2)) == ref.get_at((2, 2))
    untouched = base.copy()
    ui.tint_rect(base, (0, 0, 140, 70), (255, 0, 0), 0)
    assert pygame.image.tobytes(base, "RGB") == pygame.image.tobytes(untouched, "RGB")


def test_tint_rect_on_srcalpha_target_keeps_pixel_alpha() -> None:
    dst = pygame.Surface((40, 20), pygame.SRCALPHA)
    ui.set_fast_alpha(True)
    ui.tint_rect(dst, (0, 0, 40, 20), (10, 20, 30), 90)
    assert dst.get_at((5, 5))[:3] == (10, 20, 30)
    assert dst.get_at((5, 5))[3] == 90


def test_draw_text_fast_tile_matches_plain_and_caches() -> None:
    ui.set_fast_alpha(True)
    surf = pygame.Surface((360, 90))
    surf.fill((18, 26, 44))
    rect = ui.draw_text(
        surf, "碳链 CuSO₄", 22, (232, 242, 254), (180, 45), anchor="center"
    )
    assert len(ui._text_tile_cache) == 1
    assert len(ui._text_ink_cache) == 1
    ui.draw_text(surf, "碳链 CuSO₄", 22, (232, 242, 254), (180, 45), anchor="center")
    assert len(ui._text_tile_cache) == 1

    ref = pygame.Surface((360, 90))
    ref.fill((18, 26, 44))
    ui.set_fast_alpha(False)
    ref_rect = ui.draw_text(
        ref, "碳链 CuSO₄", 22, (232, 242, 254), (180, 45), anchor="center"
    )
    ui.set_fast_alpha(True)
    assert rect == ref_rect
    assert pygame.image.tobytes(surf, "RGB") == pygame.image.tobytes(ref, "RGB")


def test_draw_text_fast_tile_disabled_writes_no_tile() -> None:
    ui.set_fast_alpha(True)
    surf = pygame.Surface((260, 80))
    surf.fill((12, 18, 30))
    ui.draw_text(
        surf,
        "音乐音量 35%",
        18,
        (210, 220, 235),
        (130, 40),
        anchor="center",
        bold=True,
        fast_tile=False,
    )
    assert ui._text_tile_cache == {}
    assert ui._text_cache  # 图层本身仍复用字体缓存


def test_draw_text_falls_back_on_hard_edge() -> None:
    ui.set_fast_alpha(True)
    surf = pygame.Surface((320, 130))
    surf.fill((246, 248, 252), pygame.Rect(0, 0, 320, 62))
    surf.fill((12, 16, 26), pygame.Rect(0, 62, 320, 68))
    rect = ui.draw_text(surf, "边界", 26, (250, 250, 250), (160, 62), anchor="center")
    # 上下锚点不共线（跨硬边界）→ 退回逐像素贴图，不生成预混块
    assert ui._text_tile_cache == {}

    ref = pygame.Surface((320, 130))
    ref.fill((246, 248, 252), pygame.Rect(0, 0, 320, 62))
    ref.fill((12, 16, 26), pygame.Rect(0, 62, 320, 68))
    ui.set_fast_alpha(False)
    ref_rect = ui.draw_text(
        ref, "边界", 26, (250, 250, 250), (160, 62), anchor="center"
    )
    ui.set_fast_alpha(True)
    assert rect == ref_rect
    assert pygame.image.tobytes(surf, "RGB") == pygame.image.tobytes(ref, "RGB")


def test_draw_text_tile_follows_vertical_gradient() -> None:
    ui.set_fast_alpha(True)
    surf = pygame.Surface((320, 120))
    for y in range(120):
        col = 20 + y // 4
        surf.fill((col, col + 8, col + 20), pygame.Rect(0, y, 320, 1))
    ui.draw_text(surf, "开始游戏", 22, (240, 246, 252), (160, 60), anchor="center")
    tiles = list(ui._text_tile_cache.values())
    assert len(tiles) == 1
    tile = tiles[0]
    assert tile.get_at((0, 0))[:3] != tile.get_at((0, tile.get_height() - 1))[:3]
    ref = pygame.Surface((320, 120))
    for y in range(120):
        col = 20 + y // 4
        ref.fill((col, col + 8, col + 20), pygame.Rect(0, y, 320, 1))
    ui.set_fast_alpha(False)
    ui.draw_text(ref, "开始游戏", 22, (240, 246, 252), (160, 60), anchor="center")
    ui.set_fast_alpha(True)
    # 贴片按行插值跟随竖向渐变，与逐像素混合仅有一档量化差
    for pos in ((160, 60), (150, 52), (170, 68), (140, 60)):
        assert _max_channel_delta(surf.get_at(pos), ref.get_at(pos)) <= 3


def test_draw_panel_fast_path_matches_plain_within_tolerance() -> None:
    rect = pygame.Rect(16, 12, 180, 56)
    fast = pygame.Surface((220, 90))
    fast.fill((30, 44, 66))
    ui.set_fast_alpha(True)
    ui.draw_panel(
        fast, rect, fill=(12, 20, 34), border=(110, 170, 225), radius=14, alpha=215
    )
    ref = pygame.Surface((220, 90))
    ref.fill((30, 44, 66))
    ui.set_fast_alpha(False)
    ui.draw_panel(
        ref, rect, fill=(12, 20, 34), border=(110, 170, 225), radius=14, alpha=215
    )
    ui.set_fast_alpha(True)
    for pos in ((rect.centerx, rect.centery), (30, 40), (190, 40), (40, 20), (120, 66)):
        assert _max_channel_delta(fast.get_at(pos), ref.get_at(pos)) <= 6


def test_flat_sprite_structure_and_blit() -> None:
    sprite = pygame.Surface((80, 40), pygame.SRCALPHA)
    pygame.draw.rect(sprite, (200, 60, 60, 180), sprite.get_rect(), border_radius=10)
    flat = ui.FlatSprite(sprite, (10, 20, 30), (40, 50, 60), corner=10)
    assert flat.size == (80, 40)
    assert flat.corner == 10
    assert not (flat.opaque.get_flags() & pygame.SRCALPHA)
    assert ui.FlatSprite(sprite, (10, 20, 30), (40, 50, 60), corner=99).corner == 20

    dst = pygame.Surface((120, 60))
    dst.fill((5, 5, 5))
    ref = dst.copy()
    ref.blit(sprite, (20, 10))
    flat.blit(dst, (20, 10))
    # 中心区为预混不透明像素：只取决于 flat.opaque，与目标底色无关
    assert dst.get_at((60, 30)) == flat.opaque.get_at((40, 20))
    assert dst.get_at((60, 30)) != ref.get_at((60, 30))
    # 角块仍用原 SRCALPHA 精灵逐像素混合，保留精确圆角
    assert dst.get_at((20, 10)) == ref.get_at((20, 10))
    assert dst.get_at((21, 11)) == ref.get_at((21, 11))


def test_molecule_tile_cache_halo_and_solid_bg() -> None:
    ui.set_fast_alpha(True)
    sprite = pygame.Surface((24, 24), pygame.SRCALPHA)
    pygame.draw.circle(sprite, (210, 214, 226, 255), (12, 12), 4)
    plain = sprites._molecule_tile(sprite, 24, (20, 30, 40), None)
    again = sprites._molecule_tile(sprite, 24, (20, 30, 40), None)
    assert plain is again
    assert not (plain.get_flags() & pygame.SRCALPHA)
    assert plain.get_at((0, 0))[:3] == (20, 30, 40)
    haloed = sprites._molecule_tile(sprite, 24, (20, 30, 40), ((255, 0, 0), 120, 9))
    assert haloed is not plain
    # 光晕按预混实色画在底片上（半径 9 内、蛇头外）
    assert (
        _max_channel_delta(
            haloed.get_at((12, 6)), ui.premix((255, 0, 0), 120, (20, 30, 40))
        )
        <= 2
    )
    assert haloed.get_at((0, 0))[:3] == (20, 30, 40)
    assert sprites._molecule_tile(sprite, 24, (60, 70, 80), None) is not plain


def test_draw_molecule_head_bg_path_paints_opaque_tile() -> None:
    ui.set_fast_alpha(True)
    dst = pygame.Surface((140, 140))
    dst.fill((5, 5, 5))
    rect = sprites.draw_molecule_head(
        dst, (70, 70), 36, "graphite", (159, 176, 196), bg=(30, 40, 50)
    )
    assert dst.get_at(rect.topleft)[:3] == (30, 40, 50)
    assert dst.get_at((rect.x + 1, rect.bottom - 2))[:3] == (30, 40, 50)

    plain = pygame.Surface((140, 140))
    plain.fill((5, 5, 5))
    ui.set_fast_alpha(False)
    ref_rect = sprites.draw_molecule_head(
        plain, (70, 70), 36, "graphite", (159, 176, 196), bg=(30, 40, 50)
    )
    ui.set_fast_alpha(True)
    assert ref_rect == rect
    # 关闭快贴后 bg 被忽略，贴片四角仍是原底色
    assert plain.get_at(ref_rect.topleft)[:3] == (5, 5, 5)


def test_button_fast_tile_flag_forwarded() -> None:
    ui.set_fast_alpha(True)
    surf = pygame.Surface((240, 80))
    surf.fill((20, 28, 44))
    slow = ui.Button(
        (20, 20, 200, 40), text="圆形按钮", action=lambda: None, fast_tile=False
    )
    slow.draw(surf, None)
    assert ui._text_tile_cache == {}
    fast = ui.Button((20, 20, 200, 40), text="普通按钮", action=lambda: None)
    fast.draw(surf, None)
    assert len(ui._text_tile_cache) == 1
