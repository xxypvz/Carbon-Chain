"""结算场景：展示得分、最高分、最终长度与结束原因，可重开或返回菜单。"""

from __future__ import annotations

import math
from typing import Any

import pygame

from .. import chemistry as chem
from .. import ui
from .base import Scene


class ResultScene(Scene):
    def __init__(self, app: Any) -> None:
        super().__init__(app)
        display = app.settings["display"]
        self.width = int(display["width"])
        self.height = int(display["height"])
        self.summary: dict[str, Any] = {}
        self.time = 0.0
        cx = self.width // 2
        self.btn_restart = ui.Button(
            (cx - 210, 540, 200, 50),
            text_key="result.restart",
            action=self._restart,
            primary=True,
            size=20,
        )
        self.btn_menu = ui.Button(
            (cx + 10, 540, 200, 50),
            text_key="result.menu",
            action=self._menu,
            size=20,
        )

    def on_enter(self, summary: dict[str, Any] | None = None, **kwargs: Any) -> None:
        self.summary = dict(summary or {})
        self.time = 0.0
        for button in (self.btn_restart, self.btn_menu):
            button.hovered = False

    def _restart(self) -> None:
        self.app.audio.play("click")
        self.app.start_game()

    def _menu(self) -> None:
        self.app.audio.play("click")
        self.app.switch("menu")

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_r:
                self._restart()
                return
            if event.key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_KP_ENTER):
                self._menu()
                return
        for button in (self.btn_restart, self.btn_menu):
            if button.handle_event(event):
                return

    def update(self, dt: float) -> None:
        self.time += dt

    def render(self, surface: pygame.Surface) -> None:
        tr = self.app.tr
        summary = self.summary
        cx = self.width // 2
        won = bool(summary.get("won"))
        dim = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        dim.fill((4, 8, 14, 120))
        surface.blit(dim, (0, 0))

        panel = pygame.Rect(cx - 280, 150, 560, 470)
        border = (255, 214, 96) if won else (110, 170, 225)
        ui.draw_panel(
            surface,
            panel,
            fill=(12, 20, 34),
            border=border,
            radius=22,
            alpha=242,
            border_width=2,
        )
        ui.draw_text(
            surface,
            tr.t("result.title"),
            38,
            (244, 248, 252),
            (cx, 196),
            anchor="center",
            bold=True,
        )

        # 达标 / 未达标徽章
        badge_key = "result.badge_win" if won else "result.badge_lose"
        badge_color = (255, 214, 96) if won else (165, 195, 225)
        font = ui.get_font(20, True)
        badge_w = font.size(tr.t(badge_key))[0] + 46
        badge_rect = pygame.Rect(cx - badge_w // 2, 232, badge_w, 38)
        ui.draw_panel(
            surface,
            badge_rect,
            fill=(44, 36, 16) if won else (24, 34, 52),
            border=badge_color,
            radius=19,
            alpha=238,
            border_width=2,
        )
        ui.draw_text(
            surface,
            tr.t(badge_key),
            20,
            badge_color,
            badge_rect.center,
            anchor="center",
            bold=True,
            shadow=False,
        )

        # 得分
        score = int(summary.get("score", 0))
        ui.draw_text(
            surface, tr.t("result.score"), 18, ui.TEXT_DIM, (cx, 300), anchor="center"
        )
        score_rect = ui.draw_text(
            surface,
            str(score),
            64,
            ui.TEXT_ACCENT,
            (cx, 350),
            anchor="center",
            bold=True,
        )
        if summary.get("new_record"):
            pulse = 0.5 + 0.5 * math.sin(self.time * 6.0)
            record_color = chem.lerp_color((255, 214, 96), (255, 250, 220), pulse)
            ui.draw_text(
                surface,
                tr.t("result.new_record"),
                22,
                record_color,
                (score_rect.right + 18, 340),
                anchor="midleft",
                bold=True,
            )

        # 最高分 / 最终长度
        best = int(summary.get("best", 0))
        length = int(summary.get("length", 0))
        ui.draw_text(
            surface,
            f"{tr.t('result.best')}  {best}",
            21,
            ui.TEXT_LIGHT,
            (cx, 420),
            anchor="center",
            bold=True,
        )
        ui.draw_text(
            surface,
            f"{tr.t('result.length')}  {length}",
            21,
            ui.TEXT_LIGHT,
            (cx, 452),
            anchor="center",
            bold=True,
        )

        # 结束原因
        reason = summary.get("reason")
        reason_text = tr.t(f"reason.{reason}") if reason else tr.t("result.reason_none")
        ui.draw_text(
            surface,
            tr.t("result.reason", reason=reason_text),
            18,
            (206, 220, 236),
            (cx, 492),
            anchor="center",
        )

        self.btn_restart.draw(surface, tr)
        self.btn_menu.draw(surface, tr)
