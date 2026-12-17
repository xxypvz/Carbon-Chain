"""蛇头选择场景：14 套分子皮肤、初始长度、预注入基团、游戏模式、难度与操控方式。"""

from __future__ import annotations

from typing import Any

import pygame

from .. import ui
from ..chemistry import SKINS, darken, lighten
from ..config_store import (
    CONTROL_MODES,
    CUSTOM_DEFAULTS,
    CUSTOM_RANGES,
    DIFFICULTY_CHOICES,
    MODES,
    sanitize_custom,
)
from ..sprites import draw_molecule_head
from .base import Scene

INJECT_OPTIONS: tuple[str, ...] = (
    "none",
    "OH",
    "CH3",
    "C2H5",
    "C6H5",
    "NH2",
    "COOH",
    "NO2",
    "SO3H",
    "SH",
)

# 自定义难度面板：12 个旋钮按 2 列 × 6 行排列（前 6 个在左列）
CUSTOM_ORDER: tuple[str, ...] = (
    "player_speed",
    "opponent_interval",
    "opponent_count",
    "opponent_inertia",
    "opponent_ai",
    "blast_scale",
    "hazard_max",
    "hazard_initial",
    "pair_max",
    "pair_initial",
    "food_target",
    "strong_target",
)

CARD_COLS = 7

PRETTY_INJECT_LABELS: dict[str, str] = {
    "CH3": "CH₃",
    "C2H5": "C₂H₅",
    "NH2": "NH₂",
    "NO2": "NO₂",
    "SO3H": "SO₃H",
}


