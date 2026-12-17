"""成就徽章的矢量绘制（8 种纹样：star / chain / flask / ladder /
infinity / drop / spark / medal）。

badges.py 只负责画：给定中心、半径与成就 id，在目标 Surface 上画出
带外环的圆形徽章；未解锁时画成灰色剪影；解锁后外环按勋章等级取色
（Lv.1–4 铜 / 银 / 金 / 铂金，Lv.5–8 钻石，Lv.9–12 星耀，Lv.13–15 传奇），
纹样仍按种类取色，底部 Lv.1–4 用星标数量、Lv.5+ 用等级数字标记。
"""

from __future__ import annotations

import math

import pygame

from . import achievements, ui

BADGE_MOTIF_NAMES: tuple[str, ...] = (
    "star",
    "chain",
    "flask",
    "ladder",
    "infinity",
    "drop",
    "spark",
    "medal",
)

_RING_DARK = (20, 28, 44)
_LOCKED = (104, 114, 128)
_LOCKED_DISK = (26, 32, 44)
_UNLOCKED_DISK = (18, 26, 42)
_PIP_BACK = (10, 16, 28)
_CORE_LIGHT = (250, 252, 255)


def badge_motif(achievement_id: str) -> str:
    return achievements.BADGE_MOTIFS.get(achievement_id, "star")


def badge_color(achievement_id: str) -> tuple[int, int, int]:
    return achievements.BADGE_MOTIF_COLORS.get(
        badge_motif(achievement_id), (255, 208, 84)
    )


def badge_tier(achievement_id: str) -> int:
    return achievements.tier_of(achievement_id)


def badge_ring_color(achievement_id: str) -> tuple[int, int, int]:
    """解锁徽章外环的等级色：铜 / 银 / 金 / 铂金 → 钻石 → 星耀 → 传奇。"""
    return achievements.tier_color(badge_tier(achievement_id))


def _mix(
    a: tuple[int, int, int], b: tuple[int, int, int], t: float
) -> tuple[int, int, int]:
    return (
        int(round(a[0] + (b[0] - a[0]) * t)),
        int(round(a[1] + (b[1] - a[1]) * t)),
        int(round(a[2] + (b[2] - a[2]) * t)),
    )


def _star_points(
    cx: float, cy: float, outer: float, inner: float, n: int = 5
) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    for i in range(n * 2):
        angle = -math.pi / 2 + i * math.pi / n
        radius = outer if i % 2 == 0 else inner
        pts.append((cx + math.cos(angle) * radius, cy + math.sin(angle) * radius))
    return pts


def _poly(
    surface: pygame.Surface, pts: list[tuple[float, float]], color: tuple[int, int, int]
) -> None:
    pygame.draw.polygon(
        surface, color, [(int(round(x)), int(round(y))) for x, y in pts]
    )


def _draw_star(
    surface: pygame.Surface, cx: float, cy: float, r: float, col: tuple[int, int, int]
) -> None:
    _poly(surface, _star_points(cx, cy - r * 0.04, r * 0.78, r * 0.34), col)
    pygame.draw.circle(
        surface,
        _CORE_LIGHT,
        (int(cx - r * 0.16), int(cy - r * 0.2)),
        max(1, int(r * 0.09)),
    )


def _draw_chain(
    surface: pygame.Surface, cx: float, cy: float, r: float, col: tuple[int, int, int]
) -> None:
    pts = [
        (cx - r * 0.46, cy - r * 0.32),
        (cx - r * 0.08, cy - r * 0.06),
        (cx + r * 0.34, cy + r * 0.28),
    ]
    link_r = r * 0.30
    for px, py in pts:
        pygame.draw.circle(
            surface, col, (int(px), int(py)), max(2, int(link_r)), max(2, int(r * 0.15))
        )
    for i in range(2):
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        pygame.draw.line(
            surface,
            col,
            (int(x0), int(y0)),
            (int(x1), int(y1)),
            max(2, int(r * 0.12)),
        )
    pygame.draw.circle(
        surface, _CORE_LIGHT, (int(pts[1][0]), int(pts[1][1])), max(1, int(r * 0.10))
    )


