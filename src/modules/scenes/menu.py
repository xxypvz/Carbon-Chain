"""主菜单场景：开始游戏、溶液调配、语言/静音切换、退出与最高分展示。"""

from __future__ import annotations

import math

import pygame

from .. import ui
from ..sprites import draw_benzene, draw_bond, draw_sphere
from .base import Scene

KEY_UP = (pygame.K_UP, pygame.K_w)
KEY_DOWN = (pygame.K_DOWN, pygame.K_s)
KEY_CONFIRM = (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE)


class MenuScene(Scene):
    def __init__(self, app: object) -> None:
        super().__init__(app)  # type: ignore[arg-type]
        self.width = int(app.settings["display"]["width"])  # type: ignore[attr-defined]
        self.height = int(app.settings["display"]["height"])  # type: ignore[attr-defined]
        self.selected = 0
        self.time = 0.0
        self.buttons: list[ui.Button] = []
        self._build_buttons()

    def _build_buttons(self) -> None:
        width, height = 340, 54
        x = (self.width - width) // 2
        y0 = 328
        gap = 12
        specs = [
            ("menu.start", self._start, True),
            ("menu.mixing", self._mixing, False),
            ("menu.language", self._language, False),
            ("menu.sound_on", self._sound, False),
            ("menu.quit", self._quit, False),
        ]
        self.buttons = []
        for index, (key, action, primary) in enumerate(specs):
            rect = pygame.Rect(x, y0 + index * (height + gap), width, height)
            self.buttons.append(
                ui.Button(rect, text_key=key, action=action, primary=primary, size=23)
            )

    # ------------------------------------------------------------------ 行为

    def _start(self) -> None:
        self.app.audio.play("click")  # type: ignore[attr-defined]
        self.app.switch("skins")  # type: ignore[attr-defined]

    def _mixing(self) -> None:
        self.app.audio.play("click")  # type: ignore[attr-defined]
        self.app.switch("mixing")  # type: ignore[attr-defined]

    def _language(self) -> None:
        self.app.toggle_language()  # type: ignore[attr-defined]

    def _sound(self) -> None:
        self.app.toggle_mute()  # type: ignore[attr-defined]

    def _quit(self) -> None:
        self.app.audio.play("click")  # type: ignore[attr-defined]
        self.app.running = False  # type: ignore[attr-defined]

    def on_enter(self, **kwargs: object) -> None:
        self.selected = 0
        for button in self.buttons:
            button.hovered = False

    def update(self, dt: float) -> None:
        self.time += dt

    # ------------------------------------------------------------------ 事件

    def handle_event(self, event: pygame.event.Event) -> None:
        for button in self.buttons:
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

    # ------------------------------------------------------------------ 绘制

    def _button_label(self, index: int, button: ui.Button) -> str | None:
        tr = self.app.tr  # type: ignore[attr-defined]
        if button.text_key == "menu.language":
            return tr.t("menu.language")
        if button.text_key == "menu.sound_on":
            key = "menu.sound_off" if self.app.audio.muted else "menu.sound_on"  # type: ignore[attr-defined]
            return tr.t(key)
        return None

    @staticmethod
    def _draw_sparkle(
        surface: pygame.Surface,
        pos: tuple[float, float],
        size: int,
        color: tuple[int, int, int],
        alpha: int,
    ) -> None:
        if alpha <= 4:
            return
        s = max(2, int(size))
        layer = pygame.Surface((s * 2 + 2, s * 2 + 2), pygame.SRCALPHA)
        c = s + 1
        pygame.draw.line(layer, (*color, alpha), (c - s, c), (c + s, c), 2)
        pygame.draw.line(layer, (*color, alpha), (c, c - s), (c, c + s), 2)
        d = max(2, s // 3)
        dim = (*color, alpha // 2)
        pygame.draw.line(layer, dim, (c - d, c - d), (c + d, c + d), 1)
        pygame.draw.line(layer, dim, (c - d, c + d), (c + d, c - d), 1)
        surface.blit(layer, (int(pos[0]) - c, int(pos[1]) - c))

    def _draw_decor(self, surface: pygame.Surface) -> None:
        t = self.time
        # 左侧苯环
        draw_benzene(
            surface, (150, 216), 52, (132, 178, 224), width=3, fill=(16, 28, 46)
        )
        ui.draw_text(surface, "C₆H₆", 16, (160, 190, 220), (150, 286), anchor="center")
        # 右侧苯环
        draw_benzene(
            surface,
            (self.width - 150, 216),
            42,
            (146, 194, 166),
            width=3,
            fill=(16, 34, 30),
        )
        ui.draw_text(
            surface, "Ph", 16, (164, 208, 182), (self.width - 150, 278), anchor="center"
        )
        # 连接两侧的球棍碳链（折线 + 带标签的取代基球）
        start_x, end_x, base_y = 238, self.width - 226, 214
        segments = 8
        points = []
        for i in range(segments + 1):
            px = start_x + (end_x - start_x) * i / segments
            py = base_y + (13 if i % 2 else -13) + math.sin(t * 1.5 + i * 0.75) * 3.0
            points.append((px, py))
        bond_color = (108, 142, 188)
        for a, b in zip(points, points[1:], strict=False):
            draw_bond(surface, a, b, bond_color, width=5)
        groups = [
            ("OH", (214, 98, 86)),
            ("CH₃", (96, 106, 124)),
            ("NH₂", (86, 132, 226)),
            ("COOH", (196, 84, 76)),
            ("Cat", (228, 162, 74)),
            ("T−", (104, 150, 214)),
            ("Cl", (98, 178, 124)),
        ]
        for i, (label, color) in enumerate(groups):
            px, py = points[i + 1]
            bob = math.sin(t * 2.0 + i * 0.9) * 1.5
            center = (int(round(px)), int(round(py + bob)))
            draw_sphere(surface, center, 15, color)
            ui.draw_text(
                surface,
                label,
                9,
                (246, 250, 255),
                center,
                anchor="center",
                bold=True,
                shadow=False,
            )

    def render(self, surface: pygame.Surface) -> None:
        tr = self.app.tr  # type: ignore[attr-defined]
        # 标题
        title_text = tr.t("app.title")
        ui.draw_text(
            surface,
            title_text,
            92,
            (244, 248, 252),
            (self.width // 2, 98),
            anchor="center",
            bold=True,
        )
        title_half = ui.text_width(title_text, 92, bold=True) // 2
        pulse = 0.5 + 0.5 * math.sin(self.time * 2.4)
        self._draw_sparkle(
            surface,
            (self.width // 2 - title_half - 34, 74),
            9 + int(3 * pulse),
            (255, 226, 140),
            int(90 + 120 * pulse),
        )
        self._draw_sparkle(
            surface,
            (self.width // 2 + title_half + 30, 112),
            7 + int(2 * (1 - pulse)),
            (188, 224, 255),
            int(80 + 110 * (1 - pulse)),
        )
        ui.draw_text(
            surface,
            tr.t("app.subtitle"),
            20,
            ui.TEXT_DIM,
            (self.width // 2, 164),
            anchor="center",
        )
        self._draw_decor(surface)
        # 最高分胶囊
        pill = pygame.Rect(self.width // 2 - 150, 270, 300, 44)
        ui.draw_panel(
            surface,
            pill,
            fill=(18, 30, 48),
            border=(210, 170, 80),
            radius=22,
            alpha=220,
            border_width=2,
        )
        ui.draw_text(
            surface,
            tr.t("menu.highscore", score=self.app.highscore),  # type: ignore[attr-defined]
            21,
            ui.TEXT_ACCENT,
            pill.center,
            anchor="center",
            bold=True,
        )
        # 按钮
        for index, button in enumerate(self.buttons):
            label = self._button_label(index, button)
            button.draw(surface, tr, label=label, highlight=index == self.selected)
        # 底部说明
        ui.draw_text(
            surface,
            tr.t("menu.tagline"),
            18,
            (206, 220, 236),
            (self.width // 2, 706),
            anchor="center",
        )
        ui.draw_text(
            surface,
            tr.t("menu.hint"),
            15,
            ui.TEXT_DIM,
            (self.width // 2, 748),
            anchor="center",
        )
