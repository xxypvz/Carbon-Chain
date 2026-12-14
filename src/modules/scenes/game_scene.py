"""游戏进行场景：输入、渲染（HUD/场地/特效/暂停/达标浮层）与事件音效联动。"""

from __future__ import annotations

import math
from typing import Any

import pygame

from .. import chemistry as chem
from .. import ui
from ..core.game_model import GameModel
from ..sprites import (
    draw_bond,
    draw_group_branch,
    draw_molecule_head,
    draw_sphere,
)
from .base import Scene

RGB = tuple[int, int, int]

KEY_CONFIRM = (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE)
KEY_PAUSE = (pygame.K_SPACE, pygame.K_p, pygame.K_ESCAPE)

EXPLODE_TEXT: dict[str, tuple[str, RGB]] = {
    "hf": ("ev.explode", (255, 150, 90)),
    "hcl": ("ev.explode_hcl", (238, 228, 150)),
    "hbr": ("ev.explode_hbr", (255, 160, 100)),
    "hi": ("ev.explode_hi", (222, 170, 250)),
    "alkali": ("ev.explode_alkali", (255, 176, 90)),
    "ng": ("ev.explode_ng", (255, 120, 80)),
    "mn2o7": ("ev.explode_mn2o7", (160, 235, 160)),
}

EXPLOSION_COLORS: dict[str, RGB] = {
    "hf": (255, 205, 130),
    "hcl": (236, 240, 170),
    "hbr": (255, 170, 110),
    "hi": (220, 170, 255),
    "alkali": (255, 168, 84),
    "ng": (255, 132, 90),
    "mn2o7": (150, 240, 170),
}

GAS_TEXT: dict[str, tuple[str, RGB]] = {
    "cl2": ("ev.gas_cl2", (190, 232, 110)),
    "smoke": ("ev.gas_smoke", (238, 242, 250)),
    "o2": ("ev.gas_o2", (130, 222, 255)),
}

HAZARD_LABELS: dict[str, str] = {
    "Na": "Na",
    "K": "K",
    "Na2O": "Na₂O",
    "K2O": "K₂O",
    "P4": "P₄",
    "Mg": "Mg",
    "Na2O2": "Na₂O₂",
    "Mn2O7": "Mn₂O₇",
    "CrO3": "CrO₃",
    "NG": "NG",
}

FORMULA_LABELS: dict[str, str] = {
    **HAZARD_LABELS,
    "MnO2": "MnO₂",
    "HCl": "HCl",
}

SPECIAL_EAT_GROUPS = {
    "C6H5",
    "CATALYST",
    "BUFFER",
    "HOT",
    "COOH",
    "SO3H",
    "NO2",
    "CN",
    "C2H3",
    "IPR",
    "TBU",
    "PO3H2",
}

PRETTY_GROUP_LABELS: dict[str, str] = {
    "CH3": "CH₃",
    "C2H5": "C₂H₅",
    "C3H7": "C₃H₇",
    "NH2": "NH₂",
    "SO3H": "SO₃H",
    "NO2": "NO₂",
    "C2H3": "C₂H₃",
    "PO3H2": "PO₃H₂",
}


def label_color(rgb: RGB) -> RGB:
    """按背景亮度选深色或浅色文字，保证标签可读。"""
    lum = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
    return (16, 22, 30) if lum >= 140 else (246, 250, 255)


def hex_points(cx: float, cy: float, radius: float) -> list[tuple[float, float]]:
    return [
        (
            cx + radius * math.cos(math.pi / 6 + k * math.pi / 3),
            cy + radius * math.sin(math.pi / 6 + k * math.pi / 3),
        )
        for k in range(6)
    ]


