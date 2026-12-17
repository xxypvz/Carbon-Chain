"""badges 徽章绘制单元测试：纹样映射、解锁/未解锁配色与可重复绘制。"""

from __future__ import annotations

import pygame
from src.modules import achievements, badges


def _surface() -> pygame.Surface:
    surface = pygame.Surface((96, 96), pygame.SRCALPHA)
    surface.fill((0, 0, 0, 0))
    return surface


def test_every_achievement_maps_to_known_motif() -> None:
    assert len(badges.BADGE_MOTIF_NAMES) == 8
    assert set(achievements.BADGE_MOTIFS) == {
        definition.id for definition in achievements.DEFINITIONS
    }
    for motif in badges.BADGE_MOTIF_NAMES:
        assert motif in achievements.BADGE_MOTIF_COLORS
        assert motif in badges._MOTIF_DRAWERS
    for definition in achievements.DEFINITIONS:
        assert badges.badge_motif(definition.id) in badges.BADGE_MOTIF_NAMES
        color = badges.badge_color(definition.id)
        assert isinstance(color, tuple) and len(color) == 3
    assert badges.badge_motif("unknown_id") == "star"


def test_draw_badge_unlocked_and_locked_differ() -> None:
    unlocked = _surface()
    locked = _surface()
    badges.draw_badge(unlocked, (48, 48), 30, "score_10", unlocked=True)
    badges.draw_badge(locked, (48, 48), 30, "score_10", unlocked=False)
    # 中心与环形区域都已上色
    assert unlocked.get_at((48, 48)).a > 0
    assert unlocked.get_at((48, 20)).a > 0
    # 解锁版主色为金色外环，未解锁版为灰色
    ring_u = unlocked.get_at((48, 19))
    ring_l = locked.get_at((48, 19))
    assert ring_u.r > ring_u.b + 60
    assert abs(ring_l.r - ring_l.g) < 30 and abs(ring_l.g - ring_l.b) < 30


def test_draw_badge_all_motifs_and_alpha_layer() -> None:
    for motif in badges.BADGE_MOTIF_NAMES:
        aid = next(
            key for key, value in achievements.BADGE_MOTIFS.items() if value == motif
        )
        surface = _surface()
        badges.draw_badge(surface, (48, 48), 30, aid, unlocked=True)
        assert surface.get_at((48, 48)).a > 0
        assert surface.get_bounding_rect().width >= 50
    # 半透明绘制走独立图层，不应抛错
    faded = _surface()
    badges.draw_badge(faded, (48, 48), 28, "chemist_lv3", unlocked=True, alpha=120)
    assert faded.get_at((48, 20)).a > 0
    # 极小半径也不崩溃
    tiny = _surface()
    badges.draw_badge(tiny, (48, 48), 2, "cum_runs_5", unlocked=False)


def _close_pixels(
    surface: pygame.Surface, color: tuple[int, int, int], tol: int = 8
) -> int:
    count = 0
    for x in range(surface.get_width()):
        for y in range(surface.get_height()):
            pixel = surface.get_at((x, y))
            if pixel.a == 0:
                continue
            if all(abs(pixel[i] - color[i]) <= tol for i in range(3)):
                count += 1
    return count


