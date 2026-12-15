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
            (cx - 210, 674, 200, 46),
            text_key="result.restart",
            action=self._restart,
            primary=True,
            size=20,
        )
        self.btn_menu = ui.Button(
            (cx + 10, 674, 200, 46),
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
        mode = str(summary.get("mode", "goal"))
        endless = mode == "endless"
        won = bool(summary.get("won"))
        if endless:
            badge_key = "result.badge_endless"
            badge_color: tuple[int, int, int] = (150, 205, 255)
            badge_fill: tuple[int, int, int] = (18, 30, 52)
            border: tuple[int, int, int] = (130, 180, 245)
        elif won:
            badge_key = "result.badge_win"
            badge_color = (255, 214, 96)
            badge_fill = (44, 36, 16)
            border = (255, 214, 96)
        else:
            badge_key = "result.badge_lose"
            badge_color = (165, 195, 225)
            badge_fill = (24, 34, 52)
            border = (110, 170, 225)
        dim = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        dim.fill((4, 8, 14, 120))
        surface.blit(dim, (0, 0))

        panel = pygame.Rect(cx - 280, 130, 560, 526)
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
            (cx, 174),
            anchor="center",
            bold=True,
        )

        # 结算徽章：无尽挑战 / 已达标 / 再接再厉
        font = ui.get_font(20, True)
        badge_w = font.size(tr.t(badge_key))[0] + 46
        badge_rect = pygame.Rect(cx - badge_w // 2, 208, badge_w, 36)
        ui.draw_panel(
            surface,
            badge_rect,
            fill=badge_fill,
            border=badge_color,
            radius=18,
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
            surface, tr.t("result.score"), 18, ui.TEXT_DIM, (cx, 268), anchor="center"
        )
        score_rect = ui.draw_text(
            surface,
            str(score),
            60,
            ui.TEXT_ACCENT,
            (cx, 314),
            anchor="center",
            bold=True,
        )
        if summary.get("new_record"):
            pulse = 0.5 + 0.5 * math.sin(self.time * 6.0)
            record_color = chem.lerp_color((255, 214, 96), (255, 250, 220), pulse)
            ui.draw_text(
                surface,
                tr.t("result.new_record"),
                21,
                record_color,
                (score_rect.right + 16, 306),
                anchor="midleft",
                bold=True,
            )

        # 最高分 / 最终长度 / 最终等阶 / 学分
        best = int(summary.get("best", 0))
        length = int(summary.get("length", 0))
        level = int(summary.get("level", 0))
        credits = int(summary.get("credits", 0))
        info_y = 374
        rows: list[str] = [
            f"{tr.t('result.best')}  {best}",
            f"{tr.t('result.length')}  {length}",
        ]
        if level > 0:
            level_title = tr.t(f"level.lv{min(5, level)}")
            rows.append(f"{tr.t('result.level')}  Lv.{level} {level_title}")
        if "credits" in summary:
            rows.append(f"{tr.t('result.credits')}  {credits}")
        for row in rows:
            ui.draw_text(
                surface,
                row,
                20,
                ui.TEXT_LIGHT,
                (cx, info_y),
                anchor="center",
                bold=True,
            )
            info_y += 28

        # 结束原因
        reason = summary.get("reason")
        if reason:
            reason_text = tr.t(f"reason.{reason}")
        elif won and not endless:
            reason_text = tr.t("result.reason_goal")
        else:
            reason_text = tr.t("result.reason_none")
        ui.draw_text(
            surface,
            tr.t("result.reason", reason=reason_text),
            17,
            (206, 220, 236),
            (cx, info_y + 6),
            anchor="center",
        )

        # 新解锁成就
        unlocked_ids = list(summary.get("achievements") or [])
        if unlocked_ids:
            ach_y = info_y + 38
            ui.draw_text(
                surface,
                tr.t("result.achievements"),
                16,
                ui.TEXT_ACCENT,
                (cx, ach_y),
                anchor="center",
                bold=True,
            )
            shown = unlocked_ids[:3]
            for idx, aid in enumerate(shown):
                ui.draw_text(
                    surface,
                    f"+ {tr.t(f'ach.{aid}.title')}",
                    16,
                    (255, 232, 150),
                    (cx, ach_y + 24 + idx * 22),
                    anchor="center",
                    shadow=False,
                )
            if len(unlocked_ids) > len(shown):
                ui.draw_text(
                    surface,
                    f"+{len(unlocked_ids) - len(shown)} …",
                    14,
                    (206, 220, 236),
                    (cx, ach_y + 24 + len(shown) * 22),
                    anchor="center",
                    shadow=False,
                )

        self.btn_restart.draw(surface, tr)
        self.btn_menu.draw(surface, tr)
