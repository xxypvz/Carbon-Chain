"""通用图形绘制：球体着色缓存、球棍键、分子空间填充蛇头与侧链球簇。

被菜单、蛇头选择与游戏场景共用。所有缓存表面在 pygame 重新初始化时
由 App 调用 clear_caches() 清空。
"""

from __future__ import annotations

import math
from typing import Any

import pygame

from . import ui
from .chemistry import darken, lerp_color, lighten

RGB = tuple[int, int, int]

# 常用原子配色
C_DARK: RGB = (82, 90, 104)
C_GRAY: RGB = (112, 122, 138)
H_WHITE: RGB = (240, 244, 250)
O_RED: RGB = (232, 82, 70)
N_BLUE: RGB = (86, 136, 246)
S_YELLOW: RGB = (246, 208, 78)

# 14 套蛇头的分子空间填充模型：atoms = [(x, y, r, color)]，单位圆内 1.0 = 蛇头半径
MOLECULE_HEADS: dict[str, dict[str, list[tuple[float, float, float, RGB]]]] = {
    "graphite": {
        "atoms": [
            (
                math.cos(math.radians(-90 + k * 60)) * 0.52,
                math.sin(math.radians(-90 + k * 60)) * 0.52,
                0.40,
                (128, 142, 160) if k % 2 else (110, 124, 144),
            )
            for k in range(6)
        ]
    },
    "fe_phenol": {
        "atoms": [
            *[
                (
                    math.cos(math.radians(-90 + k * 60)) * 0.74,
                    math.sin(math.radians(-90 + k * 60)) * 0.74,
                    0.27,
                    (214, 112, 236),
                )
                for k in range(6)
            ],
            (0.0, 0.0, 0.44, (176, 108, 245)),
        ]
    },
    "fe_scn": {
        "atoms": [
            (-0.58, 0.22, 0.30, S_YELLOW),
            (0.55, -0.20, 0.28, C_DARK),
            (0.86, 0.16, 0.27, N_BLUE),
            (0.0, 0.0, 0.42, (240, 85, 90)),
        ]
    },
    "cu_aqua": {
        "atoms": [
            *[
                (
                    math.cos(math.radians(45 + k * 90)) * 0.60,
                    math.sin(math.radians(45 + k * 90)) * 0.60,
                    0.26,
                    O_RED,
                )
                for k in range(4)
            ],
            *[
                (
                    math.cos(math.radians(45 + k * 90)) * 0.92,
                    math.sin(math.radians(45 + k * 90)) * 0.92,
                    0.13,
                    H_WHITE,
                )
                for k in range(4)
            ],
            (0.0, 0.0, 0.42, (63, 160, 255)),
        ]
    },
    "na_flame": {
        "atoms": [
            (-0.58, -0.42, 0.22, (255, 236, 150)),
            (0.56, 0.44, 0.20, (255, 230, 140)),
            (0.0, 0.0, 0.50, (255, 210, 63)),
        ]
    },
    "k_flame": {
        "atoms": [
            (-0.56, -0.40, 0.20, (228, 208, 255)),
            (0.54, 0.42, 0.18, (222, 198, 255)),
            (0.0, 0.0, 0.50, (201, 160, 255)),
        ]
    },
    "sr_flame": {
        "atoms": [
            (-0.54, -0.40, 0.20, (255, 160, 160)),
            (0.52, 0.42, 0.18, (255, 150, 150)),
            (0.0, 0.0, 0.50, (255, 90, 90)),
        ]
    },
    "cu_flame": {
        "atoms": [
            (-0.54, -0.40, 0.20, (140, 240, 190)),
            (0.52, 0.42, 0.18, (130, 236, 180)),
            (0.0, 0.0, 0.50, (53, 208, 127)),
        ]
    },
    "p4": {
        "atoms": [
            (-0.46, 0.30, 0.36, (226, 206, 110)),
            (0.46, 0.30, 0.36, (226, 206, 110)),
            (0.0, -0.42, 0.37, (246, 230, 150)),
            (0.0, 0.0, 0.40, (240, 222, 138)),
        ]
    },
    "ch4": {
        "atoms": [
            (0.0, 0.62, 0.27, (200, 212, 228)),
            (-0.66, 0.24, 0.29, H_WHITE),
            (0.66, 0.24, 0.29, H_WHITE),
            (0.0, 0.0, 0.42, C_DARK),
            (0.0, -0.66, 0.29, H_WHITE),
        ]
    },
    "co2": {
        "atoms": [
            (-0.66, 0.08, 0.36, O_RED),
            (0.66, -0.08, 0.36, O_RED),
            (0.0, 0.0, 0.34, (96, 106, 122)),
        ]
    },
    "nh3": {
        "atoms": [
            (0.0, 0.50, 0.14, (196, 180, 255)),
            (0.0, -0.62, 0.28, H_WHITE),
            (-0.62, 0.18, 0.28, H_WHITE),
            (0.62, 0.18, 0.28, H_WHITE),
            (0.0, 0.0, 0.42, N_BLUE),
        ]
    },
    "c60": {
        "atoms": [
            *[
                (
                    math.cos(math.radians(k * 36)) * 0.58,
                    math.sin(math.radians(k * 36)) * 0.58,
                    0.25,
                    (104, 114, 132) if k % 2 else (84, 92, 108),
                )
                for k in range(10)
            ],
            (0.0, 0.0, 0.34, (96, 104, 120)),
        ]
    },
    "mno4": {
        "atoms": [
            (0.0, 0.30, 0.28, (206, 70, 62)),
            (0.0, -0.62, 0.30, O_RED),
            (-0.60, 0.30, 0.30, O_RED),
            (0.60, 0.30, 0.30, O_RED),
            (0.0, 0.0, 0.38, (150, 84, 168)),
        ]
    },
}