def _draw_flask(
    surface: pygame.Surface, cx: float, cy: float, r: float, col: tuple[int, int, int]
) -> None:
    tube = max(2, int(r * 0.11))
    neck_w = r * 0.30
    top = cy - r * 0.62
    mid = cy - r * 0.10
    bottom = cy + r * 0.56
    half_bottom = r * 0.58
    pygame.draw.line(
        surface, col, (int(cx - neck_w), int(top)), (int(cx - neck_w), int(mid)), tube
    )
    pygame.draw.line(
        surface, col, (int(cx + neck_w), int(top)), (int(cx + neck_w), int(mid)), tube
    )
    pygame.draw.line(
        surface, col, (int(cx - neck_w), int(top)), (int(cx + neck_w), int(top)), tube
    )
    body = [
        (cx - neck_w, mid),
        (cx + neck_w, mid),
        (cx + half_bottom, bottom - r * 0.08),
        (cx + half_bottom * 0.72, bottom),
        (cx - half_bottom * 0.72, bottom),
        (cx - half_bottom, bottom - r * 0.08),
    ]
    _poly(surface, body, _mix(col, _UNLOCKED_DISK, 0.38))
    pygame.draw.polygon(
        surface,
        col,
        [(int(round(x)), int(round(y))) for x, y in body],
        tube,
    )
    liquid = [
        (cx - r * 0.38, cy + r * 0.16),
        (cx + r * 0.38, cy + r * 0.16),
        (cx + half_bottom * 0.66, bottom - tube * 0.6),
        (cx - half_bottom * 0.66, bottom - tube * 0.6),
    ]
    _poly(surface, liquid, col)
    for bx, by, br in (
        (-r * 0.10, cy + r * 0.38, r * 0.09),
        (r * 0.14, cy + r * 0.26, r * 0.07),
    ):
        pygame.draw.circle(
            surface, _CORE_LIGHT, (int(cx + bx), int(cy + by)), max(1, int(br))
        )


def _draw_ladder(
    surface: pygame.Surface, cx: float, cy: float, r: float, col: tuple[int, int, int]
) -> None:
    w = r * 0.46
    top = cy - r * 0.58
    bottom = cy + r * 0.58
    tube = max(2, int(r * 0.12))
    pygame.draw.line(
        surface, col, (int(cx - w), int(top)), (int(cx - w), int(bottom)), tube
    )
    pygame.draw.line(
        surface, col, (int(cx + w), int(top)), (int(cx + w), int(bottom)), tube
    )
    rungs = 4
    for i in range(rungs):
        y = top + (bottom - top) * (i + 0.5) / rungs
        pygame.draw.line(
            surface, col, (int(cx - w), int(y)), (int(cx + w), int(y)), tube
        )
    # 顶部小星芒，寓意升级
    _poly(
        surface, _star_points(cx, top - r * 0.06, r * 0.22, r * 0.09, n=4), _CORE_LIGHT
    )


def _draw_infinity(
    surface: pygame.Surface, cx: float, cy: float, r: float, col: tuple[int, int, int]
) -> None:
    tube = max(2, int(r * 0.16))
    off = r * 0.34
    ring = r * 0.34
    pygame.draw.circle(surface, col, (int(cx - off), int(cy)), int(ring), tube)
    pygame.draw.circle(surface, col, (int(cx + off), int(cy)), int(ring), tube)
    # 抹掉中间交叉处的小段，让 ∞ 更清晰：用底色小圆盖住接缝再补交叉线
    pygame.draw.line(
        surface,
        col,
        (int(cx - off + ring * 0.55), int(cy - ring * 0.52)),
        (int(cx + off - ring * 0.55), int(cy + ring * 0.52)),
        tube,
    )
    pygame.draw.line(
        surface,
        col,
        (int(cx - off + ring * 0.55), int(cy + ring * 0.52)),
        (int(cx + off - ring * 0.55), int(cy - ring * 0.52)),
        tube,
    )
    pygame.draw.circle(surface, _CORE_LIGHT, (int(cx), int(cy)), max(1, int(r * 0.08)))


