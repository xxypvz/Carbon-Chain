"""通用 UI 组件：字体缓存、文字、面板、进度条与按钮。"""

from __future__ import annotations

from collections.abc import Callable

import pygame

from .chemistry import lighten

_FONT_CANDIDATES = "microsoftyahei,msyh,simhei,simsun,notosanscjk,arial"
_font_cache: dict[tuple[int, bool], pygame.font.Font] = {}

TEXT_LIGHT = (236, 243, 250)
TEXT_DIM = (150, 170, 190)
TEXT_ACCENT = (255, 214, 96)

# 中文字体缺少 Unicode 上下标字形，绘制时降级为缩小并偏移的普通字符
_SUBSCRIPTS = str.maketrans("₀₁₂₃₄₅₆₇₈₉₊₋", "0123456789+-")
_SUPERSCRIPTS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻", "0123456789+-")
_SUB_CHARS = set("₀₁₂₃₄₅₆₇₈₉₊₋")
_SUP_CHARS = set("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻")


def get_font(size: int, bold: bool = False) -> pygame.font.Font:
    """按字号与粗细取字体（带缓存）；候选字体覆盖 Windows 常见中文字体。"""
    key = (int(size), bool(bold))
    font = _font_cache.get(key)
    if font is None:
        font = pygame.font.SysFont(_FONT_CANDIDATES, int(size), bold=bold)
        _font_cache[key] = font
    return font


def clear_font_cache() -> None:
    _font_cache.clear()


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
        return get_font(size, bold).size(text)[0]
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
) -> pygame.Rect:
    """绘制文字，anchor 使用 pygame.Rect 的锚点属性名（如 center/midtop）。"""
    if any(ch in _SUB_CHARS or ch in _SUP_CHARS for ch in text):
        layer = _render_scripted(text, size, color, bold)
        rect = layer.get_rect(**{anchor: (int(pos[0]), int(pos[1]))})
        if shadow:
            shadow_layer = layer.copy()
            shadow_layer.fill((0, 0, 0, 140), special_flags=pygame.BLEND_RGBA_MULT)
            surface.blit(shadow_layer, rect.move(2, 2))
        surface.blit(layer, rect)
        return rect
    font = get_font(size, bold)
    image = font.render(text, True, color)
    rect = image.get_rect(**{anchor: (int(pos[0]), int(pos[1]))})
    if shadow:
        shadow_image = font.render(text, True, (0, 0, 0))
        shadow_image.set_alpha(140)
        surface.blit(shadow_image, rect.move(2, 2))
    surface.blit(image, rect)
    return rect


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
    surface.blit(panel, rect.topleft)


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
    ) -> None:
        self.rect = pygame.Rect(rect)
        self.text_key = text_key
        self.text = text
        self.action = action
        self.primary = primary
        self.size = size
        self.radius = radius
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
        )
