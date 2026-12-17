"""主菜单场景：开始游戏、溶液调配、语言/静音切换、退出与最高分展示。"""

from __future__ import annotations

import math
from typing import Any

import pygame

from .. import achievements, ui
from .. import chemistry as chem
from ..sprites import (
    draw_bond,
    draw_group_branch,
    draw_molecule_head,
    draw_sphere,
)
from .base import Scene

KEY_UP = (pygame.K_UP, pygame.K_w)
KEY_DOWN = (pygame.K_DOWN, pygame.K_s)
KEY_CONFIRM = (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE)

PANEL_SIZE = (520, 406)
PANEL_RADIUS = 28
PANEL_GLOW_MARGIN = 22
BUTTON_SIZE = (400, 42)
BUTTON_GAP = 8
BUTTON_Y_OFFSET = 72
BUTTON_RADIUS = 16
TOOLBAR_SIZE = (444, 44)
TOOLBAR_GAP = 20
HERO_N = 9
HERO_SPACING = 34.0


class MenuScene(Scene):
    def __init__(self, app: object) -> None:
        super().__init__(app)  # type: ignore[arg-type]
        self.width = int(app.settings["display"]["width"])  # type: ignore[attr-defined]
        self.height = int(app.settings["display"]["height"])  # type: ignore[attr-defined]
        self.selected = 0
        self.time = 0.0
        self.buttons: list[ui.Button] = []
        self.panel_rect = pygame.Rect(
            (self.width - PANEL_SIZE[0]) // 2,
            208,
            PANEL_SIZE[0],
            PANEL_SIZE[1],
        )
        self.pill_rect = pygame.Rect(0, 0, 400, 42)
        self.pill_rect.midtop = (self.width // 2, self.panel_rect.y + 20)
        self.toolbar_rect = pygame.Rect(
            (self.width - TOOLBAR_SIZE[0]) // 2,
            self.panel_rect.bottom + TOOLBAR_GAP,
            *TOOLBAR_SIZE,
        )
        self.volume_rect = pygame.Rect(0, 0, 70, 30)
        self.toolbar_buttons: list[ui.Button] = []
        self._title_cache: dict[tuple[str, int], tuple[Any, ...]] = {}
        self._title_comp: dict[tuple[str, int, int], pygame.Surface] = {}
        self._glass_cache: dict[str, Any] = {}
        self._button_cache: dict[tuple[bool, bool], tuple[Any, ...]] = {}
        self._sparkle_cache: dict[
            tuple[int, tuple[int, int, int], int], pygame.Surface
        ] = {}
        self._hero_shadow: pygame.Surface | None = None
        self._footer: pygame.Surface | None = None
        self._fast = bool(getattr(app, "is_web", False))
        self._flat_cache: dict[Any, Any] = {}
        self._panel_flat: Any = None
        self._bubbles = self._build_bubbles()
        self._build_buttons()
        self._build_toolbar()

    def _build_buttons(self) -> None:
        width, height = BUTTON_SIZE
        x = (self.width - width) // 2
        y0 = self.panel_rect.y + BUTTON_Y_OFFSET
        specs = [
            ("menu.start", self._start, True),
            ("menu.online", self._online, False),
            ("menu.mixing", self._mixing, False),
            ("menu.lab", self._lab, False),
            ("menu.language", self._language, False),
            ("menu.quit", self._quit, False),
        ]
        self.buttons = []
        for index, (key, action, primary) in enumerate(specs):
            rect = pygame.Rect(x, y0 + index * (height + BUTTON_GAP), width, height)
            self.buttons.append(
                ui.Button(rect, text_key=key, action=action, primary=primary, size=20)
            )

    def _build_toolbar(self) -> None:
        """菜单底部音频工具条：音效开关、音乐开关、音乐音量 − 百分比 ＋。"""
        bar = self.toolbar_rect
        bh = 30
        y = bar.y + (bar.h - bh) // 2
        x = bar.x + 15
        btn_w, vol_w, pct_w, gap_vol = 100, 30, 70, 32
        sound = ui.Button(
            (x, y, btn_w, bh),
            text_key="menu.sound_on",
            action=self._sound,
            size=15,
            radius=15,
        )
        x += btn_w + 8
        music = ui.Button(
            (x, y, btn_w, bh),
            text_key="menu.music_on",
            action=self._music,
            size=15,
            radius=15,
        )
        x += btn_w + 12
        minus = ui.Button(
            (x, y, vol_w, bh),
            text="−",
            action=self._volume_down,
            size=18,
            radius=15,
            fast_tile=False,
        )
        x += vol_w + gap_vol
        self.volume_rect = pygame.Rect(x, y, pct_w, bh)
        x += pct_w + gap_vol
        plus = ui.Button(
            (x, y, vol_w, bh),
            text="＋",
            action=self._volume_up,
            size=18,
            radius=15,
            fast_tile=False,
        )
        self.toolbar_buttons = [sound, music, minus, plus]

    # ------------------------------------------------------------------ 行为

    def _start(self) -> None:
        self.app.audio.play("click")  # type: ignore[attr-defined]
        self.app.switch("skins")  # type: ignore[attr-defined]

    def _online(self) -> None:
        self.app.audio.play("click")  # type: ignore[attr-defined]
        self.app.switch("online")  # type: ignore[attr-defined]

    def _mixing(self) -> None:
        self.app.audio.play("click")  # type: ignore[attr-defined]
        self.app.switch("mixing")  # type: ignore[attr-defined]

    def _lab(self) -> None:
        self.app.audio.play("click")  # type: ignore[attr-defined]
        self.app.switch("lab")  # type: ignore[attr-defined]

    def _language(self) -> None:
        self.app.toggle_language()  # type: ignore[attr-defined]

    def _sound(self) -> None:
        self.app.toggle_mute()  # type: ignore[attr-defined]

    def _music(self) -> None:
        self.app.toggle_music()  # type: ignore[attr-defined]

    def _volume_down(self) -> None:
        self.app.change_music_volume(-0.1)  # type: ignore[attr-defined]

    def _volume_up(self) -> None:
        self.app.change_music_volume(0.1)  # type: ignore[attr-defined]

    def _quit(self) -> None:
        self.app.audio.play("click")  # type: ignore[attr-defined]
        self.app.running = False  # type: ignore[attr-defined]

    def on_enter(self, **kwargs: object) -> None:
        self.selected = 0
        for button in [*self.buttons, *self.toolbar_buttons]:
            button.hovered = False

    def update(self, dt: float) -> None:
        self.time += dt

    # ------------------------------------------------------------------ 事件

    def handle_event(self, event: pygame.event.Event) -> None:
        for button in self.buttons:
            if button.handle_event(event):
                return
        for button in self.toolbar_buttons:
            if button.handle_event(event):
                return
        if event.type == pygame.KEYDOWN:
            if event.key in KEY_UP:
                self.selected = (self.selected - 1) % len(self.buttons)
                self.app.audio.play("click")  # type: ignore[attr-defined]
            elif event.key in KEY_DOWN:
                self.selected = (self.selected + 1) % len(self.buttons)
                self.app.audio.play("click")  # type: ignore[attr-defined]
            elif event.key in KEY_CONFIRM:
                self.buttons[self.selected].action()  # type: ignore[misc]

    # ------------------------------------------------------------------ 缓存图层

    def _button_label(self, index: int, button: ui.Button) -> str | None:
        tr = self.app.tr  # type: ignore[attr-defined]
        if button.text_key == "menu.language":
            return tr.t("menu.language")
        if button.text_key == "menu.sound_on":
            key = "menu.sound_off" if self.app.audio.muted else "menu.sound_on"  # type: ignore[attr-defined]
            return tr.t(key)
        return None

    def _toolbar_label(self, button: ui.Button) -> str | None:
        tr = self.app.tr  # type: ignore[attr-defined]
        if button.text_key == "menu.sound_on":
            key = "menu.sound_off" if self.app.audio.muted else "menu.sound_on"  # type: ignore[attr-defined]
            return tr.t(key)
        if button.text_key == "menu.music_on":
            key = "menu.music_on" if self.app.audio.music_on else "menu.music_off"  # type: ignore[attr-defined]
            return tr.t(key)
        return None

    def _title_layers(self, text: str, size: int) -> tuple[Any, ...]:
        key = (text, size)
        cached = self._title_cache.get(key)
        if cached is not None:
            return cached
        font = ui.get_font(size, True)
        white = font.render(text, True, (255, 255, 255))
        w, h = white.size
        pad = 28
        glow = pygame.Surface((w + pad * 2, h + pad * 2), pygame.SRCALPHA)
        glow.blit(font.render(text, True, (126, 160, 255)), (pad, pad))
        small = pygame.transform.smoothscale(
            glow, (max(1, glow.get_width() // 5), max(1, glow.get_height() // 5))
        )
        glow = pygame.transform.smoothscale(small, (w + pad * 2, h + pad * 2))
        # 标题渐变：冷白 → 淡紫 → 冰蓝
        grad = pygame.Surface((w, h), pygame.SRCALPHA)
        top = (255, 253, 247)
        mid = (238, 233, 255)
        bottom = (182, 214, 255)
        for y in range(h):
            f = y / max(1, h - 1)
            if f < 0.5:
                color = chem.lerp_color(top, mid, f / 0.5)
            else:
                color = chem.lerp_color(mid, bottom, (f - 0.5) / 0.5)
            pygame.draw.line(grad, (*color, 255), (0, y), (w, y))
        grad.blit(white, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        shadow_img = font.render(text, True, (4, 8, 22))
        shadow_img.set_alpha(150)
        shadow = pygame.Surface((w, h), pygame.SRCALPHA)
        shadow.blit(shadow_img, (0, 0))
        cached = (glow, grad, shadow)
        self._title_cache[key] = cached
        return cached

    def _glass_panel(self) -> tuple[pygame.Surface, pygame.Surface]:
        cached = self._glass_cache.get("panel")
        if cached is not None:
            return cached
        w, h = PANEL_SIZE
        margin = PANEL_GLOW_MARGIN
        glow = pygame.Surface((w + margin * 2, h + margin * 2), pygame.SRCALPHA)
        for expand, alpha in ((16, 12), (10, 18), (5, 26)):
            ring = pygame.Rect(
                margin - expand,
                margin - expand,
                w + expand * 2,
                h + expand * 2,
            )
            pygame.draw.rect(
                glow,
                (112, 146, 255, alpha),
                ring,
                width=5,
                border_radius=PANEL_RADIUS + expand,
            )
        grad = pygame.Surface((w, h), pygame.SRCALPHA)
        top = (28, 42, 82)
        bottom = (10, 16, 38)
        for y in range(h):
            f = y / max(1, h - 1)
            color = chem.lerp_color(top, bottom, f)
            alpha = int(round(186 + 14 * f))
            pygame.draw.line(grad, (*color, alpha), (0, y), (w, y))
        mask = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.rect(
            mask, (255, 255, 255, 255), mask.get_rect(), border_radius=PANEL_RADIUS
        )
        grad.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        body = pygame.Surface((w, h), pygame.SRCALPHA)
        body.blit(grad, (0, 0))
        deco = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.rect(
            deco,
            (160, 194, 255, 120),
            deco.get_rect(),
            width=2,
            border_radius=PANEL_RADIUS,
        )
        pygame.draw.rect(
            deco,
            (230, 240, 255, 42),
            deco.get_rect().inflate(-10, -10),
            width=1,
            border_radius=PANEL_RADIUS - 5,
        )
        pygame.draw.rect(
            deco, (255, 255, 255, 12), pygame.Rect(30, 12, w - 60, 46), border_radius=22
        )
        body.blit(deco, (0, 0))
        cached = (glow, body)
        self._glass_cache["panel"] = cached
        return cached

    def _button_surface(
        self, primary: bool, active: bool
    ) -> tuple[pygame.Surface, pygame.Surface | None]:
        key = (primary, active)
        cached = self._button_cache.get(key)
        if cached is not None:
            return cached
        w, h = BUTTON_SIZE
        if primary:
            top = (98, 180, 248) if active else (70, 150, 226)
            bottom = (42, 114, 194) if active else (28, 86, 160)
            border = (184, 228, 255, 240) if active else (132, 192, 246, 205)
            border_w = 2
            alpha_top, alpha_bottom = 238, 244
        else:
            top = (34, 54, 92) if active else (20, 32, 58)
            bottom = (16, 26, 50) if active else (12, 20, 40)
            border = (168, 208, 255, 224) if active else (92, 124, 176, 172)
            border_w = 2 if active else 1
            alpha_top, alpha_bottom = (224, 228) if active else (190, 196)
        grad = pygame.Surface((w, h), pygame.SRCALPHA)
        for y in range(h):
            f = y / max(1, h - 1)
            color = chem.lerp_color(top, bottom, f)
            alpha = int(round(alpha_top + (alpha_bottom - alpha_top) * f))
            pygame.draw.line(grad, (*color, alpha), (0, y), (w, y))
        mask = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.rect(
            mask, (255, 255, 255, 255), mask.get_rect(), border_radius=BUTTON_RADIUS
        )
        grad.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        body = pygame.Surface((w, h), pygame.SRCALPHA)
        body.blit(grad, (0, 0))
        deco = pygame.Surface((w, h), pygame.SRCALPHA)
        sheen = pygame.Rect(10, 3, w - 20, h // 2 - 2)
        pygame.draw.rect(
            deco,
            (255, 255, 255, 26 if active else 14),
            sheen,
            border_radius=BUTTON_RADIUS - 4,
        )
        pygame.draw.rect(
            deco, border, deco.get_rect(), width=border_w, border_radius=BUTTON_RADIUS
        )
        if active and not primary:
            pygame.draw.rect(
                deco,
                (255, 214, 96, 235),
                pygame.Rect(12, 14, 4, h - 28),
                border_radius=2,
            )
        body.blit(deco, (0, 0))
        glow: pygame.Surface | None = None
        if primary:
            margin = 14
            glow = pygame.Surface((w + margin * 2, h + margin * 2), pygame.SRCALPHA)
            for expand, alpha in ((8, 30 if active else 14), (4, 46 if active else 22)):
                ring = pygame.Rect(
                    margin - expand,
                    margin - expand,
                    w + expand * 2,
                    h + expand * 2,
                )
                pygame.draw.rect(
                    glow,
                    (120, 196, 255, alpha),
                    ring,
                    width=5,
                    border_radius=BUTTON_RADIUS + expand,
                )
        cached = (body, glow)
        self._button_cache[key] = cached
        return cached

    def _footer_shade(self) -> pygame.Surface:
        if self._footer is None:
            h = 116
            surf = pygame.Surface((self.width, h), pygame.SRCALPHA)
            for y in range(h):
                f = min(1.0, y / 40.0)
                alpha = int(round(120 * f))
                pygame.draw.line(surf, (6, 10, 26, alpha), (0, y), (self.width, y))
            self._footer = surf
        return self._footer

    # ------------------------------------------------------------------ 装饰

    def _fast_ok(self, surface: pygame.Surface) -> bool:
        """网页版且目标为不透明表面时启用预混底色快贴路径。"""
        return self._fast and not (surface.get_flags() & pygame.SRCALPHA)

    def _flat_sprite(
        self,
        key: Any,
        sprite: pygame.Surface,
        top: tuple[int, int, int],
        bottom: tuple[int, int, int],
        corner: int,
        mid: tuple[float, tuple[int, int, int]] | None = None,
        alpha: int | None = None,
    ) -> ui.FlatSprite:
        flat = self._flat_cache.get(key)
        if flat is None:
            if len(self._flat_cache) >= 96:
                self._flat_cache.clear()
            flat = ui.FlatSprite(
                sprite, top, bottom, corner=corner, mid=mid, alpha=alpha
            )
            self._flat_cache[key] = flat
        return flat

    def _blit_glass(self, surface: pygame.Surface) -> None:
        glow, body = self._glass_panel()
        panel = self.panel_rect
        gx, gy = panel.x - PANEL_GLOW_MARGIN, panel.y - PANEL_GLOW_MARGIN
        self._panel_flat = None
        if not self._fast_ok(surface):
            surface.blit(glow, (gx, gy))
            surface.blit(body, panel.topleft)
            return
        # 从面板左缘无遮挡处采样背景竖向渐变（含 0.42 高度的折点），把光晕与
        # 玻璃体预混成不透明 9 宫格精灵，避开大尺寸逐像素 alpha 贴图
        sx = panel.left + 6
        mid_y = int(self.height * 0.42)
        mid_col = tuple(surface.get_at((sx, mid_y))[:3])
        g_top = tuple(surface.get_at((sx, gy))[:3])
        g_bot = tuple(surface.get_at((sx, panel.bottom + PANEL_GLOW_MARGIN - 1))[:3])
        glow_flat = self._flat_sprite(
            ("glow", g_top, mid_col, g_bot),
            glow,
            g_top,
            g_bot,
            corner=PANEL_RADIUS + 24,
            mid=((mid_y - gy) / float(glow.get_height()), mid_col),
        )
        b_top = tuple(surface.get_at((sx, panel.y))[:3])
        b_bot = tuple(surface.get_at((sx, panel.bottom - 1))[:3])
        body_flat = self._flat_sprite(
            ("body", b_top, mid_col, b_bot),
            body,
            b_top,
            b_bot,
            corner=PANEL_RADIUS + 6,
            mid=((mid_y - panel.y) / float(panel.h), mid_col),
        )
        glow_flat.blit(surface, (gx, gy))
        body_flat.blit(surface, panel.topleft)
        self._panel_flat = body_flat

    def _draw_sparkle(
        self,
        surface: pygame.Surface,
        pos: tuple[float, float],
        size: int,
        color: tuple[int, int, int],
        alpha: int,
    ) -> None:
        if alpha <= 4:
            return
        s = max(2, int(size))
        alpha_key = max(0, min(255, int(alpha))) // 4
        key = (s, tuple(color), alpha_key)
        layer = self._sparkle_cache.get(key)
        if layer is None:
            a = alpha_key * 4
            layer = pygame.Surface((s * 2 + 2, s * 2 + 2), pygame.SRCALPHA)
            c = s + 1
            pygame.draw.line(layer, (*color, a), (c - s, c), (c + s, c), 2)
            pygame.draw.line(layer, (*color, a), (c, c - s), (c, c + s), 2)
            d = max(2, s // 3)
            dim = (*color, a // 2)
            pygame.draw.line(layer, dim, (c - d, c - d), (c + d, c + d), 1)
            pygame.draw.line(layer, dim, (c - d, c + d), (c + d, c - d), 1)
            if len(self._sparkle_cache) >= 96:
                self._sparkle_cache.clear()
            self._sparkle_cache[key] = layer
        c = s + 1
        surface.blit(layer, (int(pos[0]) - c, int(pos[1]) - c))

    @staticmethod
    def _make_bubble(radius: int, color: tuple[int, int, int]) -> pygame.Surface:
        size = radius * 2 + 6
        surf = pygame.Surface((size, size), pygame.SRCALPHA)
        c = size // 2
        pygame.draw.circle(surf, (*color, 34), (c, c), radius)
        pygame.draw.circle(surf, (*chem.lighten(color, 0.35), 150), (c, c), radius, 2)
        hi_r = max(1, int(round(radius * 0.24)))
        pygame.draw.circle(
            surf, (255, 255, 255, 170), (c - radius // 3, c - radius // 3), hi_r
        )
        pygame.draw.circle(
            surf,
            (*chem.lighten(color, 0.55), 90),
            (c + radius // 3, c + radius // 3),
            max(1, hi_r // 2),
        )
        return surf

    def _build_bubbles(self) -> list[tuple[int, int, float, float, pygame.Surface]]:
        specs = [
            (74, 472, 11, (120, 190, 250), 16, 0.2),
            (252, 548, 8, (235, 160, 220), 12, 1.3),
            (96, 618, 15, (140, 220, 190), 18, 2.4),
            (288, 398, 7, (255, 205, 120), 10, 3.1),
            (1204, 482, 12, (170, 150, 250), 16, 0.9),
            (1008, 572, 9, (120, 210, 240), 12, 2.0),
            (1216, 626, 7, (230, 130, 140), 10, 3.6),
            (996, 418, 14, (150, 230, 210), 17, 1.7),
        ]
        return [
            (x, y, drift, phase, self._make_bubble(radius, color))
            for x, y, radius, color, drift, phase in specs
        ]

    def _draw_ring(
        self,
        surface: pygame.Surface,
        center: tuple[int, int],
        radius: float,
        colors: tuple[tuple[int, int, int], tuple[int, int, int]],
        phase: float,
    ) -> None:
        cx, cy = center
        ang = self.time * 0.35 + phase
        bond_col = chem.lerp_color(colors[0], (232, 240, 252), 0.25)
        outer = [
            (
                cx + math.cos(ang + k * math.pi / 3) * radius,
                cy + math.sin(ang + k * math.pi / 3) * radius,
            )
            for k in range(6)
        ]
        inner = [
            (
                cx + math.cos(ang + k * math.pi / 3) * radius * 0.74,
                cy + math.sin(ang + k * math.pi / 3) * radius * 0.74,
            )
            for k in range(6)
        ]
        for k in range(6):
            draw_bond(
                surface,
                outer[k],
                outer[(k + 1) % 6],
                bond_col,
                width=max(4, int(radius * 0.13)),
            )
        for k in (0, 2, 4):
            draw_bond(
                surface,
                inner[k],
                inner[(k + 1) % 6],
                chem.darken(bond_col, 0.3),
                width=max(2, int(radius * 0.065)),
            )
        for k in range(6):
            draw_sphere(
                surface,
                (int(round(outer[k][0])), int(round(outer[k][1]))),
                radius * 0.24,
                colors[k % 2],
            )

    def _draw_hero_chain(self, surface: pygame.Surface) -> None:
        t = self.time
        profile = self.app.profile  # type: ignore[attr-defined]
        skin_id = str(profile.get("skin", "cu_aqua"))
        skin = (
            chem.SKIN_BY_ID.get(skin_id)
            or chem.SKIN_BY_ID.get("cu_aqua")
            or chem.SKINS[0]
        )
        skin_color: tuple[int, int, int] = tuple(skin["color"])  # type: ignore[assignment]
        n = HERO_N
        spacing = HERO_SPACING
        head_x = self.width // 2 + 136 + math.sin(t * 0.85) * 20.0
        head_y = 212.0 + math.sin(t * 1.7) * 4.0
        pts: list[tuple[float, float]] = [(head_x, head_y)]
        for k in range(1, n):
            wave = math.sin(t * 1.8 - k * 0.58) * (2.0 + min(k, 6) * 1.45)
            pts.append((head_x - k * spacing, head_y + wave))
        radii = [spacing * 0.43 * (1.0 - 0.24 * (k / (n - 1))) for k in range(n)]
        head_size = 50

        if not self._fast_ok(surface):
            # 投影层（局部小画布复用，先画后贴）；网页快路径下碳链只画面板
            # 上沿以上，投影都在面板下方被遮住，略过
            layer_x, layer_y, layer_w, layer_h = 450, 164, 400, 94
            shadow = self._hero_shadow
            if shadow is None:
                shadow = pygame.Surface((layer_w, layer_h), pygame.SRCALPHA)
                self._hero_shadow = shadow
            else:
                shadow.fill((0, 0, 0, 0))
            for k in range(1, n):
                r = radii[k]
                sx = pts[k][0] - layer_x
                sy = pts[k][1] + 4.5 - layer_y
                for wf, hf, alpha in ((1.02, 1.16, 26), (0.80, 0.90, 44)):
                    w = r * 2.0 * wf
                    h = r * hf
                    pygame.draw.ellipse(
                        shadow,
                        (6, 10, 24, alpha),
                        pygame.Rect(
                            int(round(sx - w / 2)),
                            int(round(sy - h / 2)),
                            int(round(w)),
                            int(round(h)),
                        ),
                    )
            hsx = head_x - layer_x
            hsy = head_y + 6.0 - layer_y
            for scale, alpha in ((1.08, 24), (0.80, 44)):
                w = head_size * 1.08 * scale
                h = head_size * 0.56 * scale
                pygame.draw.ellipse(
                    shadow,
                    (6, 10, 24, alpha),
                    pygame.Rect(
                        int(round(hsx - w / 2)),
                        int(round(hsy - h / 2)),
                        int(round(w)),
                        int(round(h)),
                    ),
                )
            surface.blit(shadow, (layer_x, layer_y))

        # 球棍键（含头-颈）
        for k in range(n - 2, -1, -1):
            ratio = k / max(1, n - 1)
            bond_color = chem.lerp_color(skin_color, (232, 240, 252), 0.45)
            bond_color = chem.lerp_color(
                bond_color, chem.darken(bond_color, 0.52), 0.38 * ratio
            )
            width = max(6, int(round(spacing * (0.34 - 0.10 * ratio))))
            draw_bond(surface, pts[k], pts[k + 1], bond_color, width=width)

        # 身体原子球（由尾至颈）
        for k in range(n - 1, 0, -1):
            ratio = k / (n - 1)
            atom_col = chem.lerp_color(skin_color, (232, 240, 252), 0.06 + 0.20 * ratio)
            draw_sphere(
                surface,
                (int(round(pts[k][0])), int(round(pts[k][1]))),
                radii[k],
                atom_col,
            )

        groups = self.app.settings.get("groups", {})  # type: ignore[attr-defined]
        ch3 = groups.get("CH3", {})
        if ch3:
            k = 4
            cx_i, cy_i = int(round(pts[k][0])), int(round(pts[k][1]))
            gcolor = tuple(ch3.get("color", (96, 106, 124)))
            pygame.draw.circle(
                surface, gcolor, (cx_i, cy_i), int(round(radii[k])) + 1, 2
            )
            ui.draw_text(
                surface,
                "CH₃",
                9,
                (246, 250, 255),
                (cx_i, cy_i),
                anchor="center",
                bold=True,
                shadow=False,
                fast_tile=False,
            )

        # 侧链球簇：OH 朝上、C₆H₅ 朝下
        group_r = 6.5
        for k, gid in ((2, "OH"), (5, "C6H5")):
            gdef = groups.get(gid)
            if not gdef:
                continue
            gcolor = tuple(gdef.get("color", (150, 160, 180)))
            ahead = pts[k - 1]
            behind = pts[k + 1]
            tx, ty = ahead[0] - behind[0], ahead[1] - behind[1]
            tlen = math.hypot(tx, ty) or 1.0
            tx, ty = tx / tlen, ty / tlen
            perp_x, perp_y = -ty, tx
            side_sign = 1 if k % 2 else -1
            offset = radii[k] + group_r * 0.6
            gx = pts[k][0] + perp_x * side_sign * offset
            gy = pts[k][1] + perp_y * side_sign * offset
            draw_bond(surface, pts[k], (gx, gy), chem.darken(gcolor, 0.52), width=4)
            draw_group_branch(
                surface,
                (gx, gy),
                (perp_x * side_sign, perp_y * side_sign),
                group_r,
                gid,
                gcolor,
                crowded=False,
                pulse=0.0,
            )

        draw_molecule_head(
            surface,
            (head_x, head_y),
            head_size,
            skin_id,
            skin_color,
            direction=(1, 0),
            time=t,
        )

    def _draw_decor(self, surface: pygame.Surface, hero: bool = True) -> None:
        t = self.time
        for base_x, base_y, drift, phase, sprite in self._bubbles:
            bx = base_x + math.sin(t * 0.5 + phase) * 6.0
            by = base_y + math.sin(t * 0.45 + phase * 1.7) * drift
            rect = sprite.get_rect(center=(int(round(bx)), int(round(by))))
            surface.blit(sprite, rect)
        self._draw_ring(
            surface, (150, 244), 46, ((120, 170, 235), (168, 150, 250)), 0.0
        )
        ui.draw_text(
            surface,
            "C₆H₆",
            15,
            (162, 192, 228),
            (150, 324),
            anchor="center",
            shadow=False,
        )
        right_x = self.width - 150
        self._draw_ring(
            surface, (right_x, 244), 42, ((176, 142, 248), (120, 205, 200)), 0.5
        )
        ui.draw_text(
            surface,
            "C₆H₆",
            15,
            (162, 192, 228),
            (right_x, 318),
            anchor="center",
            shadow=False,
        )
        if hero:
            self._draw_hero_chain(surface)

    def _title_composite(
        self,
        text: str,
        size: int,
        alpha: int,
        rect: pygame.Rect,
        origin: tuple[int, int],
    ) -> pygame.Surface:
        """把投影、指定透明度的光晕与渐变字合成为一张 SRCALPHA 图层（按档位缓存）。"""
        key = (text, size, alpha)
        comp = self._title_comp.get(key)
        if comp is not None:
            return comp
        glow, grad, shadow = self._title_layers(text, size)
        w, h = glow.get_size()
        comp = pygame.Surface((w, h), pygame.SRCALPHA)
        ox, oy = origin
        comp.blit(shadow, (rect.x - ox, rect.y + 5 - oy))
        layer = glow.copy()
        layer.set_alpha(alpha)
        comp.blit(layer, (0, 0))
        comp.blit(grad, (rect.x - ox, rect.y - oy))
        if len(self._title_comp) >= 16:
            self._title_comp.clear()
        self._title_comp[key] = comp
        return comp

    def _draw_title(
        self,
        surface: pygame.Surface,
        text: str,
        size: int,
        center: tuple[int, int],
    ) -> pygame.Rect:
        glow, grad, shadow = self._title_layers(text, size)
        rect = grad.get_rect(center=center)
        if self._fast_ok(surface):
            # 网页快路径：三层合成到预混底色的不透明贴图，光晕透明度按 4 档量化
            pulse = 0.5 + 0.5 * math.sin(self.time * 1.8)
            a = int(150 + 45 * pulse)
            aq = 150 + 15 * max(0, min(3, int(round((a - 150) / 15.0))))
            gw, gh = glow.get_size()
            gx = center[0] - gw // 2
            gy = center[1] - gh // 2
            sw, sh = surface.get_size()
            sx = max(0, min(sw - 1, gx + 6))
            top = tuple(surface.get_at((sx, max(0, min(sh - 1, gy))))[:3])
            bottom = tuple(surface.get_at((sx, max(0, min(sh - 1, gy + gh - 1))))[:3])
            comp = self._title_composite(text, size, aq, rect, (gx, gy))
            self._flat_sprite(
                ("title", text, size, aq, top, bottom), comp, top, bottom, 0
            ).blit(surface, (gx, gy))
            return rect
        surface.blit(shadow, rect.move(0, 5))
        glow.set_alpha(int(150 + 45 * (0.5 + 0.5 * math.sin(self.time * 1.8))))
        surface.blit(
            glow,
            (
                center[0] - glow.get_width() // 2,
                center[1] - glow.get_height() // 2,
            ),
        )
        surface.blit(grad, rect)
        return rect

    def _draw_button(
        self,
        surface: pygame.Surface,
        index: int,
        button: ui.Button,
        label: str,
    ) -> None:
        active = button.hovered or index == self.selected
        body, glow = self._button_surface(button.primary, active)
        rect = button.rect
        panel_flat = self._panel_flat
        if panel_flat is not None and self._fast_ok(surface):
            # 网页快路径：按钮底与主按钮光晕都预混到已 flatten 的面板底色上
            op = panel_flat.opaque
            panel = self.panel_rect
            ow, oh = op.get_size()
            lx = max(0, min(ow - 1, rect.centerx - panel.x))
            ly0 = max(0, min(oh - 1, rect.y - panel.y))
            ly1 = max(0, min(oh - 1, rect.bottom - 1 - panel.y))
            b_top = tuple(op.get_at((lx, ly0))[:3])
            b_bot = tuple(op.get_at((lx, ly1))[:3])
            body_flat = self._flat_sprite(
                ("btn", button.primary, active, b_top, b_bot),
                body,
                b_top,
                b_bot,
                corner=BUTTON_RADIUS + 2,
            )
            glow_flat = None
            if glow is not None:
                pulse = 0.5 + 0.5 * math.sin(self.time * 2.2)
                a = int(170 + 85 * pulse)
                aq = 170 + 17 * max(0, min(5, int(round((a - 170) / 17.0))))
                gy0 = max(0, min(oh - 1, rect.y - 14 - panel.y))
                gy1 = max(0, min(oh - 1, rect.bottom + 13 - panel.y))
                g_top = tuple(op.get_at((lx, gy0))[:3])
                g_bot = tuple(op.get_at((lx, gy1))[:3])
                glow_flat = self._flat_sprite(
                    ("bglow", button.primary, active, aq, g_top, g_bot),
                    glow,
                    g_top,
                    g_bot,
                    corner=BUTTON_RADIUS + 16,
                    alpha=aq,
                )
            if glow_flat is not None:
                glow_flat.blit(surface, (rect.x - 14, rect.y - 14))
            body_flat.blit(surface, rect.topleft)
        else:
            if glow is not None:
                pulse = 0.5 + 0.5 * math.sin(self.time * 2.2)
                glow.set_alpha(int(170 + 85 * pulse))
                surface.blit(glow, (rect.x - 14, rect.y - 14))
            surface.blit(body, rect.topleft)
        cy = rect.centery
        if button.primary:
            tw = ui.text_width(label, button.size, bold=True)
            total = 16 + 12 + tw
            sx = rect.centerx - total // 2
            pygame.draw.polygon(
                surface,
                (255, 234, 168),
                [(sx, cy - 8), (sx, cy + 8), (sx + 15, cy)],
            )
            ui.draw_text(
                surface,
                label,
                button.size,
                (248, 252, 255),
                (sx + 28, cy),
                anchor="midleft",
                bold=True,
            )
        else:
            color = (246, 250, 255) if active else (214, 226, 244)
            ui.draw_text(
                surface,
                label,
                button.size,
                color,
                (rect.centerx, cy),
                anchor="center",
                bold=active,
            )

    # ------------------------------------------------------------------ 渲染主入口

    def render(self, surface: pygame.Surface) -> None:
        tr = self.app.tr  # type: ignore[attr-defined]
        # 标题
        title_text = tr.t("app.title")
        title_rect = self._draw_title(surface, title_text, 92, (self.width // 2, 86))
        pulse = 0.5 + 0.5 * math.sin(self.time * 2.4)
        self._draw_sparkle(
            surface,
            (title_rect.left - 34, title_rect.centery - 14),
            9 + int(3 * pulse),
            (255, 226, 140),
            int(90 + 120 * pulse),
        )
        self._draw_sparkle(
            surface,
            (title_rect.right + 30, title_rect.centery + 14),
            7 + int(2 * (1 - pulse)),
            (188, 224, 255),
            int(80 + 110 * (1 - pulse)),
        )
        # 副标题与两侧装饰细线
        subtitle = tr.t("app.subtitle")
        sub_y = 162
        sub_rect = ui.draw_text(
            surface,
            subtitle,
            19,
            (206, 220, 238),
            (self.width // 2, sub_y),
            anchor="center",
        )
        line_col = (104, 136, 196)
        for sign in (-1, 1):
            x0 = self.width // 2 + sign * (sub_rect.width // 2 + 22)
            x1 = x0 + sign * 84
            pygame.draw.line(surface, line_col, (x0, sub_y), (x1, sub_y), 2)
            pygame.draw.circle(surface, (168, 196, 244), (x0, sub_y), 3)
        # 装饰：气泡、3D 球棍苯环、主视觉碳链
        if self._fast_ok(surface):
            # 网页快贴的玻璃面板是不透明整贴：主视觉碳链改到面板之后绘制，并裁到
            # 面板上沿以上（与桌面版被面板挡住后的可见部分一致）
            self._draw_decor(surface, hero=False)
            self._blit_glass(surface)
            clip = pygame.Rect(0, 0, self.width, self.panel_rect.y)
            old_clip = surface.get_clip()
            surface.set_clip(old_clip.clip(clip))
            self._draw_hero_chain(surface)
            surface.set_clip(old_clip)
        else:
            self._draw_decor(surface)
            self._blit_glass(surface)
        panel = self.panel_rect
        # 按钮（先画按钮再画徽章：主按钮光晕上沿与徽章下沿有 4px 透明的重叠区，
        # 网页快路径的预混光晕不透明，徽章须盖在上面）
        for index, button in enumerate(self.buttons):
            label = self._button_label(index, button)
            if label is None:
                label = button.label(tr)
            self._draw_button(surface, index, button, label)
        # 最高分徽章
        pill = self.pill_rect
        ui.draw_panel(
            surface,
            pill,
            fill=(10, 18, 36),
            border=(224, 184, 92),
            radius=21,
            alpha=205,
            border_width=2,
        )
        dx, dy = pill.x + 28, pill.centery
        pygame.draw.polygon(
            surface,
            (255, 214, 96),
            [(dx, dy - 7), (dx + 6, dy), (dx, dy + 7), (dx - 6, dy)],
        )
        highscores = self.app.highscores  # type: ignore[attr-defined]
        pill_text = tr.t(
            "menu.highscore",
            goal=highscores.get("goal", 0),
            endless=highscores.get("endless", 0),
        )
        font_size = 20
        while (
            font_size > 12
            and ui.get_font(font_size, True).size(pill_text)[0] > pill.w - 66
        ):
            font_size -= 1
        ui.draw_text(
            surface,
            pill_text,
            font_size,
            ui.TEXT_ACCENT,
            pill.center,
            anchor="center",
            bold=True,
        )
        # 当前永久职阶（面板底部）
        state = self.app.achievement_state  # type: ignore[attr-defined]
        rank = achievements.rank_of(state)
        rank_text = tr.t(
            "lab.rank_total",
            rank=tr.t(f"rank.{rank.index}"),
            total=achievements.rank_total(state),
        )
        rank_y = panel.bottom - 22
        rank_size = ui.fit_font_size(rank_text, 380, 15, 11, True)
        rank_w = ui.text_width(rank_text, rank_size, True)
        mark_x = self.width // 2 - rank_w // 2 - 14
        pygame.draw.polygon(
            surface,
            rank.color,
            [
                (mark_x, rank_y - 6),
                (mark_x + 6, rank_y),
                (mark_x, rank_y + 6),
                (mark_x - 6, rank_y),
            ],
        )
        ui.draw_text(
            surface,
            rank_text,
            rank_size,
            rank.color,
            (self.width // 2 + 6, rank_y),
            anchor="center",
            bold=True,
            shadow=False,
        )
        # 底部音频工具条
        self._draw_toolbar(surface, tr)
        # 底部标语与操作提示
        if self._fast_ok(surface):
            fy = self.height - 116
            ft = tuple(surface.get_at((8, fy))[:3])
            fb = tuple(surface.get_at((8, self.height - 1))[:3])
            self._flat_sprite(("footer", ft, fb), self._footer_shade(), ft, fb, 0).blit(
                surface, (0, fy)
            )
        else:
            surface.blit(self._footer_shade(), (0, self.height - 116))
        ui.draw_text(
            surface,
            tr.t("menu.tagline"),
            19,
            (226, 236, 250),
            (self.width // 2, 706),
            anchor="center",
        )
        ui.draw_text(
            surface,
            tr.t("menu.hint"),
            15,
            (176, 198, 224),
            (self.width // 2, 746),
            anchor="center",
        )

    def _draw_toolbar(self, surface: pygame.Surface, tr: Any) -> None:
        ui.draw_panel(
            surface,
            self.toolbar_rect,
            fill=(10, 18, 36),
            border=(120, 164, 220),
            radius=22,
            alpha=205,
            border_width=1,
        )
        for button in self.toolbar_buttons:
            label = self._toolbar_label(button)
            button.draw(surface, tr, label=label)
        volume = float(self.app.audio.music_volume)  # type: ignore[attr-defined]
        text = tr.t("menu.music_volume", percent=int(round(volume * 100)))
        minus, plus = self.toolbar_buttons[2], self.toolbar_buttons[3]
        avail = plus.rect.left - minus.rect.right - 16
        ui.draw_text(
            surface,
            text,
            ui.fit_font_size(text, avail, 15, bold=True),
            (214, 228, 246),
            self.volume_rect.center,
            anchor="center",
            bold=True,
            shadow=False,
        )