def _draw_drop(
    surface: pygame.Surface, cx: float, cy: float, r: float, col: tuple[int, int, int]
) -> None:
    tip = (cx, cy - r * 0.66)
    left = (cx - r * 0.46, cy + r * 0.16)
    right = (cx + r * 0.46, cy + r * 0.16)
    _poly(surface, [tip, right, left], col)
    pygame.draw.circle(
        surface, col, (int(cx), int(cy + r * 0.16)), max(2, int(r * 0.46))
    )
    pygame.draw.circle(
        surface,
        _CORE_LIGHT,
        (int(cx - r * 0.16), int(cy + r * 0.06)),
        max(1, int(r * 0.11)),
    )
    pygame.draw.arc(
        surface,
        _mix(col, _UNLOCKED_DISK, 0.35),
        pygame.Rect(
            int(cx - r * 0.30), int(cy - r * 0.04), int(r * 0.60), int(r * 0.60)
        ),
        math.radians(200),
        math.radians(280),
        max(1, int(r * 0.06)),
    )


def _draw_spark(
    surface: pygame.Surface, cx: float, cy: float, r: float, col: tuple[int, int, int]
) -> None:
    long_pts = _star_points(cx, cy, r * 0.74, r * 0.18, n=4)
    _poly(surface, long_pts, col)
    short_pts = _star_points(cx, cy, r * 0.46, r * 0.14, n=4)
    _poly(surface, short_pts, _mix(col, _CORE_LIGHT, 0.55))
    pygame.draw.circle(surface, _CORE_LIGHT, (int(cx), int(cy)), max(1, int(r * 0.13)))


def _draw_medal(
    surface: pygame.Surface, cx: float, cy: float, r: float, col: tuple[int, int, int]
) -> None:
    ribbon_col = _mix(col, _UNLOCKED_DISK, 0.25)
    _poly(
        surface,
        [
            (cx - r * 0.36, cy - r * 0.66),
            (cx - r * 0.08, cy - r * 0.66),
            (cx + r * 0.14, cy - r * 0.12),
            (cx - r * 0.14, cy - r * 0.12),
        ],
        ribbon_col,
    )
    _poly(
        surface,
        [
            (cx + r * 0.36, cy - r * 0.66),
            (cx + r * 0.08, cy - r * 0.66),
            (cx - r * 0.14, cy - r * 0.12),
            (cx + r * 0.14, cy - r * 0.12),
        ],
        _mix(col, _UNLOCKED_DISK, 0.45),
    )
    pygame.draw.circle(
        surface, col, (int(cx), int(cy + r * 0.22)), max(3, int(r * 0.40))
    )
    pygame.draw.circle(
        surface, _UNLOCKED_DISK, (int(cx), int(cy + r * 0.22)), max(2, int(r * 0.28))
    )
    _poly(
        surface, _star_points(cx, cy + r * 0.22, r * 0.22, r * 0.09, n=5), _CORE_LIGHT
    )


_MOTIF_DRAWERS = {
    "star": _draw_star,
    "chain": _draw_chain,
    "flask": _draw_flask,
    "ladder": _draw_ladder,
    "infinity": _draw_infinity,
    "drop": _draw_drop,
    "spark": _draw_spark,
    "medal": _draw_medal,
}


