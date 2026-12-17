"""通用 UI 组件：字体缓存、文字、面板、进度条与按钮。"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pygame

from .chemistry import lerp_color, lighten
from .config_store import PROJECT_ROOT

_FONT_CANDIDATES = "microsoftyahei,msyh,simhei,simsun,notosanscjk,arial"
_font_cache: dict[tuple[int, bool], pygame.font.Font] = {}
# 栅格化结果缓存：文字图层/阴影、文字宽度与圆角面板，避免每帧重复字体渲染
_TEXT_CACHE_LIMIT = 512
_WIDTH_CACHE_LIMIT = 1024
_PANEL_CACHE_LIMIT = 128
_text_cache: dict[tuple[Any, ...], tuple[pygame.Surface, pygame.Surface | None]] = {}
_width_cache: dict[tuple[str, int, bool], int] = {}
_panel_cache: dict[tuple[Any, ...], pygame.Surface] = {}
# 不透明目标快路径用的均色贴图缓存：key=(color, alpha)，按需增长到所需尺寸
_TINT_CACHE_LIMIT = 24
_tint_cache: dict[tuple[tuple[int, int, int], int], pygame.Surface] = {}
# 网页版快贴开关（wasm 下 SRCALPHA 贴图极慢）：开启后 draw_text 在不透明目标
# 上改为贴「底色预混 + 文字」的不透明小块，按底色量化色缓存复用；面板与
# 精灵也走同样的预混不透明快贴路径
_FAST_ALPHA = False
_TEXT_TILE_LIMIT = 256
_text_tile_cache: dict[tuple[Any, ...], pygame.Surface] = {}
# 字形外接框（去掉字体基线留白），供网页文字贴片裁掉多余覆盖面积
_text_ink_cache: dict[tuple[Any, ...], pygame.Rect] = {}
_SOLID_CACHE_LIMIT = 128
_solid_cache: dict[tuple[int, int, int], pygame.Surface] = {}
_FLAT_CORNER_LIMIT = 512
_flat_corner_cache: dict[tuple[Any, ...], pygame.Surface] = {}
# 内置中文字体：网页版没有系统微软雅黑，随包附带 Noto Sans SC 保证中文可显
_BUNDLED_FONTS: dict[bool, str] = {
    False: "NotoSansSC-Regular.otf",
    True: "NotoSansSC-Bold.otf",
}
_font_dir = PROJECT_ROOT / "assets" / "fonts"
_bundled_fonts: dict[bool, Path | None] = {}

TEXT_LIGHT = (236, 243, 250)
TEXT_DIM = (150, 170, 190)
TEXT_ACCENT = (255, 214, 96)

# 中文字体缺少 Unicode 上下标字形，绘制时降级为缩小并偏移的普通字符
_SUBSCRIPTS = str.maketrans("₀₁₂₃₄₅₆₇₈₉₊₋", "0123456789+-")
_SUPERSCRIPTS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻", "0123456789+-")
_SUB_CHARS = set("₀₁₂₃₄₅₆₇₈₉₊₋")
_SUP_CHARS = set("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻")


def bundled_font_path(bold: bool) -> Path | None:
    """返回随包字体的路径（缺失时 None，按粗细分别缓存探测结果）。"""
    key = bool(bold)
    if key not in _bundled_fonts:
        path = _font_dir / _BUNDLED_FONTS[key]
        _bundled_fonts[key] = path if path.is_file() else None
    return _bundled_fonts[key]


def _load_font(size: int, bold: bool) -> pygame.font.Font:
    """优先随包字体（粗体文件缺失时用常规体合成加粗），否则回退系统字体候选。"""
    for flag in ((True, False) if bold else (False,)):
        path = bundled_font_path(flag)
        if path is None:
            continue
        try:
            font = pygame.font.Font(str(path), size)
        except pygame.error:
            continue
        if bold and not flag:
            font.set_bold(True)
        return font
    return pygame.font.SysFont(_FONT_CANDIDATES, size, bold=bold)


def get_font(size: int, bold: bool = False) -> pygame.font.Font:
    """按字号与粗细取字体（带缓存）；随包字体优先，候选系统字体兜底。"""
    key = (int(size), bool(bold))
    font = _font_cache.get(key)
    if font is None:
        font = _load_font(key[0], key[1])
        _font_cache[key] = font
    return font


def _store_cached(cache: dict[Any, Any], key: Any, value: Any, limit: int) -> None:
    """写入有界缓存；超出上限时按插入顺序淘汰最旧的一批。"""
    if key not in cache and len(cache) >= limit:
        for stale in list(cache)[: max(1, limit // 8)]:
            cache.pop(stale, None)
    cache[key] = value


def clear_font_cache() -> None:
    _font_cache.clear()
    _bundled_fonts.clear()
    _text_cache.clear()
    _width_cache.clear()
    _panel_cache.clear()
    _tint_cache.clear()
    _text_tile_cache.clear()
    _text_ink_cache.clear()
    _solid_cache.clear()
    _flat_corner_cache.clear()


def set_fast_alpha(enabled: bool) -> None:
    """网页版（不透明主表面 + wasm 慢 alpha 贴图）下开启预混快贴路径。"""
    global _FAST_ALPHA
    _FAST_ALPHA = bool(enabled)


def fast_alpha_enabled() -> bool:
    return _FAST_ALPHA


def _split_script_runs(text: str) -> list[tuple[str, str]]:
    runs: list[tuple[str, str]] = []
    kind = "normal"
    buf = ""
    for ch in text:
        if ch in _SUB_CHARS:
            next_kind, mapped = "sub", ch.translate(_SUBSCRIPTS)
        elif ch in _SUP_CHARS:
            next_kind, mapped = "sup", ch.translate(_SUPERSCRIPTS)
        else:
            next_kind, mapped = "normal", ch
        if next_kind != kind and buf:
            runs.append((kind, buf))
            buf = ""
        kind = next_kind
        buf += mapped
    if buf:
        runs.append((kind, buf))
    return runs


def _render_scripted(
    text: str, size: int, color: tuple[int, int, int], bold: bool
) -> pygame.Surface:
    runs = _split_script_runs(text)
    base = get_font(size, bold)
    small = get_font(max(10, int(round(size * 0.64))), bold)
    base_asc = base.get_ascent()
    small_asc = small.get_ascent()
    sub_shift = int(round(size * 0.24))
    sup_shift = int(round(size * 0.42))
    laid: list[tuple[pygame.font.Font, str, int, int]] = []
    total_w = 2
    min_top = 0
    max_bottom = base.get_height()
    for kind, chunk in runs:
        if kind == "normal":
            font, top = base, 0
        else:
            font = small
            if kind == "sub":
                top = base_asc - small_asc + sub_shift
            else:
                top = base_asc - small_asc - sup_shift
        width = font.size(chunk)[0]
        laid.append((font, chunk, total_w, top))
        min_top = min(min_top, top)
        max_bottom = max(max_bottom, top + font.get_height())
        total_w += width
    layer = pygame.Surface((total_w, max_bottom - min_top), pygame.SRCALPHA)
    for font, chunk, x, top in laid:
        layer.blit(font.render(chunk, True, color), (x, top - min_top))
    return layer


def text_width(text: str, size: int, bold: bool = False) -> int:
    """测量 draw_text 实际占用的像素宽度（含上下标降级）。"""
    if not any(ch in _SUB_CHARS or ch in _SUP_CHARS for ch in text):
        key = (text, int(size), bool(bold))
        width = _width_cache.get(key)
        if width is None:
            width = get_font(size, bold).size(text)[0]
            _store_cached(_width_cache, key, width, _WIDTH_CACHE_LIMIT)
        return width
    base = get_font(size, bold)
    small = get_font(max(10, int(round(size * 0.64))), bold)
    total = 2
    for kind, chunk in _split_script_runs(text):
        total += (base if kind == "normal" else small).size(chunk)[0]
    return total


def fit_font_size(
    text: str, max_width: int, size: int, min_size: int = 11, bold: bool = False
) -> int:
    """从 size 起逐级减小，返回首个宽度不超过 max_width 的字号（不小于 min_size）。"""
    while size > min_size and text_width(text, size, bold) > max_width:
        size -= 1
    return size


def draw_text(
    surface: pygame.Surface,
    text: str,
    size: int,
    color: tuple[int, int, int],
    pos: tuple[int, int] | tuple[float, float],
    anchor: str = "topleft",
    bold: bool = False,
    shadow: bool = True,
    fast_tile: bool = True,
) -> pygame.Rect:
    """绘制文字，anchor 使用 pygame.Rect 的锚点属性名（如 center/midtop）。

    fast_tile=False 时禁用网页预混文字块快贴（文字压在非均色图形上时使用）。
    """
    scripted = any(ch in _SUB_CHARS or ch in _SUP_CHARS for ch in text)
    key = (
        text,
        int(size),
        tuple(color),
        bool(bold),
        bool(shadow),
        scripted,
    )
    cached = _text_cache.get(key)
    if cached is None:
        if scripted:
            image = _render_scripted(text, size, color, bold)
            shadow_image: pygame.Surface | None = None
            if shadow:
                shadow_image = image.copy()
                shadow_image.fill((0, 0, 0, 140), special_flags=pygame.BLEND_RGBA_MULT)
        else:
            font = get_font(size, bold)
            image = font.render(text, True, color)
            shadow_image = None
            if shadow:
                shadow_image = font.render(text, True, (0, 0, 0))
                shadow_image.set_alpha(140)
        cached = (image, shadow_image)
        _store_cached(_text_cache, key, cached, _TEXT_CACHE_LIMIT)
    image, shadow_image = cached
    rect = image.get_rect(**{anchor: (int(pos[0]), int(pos[1]))})
    if fast_tile and _FAST_ALPHA and not (surface.get_flags() & pygame.SRCALPHA):
        ink = _text_ink_cache.get(key)
        if ink is None:
            ink = image.get_bounding_rect()
            _store_cached(_text_ink_cache, key, ink, _TEXT_CACHE_LIMIT)
        if ink.w <= 0 or ink.h <= 0:
            return rect
        sw, sh = surface.get_size()
        # 贴片只覆盖字形外接框（有阴影时右下再多留 3px），避开基线留白压到相邻图形
        pad_x = 3 if shadow_image is not None else 1
        pad_y = 3 if shadow_image is not None else 1
        box = pygame.Rect(
            rect.x + ink.x - 1,
            rect.y + ink.y - 1,
            ink.w + 1 + pad_x,
            ink.h + 1 + pad_y,
        ).clip(pygame.Rect(0, 0, sw, sh))
        if box.w <= 2 or box.h <= 2:
            return rect
        # 底色取贴片左右外侧的上/中/下三个锚点并按行插值：既避开字形与基线留白，
        # 又能跟随面板、按钮的竖向渐变；两侧差异大说明有一侧压到描边，取较暗一侧。
        lx = max(0, box.x - 1)
        rx = min(sw - 1, box.right)
        anchors: list[tuple[int, int, int]] = []
        for frac in (0.0, 0.5, 1.0):
            yy = max(0, min(sh - 1, box.y + int(frac * (box.h - 1))))
            left = tuple(surface.get_at((lx, yy))[:3])
            right = tuple(surface.get_at((rx, yy))[:3])
            spread = max(
                abs(left[0] - right[0]),
                abs(left[1] - right[1]),
                abs(left[2] - right[2]),
            )
            if spread <= 16 or sum(left) <= sum(right):
                anchors.append(left)
            else:
                anchors.append(right)
        bg_key = tuple((col[0] & ~3, col[1] & ~3, col[2] & ~3) for col in anchors)
        avg = tuple((anchors[0][i] + anchors[2][i]) // 2 for i in range(3))
        curvature = max(abs(anchors[1][i] - avg[i]) for i in range(3))
        if curvature > 16:
            # 三个锚点不共线说明贴片跨过硬边界（如 HUD 与场区交界），均色/插值都会
            # 留下矩形，退回逐像素贴图
            if shadow_image is not None:
                surface.blit(shadow_image, rect.move(2, 2))
            surface.blit(image, rect)
            return rect
        gx = rect.x - box.x
        gy = rect.y - box.y
        tile_key = (
            text,
            int(size),
            tuple(color),
            bool(bold),
            bool(shadow),
            scripted,
            bg_key,
            gx,
            gy,
        )
        tile = _text_tile_cache.get(tile_key)
        if tile is None:
            tile = pygame.Surface((box.w, box.h))
            span = max(1, box.h - 1)
            for i in range(box.h):
                t = i / span
                if t < 0.5:
                    col = lerp_color(anchors[0], anchors[1], t * 2.0)
                else:
                    col = lerp_color(anchors[1], anchors[2], (t - 0.5) * 2.0)
                tile.fill(col, pygame.Rect(0, i, box.w, 1))
            if shadow_image is not None:
                tile.blit(shadow_image, (gx + 2, gy + 2))
            tile.blit(image, (gx, gy))
            _store_cached(_text_tile_cache, tile_key, tile, _TEXT_TILE_LIMIT)
        surface.blit(tile, box.topleft)
        return rect
    if shadow_image is not None:
        surface.blit(shadow_image, rect.move(2, 2))
    surface.blit(image, rect)
    return rect


def _tint_source(
    color: tuple[int, int, int], alpha: int, w: int, h: int
) -> pygame.Surface:
    """取至少 w×h 的均色不透明表面（fill 色 + set_alpha），供快速半透明贴图。"""
    key = (tuple(color), alpha)
    src = _tint_cache.get(key)
    if src is not None:
        sw, sh = src.get_size()
        if sw >= w and sh >= h:
            return src
        w, h = max(sw, w), max(sh, h)
    src = pygame.Surface((max(1, w), max(1, h)))
    src.fill(tuple(color))
    src.set_alpha(alpha)
    _store_cached(_tint_cache, key, src, _TINT_CACHE_LIMIT)
    return src


def tint_rect(
    surface: pygame.Surface,
    rect: pygame.Rect | tuple[int, int, int, int],
    color: tuple[int, int, int],
    alpha: int,
) -> None:
    """绘制半透明纯色矩形（整屏变暗/泛白等）。

    不透明目标上走「均色表面 set_alpha + 贴图」快路径（wasm 下比 SRCALPHA
    逐像素混合快约 6 倍）；SRCALPHA 目标直接按像素写入。
    """
    alpha = max(0, min(255, int(alpha)))
    if alpha <= 0:
        return
    if surface.get_flags() & pygame.SRCALPHA:
        pygame.draw.rect(surface, (*color, alpha), pygame.Rect(rect))
        return
    r = pygame.Rect(rect).clip(surface.get_rect())
    if r.w <= 0 or r.h <= 0:
        return
    if alpha >= 255:
        surface.fill(tuple(color), r)
        return
    src = _tint_source(color, alpha, r.w, r.h)
    surface.blit(src, r.topleft, area=pygame.Rect(0, 0, r.w, r.h))


def _blit_panel_fast(
    surface: pygame.Surface,
    rect: pygame.Rect,
    panel: pygame.Surface,
    fill: tuple[int, int, int],
    border: tuple[int, int, int],
    radius: int,
    alpha: int,
    border_width: int,
) -> None:
    """不透明目标上贴圆角半透明面板：四角裁切原精灵，其余用均色条带 + 实色描边。"""
    c = max(0, min(radius, rect.w // 2, rect.h // 2))
    w, h = rect.w, rect.h
    if c > 0:
        surface.blit(panel, (rect.x, rect.y), area=pygame.Rect(0, 0, c, c))
        surface.blit(panel, (rect.right - c, rect.y), area=pygame.Rect(w - c, 0, c, c))
        surface.blit(panel, (rect.x, rect.bottom - c), area=pygame.Rect(0, h - c, c, c))
        surface.blit(
            panel,
            (rect.right - c, rect.bottom - c),
            area=pygame.Rect(w - c, h - c, c, c),
        )
    mw = w - 2 * c
    mh = h - 2 * c
    if mw > 0:
        src = _tint_source(fill, alpha, mw, h)
        surface.blit(src, (rect.x + c, rect.y), area=pygame.Rect(0, 0, mw, h))
    if mh > 0 and c > 0:
        src = _tint_source(fill, alpha, c, mh)
        surface.blit(src, (rect.x, rect.y + c), area=pygame.Rect(0, 0, c, mh))
        surface.blit(
            src,
            (rect.x + w - c, rect.y + c),
            area=pygame.Rect(0, 0, c, mh),
        )
    if border_width > 0:
        pygame.draw.rect(
            surface,
            tuple(border),
            rect,
            width=border_width,
            border_radius=radius,
        )


def _solid_source(color: tuple[int, int, int], w: int, h: int) -> pygame.Surface:
    """取至少 w×h 的不透明均色表面（无 set_alpha），供不透明整贴快路径使用。"""
    key = (int(color[0]), int(color[1]), int(color[2]))
    src = _solid_cache.get(key)
    if src is not None:
        sw, sh = src.get_size()
        if sw >= w and sh >= h:
            return src
        w, h = max(sw, w), max(sh, h)
    src = pygame.Surface((max(1, w), max(1, h)))
    src.fill(key)
    _store_cached(_solid_cache, key, src, _SOLID_CACHE_LIMIT)
    return src


def premix(
    fill: tuple[int, int, int], alpha: int, bg: tuple[int, int, int]
) -> tuple[int, int, int]:
    """把半透明填充色按不透明度预混到底色上，得到等效实色。"""
    inv = 255 - alpha
    return (
        (fill[0] * alpha + bg[0] * inv + 127) // 255,
        (fill[1] * alpha + bg[1] * inv + 127) // 255,
        (fill[2] * alpha + bg[2] * inv + 127) // 255,
    )


def _blit_panel_flat(
    surface: pygame.Surface,
    rect: pygame.Rect,
    panel: pygame.Surface,
    fill: tuple[int, int, int],
    border: tuple[int, int, int],
    radius: int,
    alpha: int,
    border_width: int,
    panel_key: Any,
) -> None:
    """不透明目标上贴近似面板：预混底色的不透明均色条带 + 缓存不透明角片。

    仅用于网页快贴（wasm 下半透明贴图约 9 ns/px，不透明贴图不足 1 ns/px）：
    上下两半分别按面板两端取样的底色预混填充色；四角用「底色 + 原精灵角块」
    生成不透明角片并按量化底色缓存。与逐像素半透明混合相比，只近似了面板
    透过底色竖向渐变的部分。
    """
    c = max(0, min(radius, rect.w // 2, rect.h // 2))
    w, h = rect.w, rect.h
    sw, sh = surface.get_size()
    sx = max(0, min(sw - 1, rect.centerx))
    ty = max(0, min(sh - 1, rect.top + min(2, h - 1)))
    by = max(0, min(sh - 1, rect.bottom - 1 - min(2, h - 1)))
    tcol = surface.get_at((sx, ty))
    bcol = surface.get_at((sx, by))
    top_bg = (tcol[0] & ~7, tcol[1] & ~7, tcol[2] & ~7)
    bot_bg = (bcol[0] & ~7, bcol[1] & ~7, bcol[2] & ~7)
    flat_top = premix(fill, alpha, top_bg)
    flat_bottom = premix(fill, alpha, bot_bg)
    mid = h // 2
    if c > 0:
        corners = (
            (0, 0, pygame.Rect(0, 0, c, c), top_bg),
            (w - c, 0, pygame.Rect(w - c, 0, c, c), top_bg),
            (0, h - c, pygame.Rect(0, h - c, c, c), bot_bg),
            (w - c, h - c, pygame.Rect(w - c, h - c, c, c), bot_bg),
        )
        for index, (ox, oy, area, bg) in enumerate(corners):
            ckey = (panel_key, index, bg)
            tile = _flat_corner_cache.get(ckey)
            if tile is None:
                tile = pygame.Surface((c, c))
                tile.fill(bg)
                tile.blit(panel, (0, 0), area=area)
                _store_cached(_flat_corner_cache, ckey, tile, _FLAT_CORNER_LIMIT)
            surface.blit(tile, (rect.x + ox, rect.y + oy))
    # 中列：上/下半各一次均色整贴
    mw = w - 2 * c
    if mw > 0 and mid > 0:
        src = _solid_source(flat_top, mw, mid)
        surface.blit(src, (rect.x + c, rect.y), area=pygame.Rect(0, 0, mw, mid))
    if mw > 0 and h - mid > 0:
        src = _solid_source(flat_bottom, mw, h - mid)
        surface.blit(
            src, (rect.x + c, rect.y + mid), area=pygame.Rect(0, 0, mw, h - mid)
        )
    # 左右边条（圆角之间的区域），同样按中线分上下两段
    mh = h - 2 * c
    if c > 0 and mh > 0:
        top_len = max(0, min(mh, mid - c))
        bot_len = mh - top_len
        if top_len > 0:
            src = _solid_source(flat_top, c, top_len)
            surface.blit(src, (rect.x, rect.y + c), area=pygame.Rect(0, 0, c, top_len))
            surface.blit(
                src, (rect.x + w - c, rect.y + c), area=pygame.Rect(0, 0, c, top_len)
            )
        if bot_len > 0:
            src = _solid_source(flat_bottom, c, bot_len)
            surface.blit(
                src,
                (rect.x, rect.y + c + top_len),
                area=pygame.Rect(0, 0, c, bot_len),
            )
            surface.blit(
                src,
                (rect.x + w - c, rect.y + c + top_len),
                area=pygame.Rect(0, 0, c, bot_len),
            )
    if border_width > 0:
        pygame.draw.rect(
            surface, tuple(border), rect, width=border_width, border_radius=radius
        )


def draw_panel(
    surface: pygame.Surface,
    rect: pygame.Rect | tuple[int, int, int, int],
    fill: tuple[int, int, int] = (14, 22, 36),
    border: tuple[int, int, int] = (86, 140, 200),
    radius: int = 14,
    alpha: int = 215,
    border_width: int = 2,
) -> None:
    """绘制半透明圆角面板。"""
    rect = pygame.Rect(rect)
    key = (
        rect.w,
        rect.h,
        tuple(fill),
        tuple(border),
        radius,
        alpha,
        border_width,
    )
    panel = _panel_cache.get(key)
    if panel is None:
        panel = pygame.Surface(rect.size, pygame.SRCALPHA)
        panel_rect = panel.get_rect()
        pygame.draw.rect(panel, (*fill, alpha), panel_rect, border_radius=radius)
        if border_width > 0:
            pygame.draw.rect(
                panel,
                (*border, 255),
                panel_rect,
                width=border_width,
                border_radius=radius,
            )
        _store_cached(_panel_cache, key, panel, _PANEL_CACHE_LIMIT)
    if not (surface.get_flags() & pygame.SRCALPHA):
        if _FAST_ALPHA:
            _blit_panel_flat(
                surface, rect, panel, fill, border, radius, alpha, border_width, key
            )
        else:
            _blit_panel_fast(
                surface, rect, panel, fill, border, radius, alpha, border_width
            )
        return
    surface.blit(panel, rect.topleft)


class FlatSprite:
    """不透明目标快贴精灵：把半透明大尺寸圆角精灵预混到竖向渐变底色上，
    绘制时按 9 宫格拆成「四角原 SRCALPHA 裁片 + 其余不透明整贴」。

    用于网页版（wasm 下 SRCALPHA 逐像素 alpha 贴图约 56 ns/px，而不透明贴图
    不足 1 ns/px）：角块保持精确圆角混合，边/中块为预混底色的不透明像素。
    """

    def __init__(
        self,
        sprite: pygame.Surface,
        bg_top: tuple[int, int, int],
        bg_bottom: tuple[int, int, int],
        corner: int = 0,
        mid: tuple[float, tuple[int, int, int]] | None = None,
        alpha: int | None = None,
    ) -> None:
        w, h = sprite.get_size()
        self.size = (w, h)
        self.corner = max(0, min(int(corner), w // 2, h // 2))
        src = sprite
        if alpha is not None:
            src = sprite.copy()
            src.set_alpha(max(0, min(255, int(alpha))))
            self.sprite: pygame.Surface | None = src
        else:
            self.sprite = sprite
        op = pygame.Surface((w, h))
        for y in range(h):
            f = y / max(1, h - 1)
            if mid is not None and f <= mid[0]:
                col = lerp_color(bg_top, mid[1], f / max(1e-6, mid[0]))
            elif mid is not None:
                col = lerp_color(
                    mid[1], bg_bottom, (f - mid[0]) / max(1e-6, 1.0 - mid[0])
                )
            else:
                col = lerp_color(bg_top, bg_bottom, f)
            op.fill(col, pygame.Rect(0, y, w, 1))
        if self.sprite is not None:
            op.blit(self.sprite, (0, 0))
        self.opaque = op

    def blit(self, surface: pygame.Surface, pos: tuple[int, int]) -> None:
        x, y = int(pos[0]), int(pos[1])
        w, h = self.size
        c = self.corner
        sa = self.sprite
        if c > 0 and sa is not None:
            surface.blit(sa, (x, y), area=pygame.Rect(0, 0, c, c))
            surface.blit(sa, (x + w - c, y), area=pygame.Rect(w - c, 0, c, c))
            surface.blit(sa, (x, y + h - c), area=pygame.Rect(0, h - c, c, c))
            surface.blit(
                sa, (x + w - c, y + h - c), area=pygame.Rect(w - c, h - c, c, c)
            )
        mw = w - 2 * c
        mh = h - 2 * c
        op = self.opaque
        if mw > 0:
            surface.blit(op, (x + c, y), area=pygame.Rect(c, 0, mw, h))
        if mh > 0 and c > 0:
            surface.blit(op, (x, y + c), area=pygame.Rect(0, c, c, mh))
            surface.blit(op, (x + w - c, y + c), area=pygame.Rect(w - c, c, c, mh))


def draw_bar(
    surface: pygame.Surface,
    rect: pygame.Rect | tuple[int, int, int, int],
    value: float,
    max_value: float,
    color: tuple[int, int, int],
    bg: tuple[int, int, int] = (28, 40, 58),
    radius: int = 6,
) -> None:
    """绘制水平进度条，value/max_value 夹在 0~1。"""
    rect = pygame.Rect(rect)
    pygame.draw.rect(surface, bg, rect, border_radius=radius)
    ratio = max(0.0, min(1.0, value / max_value if max_value else 0.0))
    if ratio > 0.0:
        width = max(2, int(rect.w * ratio))
        pygame.draw.rect(
            surface,
            color,
            pygame.Rect(rect.x, rect.y, min(rect.w, width), rect.h),
            border_radius=radius,
        )


class Button:
    """矩形按钮：支持悬停高亮、鼠标点击回调与 i18n 文本键。"""

    def __init__(
        self,
        rect: pygame.Rect | tuple[int, int, int, int],
        text_key: str | None = None,
        action: Callable[[], None] | None = None,
        text: str | None = None,
        primary: bool = False,
        size: int = 22,
        radius: int = 12,
        fast_tile: bool = True,
    ) -> None:
        self.rect = pygame.Rect(rect)
        self.text_key = text_key
        self.text = text
        self.action = action
        self.primary = primary
        self.size = size
        self.radius = radius
        # 文字压在描边、图标等横向非标色图形上时须逐像素贴图，否则预混块会露出矩形
        self.fast_tile = fast_tile
        self.enabled = True
        self.hovered = False

    def label(self, tr: object) -> str:
        if self.text_key is not None:
            return tr.t(self.text_key)  # type: ignore[attr-defined]
        return self.text or ""

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.enabled:
            return False
        if event.type == pygame.MOUSEMOTION:
            self.hovered = self.rect.collidepoint(event.pos)
        elif (
            event.type == pygame.MOUSEBUTTONDOWN
            and event.button == 1
            and self.rect.collidepoint(event.pos)
        ):
            if self.action is not None:
                self.action()
            return True
        return False

    def draw(
        self,
        surface: pygame.Surface,
        tr: object,
        label: str | None = None,
        highlight: bool = False,
    ) -> None:
        hovered = self.hovered or highlight
        fill = (36, 92, 140) if self.primary else (22, 34, 52)
        border = (120, 190, 240) if self.primary else (80, 120, 160)
        if not self.enabled:
            fill = (24, 30, 40)
            border = (60, 72, 86)
        elif hovered:
            fill = lighten(fill, 0.16)
            border = lighten(border, 0.3)
        draw_panel(
            surface,
            self.rect,
            fill=fill,
            border=border,
            radius=self.radius,
            alpha=238,
            border_width=2,
        )
        text = label if label is not None else self.label(tr)
        color = TEXT_LIGHT if self.enabled else TEXT_DIM
        draw_text(
            surface,
            text,
            self.size,
            color,
            self.rect.center,
            anchor="center",
            bold=self.primary,
            fast_tile=self.fast_tile,
        )
