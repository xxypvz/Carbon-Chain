"""蛇头选择场景：14 套分子空间填充模型皮肤、初始长度（3–8）与预注入基团。"""

from __future__ import annotations

import pygame

from .. import ui
from ..chemistry import SKINS, darken, lighten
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
        self.hover_card = -1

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
        self.btn_back = ui.Button(
            (40, 686, 220, 56), text_key="skin.back", action=self._back
        )
        self.btn_start = ui.Button(
            (1020, 686, 220, 56),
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
        self.hover_card = -1
        for button in self._all_buttons():
            button.hovered = False

    def _all_buttons(self) -> list[ui.Button]:
        return [
            self.btn_minus,
            self.btn_plus,
            self.btn_back,
            self.btn_start,
            *self.inject_buttons.values(),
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

    def _back(self) -> None:
        self.app.audio.play("click")  # type: ignore[attr-defined]
        self.app.switch("menu")  # type: ignore[attr-defined]

    def _start(self) -> None:
        self.app.audio.play("click")  # type: ignore[attr-defined]
        profile = self.app.profile  # type: ignore[attr-defined]
        profile["skin"] = str(SKINS[self.selected]["id"])
        profile["initial_length"] = int(self.length)
        profile["injected_group"] = self.inject
        self.app.save_profile()  # type: ignore[attr-defined]
        self.app.start_game(initial_length=self.length, injected_group=self.inject)  # type: ignore[attr-defined]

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
        head_center = (rect.x + 42, rect.y + 66)
        if selected:
            glow = pygame.Surface((92, 92), pygame.SRCALPHA)
            pygame.draw.circle(glow, (*lighten(color, 0.2), 60), (46, 46), 42)
            surface.blit(glow, (head_center[0] - 46, head_center[1] - 46))
        draw_molecule_head(
            surface,
            head_center,
            54,
            str(skin["id"]),
            color,
            direction=(1, 0),
            outline=lighten(color, 0.35) if selected else None,
            time=0.0,
        )
        # 名称（过长时自动缩小字号）
        tr = self.app.tr  # type: ignore[attr-defined]
        name = tr.t(f"skin.{skin['id']}.name")
        text_x = rect.x + 82
        max_text_w = self.card_w - 90
        font_size = 15
        while (
            font_size > 10 and ui.get_font(font_size, True).size(name)[0] > max_text_w
        ):
            font_size -= 1
        ui.draw_text(
            surface,
            name,
            font_size,
            (240, 246, 252) if selected else (214, 226, 238),
            (text_x, rect.y + 44),
            anchor="midleft",
            bold=True,
            shadow=False,
        )
        hex_code = "#{:02X}{:02X}{:02X}".format(*color)
        ui.draw_text(
            surface,
            hex_code,
            11,
            (150, 172, 196),
            (text_x, rect.y + 70),
            anchor="midleft",
            shadow=False,
        )
        if selected:
            pygame.draw.circle(
                surface, ui.TEXT_ACCENT, (rect.right - 14, rect.y + 14), 5
            )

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
                    16,
                    ui.TEXT_ACCENT,
                    button.rect.center,
                    anchor="center",
                    bold=True,
                    shadow=False,
                )
            else:
                button.draw(surface, tr, label=label)

        # 底部按钮与提示
        self.btn_back.draw(surface, tr)
        self.btn_start.draw(surface, tr)
        ui.draw_text(
            surface,
            tr.t("skin.hint"),
            15,
            ui.TEXT_DIM,
            (self.width // 2, 714),
            anchor="center",
            shadow=False,
        )