def draw_badge(
    surface: pygame.Surface,
    center: tuple[float, float],
    radius: float,
    achievement_id: str,
    unlocked: bool = True,
    alpha: int = 255,
) -> None:
    """在 surface 的 center 处以 radius 为半径画一枚成就徽章。"""
    cx, cy = float(center[0]), float(center[1])
    r = max(4.0, float(radius))
    motif = badge_motif(achievement_id)
    if unlocked:
        tier = badge_tier(achievement_id)
        ring_col = badge_ring_color(achievement_id)
        disk_col = _UNLOCKED_DISK
        motif_col = _mix(badge_color(achievement_id), _CORE_LIGHT, 0.18)
    else:
        tier = 0
        ring_col = _LOCKED
        disk_col = _LOCKED_DISK
        motif_col = (116, 126, 140)
    if alpha < 255:
        size = int(r * 2) + 4
        layer = pygame.Surface((size, size), pygame.SRCALPHA)
        local = (size / 2.0, size / 2.0)
        _paint_badge(layer, local, r, motif, ring_col, disk_col, motif_col, tier)
        layer.set_alpha(max(0, min(255, alpha)))
        surface.blit(layer, (int(cx - size / 2.0), int(cy - size / 2.0)))
        return
    _paint_badge(surface, (cx, cy), r, motif, ring_col, disk_col, motif_col, tier)


def draw_cert_seal(
    surface: pygame.Surface,
    center: tuple[float, float],
    radius: float,
    rank: int,
    earned: bool = True,
    alpha: int = 255,
) -> None:
    """职阶证书印章：双环 + 星徽 + 档位数字；未获得者画成灰色。"""
    cx, cy = float(center[0]), float(center[1])
    r = max(4.0, float(radius))
    rank_no = int(rank)
    if earned:
        rank_def = achievements.RANK_BY_INDEX.get(rank_no, achievements.RANKS[0])
        ring_col = rank_def.color
        disk_col = _UNLOCKED_DISK
        motif_col = _mix(ring_col, _CORE_LIGHT, 0.35)
    else:
        ring_col = _LOCKED
        disk_col = _LOCKED_DISK
        motif_col = (116, 126, 140)
    if alpha < 255:
        size = int(r * 2) + 4
        layer = pygame.Surface((size, size), pygame.SRCALPHA)
        _paint_cert_seal(
            layer, (size / 2.0, size / 2.0), r, ring_col, disk_col, motif_col, rank_no
        )
        layer.set_alpha(max(0, min(255, alpha)))
        surface.blit(layer, (int(cx - size / 2.0), int(cy - size / 2.0)))
        return
    _paint_cert_seal(surface, (cx, cy), r, ring_col, disk_col, motif_col, rank_no)


def _paint_cert_seal(
    surface: pygame.Surface,
    center: tuple[float, float],
    r: float,
    ring_col: tuple[int, int, int],
    disk_col: tuple[int, int, int],
    motif_col: tuple[int, int, int],
    rank_no: int,
) -> None:
    cx, cy = center
    pygame.draw.circle(surface, _RING_DARK, (int(cx), int(cy + r * 0.05)), int(r))
    pygame.draw.circle(surface, ring_col, (int(cx), int(cy)), int(r))
    inner = int(r * 0.84)
    pygame.draw.circle(surface, disk_col, (int(cx), int(cy)), inner)
    pygame.draw.circle(
        surface,
        _mix(ring_col, disk_col, 0.55),
        (int(cx), int(cy)),
        inner,
        max(1, int(r * 0.06)),
    )
    pygame.draw.circle(
        surface,
        _mix(ring_col, disk_col, 0.30),
        (int(cx), int(cy)),
        int(r * 0.70),
        max(1, int(r * 0.045)),
    )
    if ring_col != _LOCKED:
        hl = _mix(ring_col, _CORE_LIGHT, 0.55)
        pygame.draw.arc(
            surface,
            hl,
            pygame.Rect(
                int(cx - r * 0.88), int(cy - r * 0.88), int(r * 1.76), int(r * 1.76)
            ),
            math.radians(205),
            math.radians(255),
            max(1, int(r * 0.09)),
        )
    _poly(surface, _star_points(cx, cy - r * 0.18, r * 0.36, r * 0.15, n=5), motif_col)
    font = ui.get_font(max(8, int(round(r * 0.44))), True)
    label = font.render(str(rank_no), True, _mix(ring_col, _CORE_LIGHT, 0.45))
    surface.blit(
        label,
        label.get_rect(center=(int(round(cx)), int(round(cy + r * 0.36)))),
    )


