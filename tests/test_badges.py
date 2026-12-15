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