# 侧链取代基的外伸球簇：[(外伸距离, 切向距离, 半径比例, 颜色)]，单位 = 取代基基准半径
GROUP_BRANCHES: dict[str, list[tuple[float, float, float, RGB]]] = {
    "OH": [(1.15, 0.0, 0.55, H_WHITE)],
    "NH2": [(1.02, 0.50, 0.50, H_WHITE), (1.02, -0.50, 0.50, H_WHITE)],
    "COOH": [(1.10, 0.55, 0.52, O_RED), (1.10, -0.55, 0.52, O_RED)],
    "SO3H": [
        (1.12, 0.80, 0.48, O_RED),
        (1.22, 0.0, 0.48, O_RED),
        (1.12, -0.80, 0.48, O_RED),
    ],
    "PO3H2": [
        (1.12, 0.80, 0.48, O_RED),
        (1.22, 0.0, 0.48, O_RED),
        (1.12, -0.80, 0.48, O_RED),
    ],
    "NO2": [(1.08, 0.62, 0.50, O_RED), (1.08, -0.62, 0.50, O_RED)],
    "CHO": [(1.12, 0.0, 0.55, O_RED)],
    "CN": [(1.12, 0.0, 0.55, N_BLUE)],
    "SH": [(1.10, 0.0, 0.52, H_WHITE)],
    "C2H3": [(1.08, 0.42, 0.50, C_GRAY), (1.16, -0.34, 0.44, (156, 166, 182))],
    "IPR": [
        (1.12, 0.75, 0.50, C_GRAY),
        (1.22, 0.0, 0.50, C_GRAY),
        (1.12, -0.75, 0.50, C_GRAY),
    ],
    "TBU": [
        (1.15, 0.85, 0.52, C_GRAY),
        (1.26, 0.0, 0.52, C_GRAY),
        (1.15, -0.85, 0.52, C_GRAY),
    ],
}

_sphere_cache: dict[tuple[int, RGB], pygame.Surface] = {}
_head_cache: dict[tuple[str, RGB, int, tuple[int, int]], tuple[pygame.Surface, int]] = (
    {}
)
_head_tile_cache: dict[tuple[Any, ...], tuple[pygame.Surface, pygame.Surface]] = {}
_HEAD_TILE_LIMIT = 128


def clear_caches() -> None:
    """清空球体与分子蛇头表面缓存（pygame 初始化/退出时调用）。"""
    _sphere_cache.clear()
    _head_cache.clear()
    _head_tile_cache.clear()


# ---------------------------------------------------------------------- 球与键