def _draw_tier_number(
    surface: pygame.Surface,
    cx: float,
    cy: float,
    r: float,
    tier: int,
    ring_col: tuple[int, int, int],
) -> None:
    """Lv.5+ 的得分家徽章：底部深色胶囊内写等级数字，避免星标过密。"""
    font = ui.get_font(max(8, int(round(r * 0.40))), True)
    text = str(tier)
    tw, th = font.size(text)
    pad_x = max(3, int(round(r * 0.16)))
    pill_w = max(int(round(r * 0.58)), tw + pad_x * 2)
    pill_h = max(int(round(r * 0.36)), th + 2)
    pill = pygame.Rect(0, 0, pill_w, pill_h)
    pill.center = (int(round(cx)), int(round(cy + r * 0.60)))
    pygame.draw.rect(surface, _PIP_BACK, pill, border_radius=max(2, pill_h // 2))
    label = font.render(text, True, _mix(ring_col, _CORE_LIGHT, 0.45))
    surface.blit(label, label.get_rect(center=pill.center))


def _draw_tier_pips(
    surface: pygame.Surface,
    cx: float,
    cy: float,
    r: float,
    tier: int,
    ring_col: tuple[int, int, int],
) -> None:
    """解锁徽章底部标记：Lv.1–4 画 1–4 颗星标，Lv.5+ 改画等级数字。"""
    if tier <= 0 or r < 9.0:
        return
    if tier > 4:
        _draw_tier_number(surface, cx, cy, r, tier, ring_col)
        return
    pip_r = max(2.0, r * 0.115)
    spacing = pip_r * 2.45
    y = cy + r * 0.60
    total_w = spacing * (tier - 1) + pip_r * 2.0
    back = pygame.Rect(
        int(round(cx - total_w / 2.0 - pip_r * 0.45)),
        int(round(y - pip_r * 1.25)),
        int(round(total_w + pip_r * 0.9)),
        int(round(pip_r * 2.5)),
    )
    pygame.draw.ellipse(surface, _PIP_BACK, back)
    pip_col = _mix(ring_col, _CORE_LIGHT, 0.3)
    start_x = cx - spacing * (tier - 1) / 2.0
    for index in range(tier):
        px = start_x + spacing * index
        _poly(surface, _star_points(px, y, pip_r, pip_r * 0.44, n=5), pip_col)


def _paint_badge(
    surface: pygame.Surface,
    center: tuple[float, float],
    r: float,
    motif: str,
    ring_col: tuple[int, int, int],
    disk_col: tuple[int, int, int],
    motif_col: tuple[int, int, int],
    tier: int = 0,
) -> None:
    cx, cy = center
    # 外圈投影
    pygame.draw.circle(surface, _RING_DARK, (int(cx), int(cy + r * 0.05)), int(r))
    # 外环
    pygame.draw.circle(surface, ring_col, (int(cx), int(cy)), int(r))
    # 内盘
    inner = int(r * 0.84)
    pygame.draw.circle(surface, disk_col, (int(cx), int(cy)), inner)
    pygame.draw.circle(
        surface,
        _mix(ring_col, disk_col, 0.55),
        (int(cx), int(cy)),
        inner,
        max(1, int(r * 0.06)),
    )
    # 顶部高光弧
    if ring_col != _LOCKED:
        hl = _mix(ring_col, _CORE_LIGHT, 0.55)
        pygame.draw.arc(
            surface,
            hl,
            pygame.Rect(
                int(cx - r * 0.88), int(cy - r * 0.88), int(r * 1.76), int(r * 1.76)
            ),
            math.radians(205),
            math.radians(255),
            max(1, int(r * 0.09)),
        )
    has_pips = tier > 0 and r >= 9.0
    drawer = _MOTIF_DRAWERS.get(motif, _draw_star)
    motif_cy = cy - r * 0.06 if has_pips else cy
    motif_scale = r * (0.76 if has_pips else 0.80)
    drawer(surface, cx, motif_cy, motif_scale, motif_col)
    if has_pips:
        _draw_tier_pips(surface, cx, cy, r, tier, ring_col)
