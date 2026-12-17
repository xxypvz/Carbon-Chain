"""实验室手册场景：成就、方程式图鉴、证书、化学史、化学家与元素周期表六个页签。"""

from __future__ import annotations

import math
from typing import Any

import pygame

from .. import achievements, badges, science, ui
from .base import Scene

TABS = ("achievements", "equations", "certs", "history", "chemists", "elements")


def _fit_text(text: str, size: int, max_w: int, bold: bool = False) -> str:
    """若文字超宽则截断并追加省略号。"""
    if ui.text_width(text, size, bold) <= max_w:
        return text
    trimmed = text
    while trimmed and ui.text_width(trimmed + "…", size, bold) > max_w:
        trimmed = trimmed[:-1]
    return trimmed + "…"


def _wrap_text(
    text: str, size: int, max_w: int, bold: bool = False, max_lines: int = 2
) -> list[str]:
    """按像素宽度折行：ASCII 文本优先按空格断词，超出 max_lines 时末行加省略号。"""
    word_wrap = text.isascii()
    lines: list[str] = []
    current = ""
    index = 0
    n = len(text)
    truncated = False
    while index < n:
        ch = text[index]
        candidate = current + ch
        if current and ui.text_width(candidate, size, bold) > max_w:
            if len(lines) >= max_lines - 1:
                truncated = True
                break
            cut = current.rfind(" ") if word_wrap else -1
            if cut > 0:
                lines.append(current[:cut].rstrip())
                current = current[cut + 1 :] + ch
            else:
                lines.append(current)
                current = ch
        else:
            current = candidate
        index += 1
    if not truncated:
        if current:
            lines.append(current)
        return lines
    remaining = current + text[index:]
    while remaining and ui.text_width(remaining + "…", size, bold) > max_w:
        remaining = remaining[:-1]
    lines.append(remaining + "…")
    return lines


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
        self.tab_buttons: dict[str, ui.Button] = {}
        btn_w, btn_h, btn_gap = 174, 42, 8
        x0 = cx - (btn_w * len(TABS) + btn_gap * (len(TABS) - 1)) // 2
        for i, tab in enumerate(TABS):
            self.tab_buttons[tab] = ui.Button(
                (x0 + i * (btn_w + btn_gap), 102, btn_w, btn_h),
                text_key=f"lab.tab_{tab}",
                action=lambda t=tab: self._set_tab(t),
                size=17,
            )
        self.back_button = ui.Button(
            (cx - 100, 728, 200, 36),
            text_key="lab.back",
            action=self._back,
            size=18,
        )
        self.medal_cards: dict[str, pygame.Rect] = {}
        self.hover_element_z: int | None = None
        self.pinned_element_z: int | None = None
        self.element_cell_rects: dict[int, pygame.Rect] = {}
        self._portrait_cache: dict[str, pygame.Surface | None] = {}

    def on_enter(self, tab: str | None = None, **kwargs: Any) -> None:
        self.tab = tab if tab in TABS else "achievements"
        self.time = 0.0
        self.hover_element_z = None
        self.pinned_element_z = None
        self.element_cell_rects = {}
        for button in [*self.tab_buttons.values(), self.back_button]:
            button.hovered = False

    # ------------------------------------------------------------------ 行为

    def _set_tab(self, tab: str) -> None:
        if tab == self.tab:
            return
        self.tab = tab
        self.hover_element_z = None
        self.app.audio.play("click")

    def _back(self) -> None:
        self.app.audio.play("click")
        self.app.switch("menu")

    def update(self, dt: float) -> None:
        self.time += dt

    def _element_at(self, pos: tuple[int, int]) -> int | None:
        for z, rect in self.element_cell_rects.items():
            if rect.collidepoint(pos):
                return z
        return None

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
        if event.type == pygame.MOUSEMOTION and self.tab == "elements":
            self.hover_element_z = self._element_at(event.pos)
        for button in self.tab_buttons.values():
            if button.handle_event(event):
                return
        if self.back_button.handle_event(event):
            return
        if (
            event.type == pygame.MOUSEBUTTONDOWN
            and event.button == 1
            and self.tab == "elements"
        ):
            z = self._element_at(event.pos)
            if z is not None:
                self.pinned_element_z = None if self.pinned_element_z == z else z
                self.hover_element_z = z
                self.app.audio.play("click")

    # ------------------------------------------------------------------ 成就页

    def _render_achievements(
        self, surface: pygame.Surface, top: int, bottom: int
    ) -> None:
        """8 个勋章种类的名牌（2×4）：展示等级徽章、种类名、当前等级与全部阶条件。"""
        tr = self.app.tr
        state = self.app.achievement_state
        unlocked = state.get("unlocked", {})
        families = achievements.FAMILIES
        cols = 2
        rows = (len(families) + cols - 1) // cols
        gap_x, gap_y = 14, 10
        left = self.panel.x + 22
        total_w = self.panel.w - 44
        card_w = (total_w - gap_x * (cols - 1)) // cols
        card_h = max(96, (bottom - top - gap_y * (rows - 1)) // rows)
        self.medal_cards = {}
        for index, family in enumerate(families):
            col = index % cols
            row = index // cols
            rect = pygame.Rect(
                left + col * (card_w + gap_x),
                top + row * (card_h + gap_y),
                card_w,
                card_h,
            )
            self.medal_cards[family.id] = rect
            level = achievements.medal_level(state, family.id)
            tier_col = achievements.tier_color(level) if level > 0 else (110, 126, 148)
            if level > 0:
                fill = (20, 34, 54)
                border = tier_col
                title_col = (246, 250, 255)
                count_col = tier_col
            else:
                fill = (14, 21, 33)
                border = (54, 70, 92)
                title_col = (158, 176, 198)
                count_col = (104, 120, 142)
            ui.draw_panel(
                surface,
                rect,
                fill=fill,
                border=border,
                radius=12,
                alpha=236 if level > 0 else 205,
                border_width=2 if level > 0 else 1,
            )
            # 左侧：当前等级徽章 + 等级标签
            badge_id = family.levels[level - 1] if level > 0 else family.levels[0]
            badge_cx = rect.x + 50
            badges.draw_badge(
                surface,
                (badge_cx, rect.y + 44),
                27,
                badge_id,
                unlocked=level > 0,
            )
            if level > 0:
                tier_label = tr.t(f"lab.tier_{level}")
                tier_label_col = tier_col
            else:
                tier_label = tr.t("lab.locked")
                tier_label_col = (110, 126, 148)
            ui.draw_text(
                surface,
                tier_label,
                12,
                tier_label_col,
                (badge_cx, rect.y + 85),
                anchor="center",
                bold=level > 0,
                shadow=False,
            )
            # 右侧：种类名 + 等级计数 + 分隔线 + 各阶条件
            text_x = rect.x + 96
            fam_title = _fit_text(
                tr.t(f"ach.family.{family.id}"),
                19,
                card_w - 96 - 66,
                True,
            )
            ui.draw_text(
                surface,
                fam_title,
                19,
                title_col if level > 0 else (176, 192, 214),
                (text_x, rect.y + 12),
                anchor="topleft",
                bold=True,
                shadow=False,
            )
            ui.draw_text(
                surface,
                f"{level}/{len(family.levels)}",
                13,
                count_col,
                (rect.right - 14, rect.y + 21),
                anchor="midright",
                bold=level > 0,
                shadow=False,
            )
            pygame.draw.line(
                surface,
                (46, 66, 98) if level > 0 else (40, 54, 74),
                (text_x, rect.y + 38),
                (rect.right - 14, rect.y + 38),
                1,
            )
            if family.id == "score":
                self._render_score_family(
                    surface, rect, text_x, family, level, unlocked, state
                )
                continue
            tier_labels = [tr.t(f"lab.tier_{k}") for k in range(1, 5)]
            chip_w = max(ui.text_width(t, 12, True) for t in tier_labels) + 16
            count = len(family.levels)
            row_h = 21 if count >= 4 else 24
            rows_top = rect.y + 40
            start_cy = (
                rows_top + max(0, (card_h - 40 - row_h * count) // 2) + row_h // 2
            )
            first_pending = next(
                (i for i, aid in enumerate(family.levels) if aid not in unlocked),
                count,
            )
            for tier_index, aid in enumerate(family.levels):
                tier = tier_index + 1
                cy = start_cy + tier_index * row_h
                done = aid in unlocked
                tier_col = achievements.tier_color(tier)
                definition = achievements.DEF_BY_ID[aid]
                chip = pygame.Rect(text_x, cy - 9, chip_w, 18)
                ui.draw_panel(
                    surface,
                    chip,
                    fill=(16, 26, 42),
                    border=tier_col if done else (66, 82, 104),
                    radius=9,
                    alpha=224 if done else 190,
                    border_width=1,
                )
                ui.draw_text(
                    surface,
                    tier_labels[tier_index],
                    12,
                    tier_col if done else (110, 126, 148),
                    chip.center,
                    anchor="center",
                    bold=True,
                    shadow=False,
                )
                if done:
                    status = ""
                    status_col = (150, 240, 180)
                    status_w = 16
                    title_col = (246, 250, 255)
                    desc_col = (196, 212, 230)
                elif tier_index == first_pending:
                    if definition.scope == "cumulative":
                        value = achievements.progress_value(state, definition, None)
                        shown = min(value, definition.target)
                        status = tr.t(
                            "lab.progress", value=shown, target=definition.target
                        )
                        status_col = (160, 186, 216)
                    else:
                        status = tr.t("lab.in_progress")
                        status_col = (160, 186, 216)
                    title_col = (214, 228, 246)
                    desc_col = (170, 190, 214)
                else:
                    status = tr.t("lab.locked")
                    status_col = (110, 126, 148)
                    title_col = (140, 156, 178)
                    desc_col = (108, 124, 146)
                if done:
                    tick_x = rect.right - 12 - status_w // 2
                    pygame.draw.lines(
                        surface,
                        status_col,
                        False,
                        [
                            (tick_x - 6, cy),
                            (tick_x - 1, cy + 5),
                            (tick_x + 7, cy - 6),
                        ],
                        2,
                    )
                else:
                    status_w = ui.text_width(status, 11)
                    ui.draw_text(
                        surface,
                        status,
                        11,
                        status_col,
                        (rect.right - 12, cy),
                        anchor="midright",
                        shadow=False,
                    )
                sx = chip.right + 8
                avail = max(20, rect.right - 12 - status_w - 8 - sx)
                title = tr.t(f"ach.{aid}.title")
                if ui.text_width(title, 13, True) + 18 <= avail:
                    ui.draw_text(
                        surface,
                        title,
                        13,
                        title_col,
                        (sx, cy),
                        anchor="midleft",
                        bold=True,
                        shadow=False,
                    )
                    desc_x = sx + ui.text_width(title, 13, True) + 6
                    desc_avail = rect.right - 12 - status_w - 8 - desc_x
                    if desc_avail >= 24:
                        desc = _fit_text(tr.t(f"ach.{aid}.desc"), 12, desc_avail)
                        ui.draw_text(
                            surface,
                            desc,
                            12,
                            desc_col,
                            (desc_x, cy),
                            anchor="midleft",
                            shadow=False,
                        )
                else:
                    combined = f"{title} · {tr.t(f'ach.{aid}.desc')}"
                    ui.draw_text(
                        surface,
                        _fit_text(combined, 12, avail),
                        12,
                        title_col,
                        (sx, cy),
                        anchor="midleft",
                        shadow=False,
                    )

    def _render_score_family(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        text_x: int,
        family: achievements.FamilyDef,
        level: int,
        unlocked: dict[str, Any],
        state: dict[str, Any],
    ) -> None:
        """15 级得分家：左栏下一阶进度 + 右侧 3 列 × 5 行紧凑等级芯片。"""
        tr = self.app.tr
        levels = family.levels
        count = len(levels)
        first_pending = next(
            (i for i, aid in enumerate(levels) if aid not in unlocked), count
        )
        if first_pending < count:
            definition = achievements.DEF_BY_ID[levels[first_pending]]
            value = achievements.progress_value(state, definition, None)
            shown = min(value, definition.target)
            next_text = tr.t("lab.progress", value=shown, target=definition.target)
            next_col = (160, 186, 216)
        else:
            next_text = tr.t("lab.maxed")
            next_col = (150, 240, 180)
        ui.draw_text(
            surface,
            _fit_text(next_text, 11, 96),
            11,
            next_col,
            (rect.x + 50, rect.y + 104),
            anchor="center",
            shadow=False,
        )
        cols = 3
        gap_x, row_h = 6, 16
        chip_h = 15
        area_x = text_x
        area_y = rect.y + 40
        area_w = rect.right - 12 - text_x
        col_w = (area_w - gap_x * (cols - 1)) // cols
        for tier_index, aid in enumerate(levels):
            tier = tier_index + 1
            col = tier_index % cols
            row = tier_index // cols
            cx = area_x + col * (col_w + gap_x)
            cy = area_y + row * row_h + (row_h - chip_h) // 2
            chip = pygame.Rect(cx, cy, col_w, chip_h)
            done = aid in unlocked
            tcol = achievements.tier_color(tier)
            if done:
                fill, border, label_col = (16, 26, 42), tcol, tcol
            elif tier_index == first_pending:
                fill, border, label_col = (24, 38, 60), (206, 222, 240), (214, 228, 246)
            else:
                fill, border, label_col = (14, 22, 36), (60, 76, 98), (104, 120, 142)
            ui.draw_panel(
                surface,
                chip,
                fill=fill,
                border=border,
                radius=7,
                alpha=228 if done else 196,
                border_width=1,
            )
            label = _fit_text(tr.t(f"lab.tier_{tier}"), 11, col_w - 8, True)
            ui.draw_text(
                surface,
                label,
                11,
                label_col,
                chip.center,
                anchor="center",
                bold=done or tier_index == first_pending,
                shadow=False,
            )

    # ------------------------------------------------------------------ 证书页

    def _render_certs(self, surface: pygame.Surface, top: int, bottom: int) -> None:
        """永久职阶证书墙（2 列 × 4 行，7 张证书 + 1 张职阶总览卡）。"""
        state = self.app.achievement_state
        total_medals = achievements.rank_total(state)
        current_rank = achievements.rank_of(state)
        ranks = achievements.RANKS
        cols, rows = 2, 4
        gap_x, gap_y = 14, 10
        left = self.panel.x + 22
        total_w = self.panel.w - 44
        card_w = (total_w - gap_x * (cols - 1)) // cols
        card_h = max(96, (bottom - top - gap_y * (rows - 1)) // rows)
        next_rank = next((r for r in ranks if r.threshold > total_medals), None)
        for index in range(cols * rows):
            col = index % cols
            row = index // cols
            rect = pygame.Rect(
                left + col * (card_w + gap_x),
                top + row * (card_h + gap_y),
                card_w,
                card_h,
            )
            if index < len(ranks):
                self._render_cert_card(surface, rect, ranks[index], state, total_medals)
            else:
                self._render_cert_overview(
                    surface,
                    rect,
                    current_rank,
                    total_medals,
                    next_rank,
                    state,
                )

    def _render_cert_card(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        rank: achievements.RankDef,
        state: dict[str, Any],
        total_medals: int,
    ) -> None:
        """单张职阶证书卡：已获得展示授予文与日期编号；未获得展示解锁条件与进度。"""
        tr = self.app.tr
        cert = achievements.cert_of(state, rank)
        earned = cert is not None
        col = rank.color
        if earned:
            fill, border, border_w = (22, 34, 52), col, 2
            title_col, status_col = (246, 250, 255), (150, 240, 180)
        else:
            fill, border, border_w = (14, 21, 33), (54, 70, 92), 1
            title_col, status_col = (158, 176, 198), (110, 126, 148)
        ui.draw_panel(
            surface,
            rect,
            fill=fill,
            border=border,
            radius=12,
            alpha=238 if earned else 206,
            border_width=border_w,
        )
        badges.draw_cert_seal(
            surface,
            (rect.x + 54, rect.centery),
            32,
            rank.index,
            earned=earned,
        )
        text_x = rect.x + 104
        status = tr.t("cert.earned" if earned else "cert.locked")
        status_w = ui.text_width(status, 12, earned)
        title_avail = max(80, rect.right - 14 - text_x - status_w - 10)
        ui.draw_text(
            surface,
            _fit_text(tr.t(f"rank.{rank.index}"), 20, title_avail, True),
            20,
            col if earned else title_col,
            (text_x, rect.y + 14),
            anchor="topleft",
            bold=True,
            shadow=False,
        )
        ui.draw_text(
            surface,
            status,
            12,
            status_col,
            (rect.right - 14, rect.y + 24),
            anchor="midright",
            bold=earned,
            shadow=False,
        )
        avail_w = rect.right - 14 - text_x
        if earned and cert is not None:
            grant = tr.t("cert.grant_line", rank=tr.t(f"rank.{rank.index}"))
            meta = tr.t(
                "cert.meta",
                date=str(cert.get("date", "")) or "-",
                no=str(cert.get("no", "")) or "-",
            )
            ui.draw_text(
                surface,
                _fit_text(grant, 14, avail_w),
                14,
                (206, 218, 236),
                (text_x, rect.y + 48),
                anchor="topleft",
                shadow=False,
            )
            ui.draw_text(
                surface,
                _fit_text(meta, 12, avail_w),
                12,
                (170, 190, 214),
                (text_x, rect.y + 70),
                anchor="topleft",
                shadow=False,
            )
            bar = pygame.Rect(text_x, rect.bottom - 24, avail_w, 7)
            ui.draw_panel(
                surface,
                bar,
                fill=(14, 24, 38),
                border=col,
                radius=3,
                alpha=224,
                border_width=1,
            )
        else:
            need_text = tr.t("cert.need", total=rank.threshold)
            prog_text = tr.t(
                "cert.progress",
                have=min(total_medals, rank.threshold),
                need=rank.threshold,
            )
            ui.draw_text(
                surface,
                _fit_text(need_text, 14, avail_w),
                14,
                (190, 210, 232),
                (text_x, rect.y + 48),
                anchor="topleft",
                shadow=False,
            )
            ui.draw_text(
                surface,
                _fit_text(prog_text, 12, avail_w),
                12,
                (150, 172, 196),
                (text_x, rect.y + 70),
                anchor="topleft",
                shadow=False,
            )
            bar = pygame.Rect(text_x, rect.bottom - 24, avail_w, 7)
            ui.draw_bar(
                surface,
                bar,
                min(total_medals, rank.threshold),
                max(1, rank.threshold),
                (150, 186, 220),
                (20, 30, 46),
                radius=3,
            )

    def _render_cert_overview(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        current_rank: achievements.RankDef,
        total_medals: int,
        next_rank: achievements.RankDef | None,
        state: dict[str, Any],
    ) -> None:
        """证书墙最后一格：职阶总览（当前职阶、勋章等级、证书数与下一档要求）。"""
        tr = self.app.tr
        ui.draw_panel(
            surface,
            rect,
            fill=(14, 22, 36),
            border=(92, 130, 172),
            radius=12,
            alpha=232,
            border_width=1,
        )
        cx = rect.centerx
        ui.draw_text(
            surface,
            tr.t("cert.title"),
            20,
            (255, 220, 120),
            (cx, rect.y + 24),
            anchor="center",
            bold=True,
            shadow=False,
        )
        ui.draw_text(
            surface,
            _fit_text(tr.t("cert.subtitle"), 12, rect.w - 32),
            12,
            (170, 190, 214),
            (cx, rect.y + 48),
            anchor="center",
            shadow=False,
        )
        rank_line = tr.t(
            "lab.rank_total",
            rank=tr.t(f"rank.{current_rank.index}"),
            total=total_medals,
        )
        ui.draw_text(
            surface,
            _fit_text(rank_line, 15, rect.w - 32, True),
            15,
            current_rank.color,
            (cx, rect.y + 74),
            anchor="center",
            bold=True,
            shadow=False,
        )
        certs = state.get("certs", {})
        earned_count = sum(
            1 for r in achievements.RANKS if isinstance(certs, dict) and r.id in certs
        )
        count_line = tr.t(
            "lab.cert_count",
            earned=earned_count,
            total=len(achievements.RANKS),
        )
        ui.draw_text(
            surface,
            count_line,
            13,
            (206, 218, 236),
            (cx, rect.y + 98),
            anchor="center",
            shadow=False,
        )
        if next_rank is not None:
            next_line = tr.t("cert.need", total=next_rank.threshold)
        else:
            next_line = tr.t("lab.maxed")
        ui.draw_text(
            surface,
            _fit_text(next_line, 12, rect.w - 32),
            12,
            (150, 172, 196),
            (cx, rect.y + 118),
            anchor="center",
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

    # ------------------------------------------------------------------ 化学史页

    def _render_history(self, surface: pygame.Surface, top: int, bottom: int) -> None:
        """12 个化学史事件卡片（2 列 × 6 行）：年份、标题、简介、关联元素与收录状态。"""
        tr = self.app.tr
        lang = tr.lang
        state = self.app.achievement_state
        coll = state.get("collection", {}) if isinstance(state, dict) else {}
        seen = coll.get("events", {}) if isinstance(coll, dict) else {}
        seen = seen if isinstance(seen, dict) else {}
        elements_map = coll.get("elements", {}) if isinstance(coll, dict) else {}
        elements_map = elements_map if isinstance(elements_map, dict) else {}
        events = science.HISTORY_EVENTS
        hits = min((evt.required_hits for evt in events), default=2)
        ui.draw_text(
            surface,
            tr.t("lab.history_hint", hits=hits),
            12,
            (150, 172, 196),
            (self.panel.centerx, top + 2),
            anchor="midtop",
            shadow=False,
        )
        cards_top = top + 24
        cols = 2
        rows = max(1, (len(events) + cols - 1) // cols)
        gap_x, gap_y = 14, 6
        left = self.panel.x + 22
        total_w = self.panel.w - 44
        card_w = (total_w - gap_x * (cols - 1)) // cols
        card_h = max(64, (bottom - cards_top - gap_y * (rows - 1)) // rows)
        for index, evt in enumerate(events):
            col = index % cols
            row = index // cols
            rect = pygame.Rect(
                left + col * (card_w + gap_x),
                cards_top + row * (card_h + gap_y),
                card_w,
                card_h,
            )
            recorded = evt.id in seen
            date = str(seen.get(evt.id, ""))[:10]
            if recorded:
                fill, border, border_w = (20, 34, 54), (246, 206, 120), 2
                title_col, body_col = (246, 250, 255), (192, 208, 228)
            else:
                fill, border, border_w = (13, 20, 32), (54, 70, 92), 1
                title_col, body_col = (170, 186, 206), (124, 140, 162)
            ui.draw_panel(
                surface,
                rect,
                fill=fill,
                border=border,
                radius=12,
                alpha=238 if recorded else 204,
                border_width=border_w,
            )
            ui.draw_text(
                surface,
                evt.year,
                20,
                (255, 214, 120) if recorded else (118, 134, 154),
                (rect.x + 14, rect.y + 11),
                anchor="topleft",
                bold=True,
                shadow=False,
            )
            pygame.draw.line(
                surface,
                (46, 66, 98) if recorded else (36, 50, 70),
                (rect.x + 82, rect.y + 12),
                (rect.x + 82, rect.bottom - 12),
                1,
            )
            text_x = rect.x + 94
            avail = rect.right - 12 - text_x
            if recorded:
                status = tr.t("lab.history_seen", date=date or "-")
                status_col = (150, 240, 180)
            else:
                status = tr.t("lab.history_new")
                status_col = (118, 134, 154)
            status_size = 11
            ui.draw_text(
                surface,
                status,
                status_size,
                status_col,
                (rect.right - 12, rect.y + 16),
                anchor="midright",
                bold=recorded,
                shadow=False,
            )
            status_w = ui.text_width(status, status_size, recorded)
            title = _fit_text(evt.title(lang), 16, max(60, avail - status_w - 10), True)
            ui.draw_text(
                surface,
                title,
                16,
                title_col,
                (text_x, rect.y + 7),
                anchor="topleft",
                bold=True,
                shadow=False,
            )
            by = rect.y + 29
            for line in _wrap_text(evt.blurb(lang), 12, avail, False, 2):
                ui.draw_text(
                    surface,
                    line,
                    12,
                    body_col,
                    (text_x, by),
                    anchor="topleft",
                    shadow=False,
                )
                by += 15
            sx = text_x
            row_y = rect.bottom - 7
            for z in evt.elements:
                edef = science.element(z)
                if edef is None:
                    continue
                color = science.CATEGORY_COLORS.get(edef.category, (172, 176, 196))
                lit = str(z) in elements_map
                sym = edef.symbol
                w = ui.text_width(sym, 10, True)
                if sx + w > rect.right - 12:
                    break
                ui.draw_text(
                    surface,
                    sym,
                    10,
                    color if lit else (92, 104, 122),
                    (sx, row_y),
                    anchor="bottomleft",
                    bold=True,
                    shadow=False,
                )
                sx += w + 6

    # ------------------------------------------------------------------ 化学家页

    def _portrait_surface(
        self, chemist: science.ChemistDef, size: int = 62
    ) -> pygame.Surface | None:
        key = f"{chemist.id}:{size}"
        if key in self._portrait_cache:
            return self._portrait_cache[key]
        surf: pygame.Surface | None = None
        path = science.portrait_path(chemist)
        if path is not None and path.is_file():
            try:
                raw = pygame.image.load(str(path))
                if raw.get_size() != (size, size):
                    tmp = pygame.transform.smoothscale(raw, (size, size))
                else:
                    tmp = raw
                scaled = pygame.Surface((size, size), pygame.SRCALPHA)
                scaled.blit(tmp, (0, 0))
                mask = pygame.Surface((size, size), pygame.SRCALPHA)
                mask.fill((0, 0, 0, 0))
                pygame.draw.rect(
                    mask,
                    (255, 255, 255, 255),
                    mask.get_rect(),
                    border_radius=10,
                )
                scaled.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
                surf = scaled
            except pygame.error:
                surf = None
        self._portrait_cache[key] = surf
        return surf

    def _draw_silhouette(
        self, surface: pygame.Surface, rect: pygame.Rect, unlocked: bool
    ) -> None:
        color = (112, 146, 186) if unlocked else (62, 82, 108)
        bg = (24, 38, 58) if unlocked else (16, 24, 38)
        ui.draw_panel(
            surface,
            rect,
            fill=bg,
            border=color,
            radius=10,
            alpha=236,
            border_width=1,
        )
        cx = rect.centerx
        head_r = max(6, rect.w // 6)
        pygame.draw.circle(surface, color, (cx, rect.y + rect.h // 3), head_r)
        body = pygame.Rect(0, 0, int(rect.w * 0.62), int(rect.h * 0.36))
        body.midbottom = (cx, rect.bottom - 5)
        pygame.draw.ellipse(surface, color, body)

    def _render_chemists(self, surface: pygame.Surface, top: int, bottom: int) -> None:
        """14 位化学家卡片（3 列 × 5 行）：肖像或剪影、简介与 3 项收集条件。"""
        tr = self.app.tr
        lang = tr.lang
        state = self.app.achievement_state
        coll = state.get("collection", {}) if isinstance(state, dict) else {}
        unlocked_map = coll.get("chemists", {}) if isinstance(coll, dict) else {}
        unlocked_map = unlocked_map if isinstance(unlocked_map, dict) else {}
        ui.draw_text(
            surface,
            tr.t("lab.chemists_hint"),
            12,
            (150, 172, 196),
            (self.panel.centerx, top + 2),
            anchor="midtop",
            shadow=False,
        )
        chemists = science.CHEMISTS
        cards_top = top + 24
        cols = 3
        rows = max(1, (len(chemists) + cols - 1) // cols)
        gap_x, gap_y = 12, 7
        left = self.panel.x + 22
        total_w = self.panel.w - 44
        card_w = (total_w - gap_x * (cols - 1)) // cols
        card_h = max(84, (bottom - cards_top - gap_y * (rows - 1)) // rows)
        portrait = 62
        for index, chemist in enumerate(chemists):
            col = index % cols
            row = index // cols
            rect = pygame.Rect(
                left + col * (card_w + gap_x),
                cards_top + row * (card_h + gap_y),
                card_w,
                card_h,
            )
            date = str(unlocked_map.get(chemist.id, ""))[:10]
            unlocked = chemist.id in unlocked_map
            if unlocked:
                fill, border, border_w = (20, 34, 54), (246, 206, 120), 2
                name_col = (246, 250, 255)
            else:
                fill, border, border_w = (13, 20, 32), (54, 70, 92), 1
                name_col = (172, 188, 208)
            ui.draw_panel(
                surface,
                rect,
                fill=fill,
                border=border,
                radius=12,
                alpha=238 if unlocked else 204,
                border_width=border_w,
            )
            prect = pygame.Rect(
                rect.x + 10,
                rect.y + (card_h - portrait) // 2,
                portrait,
                portrait,
            )
            img = self._portrait_surface(chemist, portrait) if unlocked else None
            if img is not None:
                surface.blit(img, prect.topleft)
                pygame.draw.rect(
                    surface,
                    (246, 206, 120),
                    prect,
                    width=2,
                    border_radius=10,
                )
            else:
                self._draw_silhouette(surface, prect, unlocked)
            tx = prect.right + 10
            avail = rect.right - 10 - tx
            if unlocked:
                status = tr.t("lab.chemist_unlocked_date", date=date or "-")
                s_col, s_bold = (150, 240, 180), True
            else:
                status = tr.t("lab.chemist_locked")
                s_col, s_bold = (110, 126, 148), False
            status = _fit_text(status, 9, max(48, avail - 70), s_bold)
            ui.draw_text(
                surface,
                status,
                9,
                s_col,
                (rect.right - 10, rect.y + 14),
                anchor="midright",
                bold=s_bold,
                shadow=False,
            )
            sw = ui.text_width(status, 9, s_bold)
            name = _fit_text(chemist.name(lang), 14, max(40, avail - sw - 8), True)
            ui.draw_text(
                surface,
                name,
                14,
                name_col,
                (tx, rect.y + 4),
                anchor="topleft",
                bold=True,
                shadow=False,
            )
            ui.draw_text(
                surface,
                chemist.years,
                10,
                (144, 162, 186) if unlocked else (108, 124, 146),
                (tx, rect.y + 21),
                anchor="topleft",
                shadow=False,
            )
            by = rect.y + 34
            for line in _wrap_text(chemist.bio(lang), 10, avail, False, 2):
                ui.draw_text(
                    surface,
                    line,
                    10,
                    (190, 206, 226) if unlocked else (122, 138, 160),
                    (tx, by),
                    anchor="topleft",
                    shadow=False,
                )
                by += 12
            cond_y = rect.y + max(58, card_h - 39)
            progress = science.chemist_progress(state, chemist)
            for ci, (cond, prog) in enumerate(
                zip(chemist.conditions, progress, strict=True)
            ):
                kind = str(cond.get("kind", ""))
                done = bool(prog.get("done"))
                label = tr.t(
                    f"lab.cond_{kind}",
                    got=prog.get("got", 0),
                    need=prog.get("need", 1),
                )
                cy = cond_y + ci * 12
                dot_col = (150, 240, 180) if done else (116, 132, 156)
                pygame.draw.circle(surface, dot_col, (tx + 4, cy + 6), 3)
                ui.draw_text(
                    surface,
                    _fit_text(label, 10, avail - 14),
                    10,
                    (170, 232, 196) if done else (158, 176, 200),
                    (tx + 13, cy),
                    anchor="topleft",
                    shadow=False,
                )

    # ------------------------------------------------------------------ 元素周期表页

    def _render_element_info(
        self,
        surface: pygame.Surface,
        card: pygame.Rect,
        z: int | None,
        lang: str,
        lit: bool,
        pinned: bool,
    ) -> None:
        """右侧元素信息卡：大号符号与中英文名、Z/电子数/A/中子数/周期族、来源与史实。"""
        tr = self.app.tr
        ui.draw_panel(
            surface,
            card,
            fill=(14, 24, 40),
            border=(92, 130, 172),
            radius=14,
            alpha=232,
            border_width=1,
        )
        cx = card.centerx
        ui.draw_text(
            surface,
            tr.t("lab.element_info_title"),
            12,
            (150, 172, 198),
            (cx, card.y + 9),
            anchor="midtop",
            bold=True,
            shadow=False,
        )
        if z is None or science.element(z) is None:
            ui.draw_text(
                surface,
                "?",
                44,
                (72, 92, 118),
                (cx, card.y + 92),
                anchor="center",
                bold=True,
                shadow=False,
            )
            lines = _wrap_text(tr.t("lab.element_hint"), 12, card.w - 36, False, 3)
            y = card.y + 150
            for line in lines:
                ui.draw_text(
                    surface,
                    line,
                    12,
                    (140, 160, 184),
                    (cx, y),
                    anchor="midtop",
                    shadow=False,
                )
                y += 18
            return
        edef = science.element(z)
        assert edef is not None
        color = science.CATEGORY_COLORS.get(edef.category, (172, 176, 196))
        if lit:
            status = tr.t("lab.element_lit")
            status_col = (150, 240, 180)
        else:
            status = tr.t("lab.element_unlit")
            status_col = (118, 134, 154)
        ui.draw_text(
            surface,
            status,
            11,
            status_col,
            (card.right - 14, card.y + 16),
            anchor="midright",
            bold=lit,
            shadow=False,
        )
        ui.draw_text(
            surface,
            edef.symbol,
            40 if len(edef.symbol) <= 1 else 32,
            color if lit else (150, 164, 184),
            (cx, card.y + 50),
            anchor="center",
            bold=True,
            shadow=False,
        )
        if lang == "zh":
            primary = edef.zh if edef.zh else edef.en
            secondary = edef.en if edef.zh else tr.t("lab.element_no_zh")
        else:
            primary = edef.en
            secondary = edef.zh if edef.zh else ""
        ui.draw_text(
            surface,
            _fit_text(primary, 18, card.w - 30, True),
            18,
            (246, 250, 255) if lit else (196, 210, 228),
            (cx, card.y + 78),
            anchor="midtop",
            bold=True,
            shadow=False,
        )
        if secondary:
            ui.draw_text(
                surface,
                _fit_text(secondary, 11, card.w - 30),
                11,
                (160, 180, 204),
                (cx, card.y + 101),
                anchor="midtop",
                shadow=False,
            )
        div_col = (48, 66, 94)
        pygame.draw.line(
            surface,
            div_col,
            (card.x + 18, card.y + 120),
            (card.right - 18, card.y + 120),
            1,
        )
        stats = [
            tr.t("lab.element_protons", value=z),
            tr.t("lab.element_electrons", value=z),
            tr.t("lab.element_mass", value=edef.mass),
            tr.t("lab.element_neutrons", value=edef.mass - z),
            tr.t("lab.element_period_line", period=edef.period),
            tr.t(
                "lab.element_group_line",
                group=science.group_label(z, lang),
            ),
        ]
        sy = card.y + 130
        for line in stats:
            ui.draw_text(
                surface,
                _fit_text(line, 13, card.w - 36),
                13,
                (214, 228, 244),
                (card.x + 18, sy),
                anchor="topleft",
                shadow=False,
            )
            sy += 20
        pygame.draw.line(
            surface,
            div_col,
            (card.x + 18, card.y + 252),
            (card.right - 18, card.y + 252),
            1,
        )
        ui.draw_text(
            surface,
            tr.t("lab.element_sources"),
            11,
            (255, 214, 120),
            (card.x + 18, card.y + 261),
            anchor="topleft",
            bold=True,
            shadow=False,
        )
        src_key = "lab.element_core" if edef.is_core else "lab.element_event"
        ly = card.y + 277
        for line in _wrap_text(tr.t(src_key), 11, card.w - 36, False, 2):
            ui.draw_text(
                surface,
                line,
                11,
                (196, 216, 238),
                (card.x + 18, ly),
                anchor="topleft",
                shadow=False,
            )
            ly += 14
        ui.draw_text(
            surface,
            tr.t("lab.element_related_events"),
            11,
            (255, 214, 120),
            (card.x + 18, card.y + 312),
            anchor="topleft",
            bold=True,
            shadow=False,
        )
        related = [evt for evt in science.HISTORY_EVENTS if z in evt.elements]
        ry = card.y + 328
        if related:
            titles = [f"{evt.year} · {evt.title(lang)}" for evt in related]
            if len(titles) > 6:
                titles = titles[:5] + [f"+{len(titles) - 5} …"]
            for line in titles:
                ui.draw_text(
                    surface,
                    _fit_text(line, 11, card.w - 36),
                    11,
                    (206, 222, 240),
                    (card.x + 18, ry),
                    anchor="topleft",
                    shadow=False,
                )
                ry += 15
        else:
            ui.draw_text(
                surface,
                tr.t("lab.element_none_related"),
                11,
                (124, 140, 162),
                (card.x + 18, ry),
                anchor="topleft",
                shadow=False,
            )
        ui.draw_text(
            surface,
            tr.t("lab.element_click_unpin" if pinned else "lab.element_click_pin"),
            10,
            (150, 172, 198),
            (cx, card.bottom - 10),
            anchor="midbottom",
            shadow=False,
        )

    def _render_elements(self, surface: pygame.Surface, top: int, bottom: int) -> None:
        """118 元素周期墙：标准 18 列 + 镧系/锕系两行，悬停/点击固定查看详情。"""
        tr = self.app.tr
        lang = tr.lang
        state = self.app.achievement_state
        coll = state.get("collection", {}) if isinstance(state, dict) else {}
        elements_map = coll.get("elements", {}) if isinstance(coll, dict) else {}
        elements_map = elements_map if isinstance(elements_map, dict) else {}
        lit_count = len(elements_map)
        all_lit = lit_count >= 118
        complete_date = (
            str(coll.get("elements_complete", ""))[:10]
            if isinstance(coll, dict)
            else ""
        )
        cell_w, cell_h = 44, 46
        gap_x, gap_y = 2, 4
        table_w = cell_w * 18 + gap_x * 17
        table_left = self.panel.x + 22
        table_top = top + 8
        table_bottom = table_top + 7 * (cell_h + gap_y) + 10 + 2 * cell_h + gap_y

        def cell_pos(z: int) -> tuple[int, int]:
            row, col = science.layout_cell(z)
            if row <= 6:
                y = table_top + row * (cell_h + gap_y)
            else:
                y = table_top + 7 * (cell_h + gap_y) + 10 + (row - 7) * (cell_h + gap_y)
            x = table_left + col * (cell_w + gap_x)
            return x, y

        self.element_cell_rects = {}
        hover_z = (
            self.hover_element_z if self.hover_element_z in science.ELEMENTS else None
        )
        pinned_z = (
            self.pinned_element_z if self.pinned_element_z in science.ELEMENTS else None
        )
        active_z = pinned_z if pinned_z is not None else hover_z
        pulse = 0.5 + 0.5 * math.sin(self.time * 3.2)
        for z in range(1, 119):
            edef = science.element(z)
            if edef is None:
                continue
            x, y = cell_pos(z)
            rect = pygame.Rect(x, y, cell_w, cell_h)
            self.element_cell_rects[z] = rect
            color = science.CATEGORY_COLORS.get(edef.category, (172, 176, 196))
            lit = str(z) in elements_map
            if lit:
                fill = (
                    color[0] // 3 + 8,
                    color[1] // 3 + 10,
                    color[2] // 3 + 16,
                )
                border = color
                sym_col = (248, 251, 255)
                z_col = (214, 228, 244)
                zh_col = (224, 236, 250)
            else:
                fill = (13, 21, 34)
                border = (46, 62, 84)
                sym_col = (118, 134, 154)
                z_col = (92, 108, 130)
                zh_col = (96, 112, 134)
            border_w = 2 if (lit or z == active_z) else 1
            if z == active_z:
                border = (255, 244, 190)
            ui.draw_panel(
                surface,
                rect,
                fill=fill,
                border=border,
                radius=5,
                alpha=242 if lit else 206,
                border_width=border_w,
            )
            ui.draw_text(
                surface,
                str(z),
                8,
                z_col,
                (rect.x + 3, rect.y + 2),
                anchor="topleft",
                shadow=False,
            )
            ui.draw_text(
                surface,
                edef.symbol,
                15 if len(edef.symbol) <= 1 else 12,
                sym_col,
                (rect.centerx, rect.y + 21),
                anchor="center",
                bold=True,
                shadow=False,
            )
            if edef.zh:
                ui.draw_text(
                    surface,
                    edef.zh,
                    8,
                    zh_col,
                    (rect.centerx, rect.bottom - 3),
                    anchor="midbottom",
                    shadow=False,
                )
            marker = (255, 214, 120) if edef.is_core else (120, 170, 226)
            if not lit:
                marker = (
                    marker[0] // 2 + 20,
                    marker[1] // 2 + 20,
                    marker[2] // 2 + 20,
                )
            pygame.draw.circle(surface, marker, (rect.right - 4, rect.y + 4), 2)
        wall_rect = pygame.Rect(
            table_left - 4,
            table_top - 4,
            table_w + 8,
            table_bottom - table_top + 8,
        )
        if all_lit:
            glow = (
                int(210 + 45 * pulse),
                int(170 + 60 * pulse),
                int(80 + 95 * pulse),
            )
            pygame.draw.rect(surface, glow, wall_rect, width=2, border_radius=10)
        # 图例
        ly = table_bottom + 14
        lx = table_left
        for key, accent in (
            ("lab.legend_core", (255, 214, 120)),
            ("lab.legend_event", (120, 170, 226)),
        ):
            sw = pygame.Rect(lx, ly, 14, 14)
            ui.draw_panel(
                surface,
                sw,
                fill=(16, 26, 42),
                border=accent,
                radius=4,
                alpha=236,
                border_width=1,
            )
            pygame.draw.circle(surface, accent, (sw.right - 3, sw.y + 3), 2)
            label = tr.t(key)
            ui.draw_text(
                surface,
                label,
                12,
                (206, 222, 240),
                (sw.right + 7, ly + 7),
                anchor="midleft",
                shadow=False,
            )
            lx = sw.right + 7 + ui.text_width(label, 12) + 24
        fy = table_bottom + 38
        if all_lit:
            pill = pygame.Rect(table_left, fy, table_w, 34)
            ui.draw_panel(
                surface,
                pill,
                fill=(44, 36, 14),
                border=(255, 214, 120),
                radius=17,
                alpha=240,
                border_width=2,
            )
            text = tr.t("lab.element_complete")
            if complete_date:
                text = (
                    f"{text} · "
                    f"{tr.t('lab.element_complete_date', date=complete_date)}"
                )
            ui.draw_text(
                surface,
                _fit_text(text, 16, pill.w - 32, True),
                16,
                (255, 232, 150),
                pill.center,
                anchor="center",
                bold=True,
                shadow=False,
            )
        else:
            ui.draw_text(
                surface,
                tr.t("lab.element_hint"),
                12,
                (150, 172, 196),
                (table_left, fy + 4),
                anchor="topleft",
                shadow=False,
            )
        # 右侧信息卡
        card_x = table_left + table_w + 12
        card_w = self.panel.right - 22 - card_x
        card = pygame.Rect(card_x, table_top, card_w, table_bottom - table_top)
        shown_z = active_z
        lit = shown_z is not None and str(shown_z) in elements_map
        self._render_element_info(
            surface,
            card,
            shown_z,
            lang,
            lit,
            pinned_z is not None and pinned_z == shown_z,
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

        ui.tint_rect(surface, (0, 0, self.width, self.height), (4, 8, 14), 120)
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
        # 概览信息：左列当前职阶 + 累计学分，右侧当前页签计数
        rank = achievements.rank_of(state)
        rank_text = tr.t(
            "lab.rank_total",
            rank=tr.t(f"rank.{rank.index}"),
            total=achievements.rank_total(state),
        )
        ui.draw_text(
            surface,
            _fit_text(rank_text, 15, 360, True),
            15,
            rank.color,
            (self.panel.left + 26, 52),
            anchor="midleft",
            bold=True,
        )
        credits_text = tr.t(
            "lab.credits", credits=int(counters.get("total_credits", 0))
        )
        ui.draw_text(
            surface,
            credits_text,
            14,
            ui.TEXT_ACCENT,
            (self.panel.left + 26, 78),
            anchor="midleft",
            bold=True,
        )
        coll = state.get("collection", {}) if isinstance(state, dict) else {}
        if not isinstance(coll, dict):
            coll = {}
        if self.tab == "achievements":
            info = tr.t(
                "lab.ach_count",
                unlocked=len(unlocked),
                total=len(achievements.DEFINITIONS),
            )
        elif self.tab == "equations":
            info = tr.t("lab.eq_count", found=found, total=len(equations))
        elif self.tab == "certs":
            certs = state.get("certs", {})
            earned_certs = sum(
                1
                for r in achievements.RANKS
                if isinstance(certs, dict) and r.id in certs
            )
            info = tr.t(
                "lab.cert_count",
                earned=earned_certs,
                total=len(achievements.RANKS),
            )
        elif self.tab == "history":
            events_seen = coll.get("events", {})
            seen_count = len(events_seen) if isinstance(events_seen, dict) else 0
            info = tr.t(
                "lab.history_count",
                seen=seen_count,
                total=len(science.HISTORY_EVENTS),
            )
        elif self.tab == "chemists":
            chemists_seen = coll.get("chemists", {})
            chem_count = len(chemists_seen) if isinstance(chemists_seen, dict) else 0
            info = tr.t(
                "lab.chemist_count",
                unlocked=chem_count,
                total=len(science.CHEMISTS),
            )
        else:
            elements_seen = coll.get("elements", {})
            lit_count = len(elements_seen) if isinstance(elements_seen, dict) else 0
            info = tr.t("lab.element_count", lit=lit_count, total=118)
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
        elif self.tab == "equations":
            self._render_equations(surface, content_top, content_bottom)
        elif self.tab == "certs":
            self._render_certs(surface, content_top, content_bottom)
        elif self.tab == "history":
            self._render_history(surface, content_top, content_bottom)
        elif self.tab == "chemists":
            self._render_chemists(surface, content_top, content_bottom)
        else:
            self._render_elements(surface, content_top, content_bottom)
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