class SkinSelectScene(Scene):
    def __init__(self, app: object) -> None:
        super().__init__(app)  # type: ignore[arg-type]
        settings = app.settings  # type: ignore[attr-defined]
        self.width = int(settings["display"]["width"])
        self.height = int(settings["display"]["height"])
        self.min_len = int(settings["gameplay"]["min_initial_length"])
        self.max_len = int(settings["gameplay"]["max_initial_length"])
        self.groups = settings["groups"]

        self.selected = 0
        self.length = int(settings["gameplay"]["initial_length"])
        self.inject = "none"
        self.mode = "goal"
        self.difficulty = "normal"
        self.control_mode = "arrows"
        self.hover_card = -1
        self.custom = sanitize_custom(None)
        self.custom_open = False

        # 卡片位置：7 列 × 2 行
        self.card_w, self.card_h = 160, 128
        self.card_x0, self.card_y0 = 41, 92
        self.card_gap_x, self.card_gap_y = 13, 10

        self.inject_buttons: dict[str, ui.Button] = {}
        self.btn_minus = ui.Button(
            (204, 524, 56, 52), action=self._dec_length, text="−", size=26
        )
        self.btn_plus = ui.Button(
            (340, 524, 56, 52), action=self._inc_length, text="+", size=26
        )
        for index, option in enumerate(INJECT_OPTIONS):
            row, col = divmod(index, 5)
            rect = pygame.Rect(606 + col * 124, 506 + row * 52, 116, 44)
            self.inject_buttons[option] = ui.Button(
                rect,
                action=lambda opt=option: self._set_inject(opt),
                size=16,
                radius=10,
            )
        # 两行选择区：第一行 模式 + 难度，第二行 操作 + 难度说明
        self.mode_buttons: dict[str, ui.Button] = {}
        for key, x, w in (("goal", 130, 150), ("endless", 288, 150)):
            self.mode_buttons[key] = ui.Button(
                (x, 614, w, 38),
                action=lambda mode=key: self._set_mode(mode),
                size=17,
                radius=11,
            )
        self.difficulty_buttons: dict[str, ui.Button] = {}
        for key, x in (("easy", 572), ("normal", 690), ("hard", 808)):
            self.difficulty_buttons[key] = ui.Button(
                (x, 614, 110, 38),
                action=lambda level=key: self._set_difficulty(level),
                size=17,
                radius=11,
            )
        self.difficulty_buttons["custom"] = ui.Button(
            (926, 614, 110, 38),
            text_key="skin.diff_custom",
            action=self._open_custom,
            size=17,
            radius=11,
        )
        # 自定义难度弹窗：12 组 [−][数值][+]
        self.custom_panel_rect = pygame.Rect(130, 108, 1020, 544)
        self.custom_buttons: dict[str, tuple[ui.Button, ui.Button]] = {}
        for index, key in enumerate(CUSTOM_ORDER):
            col, row = divmod(index, 6)
            col_x = 152 + col * 504
            row_y = 200 + row * 62
            minus = ui.Button(
                (col_x + 260, row_y + 2, 46, 38),
                action=lambda k=key: self._adjust_custom(k, -1),
                text="−",
                size=22,
                radius=10,
            )
            plus = ui.Button(
                (col_x + 438, row_y + 2, 46, 38),
                action=lambda k=key: self._adjust_custom(k, 1),
                text="+",
                size=22,
                radius=10,
            )
            self.custom_buttons[key] = (minus, plus)
        self.btn_custom_reset = ui.Button(
            (self.width // 2 - 230, 580, 220, 46),
            text_key="custom.reset",
            action=self._reset_custom,
            size=19,
        )
        self.btn_custom_done = ui.Button(
            (self.width // 2 + 10, 580, 220, 46),
            text_key="custom.done",
            action=self._close_custom,
            primary=True,
            size=20,
        )
        self.control_buttons: dict[str, ui.Button] = {}
        control_specs = (("arrows", 140, 160), ("wasd", 308, 140), ("mouse", 456, 140))
        for key, x, w in control_specs:
            self.control_buttons[key] = ui.Button(
                (x, 658, w, 38),
                action=lambda mode=key: self._set_control(mode),
                size=17,
                radius=11,
            )
        self.btn_back = ui.Button(
            (40, 706, 220, 54), text_key="skin.back", action=self._back
        )
        self.btn_start = ui.Button(
            (1020, 706, 220, 54),
            text_key="skin.start",
            action=self._start,
            primary=True,
            size=24,
        )

    # ------------------------------------------------------------------ 进入与行为

    def on_enter(self, **kwargs: object) -> None:
        profile = self.app.profile  # type: ignore[attr-defined]
        skin_ids = [str(s["id"]) for s in SKINS]
        skin_id = profile.get("skin", skin_ids[0])
        self.selected = skin_ids.index(skin_id) if skin_id in skin_ids else 0
        try:
            length = int(profile.get("initial_length", self.length))
        except (TypeError, ValueError):
            length = self.length
        self.length = max(self.min_len, min(self.max_len, length))
        inject = profile.get("injected_group", "none")
        self.inject = inject if inject in INJECT_OPTIONS else "none"
        mode = profile.get("mode", "goal")
        self.mode = mode if mode in MODES else "goal"
        difficulty = profile.get("difficulty", "normal")
        self.difficulty = difficulty if difficulty in DIFFICULTY_CHOICES else "normal"
        control_mode = profile.get("control_mode", "arrows")
        self.control_mode = control_mode if control_mode in CONTROL_MODES else "arrows"
        self.custom = sanitize_custom(profile.get("custom"))
        self.custom_open = False
        self.hover_card = -1
        for button in self._all_buttons():
            button.hovered = False
        for button in self._custom_all_buttons():
            button.hovered = False

    def _custom_all_buttons(self) -> list[ui.Button]:
        buttons: list[ui.Button] = []
        for minus, plus in self.custom_buttons.values():
            buttons.extend((minus, plus))
        buttons.extend((self.btn_custom_reset, self.btn_custom_done))
        return buttons

    def _all_buttons(self) -> list[ui.Button]:
        return [
            self.btn_minus,
            self.btn_plus,
            self.btn_back,
            self.btn_start,
            *self.inject_buttons.values(),
            *self.mode_buttons.values(),
            *self.difficulty_buttons.values(),
            *self.control_buttons.values(),
        ]

    def _card_rect(self, index: int) -> pygame.Rect:
        row, col = divmod(index, CARD_COLS)
        x = self.card_x0 + col * (self.card_w + self.card_gap_x)
        y = self.card_y0 + row * (self.card_h + self.card_gap_y)
        return pygame.Rect(x, y, self.card_w, self.card_h)

    def _dec_length(self) -> None:
        self.length = max(self.min_len, self.length - 1)
        self.app.audio.play("click")  # type: ignore[attr-defined]

    def _inc_length(self) -> None:
        self.length = min(self.max_len, self.length + 1)
        self.app.audio.play("click")  # type: ignore[attr-defined]

    def _set_inject(self, option: str) -> None:
        self.inject = option
        self.app.audio.play("click")  # type: ignore[attr-defined]

    def _set_mode(self, mode: str) -> None:
        if mode != self.mode:
            self.mode = mode
            self.app.audio.play("click")  # type: ignore[attr-defined]

    def _set_difficulty(self, difficulty: str) -> None:
        if difficulty != self.difficulty:
            self.difficulty = difficulty
            self.app.audio.play("click")  # type: ignore[attr-defined]

    def _open_custom(self) -> None:
        self.difficulty = "custom"
        self.custom_open = True
        for button in self._custom_all_buttons():
            button.hovered = False
        self.app.audio.play("click")  # type: ignore[attr-defined]

    def _close_custom(self) -> None:
        self.custom_open = False
        self.app.audio.play("click")  # type: ignore[attr-defined]

    def _reset_custom(self) -> None:
        self.custom = sanitize_custom(None)
        self.app.audio.play("click")  # type: ignore[attr-defined]

    def _adjust_custom(self, key: str, delta: int) -> None:
        lo, hi, step = CUSTOM_RANGES[key]
        current = float(self.custom.get(key, CUSTOM_DEFAULTS[key]))
        value = max(float(lo), min(float(hi), current + delta * float(step)))
        updated = dict(self.custom)
        if isinstance(CUSTOM_DEFAULTS[key], int):
            updated[key] = int(round(value))
        else:
            updated[key] = float(value)
        self.custom = sanitize_custom(updated)
        self.app.audio.play("click")  # type: ignore[attr-defined]

    @staticmethod
    def _format_custom_value(key: str, value: Any) -> str:
        if key == "opponent_interval":
            return f"{float(value):.2f}"
        if key == "player_speed":
            return f"{float(value):.1f}"
        if key == "blast_scale":
            return f"×{float(value):.1f}"
        return str(int(value))

    def _set_control(self, control_mode: str) -> None:
        if control_mode != self.control_mode:
            self.control_mode = control_mode
            self.app.audio.play("click")  # type: ignore[attr-defined]

    def _back(self) -> None:
        self.app.audio.play("click")  # type: ignore[attr-defined]
        self.app.switch("menu")  # type: ignore[attr-defined]

    def _start(self) -> None:
        self.app.audio.play("click")  # type: ignore[attr-defined]
        profile = self.app.profile  # type: ignore[attr-defined]
        profile["skin"] = str(SKINS[self.selected]["id"])
        profile["initial_length"] = int(self.length)
        profile["injected_group"] = self.inject
        profile["mode"] = self.mode
        profile["difficulty"] = self.difficulty
        profile["control_mode"] = self.control_mode
        custom = sanitize_custom(self.custom)
        profile["custom"] = custom
        self.app.save_profile()  # type: ignore[attr-defined]
        self.app.start_game(  # type: ignore[attr-defined]
            initial_length=self.length,
            injected_group=self.inject,
            mode=self.mode,
            control_mode=self.control_mode,
            difficulty=self.difficulty,
            custom=dict(custom),
        )

    def _inject_label(self, option: str) -> str:
        tr = self.app.tr  # type: ignore[attr-defined]
        if option == "none":
            return tr.t("skin.inject_none")
        group_def = self.groups[option]
        bonus = int(group_def.get("score", 0))
        raw_label = str(group_def["label"])
        label = PRETTY_INJECT_LABELS.get(raw_label, raw_label)
        return f"{label} +{bonus}"

    # ------------------------------------------------------------------ 事件

    def handle_event(self, event: pygame.event.Event) -> None:
        if self.custom_open:
            if event.type == pygame.KEYDOWN and event.key in (
                pygame.K_ESCAPE,
                pygame.K_RETURN,
                pygame.K_KP_ENTER,
            ):
                self._close_custom()
                return
            for button in self._custom_all_buttons():
                if button.handle_event(event):
                    return
            return
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self._back()
                return
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self._start()
                return
        if event.type == pygame.MOUSEMOTION:
            self.hover_card = -1
            for index in range(len(SKINS)):
                if self._card_rect(index).collidepoint(event.pos):
                    self.hover_card = index
                    break
        for button in self._all_buttons():
            if button.handle_event(event):
                return
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for index in range(len(SKINS)):
                if self._card_rect(index).collidepoint(event.pos):
                    if self.selected != index:
                        self.selected = index
                        self.app.audio.play("click")  # type: ignore[attr-defined]
                    return

    # ------------------------------------------------------------------ 绘制

    def _draw_card(self, surface: pygame.Surface, index: int) -> None:
        skin = SKINS[index]
        color = skin["color"]
        rect = self._card_rect(index)
        selected = index == self.selected
        hovered = index == self.hover_card
        if selected:
            border = lighten(color, 0.2)
            bg = (20, 32, 50)
        elif hovered:
            border = lighten(color, 0.05)
            bg = (17, 28, 44)
        else:
            border = (70, 100, 140)
            bg = (14, 22, 36)
        ui.draw_panel(
            surface,
            rect,
            fill=bg,
            border=border,
            radius=14,
            alpha=228,
            border_width=3 if selected else 2,
        )
        # 分子模型蛇头预览
        head_center = (rect.x + 44, rect.y + 76)
        outline = lighten(color, 0.35) if selected else None
        fast = ui.fast_alpha_enabled() and not (surface.get_flags() & pygame.SRCALPHA)
        if fast:
            # 网页快贴：卡片内部是均色不透明底，蛇头（含选中光晕）预混成贴片整贴；
            # 贴片比卡片略宽，裁到卡片矩形内
            px = surface.get_at(head_center)
            old_clip = surface.get_clip()
            surface.set_clip(old_clip.clip(rect))
            draw_molecule_head(
                surface,
                head_center,
                52,
                str(skin["id"]),
                color,
                direction=(1, 0),
                outline=outline,
                time=0.0,
                bg=(px[0], px[1], px[2]),
                halo=(lighten(color, 0.2), 60, 40) if selected else None,
            )
            surface.set_clip(old_clip)
        else:
            if selected:
                glow = pygame.Surface((86, 86), pygame.SRCALPHA)
                pygame.draw.circle(glow, (*lighten(color, 0.2), 60), (43, 43), 40)
                surface.blit(glow, (head_center[0] - 43, head_center[1] - 43))
            draw_molecule_head(
                surface,
                head_center,
                52,
                str(skin["id"]),
                color,
                direction=(1, 0),
                outline=outline,
                time=0.0,
            )
        # 名称（卡片顶部居中，过长时自动缩小字号）
        tr = self.app.tr  # type: ignore[attr-defined]
        name = tr.t(f"skin.{skin['id']}.name")
        max_text_w = self.card_w - 32
        font_size = 15
        while (
            font_size > 11 and ui.get_font(font_size, True).size(name)[0] > max_text_w
        ):
            font_size -= 1
        ui.draw_text(
            surface,
            name,
            font_size,
            (240, 246, 252) if selected else (214, 226, 238),
            (rect.centerx, rect.y + 19),
            anchor="center",
            bold=True,
            shadow=False,
        )
        hex_code = "#{:02X}{:02X}{:02X}".format(*color)
        ui.draw_text(
            surface,
            hex_code,
            11,
            (150, 172, 196),
            (rect.x + 84, rect.y + 78),
            anchor="midleft",
            shadow=False,
        )
        if selected:
            pygame.draw.circle(
                surface, ui.TEXT_ACCENT, (rect.right - 14, rect.bottom - 14), 5
            )

    @staticmethod
    def _draw_option(
        surface: pygame.Surface,
        button: ui.Button,
        tr: object,
        label: str,
        selected: bool,
    ) -> None:
        if selected:
            ui.draw_panel(
                surface,
                button.rect,
                fill=(52, 86, 128),
                border=ui.TEXT_ACCENT,
                radius=button.radius,
                alpha=240,
                border_width=2,
            )
            ui.draw_text(
                surface,
                label,
                button.size,
                ui.TEXT_ACCENT,
                button.rect.center,
                anchor="center",
                bold=True,
                shadow=False,
            )
        else:
            button.draw(surface, tr, label=label)

    def render(self, surface: pygame.Surface) -> None:
        tr = self.app.tr  # type: ignore[attr-defined]
        ui.draw_text(
            surface,
            tr.t("skin.title"),
            36,
            (244, 248, 252),
            (self.width // 2, 34),
            anchor="center",
            bold=True,
        )
        ui.draw_text(
            surface,
            tr.t("skin.subtitle"),
            16,
            ui.TEXT_DIM,
            (self.width // 2, 72),
            anchor="center",
        )
        for index in range(len(SKINS)):
            self._draw_card(surface, index)

        # 当前皮肤的化学说明
        skin = SKINS[self.selected]
        color = skin["color"]
        desc_rect = pygame.Rect(40, 368, 1200, 78)
        ui.draw_panel(
            surface,
            desc_rect,
            fill=(14, 22, 36),
            border=darken(lighten(color, 0.15), 0.85),
            radius=14,
            alpha=222,
            border_width=2,
        )
        pygame.draw.circle(surface, color, (72, 407), 15)
        pygame.draw.circle(surface, (240, 246, 252), (72, 407), 15, 2)
        ui.draw_text(
            surface,
            tr.t(f"skin.{skin['id']}.name"),
            20,
            lighten(color, 0.25),
            (100, 391),
            anchor="midleft",
            bold=True,
        )
        ui.draw_text(
            surface,
            tr.t(f"skin.{skin['id']}.desc"),
            16,
            (226, 236, 246),
            (100, 424),
            anchor="midleft",
            shadow=False,
        )

        # 初始长度
        len_rect = pygame.Rect(40, 458, 520, 150)
        ui.draw_panel(surface, len_rect, radius=14, alpha=215)
        ui.draw_text(
            surface,
            tr.t("skin.length", value=self.length),
            20,
            ui.TEXT_LIGHT,
            (64, 476),
            anchor="topleft",
            bold=True,
        )
        self.btn_minus.draw(surface, tr)
        ui.draw_text(
            surface,
            str(self.length),
            34,
            ui.TEXT_ACCENT,
            (300, 550),
            anchor="center",
            bold=True,
        )
        self.btn_plus.draw(surface, tr)

        # 预注入基团（2 行 × 5 列）
        inj_rect = pygame.Rect(584, 458, 656, 150)
        ui.draw_panel(surface, inj_rect, radius=14, alpha=215)
        ui.draw_text(
            surface,
            tr.t("skin.inject"),
            17,
            ui.TEXT_LIGHT,
            (606, 474),
            anchor="topleft",
            bold=True,
        )
        for option, button in self.inject_buttons.items():
            selected = option == self.inject
            label = self._inject_label(option)
            self._draw_option(surface, button, tr, label, selected)

        # 模式 / 难度（第一行）与操作方式 / 难度说明（第二行）
        ui.draw_text(
            surface,
            tr.t("skin.mode_label"),
            18,
            ui.TEXT_LIGHT,
            (64, 633),
            anchor="midleft",
            bold=True,
        )
        for key, button in self.mode_buttons.items():
            label = tr.t(f"skin.mode_{key}")
            self._draw_option(surface, button, tr, label, key == self.mode)
        ui.draw_text(
            surface,
            tr.t("skin.difficulty_label"),
            18,
            ui.TEXT_LIGHT,
            (480, 633),
            anchor="midleft",
            bold=True,
        )
        for key, button in self.difficulty_buttons.items():
            label = tr.t(f"skin.diff_{key}")
            self._draw_option(surface, button, tr, label, key == self.difficulty)
        ui.draw_text(
            surface,
            tr.t("skin.control_label"),
            18,
            ui.TEXT_LIGHT,
            (64, 677),
            anchor="midleft",
            bold=True,
        )
        for key, button in self.control_buttons.items():
            label = tr.t(f"skin.control_{key}")
            self._draw_option(surface, button, tr, label, key == self.control_mode)
        ui.draw_text(
            surface,
            tr.t(f"skin.diff_desc_{self.difficulty}"),
            15,
            ui.TEXT_DIM,
            (624, 677),
            anchor="midleft",
            shadow=False,
        )

        # 底部按钮与提示
        self.btn_back.draw(surface, tr)
        self.btn_start.draw(surface, tr)
        ui.draw_text(
            surface,
            tr.t("skin.hint"),
            15,
            ui.TEXT_DIM,
            (self.width // 2, 733),
            anchor="center",
            shadow=False,
        )
        if self.custom_open:
            self._render_custom_modal(surface)

    def _render_custom_modal(self, surface: pygame.Surface) -> None:
        tr = self.app.tr  # type: ignore[attr-defined]
        ui.tint_rect(surface, (0, 0, self.width, self.height), (4, 8, 14), 168)
        panel = self.custom_panel_rect
        ui.draw_panel(
            surface,
            panel,
            fill=(12, 20, 34),
            border=(110, 170, 225),
            radius=18,
            alpha=246,
            border_width=2,
        )
        ui.draw_text(
            surface,
            tr.t("custom.title"),
            30,
            (244, 248, 252),
            (panel.centerx, panel.y + 34),
            anchor="center",
            bold=True,
        )
        ui.draw_text(
            surface,
            tr.t("custom.subtitle"),
            15,
            ui.TEXT_DIM,
            (panel.centerx, panel.y + 66),
            anchor="center",
            shadow=False,
        )
        for index, key in enumerate(CUSTOM_ORDER):
            col, row = divmod(index, 6)
            col_x = 152 + col * 504
            row_y = 200 + row * 62
            ui.draw_text(
                surface,
                tr.t(f"custom.{key}"),
                16,
                ui.TEXT_LIGHT,
                (col_x, row_y + 21),
                anchor="midleft",
                bold=True,
            )
            minus, plus = self.custom_buttons[key]
            minus.draw(surface, tr)
            plus.draw(surface, tr)
            value = self.custom.get(key, CUSTOM_DEFAULTS[key])
            ui.draw_text(
                surface,
                self._format_custom_value(key, value),
                18,
                ui.TEXT_ACCENT,
                (col_x + 372, row_y + 21),
                anchor="center",
                bold=True,
                shadow=False,
            )
        self.btn_custom_reset.draw(surface, tr)
        self.btn_custom_done.draw(surface, tr)
        ui.draw_text(
            surface,
            tr.t("custom.hint"),
            14,
            ui.TEXT_DIM,
            (panel.centerx, panel.bottom - 16),
            anchor="center",
            shadow=False,
        )