def sphere_surface(radius: int, color: RGB) -> pygame.Surface:
    """生成带径向明暗渐变与高光点的球体表面（按半径+颜色缓存）。"""
    key = (max(1, int(radius)), (int(color[0]), int(color[1]), int(color[2])))
    cached = _sphere_cache.get(key)
    if cached is not None:
        return cached
    r = key[0]
    side = 2 * r + 3
    surf = pygame.Surface((side, side), pygame.SRCALPHA)
    c = side // 2
    pygame.draw.circle(surf, (*darken(color, 0.42), 255), (c, c), r + 1)
    edge = darken(color, 0.60)
    for k in range(r, 0, -1):
        t = 1.0 - k / r
        col = lerp_color(edge, lighten(color, 0.44), t**0.75)
        pygame.draw.circle(surf, (*col, 255), (c, c), k)
    if r >= 3:
        hr = max(1, int(r * 0.22))
        hx = c - int(r * 0.34)
        hy = c - int(r * 0.36)
        pygame.draw.circle(surf, (*lighten(color, 0.85), 240), (hx, hy), hr)
        if r >= 6:
            pygame.draw.circle(
                surf,
                (255, 255, 255, 245),
                (c - int(r * 0.40), c - int(r * 0.42)),
                max(1, int(r * 0.10)),
            )
    _sphere_cache[key] = surf
    return surf


def draw_sphere(
    surface: pygame.Surface,
    center: tuple[float, float],
    radius: float,
    color: RGB,
) -> pygame.Rect:
    """在 surface 上画一个带高光的着色球体，返回其外接矩形。"""
    r = max(1, int(round(radius)))
    surf = sphere_surface(r, tuple(color))
    c = surf.get_width() // 2
    x, y = int(round(center[0])), int(round(center[1]))
    surface.blit(surf, (x - c, y - c))
    return pygame.Rect(x - r, y - r, 2 * r, 2 * r)