class GameScene(Scene):
    def __init__(self, app: Any) -> None:
        super().__init__(app)
        display = app.settings["display"]
        self.settings = app.settings
        self.width = int(display["width"])
        self.height = int(display["height"])
        self.cell = int(display["cell"])
        self.cols = int(display["cols"])
        self.rows = int(display["rows"])
        self.hud_h = int(display["hud_height"])
        self.field_x = int(display["field_x"])
        self.field_y = int(display["field_y"])
        self.field_w = self.cols * self.cell
        self.field_h = self.rows * self.cell
        self.pad = 12
        self.field_surface = pygame.Surface(
            (self.field_w + 2 * self.pad, self.field_h + 2 * self.pad), pygame.SRCALPHA
        )

        self.model: GameModel | None = None
        self.paused = False
        self.floats: list[dict[str, Any]] = []
        self.shake = 0.0
        self.fx_time = 0.0
        self.flash = 0.0
        self.flash_total = 0.0
        self.result_delay = 0.65
        self._finish_timer = 0.0
        self._mouse_active = 0.0

        cx = self.width // 2
        self.pause_buttons = [
            ui.Button(
                (cx - 170, 292, 340, 50),
                text_key="pause.resume",
                action=self._resume,
                primary=True,
                size=21,
            ),
            ui.Button(
                (cx - 170, 352, 340, 46),
                text_key="pause.restart",
                action=self._restart,
                size=20,
            ),
            ui.Button(
                (cx - 170, 406, 340, 46),
                text_key="pause.end",
                action=self._settle_now,
                size=20,
            ),
            ui.Button(
                (cx - 170, 460, 340, 46),
                text_key="pause.menu",
                action=self._back_to_menu,
                size=18,
            ),
        ]

    # ------------------------------------------------------------------ 进入 / 动作

    def on_enter(self, **kwargs: Any) -> None:
        settings = self.app.settings
        profile = self.app.profile
        initial_length = kwargs.get("initial_length")
        injected_group = kwargs.get("injected_group")
        if initial_length is None:
            initial_length = profile.get(
                "initial_length", settings["gameplay"]["initial_length"]
            )
        if injected_group is None:
            injected_group = profile.get("injected_group", "none")
        if kwargs.get("result_delay") is not None:
            self.result_delay = float(kwargs["result_delay"])
        self.model = GameModel(
            settings,
            initial_length=int(initial_length),
            injected_group=str(injected_group),
        )
        self.paused = False
        self.floats = []
        self.shake = 0.0
        self.flash = 0.0
        self.flash_total = 0.0
        self._finish_timer = 0.0
        self._mouse_active = 0.0
        self.app.bg_temp = self.model.temp
        for button in self.pause_buttons:
            button.hovered = False

    def _resume(self) -> None:
        self.paused = False
        self.app.audio.play("pause")

    def _restart(self) -> None:
        self.app.audio.play("click")
        self.app.start_game()

    def _settle_now(self) -> None:
        self.app.audio.play("click")
        if self.model is not None:
            self.app.settle_game(self.model, save=True)

    def _back_to_menu(self) -> None:
        self.app.audio.play("click")
        self.app.switch("menu")

    def _toggle_pause(self) -> None:
        self.paused = not self.paused
        self.app.audio.play("pause")

    # ------------------------------------------------------------------ 事件

    def handle_event(self, event: pygame.event.Event) -> None:
        model = self.model
        if model is None:
            return
        if model.state == "game_over":
            return

        if event.type == pygame.KEYDOWN:
            if self.paused:
                if event.key in KEY_PAUSE:
                    self._toggle_pause()
                elif event.key == pygame.K_r:
                    self._restart()
                elif event.key == pygame.K_e:
                    self._settle_now()
                return
            if model.state == "win_pending":
                if event.key in KEY_CONFIRM:
                    model.continue_endless()
                    self.app.audio.play("click")
                elif event.key == pygame.K_e:
                    self._settle_now()
                return
            # running
            if event.key in (pygame.K_UP, pygame.K_w):
                model.queue_direction(0, -1)
            elif event.key in (pygame.K_DOWN, pygame.K_s):
                model.queue_direction(0, 1)
            elif event.key in (pygame.K_LEFT, pygame.K_a):
                model.queue_direction(-1, 0)
            elif event.key in (pygame.K_RIGHT, pygame.K_d):
                model.queue_direction(1, 0)
            elif event.key in KEY_PAUSE:
                self._toggle_pause()
            return

        if event.type == pygame.MOUSEMOTION:
            if self.paused:
                for button in self.pause_buttons:
                    button.handle_event(event)
            elif event.rel != (0, 0):
                self._mouse_active = 1.6
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self.paused:
            for button in self.pause_buttons:
                if button.handle_event(event):
                    return

    # ------------------------------------------------------------------ 每帧更新

    def update(self, dt: float) -> None:
        model = self.model
        if model is None:
            return
        state = model.state
        if state == "game_over":
            self.fx_time += dt
            self.shake = max(0.0, self.shake - dt * 1.8)
            self.flash = max(0.0, self.flash - dt)
            self._update_floats(dt)
            self._finish_timer -= dt
            if self._finish_timer <= 0.0:
                self.app.settle_game(model, save=True)
            return
        if self.paused:
            return
        self.fx_time += dt
        self.shake = max(0.0, self.shake - dt * 1.8)
        self.flash = max(0.0, self.flash - dt)
        self._update_floats(dt)
        if state == "running":
            self._mouse_active = max(0.0, self._mouse_active - dt)
            self._poll_continuous_input()
            model.update(dt)
            self._handle_events(model.pop_events())
            self.app.bg_temp = model.temp

    def _poll_continuous_input(self) -> None:
        model = self.model
        if model is None:
            return
        if self._mouse_active > 0.0:
            mx, my = pygame.mouse.get_pos()
            head_px = self.field_x + (model.head.x + 0.5) * self.cell
            head_py = self.field_y + (model.head.y + 0.5) * self.cell
            dx = mx - head_px
            dy = my - head_py
            if abs(dx) > 16 or abs(dy) > 16:
                if abs(dx) >= abs(dy):
                    model.queue_direction(1 if dx > 0 else -1, 0)
                else:
                    model.queue_direction(0, 1 if dy > 0 else -1)
        try:
            if pygame.joystick.get_init() and pygame.joystick.get_count() > 0:
                joy = pygame.joystick.Joystick(0)
                ax, ay = joy.get_axis(0), joy.get_axis(1)
                if abs(ax) > 0.5 or abs(ay) > 0.5:
                    if abs(ax) >= abs(ay):
                        model.queue_direction(1 if ax > 0 else -1, 0)
                    else:
                        model.queue_direction(0, 1 if ay > 0 else -1)
        except pygame.error:
            pass

    # ------------------------------------------------------------------ 事件→音效/飘字

    def _add_float(
        self,
        text: str,
        gx: float,
        gy: float,
        color: RGB,
        size: int = 20,
        dy: float = -34.0,
    ) -> None:
        px = self.field_x + (float(gx) + 0.5) * self.cell
        py = self.field_y + (float(gy) + 0.5) * self.cell - 6.0
        self.floats.append(
            {
                "text": text,
                "x": px,
                "y": py,
                "color": color,
                "size": size,
                "ttl": 1.2,
                "total": 1.2,
                "dy": dy,
            }
        )
        if len(self.floats) > 24:
            self.floats = self.floats[-24:]

    def _update_floats(self, dt: float) -> None:
        kept = []
        for item in self.floats:
            item["ttl"] -= dt
            item["y"] += item["dy"] * dt
            if item["ttl"] > 0.0:
                kept.append(item)
        self.floats = kept

    def _handle_events(self, events: list[dict[str, Any]]) -> None:
        model = self.model
        if model is None:
            return
        tr = self.app.tr
        audio = self.app.audio
        head = model.head
        groups = self.app.settings["groups"]
        for ev in events:
            kind = ev["kind"]
            if kind == "eat":
                group = ev["group"]
                gdef = groups.get(group, {})
                color = chem.lighten(tuple(gdef.get("color", (200, 220, 240))), 0.25)
                if int(ev.get("mult", 1)) > 1:
                    text = tr.t("ev.eat_mult", score=ev["score"], mult=ev["mult"])
                else:
                    text = tr.t("ev.eat", score=ev["score"])
                self._add_float(text, ev["x"], ev["y"], color, size=22)
                special = group in SPECIAL_EAT_GROUPS or int(gdef.get("score", 1)) >= 2
                audio.play("eat_special" if special else "eat")
            elif kind == "speed_up":
                self._add_float(
                    tr.t("ev.speed_up"), head.x, head.y, (255, 230, 130), size=20
                )
                audio.play("click")
            elif kind == "truncate":
                tier = int(ev["tier"])
                key = "ev.truncate" if tier == 1 else "ev.truncate2"
                color = (255, 170, 90) if tier == 1 else (255, 110, 90)
                self._add_float(
                    tr.t(key, removed=ev["removed"]),
                    head.x,
                    head.y,
                    color,
                    size=24,
                )
                audio.play("truncate")
                self.shake = max(self.shake, 0.18 if tier == 1 else 0.32)
            elif kind == "consume_start":
                if ev.get("source") == "cl2":
                    self._add_float(
                        tr.t("ev.consume_cl2"),
                        head.x,
                        head.y,
                        (200, 236, 120),
                        size=20,
                    )
                else:
                    self._add_float(
                        tr.t("ev.consume_start"),
                        head.x,
                        head.y,
                        (255, 130, 100),
                        size=20,
                    )
            elif kind == "consume_end":
                self._add_float(
                    tr.t("ev.consume_end"), head.x, head.y, (150, 235, 170), size=20
                )
            elif kind == "shield_block":
                self._add_float(
                    tr.t("ev.shield_block"), head.x, head.y, (150, 240, 180), size=22
                )
                audio.play("shield")
                self.shake = max(self.shake, 0.12)
            elif kind == "shield":
                self._add_float(
                    tr.t("ev.shield"), head.x, head.y, (150, 240, 180), size=20
                )
                audio.play("shield")
            elif kind == "catalyst":
                self._add_float(
                    tr.t("ev.catalyst"), head.x, head.y, (255, 222, 100), size=20
                )
                audio.play("catalyst")
            elif kind == "node":
                self._add_float(
                    tr.t("ev.node"), head.x, head.y, (140, 225, 255), size=22
                )
                audio.play("node")
            elif kind == "explode":
                source = str(ev.get("source", "hf"))
                key, color = EXPLODE_TEXT.get(source, EXPLODE_TEXT["hf"])
                self._add_float(tr.t(key), ev["x"], ev["y"], color, size=24)
                audio.play("explode")
                self.shake = max(self.shake, 0.45)
            elif kind == "gas":
                gas = str(ev.get("gas", "cl2"))
                key, color = GAS_TEXT.get(gas, GAS_TEXT["cl2"])
                self._add_float(tr.t(key), ev["x"], ev["y"], color, size=22)
                if gas == "o2":
                    audio.play("node")
                elif gas == "smoke":
                    audio.play("click")
                else:
                    audio.play("truncate")
                self.shake = max(self.shake, 0.10)
            elif kind == "fire":
                self._add_float(
                    tr.t("ev.fire"),
                    ev["x"],
                    ev["y"],
                    (255, 152, 74),
                    size=22,
                )
                audio.play("truncate")
                self.shake = max(self.shake, 0.14)
            elif kind == "flash":
                ttl = max(0.05, float(ev.get("ttl", 0.9)))
                self.flash = ttl
                self.flash_total = ttl
                self._add_float(
                    tr.t("ev.flash"),
                    ev["x"],
                    ev["y"],
                    (240, 248, 255),
                    size=24,
                )
                audio.play("explode")
                self.shake = max(self.shake, 0.30)
            elif kind == "burn":
                self._add_float(
                    tr.t("ev.burn", amount=ev.get("amount", 1)),
                    ev["x"],
                    ev["y"],
                    (255, 160, 108),
                    size=20,
                )
                audio.play("truncate")
                self.shake = max(self.shake, 0.14)
            elif kind == "cleave":
                text = f"{tr.t('ev.cleave', amount=ev['amount'])} +{ev['score']}"
                self._add_float(text, ev["x"], ev["y"], (130, 242, 222), size=24)
                audio.play("eat_special")
                self.shake = max(self.shake, 0.16)
            elif kind == "opponent_hit":
                self._add_float(
                    tr.t("ev.opponent_hit"),
                    ev.get("x", head.x),
                    ev.get("y", head.y),
                    (255, 160, 120),
                    size=20,
                )
            elif kind == "steric":
                self._add_float(
                    tr.t("ev.steric", amount=ev["amount"]),
                    head.x,
                    head.y,
                    (255, 190, 120),
                    size=20,
                )
                audio.play("truncate")
            elif kind == "opponent_spawn":
                self._add_float(
                    tr.t("ev.opponent_spawn"),
                    ev.get("x", head.x),
                    ev.get("y", head.y),
                    (200, 222, 255),
                    size=20,
                )
                audio.play("pause")
            elif kind == "win":
                audio.play("win")
            elif kind == "game_over":
                audio.play("lose")
                self.shake = 0.5
                self._finish_timer = self.result_delay

    # ------------------------------------------------------------------ 场地绘制

    def _cc(self, gx: float, gy: float) -> tuple[float, float]:
        """网格坐标（整数为格位，可为浮点）→ 场地画布像素坐标（含 pad）。"""
        return (
            self.pad + (float(gx) + 0.5) * self.cell,
            self.pad + (float(gy) + 0.5) * self.cell,
        )

    def _skin(self) -> tuple[str, RGB]:
        skin_id = str(self.app.profile.get("skin", "graphite"))
        skin = chem.SKIN_BY_ID.get(skin_id) or chem.SKINS[0]
        return str(skin["id"]), tuple(skin["color"])  # type: ignore[return-value]

    def _skin_color(self) -> RGB:
        return self._skin()[1]

    @staticmethod
    def _draw_dashed_line(
        surface: pygame.Surface,
        start: tuple[int, int],
        end: tuple[int, int],
        color: tuple[int, int, int, int],
        dash: float = 9.0,
        gap: float = 7.0,
        width: int = 2,
    ) -> None:
        x1, y1 = start
        x2, y2 = end
        dist = math.hypot(x2 - x1, y2 - y1)
        if dist < 1.0:
            return
        ux, uy = (x2 - x1) / dist, (y2 - y1) / dist
        pos = 0.0
        while pos < dist:
            stop = min(dist, pos + dash)
            pygame.draw.line(
                surface,
                color,
                (int(x1 + ux * pos), int(y1 + uy * pos)),
                (int(x1 + ux * stop), int(y1 + uy * stop)),
                width,
            )
            pos += dash + gap

    def _render_field(self) -> None:
        field = self.field_surface
        field.fill((0, 0, 0, 0))
        model = self.model
        if model is None:
            return
        pad, cell = self.pad, self.cell
        settings = self.app.settings

        # 网格与场地边框
        for c in range(self.cols + 1):
            x = pad + c * cell
            pygame.draw.line(
                field, (210, 230, 250, 16), (x, pad), (x, pad + self.field_h)
            )
        for r in range(self.rows + 1):
            y = pad + r * cell
            pygame.draw.line(
                field, (210, 230, 250, 16), (pad, y), (pad + self.field_w, y)
            )
        pygame.draw.rect(
            field,
            (160, 205, 240, 95),
            pygame.Rect(pad - 5, pad - 5, self.field_w + 10, self.field_h + 10),
            width=2,
            border_radius=18,
        )

        self._draw_fires(field, model)
        self._draw_node(field, model)
        self._draw_strongs(field, model, settings)
        self._draw_foods(field, model, settings)
        self._draw_fh_pairs(field, model, settings)
        self._draw_hazards(field, model)
        self._draw_opponents(field, model)
        self._draw_snake(field, model, settings)
        self._draw_clouds(field, model)
        self._draw_explosions(field, model)

    # ------------------------------------------------------------ 节点 / 食物 / 强基团

    def _draw_node(self, field: pygame.Surface, model: GameModel) -> None:
        if model.node is None:
            return
        cx, cy = self._cc(model.node.x, model.node.y)
        cx_i, cy_i = int(cx), int(cy)
        pulse = 0.5 + 0.5 * math.sin(self.fx_time * 4.0)
        radius = self.cell * 0.44
        pts = hex_points(cx, cy, radius)
        pygame.draw.polygon(field, (22, 76, 104, 228), pts)
        pygame.draw.polygon(field, (120, 228, 255, int(170 + 70 * pulse)), pts, 2)
        col = (212, 246, 255)
        pygame.draw.line(field, col, (cx_i, cy_i - 9), (cx_i, cy_i + 8), 3)
        pygame.draw.line(field, col, (cx_i - 6, cy_i + 1), (cx_i, cy_i + 8), 3)
        pygame.draw.line(field, col, (cx_i + 6, cy_i + 1), (cx_i, cy_i + 8), 3)
        # 小雪花点装饰
        for dx, dy in ((-10, -9), (10, -9), (-11, 6), (11, 6)):
            pygame.draw.circle(field, (170, 236, 255, 180), (cx_i + dx, cy_i + dy), 2)

    def _draw_strongs(
        self, field: pygame.Surface, model: GameModel, settings: dict[str, Any]
    ) -> None:
        for item in model.strongs:
            sdef = settings["strongs"][item.type_id]
            color: RGB = tuple(sdef["color"])  # type: ignore[assignment]
            cx, cy = self._cc(item.x, item.y)
            cx_i, cy_i = int(cx), int(cy)
            size = int(self.cell * 0.82)
            rect = pygame.Rect(0, 0, size, size)
            rect.center = (cx_i, cy_i)
            pygame.draw.rect(
                field, chem.darken(color, 0.5), rect.inflate(6, 6), border_radius=10
            )
            fill = chem.darken(color, 0.88)
            pygame.draw.rect(field, fill, rect, border_radius=8)
            pygame.draw.rect(field, color, rect, width=2, border_radius=8)
            if int(sdef.get("tier", 1)) >= 2:
                pulse = 0.5 + 0.5 * math.sin(self.fx_time * 7.0)
                pygame.draw.rect(
                    field,
                    (255, 86, 72, int(110 + 130 * pulse)),
                    rect.inflate(12, 12),
                    width=2,
                    border_radius=12,
                )
            label = str(sdef["label"])
            ui.draw_text(
                field,
                label,
                16 if len(label) <= 1 else 13,
                label_color(fill),
                (cx_i, cy_i),
                anchor="center",
                bold=True,
                shadow=False,
            )

    def _draw_foods(
        self, field: pygame.Surface, model: GameModel, settings: dict[str, Any]
    ) -> None:
        groups = settings["groups"]
        pulse = 0.5 + 0.5 * math.sin(self.fx_time * 5.0)
        for item in model.foods:
            gdef = groups[item.type_id]
            color: RGB = tuple(gdef["color"])  # type: ignore[assignment]
            cx, cy = self._cc(item.x, item.y)
            cx_i, cy_i = int(cx), int(cy)
            radius = self.cell * 0.38
            label = str(gdef["label"])
            if gdef.get("attach") == "effect":
                pts = [
                    (cx, cy - radius),
                    (cx + radius, cy),
                    (cx, cy + radius),
                    (cx - radius, cy),
                ]
                outer = [
                    (cx, cy - radius - 3),
                    (cx + radius + 3, cy),
                    (cx, cy + radius + 3),
                    (cx - radius - 3, cy),
                ]
                halo = chem.lighten(color, 0.35)
                halo_r = radius + 6 + 2 * pulse
                halo_pts = [
                    (cx, cy - halo_r),
                    (cx + halo_r, cy),
                    (cx, cy + halo_r),
                    (cx - halo_r, cy),
                ]
                pygame.draw.polygon(field, (*halo, 55), halo_pts)
                pygame.draw.polygon(field, chem.darken(color, 0.5), outer)
                pygame.draw.polygon(field, color, pts)
                pygame.draw.polygon(field, chem.lighten(color, 0.5), pts, 2)
                ui.draw_text(
                    field,
                    label,
                    11 if len(label) <= 3 else 10,
                    label_color(color),
                    (cx_i, cy_i),
                    anchor="center",
                    bold=True,
                    shadow=False,
                )
            else:
                radius = self.cell * 0.45
                r = int(round(radius))
                # 柔光垫底
                pygame.draw.circle(
                    field, (*chem.lighten(color, 0.25), 42), (cx_i, cy_i), r + 4
                )
                draw_sphere(field, (cx, cy), radius, color)
                pygame.draw.circle(
                    field, chem.lighten(color, 0.55), (cx_i, cy_i), r + 1, 2
                )
                label = PRETTY_GROUP_LABELS.get(label, label)
                if len(label) <= 2:
                    font_size = 13
                elif len(label) == 3:
                    font_size = 11
                elif len(label) == 4:
                    font_size = 9
                else:
                    font_size = 7
                ui.draw_text(
                    field,
                    label,
                    font_size,
                    label_color(color),
                    (cx_i, cy_i + 1),
                    anchor="center",
                    bold=True,
                    shadow=False,
                )

    # ------------------------------------------------------------ 成对反应物

    def _draw_fh_pairs(
        self, field: pygame.Surface, model: GameModel, settings: dict[str, Any]
    ) -> None:
        kinds = settings["fh"]["kinds"]
        for pair in model.fh_pairs:
            kcfg = kinds.get(pair.kind, kinds.get("hf", {}))
            fuse_time = max(1e-6, float(kcfg.get("fuse_time", 0.5)))
            mode = str(kcfg.get("mode", "explosion"))
            a_raw = str(kcfg.get("a", "F"))
            b_raw = str(kcfg.get("b", "H"))
            fx, fy = self._cc(pair.fx, pair.fy)
            hx, hy = self._cc(pair.hx, pair.hy)
            mid_x, mid_y = (fx + hx) / 2.0, (fy + hy) / 2.0
            if pair.fuse < 0.0:
                tie_col = (
                    (206, 234, 132, 170) if mode == "gas" else (235, 244, 252, 150)
                )
                self._draw_dashed_line(
                    field, (int(fx), int(fy)), (int(hx), int(hy)), tie_col
                )
            else:
                progress = 1.0 - max(0.0, pair.fuse) / fuse_time
                flicker = 0.5 + 0.5 * math.sin(self.fx_time * 24.0)
                radius = int(12 + 24 * flicker + 16 * progress)
                if mode == "gas":
                    ring_col = (190, 236, 100, 190)
                    core_col = (224, 246, 140, 150)
                else:
                    ring_col = (255, 96, 72, 180)
                    core_col = (255, 190, 120, 150)
                pygame.draw.circle(field, ring_col, (int(mid_x), int(mid_y)), radius, 3)
                pygame.draw.circle(
                    field, core_col, (int(mid_x), int(mid_y)), max(3, radius // 3)
                )
            for bx, by, raw in ((fx, fy, a_raw), (hx, hy, b_raw)):
                label = FORMULA_LABELS.get(raw, raw)
                if raw in settings["strongs"]:
                    fill: RGB = tuple(settings["strongs"][raw]["color"])  # type: ignore[assignment]
                else:
                    fill = chem.HAZARD_COLORS.get(raw, (214, 222, 232))
                bx_i, by_i = int(bx), int(by)
                br = 13 if len(label) <= 2 else 16
                pygame.draw.circle(field, (10, 16, 26, 235), (bx_i, by_i), br + 2)
                pygame.draw.circle(field, fill, (bx_i, by_i), br)
                pygame.draw.circle(field, (255, 255, 255, 225), (bx_i, by_i), br, 2)
                font_size = 14 if len(label) <= 2 else (11 if len(label) <= 3 else 10)
                ui.draw_text(
                    field,
                    label,
                    font_size,
                    label_color(fill),
                    (bx_i, by_i),
                    anchor="center",
                    bold=True,
                    shadow=False,
                )

    # ------------------------------------------------------------ 危险品

    def _hazard_cycle(self, kind: str) -> float:
        hz = self.app.settings["hazards"]
        if kind == "alkali":
            return float(hz["alkali"]["warning"])
        if kind == "mg":
            return float(hz["mg"]["warning"])
        if kind == "p4":
            return float(hz["p4"]["fuse"])
        if kind == "na2o2":
            return float(hz["na2o2"]["warning"])
        if kind == "ng":
            return float(hz["ng"]["fuse"])
        return 1.0

    def _draw_hazards(self, field: pygame.Surface, model: GameModel) -> None:
        pulse = 0.5 + 0.5 * math.sin(self.fx_time * 6.0)
        for hazard in model.hazards:
            color = chem.HAZARD_COLORS.get(hazard.type_id, (222, 228, 238))
            cx, cy = self._cc(hazard.x, hazard.y)
            cx_i, cy_i = int(cx), int(cy)
            label = HAZARD_LABELS.get(hazard.type_id, hazard.type_id)
            badge_r = 17 if len(label) <= 4 else 18
            if hazard.timer >= 0.0:
                cycle = max(1e-6, self._hazard_cycle(hazard.kind))
                ratio = max(0.0, min(1.0, hazard.timer / cycle))
                pygame.draw.circle(field, (255, 120, 70), (cx_i, cy_i), badge_r + 6, 2)
                arc_r = badge_r + 9
                rect = pygame.Rect(cx_i - arc_r, cy_i - arc_r, 2 * arc_r, 2 * arc_r)
                end = -math.pi / 2 + math.tau * ratio
                pygame.draw.arc(
                    field,
                    (255, 222, 130),
                    rect,
                    -math.pi / 2,
                    max(-math.pi / 2 + 0.02, end),
                    3,
                )
            elif hazard.kind == "ng":
                # 已进入近炸引信范围前的警戒圈（接触/靠近触发）
                ring = chem.lerp_color((255, 104, 86), (255, 196, 150), pulse)
                radius = badge_r + 4 + int(3 * pulse)
                pygame.draw.circle(field, ring, (cx_i, cy_i), radius, 2)
                pygame.draw.circle(field, (255, 130, 96, 60), (cx_i, cy_i), radius)
            elif hazard.kind in ("p4", "mn2o7", "cro3"):
                ring = chem.lerp_color(chem.darken(color, 0.85), (255, 232, 176), pulse)
                pygame.draw.circle(
                    field, ring, (cx_i, cy_i), badge_r + 4 + int(2 * pulse), 2
                )
            fill = chem.darken(color, 0.82)
            pygame.draw.circle(field, (10, 16, 26), (cx_i, cy_i), badge_r + 2)
            pygame.draw.circle(field, fill, (cx_i, cy_i), badge_r)
            pygame.draw.circle(field, color, (cx_i, cy_i), badge_r, 2)
            font_size = (
                13
                if len(label) <= 2
                else (12 if len(label) == 3 else (11 if len(label) == 4 else 10))
            )
            ui.draw_text(
                field,
                label,
                font_size,
                label_color(fill),
                (cx_i, cy_i),
                anchor="center",
                bold=True,
                shadow=False,
            )

    # ------------------------------------------------------------ 离子对手蛇

    def _draw_opponents(self, field: pygame.Surface, model: GameModel) -> None:
        interval = max(1e-6, float(self.app.settings["opponent"]["move_interval"]))
        pulse = 0.5 + 0.5 * math.sin(self.fx_time * 8.0)
        for opponent in model.opponents:
            cells = opponent.cells
            n = len(cells)
            if n == 0:
                continue
            t = max(0.0, min(1.0, float(opponent.move_acc) / interval))
            dx, dy = opponent.direction
            hx0, hy0 = cells[0]
            tx, ty = hx0 + dx, hy0 + dy
            if not (0 <= tx < self.cols and 0 <= ty < self.rows):
                tx, ty = hx0, hy0
                t = 0.0
            pts = [self._cc(hx0 + (tx - hx0) * t, hy0 + (ty - hy0) * t)]
            for i in range(1, n):
                sx, sy = cells[i]
                px, py = cells[i - 1]
                pts.append(self._cc(sx + (px - sx) * t, sy + (py - sy) * t))
            ions = opponent.ions

            # 球棍骨架
            for i in range(n - 2, -1, -1):
                draw_bond(field, pts[i], pts[i + 1], (140, 154, 180), width=7)

            # 弱键高亮：强氧化性离子之前的键（玩家蛇头穿过此处即可剪断夺取尾段）
            for idx in range(1, n):
                ion_id = ions[idx] if idx < len(ions) else ""
                if not chem.OPPONENT_IONS.get(ion_id, {}).get("strong"):
                    continue
                a = pts[idx - 1]
                b = pts[idx]
                bright = chem.lerp_color((255, 198, 84), (255, 250, 214), pulse)
                pygame.draw.line(
                    field,
                    (255, 150, 60),
                    (int(a[0]), int(a[1])),
                    (int(b[0]), int(b[1])),
                    11,
                )
                pygame.draw.line(
                    field,
                    bright,
                    (int(a[0]), int(a[1])),
                    (int(b[0]), int(b[1])),
                    5,
                )
                mx, my = (a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0
                pygame.draw.circle(
                    field, bright, (int(mx), int(my)), int(7 + 2 * pulse), 2
                )

            # 离子球（尾→头，头部覆盖在最上层）
            for i in range(n - 1, -1, -1):
                ion_id = ions[i] if i < len(ions) else "Na"
                idef = chem.OPPONENT_IONS.get(ion_id, chem.OPPONENT_IONS["Na"])
                color: RGB = tuple(idef["color"])  # type: ignore[assignment]
                strong = bool(idef.get("strong"))
                if i == 0:
                    r = self.cell * 0.38
                elif strong:
                    r = self.cell * 0.37
                else:
                    r = self.cell * 0.34
                draw_sphere(field, pts[i], r, color)
                px_i, py_i = int(round(pts[i][0])), int(round(pts[i][1]))
                if strong:
                    pygame.draw.circle(
                        field,
                        chem.lighten(color, 0.55),
                        (px_i, py_i),
                        int(round(r)) + 2,
                        2,
                    )
                symbol = str(idef["symbol"])
                ui.draw_text(
                    field,
                    symbol,
                    12 if len(symbol) <= 2 else 10,
                    label_color(color),
                    (px_i, py_i),
                    anchor="center",
                    bold=True,
                    shadow=False,
                )

            # 头部双眼
            hx, hy = pts[0]
            px, py = -dy, dx
            for side_sign in (-1, 1):
                ex = int(hx + dx * 6.5 + px * 6.5 * side_sign)
                ey = int(hy + dy * 6.5 + py * 6.5 * side_sign)
                pygame.draw.circle(field, (16, 22, 32), (ex, ey), 3)
                pygame.draw.circle(field, (255, 255, 255), (ex - 1, ey - 1), 1)

    # ------------------------------------------------------------ 玩家碳链

    def _snake_points(self, model: GameModel) -> list[tuple[float, float]]:
        segments = model.segments
        n = len(segments)
        t = max(0.0, min(1.0, float(model.move_acc)))
        dx, dy = model.direction
        hx, hy = segments[0].x, segments[0].y
        tx, ty = hx + dx, hy + dy
        if model.state == "game_over" or not (
            0 <= tx < self.cols and 0 <= ty < self.rows
        ):
            tx, ty, t_head = hx, hy, 0.0
        else:
            t_head = t
        pts = [self._cc(hx + (tx - hx) * t_head, hy + (ty - hy) * t_head)]
        for i in range(1, n):
            sx, sy = segments[i].x, segments[i].y
            px, py = segments[i - 1].x, segments[i - 1].y
            pts.append(self._cc(sx + (px - sx) * t, sy + (py - sy) * t))
        return pts

    def _atom_radius(self, i: int, n: int) -> float:
        ratio = i / max(1, n - 1)
        return self.cell * 0.40 * (1.0 - 0.28 * ratio)

    @staticmethod
    def _segment_crowded(
        segments: list[Any],
        i: int,
        groups: dict[str, Any],
        threshold: float,
    ) -> bool:
        seg = segments[i]
        if not seg.group:
            return False
        gdef = groups.get(seg.group, {})
        if gdef.get("attach") != "side":
            return False
        steric = float(gdef.get("steric", 0))
        for j in (i - 1, i + 1):
            if not (0 <= j < len(segments)):
                continue
            other = segments[j].group
            if not other or other not in groups:
                continue
            odef = groups[other]
            if odef.get("attach") != "side":
                continue
            if steric + float(odef.get("steric", 0)) >= threshold:
                return True
        return False

    def _draw_snake(
        self, field: pygame.Surface, model: GameModel, settings: dict[str, Any]
    ) -> None:
        groups = settings["groups"]
        threshold = float(settings["steric"]["crowd_threshold"])
        skin_id, skin_color = self._skin()
        segments = model.segments
        n = len(segments)
        pts = self._snake_points(model)
        consuming = model.consuming_timer > 0.0
        consume_pulse = 0.5 + 0.5 * math.sin(self.fx_time * 10.0)

        def tint(col: RGB, amount: float) -> RGB:
            if consuming:
                return chem.lerp_color(col, (255, 100, 74), amount)
            return col

        # 1) 球棍键（连接每一对相邻节段，含头-颈）
        for i in range(n - 2, -1, -1):
            ratio = i / max(1, n - 1)
            bond_color = chem.lerp_color(skin_color, (232, 240, 252), 0.45)
            bond_color = chem.lerp_color(
                bond_color, chem.darken(bond_color, 0.52), 0.38 * ratio
            )
            bond_color = tint(bond_color, 0.40)
            width = max(5, int(round(self.cell * (0.28 - 0.09 * ratio))))
            draw_bond(field, pts[i], pts[i + 1], bond_color, width=width)

        # 2) 身体原子球（由尾至颈绘制，尾端渐细）
        for i in range(n - 1, 0, -1):
            ratio = i / max(1, n - 1)
            atom_col = chem.lerp_color(skin_color, (232, 240, 252), 0.06 + 0.20 * ratio)
            atom_col = tint(atom_col, 0.30 + 0.24 * consume_pulse)
            draw_sphere(field, pts[i], self._atom_radius(i, n), atom_col)
            seg = segments[i]
            group = seg.group
            if group and group in groups:
                gdef = groups[group]
                if gdef.get("attach") == "main":
                    gcolor: RGB = tuple(gdef["color"])  # type: ignore[assignment]
                    raw_label = str(gdef["label"])
                    glabel = PRETTY_GROUP_LABELS.get(raw_label, raw_label)
                    cxi, cyi = int(round(pts[i][0])), int(round(pts[i][1]))
                    r_atom = int(round(self._atom_radius(i, n)))
                    pygame.draw.circle(field, gcolor, (cxi, cyi), r_atom + 1, 2)
                    if len(glabel) <= 2:
                        gfont = 10
                    elif len(glabel) == 3:
                        gfont = 9
                    else:
                        gfont = 8
                    ui.draw_text(
                        field,
                        glabel,
                        gfont,
                        label_color(atom_col),
                        (cxi, cyi),
                        anchor="center",
                        bold=True,
                    )

        # 3) 侧链基团：垂直于链方向向两侧空间外伸的三维球簇
        group_r = max(6.0, self.cell * 0.24)
        for i in range(1, n):
            seg = segments[i]
            group = seg.group
            if not group or group not in groups:
                continue
            gdef = groups[group]
            if gdef.get("attach") != "side":
                continue
            gcolor = tuple(gdef["color"])  # type: ignore[assignment]
            ahead = pts[i - 1]
            behind = pts[i + 1] if i + 1 < n else pts[i]
            tx = ahead[0] - behind[0]
            ty = ahead[1] - behind[1]
            tlen = math.hypot(tx, ty)
            if tlen < 1e-3:
                tx, ty = float(model.direction[0]), float(model.direction[1])
            else:
                tx /= tlen
                ty /= tlen
            perp_x, perp_y = -ty, tx
            side_sign = 1 if i % 2 else -1
            base_r = self._atom_radius(i, n)
            offset = base_r + group_r + 2.0
            ax = pts[i][0] + perp_x * side_sign * offset
            ay = pts[i][1] + perp_y * side_sign * offset
            crowded_here = self._segment_crowded(segments, i, groups, threshold)
            draw_bond(field, pts[i], (ax, ay), chem.darken(gcolor, 0.52), width=4)
            draw_group_branch(
                field,
                (ax, ay),
                (perp_x * side_sign, perp_y * side_sign),
                group_r,
                group,
                gcolor,
                crowded=crowded_here,
                pulse=0.5 + 0.5 * math.sin(self.fx_time * 10.0),
            )

        # 4) 蛇头：分子空间填充模型，随朝向旋转
        head_x, head_y = pts[0]
        hx_i, hy_i = int(round(head_x)), int(round(head_y))
        if model.shield:
            ring_size = self.cell * 3
            c = ring_size // 2
            ring = pygame.Surface((ring_size, ring_size), pygame.SRCALPHA)
            pygame.draw.circle(ring, (140, 240, 175, 55), (c, c), int(self.cell * 0.95))
            pygame.draw.circle(
                ring, (150, 245, 185, 225), (c, c), int(self.cell * 0.95), 3
            )
            field.blit(ring, (hx_i - c, hy_i - c))
        outline: RGB | None = None
        if model.catalyst_timer > 0.0:
            pulse = 0.5 + 0.5 * math.sin(self.fx_time * 8.0)
            outline = chem.lerp_color((255, 214, 90), (255, 250, 210), pulse)
        elif consuming:
            outline = (255, 110, 80)
        head_size = int(round(self.cell * 1.75))
        draw_molecule_head(
            field,
            (head_x, head_y),
            head_size,
            skin_id,
            skin_color,
            direction=model.direction,
            outline=outline,
            time=self.fx_time,
        )

    # ------------------------------------------------------------ 火焰 / 气云 / 爆炸

    def _draw_fires(self, field: pygame.Surface, model: GameModel) -> None:
        for fire in model.fires:
            strength = max(0.0, min(1.0, fire.ttl / 0.55))
            if strength <= 0.02:
                continue
            cx, cy = self._cc(fire.x, fire.y)
            radius_px = max(6.0, fire.radius * self.cell)
            side = int(radius_px * 2) + 10
            glow = pygame.Surface((side, side), pygame.SRCALPHA)
            gc = side // 2
            flick = self.fx_time * 11.0
            layers = (
                (1.00, (255, 92, 40), 74, 0.0),
                (0.74, (255, 148, 52), 104, 1.7),
                (0.46, (255, 218, 114), 150, 3.1),
                (0.24, (255, 246, 196), 176, 4.4),
            )
            for k, col, alpha, phase in layers:
                rx = int(radius_px * k * (0.94 + 0.07 * math.sin(flick + phase)))
                ry = int(radius_px * k * (0.90 + 0.09 * math.cos(flick * 0.9 + phase)))
                if rx > 1 and ry > 1:
                    pygame.draw.ellipse(
                        glow,
                        (*col, int(alpha * strength)),
                        pygame.Rect(gc - rx, gc - ry, rx * 2, ry * 2),
                    )
            pygame.draw.circle(
                glow,
                (255, 176, 86, int(180 * strength)),
                (gc, gc),
                int(radius_px * 0.98),
                2,
            )
            field.blit(glow, (int(cx) - gc, int(cy) - gc))

    def _draw_clouds(self, field: pygame.Surface, model: GameModel) -> None:
        for cloud in model.clouds:
            elapsed = cloud.total - cloud.ttl
            fade_in = min(1.0, elapsed / 0.25 + 0.35)
            fade_out = min(1.0, cloud.ttl / 0.5)
            strength = max(0.0, min(1.0, fade_in * fade_out))
            if strength <= 0.02:
                continue
            cx, cy = self._cc(cloud.x, cloud.y)
            radius_px = max(8.0, cloud.radius * self.cell)
            side = int(radius_px * 2) + 16
            layer = pygame.Surface((side, side), pygame.SRCALPHA)
            cc = side // 2
            if cloud.kind == "o2":
                pygame.draw.circle(
                    layer,
                    (92, 190, 252, int(44 * strength)),
                    (cc, cc),
                    int(radius_px * 0.92),
                )
                for j in range(11):
                    ang = j * math.tau / 11 + cloud.x * 0.9
                    dist = radius_px * (0.12 + 0.66 * (((j * 37) % 9) / 8.0))
                    bx = cc + math.cos(ang) * dist
                    by = (
                        cc
                        + math.sin(ang) * dist
                        + 4.0 * math.sin(self.fx_time * 2.4 + j)
                    )
                    br = 3 + (j * 5) % 5
                    pygame.draw.circle(
                        layer,
                        (150, 224, 255, int(52 * strength)),
                        (int(bx), int(by)),
                        br + 2,
                    )
                    pygame.draw.circle(
                        layer,
                        (204, 242, 255, int(190 * strength)),
                        (int(bx), int(by)),
                        br,
                        2,
                    )
                    pygame.draw.circle(
                        layer,
                        (255, 255, 255, int(200 * strength)),
                        (int(bx - br * 0.35), int(by - br * 0.35)),
                        1,
                    )
                pygame.draw.circle(
                    layer,
                    (150, 226, 255, int(150 * strength)),
                    (cc, cc),
                    int(radius_px * 0.92),
                    2,
                )
            else:
                if cloud.kind == "smoke":
                    outer_col = (230, 236, 246)
                    inner_col = (255, 255, 255)
                    ring_col = (246, 250, 255)
                    a_outer, a_inner, a_ring = 70, 52, 150
                else:  # cl2 黄绿色氯气
                    outer_col = (178, 218, 72)
                    inner_col = (224, 244, 124)
                    ring_col = (208, 242, 112)
                    a_outer, a_inner, a_ring = 74, 58, 180
                for j in range(7):
                    ang = j * math.tau / 7 + cloud.x * 0.7
                    dist = radius_px * (0.16 + 0.24 * (((j * 37) % 5) / 4.0))
                    bx = cc + math.cos(ang) * dist
                    by = (
                        cc
                        + math.sin(ang) * dist
                        + 3.0 * math.sin(self.fx_time * 1.6 + j * 1.3)
                    )
                    blob = radius_px * (0.42 + 0.10 * ((j * 17) % 3) / 2.0)
                    pygame.draw.circle(
                        layer,
                        (*outer_col, int(a_outer * strength)),
                        (int(bx), int(by)),
                        int(blob),
                    )
                    pygame.draw.circle(
                        layer,
                        (*inner_col, int(a_inner * strength)),
                        (int(bx), int(by)),
                        int(blob * 0.62),
                    )
                pygame.draw.circle(
                    layer,
                    (*ring_col, int(a_ring * strength)),
                    (cc, cc),
                    int(radius_px * 0.92),
                    2,
                )
            field.blit(layer, (int(cx) - cc, int(cy) - cc))

    def _draw_explosions(self, field: pygame.Surface, model: GameModel) -> None:
        for ex in model.explosions:
            total = max(1e-6, ex.total)
            progress = 1.0 - max(0.0, ex.ttl) / total
            cx, cy = self._cc(ex.x, ex.y)
            base = EXPLOSION_COLORS.get(ex.source, EXPLOSION_COLORS["hf"])
            radius_px = ex.radius * self.cell * (0.2 + 0.8 * progress)
            fade = max(0.0, 1.0 - progress)
            side = int(radius_px * 2) + 6
            glow = pygame.Surface((side, side), pygame.SRCALPHA)
            gc = (side // 2, side // 2)
            pygame.draw.circle(glow, (*base, int(95 * fade)), gc, int(radius_px))
            pygame.draw.circle(
                glow,
                (*chem.lighten(base, 0.35), int(235 * fade)),
                gc,
                int(radius_px),
                4,
            )
            inner = int(radius_px * 0.55)
            if inner > 2:
                pygame.draw.circle(glow, (255, 250, 240, int(170 * fade)), gc, inner, 2)
            field.blit(glow, (int(cx) - gc[0], int(cy) - gc[1]))

    # ------------------------------------------------------------------ 主画面绘制

    def _render_floats(self, surface: pygame.Surface) -> None:
        for item in self.floats:
            alpha = int(255 * max(0.0, min(1.0, item["ttl"] / 0.45)))
            font = ui.get_font(int(item["size"]), True)
            shadow = font.render(item["text"], True, (0, 0, 0))
            shadow.set_alpha(alpha // 2)
            image = font.render(item["text"], True, item["color"])
            image.set_alpha(alpha)
            rect = image.get_rect(center=(int(item["x"]), int(item["y"])))
            surface.blit(shadow, rect.move(2, 2))
            surface.blit(image, rect)

    def _render_hud(self, surface: pygame.Surface) -> None:
        model = self.model
        if model is None:
            return
        tr = self.app.tr
        settings = self.app.settings
        hud = pygame.Surface((self.width, self.hud_h), pygame.SRCALPHA)
        hud.fill((8, 14, 24, 198))
        pygame.draw.line(
            hud,
            (96, 146, 200, 150),
            (0, self.hud_h - 1),
            (self.width, self.hud_h - 1),
            1,
        )
        surface.blit(hud, (0, 0))
        cy = self.hud_h // 2

        x = 24
        rect = ui.draw_text(
            surface,
            tr.t("hud.score", score=model.score),
            24,
            ui.TEXT_ACCENT,
            (x, cy),
            anchor="midleft",
            bold=True,
        )
        x = rect.right + 22
        rect = ui.draw_text(
            surface,
            tr.t("hud.length", length=model.length),
            20,
            ui.TEXT_LIGHT,
            (x, cy),
            anchor="midleft",
            bold=True,
        )
        x = rect.right + 20
        best = max(self.app.highscore, model.score)
        rect = ui.draw_text(
            surface,
            tr.t("hud.best", score=best),
            18,
            ui.TEXT_DIM,
            (x, cy),
            anchor="midleft",
        )

        # 状态胶囊
        chip_x = rect.right + 22
        chips: list[tuple[str, RGB]] = []
        if model.catalyst_timer > 0.0:
            chips.append(
                (
                    tr.t("hud.catalyst", sec=f"{model.catalyst_timer:.1f}"),
                    (255, 220, 100),
                )
            )
        if model.shield:
            chips.append((tr.t("hud.shield"), (150, 240, 180)))
        if model.consuming_timer > 0.0:
            chips.append(
                (
                    tr.t("hud.consume", sec=f"{model.consuming_timer:.1f}"),
                    (255, 120, 95),
                )
            )
        if model.crowded and (model.tension > 0 or model.forced_straight > 0):
            chips.append(
                (
                    tr.t(
                        "hud.steric",
                        tension=model.tension,
                        max=int(settings["steric"]["tension_max"]),
                    ),
                    (255, 185, 110),
                )
            )
        if model.protect_timer > 0.0:
            chips.append(
                (tr.t("hud.protect", sec=f"{model.protect_timer:.1f}"), (140, 225, 255))
            )
        for text, color in chips:
            font = ui.get_font(14, True)
            w = font.size(text)[0] + 20
            if chip_x + w > 800:
                break
            chip_rect = pygame.Rect(chip_x, cy - 14, w, 28)
            ui.draw_panel(
                surface,
                chip_rect,
                fill=(20, 32, 50),
                border=color,
                radius=14,
                alpha=232,
                border_width=1,
            )
            ui.draw_text(
                surface,
                text,
                14,
                color,
                chip_rect.center,
                anchor="center",
                bold=True,
                shadow=False,
            )
            chip_x += w + 8

        # 温度与热应力仪表（右侧）
        tcfg = settings["temperature"]
        pcfg = settings["pressure"]
        label_x, bar_x, bar_w = 820, 900, 240
        ui.draw_text(
            surface,
            tr.t("hud.temp"),
            15,
            ui.TEXT_LIGHT,
            (label_x, 17),
            anchor="midleft",
            bold=True,
        )
        temp = model.temp
        t_span = max(1e-6, float(tcfg["max"]) - float(tcfg["min"]))
        t_ratio = max(0.0, min(1.0, (temp - float(tcfg["min"])) / t_span))
        pygame.draw.rect(surface, (26, 38, 56), (bar_x, 9, bar_w, 15), border_radius=6)
        c0 = bar_x + int(
            bar_w * (float(tcfg["comfort_min"]) - float(tcfg["min"])) / t_span
        )
        c1 = bar_x + int(
            bar_w * (float(tcfg["comfort_max"]) - float(tcfg["min"])) / t_span
        )
        pygame.draw.rect(surface, (38, 96, 70), (c0, 9, c1 - c0, 15), border_radius=4)
        if temp < float(tcfg["comfort_min"]):
            t_color: RGB = (110, 185, 255)
        elif temp > float(tcfg["comfort_max"]):
            t_color = (255, 130, 80)
        else:
            t_color = (95, 210, 155)
        fill_w = int(bar_w * t_ratio)
        if fill_w > 0:
            pygame.draw.rect(surface, t_color, (bar_x, 9, fill_w, 15), border_radius=6)
        mx = bar_x + fill_w
        pygame.draw.line(surface, (255, 255, 255), (mx, 6), (mx, 27), 2)
        ui.draw_text(
            surface,
            f"{temp:.0f}°C",
            16,
            t_color,
            (bar_x + bar_w + 12, 17),
            anchor="midleft",
            bold=True,
        )

        ui.draw_text(
            surface,
            tr.t("hud.pressure"),
            15,
            ui.TEXT_LIGHT,
            (label_x, 45),
            anchor="midleft",
            bold=True,
        )
        pressure = model.pressure
        if pressure < float(pcfg["slow_threshold"]):
            p_color: RGB = (95, 210, 155)
        elif pressure < float(pcfg["max"]) - 0.01:
            p_color = (255, 175, 80)
        else:
            p_color = (255, 95, 85)
        ui.draw_bar(
            surface,
            (bar_x, 37, bar_w, 15),
            pressure - float(pcfg["min"]),
            float(pcfg["max"]) - float(pcfg["min"]),
            p_color,
            radius=6,
        )
        ui.draw_text(
            surface,
            f"{pressure:.0f}",
            16,
            p_color,
            (bar_x + bar_w + 12, 45),
            anchor="midleft",
            bold=True,
        )

    def _render_pause(self, surface: pygame.Surface) -> None:
        tr = self.app.tr
        dim = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        dim.fill((4, 8, 14, 150))
        surface.blit(dim, (0, 0))
        cx = self.width // 2
        panel = pygame.Rect(cx - 220, 196, 440, 360)
        ui.draw_panel(
            surface,
            panel,
            fill=(12, 20, 34),
            border=(110, 170, 225),
            radius=18,
            alpha=242,
            border_width=2,
        )
        ui.draw_text(
            surface,
            tr.t("pause.title"),
            36,
            (244, 248, 252),
            (cx, 244),
            anchor="center",
            bold=True,
        )
        for button in self.pause_buttons:
            button.draw(surface, tr)

    def _render_win(self, surface: pygame.Surface) -> None:
        model = self.model
        if model is None:
            return
        tr = self.app.tr
        dim = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        dim.fill((4, 8, 14, 115))
        surface.blit(dim, (0, 0))
        cx, cy = self.width // 2, self.height // 2
        panel = pygame.Rect(cx - 260, cy - 160, 520, 320)
        ui.draw_panel(
            surface,
            panel,
            fill=(14, 24, 38),
            border=(255, 214, 96),
            radius=20,
            alpha=242,
            border_width=3,
        )
        pulse = 0.5 + 0.5 * math.sin(self.fx_time * 4.0)
        title_color = chem.lerp_color((255, 214, 96), (255, 248, 214), pulse)
        ui.draw_text(
            surface,
            tr.t("win.title"),
            44,
            title_color,
            (cx, cy - 96),
            anchor="center",
            bold=True,
        )
        ui.draw_text(
            surface,
            tr.t("win.text", score=model.score, length=model.length),
            24,
            ui.TEXT_LIGHT,
            (cx, cy - 32),
            anchor="center",
            bold=True,
        )
        ui.draw_text(
            surface,
            tr.t("win.continue"),
            22,
            (255, 226, 130),
            (cx, cy + 34),
            anchor="center",
            bold=True,
        )
        ui.draw_text(
            surface,
            tr.t("win.settle"),
            20,
            (200, 220, 240),
            (cx, cy + 78),
            anchor="center",
        )

    def render(self, surface: pygame.Surface) -> None:
        model = self.model
        if model is None:
            return
        self._render_field()
        ox = oy = 0
        if self.shake > 0.0:
            amp = 7.0 * self.shake
            ox = int(math.sin(self.fx_time * 63.0) * amp)
            oy = int(math.cos(self.fx_time * 51.0) * amp * 0.7)
        surface.blit(
            self.field_surface,
            (self.field_x - self.pad + ox, self.field_y - self.pad + oy),
        )
        if self.flash > 0.0 and self.flash_total > 0.0:
            k = max(0.0, min(1.0, self.flash / self.flash_total))
            alpha = int(228 * (k**1.25))
            if alpha > 0:
                flash_surf = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
                flash_surf.fill((255, 255, 246, alpha))
                surface.blit(flash_surf, (0, 0))
        self._render_floats(surface)
        self._render_hud(surface)
        if self.paused:
            self._render_pause(surface)
        elif model.state == "win_pending":
            self._render_win(surface)