def test_unlocked_badge_uses_tier_metal_ring_and_star_pips() -> None:
    # 同一纹样的不同等级：外环取铜 / 银 / 金 / 铂金的等级金属色
    order = ["score_10", "score_30", "score_60"]
    surfaces = []
    for aid in order:
        surface = _surface()
        badges.draw_badge(surface, (48, 48), 30, aid, unlocked=True)
        surfaces.append(surface)
        tier = achievements.tier_of(aid)
        assert badges.badge_tier(aid) == tier
        assert badges.badge_ring_color(aid) == achievements.tier_color(tier)
        ring = surface.get_at((48, 19))[:3]
        expected = achievements.tier_color(tier)
        assert all(abs(ring[i] - expected[i]) <= 6 for i in range(3)), (
            aid,
            ring,
            expected,
        )
    assert [achievements.tier_of(aid) for aid in order] == [1, 2, 3]
    # 第四级（铂金）偏蓝白，与金 / 银可区分
    platinum = _surface()
    badges.draw_badge(platinum, (48, 48), 30, "cum_score_100", unlocked=True)
    assert achievements.tier_of("cum_score_100") == 4
    p_ring = platinum.get_at((48, 19))[:3]
    assert p_ring[2] > p_ring[0] - 20
    # 底部星标数量随等级增加：3 级星标像素明显多于 1 级，未解锁无星标
    pip_surfaces = {1: surfaces[0], 3: surfaces[2]}
    counts = {}
    for tier, surface in pip_surfaces.items():
        pip_col = badges._mix(achievements.tier_color(tier), badges._CORE_LIGHT, 0.3)
        # 只看徽章下半部的星标区域（排除 Motif 主体）
        lower = surface.subsurface(pygame.Rect(0, 48, 96, 40)).copy()
        counts[tier] = _close_pixels(lower, pip_col)
    assert counts[3] > counts[1] > 0
    locked = _surface()
    badges.draw_badge(locked, (48, 48), 30, "cum_score_100", unlocked=False)
    lower_locked = locked.subsurface(pygame.Rect(0, 48, 96, 40)).copy()
    assert (
        _close_pixels(
            lower_locked, badges._mix(badges._LOCKED, badges._CORE_LIGHT, 0.3)
        )
        == 0
    )


def test_high_tier_score_badge_uses_legend_ring_and_number_pill() -> None:
    pygame.init()
    for aid, tier, band_color in (
        ("score_360", 8, (120, 230, 255)),
        ("score_550", 10, (196, 150, 255)),
        ("score_1200", 15, (255, 122, 102)),
    ):
        assert achievements.tier_of(aid) == tier
        surface = _surface()
        badges.draw_badge(surface, (48, 48), 30, aid, unlocked=True)
        ring = surface.get_at((48, 19))[:3]
        assert all(abs(ring[i] - band_color[i]) <= 6 for i in range(3)), (
            aid,
            ring,
            band_color,
        )
        # Lv.5+ 不再画密集星标，底部深色胶囊内有等级数字
        lower = surface.subsurface(pygame.Rect(0, 48, 96, 40)).copy()
        label_col = badges._mix(band_color, badges._CORE_LIGHT, 0.45)
        assert _close_pixels(lower, label_col, tol=24) > 0, aid
        assert _close_pixels(lower, badges._PIP_BACK, tol=6) > 0, aid
        assert badges.badge_ring_color(aid) == band_color
    # 极小半径与半透明绘制不崩溃
    tiny = _surface()
    badges.draw_badge(tiny, (48, 48), 2, "score_1200", unlocked=True)
    faded = _surface()
    badges.draw_badge(faded, (48, 48), 28, "score_1200", unlocked=True, alpha=120)
    assert faded.get_at((48, 20)).a > 0


def test_draw_cert_seal_earned_locked_alpha_and_tiny() -> None:
    pygame.init()
    for rank in achievements.RANKS:
        surface = _surface()
        badges.draw_cert_seal(surface, (48, 48), 30, rank.index, earned=True)
        ring = surface.get_at((48, 19))[:3]
        assert all(abs(ring[i] - rank.color[i]) <= 6 for i in range(3)), (
            rank.id,
            ring,
            rank.color,
        )
        # 内盘与星徽数字区域已上色
        assert surface.get_at((48, 48)).a > 0
        assert surface.get_bounding_rect().width >= 50
    # 未获得：外环为灰色，与解锁色可区分
    locked = _surface()
    badges.draw_cert_seal(locked, (48, 48), 30, 3, earned=False)
    ring = locked.get_at((48, 19))[:3]
    assert abs(ring[0] - ring[1]) < 30 and abs(ring[1] - ring[2]) < 30
    assert locked.get_at((48, 48)).a > 0
    # 未知档位回退到第 1 档，不抛错
    fallback = _surface()
    badges.draw_cert_seal(fallback, (48, 48), 24, 99, earned=True)
    assert fallback.get_at((48, 48)).a > 0
    # 半透明与极小半径
    faded = _surface()
    badges.draw_cert_seal(faded, (48, 48), 28, 2, earned=True, alpha=120)
    assert faded.get_at((48, 20)).a > 0
    tiny = _surface()
    badges.draw_cert_seal(tiny, (48, 48), 2, 1, earned=False)