def draw_bond(
    surface: pygame.Surface,
    start: tuple[float, float],
    end: tuple[float, float],
    color: RGB,
    width: int = 5,
) -> None:
    """绘制球棍键：深色描边 + 主体色 + 高光细线。"""
    x1, y1 = int(round(start[0])), int(round(start[1]))
    x2, y2 = int(round(end[0])), int(round(end[1]))
    if (x1, y1) == (x2, y2):
        return
    w = max(1, int(width))
    pygame.draw.line(surface, darken(color, 0.42), (x1, y1), (x2, y2), w + 4)
    pygame.draw.line(surface, color, (x1, y1), (x2, y2), w)
    if w >= 3:
        pygame.draw.line(
            surface,
            lighten(color, 0.5),
            (x1, y1 - 1),
            (x2, y2 - 1),
            max(1, w // 3),
        )


# ---------------------------------------------------------------------- 分子蛇头


def _rotate_xy(x: float, y: float, direction: tuple[int, int]) -> tuple[float, float]:
    """把基准朝向（向右）的坐标旋转到指定方向（屏幕坐标 y 向下）。"""
    dx, dy = direction
    if (dx, dy) == (0, 1):
        return (-y, x)
    if (dx, dy) == (-1, 0):
        return (-x, -y)
    if (dx, dy) == (0, -1):
        return (y, -x)
    return (x, y)


def _molecule_surface(
    skin_id: str,
    color: RGB,
    size: int,
    direction: tuple[int, int],
) -> tuple[pygame.Surface, int]:
    key = (skin_id, tuple(color), int(size), direction)
    cached = _head_cache.get(key)
    if cached is not None:
        return cached
    side = int(round(size * 1.9)) | 1
    c = side // 2
    surf = pygame.Surface((side, side), pygame.SRCALPHA)
    glow = lighten(color, 0.35)
    for gr, ga in ((0.92, 18), (0.78, 24), (0.62, 26)):
        gr_px = max(2, int(round(size * 0.5 * gr * 2.0 * 0.5)))
        pygame.draw.circle(surf, (*glow, ga), (c, c), gr_px)
    atoms = MOLECULE_HEADS.get(skin_id, MOLECULE_HEADS["graphite"])["atoms"]
    scale = size * 0.5
    for ax, ay, ar, acolor in atoms:
        rx, ry = _rotate_xy(ax, ay, direction)
        radius_px = max(2, int(round(ar * scale)))
        draw_sphere(
            surf,
            (c + rx * scale, c + ry * scale),
            radius_px,
            acolor,
        )
    _head_cache[key] = (surf, side)
    return surf, side


def _molecule_tile(
    sprite: pygame.Surface,
    side: int,
    bg: RGB,
    halo: tuple[RGB, int, int] | None,
) -> pygame.Surface:
    """把蛇头贴图合成到均色不透明底片上（可叠加圆形光晕），按内容缓存。"""
    bg = (int(bg[0]), int(bg[1]), int(bg[2]))
    halo_key: tuple[RGB, int, int] | None = None
    if halo is not None:
        hcol = (int(halo[0][0]), int(halo[0][1]), int(halo[0][2]))
        halo_key = (hcol, int(halo[1]), int(halo[2]))
    key = (id(sprite), bg, halo_key)
    entry = _head_tile_cache.get(key)
    if entry is not None and entry[0] is sprite:
        return entry[1]
    tile = pygame.Surface((side, side))
    tile.fill(bg)
    if halo_key is not None:
        hcol, halpha, hradius = halo_key
        c = side // 2
        pygame.draw.circle(tile, ui.premix(hcol, halpha, bg), (c, c), hradius)
    tile.blit(sprite, (0, 0))
    if len(_head_tile_cache) >= _HEAD_TILE_LIMIT:
        _head_tile_cache.clear()
    _head_tile_cache[key] = (sprite, tile)
    return tile


def draw_molecule_head(
    surface: pygame.Surface,
    center: tuple[float, float],
    size: int,
    skin_id: str,
    color: RGB,
    direction: tuple[int, int] = (1, 0),
    outline: RGB | None = None,
    time: float = 0.0,
    bg: RGB | None = None,
    halo: tuple[RGB, int, int] | None = None,
) -> pygame.Rect:
    """绘制分子空间填充蛇头：模型随朝向旋转，叠加双眼与可选状态描边环。

    bg 不为 None 且处于网页快贴（不透明目标）时，把「底色 + 可选圆形光晕 +
    模型」合成不透明贴片整贴，避开 wasm 下慢速 SRCALPHA 混合；此时调用方须
    保证蛇头落在同色均色底内、自行裁剪越界部分，且不要再另画光晕。
    """
    size = int(size)
    cx, cy = int(round(center[0])), int(round(center[1]))
    dx, dy = direction
    if (dx, dy) not in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        dx, dy = 1, 0
    direction = (dx, dy)
    surf, side = _molecule_surface(skin_id, tuple(color), size, direction)
    c = side // 2
    if (
        bg is not None
        and ui.fast_alpha_enabled()
        and not (surface.get_flags() & pygame.SRCALPHA)
    ):
        surface.blit(_molecule_tile(surf, side, bg, halo), (cx - c, cy - c))
    else:
        surface.blit(surf, (cx - c, cy - c))

    px, py = -dy, dx
    forward = size * 0.21
    side_off = size * 0.19
    eye_r = max(2, int(round(size * 0.105)))
    for side_sign in (-1, 1):
        ex = int(cx + dx * forward + px * side_off * side_sign)
        ey = int(cy + dy * forward + py * side_off * side_sign)
        pygame.draw.circle(surface, (250, 252, 255), (ex, ey), eye_r + 1)
        pygame.draw.circle(surface, (16, 22, 32), (ex, ey), eye_r)
        pygame.draw.circle(
            surface,
            (255, 255, 255),
            (int(ex - eye_r * 0.35), int(ey - eye_r * 0.35)),
            max(1, eye_r // 3),
        )
    if outline is not None:
        ring_r = int(size * 0.68 + 2.0 * math.sin(time * 8.0))
        pygame.draw.circle(surface, outline, (cx, cy), max(4, ring_r), 3)
    return pygame.Rect(cx - size // 2, cy - size // 2, size, size)


# ---------------------------------------------------------------------- 侧链球簇


def draw_group_branch(
    surface: pygame.Surface,
    center: tuple[float, float],
    outward: tuple[float, float],
    radius: float,
    group_id: str,
    color: RGB,
    crowded: bool = False,
    pulse: float = 0.0,
) -> None:
    """在 center 处沿 outward 方向绘制侧链三维球簇（小球 + 短键）。"""
    cx, cy = float(center[0]), float(center[1])
    ox, oy = outward
    olen = math.hypot(ox, oy)
    if olen < 1e-6:
        ox, oy = 0.0, -1.0
    else:
        ox, oy = ox / olen, oy / olen
    tx, ty = -oy, ox
    r = max(3.0, float(radius))

    if group_id == "C6H5":
        ring_c = (cx + ox * r * 1.05, cy + oy * r * 1.05)
        ring_r = r * 1.12
        points = [
            (
                ring_c[0] + math.cos(math.radians(30 + k * 60)) * ring_r,
                ring_c[1] + math.sin(math.radians(30 + k * 60)) * ring_r,
            )
            for k in range(6)
        ]
        pygame.draw.polygon(surface, darken(color, 0.55), points)
        pygame.draw.polygon(surface, color, points, 2)
        for k, (qx, qy) in enumerate(points):
            draw_sphere(
                surface,
                (qx, qy),
                max(2.0, r * 0.44),
                lighten(color, 0.25) if k % 2 else color,
            )
        draw_sphere(surface, ring_c, max(2.0, r * 0.30), lighten(color, 0.15))
        return

    for du, dv, rr, scol in GROUP_BRANCHES.get(group_id, []):
        px = cx + ox * du * r + tx * dv * r
        py = cy + oy * du * r + ty * dv * r
        draw_bond(surface, (cx, cy), (px, py), darken(scol, 0.75), width=3)
        draw_sphere(surface, (px, py), max(2.0, rr * r), scol)
    draw_sphere(surface, (cx, cy), r, color)
    if crowded:
        ring_r = int(max(4.0, r * 2.1 + 1.5 * pulse))
        pygame.draw.circle(
            surface, (255, 96, 84), (int(round(cx)), int(round(cy))), ring_r, 2
        )


# ---------------------------------------------------------------------- 兼容旧接口


def draw_snake_head(
    surface: pygame.Surface,
    center: tuple[int, int] | tuple[float, float],
    size: int,
    color: RGB,
    direction: tuple[int, int] = (1, 0),
    outline: RGB | None = None,
) -> pygame.Rect:
    """绘制圆角方形蛇头（保留兼容接口）：暗色描边 + 主体色 + 高光 + 双眼。"""
    size = int(size)
    half = size // 2
    cx, cy = int(center[0]), int(center[1])
    rect = pygame.Rect(cx - half, cy - half, size, size)
    radius = max(4, int(size * 0.30))
    pygame.draw.rect(
        surface, darken(color, 0.72), rect.inflate(6, 6), border_radius=radius + 2
    )
    pygame.draw.rect(surface, color, rect, border_radius=radius)
    gloss_h = max(4, int(size * 0.30))
    gloss = pygame.Rect(rect.x + 5, rect.y + 4, rect.w - 10, gloss_h)
    pygame.draw.rect(
        surface, lighten(color, 0.28), gloss, border_radius=max(2, gloss_h // 2)
    )

    dx, dy = direction
    if dx == 0 and dy == 0:
        dx = 1
    px, py = -dy, dx
    forward = size * 0.17
    side_off = size * 0.20
    eye_r = max(2, size // 10)
    for side in (-1, 1):
        ex = cx + dx * forward + px * side_off * side
        ey = cy + dy * forward + py * side_off * side
        pygame.draw.circle(surface, (18, 24, 34), (int(ex), int(ey)), eye_r)
        pygame.draw.circle(
            surface,
            (255, 255, 255),
            (int(ex - eye_r * 0.35), int(ey - eye_r * 0.35)),
            max(1, eye_r // 3),
        )
    if outline is not None:
        pygame.draw.rect(
            surface, outline, rect.inflate(8, 8), width=3, border_radius=radius + 4
        )
    return rect


def draw_benzene(
    surface: pygame.Surface,
    center: tuple[int, int] | tuple[float, float],
    radius: float,
    color: RGB,
    width: int = 3,
    fill: RGB | None = None,
) -> None:
    """绘制苯环（六元环 + 共轭圆 + 着色碳球顶点）。"""
    cx, cy = float(center[0]), float(center[1])
    points = [
        (
            cx + radius * math.cos(-math.pi / 2 + k * math.pi / 3),
            cy + radius * math.sin(-math.pi / 2 + k * math.pi / 3),
        )
        for k in range(6)
    ]
    if fill is not None:
        pygame.draw.polygon(surface, fill, points)
    pygame.draw.polygon(surface, color, points, width)
    draw_sphere(surface, (cx, cy), max(3.0, radius * 0.34), color)
    for px, py in points:
        draw_sphere(surface, (px, py), max(4.0, radius * 0.20), lighten(color, 0.18))
