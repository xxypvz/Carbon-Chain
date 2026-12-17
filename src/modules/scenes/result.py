"""结算场景：展示得分、最高分、最终长度与结束原因，可重开或返回菜单。"""

from __future__ import annotations

import math
from typing import Any

import pygame

from .. import achievements, ui
from .. import chemistry as chem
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
        if self.summary.get("online") or self.summary.get("mode") == "online":
            self.app.switch("online")
            return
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
        online = bool(summary.get("online")) or mode == "online"
        endless = mode == "endless"
        won = bool(summary.get("won"))
        if online:
            outcome = str(summary.get("outcome", "lose"))
            if outcome == "win":
                badge_key = "result.badge_online_win"
                badge_color: tuple[int, int, int] = (255, 214, 96)
                badge_fill = (44, 36, 16)
                border = (255, 214, 96)
            elif outcome == "draw":
                badge_key = "result.badge_online_draw"
                badge_color = (150, 205, 255)
                badge_fill = (18, 30, 52)
                border = (130, 180, 245)
            else:
                badge_key = "result.badge_online_lose"
                badge_color = (165, 195, 225)
                badge_fill = (24, 34, 52)
                border = (110, 170, 225)
        elif endless:
            badge_key = "result.badge_endless"
            badge_color = (150, 205, 255)
            badge_fill = (18, 30, 52)
            border = (130, 180, 245)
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
        ui.tint_rect(surface, (0, 0, self.width, self.height), (4, 8, 14), 120)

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
        if online:
            self._render_online_body(surface, cx)
            self.btn_restart.draw(surface, tr, label=tr.t("result.online_lobby"))
            self.btn_menu.draw(surface, tr)
            return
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

        # 职阶晋升与新解锁成就（按面板剩余高度截断并折叠为 +N …）
        certs = [int(r) for r in (summary.get("certs") or []) if int(r) > 0]
        unlocked_ids = list(summary.get("achievements") or [])
        cursor = info_y + 28
        limit = panel.bottom - 16
        if certs:
            for rank_no in certs[:2]:
                if cursor > limit:
                    break
                rank_def = achievements.RANK_BY_INDEX.get(rank_no)
                cert_col = rank_def.color if rank_def else (255, 220, 130)
                ui.draw_text(
                    surface,
                    tr.t("result.cert", rank=tr.t(f"rank.{rank_no}")),
                    17,
                    cert_col,
                    (cx, cursor),
                    anchor="center",
                    bold=True,
                    shadow=False,
                )
                cursor += 23
            if len(certs) > 2 and cursor <= limit:
                ui.draw_text(
                    surface,
                    f"+{len(certs) - 2} …",
                    14,
                    (206, 220, 236),
                    (cx, cursor),
                    anchor="center",
                    shadow=False,
                )
                cursor += 20
            cursor += 6
        if unlocked_ids:
            ach_y = cursor + 10
            ui.draw_text(
                surface,
                tr.t("result.achievements"),
                16,
                ui.TEXT_ACCENT,
                (cx, ach_y),
                anchor="center",
                bold=True,
            )
            row_y = ach_y + 24
            max_rows = max(1, (max(0, limit - row_y)) // 22 + 1)
            if len(unlocked_ids) <= max_rows:
                shown = unlocked_ids
                overflow = 0
            else:
                shown = unlocked_ids[: max(0, max_rows - 1)]
                overflow = len(unlocked_ids) - len(shown)
            for idx, aid in enumerate(shown):
                ui.draw_text(
                    surface,
                    f"+ {achievements.medal_name(tr, aid)}",
                    16,
                    (255, 232, 150),
                    (cx, row_y + idx * 22),
                    anchor="center",
                    shadow=False,
                )
            if overflow:
                ui.draw_text(
                    surface,
                    f"+{overflow} …",
                    14,
                    (206, 220, 236),
                    (cx, row_y + len(shown) * 22),
                    anchor="center",
                    shadow=False,
                )

        self.btn_restart.draw(surface, tr)
        self.btn_menu.draw(surface, tr)

    def _render_online_body(self, surface: pygame.Surface, cx: int) -> None:
        """联机结算主体：双方角色、分数与胜负说明，不显示最高分与成就。"""
        tr = self.app.tr
        summary = self.summary
        role = str(summary.get("role", "host"))
        role_text = tr.t("online.role_host" if role == "host" else "online.role_guest")
        rival_role_text = tr.t(
            "online.role_guest" if role == "host" else "online.role_host"
        )
        room = str(summary.get("room", "") or "")
        sub = tr.t("result.mode_online")
        if room:
            sub = f"{sub} · {tr.t('hud.online_room', room=room)}"
        ui.draw_text(surface, sub, 18, ui.TEXT_DIM, (cx, 264), anchor="center")

        left_x, right_x = cx - 132, cx + 132
        pygame.draw.rect(surface, (52, 76, 108), (cx - 1, 294, 2, 112))
        you_col: tuple[int, int, int] = (
            (140, 232, 170) if role == "host" else (255, 196, 120)
        )
        ui.draw_text(
            surface,
            tr.t("result.online_you", role=role_text),
            18,
            you_col,
            (left_x, 302),
            anchor="center",
            bold=True,
        )
        ui.draw_text(
            surface,
            tr.t(
                "result.online_score_line",
                score=int(summary.get("score", 0)),
                length=int(summary.get("length", 0)),
            ),
            23,
            ui.TEXT_ACCENT,
            (left_x, 340),
            anchor="center",
            bold=True,
        )
        ui.draw_text(
            surface,
            tr.t("result.online_rival", role=rival_role_text),
            18,
            (240, 168, 130),
            (right_x, 302),
            anchor="center",
            bold=True,
        )
        ui.draw_text(
            surface,
            tr.t(
                "result.online_score_line",
                score=int(summary.get("rival_score", 0)),
                length=int(summary.get("rival_length", 0)),
            ),
            23,
            ui.TEXT_LIGHT,
            (right_x, 340),
            anchor="center",
            bold=True,
        )
        outcome = str(summary.get("outcome", "lose"))
        if outcome == "win":
            line_col: tuple[int, int, int] = (255, 226, 140)
        elif outcome == "draw":
            line_col = (150, 205, 255)
        else:
            line_col = (190, 205, 224)
        ui.draw_text(
            surface,
            tr.t(f"result.online_{outcome}_line"),
            22,
            line_col,
            (cx, 432),
            anchor="center",
            bold=True,
        )
        reason = summary.get("reason")
        if reason:
            ui.draw_text(
                surface,
                tr.t("result.reason", reason=tr.t(f"reason.{reason}")),
                17,
                (206, 220, 236),
                (cx, 470),
                anchor="center",
            )
        ui.draw_text(
            surface,
            tr.t("result.online_no_record"),
            15,
            ui.TEXT_DIM,
            (cx, 512),
            anchor="center",
            shadow=False,
        )
