"""实验室手册场景：成就列表与方程式图鉴两个页签。"""

from __future__ import annotations

from typing import Any

import pygame

from .. import achievements, badges, ui
from .base import Scene

TABS = ("achievements", "equations")
CATEGORY_COLORS: dict[str, tuple[int, int, int]] = {
    "run": (255, 214, 96),
    "source": (140, 220, 250),
    "event": (200, 160, 255),
    "cumulative": (150, 240, 180),
}


def _fit_text(text: str, size: int, max_w: int, bold: bool = False) -> str:
    """若文字超宽则截断并追加省略号。"""
    if ui.text_width(text, size, bold) <= max_w:
        return text
    trimmed = text
    while trimmed and ui.text_width(trimmed + "…", size, bold) > max_w:
        trimmed = trimmed[:-1]
    return trimmed + "…"


class LabManualScene(Scene):
    def __init__(self, app: Any) -> None:
        super().__init__(app)
        display = app.settings["display"]
        self.width = int(display["width"])
        self.height = int(display["height"])
        self.tab = "achievements"
        self.time = 0.0
        cx = self.width // 2
        self.panel = pygame.Rect(cx - 570, 28, 1140, 744)
        self.tab_buttons = {
            "achievements": ui.Button(
                (cx - 236, 102, 226, 44),
                text_key="lab.tab_achievements",
                action=lambda: self._set_tab("achievements"),
                size=20,
            ),
            "equations": ui.Button(
                (cx + 10, 102, 226, 44),
                text_key="lab.tab_equations",
                action=lambda: self._set_tab("equations"),
                size=20,
            ),
        }
        self.back_button = ui.Button(
            (cx - 100, 728, 200, 36),
            text_key="lab.back",
            action=self._back,
            size=18,
        )

    def on_enter(self, tab: str | None = None, **kwargs: Any) -> None:
        self.tab = tab if tab in TABS else "achievements"
        self.time = 0.0
        for button in [*self.tab_buttons.values(), self.back_button]:
            button.hovered = False

    # ------------------------------------------------------------------ 行为

    def _set_tab(self, tab: str) -> None:
        if tab == self.tab:
            return
        self.tab = tab
        self.app.audio.play("click")

    def _back(self) -> None:
        self.app.audio.play("click")
        self.app.switch("menu")

    def update(self, dt: float) -> None:
        self.time += dt

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_TAB or event.key in (
                pygame.K_RIGHT,
                pygame.K_d,
            ):
                self._set_tab(TABS[(TABS.index(self.tab) + 1) % len(TABS)])
                return
            if event.key in (pygame.K_LEFT, pygame.K_a):
                self._set_tab(TABS[(TABS.index(self.tab) - 1) % len(TABS)])
                return
            if event.key in (pygame.K_ESCAPE, pygame.K_BACKSPACE):
                self._back()
                return
        for button in self.tab_buttons.values():
            if button.handle_event(event):
                return
        if self.back_button.handle_event(event):
            return

    # ------------------------------------------------------------------ 成就页

    def _render_achievements(
        self, surface: pygame.Surface, top: int, bottom: int
    ) -> None:
        tr = self.app.tr
        state = self.app.achievement_state
        unlocked = state.get("unlocked", {})
        defs = achievements.DEFINITIONS
        cols = 3
        rows = (len(defs) + cols - 1) // cols
        gap_x, gap_y = 10, 6
        left = self.panel.x + 22
        total_w = self.panel.w - 44
        card_w = (total_w - gap_x * (cols - 1)) // cols
        card_h = max(40, (bottom - top - gap_y * (rows - 1)) // rows)
        for index, definition in enumerate(defs):
            col = index % cols
            row = index // cols
            rect = pygame.Rect(
                left + col * (card_w + gap_x),
                top + row * (card_h + gap_y),
                card_w,
                card_h,
            )
            done = definition.id in unlocked
            cat_color = CATEGORY_COLORS.get(definition.category, (150, 190, 230))
            if done:
                fill = (20, 34, 54)
                border = cat_color
                title_col = (246, 250, 255)
                desc_col = (196, 212, 230)
            else:
                fill = (14, 21, 33)
                border = (54, 70, 92)
                title_col = (158, 176, 198)
                desc_col = (118, 134, 154)
            ui.draw_panel(
                surface,
                rect,
                fill=fill,
                border=border,
                radius=10,
                alpha=236 if done else 205,
                border_width=2 if done else 1,
            )
            badges.draw_badge(
                surface,
                (rect.x + 25, rect.centery),
                15,
                definition.id,
                unlocked=done,
            )
            if done:
                status = tr.t("lab.unlocked")
                status_col = (150, 240, 180)
            elif definition.scope == "cumulative":
                value = achievements.progress_value(state, definition, None)
                status = tr.t("lab.progress", value=value, target=definition.target)
                status_col = (160, 180, 204)
            else:
                status = tr.t("lab.locked")
                status_col = (110, 126, 148)
            status_w = ui.text_width(status, 11)
            title = _fit_text(
                tr.t(f"ach.{definition.id}.title"),
                15,
                max(60, card_w - 50 - status_w - 12),
                True,
            )
            ui.draw_text(
                surface,
                title,
                15,
                title_col,
                (rect.x + 48, rect.y + 8),
                anchor="topleft",
                bold=True,
                shadow=False,
            )
            cat_text = tr.t(f"lab.cat_{definition.category}")
            cat_x = rect.x + 48 + ui.text_width(title, 15, True) + 8
            if cat_x + ui.text_width(cat_text, 11) <= rect.right - 10 - status_w - 8:
                ui.draw_text(
                    surface,
                    cat_text,
                    11,
                    cat_color if done else (110, 126, 148),
                    (cat_x, rect.y + 11),
                    anchor="topleft",
                    shadow=False,
                )
            ui.draw_text(
                surface,
                status,
                11,
                status_col,
                (rect.right - 10, rect.y + 10),
                anchor="topright",
                shadow=False,
            )
            desc = _fit_text(tr.t(f"ach.{definition.id}.desc"), 12, card_w - 58)
            ui.draw_text(
                surface,
                desc,
                12,
                desc_col,
                (rect.x + 48, rect.y + card_h - 8),
                anchor="bottomleft",
                shadow=False,
            )

    # ------------------------------------------------------------------ 方程式页

    def _render_equations(self, surface: pygame.Surface, top: int, bottom: int) -> None:
        tr = self.app.tr
        settings = self.app.settings
        state = self.app.achievement_state
        codex = state.get("codex", {})
        equations = settings.get("equations", [])
        asm = settings.get("assembly", {})
        default_credits = asm.get(
            "equation_credits", {"basic": 1, "advanced": 2, "precise": 3}
        )
        cols = 2
        rows = max(1, (len(equations) + cols - 1) // cols)
        gap_x, gap_y = 14, 6
        left = self.panel.x + 22
        total_w = self.panel.w - 44
        card_w = (total_w - gap_x * (cols - 1)) // cols
        card_h = max(52, (bottom - top - gap_y * (rows - 1)) // rows)
        quality_colors: dict[str, tuple[int, int, int]] = {
            "basic": (140, 210, 250),
            "advanced": (255, 196, 110),
            "precise": (226, 150, 255),
        }
        for index, eq in enumerate(equations):
            col = index % cols
            row = index // cols
            rect = pygame.Rect(
                left + col * (card_w + gap_x),
                top + row * (card_h + gap_y),
                card_w,
                card_h,
            )
            eq_id = str(eq.get("id", ""))
            quality = str(eq.get("quality", "basic"))
            count = int(codex.get(eq_id, 0) or 0)
            found = count > 0
            q_color = quality_colors.get(quality, (150, 190, 230))
            fill = (20, 34, 54) if found else (13, 20, 32)
            border = q_color if found else (54, 70, 92)
            ui.draw_panel(
                surface,
                rect,
                fill=fill,
                border=border,
                radius=12,
                alpha=236 if found else 200,
                border_width=2 if found else 1,
            )
            text = str(eq.get("text", ""))
            text_col = (246, 250, 255) if found else (164, 180, 200)
            ui.draw_text(
                surface,
                _fit_text(text, 19, card_w - 130, True),
                19,
                text_col,
                (rect.x + 14, rect.y + 12),
                anchor="topleft",
                bold=True,
                shadow=False,
            )
            # 品质徽章
            badge_label = tr.t(f"eq_quality.{quality}")
            bw = ui.text_width(badge_label, 12, True) + 16
            badge = pygame.Rect(rect.right - bw - 10, rect.y + 10, bw, 22)
            ui.draw_panel(
                surface,
                badge,
                fill=(14, 22, 36),
                border=q_color,
                radius=11,
                alpha=232,
                border_width=1,
            )
            ui.draw_text(
                surface,
                badge_label,
                12,
                q_color,
                badge.center,
                anchor="center",
                bold=True,
                shadow=False,
            )
            score = int(eq.get("score", 0))
            credits = eq.get("credits")
            if credits is None:
                credits = default_credits.get(quality, 1)
            meta = (
                f"{tr.t('lab.eq_score', score=score)} · "
                f"{tr.t('lab.eq_credit', credits=int(credits))}"
            )
            ui.draw_text(
                surface,
                meta,
                13,
                (190, 210, 232) if found else (120, 136, 156),
                (rect.x + 14, rect.bottom - 10),
                anchor="bottomleft",
                shadow=False,
            )
            if found:
                state_text = tr.t("lab.codex_times", count=count)
                state_col = (150, 240, 180)
            else:
                state_text = tr.t("lab.undiscovered")
                state_col = (120, 136, 156)
            ui.draw_text(
                surface,
                state_text,
                12,
                state_col,
                (rect.right - 12, rect.bottom - 11),
                anchor="bottomright",
                shadow=False,
            )

    # ------------------------------------------------------------------ 渲染

    def render(self, surface: pygame.Surface) -> None:
        tr = self.app.tr
        state = self.app.achievement_state
        unlocked = state.get("unlocked", {})
        counters = state.get("counters", {})
        codex = state.get("codex", {})
        equations = self.app.settings.get("equations", [])
        found = sum(1 for eq in equations if int(codex.get(str(eq.get("id")), 0)) > 0)

        dim = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        dim.fill((4, 8, 14, 120))
        surface.blit(dim, (0, 0))
        ui.draw_panel(
            surface,
            self.panel,
            fill=(10, 18, 32),
            border=(110, 170, 225),
            radius=24,
            alpha=232,
            border_width=2,
        )
        cx = self.width // 2
        ui.draw_text(
            surface,
            tr.t("lab.title"),
            36,
            (244, 248, 252),
            (cx, 64),
            anchor="center",
            bold=True,
        )
        # 概览信息
        credits_text = tr.t(
            "lab.credits", credits=int(counters.get("total_credits", 0))
        )
        ui.draw_text(
            surface,
            credits_text,
            15,
            ui.TEXT_ACCENT,
            (self.panel.left + 26, 66),
            anchor="midleft",
            bold=True,
        )
        if self.tab == "achievements":
            info = tr.t(
                "lab.ach_count",
                unlocked=len(unlocked),
                total=len(achievements.DEFINITIONS),
            )
        else:
            info = tr.t("lab.eq_count", found=found, total=len(equations))
        ui.draw_text(
            surface,
            info,
            15,
            (190, 210, 232),
            (self.panel.right - 26, 66),
            anchor="midright",
            bold=True,
        )
        for name, button in self.tab_buttons.items():
            button.draw(surface, tr, highlight=(self.tab == name))
        # 内容区
        content_top = 162
        content_bottom = self.back_button.rect.top - 14
        if self.tab == "achievements":
            self._render_achievements(surface, content_top, content_bottom)
        else:
            self._render_equations(surface, content_top, content_bottom)
        self.back_button.draw(surface, tr)
        ui.draw_text(
            surface,
            tr.t("lab.hint"),
            13,
            (150, 172, 196),
            (cx, 788),
            anchor="center",
            shadow=False,
        )
